#!/usr/bin/env python3
"""Jira JSON → events.jsonl (full mode: comments and change history become touches).

Input: what the Jira REST search returns, saved to disk. Any of
  - one JSON file {"issues": [...], "names": {...}} (a search page, ideally with expand=changelog,names)
  - a JSON list of issues, or several pages in a folder (*.json)
  - JSON lines, one issue per line
Comments are read from fields.comment.comments; history from changelog.histories. Without a changelog
the ticket still imports, but hand-offs, status waits and sessions are thinner (the script says so).

  python3 import_jira_json.py --input export.json --out work/events.jsonl \
      [--site-url https://acme.atlassian.net] [--responders responders.txt] [--field-map '{"request_type":"customfield_10010"}']
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bid_common import (BODY_MAX, RESPONDER_MIN, THREAD_MAX, InterruptEvent, Person, Touch,  # noqa: E402
                        is_bot_identity, load_responders, truncate, write_events)

# Logical fields that live in custom fields; found by name (expand=names) or by value shape, or passed in.
FIELD_NAMES = {
    "request_type": ("request type", "customer request type"),
    "request_participants": ("request participants",),
    "approvers": ("approvers",),
    "department": ("department", "business unit", "requester department"),
}


def _plain(v):
    """A custom field value as text: option objects carry it in "value" or "name"."""
    if isinstance(v, dict):
        v = v.get("value") or v.get("name")
    return (str(v).strip() or None) if v else None


def load_issues(path: Path) -> tuple[list, dict]:
    files = sorted(path.glob("*.json")) + sorted(path.glob("*.jsonl")) if path.is_dir() else [path]
    issues, names = [], {}
    for f in files:
        text = f.read_text(encoding="utf-8").strip()
        if not text:
            continue
        try:
            doc = json.loads(text)
        except json.JSONDecodeError:  # JSON lines
            doc = [json.loads(l) for l in text.splitlines() if l.strip()]
        if isinstance(doc, dict):
            names.update(doc.get("names") or {})
            doc = doc.get("issues", [doc] if "fields" in doc else [])
        issues += [i for i in doc if isinstance(i, dict) and "fields" in i]
    return issues, names


def resolve_field_map(issues: list, names: dict, override: dict) -> dict:
    fmap = {}
    for logical, labels in FIELD_NAMES.items():
        for fid, label in names.items():
            if (label or "").strip().lower() in labels:
                fmap[logical] = fid
    if "request_type" not in fmap:  # JSM request type has a recognisable shape
        for i in issues[:200]:
            for fid, v in i["fields"].items():
                if fid.startswith("customfield_") and isinstance(v, dict) and "requestType" in v:
                    fmap["request_type"] = fid
                    break
            if "request_type" in fmap:
                break
    fmap.update(override)
    return fmap


def adf_text(node) -> str:
    """Flatten Atlassian Document Format (or a plain string) to text."""
    if node is None:
        return ""
    if isinstance(node, str):
        return node
    if isinstance(node, list):
        return "".join(adf_text(n) for n in node)
    t = node.get("type")
    if t == "text":
        return node.get("text", "")
    if t == "mention":
        return "@" + (node.get("attrs", {}).get("text") or "").lstrip("@")
    if t == "hardBreak":
        return "\n"
    if t == "emoji":
        return node.get("attrs", {}).get("shortName", "")
    inner = adf_text(node.get("content", []))
    if t in ("paragraph", "heading", "listItem", "tableRow", "blockquote", "codeBlock", "panel"):
        return inner + "\n"
    if t in ("tableCell", "tableHeader"):
        return inner.rstrip("\n") + " | "
    return inner


def acc_id(acc: dict) -> str:
    return acc.get("accountId") or acc.get("emailAddress") or acc.get("name") or acc.get("key") or "unknown"


def person(acc: dict | None) -> Person:
    acc = acc or {}
    return Person(id=acc_id(acc), display=acc.get("displayName") or acc.get("emailAddress") or "unknown",
                  account_type=acc.get("accountType"))


def is_bot(acc: dict | None) -> bool:
    acc = acc or {}
    return is_bot_identity(acc.get("displayName", ""), acc.get("emailAddress", ""), acc.get("accountType"))


def discover_responders(issues: list) -> set:
    """Method §3: humans assigned to, or internally commenting on, at least RESPONDER_MIN tickets.
    Status changes alone never qualify, since approvers and requesters move statuses too."""
    score: Counter = Counter()
    for i in issues:
        f = i["fields"]
        a = f.get("assignee")
        if a and not is_bot(a):
            score[acc_id(a)] += 1
        for cm in (f.get("comment") or {}).get("comments", []):
            a = cm.get("author")
            if cm.get("jsdPublic") is False and a and not is_bot(a):
                score[acc_id(a)] += 1
    return {aid for aid, n in score.items() if n >= RESPONDER_MIN}


def normalize_issue(i: dict, site: str, responders: set, fmap: dict) -> InterruptEvent:
    f = i["fields"]
    key = i["key"]
    reporter = f.get("reporter") or f.get("creator") or {}
    req = person(reporter)
    touches: list = []
    people: dict = {req.id: req}

    def role_of(acc):
        if is_bot(acc):
            return "bot"
        a = person(acc)
        if a.id in responders or a.display in responders:
            return "responder"  # a team member filing their own ticket is still the team when they act on it
        if a.id == req.id:
            return "requester"
        return "participant"

    bodies = []
    for cm in sorted((f.get("comment") or {}).get("comments", []), key=lambda c: c.get("created", "")):
        acc = cm.get("author") or {}
        role = role_of(acc)
        kind = {"requester": "requester_followup", "responder": "work", "participant": "participant_reply", "bot": "work"}[role]
        text = adf_text(cm.get("body")).strip()
        touches.append(Touch(at=cm["created"], actor=person(acc), actor_role=role, kind=kind, text=text, public=cm.get("jsdPublic")))
        if role != "bot":
            people.setdefault(person(acc).id, person(acc))
        bodies.append(f"[{cm['created'][:16]} {acc.get('displayName', '?')} ({role})] {text}")

    status_times = []
    for h in (i.get("changelog") or {}).get("histories", []):
        acc = h.get("author") or {}
        role = role_of(acc)
        for it in h.get("items", []):
            fld = it.get("field")
            if fld == "status":
                kind, text = "status", f"status: {it.get('fromString')} → {it.get('toString')}"
                status_times.append((h["created"], it.get("fromString") or "", it.get("toString") or ""))
            elif fld == "assignee":
                kind, text = "handoff", f"assignee: {it.get('fromString')} → {it.get('toString')}"
            elif fld in ("resolution", "priority", "Request participants", "Approvers", "labels", "Component"):
                kind, text = "field", f"{fld}: {it.get('fromString')} → {it.get('toString')}"
            else:
                continue
            touches.append(Touch(at=h["created"], actor=person(acc), actor_role=role, kind=kind, text=text))
            if role != "bot":
                people.setdefault(person(acc).id, person(acc))
    touches.sort(key=lambda t: t.at)

    status = f.get("status") or {}
    cat = ((status.get("statusCategory") or {}).get("key")) or ""
    resolved_at = f.get("resolutiondate")
    if not resolved_at and cat == "done" and status_times:
        resolved_at = status_times[-1][0]
    done_words = ("done", "resolved", "closed", "complete", "cancel")
    reopened = any(any(w in frm.lower() for w in done_words) and not any(w in to.lower() for w in done_words)
                   for _, frm, to in status_times)
    first_human = next((t.at for t in touches if t.actor_role == "responder"), None)

    for fld in ("request_participants", "approvers"):
        for acc in (f.get(fmap[fld]) if fld in fmap else None) or []:
            if isinstance(acc, dict) and acc_id(acc) != "unknown" and not is_bot(acc):
                people.setdefault(acc_id(acc), person(acc))
    if f.get("assignee") and not is_bot(f["assignee"]):
        people.setdefault(acc_id(f["assignee"]), person(f["assignee"]))

    rt = f.get(fmap["request_type"]) if "request_type" in fmap else None
    rt_name = (rt.get("requestType") or {}).get("name") if isinstance(rt, dict) else (rt if isinstance(rt, str) else None)
    timespent = f.get("timespent")
    return InterruptEvent(
        id=key, source="jira", created_at=f["created"], summary=f.get("summary") or "", requester=req,
        body=truncate(adf_text(f.get("description")).strip(), BODY_MAX),
        thread_text=truncate("\n".join(bodies), THREAD_MAX),
        first_human_touch_at=first_human, resolved_at=resolved_at, reopened=reopened,
        responders=[p for pid, p in people.items() if pid in responders or p.display in responders],
        participants=list(people.values()), touches=touches,
        worklog_minutes=(timespent / 60) if timespent else None,
        raw_ref=f"{site}/browse/{key}" if site else key,
        extra={
            "issue_type": (f.get("issuetype") or {}).get("name"),
            "request_type": rt_name,
            "status": status.get("name"),
            "status_category": cat,
            "priority": (f.get("priority") or {}).get("name"),
            "department": _plain(f.get(fmap.get("department"))) if fmap.get("department") else None,
            "labels": f.get("labels") or [],
            "components": [c.get("name") for c in f.get("components") or []],
            "assignee": (f.get("assignee") or {}).get("displayName"),
            "parent_key": (f.get("parent") or {}).get("key"),
            "resolution": (f.get("resolution") or {}).get("name"),
            "requester_is_responder": req.id in responders or req.display in responders,
            "reporter_is_automated": is_bot(reporter),
            "bot_touches": sum(1 for t in touches if t.actor_role == "bot"),
            "has_changelog": "changelog" in i,
            "updated": f.get("updated"),
            "lite": False,
        },
    )


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", required=True, help="JSON / JSON-lines file, or a folder of them")
    ap.add_argument("--out", required=True, help="events.jsonl to write")
    ap.add_argument("--site-url", default="", help="e.g. https://acme.atlassian.net, for ticket links")
    ap.add_argument("--responders", help="file or comma list of account ids / display names; default: discover (method §3)")
    ap.add_argument("--field-map", default="{}", help='JSON, e.g. \'{"request_type":"customfield_10010","approvers":"customfield_10003"}\'')
    a = ap.parse_args()
    issues, names = load_issues(Path(a.input))
    if not issues:
        sys.exit(f"no Jira issues found in {a.input} (expected a search result with an 'issues' list)")
    fmap = resolve_field_map(issues, names, json.loads(a.field_map))
    responders = load_responders(a.responders) or discover_responders(issues)
    events = [normalize_issue(i, a.site_url.rstrip("/"), responders, fmap) for i in issues]
    keys = {e.id for e in events}
    orphans = 0
    for e in events:  # a parent outside the export (older than the window, or an epic in another project) cannot hold its child
        pk = e.extra["parent_key"]
        if pk and (pk not in keys or pk == e.id):
            e.extra["parent_key"] = None
            orphans += 1
    n = write_events(Path(a.out), events)
    with_hist = sum(1 for i in issues if "changelog" in i)
    disp = sorted({p.display for e in events for p in e.responders})
    print(f"wrote {n} events → {a.out}")
    print(f"  field map: {fmap or 'none found'}")
    print(f"  with change history: {with_hist}/{n}" + ("" if with_hist else "  (no changelog: re-export with expand=changelog for hand-offs and waiting states)"))
    print(f"  responders ({'given' if a.responders else 'discovered'}): {len(disp)}: {', '.join(disp[:30])}")
    print(f"  bot reporters: {sum(e.extra['reporter_is_automated'] for e in events)}   resolved: {sum(1 for e in events if e.resolved_at)}"
          f"   sub-tasks rolled up: {sum(1 for e in events if e.extra['parent_key'])}")
    if orphans:
        print(f"  {orphans} issues have a parent that is not in this export (outside the date window, or in another project); each counts alone")


if __name__ == "__main__":
    main()
