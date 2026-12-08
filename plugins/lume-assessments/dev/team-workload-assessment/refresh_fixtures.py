#!/usr/bin/env python3
"""Rebuild the stored classifications in fixtures/ after the sample data changes.

  python3 plugins/lume-assessments/dev/team-workload-assessment/refresh_fixtures.py --work /tmp/fx [--new /tmp/fx/judged]

For each sample it imports, prepares batches and re-buckets every judgement already stored (matched by ticket id)
into the new batch files. Tickets with no stored judgement are written to <work>/todo/<sample>.jsonl to be
classified (by an assistant following references/classifier-instructions.md) into <new>/<sample>.jsonl; run again
with --new to fold those in. Family judgements are matched by their summary template, not their number.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]  # the plugin folder
SKILL = ROOT / "skills" / "team-workload-assessment"
S, A, FIX = SKILL / "scripts", SKILL / "assets" / "sample", HERE / "fixtures"


def py(*args):
    subprocess.run([sys.executable, *map(str, args)], check=True, stdout=subprocess.DEVNULL)


def lines(p: Path) -> list:
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.exists() else []


def imports(w: Path) -> dict:
    py(S / "import_csv.py", "run", "--input", A / "service-desk-sample.csv", "--mapping", FIX / "sample-mapping.json", "--out", w / "sample" / "events.jsonl", "--timezone", "America/New_York")
    py(S / "import_servicenow.py", "--input", A / "servicenow" / "incident.csv", A / "servicenow" / "sc_req_item.csv", A / "servicenow" / "sc_task.csv", A / "servicenow" / "sc_request.csv",
       "--history", A / "servicenow" / "metric_instance.csv", "--out", w / "servicenow" / "events.jsonl", "--timezone", "America/New_York")
    py(S / "import_jira_json.py", "--input", A / "jira", "--out", w / "jira" / "events.jsonl", "--site-url", "https://example-holdings.atlassian.net")
    py(S / "import_azure_devops.py", "--input", A / "azure-devops", "--out", w / "azure-devops" / "events.jsonl", "--timezone", "America/New_York")
    return {"sample": "sample-classify", "servicenow": "servicenow-classify", "jira": "jira-classify", "azure-devops": "azure-devops-classify"}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--work", required=True)
    ap.add_argument("--new", help="folder with <sample>.jsonl files of new judgements")
    a = ap.parse_args()
    w = Path(a.work)
    shutil.rmtree(w, ignore_errors=True)
    (w / "todo").mkdir(parents=True)
    for name, fx in imports(w).items():
        c, old = w / name / "classify", FIX / fx
        py(S / "redact_events.py", "--events", w / name / "events.jsonl")
        py(S / "prepare_batches.py", "--events", w / name / "events.jsonl", "--out", c)
        known = {r["id"]: r for f in sorted(old.glob("out_[0-9]*.jsonl")) for r in lines(f)}
        if a.new:
            known.update({r["id"]: r for r in lines(Path(a.new) / f"{name}.jsonl")})
        todo = []
        for b in sorted(c.glob("batch_*.jsonl")):
            recs = lines(b)
            todo += [r for r in recs if r["id"] not in known]
            (c / b.name.replace("batch_", "out_")).write_text("".join(json.dumps(known[r["id"]]) + "\n" for r in recs if r["id"] in known), encoding="utf-8")
        # families: carry a judgement over by template
        old_fam = {r["id"]: r for r in lines(old / "out_families.jsonl")}
        by_tpl = {f["template"]: old_fam[f["id"]] for f in lines(old / "families.jsonl") if f["id"] in old_fam}
        fam_out = []
        for f in lines(c / "families.jsonl"):
            if f["template"] in by_tpl:
                fam_out.append({**by_tpl[f["template"]], "id": f["id"]})
            elif f["id"] in known:  # judged in this refresh (--new); a stored judgement is reused only for the same template
                fam_out.append(known[f["id"]])
            else:
                todo.append(f)
        (c / "out_families.jsonl").write_text("".join(json.dumps(r) + "\n" for r in fam_out), encoding="utf-8")
        (w / "todo" / f"{name}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in todo), encoding="utf-8")
        print(f"{name}: {len(known)} stored judgements, {len(todo)} tickets still to classify")
        if not todo:
            shutil.rmtree(old, ignore_errors=True)
            old.mkdir(parents=True)
            for f in list(c.glob("out_*.jsonl")) + [c / "families.jsonl", c / "family_members.json", c / "weights.json"]:
                if f.name != "out_family_members.jsonl" and f.exists():
                    shutil.copy(f, old / f.name)
            print(f"  fixtures rewritten → {old.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
