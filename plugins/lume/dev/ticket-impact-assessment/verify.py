#!/usr/bin/env python3
"""End-to-end checks for the ticket-impact-assessment skill's scripts. Writes only to a temporary folder.

  python3 plugins/lume/dev/ticket-impact-assessment/verify.py [--keep]

Runs every importer, the four synthetic samples end to end against the stored classifications in fixtures/
(import → batches → classifications → status → cost model → report, plain and anonymised), sampling, the Slack
importer, the merged four-source report, and a check that no script makes a network call or reads the environment.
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

HERE = Path(__file__).resolve().parent   # plugins/<plugin>/dev/ticket-impact-assessment
ROOT = HERE.parents[1]                    # the plugin folder
SKILL = ROOT / "skills" / "ticket-impact-assessment"
SCRIPTS = SKILL / "scripts"
FIX = HERE / "fixtures"
FAILS = []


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


def synthetic(tmp: Path):
    print("1. synthetic sample, lite mode")
    w = tmp / "sample"
    csv = SKILL / "assets" / "sample" / "service-desk-sample.csv"
    out = run(SCRIPTS / "import_csv.py", "inspect", "--input", csv, "--mapping", w / "mapping.json")
    m = json.loads((w / "mapping.json").read_text())
    check("inspect detects ServiceNow and maps the required fields", m["source"] == "servicenow" and all(k in m["columns"] for k in ("id", "summary", "created", "requester", "resolved")), m["source"])
    check("inspect reads ISO dates", m["date_order"] == "iso")
    run(SCRIPTS / "import_csv.py", "run", "--input", csv, "--mapping", w / "mapping.json", "--out", w / "events.jsonl", "--timezone", "America/New_York")
    out = run(SCRIPTS / "prepare_batches.py", "--events", w / "events.jsonl", "--out", w / "classify")
    check("prepare: 15 rule, 6 families (106 tickets), 331 in 7 batches", "noise: 15" in out and "6 families covering 106" in out and "331 tickets in 7 batches" in out)
    st = subprocess.run([sys.executable, SCRIPTS / "classify_status.py", "--dir", w / "classify"], capture_output=True, text=True)
    check("status fails while outputs are missing", st.returncode == 1)
    for f in (FIX / "sample-classify").glob("out_*.jsonl"):
        if f.name != "out_family_members.jsonl":
            shutil.copy(f, w / "classify" / f.name)
    run(SCRIPTS / "classify_status.py", "--dir", w / "classify", "--expand")
    check("status passes and expands families", (w / "classify" / "out_family_members.jsonl").read_text().count("\n") == 106)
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
    names = {json.loads(l)["requester"] for l in (w / "analysis" / "events_scored.jsonl").read_text().splitlines()}
    names = {n for n in names if " " in n and "@" not in n and "Automation" not in n}
    check("report renders the headline under its new name", "class=hero>30<" in html and "<h1>Security / IT Ticket Impact Assessment</h1>" in html)
    check("report opens with its sources and how to add more; context section uses cards, not a table",
          "Sources of information" in html and "452 requests and tickets" in html and "ticket fields only, no history" in html and "How do I add our Azure DevOps work items" in html
          and "class=need>" in html and "tax ctx" not in html and "of the targeted return*" in html)
    check("report has the security list, the origin breakdowns and the context graph", all(x in html for x in ("Security work in the same", "id=c_biz", "id=c_alerts", "id=c_internal", "Discovery and inventory", "State and relationships")))
    check("report states lite mode", "Computed from a ticket export without change history" in html)
    check("vocabulary: no 'automation' or 'lost hours' in prose", "lost hours" not in html.lower() and "automat" not in html.lower().replace("service desk automation", "").replace("rules and automation", ""))
    check("anonymised report carries no requester names", not any(n in anon for n in names), [n for n in names if n in anon][:3])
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
    run(SCRIPTS / "build_report.py", "--analysis", w / "analysis", "--out", w / "report.html", "--anonymise")
    html = (w / "report.html").read_text()
    check("report has the coordination section and no lite or partial notice", "Concurrent workload per team member" in html and "without change history" not in html and "without status history" not in html)


def jira_sample(tmp: Path):
    print("1f. Jira sample set end to end (stored classifications)")
    d, w = SKILL / "assets" / "sample" / "jira", tmp / "jira-sample"
    out = run(SCRIPTS / "import_jira_json.py", "--input", d, "--out", w / "events.jsonl", "--site-url", "https://example-holdings.atlassian.net")
    check("import: 185 issues from two page files, all with change history, request type found", "wrote 185 events" in out and "with change history: 185/185" in out and "customfield_10010" in out)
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
    bad = []
    for f in sorted(SCRIPTS.glob("*.py")):
        t = f.read_text()
        if re.search(r"^\s*(import|from)\s+(urllib\.request|http\b|socket|requests|ssl|ftplib|smtplib)|urlopen|os\.environ|getenv", t, re.M):
            bad.append(f.name)
    check("no script imports a network library or reads the environment", not bad, bad)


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
        no_network(tmp)
        sampling(tmp, w)
        slack(tmp)
    finally:
        if a.keep:
            print(f"outputs kept in {tmp}")
        else:
            shutil.rmtree(tmp, ignore_errors=True)
    print(f"\n{'ALL CHECKS PASSED' if not FAILS else str(len(FAILS)) + ' FAILED: ' + ', '.join(FAILS)}")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
