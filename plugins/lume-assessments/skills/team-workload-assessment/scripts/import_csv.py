#!/usr/bin/env python3
"""Ticket CSV export → events.jsonl, with a column-mapping step. Works for Jira, ServiceNow, Zendesk,
Freshservice and any other service desk that exports a CSV.

Two steps, so a person can check the mapping before anything is computed:

  1. python3 import_csv.py inspect --input tickets.csv --mapping work/mapping.json
       detects the source, proposes which column is which, shows sample values and the date format,
       and writes the proposal to mapping.json. Fix any line in that file by hand if it is wrong.
  2. python3 import_csv.py run --input tickets.csv --mapping work/mapping.json --out work/events.jsonl \
       --timezone America/New_York [--responders "Ana Ruiz,Ben Okafor"]

CSV exports carry no change history, so the result is LITE MODE (method §2.1): no touches, so no sessions,
hand-offs, waiting states, people involved or chases. The run prints exactly what can and cannot be computed.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from redact_events import Masker  # noqa: E402
from bid_common import (BODY_MAX, RESPONDER_MIN, THREAD_MAX, InterruptEvent, Person, get_tz,  # noqa: E402
                        is_bot_identity, iso, load_responders, truncate, write_events, report_team)

csv.field_size_limit(10_000_000)

# canonical field → header synonyms, compared lower-case with punctuation collapsed to spaces
SYNONYMS = {
    "id": ["issue key", "key", "number", "ticket id", "ticket number", "id", "request id", "incident id", "display id"],
    "summary": ["summary", "short description", "subject", "title"],
    "description": ["description", "body", "details", "detailed description"],
    "requester": ["reporter", "requester", "requester name", "caller id", "caller", "requested for", "opened by", "requested by", "created by", "contact"],
    "requester_email": ["requester email", "reporter email", "caller email", "email", "contact email"],
    "assignee": ["assignee", "assigned to", "agent", "assignee name", "technician", "owner"],
    "group": ["assignment group", "group", "team", "queue"],
    "created": ["created", "opened at", "created at", "created time", "created date", "opened", "sys created on", "date created", "created on"],
    "resolved": ["resolved", "resolved at", "resolution date", "resolved time", "solved at", "resolved date", "resolved on"],
    "closed": ["closed", "closed at", "closed time", "closed date", "closed on"],
    "updated": ["updated", "updated at", "sys updated on", "last updated time", "last updated", "updated time", "last modified"],
    "status": ["status", "state", "ticket status"],
    "request_type": ["custom field request type", "request type", "ticket type", "type", "issue type", "work item type", "item", "service"],
    "category": ["category", "subcategory", "sub category", "issue category", "area path"],
    "priority": ["priority", "urgency", "severity"],
    "department": ["department", "u department", "caller id department", "caller department", "requester department", "requested for department",
                   "reporter department", "custom field department", "dept", "business unit"],
    "parent": ["parent", "parent id", "parent key", "parent incident", "parent ticket"],
    "alt_id": ["issue id", "sys id"],  # Jira's numeric id; parents are often given by it
    "comments": ["comment", "comments", "work notes", "comments and work notes", "additional comments", "last comment", "notes"],
    "worklog": ["time spent", "timespent", "time worked", "time spent seconds", "total time spent", "time tracked"],
    "tags": ["labels", "tags", "component s", "components"],
}
MULTI = {"comments", "category", "tags"}  # every matching column is joined
REQUIRED = ["id", "summary", "created", "requester"]

PRESETS = {  # distinctive headers → source name, and worklog unit
    "jira": ({"issue key", "summary", "reporter"}, "seconds"),
    "servicenow": ({"number", "short description"}, "hhmmss"),
    "freshservice": ({"ticket id", "subject", "agent"}, "hhmmss"),
    "zendesk": ({"id", "subject", "solved at"}, "minutes"),
    "azure_devops": ({"id", "work item type", "title"}, "hours"),
}

DATE_FORMATS = [
    "%Y-%m-%dT%H:%M:%S.%f%z", "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M%z",
    "%Y-%m-%d %H:%M:%S%z", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d %I:%M %p", "%Y-%m-%d",
    "%d/%b/%y %I:%M %p", "%d/%b/%Y %I:%M %p", "%d/%b/%y %H:%M", "%d %b %Y %H:%M", "%b %d, %Y %I:%M %p", "%B %d, %Y %H:%M",
]
DAYFIRST = ["%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%Y %I:%M %p", "%d/%m/%Y", "%d-%m-%Y %H:%M:%S", "%d-%m-%Y %H:%M", "%d.%m.%Y %H:%M"]
MONTHFIRST = ["%m/%d/%Y %H:%M:%S", "%m/%d/%Y %H:%M", "%m/%d/%Y %I:%M %p", "%m/%d/%Y %I:%M:%S %p", "%m/%d/%y %H:%M", "%m/%d/%Y", "%m-%d-%Y %H:%M:%S"]


# sample values in the inspect printout are masked like the events will be; person columns show no values at all
PERSON_FIELDS = {"requester", "requester_email", "assignee"}
MASK = Masker({})

def norm(h: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (h or "").lower()).strip()


def read_rows(path: Path) -> tuple:
    raw = path.read_bytes()
    text = raw.decode("utf-8-sig", errors="replace")
    dialect = csv.Sniffer().sniff(text[:20000], delimiters=",;\t") if text else csv.excel
    rows = list(csv.reader(text.splitlines(True), dialect))
    return rows[0], rows[1:]


def detect_preset(headers: list) -> str:
    hs = {norm(h) for h in headers}
    for name, (need, _) in PRESETS.items():
        if need <= hs:
            return name
    return "generic"


def propose(headers: list) -> dict:
    """canonical → list of column indexes (one for single fields, all matches for MULTI)."""
    nh = [norm(h) for h in headers]
    out, used = {}, set()
    for canon, syns in SYNONYMS.items():
        hits = []
        for s in syns:  # synonym order is priority order
            for i, h in enumerate(nh):
                if i in used:
                    continue
                if h == s or (canon in MULTI and h.startswith(s)):
                    hits.append(i)
            if hits and canon not in MULTI:
                break
        if hits:
            hits = sorted(set(hits)) if canon in MULTI else hits[:1]
            out[canon] = hits
            used.update(hits)
    return out


def detect_date_order(values: list) -> str:
    """'iso' for 2026-10-25, 'dayfirst' when a value like 25/10/2026 appears, 'monthfirst' for 10/25/2026, else 'ambiguous'."""
    if values and all(re.match(r"\s*\d{4}-\d{2}-\d{2}", v or "") for v in values if (v or "").strip()):
        return "iso"
    for v in values:
        m = re.match(r"\s*(\d{1,2})[/.-](\d{1,2})[/.-]\d{2,4}", v or "")
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            if a > 12:
                return "dayfirst"
            if b > 12:
                return "monthfirst"
    return "ambiguous"


def parse_date(v: str, order: str, tz):
    v = (v or "").strip()
    if not v:
        return None
    try:
        dt = datetime.fromisoformat(v.replace("Z", "+00:00"))
    except ValueError:
        dt = None
        for fmt in DATE_FORMATS + (DAYFIRST if order == "dayfirst" else MONTHFIRST):
            try:
                dt = datetime.strptime(v, fmt)
                break
            except ValueError:
                continue
        if dt is None:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=tz)
    return dt


def parse_minutes(v: str, unit: str):
    v = (v or "").strip()
    if not v:
        return None
    m = re.fullmatch(r"(\d+):(\d{2})(?::(\d{2}))?", v)
    if m:
        return int(m.group(1)) * 60 + int(m.group(2)) + int(m.group(3) or 0) / 60
    try:
        x = float(v)
    except ValueError:
        return None
    return {"seconds": x / 60, "hours": x * 60}.get(unit, x)


def cmd_inspect(a) -> None:
    headers, rows = read_rows(Path(a.input))
    preset = detect_preset(headers)
    mapping = propose(headers)
    created_vals = [r[mapping["created"][0]] for r in rows[:500] if "created" in mapping and len(r) > mapping["created"][0]]
    order = detect_date_order(created_vals)
    doc = {
        "source": preset,
        "columns": {k: [headers[i] for i in v] for k, v in mapping.items()},
        "date_order": "monthfirst" if order == "ambiguous" else order,
        "worklog_unit": PRESETS.get(preset, (None, "minutes"))[1],
        "site_url": "",
    }
    Path(a.mapping).parent.mkdir(parents=True, exist_ok=True)
    Path(a.mapping).write_text(json.dumps(doc, indent=2), encoding="utf-8")
    print(f"{len(rows)} rows, {len(headers)} columns. Detected source: {preset}")
    if preset == "servicenow":
        print("ServiceNow export: use import_servicenow.py instead. It takes several tables at once, reads the journal column"
              " into history and rolls catalog tasks into their requested items (references/servicenow-export.md).")
    print("Proposed mapping (canonical field ← CSV column: sample values):")
    who = {r[i].strip() for canon in PERSON_FIELDS if canon in mapping for i in mapping[canon] for r in rows if len(r) > i and r[i].strip()}
    mask = Masker({n: "[NAME]" for n in who}) if who else MASK  # people named in the person columns are masked in the sample text too
    for canon in SYNONYMS:
        if canon in mapping:
            cols = [headers[i] for i in mapping[canon]]
            vals = [r[mapping[canon][0]] for r in rows[:3] if len(r) > mapping[canon][0]]
            if canon in PERSON_FIELDS:  # names are personal data: say what the column holds, never who
                filled = [v for v in vals if v.strip()]
                sample = f"{len(filled)} of {len(vals)} sample rows filled, {sum('@' in v for v in filled)} look like email addresses (values not shown)"
            else:
                sample = [mask.text(v)[:40] for v in vals]
            print(f"  {canon:16s} ← {', '.join(cols)[:60]:60s} e.g. {sample}")
        else:
            print(f"  {canon:16s} ← (not found){'   REQUIRED' if canon in REQUIRED else ''}")
    unmapped = [h for i, h in enumerate(headers) if not any(i in v for v in mapping.values())]
    print(f"Unmapped columns ({len(unmapped)}): {', '.join(unmapped[:40])}")
    print(f"Date order: {order}" + ("  — could not tell day/month apart; assumed month first. Check a date above and set date_order." if order == "ambiguous" else ""))
    missing = [c for c in REQUIRED if c not in mapping]
    if missing:
        print(f"MISSING REQUIRED: {missing}. Edit {a.mapping}: \"columns\": {{\"<field>\": [\"<CSV column name>\"]}}")
    print(f"Wrote {a.mapping}. Check it, then run the 'run' step.")


def cmd_run(a) -> None:
    headers, rows = read_rows(Path(a.input))
    m = json.loads(Path(a.mapping).read_text(encoding="utf-8"))
    idx = {}
    for canon, cols in m["columns"].items():
        if canon in MULTI:  # every column with a listed name, so Jira's repeated "Comment" columns all count
            idx[canon] = [i for i, h in enumerate(headers) if h in set(cols)]
        else:
            idx[canon] = [headers.index(c) for c in cols if c in headers][:1]
        if cols and not idx[canon]:
            sys.exit(f"mapping column(s) {cols} for {canon} not in the CSV header")
    missing = [c for c in REQUIRED if not idx.get(c)]
    if missing:
        sys.exit(f"mapping is missing required fields {missing}; run inspect and edit the mapping")
    tz = get_tz(a.timezone)
    order = m.get("date_order", "monthfirst")

    def get(r, canon, joiner=" "):
        vals = [r[i].strip() for i in idx.get(canon, []) if i < len(r) and r[i].strip()]
        return joiner.join(vals) if canon in MULTI else (vals[0] if vals else "")

    # responders: given list, else anyone assigned to RESPONDER_MIN+ tickets (method §3)
    responders = load_responders(a.responders)
    if not responders:
        cnt = Counter(get(r, "assignee") for r in rows if get(r, "assignee"))
        responders = {k for k, n in cnt.items() if n >= RESPONDER_MIN and not is_bot_identity(k)}
    ids = {get(r, "id") for r in rows}
    alt = {get(r, "alt_id"): get(r, "id") for r in rows if get(r, "alt_id")}
    events, bad_dates = [], 0
    for r in rows:
        tid = get(r, "id")
        created = parse_date(get(r, "created"), order, tz)
        if not tid or not created:
            bad_dates += 1
            continue
        resolved = parse_date(get(r, "resolved"), order, tz) or parse_date(get(r, "closed"), order, tz)
        updated = parse_date(get(r, "updated"), order, tz)
        rq_name, rq_email = get(r, "requester") or "unknown", get(r, "requester_email")
        bot = is_bot_identity(rq_name, rq_email)
        req = Person(id=rq_email or rq_name, display=rq_name, account_type="bot" if bot else None)
        asg = get(r, "assignee")
        people = [req] + ([Person(id=asg, display=asg)] if asg and asg != rq_name else [])
        parent = get(r, "parent")
        parent = parent if parent in ids else alt.get(parent, parent)
        events.append(InterruptEvent(
            id=tid, source=m.get("source", "csv"), created_at=iso(created), summary=get(r, "summary"), requester=req,
            body=truncate(get(r, "description"), BODY_MAX), thread_text=truncate(get(r, "comments", "\n---\n"), THREAD_MAX),
            resolved_at=iso(resolved) if resolved else None,
            responders=[Person(id=asg, display=asg)] if asg in responders else [],
            participants=people, touches=[], worklog_minutes=parse_minutes(get(r, "worklog"), m.get("worklog_unit", "minutes")),
            raw_ref=f"{m['site_url'].rstrip('/')}/{tid}" if m.get("site_url") else tid,
            extra={"issue_type": None, "request_type": get(r, "request_type") or None, "category": get(r, "category") or None,
                   "status": get(r, "status") or None, "priority": get(r, "priority") or None, "group": get(r, "group") or None,
                   "department": get(r, "department") or None,
                   "components": [x for x in re.split(r"[,;]\s*|\s+", get(r, "tags")) if x][:8], "assignee": asg or None,
                   "parent_key": parent if parent in ids and parent != tid else None,
                   "requester_is_responder": rq_name in responders or rq_email in responders,
                   "reporter_is_automated": bot, "bot_touches": 0,
                   "updated": iso(updated) if updated else None, "lite": True},
        ))
    n = write_events(Path(a.out), events)
    print(f"wrote {n} events → {a.out}" + (f"  ({bad_dates} rows skipped: no id or unreadable created date)" if bad_dates else ""))
    print(report_team(Path(a.out), responders, 'given' if a.responders else 'assigned to ' + str(RESPONDER_MIN) + '+ tickets'))
    print(f"  resolved: {sum(1 for e in events if e.resolved_at)}  bot or system requesters: {sum(e.extra['reporter_is_automated'] for e in events)}"
          f"  with a parent: {sum(1 for e in events if e.extra['parent_key'])}  with worklog: {sum(1 for e in events if e.worklog_minutes)}")
    print("  LITE MODE (no change history in a CSV). The cost model will say which measures it cannot compute.")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("inspect")
    i.add_argument("--input", required=True)
    i.add_argument("--mapping", required=True)
    r = sub.add_parser("run")
    r.add_argument("--input", required=True)
    r.add_argument("--mapping", required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--timezone", default="UTC", help="for timestamps without an offset; IANA name or +03:00")
    r.add_argument("--responders", help="file or comma list of Security / IT team names; default: discover from assignees")
    a = ap.parse_args()
    cmd_inspect(a) if a.cmd == "inspect" else cmd_run(a)


if __name__ == "__main__":
    main()
