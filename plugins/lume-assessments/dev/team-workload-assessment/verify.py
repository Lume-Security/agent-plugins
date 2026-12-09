#!/usr/bin/env python3
"""End-to-end checks for the team-workload-assessment skill's scripts. Writes only to a temporary folder.

  python3 plugins/lume-assessments/dev/team-workload-assessment/verify.py [--keep]

Runs every importer, the four synthetic samples end to end against the stored classifications in fixtures/
(import → batches → classifications → status → cost model → report, plain and anonymised), sampling, the Slack
importer, the merged four-source report, the guards (markup in a label, missing judgements, unknown config keys, an unknown
timezone, a Jira parent outside the export), and a syntax-tree check that no script can make a network call or read the environment.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent   # plugins/<plugin>/dev/team-workload-assessment
ROOT = HERE.parents[1]                    # the plugin folder
SKILL = ROOT / "skills" / "team-workload-assessment"
SCRIPTS = SKILL / "scripts"
FIX = HERE / "fixtures"
FAILS = []
sys.path.insert(0, str(SCRIPTS))
from bid_common import person_is_bot  # noqa: E402


def run(*args, ok=(0,)):
    p = subprocess.run([sys.executable, *map(str, args)], capture_output=True, text=True)
    if p.returncode not in ok:
        print(p.stdout, p.stderr)
        raise SystemExit(f"FAILED: {' '.join(map(str, args))}")
    return p.stdout


def check(name, cond, detail=""):
    print(f"  {'ok  ' if cond else 'FAIL'} {name}{(' — ' + str(detail)) if detail else ''}")
    if not cond:
        FAILS.append(name)


def fails(*args):
    """Run a script that is expected to stop; returns (exit code, everything it printed)."""
    p = subprocess.run([sys.executable, *map(str, args)], capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


def mask(events: Path) -> str:
    """The masking step every run goes through before classification: keeps the importer's output as events.raw.jsonl
    (so the checks can search reports for the real names) and masks events.jsonl in place."""
    raw = events.with_name("events.raw.jsonl")
    shutil.copy(events, raw)
    return run(SCRIPTS / "redact_events.py", "--events", events)


def people(events: Path) -> set:
    """Every person named in the events as requester, team member or the author of a touch, read from the importer's
    output before masking when there is one. Bot accounts keep their names by design."""
    out = set()
    if events.with_name("events.raw.jsonl").exists():
        events = events.with_name("events.raw.jsonl")
    for line in events.read_text().splitlines():
        e = json.loads(line)
        bots = {t["actor"]["display"] for t in e["touches"] if t["actor_role"] == "bot"}
        if person_is_bot(e["requester"]):  # by identity, never by the channel the ticket came through
            bots.add(e["requester"]["display"])
        names = {e["requester"]["display"]} | {x["display"] for x in e["responders"]} | {t["actor"]["display"] for t in e["touches"]}
        out |= {n for n in names - bots if n and " " in n and "@" not in n}
    return out


def anonymised(label: str, w: Path, events: Path = None):
    """Build the anonymised report for a finished run and search it for every person in the events, team included."""
    run(SCRIPTS / "build_report.py", "--analysis", w / "analysis", "--out", w / "report-anon.html", "--anonymise")
    anon = (w / "report-anon.html").read_text()
    names = people(events or w / "events.jsonl")
    left = sorted(n for n in names if n in anon)
    check(f"anonymised {label} report names no requester, team member or other person from the tickets ({len(names)} searched)", names and not left, left[:5])
    if (w / "report.html").exists():
        plain = (w / "report.html").read_text()
        left = sorted(n for n in names if n in plain)
        check(f"plain {label} report names nobody either: people were masked before classification ({len(names)} searched)", not left, left[:5])
    batches = " ".join(f.read_text() for f in (w / "classify").glob("*.jsonl")) if (w / "classify").exists() else ""
    left = sorted(n for n in names if n in batches)
    check(f"{label}: no person's name reaches the classification batches", batches and not left, left[:5])


def synthetic(tmp: Path):
    print("1. synthetic sample, lite mode")
    w = tmp / "sample"
    csv = SKILL / "assets" / "sample" / "service-desk-sample.csv"
    out = run(SCRIPTS / "import_csv.py", "inspect", "--input", csv, "--mapping", w / "mapping.json")
    m = json.loads((w / "mapping.json").read_text())
    check("inspect detects ServiceNow and maps the required fields", m["source"] == "servicenow" and all(k in m["columns"] for k in ("id", "summary", "created", "requester", "resolved")), m["source"])
    check("inspect reads ISO dates", m["date_order"] == "iso")
    run(SCRIPTS / "import_csv.py", "run", "--input", csv, "--mapping", w / "mapping.json", "--out", w / "events.jsonl", "--timezone", "America/New_York")
    code, out = fails(SCRIPTS / "prepare_batches.py", "--events", w / "events.jsonl", "--out", w / "classify")
    check("prepare refuses events that have not been masked", code != 0 and "redact_events.py" in out and not list((w / "classify").glob("batch_*.jsonl")), out.strip()[-160:])
    out = mask(w / "events.jsonl")
    check("masking gives people pseudonyms and writes the key next to the events", "given pseudonyms" in out and (w / "people-key.json").exists(), out.strip().splitlines()[1] if out.strip() else out)
    out = run(SCRIPTS / "prepare_batches.py", "--events", w / "events.jsonl", "--out", w / "classify")
    # masking gives the sign-in alerts one pseudonym length, so they now share a template and form a seventh family
    check("prepare: 15 rule, 7 families (112 tickets), 325 in 7 batches", "noise: 15" in out and "7 families covering 112" in out and "325 tickets in 7 batches" in out, out.strip()[-200:])
    st = subprocess.run([sys.executable, SCRIPTS / "classify_status.py", "--dir", w / "classify"], capture_output=True, text=True)
    check("status fails while outputs are missing", st.returncode == 1)
    for f in (FIX / "sample-classify").glob("out_*.jsonl"):
        if f.name != "out_family_members.jsonl":
            shutil.copy(f, w / "classify" / f.name)
    run(SCRIPTS / "classify_status.py", "--dir", w / "classify", "--expand")
    check("status passes and expands families", (w / "classify" / "out_family_members.jsonl").read_text().count("\n") == 112)
    out = run(SCRIPTS / "cost_model.py", "--events", w / "events.jsonl", "--classify", w / "classify", "--out", w / "analysis", "--config", SKILL / "assets" / "sample" / "config.json")
    print("   " + out.replace("\n", "\n   ").rstrip())
    a = json.loads((w / "analysis" / "analysis.json").read_text())
    h = a["headline"]
    check("all 452 tickets scored", a["counts"]["parents"] == 452, a["counts"]["parents"])
    check("lite mode detected and the not-computable list printed", a["lite"] and "Not computable from this export" in out)
    check("headline: 30 / 64 Security / IT team hours a month, 124 conservative business team impacted hours",
          (round(h["team_h_mo_business"]), round(h["team_h_mo_all"]), round(h["lost_h_mo_conservative"])) == (30, 64, 124),
          (round(h["team_h_mo_business"], 1), round(h["team_h_mo_all"], 1), round(h["lost_h_mo_conservative"], 1)))
    s = a["summary"]
    check("summary: context switching under a quarter of team hours", s["switch_pct"] < 25, round(s["switch_pct"], 1))
    check("summary: 27 critical or high vulnerability tickets, 6 open; 37 offboarding tickets", (s["vuln"]["n_high"], s["vuln"]["open_high"], s["offboarding"]["n"]) == (27, 6, 37),
          (s["vuln"]["n_high"], s["vuln"]["open_high"], s["offboarding"]["n"]))
    check("summary: capacity, cost and five priorities (three business themes, two internal processes)",
          s["team_size"] == 6 and s["it_cost_yr"] > 0 and [x["kind"] for x in s["priorities"]] == ["business"] * 3 + ["internal"] * 2, [x["key"] for x in s["priorities"]])
    check("conservative before is compared with conservative after", h["after_lost_c_h_mo_business"] < h["lost_h_mo_conservative"])
    check("every requester from the business has a department", a["origin_detail"]["department_coverage_pct"] == 100)
    run(SCRIPTS / "build_report.py", "--analysis", w / "analysis", "--out", w / "report.html")
    run(SCRIPTS / "build_report.py", "--analysis", w / "analysis", "--out", w / "report-anon.html", "--anonymise")
    html = (w / "report.html").read_text()
    anon = (w / "report-anon.html").read_text()
    names = {json.loads(l)["requester"]["display"] for l in (w / "events.raw.jsonl").read_text().splitlines()}
    names = {n for n in names if " " in n and "@" not in n and "Automation" not in n}
    check("report renders the headline under its new name", "class=hero>30<" in html and "<h1>Security / IT Team Workload Assessment</h1>" in html)
    check("report opens with its sources and how to add more; context section uses cards, not a table",
          "Sources of information" in html and "452 requests and tickets" in html and "ticket fields only, no history" in html and "How do I add our Azure DevOps work items" in html
          and "class=need>" in html and "tax ctx" not in html and "of the targeted return*" in html)
    check("report has the security list, the origin breakdowns and the context graph", all(x in html for x in ("Security work in the same", "id=c_biz", "id=c_alerts", "id=c_internal", "Discovery and inventory", "State and relationships")))
    check("report states lite mode", "Computed from a ticket export without change history" in html)
    check("vocabulary: no 'automation' or 'lost hours' in prose", "lost hours" not in html.lower() and "automat" not in html.lower().replace("service desk automation", "").replace("rules and automation", ""))
    check("anonymised report carries no requester names", not any(n in anon for n in names), [n for n in names if n in anon][:3])
    anonymised("CSV sample", w)
    check("TODO for the closing section is not rendered", "TODO" not in html)
    return w


def sampling(tmp: Path, w: Path):
    print("2. sampling")
    s = tmp / "sampled"
    out = run(SCRIPTS / "prepare_batches.py", "--events", w / "events.jsonl", "--out", s, "--max-business", "100", "--max-other", "20")
    check("sample size printed", "SAMPLED:" in out and "Sample size:" in out, out.strip().splitlines()[-1][:120])
    for f in (w / "classify").glob("out_*.jsonl"):
        shutil.copy(f, s / f.name)
    run(SCRIPTS / "cost_model.py", "--events", w / "events.jsonl", "--classify", s, "--out", s / "analysis", "--config", SKILL / "assets" / "sample" / "config.json")
    a = json.loads((s / "analysis" / "analysis.json").read_text())
    total = a["tables"]["all"]["n"]
    weighted_n = sum(t["n"] for t in a["tables"]["all"]["origin"].values())
    check("weights extrapolate the sample back to the full 452", abs(weighted_n - 452) < 1, f"{total} classified stand for {weighted_n:.0f}")
    full = json.loads((w / "analysis" / "analysis.json").read_text())
    fs, ss = full["summary"], a["summary"]
    near = lambda x, y, tol: abs(x - y) <= max(3, tol * y)  # noqa: E731  a sample estimates; it must land near the full count, not at a fraction of it
    got = {"open": (ss["open"], fs["open"]), "vulnerability tickets": (ss["vuln"]["n"], fs["vuln"]["n"]), "offboarding tickets": (ss["offboarding"]["n"], fs["offboarding"]["n"]),
           "stale": (ss["stale"], fs["stale"])}
    check("sampled run: open, vulnerability, offboarding and stale counts are extrapolated, not raw sample counts", all(near(x, y, 0.5) for x, y in got.values()), got)
    check("sampled run states the sample against the tickets in the window", a["coverage"]["in_window"] == 452 and a["coverage"]["missing_judgements"] == 0, a["coverage"])


def jira_csv(tmp: Path):
    print("1b. Jira-style CSV (repeated Comment columns, Jira dates, a sub-task)")
    rows = [
        "Summary,Issue key,Issue id,Parent key,Issue Type,Status,Priority,Assignee,Reporter,Created,Updated,Resolved,Description,Custom field (Request Type),Comment,Comment,Parent",
        'Laptop will not boot,HELP-1,10001,,Service Request,Done,Medium,Ottilie Rushbrook,Avery Quillfeather,03/Sep/26 9:14 AM,04/Sep/26 2:03 PM,04/Sep/26 2:03 PM,"Black screen, fan spins",Get IT help,"03/Sep/26 10:00 AM;Ottilie Rushbrook;Booked a loaner","04/Sep/26 2:00 PM;Ottilie Rushbrook;Replaced the drive",',
        "Image replacement laptop,HELP-2,10002,10001,Sub-task,Done,Medium,Ottilie Rushbrook,Ottilie Rushbrook,03/Sep/26 9:30 AM,04/Sep/26 1:00 PM,04/Sep/26 1:00 PM,,,,,10001",
        "Access to the CRM,HELP-3,10003,,Service Request,Waiting for approval,Medium,,Bram Hartcastle,15/Sep/26 4:45 PM,16/Sep/26 9:00 AM,,Need CRM access,Request access,,,",
    ]
    f = tmp / "jira.csv"
    f.write_text("\n".join(rows) + "\n")
    run(SCRIPTS / "import_csv.py", "inspect", "--input", f, "--mapping", tmp / "jira-map.json")
    m = json.loads((tmp / "jira-map.json").read_text())
    check("Jira preset, both Comment columns, request type and parent mapped", m["source"] == "jira" and len(m["columns"].get("comments", [])) == 2
          and m["columns"].get("request_type") == ["Custom field (Request Type)"] and m["columns"].get("parent") == ["Parent"] and m["columns"].get("alt_id") == ["Issue id"], m["columns"])
    run(SCRIPTS / "import_csv.py", "run", "--input", f, "--mapping", tmp / "jira-map.json", "--out", tmp / "jira-events.jsonl", "--timezone", "Europe/London")
    ev = {json.loads(l)["id"]: json.loads(l) for l in (tmp / "jira-events.jsonl").read_text().splitlines()}
    check("Jira dates parsed in the given timezone", ev["HELP-1"]["created_at"] == "2026-09-03T09:14:00+01:00", ev["HELP-1"]["created_at"])
    check("sub-task rolls into its parent; open ticket stays open", ev["HELP-2"]["extra"]["parent_key"] == "HELP-1" and ev["HELP-3"]["resolved_at"] is None)
    check("both comments kept for classification", "Booked a loaner" in ev["HELP-1"]["thread_text"] and "Replaced the drive" in ev["HELP-1"]["thread_text"])


def servicenow(tmp: Path):
    print("1c. ServiceNow: several tables, journal cells, status history")
    d = tmp / "snow"
    d.mkdir()
    team = ["Ottilie Rushbrook", "Tobias Kettleby"]
    def journal(*entries):
        return "\n\n".join(f"{ts} - {who} ({kind})\n{text}" for ts, who, kind, text in entries)
    inc = [["number", "sys_id", "short_description", "description", "caller_id", "opened_by", "assigned_to", "assignment_group", "opened_at", "resolved_at",
            "sys_updated_on", "state", "hold_reason", "category", "contact_type", "reassignment_count", "comments_and_work_notes"]]
    for i in range(6):
        who = team[i % 2]
        inc.append([f"INC001000{i}", f"sys{i}", "Cannot open the finance share", "Access denied on the month-end folder", f"Avery Quill{i}", f"Avery Quill{i}", who, "Service Desk",
                    f"2026-09-0{i + 1} 09:00:00", f"2026-09-0{i + 2} 15:00:00", f"2026-09-0{i + 2} 15:00:00", "Closed", "", "Access", "Self-service", "1",
                    journal((f"2026-09-0{i + 1} 09:30:00", who, "Work notes", "Asked the site owner to confirm the access level needed for this folder."),
                            (f"2026-09-0{i + 1} 16:00:00", f"Avery Quill{i}", "Additional comments", "Any update? I need this for month end."),
                            (f"2026-09-0{i + 2} 14:50:00", who, "Additional comments", "Access granted, please sign out and back in to pick it up."))])
    inc.append(["INC0010009", "sys9", "Disk space warning on SRV-APP-01", "Volume D above 90%", "Event Management", "system", "", "Operations",
                "2026-09-03 02:00:00", "", "2026-09-03 02:00:00", "New", "", "Infrastructure", "Monitoring", "0", ""])
    ritm = [["number", "short_description", "request", "cat_item", "opened_by", "assigned_to", "opened_at", "closed_at", "sys_updated_on", "state", "approval", "stage", "work_notes", "comments"],
            ["RITM0020001", "Access to the CRM", "REQ0030001", "Application access", "Front Desk", "Tobias Kettleby", "2026-09-05 10:00:00", "2026-09-09 11:00:00", "2026-09-09 11:00:00",
             "Closed Complete", "Approved", "Completed", journal(("2026-09-05 10:20:00", "Tobias Kettleby", "Work notes", "Sent to the application owner for approval, waiting on them.")), ""]]
    req = [["number", "requested_for", "opened_by"], ["REQ0030001", "Bram Hartcastle", "Front Desk"]]
    task = [["number", "short_description", "request_item", "assigned_to", "opened_at", "closed_at", "state", "work_notes"],
            ["SCTASK0040001", "Grant CRM role", "RITM0020001", "Ottilie Rushbrook", "2026-09-08 09:00:00", "2026-09-09 10:30:00", "Closed Complete",
             journal(("2026-09-09 10:30:00", "Ottilie Rushbrook", "Work notes", "Role granted in the CRM admin console and confirmed with the user."))]]
    metric = [["definition", "id", "value", "start", "end"],
              ["Incident State Duration", "Incident: INC0010000", "New", "2026-09-01 09:00:00", "2026-09-01 09:30:00"],
              ["Incident State Duration", "Incident: INC0010000", "On Hold", "2026-09-01 09:30:00", "2026-09-02 14:45:00"],
              ["Incident State Duration", "Incident: INC0010000", "Resolved", "2026-09-02 14:45:00", ""],
              ["Assigned to Duration", "Incident: INC0010000", "Tobias Kettleby", "2026-09-01 09:10:00", "2026-09-01 09:25:00"],
              ["Assigned to Duration", "Incident: INC0010000", "Ottilie Rushbrook", "2026-09-01 09:25:00", ""]]
    import csv as _csv
    for name, rows in (("incident", inc), ("sc_req_item", ritm), ("sc_request", req), ("sc_task", task), ("metric_instance", metric)):
        with (d / f"{name}.csv").open("w", newline="") as fh:
            _csv.writer(fh).writerows(rows)
    out = run(SCRIPTS / "import_servicenow.py", "--input", d / "incident.csv", d / "sc_req_item.csv", d / "sc_request.csv", d / "sc_task.csv",
              "--history", d / "metric_instance.csv", "--out", tmp / "snow.jsonl", "--timezone", "America/New_York", "--responders", ",".join(team))
    ev = {json.loads(l)["id"]: json.loads(l) for l in (tmp / "snow.jsonl").read_text().splitlines()}
    e0 = ev["INC0010000"]
    kinds = [f"{t['actor_role']}/{t['kind']}" for t in e0["touches"]]
    check("incidents, requested item and catalog task imported; the REQ row is not counted", set(ev) == {f"INC001000{i}" for i in range(6)} | {"INC0010009", "RITM0020001", "SCTASK0040001"}, sorted(ev)[-3:])
    check("journal cell becomes timestamped touches with roles", "responder/work" in kinds and "requester/requester_followup" in kinds and e0["touches"][3]["at"] == "2026-09-01T09:30:00-04:00", kinds)
    check("work notes are internal, additional comments public", [t["public"] for t in e0["touches"] if t["kind"] in ("work", "requester_followup")] == [False, True, True])
    check("metric_instance adds status changes and a hand-off", sum(t["kind"] == "status" for t in e0["touches"]) == 3 and any(t["kind"] == "handoff" and "Ottilie" in t["text"] for t in e0["touches"]))
    check("catalog task rolls into its requested item", ev["SCTASK0040001"]["extra"]["parent_key"] == "RITM0020001")
    check("requested item takes 'requested for' from its request, and closed state gives a resolved date", ev["RITM0020001"]["requester"]["display"] == "Bram Hartcastle" and ev["RITM0020001"]["resolved_at"])
    check("monitoring channel marks a machine-opened ticket", ev["INC0010009"]["extra"]["reporter_is_automated"] and not e0["extra"]["reporter_is_automated"])
    check("importer reports journal and status coverage", "journal history: 8/9" in out and "status and assignment history: 1/9" in out, [l for l in out.splitlines() if "history" in l])
    # through the cost model: full-mode measures appear, and ServiceNow waiting states are used
    cls = tmp / "snow-cls"
    cls.mkdir()
    with (cls / "out_000.jsonl").open("w") as fh:
        for k, e in ev.items():
            if e["extra"]["parent_key"]:
                continue
            machine = e["extra"]["reporter_is_automated"]
            fh.write(json.dumps({"id": k, "origin": "system_alert" if machine else "human_ask", "theme": "noise" if machine else "access_permissions",
                                 "sub_theme": "informational_alert" if machine else "sharepoint_folder_access", "blocking": "none" if machine else "full",
                                 "direct_minutes": 2 if machine else 15, "criticality": 1 if machine else 4, "third_party_needed": not machine, "chase_touches": 0, "confidence": 0.9}) + "\n")
    out = run(SCRIPTS / "cost_model.py", "--events", tmp / "snow.jsonl", "--classify", cls, "--out", tmp / "snow-analysis", "--timezone", "America/New_York", "--as-of", "2026-09-30")
    a = json.loads((tmp / "snow-analysis" / "analysis.json").read_text())
    rows = {json.loads(l)["id"]: json.loads(l) for l in (tmp / "snow-analysis" / "events_scored.jsonl").read_text().splitlines()}
    check("not lite: sessions, people and a requester reminder are measured", not a["lite"] and rows["INC0010000"]["work_sessions"] >= 2 and rows["INC0010000"]["participants"] >= 2 and rows["INC0010000"]["req_chases"] == 1,
          {k: rows["INC0010000"][k] for k in ("work_sessions", "participants", "req_chases")})
    check("On Hold counts as waiting on others (ServiceNow defaults)", rows["INC0010000"]["stall_third_party_bh"] > 8 and "On Hold" in a["assumptions"]["third_party_states"], rows["INC0010000"]["stall_third_party_bh"])
    check("catalog task's work counts toward its requested item", rows["RITM0020001"]["subtasks"] == 1 and "SCTASK0040001" not in rows)
    run(SCRIPTS / "build_report.py", "--analysis", tmp / "snow-analysis", "--out", tmp / "snow-report.html")
    # journal only (no --history): partial mode is said, not silently zero
    run(SCRIPTS / "import_servicenow.py", "--input", d / "incident.csv", "--out", tmp / "snow2.jsonl", "--timezone", "America/New_York", "--responders", ",".join(team))
    out = run(SCRIPTS / "cost_model.py", "--events", tmp / "snow2.jsonl", "--classify", cls, "--out", tmp / "snow2-analysis", "--timezone", "America/New_York", "--as-of", "2026-09-30")
    a2 = json.loads((tmp / "snow2-analysis" / "analysis.json").read_text())
    run(SCRIPTS / "build_report.py", "--analysis", tmp / "snow2-analysis", "--out", tmp / "snow2-report.html")
    html = (tmp / "snow2-report.html").read_text()
    check("journal without status history: waiting on others is reported as not computable", a2["no_status_history"] and a2["headline"]["waited_on_others"] is None and "PARTIAL" in out and "without status history" in html)
    # facts learned from a real instance: Guest openers are people; audit logs each change twice and names logins
    inc2 = [inc[0] + ["sys_id2"]] + [r + [""] for r in inc[1:3]]
    inc2[1][inc[0].index("opened_by")] = "Guest"
    inc2[1][inc[0].index("hold_reason")] = "(2)"
    inc2[1][inc[0].index("state")] = "On Hold"
    audit = [["documentkey", "tablename", "fieldname", "oldvalue", "newvalue", "user", "sys_created_on"],
             ["sys0", "incident", "state", "1", "2", "ottilie.rushbrook", "2026-09-01 09:20:00"], ["sys0", "incident", "incident_state", "1", "2", "ottilie.rushbrook", "2026-09-01 09:20:00"],
             ["sys0", "incident", "assigned_to", "", "abc", "ottilie.rushbrook", "2026-09-01 09:21:00"]]
    for name, rows in (("incident2", inc2), ("sys_audit", audit)):
        with (d / f"{name}.csv").open("w", newline="") as fh:
            _csv.writer(fh).writerows(rows)
    run(SCRIPTS / "import_servicenow.py", "--input", d / "incident2.csv", "--history", d / "sys_audit.csv", "--out", tmp / "snow4.jsonl", "--timezone", "America/New_York", "--responders", ",".join(team))
    e4 = json.loads((tmp / "snow4.jsonl").read_text().splitlines()[0])
    hist = [(t["kind"], t["actor"]["display"], t["actor_role"]) for t in e4["touches"] if t["kind"] in ("status", "handoff")]
    check("Guest opener is a person; unlabelled hold reason is tidied", not e4["extra"]["reporter_is_automated"] and e4["extra"]["status"] == "On Hold (2)", e4["extra"]["status"])
    check("sys_audit: one status per change, login matched to the team member", hist == [("status", "Ottilie Rushbrook", "responder"), ("handoff", "Ottilie Rushbrook", "responder")], hist)
    # Table API JSON with display_value=all: raw UTC dates, displayed names
    api = {"result": [{"number": {"display_value": "INC0099001", "value": "INC0099001"}, "short_description": {"display_value": "VPN drops", "value": "VPN drops"},
                       "caller_id": {"display_value": "Calla Brindle", "value": "abc123"}, "opened_at": {"display_value": "09/10/2026 05:00:00 AM", "value": "2026-09-10 09:00:00"},
                       "state": {"display_value": "In Progress", "value": "2"}}]}
    (d / "api.json").write_text(json.dumps(api))
    run(SCRIPTS / "import_servicenow.py", "--input", d / "api.json", "--out", tmp / "snow3.jsonl", "--timezone", "America/New_York")
    e = json.loads((tmp / "snow3.jsonl").read_text().splitlines()[0])
    check("Table API JSON: raw UTC date and display name are used", e["created_at"] == "2026-09-10T09:00:00+00:00" and e["requester"]["display"] == "Calla Brindle", (e["created_at"], e["requester"]["display"]))


def servicenow_sample(tmp: Path):
    print("1e. ServiceNow sample set end to end (stored classifications)")
    d, w = SKILL / "assets" / "sample" / "servicenow", tmp / "snow-sample"
    out = run(SCRIPTS / "import_servicenow.py", "--input", d / "incident.csv", d / "sc_req_item.csv", d / "sc_task.csv", d / "sc_request.csv",
              "--history", d / "metric_instance.csv", "--out", w / "events.jsonl", "--timezone", "America/New_York")
    check("import: 211 tickets, journal on 176, status history on 123", "wrote 211 events" in out and "journal history: 176/211" in out and "status and assignment history: 123/211" in out)
    check("import prints record types and data quality, and keeps team names out of the printout",
          "record types: " in out and "data quality: no assignment group" in out and "names are not printed here" in out and (w / "team-members.txt").exists(), out.strip()[-300:])
    mask(w / "events.jsonl")
    run(SCRIPTS / "prepare_batches.py", "--events", w / "events.jsonl", "--out", w / "classify", "--profile", "chat")
    for f in (FIX / "servicenow-classify").glob("out_*.jsonl"):
        shutil.copy(f, w / "classify" / f.name)
    run(SCRIPTS / "classify_status.py", "--dir", w / "classify", "--expand")
    run(SCRIPTS / "cost_model.py", "--events", w / "events.jsonl", "--classify", w / "classify", "--out", w / "analysis", "--config", d / "config.json")
    a = json.loads((w / "analysis" / "analysis.json").read_text())
    h = a["headline"]
    check("180 requests scored, 31 catalog tasks rolled up, full mode", a["counts"]["parents"] == 180 and a["counts"]["children"] == 31 and not a["lite"] and not a["no_status_history"], a["counts"])
    check("headline: 17.5 / 33 Security / IT team hours a month; 15 requests waited on others", (round(h["team_h_mo_business"], 1), round(h["team_h_mo_all"]), h["waited_on_others"]) == (17.5, 33, 15),
          (round(h["team_h_mo_business"], 1), round(h["team_h_mo_all"], 1), h["waited_on_others"]))
    run(SCRIPTS / "build_report.py", "--analysis", w / "analysis", "--out", w / "report.html")
    html = (w / "report.html").read_text()
    check("report has the coordination section and no lite or partial notice", "Concurrent workload per team member" in html and "without change history" not in html and "without status history" not in html)
    check("report shows the work by assignment group and says personal data was masked",
          "The work, by assignment group" in html and "<b>Personal data:</b>" in html and a["by_group"]["groups"] >= 2 and a["privacy"]["masked"], (a["by_group"]["groups"], a["privacy"]))
    anonymised("ServiceNow sample", w)


def jira_sample(tmp: Path):
    print("1f. Jira sample set end to end (stored classifications)")
    d, w = SKILL / "assets" / "sample" / "jira", tmp / "jira-sample"
    out = run(SCRIPTS / "import_jira_json.py", "--input", d, "--out", w / "events.jsonl", "--site-url", "https://example-holdings.atlassian.net")
    check("import: 185 issues from two page files, all with change history, request type found", "wrote 185 events" in out and "with change history: 185/185" in out and "customfield_10010" in out)
    mask(w / "events.jsonl")
    named = list(json.loads((w / "people-key.json").read_text())["people"].values())
    check("Jira: one pseudonym per person, even though the assignee field carries a display name and the person an account id", len(named) == len(set(named)), len(named) - len(set(named)))
    run(SCRIPTS / "prepare_batches.py", "--events", w / "events.jsonl", "--out", w / "classify", "--profile", "chat")
    for f in (FIX / "jira-classify").glob("out_*.jsonl"):
        shutil.copy(f, w / "classify" / f.name)
    run(SCRIPTS / "classify_status.py", "--dir", w / "classify", "--expand")
    run(SCRIPTS / "cost_model.py", "--events", w / "events.jsonl", "--classify", w / "classify", "--out", w / "analysis", "--config", d / "config.json")
    a = json.loads((w / "analysis" / "analysis.json").read_text())
    h = a["headline"]
    check("180 requests scored, 5 sub-tasks rolled up, full mode", a["counts"]["parents"] == 180 and a["counts"]["children"] == 5 and not a["lite"] and not a["no_status_history"], a["counts"])
    check("headline: 19 / 32 Security / IT team hours a month; 14 requests waited on others", (round(h["team_h_mo_business"]), round(h["team_h_mo_all"]), h["waited_on_others"]) == (19, 32, 14),
          (round(h["team_h_mo_business"], 1), round(h["team_h_mo_all"], 1), h["waited_on_others"]))
    check("rule engine actions are counted as work already done", any(v["rule_actions"] > 0 for v in a["agentic"].values()))
    run(SCRIPTS / "build_report.py", "--analysis", w / "analysis", "--out", w / "report.html")
    anonymised("Jira sample", w)
    run(SCRIPTS / "import_csv.py", "inspect", "--input", d / "jira-export.csv", "--mapping", w / "map.json")
    out = run(SCRIPTS / "import_csv.py", "run", "--input", d / "jira-export.csv", "--mapping", w / "map.json", "--out", w / "csv-events.jsonl", "--timezone", "America/New_York")
    check("the CSV form of the same project imports (lite), sub-tasks matched by issue id", "wrote 185 events" in out and "with a parent: 5" in out and "LITE MODE" in out)


def azure_devops(tmp: Path):
    print("1e. Azure DevOps importer, connector records, merge")
    who = lambda n: {"displayName": n, "uniqueName": n.lower().replace(" ", ".") + "@example.test", "id": n}  # noqa: E731
    def item(i, title, creator, assignee, state, closed=None):
        f = {"System.Id": i, "System.Title": title, "System.WorkItemType": "Issue", "System.State": state, "System.TeamProject": "IT Service Desk",
             "System.CreatedDate": f"2026-09-{i:02d}T13:00:00Z", "System.ChangedDate": f"2026-09-{i + 1:02d}T15:00:00Z", "System.CreatedBy": who(creator),
             "System.AssignedTo": who(assignee), "System.Description": "<div>Cannot open the <b>finance</b> share&nbsp;today</div>",
             "Microsoft.VSTS.Common.Priority": 2, "System.Tags": "access; finance", "System.AreaPath": "IT Service Desk\\Helpdesk"}
        if closed:
            f["Microsoft.VSTS.Common.ClosedDate"] = closed
        return {"id": i, "rev": 3, "fields": f}
    items = {i: item(i, f"Access to the finance share {i}", "Ana Ruiz", "Sam Lee", "Closed" if i < 6 else "Active", f"2026-09-{i + 1:02d}T15:00:00Z" if i < 6 else None) for i in range(1, 8)}
    items[7]["relations"] = [{"rel": "System.LinkTypes.Hierarchy-Reverse", "url": "https://x/_apis/wit/workItems/6"}]
    def updates(i):
        return [{"rev": 1, "revisedBy": who("Ana Ruiz"), "fields": {"System.State": {"newValue": "New"}, "System.ChangedDate": {"newValue": f"2026-09-{i:02d}T13:00:00Z"}}},
                {"rev": 2, "revisedBy": who("Sam Lee"), "fields": {"System.State": {"oldValue": "New", "newValue": "Waiting for approval"}, "System.AssignedTo": {"newValue": who("Sam Lee")},
                                                                  "System.ChangedDate": {"newValue": f"2026-09-{i:02d}T14:00:00Z"}}},
                {"rev": 3, "revisedBy": who("Sam Lee"), "relations": {"added": []}},
                {"rev": 4, "revisedBy": who("Sam Lee"), "revisedDate": "9999-01-01T00:00:00Z",
                 "fields": {"System.State": {"oldValue": "Waiting for approval", "newValue": "Closed"}, "System.ChangedDate": {"newValue": f"2026-09-{i + 1:02d}T15:00:00Z"}}}]
    (tmp / "ado-pages").mkdir()
    page = {"org_url": "https://dev.azure.com/acme", "project": "IT Service Desk",
            "workItems": [{**items[i], "updates": updates(i),
                           "comments": [{"commentId": 1, "text": "<div>Asked the share owner to approve</div>", "createdBy": who("Sam Lee"), "createdDate": f"2026-09-{i:02d}T14:05:00Z"}]} for i in items]}
    (tmp / "ado-pages" / "page-001.json").write_text(json.dumps(page))
    out = run(SCRIPTS / "import_azure_devops.py", "--input", tmp / "ado-pages", "--out", tmp / "ado-events.jsonl", "--responders", "Sam Lee")
    ev = {json.loads(l)["id"]: json.loads(l) for l in (tmp / "ado-events.jsonl").read_text().splitlines()}
    e = ev["1"]
    kinds = [t["actor_role"] + "/" + t["kind"] for t in e["touches"]]
    check("7 work items import in full mode", len(ev) == 7 and "with status history: 7/7" in out and e["source"] == "azure_devops" and e["extra"]["lite"] is False, out[-300:])
    check("creation revision skipped; status, hand-off, comment and close become touches", kinds == ["responder/status", "responder/handoff", "responder/work", "responder/status"], kinds)
    check("HTML stripped, requester and team member told apart, closed date and link read",
          e["body"] == "Cannot open the finance share today" and e["requester"]["display"] == "Ana Ruiz" and [p["display"] for p in e["responders"]] == ["Sam Lee"]
          and e["resolved_at"].startswith("2026-09-02T15:00") and e["raw_ref"] == "https://dev.azure.com/acme/IT%20Service%20Desk/_workitems/edit/1", e["raw_ref"])
    check("default priority 2 is not read as high; parent link read; open item stays open",
          e["extra"]["priority"] == "priority 2" and ev["7"]["extra"]["parent_key"] == "6" and ev["7"]["resolved_at"] is None)

    recs = [{"id": f"INC{i}", "summary": "VPN drops", "created": f"2026-09-0{i}T09:00:00", "status": "Closed", "requester": {"name": "Ana Ruiz", "department": "Finance"}, "assignee": "Sam Lee",
             "comments": [{"at": f"2026-09-0{i}T10:00:00-04:00", "author": "Sam Lee", "text": "Looking", "internal": True}],
             "history": [{"at": f"2026-09-0{i}T11:00:00-04:00", "author": "Sam Lee", "field": "status", "from": "New", "to": "Closed"}]} for i in range(1, 7)]
    recs.append({"id": "1", "summary": "No history", "created": "2026-09-03", "requester": "Ana Ruiz"})
    recs.append({"summary": "no id", "created": "2026-09-03", "requester": "x"})
    (tmp / "pulled").mkdir()
    (tmp / "pulled" / "p1.jsonl").write_text("\n".join(json.dumps(r) for r in recs))
    out = run(SCRIPTS / "import_records.py", "--input", tmp / "pulled", "--out", tmp / "rec-events.jsonl", "--source", "servicenow", "--via", "ServiceNow connector", "--timezone", "America/New_York")
    rv = {json.loads(l)["id"]: json.loads(l) for l in (tmp / "rec-events.jsonl").read_text().splitlines()}
    r = rv["INC1"]
    check("connector records: 7 imported, 1 skipped, team discovered from internal comments", len(rv) == 7 and "1 records skipped" in out and [p["display"] for p in r["responders"]] == ["Sam Lee"], out[-300:])
    check("records: timezone applied to bare timestamps, resolved from the closing status move, department and via kept",
          r["created_at"].endswith("-04:00") and r["resolved_at"].startswith("2026-09-01T11:00") and r["extra"]["department"] == "Finance"
          and r["extra"]["source_via"] == "ServiceNow connector" and rv["1"]["extra"]["lite"] is True)
    out = run(SCRIPTS / "merge_events.py", "--inputs", tmp / "ado-events.jsonl", tmp / "rec-events.jsonl", tmp / "rec-events.jsonl", "--out", tmp / "merged.jsonl")
    mv = [json.loads(l) for l in (tmp / "merged.jsonl").read_text().splitlines()]
    ids = [m["id"] for m in mv]
    check("merge: both sources kept, the clashing id prefixed, the repeated file dropped", len(mv) == 14 and "servicenow:1" in ids and "1" in ids and "7 duplicates dropped" in out, out)



def all_samples(tmp: Path):
    print("1g. Azure DevOps sample, and all four samples merged into one report (stored classifications)")
    sys.path.insert(0, str(HERE))
    import package
    w = tmp / "all"
    out = package.build_all_samples(w)
    a = json.loads((w / "ado" / "analysis" / "analysis.json").read_text())
    h = a["headline"]
    check("Azure DevOps sample: 64 work items, full mode, 'Waiting on others' read as waiting", a["counts"]["parents"] == 64 and not a["lite"] and not a["no_status_history"] and h["waited_on_others"] == 14,
          (a["counts"], h["waited_on_others"]))
    m = json.loads((w / "analysis" / "analysis.json").read_text())
    src = {x["source"]: (x["tickets"], x["depth"]) for x in m["sources"]}
    check("merged: four sources with their depths", src == {"csv": (452, "fields"), "servicenow": (180, "full"), "jira": (180, "full"), "azure_devops": (64, "full")}, src)
    check("merged: every ticket scored once, ids kept apart", m["counts"]["parents"] == 876 and not m["lite"], m["counts"])
    parts = [json.loads((w / k / "analysis" / "analysis.json").read_text())["headline"]["team_h_mo_all"] for k in ("csv", "snow", "jira", "ado")]
    check("merged team hours match the four samples run alone to within 5% (they differ only by each sample's own window; the CSV source is scored the lite way)", abs(m["headline"]["team_h_mo_all"] - sum(parts)) < 0.05 * sum(parts),
          (round(m["headline"]["team_h_mo_all"], 1), [round(x, 1) for x in parts]))
    html = out.read_text()
    check("merged report lists all four sources, with no script-drawn charts missing", all(x in html for x in ("Azure DevOps", "Jira", "ServiceNow", "CSV")) and html.count("<svg") >= 11)


def no_network(tmp: Path):
    print("1h. the skill makes no network calls and handles no credentials")
    import ast
    deny = {"urllib", "http", "socket", "ssl", "requests", "httpx", "aiohttp", "ftplib", "smtplib", "poplib", "imaplib", "telnetlib", "xmlrpc", "socketserver",
            "asyncio", "subprocess", "multiprocessing", "ctypes", "pickle", "marshal", "shelve", "webbrowser", "importlib", "runpy", "pty"}
    calls = {"eval", "exec", "compile", "__import__"}
    bad = []
    for f in sorted(SCRIPTS.glob("*.py")):
        for node in ast.walk(ast.parse(f.read_text(), filename=f.name)):
            mods = []
            if isinstance(node, ast.Import):
                mods = [x.name for x in node.names]
            elif isinstance(node, ast.ImportFrom):
                mods = [node.module or ""]
            hit = [m for m in mods if m.split(".")[0] in deny and m != "urllib.parse"]  # urllib.parse only takes strings apart
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in calls:
                hit.append(node.func.id + "()")
            if isinstance(node, ast.Attribute) and node.attr in ("environ", "getenv", "system", "popen", "putenv"):
                hit.append("os." + node.attr)
            bad += [f"{f.name}:{node.lineno} {h}" for h in hit]
    check("no script imports a network, subprocess or code-loading module, calls eval/exec, or reads the environment (checked on the syntax tree)", not bad, bad[:6])


def guards(tmp: Path, w: Path):
    print("1i. guards: script in a label, click minutes, orphaned parents, missing judgements, config, timezone")
    cfg = SKILL / "assets" / "sample" / "config.json"
    # a sub-theme written by the classifier from ticket text must not reach the page as markup
    g = tmp / "guard"
    shutil.copytree(w / "classify", g / "classify")
    for name, payload in (("out_001.jsonl", "<script>alert(1)</script>"), ("out_002.jsonl", "<img src=x onerror=alert(2)>")):
        f = g / "classify" / name  # a whole batch, so the label is large enough to reach the ranking, the charts and the cards
        rows = [{**json.loads(l), "sub_theme": payload} for l in f.read_text().splitlines() if l.strip()]
        f.write_text("".join(json.dumps(r) + "\n" for r in rows))
    code, out = fails(SCRIPTS / "classify_status.py", "--dir", g / "classify")
    check("status rejects a sub-theme that is not lower-case letters, digits and underscores", code == 1 and "sub_theme=" in out, out.strip()[-160:])
    run(SCRIPTS / "cost_model.py", "--events", w / "events.jsonl", "--classify", g / "classify", "--out", g / "analysis", "--config", cfg)
    for flag in ([], ["--anonymise"]):
        run(SCRIPTS / "build_report.py", "--analysis", g / "analysis", "--out", g / "report.html", *flag)
        html = (g / "report.html").read_text()
        check(f"a sub-theme carrying markup is escaped in the report{' (anonymised)' if flag else ''}",
              "<script>alert" not in html and "<img src=x" not in html and "&lt;script&gt;alert(1)" in html and "&lt;img src=x" in html,
              (html.count("<script>alert"), html.count("<img src=x"), html.count("&lt;script&gt;alert(1)"), html.count("&lt;img src=x")))

    # the 'after' team hours keep the click minutes (method section 11): one sub-request recomputed by hand from the scored tickets
    jw = tmp / "jira-sample"
    a = json.loads((jw / "analysis" / "analysis.json").read_text())
    A, months = a["assumptions"], a["months"]
    ev = [json.loads(l) for l in (jw / "analysis" / "events_scored.jsonl").read_text().splitlines()]
    human = [e for e in ev if e["origin"] == "human_ask"]
    sub = max({e["sub_theme"] for e in human}, key=lambda s: sum(e["click_sessions"] + e["step_closes"] for e in human if e["sub_theme"] == s))
    mine = [e for e in human if e["sub_theme"] == sub]
    clicks = sum((e["click_sessions"] + e["step_closes"]) * A["click_min"] for e in mine)
    tier = a["tier_by_sub"].get(sub) or a["tier_by_theme"].get(mine[0]["theme"]) or "propose_approve"
    keep = 1 - A["upside_tiers"][tier]["sessions"] * A["upside_factor_by_origin"]["human_ask"]
    want = (sum(e["direct_min"] + e["switch_min"] for e in mine) * keep + clicks) / 60 / months
    row = a["tables"]["human"]["sub_theme"][sub]
    check(f"after hours for '{sub}' = (direct + switching) x {keep:.2f} kept + {clicks:.0f} click minutes untouched",
          clicks > 0 and abs(row["after_team_h_mo"] - want) < 1e-6 and row["after_team_h_mo"] >= clicks / 60 / months, (round(row["after_team_h_mo"], 4), round(want, 4), tier))

    # a Jira issue whose parent is outside the export is counted alone, not dropped
    j = tmp / "jira-orphan"
    j.mkdir()
    person = lambda n: {"accountId": "u-" + n.lower().replace(" ", "-"), "displayName": n, "accountType": "atlassian"}  # noqa: E731
    def issue(key, summary, parent=None, itype="Service Request"):
        f = {"summary": summary, "description": summary, "issuetype": {"name": itype}, "status": {"name": "Resolved", "statusCategory": {"key": "done"}},
             "created": "2026-09-03T09:00:00.000-0400", "updated": "2026-09-04T09:00:00.000-0400", "resolutiondate": "2026-09-04T09:00:00.000-0400",
             "reporter": person("Avery Quillfeather"), "assignee": person("Ottilie Rushbrook"), "comment": {"comments": []}}
        if parent:
            f["parent"] = {"key": parent}
        return {"id": key.split("-")[1], "key": key, "fields": f}
    (j / "page.json").write_text(json.dumps({"issues": [issue("HELP-1", "New starter laptop"), issue("HELP-2", "Image the laptop", "HELP-1", "Sub-task"),
                                                        issue("HELP-3", "Access to the finance share", "PLAT-900"), issue("HELP-4", "Old sub-task, parent before the window", "HELP-0", "Sub-task")]}))
    out = run(SCRIPTS / "import_jira_json.py", "--input", j, "--out", j / "events.jsonl", "--responders", "Ottilie Rushbrook")
    pk = {json.loads(l)["id"]: json.loads(l)["extra"]["parent_key"] for l in (j / "events.jsonl").read_text().splitlines()}
    check("Jira: a parent outside the export is dropped and said so; a parent inside it still holds its sub-task",
          pk == {"HELP-1": None, "HELP-2": "HELP-1", "HELP-3": None, "HELP-4": None} and "2 issues have a parent that is not in this export" in out, pk)
    mask(j / "events.jsonl")
    out = run(SCRIPTS / "prepare_batches.py", "--events", j / "events.jsonl", "--out", j / "classify")
    ids = {json.loads(l)["id"] for b in (j / "classify").glob("batch_*.jsonl") for l in b.read_text().splitlines() if l.strip()}
    check("Jira: the two tickets with outside parents are sent for classification", {"HELP-3", "HELP-4"} <= ids and "HELP-2" not in ids, sorted(ids))

    # a missing judgement stops the cost model; --allow-partial computes and the report says what is missing
    m = tmp / "missing"
    shutil.copytree(w / "classify", m / "classify")
    f = m / "classify" / "out_002.jsonl"
    f.write_text("\n".join(f.read_text().splitlines()[3:]) + "\n")
    code, out = fails(SCRIPTS / "cost_model.py", "--events", w / "events.jsonl", "--classify", m / "classify", "--out", m / "analysis", "--config", cfg)
    check("cost model stops when tickets in the batches have no judgement", code != 0 and "3 tickets in the batches have no judgement" in out and not (m / "analysis" / "analysis.json").exists(), out.strip()[-160:])
    run(SCRIPTS / "cost_model.py", "--events", w / "events.jsonl", "--classify", m / "classify", "--out", m / "analysis", "--config", cfg, "--allow-partial")
    cov = json.loads((m / "analysis" / "analysis.json").read_text())["coverage"]
    run(SCRIPTS / "build_report.py", "--analysis", m / "analysis", "--out", m / "report.html")
    html = (m / "report.html").read_text()
    check("--allow-partial computes, and the report says 449 of 452 classified and what is left out",
          cov == {"in_window": 452, "classified": 449, "missing_judgements": 3} and "449 of 452 requests and tickets in the window classified" in html and "<b>Incomplete:</b> 3 tickets" in html, cov)
    e = tmp / "empty"
    (e / "classify").mkdir(parents=True)
    code, out = fails(SCRIPTS / "cost_model.py", "--events", w / "events.jsonl", "--classify", e / "classify", "--out", e / "analysis", "--config", cfg)
    check("cost model stops when nothing is classified", code != 0 and "no classified tickets" in out and not (e / "analysis" / "analysis.json").exists())

    # family judgements: one valid row per family; old judgements are not reused after a new import
    fam = tmp / "families"
    shutil.copytree(w / "classify", fam / "classify")
    (fam / "classify" / "out_family_members.jsonl").unlink()
    fo = fam / "classify" / "out_families.jsonl"
    lines = fo.read_text().splitlines()
    fo.write_text("\n".join(lines[2:]) + "\n")
    code, out = fails(SCRIPTS / "classify_status.py", "--dir", fam / "classify", "--expand")
    check("status stops when a family has no judgement, and expands nothing", code == 1 and "2 families missing" in out and not (fam / "classify" / "out_family_members.jsonl").exists(), out.strip()[-160:])
    bad = json.loads(lines[0]); bad.pop("origin")
    fo.write_text("\n".join([json.dumps(bad)] + lines[1:]) + "\n")
    code, out = fails(SCRIPTS / "classify_status.py", "--dir", fam / "classify", "--expand")
    check("status stops on a family judgement with no origin", code == 1 and "origin=None" in out, out.strip()[-160:])
    code, out = fails(SCRIPTS / "prepare_batches.py", "--events", w / "events.jsonl", "--out", fam / "classify")
    check("prepare refuses to run over existing judgements", code != 0 and "already holds judgements" in out and fo.exists())
    run(SCRIPTS / "prepare_batches.py", "--events", w / "events.jsonl", "--out", fam / "classify", "--discard-judgements")
    check("--discard-judgements clears them", not fo.exists() and not list((fam / "classify").glob("out_0*.jsonl")))

    # config: an unknown key stops the run; a partial dict keeps the other defaults
    c = tmp / "cfg"
    c.mkdir()
    base = json.loads(cfg.read_text())
    (c / "typo.json").write_text(json.dumps({**base, "hourly_rate": 120}))
    code, out = fails(SCRIPTS / "cost_model.py", "--events", w / "events.jsonl", "--classify", w / "classify", "--out", c / "a", "--config", c / "typo.json")
    check("cost model stops on a config key it does not know", code != 0 and "hourly_rate" in out and "it_hourly_rate" in out, out.strip()[-160:])
    (c / "part.json").write_text(json.dumps({**base, "blocked_fraction": {"degraded": 0.5}, "it_hourly_rate": 120}))
    run(SCRIPTS / "cost_model.py", "--events", w / "events.jsonl", "--classify", w / "classify", "--out", c / "b", "--config", c / "part.json")
    A2 = json.loads((c / "b" / "analysis.json").read_text())["assumptions"]
    check("a partial dict in config is laid over the defaults", A2["blocked_fraction"] == {"full": 1.0, "degraded": 0.5, "background": 0.1, "none": 0.0} and A2["it_hourly_rate"] == 120, A2["blocked_fraction"])

    # timezone: a name that cannot be loaded stops the run instead of becoming UTC
    code, out = fails(SCRIPTS / "import_csv.py", "run", "--input", SKILL / "assets" / "sample" / "service-desk-sample.csv", "--mapping", w / "mapping.json",
                      "--out", c / "tz.jsonl", "--timezone", "America/NewYork")
    check("an unknown timezone stops the import", code != 0 and "America/NewYork" in out and "fixed offset" in out and not (c / "tz.jsonl").exists(), out.strip()[-160:])
    (c / "tz.json").write_text(json.dumps({**base, "timezone": "America/NewYork"}))
    code, out = fails(SCRIPTS / "cost_model.py", "--events", w / "events.jsonl", "--classify", w / "classify", "--out", c / "tz", "--config", c / "tz.json")
    check("an unknown timezone stops the cost model", code != 0 and "could not be loaded" in out)
    run(SCRIPTS / "import_csv.py", "run", "--input", SKILL / "assets" / "sample" / "service-desk-sample.csv", "--mapping", w / "mapping.json", "--out", c / "tz.jsonl", "--timezone=-05:00")
    check("a fixed offset is accepted", (c / "tz.jsonl").exists())

    # the narrative the assistant wrote is scrubbed too
    name = sorted({json.loads(l)["requester"]["display"] for l in (w / "events.jsonl").read_text().splitlines()} - {""})[0]  # a pseudonym: all the assistant ever sees
    (c / "narr.json").write_text(json.dumps({"origin_note": f"Most requests come from {name}, reachable at someone@example.com."}))
    run(SCRIPTS / "build_report.py", "--analysis", w / "analysis", "--narrative", c / "narr.json", "--out", c / "narr.html", "--anonymise")
    html = (c / "narr.html").read_text()
    check("anonymised report scrubs names and addresses from the narrative", name not in html and "someone@example.com" not in html and "Most requests come from" in html, name)


def slack(tmp: Path):
    print("3. Slack importer")
    d = tmp / "slack-export"
    (d / "help").mkdir(parents=True)
    users = [{"id": "U1", "real_name": "Avery Quillfeather"}, {"id": "U2", "real_name": "Morwenna Glasswick"}, {"id": "B1", "real_name": "Workflow Bot", "is_bot": True}]
    (d / "users.json").write_text(json.dumps(users))
    msgs = [
        {"ts": "1790000000.000100", "user": "U1", "text": "Can't get into the expense system, says no access", "thread_ts": "1790000000.000100", "reply_count": 3},
        {"ts": "1790000300.000200", "user": "B1", "bot_id": "B1", "text": "Ticket logged", "thread_ts": "1790000000.000100"},
        {"ts": "1790003600.000300", "user": "U2", "text": "Requested approval from the finance system owner, will update you", "thread_ts": "1790000000.000100"},
        {"ts": "1790090000.000400", "user": "U1", "text": "Any update on this?", "thread_ts": "1790000000.000100"},
        {"ts": "1790100000.000500", "user": "U2", "text": "Granted, sign out and in again", "thread_ts": "1790000000.000100"},
        {"ts": "1790200000.000600", "user": "U1", "text": "<@U2> joined", "subtype": "channel_join"},
        {"ts": "1790300000.000700", "user": "U1", "text": "How do I book the big meeting room?"},
    ]
    (d / "help" / "2026-09-21.json").write_text(json.dumps(msgs))
    run(SCRIPTS / "import_slack.py", "--export-dir", d, "--channel", "help", "--out", tmp / "slack.jsonl", "--responders", "Morwenna Glasswick")
    ev = [json.loads(l) for l in (tmp / "slack.jsonl").read_text().splitlines()]
    roles = [t["actor_role"] + "/" + t["kind"] for t in ev[0]["touches"]]
    check("two requests, join notice skipped", len(ev) == 2, len(ev))
    check("touch roles: bot, responder work, requester follow-up, responder work", roles == ["bot/work", "responder/work", "requester/requester_followup", "responder/work"], roles)
    check("resolved at last reply; unanswered stays open", ev[0]["resolved_at"] is not None and ev[1]["resolved_at"] is None)


def privacy_and_types(tmp: Path):
    print("1j. masking credentials and personal data; ServiceNow record types; the by-group view, team label and business case")
    d = tmp / "mask"
    d.mkdir()
    head = "number,sys_class_name,short_description,description,caller_id,caller_id.department,opened_by,assigned_to,assignment_group,opened_at,closed_at,state,priority,comments_and_work_notes"
    rows = [
        'INC0090001,Incident,VPN fails for Wren Ashdown,"My password is Summer2024! and my phone is (555) 123-4567, email wren.ashdown@example.test",Wren Ashdown,Finance,Wren Ashdown,Tobin Marsh,Service Desk,2026-09-01 09:00:00,2026-09-01 12:00:00,Closed,3 - Moderate,"2026-09-01 10:00:00 - Tobin Marsh (Work notes)\nReset it; temp pwd: Xk9#2pq. Server=db1;Password=P@ssw0rd!; card 4111 1111 1111 1111, SSN 123-45-6789, host 10.0.4.17, dob: 04/12/1985"',
        'SIR0090002,Security Incident,Phishing email reported by Wren Ashdown,"Token ghp_abcdefghijklmnopqrstuvwxyz0123456789AB was pasted in chat",Wren Ashdown,Finance,Wren Ashdown,Tobin Marsh,Security Operations,2026-09-02 09:00:00,,In Progress,2 - High,',
        'VIT0090003,Vulnerable Item,Critical OpenSSL finding on app servers,Remediate,Scanner Automation,,system,Ines Calloway,Vulnerability Management,2026-09-03 09:00:00,,Open,1 - Critical,',
        'TOL0090004,Transfer Order Line Task,Ship laptop stock to the Leeds office,,Ines Calloway,,Ines Calloway,,,2026-09-04 09:00:00,,Open,4 - Low,',
        'FOT0090005,Follow On Task,Follow up on the access review,,Tobin Marsh,,Tobin Marsh,Tobin Marsh,Service Desk,2026-09-05 09:00:00,,Open,4 - Low,',
    ]
    (d / "task.csv").write_text(head + "\n" + "\n".join(rows) + "\n")
    out = run(SCRIPTS / "import_servicenow.py", "--input", d / "task.csv", "--out", d / "events.jsonl", "--timezone", "America/New_York", "--responders", "Tobin Marsh,Ines Calloway")
    ev = {json.loads(l)["id"]: json.loads(l) for l in (d / "events.jsonl").read_text().splitlines()}
    check("record type read from the Task type column: security incident, vulnerable item, an unknown type named, procurement flagged",
          ev["SIR0090002"]["extra"]["issue_type"] == "security incident" and ev["VIT0090003"]["extra"]["issue_type"] == "vulnerable item"
          and "does not know: " in out and "follow on task" in out and "probably not the team's work" in out and "transfer order line task" in out, out.strip()[-400:])
    check("the team list goes to a file, not the printout", "Tobin Marsh" not in out and "Tobin Marsh" in (d / "team-members.txt").read_text())
    out = run(SCRIPTS / "import_servicenow.py", "--input", d / "task.csv", "--out", d / "events.jsonl", "--timezone", "America/New_York",
              "--responders", "Tobin Marsh,Ines Calloway", "--exclude-types", "Transfer Order Line Task")
    check("--exclude-types leaves a record type out and says so", "left out with --exclude-types: transfer order line task (1)" in out and "wrote 4 events" in out, out.strip()[-300:])
    raw = (d / "events.jsonl").read_text()
    out = run(SCRIPTS / "redact_events.py", "--events", d / "events.jsonl")
    masked = (d / "events.jsonl").read_text()
    secrets_ = ["Summer2024!", "Xk9#2pq", "P@ssw0rd!", "ghp_abcdefghijklmnopqrstuvwxyz0123456789AB", "4111 1111 1111 1111", "123-45-6789", "10.0.4.17", "04/12/1985",
                "(555) 123-4567", "wren.ashdown@example.test", "Wren Ashdown", "Tobin Marsh", "Ines Calloway", "Wren"]
    check("every credential, personal detail and name in the tickets is in the raw import", all(x in raw for x in secrets_), [x for x in secrets_ if x not in raw])
    check("none of them survives masking", not [x for x in secrets_ if x in masked], [x for x in secrets_ if x in masked])
    e = {json.loads(l)["id"]: json.loads(l) for l in masked.splitlines()}["INC0090001"]
    check("placeholders say what was there, and the meaning of the ticket is kept",
          all(x in json.dumps(e) for x in ("[CREDENTIAL]", "[PHONE]", "[CARD NUMBER]", "[ID NUMBER]", "[IP ADDRESS]", "[DATE OF BIRTH]")) and e["summary"].startswith("VPN fails for person_"), e["summary"])
    m = {json.loads(l)["id"]: json.loads(l) for l in masked.splitlines()}
    check("a person keeps one pseudonym everywhere; system accounts keep their names",
          e["requester"]["display"] == m["SIR0090002"]["requester"]["display"] and e["requester"]["display"] in e["summary"]
          and m["VIT0090003"]["requester"]["display"] == "Scanner Automation" and "masked 4 events" in out, (e["requester"], m["VIT0090003"]["requester"]))
    key = json.loads((d / "people-key.json").read_text())
    check("the key file maps pseudonyms back for local lookup only", key["people"].get(e["requester"]["display"]) == "Wren Ashdown" and "never share" in key["note"])
    again = run(SCRIPTS / "redact_events.py", "--events", d / "events.jsonl")
    check("masking twice changes nothing", "already masked" in again and (d / "events.jsonl").read_text() == masked)
    shutil.copy(d / "events.jsonl", d / "mixed.jsonl")
    with (d / "mixed.jsonl").open("a") as fh:
        fh.write(raw.splitlines()[0] + "\n")
    code, out = fails(SCRIPTS / "redact_events.py", "--events", d / "mixed.jsonl")
    check("a file mixing masked and unmasked events is refused", code != 0 and "mixes masked and unmasked" in out)
    run(SCRIPTS / "import_csv.py", "inspect", "--input", d / "task.csv", "--mapping", d / "map.json")
    insp = run(SCRIPTS / "import_csv.py", "inspect", "--input", d / "task.csv", "--mapping", d / "map.json")
    check("the CSV inspect printout shows no person's name and masks sample text", not [x for x in ("Wren Ashdown", "Tobin Marsh", "Summer2024!") if x in insp], insp[:300])

    w = tmp / "snow-sample"  # from servicenow_sample(): group view, team label, business case
    cfg = json.loads((SKILL / "assets" / "sample" / "servicenow" / "config.json").read_text())
    (d / "label.json").write_text(json.dumps({**cfg, "team_label": "Security, IT and digital teams"}))
    run(SCRIPTS / "cost_model.py", "--events", w / "events.jsonl", "--classify", w / "classify", "--out", d / "analysis", "--config", d / "label.json")
    run(SCRIPTS / "build_report.py", "--analysis", d / "analysis", "--out", d / "label.html")
    html = (d / "label.html").read_text()
    check("team_label renames the measured team in the report and keeps the assessment's title",
          "Security, IT and digital teams hours" in html and "Security / IT team hours" not in html and "<h1>Security / IT Team Workload Assessment</h1>" in html)
    a = json.loads((w / "analysis" / "analysis.json").read_text())
    g = a["by_group"]
    scored = [json.loads(l) for l in (w / "analysis" / "events_scored.jsonl").read_text().splitlines()]
    with_group = sum(1 for r in scored if r["group"])
    check("by-group view: every scored ticket with a group is counted once, and the team hours add up",
          abs(sum(r["n_mo"] for r in g["rows"]) * a["months"] - with_group) < 0.5 and g["groups"] >= 2
          and abs(sum(r["team_h_mo"] for r in g["rows"]) - sum(r["team_min"] for r in scored if r["group"]) / 60 / a["months"]) < 0.01, (with_group, g["groups"]))
    out = run(SCRIPTS / "build_business_case.py", "--analysis", w / "analysis", "--out", d / "business-case.md")
    bc = (d / "business-case.md").read_text()
    pri = a["summary"]["priorities"]
    check("business case: every priority in the table, figures from the analysis, an investment table to fill in, no person named",
          all(p["name"][:1].upper() + p["name"][1:] in bc for p in pri) and f"{a['headline']['team_h_mo_all']:,.0f} Security / IT team hours a month" in bc
          and "## Investment" in bc and "| **Total** | | |" in bc and not [n for n in people(w / "events.jsonl") if n in bc], out.strip())
    check("business case keeps the vocabulary: no 'AI', no 'automation' for what agents do, no headcount removed",
          " AI " not in bc and "automat" not in bc.lower() and "no headcount is removed" in bc)


def masking_edges(tmp: Path):
    print("1k. a person on a machine-channel ticket stays a person; credential spellings")
    d = tmp / "edges"
    d.mkdir()
    head = "number,sys_class_name,short_description,description,caller_id,opened_by,assigned_to,assignment_group,opened_at,closed_at,state,contact_type,comments_and_work_notes"
    name = "Marlow Fenwick"
    rows = [
        f'INC0100001,Incident,Risky sign-in alert for {name},Sign-in from a new country for {name},{name},system,Tobin Marsh,Security Operations,2026-09-01 02:00:00,2026-09-01 09:00:00,Closed,Monitoring,',
        f'INC0100002,Incident,{name} here: my laptop died,{name} says the screen is black,{name},{name},Tobin Marsh,Service Desk,2026-09-02 09:00:00,2026-09-02 12:00:00,Closed,Phone,',
        f'INC0100003,Incident,Phone line check for {name},Called {name} back,{name},{name},Tobin Marsh,Service Desk,2026-09-03 09:00:00,2026-09-03 12:00:00,Closed,Phone,',
        'INC0100004,Incident,Disk warning on SRV-APP-02,Volume D above 90%,Alert Automation,system,,Operations,2026-09-04 02:00:00,,New,Monitoring,',
        'INC0100005,Incident,Login help,"pw: Xk9#2pq and password: sunshine, passphrase is correct horse battery staple",Tobin Marsh,Tobin Marsh,Tobin Marsh,Service Desk,2026-09-05 09:00:00,2026-09-05 10:00:00,Closed,Phone,',
        'INC0100007,Incident,New account,"Account created.\nUsername: jdoe\nPassword:\nSummer2024!\nPlease change at first login",Tobin Marsh,Tobin Marsh,Tobin Marsh,Service Desk,2026-09-07 09:00:00,2026-09-07 10:00:00,Closed,Phone,"2026-09-07 09:30:00 - Tobin Marsh (Work notes)\nTemp password =\nhunter2\nsent by SMS\n\nPassphrase:\nblue cheese pickle"',
        'INC0100006,Incident,Expired login,"Their password is expired and the passphrase is expired. Pin = 1234",Tobin Marsh,Tobin Marsh,Tobin Marsh,Service Desk,2026-09-06 09:00:00,2026-09-06 10:00:00,Closed,Phone,',
    ]
    (d / "task.csv").write_text(head + "\n" + "\n".join(rows) + "\n")
    run(SCRIPTS / "import_servicenow.py", "--input", d / "task.csv", "--out", d / "events.jsonl", "--timezone", "America/New_York", "--responders", "Tobin Marsh")
    raw = {json.loads(l)["id"]: json.loads(l) for l in (d / "events.jsonl").read_text().splitlines()}
    check("importer: the channel marks a ticket machine-raised, but only the caller's own identity marks the caller a bot",
          raw["INC0100001"]["extra"]["reporter_is_automated"] and not raw["INC0100001"]["requester"].get("account_type")
          and raw["INC0100004"]["requester"].get("account_type") == "bot" and not raw["INC0100002"]["extra"]["reporter_is_automated"])
    out = mask(d / "events.jsonl")
    masked_text = (d / "events.jsonl").read_text()
    m = {json.loads(l)["id"]: json.loads(l) for l in masked_text.splitlines()}
    alias = m["INC0100002"]["requester"]["display"]
    check("a person who is the caller on a Monitoring ticket and a Phone ticket is masked on both, in every field",
          name not in masked_text and "Marlow" not in masked_text and alias.startswith("person_")
          and m["INC0100001"]["requester"]["display"] == alias and m["INC0100003"]["requester"]["display"] == alias and alias in m["INC0100001"]["summary"], masked_text[:300])
    only = d / "only-machine"
    only.mkdir()
    (only / "task.csv").write_text(head + "\n" + rows[0] + "\n" + rows[3] + "\n")
    run(SCRIPTS / "import_servicenow.py", "--input", only / "task.csv", "--out", only / "events.jsonl", "--timezone", "America/New_York")
    mask(only / "events.jsonl")
    om = (only / "events.jsonl").read_text()
    check("a person named on a machine-channel ticket alone is masked too; a bot by identity keeps its name",
          name not in om and "Alert Automation" in om and "Alert Automation" not in (only / "people-key.json").read_text(), om[:200])
    run(SCRIPTS / "prepare_batches.py", "--events", d / "events.jsonl", "--out", d / "classify", "--profile", "chat")
    batches = " ".join(f.read_text() for f in (d / "classify").glob("*.jsonl"))
    check("the person's name is in no classification batch", batches and name not in batches and "Marlow" not in batches)
    a, b = m["INC0100005"], m["INC0100006"]
    leaked = [x for x in ("Xk9#2pq", "sunshine", "correct horse", "battery", "staple") if x in json.dumps(a)]
    check("pw:, password: sunshine and a multi-word passphrase are all masked, and the printout counts them", not leaked and a["body"].count("[CREDENTIAL]") == 3 and m["INC0100005"]["extra"]["redaction"]["masked"].get("credential") == 3 and "credentials: 0" not in out, (leaked, a["body"]))
    c = m["INC0100007"]
    leaked = [x for x in ("Summer2024!", "hunter2", "blue cheese") if x in json.dumps(c)]
    check("a credential on the line after its label is masked, in a description and in a journal entry, and the printout counts it",
          not leaked and c["extra"]["redaction"]["masked"].get("credential", 0) >= 3 and "Username: jdoe" in c["body"] and "Please change at first login" in c["body"], (leaked, c["body"]))
    check("'is expired' still keeps its meaning; a PIN after '=' is masked", "password is expired" in b["body"] and "passphrase is expired" in b["body"] and "1234" not in b["body"], b["body"])
    words = tmp / "words"
    words.mkdir()
    wrows = [
        'INC0200001,Incident,System check by admin,"Will reset later. Helpdesk queue is slow. Passport renewal for 2026 trip. Passport number: AB123456C. Guest wifi is down.",System Administrator,System Administrator,Tobin Marsh,Service Desk,2026-09-01 09:00:00,2026-09-01 10:00:00,Closed,Phone,',
        'INC0200002,Incident,Printer jam,Will Tanner reports a jam,Will Tanner,Will Tanner,Tobin Marsh,Service Desk,2026-09-02 09:00:00,2026-09-02 10:00:00,Closed,Phone,',
        'INC0200003,Incident,Shared mailbox full,Helpdesk@example.test is over quota,helpdesk@example.test,helpdesk@example.test,Tobin Marsh,Service Desk,2026-09-03 09:00:00,2026-09-03 10:00:00,Closed,Phone,',
    ]
    (words / "task.csv").write_text(head + "\n" + "\n".join(wrows) + "\n")
    run(SCRIPTS / "import_servicenow.py", "--input", words / "task.csv", "--out", words / "events.jsonl", "--timezone", "America/New_York", "--responders", "Tobin Marsh")
    mask(words / "events.jsonl")
    wm = {json.loads(l)["id"]: json.loads(l) for l in (words / "events.jsonl").read_text().splitlines()}
    one = wm["INC0200001"]
    check("ordinary words are left alone: a system account's name, a first name that is a word, a mailbox name, 'passport renewal'",
          one["summary"] == "System check by admin" and all(x in one["body"] for x in ("Will reset later", "Helpdesk queue is slow", "Passport renewal for 2026 trip", "Guest wifi"))
          and "AB123456C" not in one["body"] and "[ID NUMBER]" in one["body"], (one["summary"], one["body"]))
    check("the same people are still masked in full: Will Tanner and the shared mailbox's address",
          "Tanner" not in (words / "events.jsonl").read_text() and "example.test" not in (words / "events.jsonl").read_text(), wm["INC0200002"]["body"])
    keyed = json.loads((words / "people-key.json").read_text())["people"]
    check("pseudonyms are person_ and 8 hex characters", keyed and all(re.fullmatch(r"person_[0-9a-f]{8}", k) for k in keyed), list(keyed)[:2])
    many = tmp / "many"
    many.mkdir()
    (many / "task.csv").write_text(head + "\n" + "\n".join(
        f"INC03{i:05d},Incident,Help,Needs help,Caller Number{i},Caller Number{i},Tobin Marsh,Service Desk,2026-09-01 09:00:00,2026-09-01 10:00:00,Closed,Phone," for i in range(60)) + "\n")
    run(SCRIPTS / "import_servicenow.py", "--input", many / "task.csv", "--out", many / "events.jsonl", "--timezone", "America/New_York", "--responders", "Tobin Marsh")
    before = (many / "events.jsonl").read_text()
    p = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]); import redact_events as r; r.PSEUDONYM_HEX = 1; sys.argv = ['x', '--events', sys.argv[2]]; r.main()",
                        str(SCRIPTS), str(many / "events.jsonl")], capture_output=True, text=True)
    check("two people sharing a pseudonym stops the run before anything is written", p.returncode != 0 and "got the pseudonym" in p.stderr
          and (many / "events.jsonl").read_text() == before and not (many / "people-key.json").exists(), (p.stderr or p.stdout)[-200:])
    logins = tmp / "logins"
    logins.mkdir()
    desc = ("Please unlock ithompson and reset mfa for ithompson today. National insurance number QQ 12 34 56 C on file. Passport no AB 123456. Tax ID 12-3456789 and 3 copies. Driver's license number D123-ABCD-5678. ni number qq 12 34 56 c. passport no ab 123456. "
            "SSN 123 45 6789. Driver's license number D123-4567-8901. Passport for 2026 trip. Young, Grace is out")
    tail = "Tobin Marsh,Service Desk,2026-09-01 09:00:00,2026-09-01 10:00:00,Closed,Phone,"
    lrows = [f'INC0400001,Incident,Unlock,"{desc}",ithompson@example.test,ithompson@example.test,{tail}',
             f'INC0400002,Incident,Mailbox,Check helpdesk and itdesk queues,Grace Young,Grace Young,{tail}']
    (logins / "task.csv").write_text(head + "\n" + "\n".join(lrows) + "\n")
    run(SCRIPTS / "import_servicenow.py", "--input", logins / "task.csv", "--out", logins / "events.jsonl", "--timezone", "America/New_York", "--responders", "Tobin Marsh")
    mask(logins / "events.jsonl")
    lm = {json.loads(l)["id"]: json.loads(l) for l in (logins / "events.jsonl").read_text().splitlines()}
    body = lm["INC0400001"]["body"]
    check("a login that merely starts with 'it' is masked (A); role mailboxes still read as written",
          "ithompson" not in (logins / "events.jsonl").read_text() and "helpdesk and itdesk queues" in lm["INC0400002"]["body"], body)
    check("ids written with spaces are masked: a national insurance number, a passport with a letter prefix, an SSN, licence numbers, hyphenated ids such as a tax id and lowercase spaced ids (B); 'Passport for 2026 trip' is not",
          not [x for x in ("QQ 12 34 56 C", "AB 123456", "123 45 6789", "D123-4567-8901", "12-3456789", "D123-ABCD-5678", "qq 12 34 56 c", "ab 123456") if x in body] and body.count("[ID NUMBER]") == 8 and "Passport for 2026 trip" in body and "and 3 copies" in body, body)
    check("a name written 'Last, First' is masked too, even when both words are ordinary words", "Young" not in (logins / "events.jsonl").read_text() and "Grace" not in (logins / "events.jsonl").read_text(), body)


def masking_hardening(tmp: Path):
    print("1l. masking fails closed: nested fields, stale flags, bad key files, interrupted writes; more credential and id spellings")
    sys.path.insert(0, str(SCRIPTS))
    import redact_events as r
    M = r.Masker({})
    # (text, the part that must not survive)
    leaks = [("DB_PASSWORD=hunter2xyz", "hunter2xyz"), ("MYSQL_PWD=Zk93!qq", "Zk93"), ("dbPassword=Abc12345!", "Abc12345"),
             ("AWS_SECRET_ACCESS_KEY=wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY", "wJalr"),
             ("password: p@ss[word]1", "word]1"), ("passphrase: correct horse [battery] staple", "battery"),
             ("password: ab,cd9Xz", "cd9Xz"), ("password: Pa$$w0rd'1x", "1x"), ("password: 'quoted value'", "quoted"), ('passphrase "a b c"', "a b c"),
             ("The password is: Welcome1", "Welcome1"), ("password was set to Welcome2025", "Welcome2025"), ("password has been set to Welcome2025", "Welcome2025"),
             ("password for jsmith is Winter2024!", "Winter2024"), ("new password Winter2024!", "Winter2024"), ("temporary password Welcome1", "Welcome1"),
             ("pw Winter2024!", "Winter2024"), ("password – Winter2024!", "Winter2024"), ("Password：Winter2024!", "Winter2024"),
             ("password → Abc123!", "Abc123"), ("passwords: a1b2c3", "a1b2c3"), ("otp 123456", "123456"), ("pin code 1234", "1234"), ("passcode 9988", "9988"),
             ("SSN number: 123456789", "123456789"), ("SSN no: 123456789", "123456789"), ("SSN#: 123456789", "123456789"), ("SSN - 123456789", "123456789"),
             ("nhs no 9434765919", "9434765919"), ("Tax ID 12-3456789", "12-3456789"), ("D.O.B: 01.02.1980", "1980"),
             ("call 07700 900123", "900123"), ("call 0412 345 678", "345 678"),
             ("-----BEGIN RSA PRIVATE KEY-----\nMIIEabc\n-----END RSA PRIVATE KEY-----", "MIIEabc"), ("postgres://app:S3cretPw@db.example.test/x", "S3cretPw"),
             ("Authorization: Bearer abcdefghijklmnop1234", "abcdefghijklmnop1234"), ("token ghp_" + "a1" * 18, "a1a1a1a1"), ("AKIA" + "ABCDEFGHIJKLMNOP", "ABCDEFGHIJKLMNOP"),
             ("sig=abc123def456&x=1", "abc123def456"), ("xoxb-1234567890-abcdefghij", "abcdefghij")]
    bad = [t for t, secret in leaks if secret in M.text(t)]
    check(f"{len(leaks)} credential, id and phone spellings are masked, including prefixed names, values with commas or quotes, and 'is:'", not bad, bad)
    kept = ["password is expired", "Password: reset needed", "Token - Okta", "SAS: 9.4 license renewal", "Smoke test pass - 98%", "Build pass: 2026.1",
            "bypass: yes", "password policy2 is long", "passport 2026-27 trip", "national id 2026-01 batch", "Passport for 2026 trip", "pin 3 of the board",
            "passphrase is expired", "version 4 of the build"]
    changed = [(t, M.text(t)) for t in kept if M.text(t) != t]
    check("ordinary phrases that mention a credential word are left as written", not changed, changed)

    d = tmp / "hardening"
    d.mkdir()
    ev = lambda i, **kw: {"id": i, "source": "x", "created_at": "2026-09-01T09:00:00+00:00", "requester": {"id": "Zed Poe", "display": "Zed Poe"}, "responders": [],
                          "participants": [], "touches": [], "summary": "s", "body": "", "thread_text": "", "extra": {}, **kw}
    nested = ev("1", requester={"id": "712020:abc-def", "display": "Ann Lee", "department": "Ann Lee Finance"},
                summary="cc @ann.lee about the Unknown error and Finance report", raw_ref="https://x/y?email=ann.lee@example.test&token=abc123def",
                touches=[{"at": "2026-09-01T10:00:00+00:00", "actor": {"id": "Ann Lee", "display": "Ann Lee"}, "actor_role": "bot", "kind": "comment", "text": "Ann Lee did it"}],
                extra={"status": "Waiting: password: Hunter2xyz!", "group": "jane.roe@example.test", "priority": "P1 SSN 123-45-6789",
                       "custom": {"note": "pw: Hunter2xyz!", "list": [{"n": "Ann Lee pw: Hunter2xyz!"}]}})
    other = ev("2", requester={"id": "ANN.LEE@example.test", "display": "ANN.LEE@example.test"}, extra={"assignee": "Unknown"})
    third = ev("3", requester={"id": "Unknown", "display": "Unknown"}, summary="Unknown error when signing in; Service desk phone line down", extra={})
    f = d / "events.jsonl"
    f.write_text("\n".join(json.dumps(e) for e in (nested, other, third)) + "\n", encoding="utf-8")
    p = subprocess.run([sys.executable, SCRIPTS / "redact_events.py", "--events", str(f)], capture_output=True, text=True)
    out = f.read_text(encoding="utf-8")
    key = json.loads((d / "people-key.json").read_text(encoding="utf-8"))
    check("nested extra fields, status and group, raw_ref and person fields are masked; a touch actor flagged 'bot' who is a human elsewhere is a person",
          p.returncode == 0 and not [x for x in ("Hunter2xyz", "jane.roe", "123-45-6789", "ann.lee", "abc123def", "Ann Lee") if x.lower() in out.lower()], out[:400])
    check("the same address in two letter cases is one person, and the key file names the person, not the account id",
          p.returncode == 0 and "Ann Lee" in key["people"].values() and "712020:abc-def" not in key["people"].values(), p.stderr or key)
    check("'Unknown' and 'Service desk' are not people, and the text around them is kept",
          "Unknown error when signing in" in out and "Service desk phone line down" in out and "Finance report" in out, out[-300:])
    done = f.read_text(encoding="utf-8")
    stale = d / "stale.jsonl"
    forged = json.loads(done.splitlines()[0])
    forged["extra"]["redaction"]["version"] = 0
    stale.write_text(json.dumps(forged) + "\n", encoding="utf-8")
    p = subprocess.run([sys.executable, SCRIPTS / "redact_events.py", "--events", str(stale)], capture_output=True, text=True)
    p2 = subprocess.run([sys.executable, SCRIPTS / "prepare_batches.py", "--events", str(stale), "--out", str(d / "b")], capture_output=True, text=True)
    check("events flagged as masked by another version of the script are refused by both steps, not trusted", p.returncode != 0 and p2.returncode != 0, (p.stderr, p2.stderr))

    odd = d / "odd.jsonl"
    odd.write_text(json.dumps({**ev("9"), "notes": "password: Hunter2xyz!"}) + "\n", encoding="utf-8")
    before = odd.read_text(encoding="utf-8")
    p = subprocess.run([sys.executable, SCRIPTS / "redact_events.py", "--events", str(odd), "--key", str(d / "k2.json")], capture_output=True, text=True)
    check("an event with a field the script does not know stops the run and writes nothing", p.returncode != 0 and odd.read_text(encoding="utf-8") == before and not (d / "k2.json").exists(), p.stderr)

    for name, body in (("no salt", json.dumps({"people": {"person_aaaaaaaa": "Old Person"}})), ("not json", "{oops"), ("bad salt", json.dumps({"salt": "zz", "people": {}}))):
        kf = d / "badkey.json"
        kf.write_text(body, encoding="utf-8")
        src = d / "bk.jsonl"
        src.write_text(json.dumps(ev("5")) + "\n", encoding="utf-8")
        before = src.read_text(encoding="utf-8")
        p = subprocess.run([sys.executable, SCRIPTS / "redact_events.py", "--events", str(src), "--key", str(kf)], capture_output=True, text=True)
        check(f"a key file with {name} stops the run, leaves the events and the key as they were", p.returncode != 0 and src.read_text(encoding="utf-8") == before and kf.read_text(encoding="utf-8") == body, p.stderr[-200:])

    sur = d / "sur.jsonl"
    sur.write_text("\n".join(json.dumps(e) for e in (ev("a"), ev("b", summary="\ud800 broken"), ev("c"))) + "\n", encoding="utf-8")
    before = sur.read_bytes()
    p = subprocess.run([sys.executable, SCRIPTS / "redact_events.py", "--events", str(sur), "--key", str(d / "k3.json")], capture_output=True, text=True)
    check("a write that fails part-way leaves the original file whole, not a truncated one that looks masked", p.returncode != 0 and sur.read_bytes() == before and not list(d.glob("*.tmp")), p.stderr[-200:])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--keep", action="store_true", help="keep the temporary folder and print its path")
    a = ap.parse_args()
    tmp = Path(tempfile.mkdtemp(prefix="bid-verify-"))
    try:
        w = synthetic(tmp)
        jira_csv(tmp)
        servicenow(tmp)
        servicenow_sample(tmp)
        jira_sample(tmp)
        azure_devops(tmp)
        all_samples(tmp)
        guards(tmp, w)
        no_network(tmp)
        sampling(tmp, w)
        slack(tmp)
        privacy_and_types(tmp)
        masking_edges(tmp)
        masking_hardening(tmp)
    finally:
        if a.keep:
            print(f"outputs kept in {tmp}")
        else:
            shutil.rmtree(tmp, ignore_errors=True)
    print(f"\n{'ALL CHECKS PASSED' if not FAILS else str(len(FAILS)) + ' FAILED: ' + ', '.join(FAILS)}")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
