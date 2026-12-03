#!/usr/bin/env python3
"""Ticket records → events.jsonl. The intake for tickets pulled through a connector (an MCP server for Jira,
ServiceNow, Azure DevOps, Zendesk, Freshservice, Linear, …) or any other source without its own importer.

Connectors return different shapes, so the assistant writes what it pulled into one plain record per
ticket (JSON lines, a JSON list, or {"records": [...]}; a file or a folder of files) and this script does the rest:

  {"id": "HELP-12", "summary": "…", "description": "…",
   "created": "2026-09-01T09:12:00-04:00", "resolved": "2026-09-02T15:00:00-04:00", "updated": "…",
   "status": "Done", "priority": "High", "type": "Service Request", "request_type": "Access", "category": "…",
   "requester": {"name": "Ana Ruiz", "email": "ana@example.com", "department": "Finance"},
   "assignee": "Sam Lee", "parent": null, "url": "https://…", "labels": ["vpn"], "time_spent_minutes": null,
   "comments": [{"at": "…", "author": "Sam Lee", "text": "…", "internal": false}],
   "history":  [{"at": "…", "author": "Sam Lee", "field": "status", "from": "Open", "to": "Waiting for approval"}]}

Required: id, summary, created, requester. Everything else is optional, but comments and history are what
make the report full rather than lite: comments give interruptions, people involved and reminders; history
entries with field "status" or "assignee" give waiting on stakeholders outside the team and hand-offs. People may be a string or
{"name", "email", "id", "department", "bot"}. Dates are ISO-8601; without an offset they are read in --timezone.

  python3 import_records.py --input pulled/ --out bid-work/events.jsonl --source jira --via "Atlassian connector" \
      --timezone America/New_York [--responders "A,B"]
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bid_common import (BODY_MAX, RESPONDER_MIN, THREAD_MAX, InterruptEvent, Person, Touch, get_tz,  # noqa: E402
                        is_bot_identity, iso, load_responders, truncate, write_events)
from import_csv import parse_date  # noqa: E402

DONE_WORDS = ("done", "resolved", "closed", "complete", "cancel", "solved", "removed")


def load_records(path: Path) -> list:
    files = sorted(p for p in path.iterdir() if p.suffix in (".json", ".jsonl")) if path.is_dir() else [path]
    out = []
    for f in files:
        text = f.read_text(encoding="utf-8").strip()
        if not text:
            continue
        try:
            doc = json.loads(text)
        except json.JSONDecodeError:
            doc = [json.loads(l) for l in text.splitlines() if l.strip()]
        if isinstance(doc, dict):
            doc = doc.get("records") or doc.get("tickets") or doc.get("items") or [doc]
        out += [r for r in doc if isinstance(r, dict)]
    return out


def as_person(v) -> Person | None:
    if not v:
        return None
    if isinstance(v, str):
        v = {"name": v}
    name = str(v.get("name") or v.get("display") or v.get("displayName") or v.get("email") or v.get("id") or "").strip()
    if not name:
        return None
    email = str(v.get("email") or "").strip()
    bot = bool(v.get("bot")) or is_bot_identity(name, email)
    return Person(id=str(v.get("id") or email or name), display=name, department=v.get("department") or None,
                  account_type="bot" if bot else None)


def when(v, tz):
    dt = parse_date(str(v), "monthfirst", tz) if v else None
    return iso(dt) if dt else None


def discover(records: list) -> set:
    """Method §3: assigned to, or commenting internally on, at least RESPONDER_MIN tickets."""
    score: Counter = Counter()
    for r in records:
        seen = set()
        a = as_person(r.get("assignee"))
        if a and a.account_type != "bot":
            seen.add(a.display)
        for c in r.get("comments") or []:
            p = as_person(c.get("author"))
            if c.get("internal") is True and p and p.account_type != "bot":
                seen.add(p.display)
        score.update(seen)
    return {k for k, n in score.items() if n >= RESPONDER_MIN}


def build_event(r: dict, source: str, via: str, tz, responders: set, ids: set) -> InterruptEvent | None:
    tid, created = str(r.get("id") or "").strip(), when(r.get("created"), tz)
    req = as_person(r.get("requester")) or Person(id="unknown", display="unknown")
    if not tid or not created:
        return None
    people = {req.id: req}

    def is_resp(p: Person) -> bool:
        return p.id in responders or p.display in responders

    def role_of(p: Person) -> str:
        if p.account_type == "bot":
            return "bot"
        if is_resp(p):
            return "responder"
        return "requester" if p.id == req.id or p.display == req.display else "participant"

    touches, bodies, status_moves = [], [], []
    for c in r.get("comments") or []:
        at, p = when(c.get("at") or c.get("created"), tz), as_person(c.get("author")) or Person(id="unknown", display="unknown")
        if not at:
            continue
        role = role_of(p)
        kind = {"requester": "requester_followup", "responder": "work", "participant": "participant_reply", "bot": "work"}[role]
        text = str(c.get("text") or c.get("body") or "").strip()
        touches.append(Touch(at=at, actor=p, actor_role=role, kind=kind, text=text,
                             public=None if c.get("internal") is None else not c["internal"]))
        if role != "bot":
            people.setdefault(p.id, p)
        bodies.append((at, f"[{at[:16]} {p.display} ({role})] {text}"))
    for h in r.get("history") or []:
        at, p = when(h.get("at"), tz), as_person(h.get("author")) or Person(id="unknown", display="unknown")
        if not at:
            continue
        fld, frm, to = str(h.get("field") or "").lower(), h.get("from"), h.get("to")
        if fld in ("status", "state"):
            kind, text = "status", f"status: {frm} → {to}"
            status_moves.append((at, str(frm or ""), str(to or "")))
        elif fld in ("assignee", "assigned to", "assigned_to", "owner"):
            kind, text = "handoff", f"assignee: {frm} → {to}"
        else:
            kind, text = "field", f"{fld}: {frm} → {to}"
        role = role_of(p)
        touches.append(Touch(at=at, actor=p, actor_role=role, kind=kind, text=text))
        if role != "bot" and p.id != "unknown":
            people.setdefault(p.id, p)
    touches.sort(key=lambda t: t.at)
    status_moves.sort()

    asg = as_person(r.get("assignee"))
    if asg and asg.account_type != "bot":
        people.setdefault(asg.id, asg)
    status = str(r.get("status") or "")
    resolved = when(r.get("resolved") or r.get("closed"), tz)
    if not resolved and status_moves and any(w in status.lower() for w in DONE_WORDS):
        resolved = status_moves[-1][0]
    reopened = any(any(w in frm.lower() for w in DONE_WORDS) and not any(w in to.lower() for w in DONE_WORDS)
                   for _, frm, to in status_moves)
    parent = str(r.get("parent") or "").strip()
    mins = r.get("time_spent_minutes")
    return InterruptEvent(
        id=tid, source=source, created_at=created, summary=str(r.get("summary") or r.get("title") or ""), requester=req,
        body=truncate(str(r.get("description") or "").strip(), BODY_MAX),
        thread_text=truncate("\n".join(b for _, b in sorted(bodies)), THREAD_MAX),
        first_human_touch_at=next((t.at for t in touches if t.actor_role == "responder"), None),
        resolved_at=resolved, reopened=reopened,
        responders=[p for p in people.values() if is_resp(p)], participants=list(people.values()), touches=touches,
        worklog_minutes=float(mins) if mins else None, raw_ref=str(r.get("url") or tid),
        extra={"issue_type": r.get("type") or None, "request_type": r.get("request_type") or None, "category": r.get("category") or None,
               "status": status or None, "priority": str(r["priority"]) if r.get("priority") else None,
               "department": req.department, "labels": r.get("labels") or [], "components": r.get("components") or [],
               "assignee": asg.display if asg else None, "parent_key": parent if parent in ids and parent != tid else None,
               "requester_is_responder": is_resp(req), "reporter_is_automated": req.account_type == "bot",
               "bot_touches": sum(1 for t in touches if t.actor_role == "bot"),
               "updated": when(r.get("updated"), tz), "lite": not touches, "source_via": via or None},
    )


def run(records: list, out: Path, source: str, via: str, timezone: str, responders_spec: str | None) -> None:
    """Shared by the importers that first reshape a tool's own JSON into records (import_azure_devops.py)."""
    if not records:
        sys.exit("no ticket records found")
    tz = get_tz(timezone)
    responders = load_responders(responders_spec) or discover(records)
    ids = {str(r.get("id") or "").strip() for r in records}
    events = [e for e in (build_event(r, source, via, tz, responders, ids) for r in records) if e]
    n = write_events(out, events)
    skipped = len(records) - n
    with_c = sum(1 for e in events if any(t.kind in ("work", "requester_followup", "participant_reply") for t in e.touches))
    with_s = sum(1 for e in events if any(t.kind == "status" for t in e.touches))
    disp = sorted({p.display for e in events for p in e.responders})
    print(f"wrote {n} events → {out}" + (f"  ({skipped} records skipped: no id or unreadable created date)" if skipped else ""))
    print(f"  source: {source}{' via ' + via if via else ''}")
    print(f"  with comments: {with_c}/{n}   with status history: {with_s}/{n}")
    if not with_c:
        print("  LITE MODE: no comments or history in these records. Pull each ticket's comments and change history to compute"
              " interruptions, people involved, waiting on stakeholders outside the team and reminders.")
    elif not with_s:
        print("  no status history: time spent waiting on stakeholders outside the team will not be computed. Pull each ticket's change history to add it.")
    print(f"  responders ({'given' if responders_spec else 'discovered'}): {len(disp)}: {', '.join(disp[:30])}")
    print(f"  statuses seen: {', '.join(k for k, _ in Counter(t.text.split('→')[-1].strip() for e in events for t in e.touches if t.kind == 'status').most_common(15)) or '–'}")
    print(f"  resolved: {sum(1 for e in events if e.resolved_at)}   bot or system requesters: {sum(e.extra['reporter_is_automated'] for e in events)}"
          f"   with a parent: {sum(1 for e in events if e.extra['parent_key'])}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", required=True, help="a .json / .jsonl file of records, or a folder of them")
    ap.add_argument("--out", required=True, help="events.jsonl to write")
    ap.add_argument("--source", default="connector", help="the tool the tickets live in: jira, servicenow, azure_devops, zendesk, freshservice, …")
    ap.add_argument("--via", default="connector", help='how they were pulled, shown in the report, e.g. "Atlassian connector"')
    ap.add_argument("--timezone", default="UTC", help="for timestamps without an offset; IANA name or +03:00")
    ap.add_argument("--responders", help="file or comma list of Security / IT team names; default: discover (method §3)")
    a = ap.parse_args()
    run(load_records(Path(a.input)), Path(a.out), a.source, a.via, a.timezone, a.responders)


if __name__ == "__main__":
    main()
