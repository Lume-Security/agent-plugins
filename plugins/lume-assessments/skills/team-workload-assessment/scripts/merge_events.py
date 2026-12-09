#!/usr/bin/env python3
"""Combine events.jsonl files from several sources (or several exports of one) into one, so one report covers them all.

  python3 merge_events.py --inputs bid-work/imports/jira.jsonl bid-work/imports/ado.jsonl --out bid-work/events.jsonl

The same ticket from the same source is kept once (the copy with more history wins). When two different sources use
the same ticket id, the later one's ids are prefixed with its source name ("azure_devops:1042"), parents included.
Run this before redact_events.py, never after: merge the unmasked per-source files (they may hold real names, so keep them
on this computer), then mask the merged file once. Classification, the cost model and the report then work on the combined file.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--inputs", nargs="+", required=True, help="two or more events.jsonl files")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    if Path(a.out).resolve() in {Path(i).resolve() for i in a.inputs}:
        sys.exit("--out must not be one of the inputs")
    kept: dict = {}      # (source, original id) → event
    owner: dict = {}     # final id → source
    dupes = renamed = 0
    for f in a.inputs:
        events = [json.loads(l) for l in Path(f).read_text(encoding="utf-8").splitlines() if l.strip()]
        clash = {e["id"] for e in events if owner.get(e["id"], e["source"]) != e["source"]}
        for e in events:
            key = (e["source"], e["id"])
            if key in kept:
                dupes += 1
                if len(e.get("touches") or []) > len(kept[key].get("touches") or []):
                    e["id"], e["extra"]["parent_key"] = kept[key]["id"], kept[key]["extra"].get("parent_key")
                    kept[key] = e
                continue
            if e["id"] in clash:
                e["id"] = f"{e['source']}:{e['id']}"
                renamed += 1
            if e["extra"].get("parent_key") in clash:
                e["extra"]["parent_key"] = f"{e['source']}:{e['extra']['parent_key']}"
            kept[key] = e
            owner[e["id"]] = e["source"]
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    with Path(a.out).open("w", encoding="utf-8") as fh:
        for e in kept.values():
            fh.write(json.dumps(e, ensure_ascii=False) + "\n")
    by = Counter(e["source"] for e in kept.values())
    depth = {s: any(x.get("touches") for x in kept.values() if x["source"] == s) for s in by}
    print(f"wrote {len(kept)} events → {a.out}: " + ", ".join(f"{s} {n}" for s, n in by.most_common()))
    if dupes or renamed:
        print(f"  {dupes} duplicates dropped, {renamed} ids prefixed with their source to keep them apart")
    if len(set(depth.values())) > 1:
        print("  note: " + ", ".join(s for s, d in depth.items() if not d) + " has no comment or status history while the rest does. The report says so per source;"
              " coordination measures (people involved, waiting on stakeholders outside the team, reminders) undercount for the tickets without history.")


if __name__ == "__main__":
    main()
