#!/usr/bin/env python3
"""Build the downloadable zips for the team-workload-assessment skill into plugins/<plugin>/dist/ (not committed).

  python3 plugins/lume-assessments/dev/team-workload-assessment/package.py

  dist/team-workload-assessment.zip          the standalone skill, in a folder (Claude, ChatGPT upload; copy into a coding agent's skills folder)
  dist/team-workload-assessment-flat.zip     the same skill with SKILL.md at the zip root (Microsoft Copilot upload; attach to any chat with prompt.txt)
  dist/team-workload-assessment-plugin.zip   the whole plugin, every skill in it (Claude Code, Cowork)
  dist/team-workload-assessment-kit-v<version>.zip
      run-guide.pdf, run-guide.html, example-report.html, example-report.png, prompt.txt, and the three zips above

The example report is rebuilt from the synthetic sample and the stored classifications in fixtures/,
anonymised, with the worked narrative. The PNG and PDF need Google Chrome (or CHROME=/path); without it the
script keeps the committed PNG and skips the PDF, and says so. Refuses to build while the run guide still
has a placeholder to fill, unless --draft.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent   # plugins/<plugin>/dev/team-workload-assessment
ROOT = HERE.parents[1]                    # the plugin folder
SKILL = ROOT / "skills" / "team-workload-assessment"
HANDOVER = ROOT / "docs" / "team-workload-assessment"
DIST = ROOT / "dist"
SKIP_DIRS = {"__pycache__", "evals"}
CHROME_DEFAULT = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


def zip_tree(zf: zipfile.ZipFile, src: Path, arc_root: str) -> None:
    for p in sorted(src.rglob("*")):
        rel = p.relative_to(src)
        if p.is_dir() or set(rel.parts) & SKIP_DIRS or p.name == ".DS_Store" or p.suffix == ".pyc":
            continue
        zf.write(p, f"{arc_root}/{rel}" if arc_root else str(rel))


def py(*args) -> None:
    subprocess.run([sys.executable, *map(str, args)], check=True, stdout=subprocess.DEVNULL)


def build_all_samples(w: Path, out: Path | None = None) -> Path:
    """Each sample imported, classified from the stored fixtures and scored alone (w/csv, w/snow, w/jira, w/ado), then all
    four merged into one analysis and one report: the example report, and the multi-source check in dev/verify.py."""
    s, a, fx = SKILL / "scripts", SKILL / "assets" / "sample", HERE / "fixtures"
    w.mkdir(parents=True, exist_ok=True)
    mapping = json.loads((fx / "sample-mapping.json").read_text())
    (w / "mapping.json").write_text(json.dumps({**mapping, "source": "csv"}))
    py(s / "import_csv.py", "run", "--input", a / "service-desk-sample.csv", "--mapping", w / "mapping.json", "--out", w / "csv" / "events.jsonl", "--timezone", "America/New_York")
    sn = a / "servicenow"
    py(s / "import_servicenow.py", "--input", sn / "incident.csv", sn / "sc_req_item.csv", sn / "sc_task.csv", sn / "sc_request.csv", "--history", sn / "metric_instance.csv",
       "--out", w / "snow" / "events.jsonl", "--timezone", "America/New_York")
    py(s / "import_jira_json.py", "--input", a / "jira", "--out", w / "jira" / "events.jsonl", "--site-url", "https://example-holdings.atlassian.net")
    py(s / "import_azure_devops.py", "--input", a / "azure-devops", "--out", w / "ado" / "events.jsonl", "--timezone", "America/New_York")
    cfg = {"organisation": "Example Holdings", "timezone": "America/New_York", "as_of": "2026-09-30", "window_days": 183,
           "third_party_states": ["Awaiting Approval", "Waiting for approval", "Escalated", "Awaiting implementation", "Waiting on others", "On Hold", "Awaiting Change", "Awaiting Vendor"],
           "source_labels": {"csv": "Service desk export (CSV)", "servicenow": "ServiceNow incidents, requests and tasks", "jira": "Jira Service Management project HELP",
                             "azure_devops": "Azure DevOps project Security Engineering"}}
    (w / "config.json").write_text(json.dumps(cfg))
    fixtures = {"csv": ("sample-classify", a / "config.json"), "snow": ("servicenow-classify", sn / "config.json"), "jira": ("jira-classify", a / "jira" / "config.json"),
                "ado": ("azure-devops-classify", a / "azure-devops" / "config.json")}
    (w / "classify").mkdir(exist_ok=True)
    for k, (fix, conf) in fixtures.items():
        py(s / "redact_events.py", "--events", w / k / "events.jsonl")
        py(s / "prepare_batches.py", "--events", w / k / "events.jsonl", "--out", w / k / "classify")
        for f in (fx / fix).glob("out_*.jsonl"):
            shutil.copy(f, w / k / "classify" / f.name)
        py(s / "classify_status.py", "--dir", w / k / "classify", "--expand")
        py(s / "cost_model.py", "--events", w / k / "events.jsonl", "--classify", w / k / "classify", "--out", w / k / "analysis", "--config", conf)
        for f in (w / k / "classify").glob("out_*.jsonl"):  # the judgements, per source; ids do not clash across the samples
            shutil.copy(f, w / "classify" / f"out_{k}_{f.name[4:]}")
    py(s / "merge_events.py", "--inputs", *[w / k / "events.jsonl" for k in fixtures], "--out", w / "events.jsonl")
    py(s / "cost_model.py", "--events", w / "events.jsonl", "--classify", w / "classify", "--out", w / "analysis", "--config", w / "config.json")
    out = out or w / "report.html"
    py(s / "build_report.py", "--analysis", w / "analysis", "--narrative", fx / "example-narrative.json", "--anonymise", "--out", out)
    return out


def example_report(tmp: Path) -> Path:
    return build_all_samples(tmp / "all", HANDOVER / "example-report.html")


def chrome(*args) -> bool:
    exe = os.environ.get("CHROME", CHROME_DEFAULT)
    if not Path(exe).exists():
        return False
    subprocess.run([exe, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--blink-settings=preferredColorScheme=1", *args],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return True


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--draft", action="store_true", help="build even though the run guide still has a placeholder")
    a = ap.parse_args()
    version = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text())["version"]
    guide = HANDOVER / "run-guide.html"
    holes = re.findall(r"<span class=fill>([^<]*)</span>", guide.read_text())
    if holes and not a.draft:
        sys.exit(f"run-guide.html still has placeholders to fill: {holes}. Fill them, or pass --draft for an internal build.")
    DIST.mkdir(exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="bid-package-"))
    try:
        report = example_report(tmp)
        print(f"example report rebuilt → {report.relative_to(ROOT)}")
        if chrome("--window-size=1200,760", f"--screenshot={HANDOVER / 'example-report.png'}", report.as_uri()):
            chrome("--no-pdf-header-footer", f"--print-to-pdf={tmp / 'run-guide.pdf'}", guide.as_uri())
            print("screenshot and run-guide.pdf rendered with Chrome")
            pdf = tmp / "run-guide.pdf"
        else:
            print("Chrome not found: kept the committed screenshot, no PDF (set CHROME=/path/to/chrome)")
            pdf = None

        skill_zip, plugin_zip = DIST / "team-workload-assessment.zip", DIST / "team-workload-assessment-plugin.zip"
        with zipfile.ZipFile(skill_zip, "w", zipfile.ZIP_DEFLATED) as zf:
            zip_tree(zf, SKILL, "team-workload-assessment")
        flat_zip = DIST / "team-workload-assessment-flat.zip"
        with zipfile.ZipFile(flat_zip, "w", zipfile.ZIP_DEFLATED) as zf:
            zip_tree(zf, SKILL, "")
        with zipfile.ZipFile(plugin_zip, "w", zipfile.ZIP_DEFLATED) as zf:
            zip_tree(zf, ROOT / ".claude-plugin", ".claude-plugin")
            zip_tree(zf, ROOT / "skills", "skills")
            zf.write(ROOT / "README.md", "README.md")
        kit = DIST / f"team-workload-assessment-kit-v{version}{'-draft' if holes else ''}.zip"
        for old in DIST.glob("team-workload-assessment-kit-*.zip"):
            old.unlink()
        with zipfile.ZipFile(kit, "w", zipfile.ZIP_DEFLATED) as zf:
            for f in ("run-guide.html", "example-report.html", "example-report.png", "prompt.txt", "handoff-email.md"):
                zf.write(HANDOVER / f, f)
            if pdf:
                zf.write(pdf, "run-guide.pdf")
            zf.write(skill_zip, skill_zip.name)
            zf.write(plugin_zip, plugin_zip.name)
            zf.write(flat_zip, flat_zip.name)
        for z in (skill_zip, flat_zip, plugin_zip, kit):
            with zipfile.ZipFile(z) as zf:
                print(f"{z.relative_to(ROOT)}: {len(zf.namelist())} files, {z.stat().st_size / 1024:,.0f} KB")
        if holes:
            print(f"DRAFT: run guide placeholders still open: {holes}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
