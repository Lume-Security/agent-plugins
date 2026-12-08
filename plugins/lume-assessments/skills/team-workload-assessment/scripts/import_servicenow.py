#!/usr/bin/env python3
"""ServiceNow exports → events.jsonl. One command for the several tables a ServiceNow desk lives in.

  python3 import_servicenow.py --input incident.csv sc_req_item.csv sc_task.csv \
      [--history metric_instance.csv] --out work/events.jsonl --timezone America/New_York \
      [--responders "Ana Ruiz,Ben Okafor"] [--date-order dayfirst|monthfirst] [--instance-url https://acme.service-now.com]

Inputs are list exports (CSV) or Table API results (JSON, {"result": [...]}), any mix, any number of files:
  incident                    each incident is a request
  sc_req_item (RITM)          each requested item is a request
  sc_task (SCTASK)            catalog tasks roll into their requested item (needs the "Request item" column)
  sc_request (REQ)            not counted (its items are); used only to fill in who an item was requested for
  change_request, problem     counted as requests when given
  sn_si_incident (SIR), sn_vul_vulnerable_item (VIT), sn_grc_issue and any other task table: counted as requests
The record type is read from the "Task type" (sys_class_name) column when the export has one, otherwise from the
number prefix, so one file may hold several tables (a task_list export holds them all). Record types that are
usually not the team's work (transfer order lines, for example) are flagged; drop them with --exclude-types.

History, best first:
  1. The "Comments and Work notes" column (or "Additional comments" + "Work notes") in the list export. Each cell
     holds the ticket's whole journal, one entry per "<date> - <name> (Work notes)" header; every entry becomes a
     timestamped touch, which gives sessions, interruptions, people involved, reminders and requester follow-ups.
  2. --history: a metric_instance export (definitions "Incident State Duration", "Assigned to Duration") or a
     sys_audit export (fields state, assigned_to) adds status changes and hand-offs, which gives waiting on stakeholders outside the team.
Without either the result is lite mode (method §2.1). The run prints which of these it found.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bid_common import (BODY_MAX, RESPONDER_MIN, THREAD_MAX, InterruptEvent, Person, Touch, get_tz,  # noqa: E402
                        is_bot_identity, iso, load_responders, truncate, write_events, report_team)
from import_csv import detect_date_order, norm, parse_date  # noqa: E402

csv.field_size_limit(50_000_000)

# canonical field → header names (field names and labels), normalised: lower case, punctuation → spaces
FIELDS = {
    "number": ["number"],
    "class": ["sys class name", "task type", "class"],
    "sys_id": ["sys id"],
    "summary": ["short description"],
    "description": ["description"],
    "caller": ["caller id", "caller"],
    "requested_for": ["requested for", "request requested for"],
    "opened_by": ["opened by"],
    "created_by": ["sys created by", "created by"],
    "assignee": ["assigned to"],
    "group": ["assignment group"],
    "created": ["opened at", "opened", "sys created on", "created"],
    "resolved": ["resolved at", "resolved"],
    "closed": ["closed at", "closed"],
    "updated": ["sys updated on", "updated"],
    "state": ["state", "incident state"],
    "hold_reason": ["hold reason", "on hold reason"],
    "approval": ["approval"],
    "stage": ["stage"],
    "item": ["cat item", "item"],
    "category": ["category"],
    "subcategory": ["subcategory"],
    "channel": ["contact type", "channel"],
    "priority": ["priority"],
    "department": ["caller id department", "requested for department", "request requested for department", "opened by department", "u department", "department"],
    "request_item": ["request item", "requested item"],
    "request": ["request"],
    "parent": ["parent", "parent incident"],
    "journal": ["comments and work notes"],
    "comments": ["comments", "additional comments"],
    "work_notes": ["work notes"],
    "time_worked": ["time worked"],
    "reassignments": ["reassignment count"],
    "reopens": ["reopen count"],
}
TABLE_BY_PREFIX = {"INC": "incident", "RITM": "requested item", "SCTASK": "catalog task", "TASK": "catalog task", "REQ": "request",
                   "CHG": "change request", "PRB": "problem", "CTASK": "change task", "PTASK": "problem task",
                   "SIR": "security incident", "VIT": "vulnerable item"}
# sys_class_name values (table names) and their labels as a list export shows them, normalised
TABLE_BY_CLASS = {"incident": "incident", "sc req item": "requested item", "requested item": "requested item",
                  "sc task": "catalog task", "catalog task": "catalog task", "sc request": "request", "request": "request",
                  "change request": "change request", "change task": "change task", "problem": "problem", "problem task": "problem task",
                  "sn si incident": "security incident", "security incident": "security incident",
                  "sn si task": "security incident task", "security incident response task": "security incident task",
                  "sn vul vulnerable item": "vulnerable item", "vulnerable item": "vulnerable item",
                  "sn grc issue": "grc issue", "grc issue": "grc issue", "issue": "grc issue",
                  "task": "task"}
# record types that are usually procurement, asset or system bookkeeping rather than the team's work: flagged, never dropped silently
LIKELY_NOT_TEAM_WORK = ("transfer order", "procurement", "purchase order", "receiving", "asset task", "alm ")
CHILD_TABLES = {"catalog task", "change task", "problem task", "security incident task"}
MACHINE_CHANNELS = ("monitoring", "event", "integration", "alert", "system", "api")
DONE_STATES = ("resolved", "closed", "cancel", "complete")
# sys_audit stores raw state numbers; these are the out-of-box labels (customised instances differ: prefer metric_instance)
AUDIT_STATES = {"incident": {"1": "New", "2": "In Progress", "3": "On Hold", "6": "Resolved", "7": "Closed", "8": "Canceled"},
                "task": {"-5": "Pending", "1": "Open", "2": "Work in Progress", "3": "Closed Complete", "4": "Closed Incomplete", "7": "Closed Skipped"}}
# "<date> - <name> (Work notes)" on its own line starts a journal entry
JOURNAL_HEAD = re.compile(r"^(?P<ts>\S[^\n]{6,28}?) - (?P<who>[^\n]{1,80}?) \((?P<kind>Work notes|Additional comments|Comments)\)[ \t]*$", re.M)


def read_table(path: Path) -> list:
    """A CSV list export or a Table API JSON file → list of {normalised header: value} dicts."""
    text = path.read_bytes().decode("utf-8-sig", errors="replace")
    if text.lstrip()[:1] in "[{":
        doc = json.loads(text)
        rows = doc.get("result", doc.get("records", [])) if isinstance(doc, dict) else doc
        out = []
        for r in rows:
            d = {}
            for k, v in r.items():
                if isinstance(v, dict):  # sysparm_display_value=all: dates from the raw value (UTC), the rest displayed
                    raw, disp = v.get("value") or "", v.get("display_value") or ""
                    v = (raw + "+00:00") if re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", raw or "") else (disp or raw)
                d[norm(k)] = "" if v is None else str(v)
            out.append(d)
        return out
    try:
        dialect = csv.Sniffer().sniff(text[:20000], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    rows = list(csv.reader(text.splitlines(True), dialect))
    if not rows:
        return []
    heads = [norm(h) for h in rows[0]]
    return [{h: (r[i].strip() if i < len(r) else "") for i, h in enumerate(heads)} for r in rows[1:]]


def field(row: dict, canon: str) -> str:
    for name in FIELDS[canon]:
        v = row.get(name)
        if v:
            return v
    return ""


def table_of(number: str, cls: str = "") -> str:
    """The record type: the Task type (sys_class_name) column when present, else the number prefix."""
    c = norm(cls) if cls else ""
    if c:
        return TABLE_BY_CLASS.get(c, c)
    m = re.match(r"[A-Za-z]+", number or "")
    return TABLE_BY_PREFIX.get((m.group(0) if m else "").upper(), "task")


def table_of_row(r: dict) -> str:
    return table_of(field(r, "number"), field(r, "class"))


def parse_journal(cell: str, default_kind: str, order: str, tz) -> list:
    """One journal cell → [(datetime, author, kind, text)], oldest first. kind: 'Work notes' | 'Additional comments'."""
    cell = (cell or "").replace("\r\n", "\n")
    heads = list(JOURNAL_HEAD.finditer(cell))
    out = []
    for i, h in enumerate(heads):
        at = parse_date(h.group("ts"), order, tz)
        if not at:
            continue
        text = cell[h.end():heads[i + 1].start() if i + 1 < len(heads) else len(cell)].strip()
        kind = "Additional comments" if h.group("kind") == "Comments" else h.group("kind")
        out.append((at, h.group("who").strip(), kind or default_kind, text))
    return sorted(out, key=lambda x: x[0])


def read_history(path: Path, order: str, tz, by_sysid: dict) -> tuple:
    """metric_instance or sys_audit export → {ticket number: [(datetime, kind, text, actor)]}, and a description."""
    rows = read_table(path)
    hist = defaultdict(list)
    if not rows:
        return hist, "empty"
    if "definition" in rows[0]:  # metric_instance: definition, id (the ticket), value, start, end
        per = defaultdict(list)
        for r in rows:
            d = r.get("definition", "").lower()
            kind = "status" if "state" in d else "handoff" if "assigned to" in d else None
            at = parse_date(r.get("start", ""), order, tz)
            if kind and at and r.get("id"):
                per[(r["id"].split(":")[-1].strip(), kind)].append((at, r.get("value", "")))
        for (num, kind), xs in per.items():
            prev = None
            for at, val in sorted(xs):
                label = "status" if kind == "status" else "assignee"
                if val != prev:
                    hist[num].append((at, kind, f"{label}: {prev} → {val or None}", ""))
                prev = val
        return hist, f"metric_instance ({len(rows)} rows)"
    if "fieldname" in rows[0]:  # sys_audit: documentkey, tablename, fieldname, oldvalue, newvalue, user, sys_created_on
        n = 0
        if any(r.get("fieldname") == "state" for r in rows):  # incidents log every change twice, as state and incident_state
            rows = [r for r in rows if r.get("fieldname") != "incident_state"]
        for r in rows:
            num = by_sysid.get(r.get("documentkey", ""))
            at = parse_date(r.get("sys created on", "") or r.get("created", ""), order, tz)
            f = r.get("fieldname", "")
            if not num or not at or f not in ("state", "incident_state", "assigned_to"):
                continue
            if f == "assigned_to":
                kind, text = "handoff", f"assignee: {'someone' if r.get('oldvalue') else None} → {'someone else' if r.get('newvalue') else None}"
            else:
                labels = AUDIT_STATES["incident" if r.get("tablename") == "incident" else "task"]
                kind, text = "status", f"status: {labels.get(r.get('oldvalue', ''), r.get('oldvalue'))} → {labels.get(r.get('newvalue', ''), r.get('newvalue'))}"
            hist[num].append((at, kind, text, r.get("user", "")))
            n += 1
        return hist, f"sys_audit ({n} state and assignment changes; raw state numbers mapped with out-of-box labels)"
    return hist, "not recognised (expected a metric_instance or sys_audit export)"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", required=True, nargs="+", help="one or more list exports (CSV) or Table API results (JSON)")
    ap.add_argument("--history", nargs="*", default=[], help="metric_instance and/or sys_audit exports")
    ap.add_argument("--out", required=True)
    ap.add_argument("--timezone", default="UTC", help="timezone of the user who exported (CSV dates carry no offset)")
    ap.add_argument("--date-order", choices=["auto", "dayfirst", "monthfirst"], default="auto")
    ap.add_argument("--responders", help="file or comma list of Security / IT team names; default: discover")
    ap.add_argument("--instance-url", default="", help="e.g. https://acme.service-now.com, for ticket links")
    ap.add_argument("--exclude-types", default="", help="comma list of record types to leave out, as the printout names them (e.g. \"transfer order line task\")")
    a = ap.parse_args()
    tz = get_tz(a.timezone)

    rows, per_file = [], []
    for f in a.input:
        rs = [r for r in read_table(Path(f)) if field(r, "number")]
        per_file.append((Path(f).name, len(rs), Counter(table_of_row(r) for r in rs)))
        rows += rs
    if not rows:
        sys.exit("no rows with a Number column found. Export a list view with the Number column, or see references/servicenow-export.md")
    seen, uniq = set(), []
    for r in rows:  # the same ticket can be in two monthly chunks
        if field(r, "number") not in seen:
            seen.add(field(r, "number"))
            uniq.append(r)
    rows = uniq
    excluded = {norm(x) for x in a.exclude_types.split(",") if x.strip()}
    dropped = Counter(table_of_row(r) for r in rows if table_of_row(r) in excluded)
    rows = [r for r in rows if table_of_row(r) not in excluded]
    if not rows:
        sys.exit("every row was excluded by --exclude-types")
    order = a.date_order
    if order == "auto":
        order = detect_date_order([field(r, "created") for r in rows[:2000]])
        order_label = order
        order = "monthfirst" if order in ("ambiguous", "iso") else order
    else:
        order_label = order

    req_for = {field(r, "number"): field(r, "requested_for") or field(r, "opened_by") for r in rows if table_of_row(r) == "request"}
    tickets = [r for r in rows if table_of_row(r) != "request"]
    numbers = {field(r, "number") for r in tickets}
    by_sysid = {field(r, "sys_id"): field(r, "number") for r in tickets if field(r, "sys_id")}

    # journals first: responders are discovered from assignments and work notes (method §3)
    journals = {}
    for r in tickets:
        j = parse_journal(field(r, "journal"), "Work notes", order, tz)
        if not j:
            j = sorted(parse_journal(field(r, "comments"), "Additional comments", order, tz) + parse_journal(field(r, "work_notes"), "Work notes", order, tz), key=lambda x: x[0])
        journals[field(r, "number")] = j
    responders = load_responders(a.responders)
    if not responders:
        score = Counter()
        for r in tickets:
            who = field(r, "assignee")
            if who and not is_bot_identity(who):
                score[who] += 1
            for name in {w for _, w, kind, _ in journals[field(r, "number")] if kind == "Work notes" and not is_bot_identity(w)}:
                score[name] += 1
        responders = {k for k, n in score.items() if n >= RESPONDER_MIN}

    history, hist_desc = defaultdict(list), []
    for h in a.history:
        got, desc = read_history(Path(h), order, tz, by_sysid)
        for k, v in got.items():
            history[k] += v
        hist_desc.append(f"{Path(h).name}: {desc}")

    known = {w for j in journals.values() for _, w, _, _ in j} | {field(r, c) for r in tickets for c in ("assignee", "caller", "opened_by")} | responders
    logins = {re.sub(r"\s+", ".", k.strip().lower()): k for k in known if k}
    events, skipped, orphans = [], 0, 0
    for r in tickets:
        num = field(r, "number")
        table = table_of_row(r)
        created = parse_date(field(r, "created"), order, tz)
        if not created:
            skipped += 1
            continue
        state = field(r, "state")
        resolved = parse_date(field(r, "resolved"), order, tz) or parse_date(field(r, "closed"), order, tz)
        updated = parse_date(field(r, "updated"), order, tz)
        if not resolved and any(w in state.lower() for w in DONE_STATES) and updated:
            resolved = updated  # requested items and tasks have no resolved date; closed state + last update stands in
        opened_by = field(r, "opened_by") or field(r, "created_by")
        rq = field(r, "caller") or field(r, "requested_for") or req_for.get(field(r, "request"), "") or opened_by or "unknown"
        channel = field(r, "channel")
        # who the caller IS decides account_type (and so masking); how the ticket arrived only says it was machine-raised
        # (reporter_is_automated, for the cost model). A person can be the caller on an alert raised about them.
        bot = is_bot_identity(rq)
        automated = bot or is_bot_identity(opened_by) or opened_by.lower() == "system" or any(c in channel.lower() for c in MACHINE_CHANNELS)
        req = Person(id=rq, display=rq, account_type="bot" if bot else None)
        asg = field(r, "assignee")
        people = {rq: req}
        touches, lines = [], []

        def role_of(name):
            if is_bot_identity(name) or name.lower() == "system":
                return "bot"
            if name in responders:
                return "responder"
            return "requester" if name == rq else "participant"

        for at, name, kind, text in journals[num]:
            role = role_of(name)
            tk = {"requester": "requester_followup", "responder": "work", "participant": "participant_reply", "bot": "work"}[role]
            touches.append(Touch(at=iso(at), actor=Person(id=name, display=name), actor_role=role, kind=tk, text=text, public=(kind != "Work notes")))
            if role != "bot":
                people.setdefault(name, Person(id=name, display=name))
            lines.append(f"[{iso(at)[:16]} {name} ({role})] {text}")
        for at, kind, text, actor in history.get(num, []):
            who = logins.get(actor.lower(), actor) or "unknown"  # sys_audit names the login (david.loo), not the person
            touches.append(Touch(at=iso(at), actor=Person(id=who, display=who), actor_role=role_of(who) if actor else "participant", kind=kind, text=text))
        touches.sort(key=lambda t: t.at)
        if asg and not is_bot_identity(asg):
            people.setdefault(asg, Person(id=asg, display=asg))

        parent = field(r, "request_item") or field(r, "parent")
        if table in CHILD_TABLES and parent not in numbers:
            orphans += 1
        hold = field(r, "hold_reason")
        approval = field(r, "approval")
        hold = hold.strip("() ")  # an unlabelled choice exports as "(2)"
        status = f"{state} ({hold})" if hold else state
        events.append(InterruptEvent(
            id=num, source="servicenow", created_at=iso(created), summary=field(r, "summary"), requester=req,
            body=truncate(field(r, "description"), BODY_MAX),
            thread_text=truncate("\n".join(lines) or field(r, "journal") or field(r, "work_notes"), THREAD_MAX),
            first_human_touch_at=next((t.at for t in touches if t.actor_role == "responder"), None),
            resolved_at=iso(resolved) if resolved else None,
            reopened=(field(r, "reopens") or "0") not in ("0", ""),
            responders=[p for n, p in people.items() if n in responders], participants=list(people.values()), touches=touches,
            raw_ref=f"{a.instance_url.rstrip('/')}/nav_to.do?uri=task.do?sysparm_query=number={num}" if a.instance_url else num,
            extra={"issue_type": table, "request_type": field(r, "item") or None,
                   "category": " / ".join(x for x in (field(r, "category"), field(r, "subcategory")) if x) or None,
                   "status": status or None, "approval": approval or None, "stage": field(r, "stage") or None,
                   "priority": field(r, "priority") or None, "group": field(r, "group") or None, "channel": channel or None,
                   "department": field(r, "department") or None,
                   "components": [], "assignee": asg or None,
                   "parent_key": parent if parent in numbers and parent != num else None,
                   "requester_is_responder": rq in responders, "reporter_is_automated": automated,
                   "bot_touches": sum(1 for t in touches if t.actor_role == "bot"),
                   "reassignment_count": int(field(r, "reassignments") or 0) if (field(r, "reassignments") or "0").isdigit() else 0,
                   "updated": iso(updated) if updated else None, "lite": not touches},
        ))
    n = write_events(Path(a.out), events)

    with_journal = sum(1 for e in events if any(t.kind in ("work", "requester_followup", "participant_reply") for t in e.touches))
    with_status = sum(1 for e in events if any(t.kind == "status" for t in e.touches))
    print(f"wrote {n} events → {a.out}")
    for name, cnt, tabs in per_file:
        print(f"  {name}: {cnt} rows ({', '.join(f'{v} {k}' for k, v in tabs.most_common())})")
    if req_for:
        print(f"  {len(req_for)} request (REQ) rows not counted: their requested items are the requests")
    if skipped:
        print(f"  {skipped} rows skipped: unreadable opened date (set --date-order)")
    if orphans:
        print(f"  {orphans} catalog/change tasks have no parent in these files (add the 'Request item' column, or export the parent table); each counts alone")
    print(f"  date format: {order_label}   timezone for dates without an offset: {a.timezone}")
    print(report_team(Path(a.out), responders, 'given' if a.responders else 'assigned to or work-noting ' + str(RESPONDER_MIN) + '+ tickets'))
    print(f"  states seen: {', '.join(f'{k} ({v})' for k, v in Counter(e.extra['status'] for e in events if e.extra['status']).most_common(12))}")
    print(f"  machine-opened (channel or account): {sum(e.extra['reporter_is_automated'] for e in events)}   sub-tasks rolled up: {sum(1 for e in events if e.extra['parent_key'])}")
    print(f"  journal history: {with_journal}/{n} tickets" + ("" if with_journal else "  ← none: add the 'Comments and Work notes' column to the list before exporting"))
    print(f"  status and assignment history: {with_status}/{n} tickets" + (f"  ({'; '.join(hist_desc)})" if hist_desc else "  ← none: pass --history metric_instance.csv to measure waiting on stakeholders outside the team"))
    types = Counter(e.extra["issue_type"] for e in events)
    known_types = set(TABLE_BY_CLASS.values())
    print(f"  record types: {', '.join(f'{k} ({v})' for k, v in types.most_common())}")
    if dropped:
        print(f"  left out with --exclude-types: {', '.join(f'{k} ({v})' for k, v in dropped.most_common())}")
    odd = [k for k in types if k not in known_types]
    if odd:
        print(f"  record types this importer does not know: {', '.join(odd)}. They are counted as tickets; ask whether they are the team's work")
    flag = [k for k in types if any(w in k for w in LIKELY_NOT_TEAM_WORK)]
    if flag:
        print(f"  probably not the team's work (procurement or asset bookkeeping): {', '.join(flag)}. Ask before counting them; "
              f"leave them out with --exclude-types \"{','.join(flag)}\"")
    no_group = sum(1 for e in events if not e.extra.get("group"))
    no_asg = sum(1 for e in events if not e.extra.get("assignee"))
    print(f"  data quality: no assignment group {no_group}/{n} ({100 * no_group // max(n, 1)}%) · no assignee {no_asg}/{n} ({100 * no_asg // max(n, 1)}%)"
          + ("  ← the by-group view needs the Assignment group column" if no_group == n else
             "  ← many tickets have no owning group; the by-group view leaves them out" if no_group > n * 0.3 else ""))
    if not with_journal and not with_status:
        print("  LITE MODE: no history in these exports. The cost model will say which measures it cannot compute.")
    elif not with_status:
        print("  PARTIAL: journal only. Waiting on others (time in on-hold and approval states) is not computable without status history.")


if __name__ == "__main__":
    main()
