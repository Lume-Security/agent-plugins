#!/usr/bin/env python3
"""Azure DevOps work items (JSON) → events.jsonl (full mode when updates and comments are present).

Input: work items pulled through an Azure DevOps connector, or saved from the REST API:
  - {"workItems": [...]} / {"value": [...]} / a JSON list / JSON lines; a file or a folder of files
  - each work item is {"id": 123, "fields": {"System.Title": …}} as the work item APIs return it, optionally with
    "updates": [...]   (GET …/_apis/wit/workItems/{id}/updates: state and assignee changes become history)
    "comments": [...]  (GET …/_apis/wit/workItems/{id}/comments: discussion becomes comments)
Without updates and comments the work items still import, in lite mode (the script says so).
A query exported to CSV from Boards goes through import_csv.py instead (lite).

  python3 import_azure_devops.py --input ado-export/ --out bid-work/events.jsonl --timezone America/New_York \
      [--org-url https://dev.azure.com/acme] [--project "IT Service Desk"] [--requester-field Custom.RequestedBy] [--responders "A,B"]
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent))
import import_records  # noqa: E402


def load_items(path: Path) -> tuple[list, dict]:
    files = sorted(p for p in path.iterdir() if p.suffix in (".json", ".jsonl")) if path.is_dir() else [path]
    items, meta = [], {}
    for f in files:
        text = f.read_text(encoding="utf-8").strip()
        if not text:
            continue
        try:
            doc = json.loads(text)
        except json.JSONDecodeError:
            doc = [json.loads(l) for l in text.splitlines() if l.strip()]
        if isinstance(doc, dict):
            for k in ("org_url", "project"):
                if doc.get(k):
                    meta.setdefault(k, doc[k])
            doc = doc.get("workItems") or doc.get("value") or ([doc] if "fields" in doc else [])
        items += [i for i in doc if isinstance(i, dict) and isinstance(i.get("fields"), dict)]
    return items, meta


def text_of(v) -> str:
    """Rich-text fields and comments are HTML."""
    if not v:
        return ""
    v = re.sub(r"(?i)<\s*(br|/p|/div|/li|/tr|/h\d)\s*/?>", "\n", str(v))
    v = html.unescape(re.sub(r"<[^>]+>", "", v))
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t\xa0]+", " ", v)).strip()


def ident(v) -> dict | None:
    """An identity is an object, or "Name <email>" when the API was called without expanding identities."""
    if not v:
        return None
    if isinstance(v, dict):
        name, mail = v.get("displayName") or v.get("uniqueName") or "", v.get("uniqueName") or ""
        bot = bool(v.get("isContainer")) or "[" in name or name.lower().endswith("build service")
        return {"name": name, "email": mail if "@" in mail else "", "id": v.get("id") or mail or name, "bot": bot} if name else None
    m = re.match(r"\s*(.*?)\s*<([^>]+)>\s*$", str(v))
    return {"name": m.group(1) or m.group(2), "email": m.group(2) if "@" in m.group(2) else ""} if m else {"name": str(v).strip()}


def name_of(v) -> str | None:
    p = ident(v)
    return p["name"] if p else None


def to_record(i: dict, base: str, requester_field: str) -> dict:
    f = i["fields"]
    wid = str(i.get("id") or f.get("System.Id"))
    comments = [{"at": c.get("createdDate"), "author": ident(c.get("createdBy")), "text": text_of(c.get("text"))}
                for c in i.get("comments") or [] if not c.get("isDeleted")]
    history = []
    for u in i.get("updates") or []:
        uf = u.get("fields") or {}
        at = (uf.get("System.ChangedDate") or {}).get("newValue") or u.get("revisedDate")
        if not at or str(at).startswith("9999") or u.get("rev") == 1:
            continue  # rev 1 is the creation: its "changes" are the initial values, not hand-offs
        who = ident(u.get("revisedBy"))
        if "System.State" in uf:
            history.append({"at": at, "author": who, "field": "status", "from": uf["System.State"].get("oldValue"), "to": uf["System.State"].get("newValue")})
        if "System.AssignedTo" in uf:
            history.append({"at": at, "author": who, "field": "assignee", "from": name_of(uf["System.AssignedTo"].get("oldValue")),
                            "to": name_of(uf["System.AssignedTo"].get("newValue"))})
        for fld in ("Microsoft.VSTS.Common.Priority", "Microsoft.VSTS.Common.Severity", "System.AreaPath"):
            if fld in uf:
                history.append({"at": at, "author": who, "field": fld.rsplit(".", 1)[-1], "from": uf[fld].get("oldValue"), "to": uf[fld].get("newValue")})
        if not i.get("comments") and (uf.get("System.History") or {}).get("newValue"):  # the discussion, when comments were not pulled
            comments.append({"at": at, "author": who, "text": text_of(uf["System.History"]["newValue"])})
    parent = f.get("System.Parent")
    for rel in i.get("relations") or []:
        if not parent and rel.get("rel") == "System.LinkTypes.Hierarchy-Reverse":
            parent = (rel.get("url") or "").rstrip("/").rsplit("/", 1)[-1]
    sev, pri = f.get("Microsoft.VSTS.Common.Severity"), f.get("Microsoft.VSTS.Common.Priority")
    # every new work item defaults to priority 2, so only priority 1 is read as high; a severity, when the type has one, says more
    priority = str(sev) if sev else ("priority 1 (highest)" if pri == 1 else f"priority {pri}" if pri else None)
    done = f.get("Microsoft.VSTS.Common.ResolvedDate") or f.get("Microsoft.VSTS.Common.ClosedDate")
    hours = f.get("Microsoft.VSTS.Scheduling.CompletedWork")
    project = f.get("System.TeamProject") or ""
    url = ((i.get("_links") or {}).get("html") or {}).get("href") or (f"{base}/{quote(project)}/_workitems/edit/{wid}" if base and project else wid)
    return {
        "id": wid, "summary": f.get("System.Title"), "description": text_of(f.get("System.Description") or f.get("Microsoft.VSTS.TCM.ReproSteps")),
        "created": f.get("System.CreatedDate"), "resolved": done, "updated": f.get("System.ChangedDate"),
        "status": f.get("System.State"), "priority": priority, "type": f.get("System.WorkItemType"),
        "request_type": f.get("System.WorkItemType"), "category": f.get("System.AreaPath"),
        "requester": ident(f.get(requester_field)) or ident(f.get("System.CreatedBy")), "assignee": ident(f.get("System.AssignedTo")),
        "parent": str(parent) if parent else None, "url": url,
        "labels": [t.strip() for t in str(f.get("System.Tags") or "").split(";") if t.strip()],
        "time_spent_minutes": hours * 60 if isinstance(hours, (int, float)) and hours else None,
        "comments": comments, "history": history,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", required=True, help="JSON / JSON-lines file of work items, or a folder of them")
    ap.add_argument("--out", required=True, help="events.jsonl to write")
    ap.add_argument("--org-url", default="", help="e.g. https://dev.azure.com/acme, for work item links (read from the page files when present)")
    ap.add_argument("--project", default="", help="only work items of this project")
    ap.add_argument("--requester-field", default="System.CreatedBy", help="field that holds who asked, if the team files work items on behalf of others")
    ap.add_argument("--via", default="", help='set when the work items came through a connector, e.g. "Azure DevOps connector"')
    ap.add_argument("--timezone", default="UTC", help="for timestamps without an offset (the API returns UTC)")
    ap.add_argument("--responders", help="file or comma list of Security / IT team names; default: assigned to 5+ work items")
    a = ap.parse_args()
    items, meta = load_items(Path(a.input))
    if a.project:
        items = [i for i in items if i["fields"].get("System.TeamProject") == a.project]
    if not items:
        sys.exit(f"no Azure DevOps work items found in {a.input} (expected objects with an 'id' and a 'fields' map)")
    base = (a.org_url or meta.get("org_url") or "").rstrip("/")
    records = [to_record(i, base, a.requester_field) for i in items]
    with_u, with_c = sum(1 for i in items if i.get("updates")), sum(1 for i in items if i.get("comments"))
    print(f"{len(items)} work items; with updates: {with_u}, with comments: {with_c}")
    types = {}
    for i in items:
        t = i["fields"].get("System.WorkItemType") or "?"
        types[t] = types.get(t, 0) + 1
    print("  types: " + ", ".join(f"{k} {v}" for k, v in sorted(types.items(), key=lambda kv: -kv[1])))
    import_records.run(records, Path(a.out), "azure_devops", a.via, a.timezone, a.responders)


if __name__ == "__main__":
    main()
