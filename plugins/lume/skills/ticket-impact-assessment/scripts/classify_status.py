#!/usr/bin/env python3
"""Check the classification outputs and expand family judgements onto their members.

  python3 classify_status.py --dir work/classify [--expand]

For every batch_NNN.jsonl there must be an out_NNN.jsonl with one valid line per input id. Prints what is
missing or invalid, which batches are still to do, and the sub-themes a classifier invented (so they can be
folded in through the taxonomy's alias table). --expand writes out_family_members.jsonl from out_families.jsonl.
Exit code 1 while anything is missing or invalid.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ORIGINS = {"human_ask", "it_internal", "process_generated", "system_alert"}
BLOCKING = {"full", "degraded", "background", "none"}
SUB_THEME = re.compile(r"[a-z0-9_]{1,60}")  # it becomes a label in the report, so nothing else is accepted


def validate(r: dict, themes: dict) -> list:
    errs = []
    if r.get("origin") not in ORIGINS:
        errs.append(f"origin={r.get('origin')!r}")
    if r.get("theme") not in themes:
        errs.append(f"theme={r.get('theme')!r}")
    if r.get("blocking") not in BLOCKING:
        errs.append(f"blocking={r.get('blocking')!r}")
    if not isinstance(r.get("direct_minutes"), (int, float)):
        errs.append("direct_minutes")
    if not isinstance(r.get("criticality"), (int, float)) or not 1 <= r["criticality"] <= 5:
        errs.append("criticality")
    if not isinstance(r.get("sub_theme"), str) or not SUB_THEME.fullmatch(r["sub_theme"]):
        errs.append(f"sub_theme={r.get('sub_theme')!r} (use lower-case letters, digits and underscores, at most 60)")
    return errs


def read_jsonl(p: Path) -> tuple:
    good, bad = [], 0
    for line in p.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            good.append(json.loads(line))
        except json.JSONDecodeError:
            bad += 1
    return good, bad


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", required=True)
    ap.add_argument("--taxonomy", default=str(HERE.parent / "references" / "taxonomy.json"))
    ap.add_argument("--expand", action="store_true")
    a = ap.parse_args()
    d = Path(a.dir)
    tax = json.loads(Path(a.taxonomy).read_text(encoding="utf-8"))
    themes = {t["id"]: set(t["sub_themes"]) for t in tax["themes"]}
    aliases = tax.get("sub_theme_aliases", {})
    problems, todo, invented, done = [], [], Counter(), 0
    same, groups = 0, 0  # identical-summary groups, and how many got one identical judgement throughout
    for b in sorted(d.glob("batch_*.jsonl")):
        want = [json.loads(l)["id"] for l in b.read_text(encoding="utf-8").splitlines() if l.strip()]
        o = d / b.name.replace("batch_", "out_")
        if not o.exists():
            todo.append(b.name)
            continue
        got, bad = read_jsonl(o)
        ids = {r.get("id") for r in got}
        miss = [i for i in want if i not in ids]
        errs = [(r.get("id"), validate(r, themes)) for r in got]
        errs = [(i, e) for i, e in errs if e]
        if miss or bad or errs:
            problems.append(f"{o.name}: {len(miss)} missing {miss[:5]}, {bad} unparsable lines, {len(errs)} invalid {errs[:3]}")
        for r in got:
            s = aliases.get(r.get("sub_theme"), r.get("sub_theme"))
            if r.get("theme") in themes and s not in themes[r["theme"]] and not any(s in v for v in themes.values()):
                invented[(r["theme"], s)] += 1
        done += len(want) - len(miss)
        by_summary = {}
        recs = {json.loads(l)["id"]: json.loads(l) for l in b.read_text(encoding="utf-8").splitlines() if l.strip()}
        for r in got:
            src = recs.get(r.get("id"))
            if src and "[auto]" not in src.get("req", ""):
                key = tuple(r.get(k) for k in ("theme", "sub_theme", "blocking", "direct_minutes", "criticality"))  # reminder counts can be copied from the batch, so they prove nothing
                by_summary.setdefault(src.get("summary", "")[:60], []).append((key, src.get("hours_to_resolve"), src.get("it_comments")))
        for members in by_summary.values():
            if len(members) >= 3 and len({(h, c) for _, h, c in members}) > 1:  # same title, different tickets
                groups += 1
                same += len({k for k, _, _ in members}) == 1
    fams = d / "families.jsonl"
    if fams.exists() and fams.read_text().strip():
        fam_out = d / "out_families.jsonl"
        want = [json.loads(l)["id"] for l in fams.read_text(encoding="utf-8").splitlines() if l.strip()]
        got, bad = read_jsonl(fam_out) if fam_out.exists() else ([], 0)
        ids = {r.get("id") for r in got}
        miss = [i for i in want if i not in ids]
        errs = [(r.get("id"), validate(r, themes)) for r in got]
        errs = [(i, e) for i, e in errs if e]
        fam_ok = fam_out.exists() and not (miss or bad or errs)
        if not fam_out.exists():
            todo.append("families.jsonl")
        elif not fam_ok:  # a family judgement is copied onto every member, so a missing or invalid one is many tickets
            problems.append(f"{fam_out.name}: {len(miss)} families missing {miss[:5]}, {bad} unparsable lines, {len(errs)} invalid {errs[:3]}")
        elif a.expand:
            members = json.loads((d / "family_members.json").read_text(encoding="utf-8"))
            n = 0
            with (d / "out_family_members.jsonl").open("w", encoding="utf-8") as fh:
                for r in got:
                    for mid in members.get(r.get("id"), []):
                        fh.write(json.dumps({**r, "id": mid, "note": f"family {r['id']}"}) + "\n")
                        n += 1
            print(f"expanded {len(got)} family judgements onto {n} tickets → out_family_members.jsonl")
    print(f"classified {done} tickets in batches; {len(todo)} files still to do: {', '.join(todo[:12])}{' …' if len(todo) > 12 else ''}")
    if groups >= 5 and same == groups:
        print(f"CHECK: all {groups} groups of same-titled tickets got the same theme, blocking, minutes and criticality throughout, although their comments and"
              " resolution times differ. That is what classifying by template looks like. If you judged one per title and copied it,"
              " redo them ticket by ticket (or sample: prepare_batches.py --profile chat). If you did read each one, carry on.")
    for p in problems:
        print("  PROBLEM", p)
    if invented:
        print("invented sub-themes (fine; add an alias in taxonomy.json if one means an existing sub-theme):")
        for (t, s), n in invented.most_common(20):
            print(f"  {n:4d}  {t} / {s}")
    sys.exit(1 if todo or problems else 0)


if __name__ == "__main__":
    main()
