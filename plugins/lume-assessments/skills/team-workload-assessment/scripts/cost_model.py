#!/usr/bin/env python3
"""Security / IT Team Workload Assessment cost model (method v1.2, sections 5 to 12).

  python3 cost_model.py --events work/events.jsonl --classify work/classify --out work/analysis \
      [--config work/config.json] [--timezone America/New_York] [--as-of 2026-10-25] [--window-days 180]

Per parent ticket: Security / IT team minutes (sessions, interruptions, clicks, glance rule), business team
impacted minutes (waiting × blocked fraction, new-hire rule, follow-ups), stalls in third-party states and
people involved. Then theme and sub-theme rollups, the impact score, the upside tiers, stale requests and
agentic work already done. Writes analysis/events_scored.jsonl and analysis/analysis.json, and prints the
headline numbers and every measure it could not compute (lite mode, method §2.1).
Every default is in ASSUMPTIONS; config.json overrides any of them and the report prints them all.
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from bid_common import METHOD_VERSION, business_hours, get_tz, is_agent_account, parse_iso, person_is_bot, read_event_dicts  # noqa: E402

ASSUMPTIONS = {
    "method_version": METHOD_VERSION,
    "window_days": 180, "recent_days": 60, "as_of": None, "timezone": "UTC",
    # Context switching (v1.2): 10 minutes per re-entry, at most 2 charged per request, and never more than the
    # request's own direct minutes. The v1 values (23 / 3 / no cap) made switching about half of all team time.
    "switch_cost_min": 10, "session_gap_min": 30, "switch_max_per_request": 2, "switch_max_share_of_direct": 1.0, "click_min": 2,
    # Capacity and cost (v1.2). Rates are fully loaded hourly costs and are estimates: set them in config.json.
    "team_size": None, "capacity_hours_per_person_month": 160, "fte_hours_per_month": 160,
    "it_hourly_rate": 75, "business_hourly_rate": 60, "currency": "$",
    "vuln_sub_themes": ["vulnerability_remediation"], "patch_sub_themes": ["patching_cycle"],
    "offboarding_sub_themes": ["termination_offboarding", "leaver_access_confirmation", "access_removal"],
    "offboarding_target_hours": 24, "high_criticality": 4,
    "switch_applies": {"human_ask": 1.0, "system_alert": 1.0, "it_internal": 0.5, "process_generated": 0.0},
    "upside_factor_by_origin": {"human_ask": 1.0, "system_alert": 1.0, "it_internal": 0.7, "process_generated": 0.5},
    "glance_min": 2, "glance_origins": ["process_generated", "system_alert"],
    "agent_step_close_min": 2,
    "new_hire_blocked": "the new hire counts as fully impacted from their start date (parsed from the request) until the request completes; 50% in the conservative scenario",
    "real_work_evidence": "a responder comment of 40+ characters that is not a stock phrase, or sub-tasks, or activity on 2+ days with a hand-off",
    "business_day_start": 9, "business_day_end": 17, "wait_cap_business_hours": 160,
    "blocked_fraction": {"full": 1.0, "degraded": 0.4, "background": 0.1, "none": 0.0},
    "blocked_fraction_conservative": {"full": 0.5, "degraded": 0.15, "background": 0.02, "none": 0.0},
    "requester_followup_min": 10, "requester_chase_switch_min": 10,
    "third_party_states": ["Waiting for approval", "Awaiting Cyber Review", "Awaiting CAB approval", "Escalated", "Awaiting implementation"],
    "requester_states": ["Waiting for customer"],
    "carry_max_days": 120,
    "score_weights": {"team_hours": 0.30, "stakeholder_hours": 0.25, "criticality": 0.20, "coordination": 0.15, "recurrence": 0.10},
    "agent_accounts": [],  # display-name prefixes of agentic systems; every other bot is a rule engine
    "agent_action_min": 5, "rule_action_min": 1,
    # What the report calls the team whose hours are measured. Set it when the export covers more than security and IT
    # (for example "Security, IT and digital teams"); the report title keeps the assessment's name.
    "team_label": "Security / IT team",
    "stale_idle_days": 30,
    "upside_tiers": {
        "knowledge":       {"label": "Answered from captured institutional knowledge", "still_human": "Reviews the answer only when it is wrong or the question is new", "sessions": 0.90, "wait": 0.95, "chases": 0.95},
        "propose_approve": {"label": "Agent prepares and proposes; a person approves", "still_human": "Reads the proposal and the evidence, decides, owns the exception", "sessions": 0.70, "wait": 0.60, "chases": 0.90},
        "perform":         {"label": "Agent performs and reports",                     "still_human": "Reviews the record and the exceptions the agent raises", "sessions": 0.95, "wait": 0.90, "chases": 0.95},
        "human":           {"label": "Judgement and hands-on work stay with a person", "still_human": "The decision and the physical or engineering work; the agent gathers context, drafts the ticket, chases the follow-ups and records the outcome", "sessions": 0.20, "wait": 0.20, "chases": 0.50},
    },
}
# sub_theme → upside tier (method §11). Default per theme below, then propose_approve.
TIER_BY_SUB = {
    "how_to_question": "knowledge", "status_or_information_request": "knowledge", "password_reset_or_lockout": "knowledge",
    "mfa_or_authenticator": "propose_approve", "travel_or_conditional_access_block": "propose_approve", "password_manager": "knowledge",
    "sso_or_profile_issue": "propose_approve",
    "sharepoint_folder_access": "propose_approve", "application_access": "propose_approve", "distribution_list_membership": "perform",
    "data_platform_access": "propose_approve", "admin_or_privileged_access": "propose_approve", "external_portal_or_data_room": "propose_approve",
    "access_review_or_recertification": "perform", "access_removal": "perform",
    "new_hire_onboarding": "propose_approve", "termination_offboarding": "perform", "leaver_access_confirmation": "perform",
    "role_or_title_change": "perform", "service_account_lifecycle": "propose_approve", "consultant_or_vendor_access_review": "perform",
    "licence_or_usage_limit": "propose_approve", "ai_tool_setup_or_limits": "propose_approve", "install_or_update": "propose_approve",
    "application_error_or_crash": "knowledge", "new_application_request": "propose_approve", "browser_or_plugin": "knowledge",
    "application_configuration": "propose_approve", "document_or_file_help": "knowledge", "intranet_content_change": "perform",
    "quarantine_or_blocked_sender": "perform", "mailbox_or_sync_issue": "knowledge", "outlook_client_issue": "knowledge",
    "teams_or_meetings": "knowledge", "shared_mailbox_or_delegation": "perform", "external_sharing": "propose_approve", "room_calendar_config": "perform",
    "daily_health_check": "perform", "monitoring_dashboard_review": "perform", "message_center_or_service_health_review": "perform",
    "monthly_review_or_report": "perform", "compliance_or_audit_evidence": "perform", "vendor_or_access_review_cycle": "perform", "onsite_visit_checklist": "human",
    "spam_or_marketing": "perform", "bounce_or_undeliverable": "perform", "informational_alert": "perform", "duplicate_or_empty": "perform",
    "phishing_or_suspected_compromise": "propose_approve", "vulnerability_remediation": "propose_approve", "endpoint_or_web_policy_change": "propose_approve",
    "ai_governance_policy": "human", "incident_or_third_party_breach": "human", "security_review_or_assessment": "propose_approve",
    "change_control_record": "propose_approve", "patching_cycle": "propose_approve", "certificate_renewal": "perform", "it_process_workflow": "human",
    "network_or_firewall": "human", "server_or_cloud_resource": "propose_approve", "telephony_or_carrier": "human", "service_deprecation_review": "knowledge",
    "pipeline_or_job_failure": "propose_approve", "deployment_or_release": "propose_approve", "database_or_storage": "propose_approve",
    "integration_or_api": "human", "report_or_dashboard": "propose_approve", "dev_environment_or_vm": "propose_approve",
    "orchestration_pause_or_schedule": "perform", "governance_documentation": "knowledge",
    "laptop_performance_or_fault": "knowledge", "laptop_replacement_or_loaner": "human", "monitor_or_dock_or_peripheral": "human",
    "headset_or_audio": "human", "mobile_device": "propose_approve", "printer_or_print_queue": "knowledge", "device_build_or_rebuild": "human",
    "inventory_or_asset_tracking": "perform", "accessory_or_charger": "human", "desk_phone": "human",
    "conference_room_av": "human", "badge_or_door_access": "propose_approve", "supplies_or_purchasing": "human", "desk_or_room_setup": "human", "building_or_hvac": "human",
    "training_or_shadowing": "human",
}
TIER_BY_THEME = {"knowledge_howto": "knowledge", "noise": "perform", "recurring_checks": "perform", "device_hardware": "human", "facilities_office": "human", "other": "human"}

CHASE = re.compile(r"^\W*(hi|hello|hey|good (morning|afternoon)|dear)?[^.!?\n]{0,40}?\b(follow(ing)?[- ]?up|any update|checking in|just checking|circling back|gentle reminder|reminder\b|still waiting|have you had a chance|did you get a chance|haven'?t heard|bump\b|please (confirm|advise|respond|reply)\b|can you (please )?(confirm|advise|update)|is there any update|wanted to check)", re.I)
STOCK = re.compile(r"^\W*(checklist (is )?completed?|completed?|done|closed|see notes?|resolved|all (systems )?(running|good|set)( as required)?|no action (needed|required)|n/?a|ok|noted|verified|reviewed|nothing to report|no issues?( found)?)\W*$", re.I)
DONE = re.compile(r"(has been (granted|added|completed|resolved|provisioned|installed|removed|updated|created)|is now|have been (granted|added)|completed\b|resolved\b|all set)", re.I)

# Lite mode (method §2.1): what cannot be computed without touches, said in the report and on the console.
LITE_NOT_COMPUTABLE = ["waiting on stakeholders outside the team (time in approval and review states)", "people involved per request", "concurrent workload per team member",
                       "reminders and chases", "the glance rule for process-generated tickets and alerts", "agentic work already done (bot actions)"]
NO_STATUS_NOT_COMPUTABLE = ["waiting on stakeholders outside the team (time in approval, review and on-hold states): the export has comments but no status history"]
# Waiting states differ by tool; used when config.json does not set them. Method §7: configurable per customer.
SOURCE_STATES = {
    "servicenow": {"third_party_states": ["On Hold", "Awaiting Vendor", "Awaiting Change", "Awaiting Problem", "Pending", "Awaiting Approval", "Waiting for Approval", "Requested"],
                   "requester_states": ["Awaiting Caller", "Awaiting User Info"]},
}
LITE_ESTIMATED = ["Security / IT team hours: direct minutes plus one interruption per request from the business (no sessions or clicks)"]


def strip_sig(text: str) -> str:
    text = re.split(r"\n(From:|Sent:|On .* wrote:|_{5,}|-{5,})", text)[0]
    return re.split(r"\n\s*(Thanks|Thank you|Best|Regards|Kind regards|Cheers)\b", text, flags=re.I)[0].strip()


def is_chase(text: str) -> bool:
    body = strip_sig(text or "")
    return bool(body) and len(body) <= 450 and bool(CHASE.search(body)) and not DONE.search(body)


def load_classifications(d: Path, tax: dict) -> dict:
    alias = tax.get("sub_theme_aliases", {})
    alias_theme = tax.get("sub_theme_alias_themes", {})
    cls = {}
    for f in sorted(d.glob("out_*.jsonl")):
        for line in f.open(encoding="utf-8"):
            if line.strip():
                r = json.loads(line)
                r["_by_rule"] = f.name in ("out_rules.jsonl", "out_family_members.jsonl")
                cls.setdefault(r["id"], r)
    for r in cls.values():
        s = alias.get(r.get("sub_theme"), r.get("sub_theme"))
        if r.get("theme") == "other" and s in alias_theme:
            r["theme"] = alias_theme[s]
        r["sub_theme"] = s or "unspecified"
    return cls


def score_event(e, c, kids, now, tz, lite):
    A = ASSUMPTIONS
    origin = c.get("origin") or "human_ask"
    bot_kids = {k["id"] for k in kids if k["extra"].get("reporter_is_automated") or person_is_bot(k["requester"])}
    touches = []
    for x in [e] + kids:
        for t in x["touches"]:
            touches.append({**t, "_src": x["id"]})
    touches.sort(key=lambda t: t["at"])
    resp = [t for t in touches if t["actor_role"] == "responder"]
    # sessions: one person's touches within the gap (method §5.1). A session on an agent-created step with no
    # substantive comment is a person clicking closed work the agent did: a click, not an interruption.
    sessions, last, idx = [], {}, {}
    for t in resp:
        at = parse_iso(t["at"])
        a = t["actor"]["id"]
        if a not in last or (at - last[a]).total_seconds() > A["session_gap_min"] * 60:
            sessions.append([t])
            idx[a] = len(sessions) - 1
        else:
            sessions[idx[a]].append(t)
        last[a] = at

    def substantive(ts):
        return any(t["kind"] == "work" and t["text"] and len(t["text"].strip()) >= 40 and not STOCK.match(t["text"].strip()) for t in ts)

    def handoff(ts):
        return any(t["kind"] == "handoff" and not t["text"].endswith("→ None") for t in ts)

    step_closes = sum(1 for ss in sessions if all(t["_src"] in bot_kids for t in ss) and not substantive(ss))
    work_sessions = sum(1 for ss in sessions if (substantive(ss) or handoff(ss)) and not all(t["_src"] in bot_kids for t in ss))
    click_sessions = len(sessions) - step_closes - work_sessions
    sess = min(work_sessions, A["switch_max_per_request"])
    resp_chases = sum(1 for t in resp if t["kind"] == "work" and is_chase(t["text"]))
    req_follow = [t for t in touches if t["kind"] == "requester_followup"]
    req_chases = sum(1 for t in req_follow if is_chase(t["text"]))
    direct = float(c.get("direct_minutes") or 0)
    sw = A["switch_applies"].get(origin, 1.0)
    comments = [t["text"].strip() for t in resp if t["kind"] == "work" and t["text"]]
    has_substantive = any(len(x) >= 40 and not STOCK.match(x) for x in comments)
    days = {t["at"][:10] for t in resp}
    has_handoff = any(t["kind"] == "handoff" and "None" not in t["text"] for t in resp)
    real_work = has_substantive or bool(kids) or (len(days) >= 2 and has_handoff)
    glance = origin in A["glance_origins"] and not real_work and not lite
    if glance:
        direct, sess = float(A["glance_min"]), 0
    if lite:  # method §2.1: direct minutes plus one interruption per request from the business
        sess, step_closes, click_sessions = (1 if origin == "human_ask" else 0), 0, 0
    switch_min = sess * A["switch_cost_min"] * sw
    if A.get("switch_max_share_of_direct") is not None:  # re-entry overhead cannot exceed the work itself
        switch_min = min(switch_min, direct * A["switch_max_share_of_direct"])
    team_min = direct + switch_min + (step_closes + click_sessions) * A["click_min"]

    created = parse_iso(e["created_at"])
    resolved = parse_iso(e["resolved_at"]) if e.get("resolved_at") else None
    end = resolved or now
    bh = lambda a, b: business_hours(a, b, tz, A["business_day_start"], A["business_day_end"])  # noqa: E731
    wait_bh = min(bh(created, end), A["wait_cap_business_hours"])
    blocking = c.get("blocking") or "none"
    frac = A["blocked_fraction"].get(blocking, 0.0)
    lost = wait_bh * frac * 60
    lost_c = wait_bh * A["blocked_fraction_conservative"].get(blocking, 0.0) * 60
    if c.get("sub_theme") == "new_hire_onboarding":
        m = re.search(r"(20\d\d-\d\d-\d\d)", e["summary"])
        start = created
        if m:
            try:
                start = max(created, datetime.fromisoformat(m.group(1)).replace(hour=9, tzinfo=tz).astimezone(timezone.utc))
            except ValueError:
                pass
        hire_wait = min(bh(start, end), A["wait_cap_business_hours"])
        lost = max(lost, hire_wait * 60)
        lost_c = max(lost_c, hire_wait * 0.5 * 60)
    stake_min = lost + len(req_follow) * A["requester_followup_min"] + req_chases * A["requester_chase_switch_min"]

    stall3, stallreq, cur, since = 0.0, 0.0, None, None
    for t in e["touches"]:
        if t["kind"] != "status":
            continue
        m = re.match(r"status: (.*) → (.*)", t["text"])
        if not m:
            continue
        at = parse_iso(t["at"])
        if cur in A["third_party_states"]:
            stall3 += bh(since, at)
        elif cur in A["requester_states"]:
            stallreq += bh(since, at)
        cur, since = m.group(2), at
    if cur and since and not resolved:
        if cur in A["third_party_states"]:
            stall3 += bh(since, now)
        elif cur in A["requester_states"]:
            stallreq += bh(since, now)

    agent = rule = 0
    bot_names = Counter()
    for x in [e] + kids:
        for t in x["touches"]:
            if t["actor_role"] == "bot":
                bot_names[t["actor"]["display"]] += 1
                if is_agent_account(t["actor"]["display"], A["agent_accounts"]):
                    agent += 1
                else:
                    rule += 1
    last_touch = max((parse_iso(x["at"]) for x in touches), default=None)
    if last_touch is None and e["extra"].get("updated"):
        last_touch = parse_iso(e["extra"]["updated"])
    return {
        "id": e["id"], "created_at": e["created_at"], "resolved_at": e.get("resolved_at"), "summary": e["summary"], "raw_ref": e.get("raw_ref", ""),
        "requester": e["requester"]["display"], "origin": origin, "theme": c.get("theme") or "other", "sub_theme": c["sub_theme"],
        "blocking": blocking, "criticality": int(c.get("criticality") or 1), "third_party": bool(c.get("third_party_needed")),
        "direct_min": direct, "sessions": sess, "work_sessions": work_sessions, "click_sessions": click_sessions, "step_closes": step_closes,
        "touches": len(resp), "team_min": team_min, "switch_min": switch_min, "real_work": real_work, "glance": glance,
        "department": (e["extra"].get("department") or "").strip(), "priority": str(e["extra"].get("priority") or ""),
        "group": (e["extra"].get("group") or "").strip(),
        "resp_chases": resp_chases, "req_followups": len(req_follow), "req_chases": req_chases,
        "wait_bh": wait_bh, "blocked_fraction": frac, "lost_min": lost, "lost_min_c": lost_c, "stake_min": stake_min,
        "stall_third_party_bh": stall3, "stall_requester_bh": stallreq, "participants": len(e.get("participants") or []), "subtasks": len(kids),
        "agent_actions": agent, "rule_actions": rule, "bot_names": dict(bot_names.most_common(3)),
        "last_touch": last_touch.isoformat() if last_touch else None,
        "confidence": float(c.get("confidence") or 0), "responders": [p["display"] for p in e.get("responders") or []][:4],
        "weight": 1.0,
    }


def tier_of(theme, sub):
    return TIER_BY_SUB.get(sub) or TIER_BY_THEME.get(theme) or "propose_approve"


def rollup(rows, key, months, weeks, weighted):
    g = defaultdict(list)
    for r in rows:
        g[r[key]].append(r)
    out = {}
    for k, rs in g.items():
        W = (lambda r: r["weight"]) if weighted else (lambda r: 1)
        n = sum(r["weight"] for r in rs) if weighted else len(rs)
        S = lambda f: sum(f(r) * W(r) for r in rs) if weighted else sum(f(r) for r in rs)  # noqa: E731
        med = lambda f: statistics.median([f(r) for r in rs])  # noqa: E731
        ttr = [(parse_iso(r["resolved_at"]) - parse_iso(r["created_at"])).total_seconds() / 3600 for r in rs if r["resolved_at"]]
        out[k] = {
            "n": n, "n_classified": len(rs), "per_week": n / weeks,
            "team_h_mo": S(lambda r: r["team_min"]) / 60 / months, "direct_h_mo": S(lambda r: r["direct_min"]) / 60 / months,
            "switch_h_mo": S(lambda r: r["switch_min"]) / 60 / months,
            "stake_h_mo": S(lambda r: r["stake_min"]) / 60 / months, "lost_h_mo": S(lambda r: r["lost_min"]) / 60 / months,
            "lost_c_h_mo": S(lambda r: r["lost_min_c"]) / 60 / months, "mean_wait_bh": S(lambda r: r["wait_bh"]) / n,
            "med_ttr_h": statistics.median(ttr) if ttr else 0, "p80_ttr_h": sorted(ttr)[int(len(ttr) * 0.8)] if ttr else 0,
            "p90_ttr_h": sorted(ttr)[int(len(ttr) * 0.9)] if ttr else 0,
            "med_sessions": med(lambda r: r["sessions"]), "chases_per": S(lambda r: r["resp_chases"]) / n, "req_chases_per": S(lambda r: r["req_chases"]) / n,
            "med_participants": med(lambda r: r["participants"]), "mean_participants": S(lambda r: r["participants"]) / n,
            "full_pct": 100 * S(lambda r: r["blocking"] == "full") / n, "third_pct": 100 * S(lambda r: r["third_party"]) / n,
            "stall_share_pct": 100 * S(lambda r: r["stall_third_party_bh"] > 8) / n, "mean_stall_bh": S(lambda r: r["stall_third_party_bh"]) / n,
            "mean_crit": S(lambda r: r["criticality"]) / n, "agentic_pct": 100 * S(lambda r: (r["agent_actions"] + r["rule_actions"]) > 0) / n,
            "open": S(lambda r: not r["resolved_at"]),
        }
    return out


def add_scores(table, lite):
    keys = list(table)
    if not keys:
        return

    def norm(f):
        vals = {k: f(table[k]) for k in keys}
        hi = max(vals.values()) or 1
        return {k: v / hi for k, v in vals.items()}
    w = dict(ASSUMPTIONS["score_weights"])
    if lite:  # method §2.1: score from the measures that exist; coordination needs touches
        w.pop("coordination")
        tot = sum(w.values())
        w = {k: v / tot for k, v in w.items()}
    nt, ns, nc = norm(lambda t: t["team_h_mo"]), norm(lambda t: t["lost_h_mo"]), norm(lambda t: t["mean_crit"])
    nco = norm(lambda t: t["chases_per"] + t["mean_participants"] / 3 + t["stall_share_pct"] / 100)
    nr = norm(lambda t: t["per_week"])
    for k in keys:
        table[k]["score"] = round(100 * (w["team_hours"] * nt[k] + w["stakeholder_hours"] * ns[k] + w["criticality"] * nc[k]
                                         + w.get("coordination", 0) * nco[k] + w["recurrence"] * nr[k]), 1)


def add_upside(table, rows, key, months, weighted):
    A = ASSUMPTIONS
    g = defaultdict(list)
    for r in rows:
        g[r[key]].append(r)
    for k, rs in g.items():
        after_team = after_stake = after_stake_c = wait_red = wsum = 0.0
        tiers = Counter()
        for r in rs:
            wt = r["weight"] if weighted else 1
            tier = tier_of(r["theme"], r["sub_theme"])
            tiers[tier] += 1
            red = A["upside_tiers"][tier]
            f = A["upside_factor_by_origin"].get(r["origin"], 1.0)
            keep = 1 - red["sessions"] * f
            clicks = (r["step_closes"] + r["click_sessions"]) * A["click_min"]  # method §11: reductions apply to direct minutes and interruptions only
            after_team += ((r["direct_min"] + r["switch_min"]) * keep + clicks) * wt
            follow = (r["req_followups"] * A["requester_followup_min"] + r["req_chases"] * A["requester_chase_switch_min"]) * (1 - red["chases"])
            after_stake += (r["lost_min"] * (1 - red["wait"]) + follow) * wt
            after_stake_c += r["lost_min_c"] * (1 - red["wait"]) * wt  # like with like: conservative before, conservative after (v1.1)
            wait_red += red["wait"] * f * wt
            wsum += wt
        t = table[k]
        t["after_team_h_mo"] = after_team / 60 / months
        t["after_stake_h_mo"] = after_stake / 60 / months
        t["after_lost_c_h_mo"] = after_stake_c / 60 / months
        t["wait_reduction"] = wait_red / wsum if wsum else 0.0
        t["tier_mix"] = dict(tiers)
        t["tier"] = tiers.most_common(1)[0][0]


HIGH_PRIORITY = re.compile(r"critical|high|urgent|\bp[12]\b|^\s*[12]\b|sev(erity)?\s*[12]", re.I)


def _days(r, now):
    return ((parse_iso(r["resolved_at"]) if r["resolved_at"] else now) - parse_iso(r["created_at"])).total_seconds() / 86400


def _med(xs):
    return statistics.median(xs) if xs else None


def _p90(xs):
    return sorted(xs)[int(len(xs) * 0.9)] if xs else None


def summary(out, rows, human, W, months, now, cfg):
    """Summary-level measures beyond hours (v1.2): capacity, cost, time the business could not work, exposure windows on
    vulnerabilities and leavers, and the themes to prioritise with their targeted return. Everything here is derived
    from the scored tickets; rates, capacity and the 'after' figures are stated assumptions, marked estimated in the report."""
    A, h = ASSUMPTIONS, out["headline"]
    team_size = A.get("team_size") or out["counts"]["responders"] or None
    cap = team_size * A["capacity_hours_per_person_month"] if team_size else None
    it_rate, biz_rate = A["it_hourly_rate"], A["business_hourly_rate"]
    full = [r for r in human if r["blocking"] == "full"]
    reactive = sum(r["team_min"] * W(r) for r in rows if r["origin"] in ("human_ask", "system_alert")) / 60 / months

    def exposure(subs, unit_days=True, target=None):
        rs = [r for r in rows if r["sub_theme"] in subs]
        hi = [r for r in rs if r["criticality"] >= A["high_criticality"] or HIGH_PRIORITY.search(r["priority"])]
        f = (lambda r: _days(r, now)) if unit_days else (lambda r: _days(r, now) * 24)
        done = [f(r) for r in rs if r["resolved_at"]]
        done_hi = [f(r) for r in hi if r["resolved_at"]]
        open_hi = [r for r in hi if not r["resolved_at"]]
        open_all = [r for r in rs if not r["resolved_at"]]
        red = statistics.mean([A["upside_tiers"][tier_of(r["theme"], r["sub_theme"])]["wait"] * A["upside_factor_by_origin"].get(r["origin"], 1.0) for r in rs]) if rs else 0
        cnt = lambda xs: round(sum(W(r) for r in xs))  # noqa: E731  counts are weighted in a sampled run; medians and percentiles stay over the sample
        d = {"n": cnt(rs), "n_high": cnt(hi), "median": _med(done), "p90": _p90(done), "median_high": _med(done_hi), "p90_high": _p90(done_hi),
             "open": cnt(open_all), "open_high": cnt(open_hi), "oldest_open": max((f(r) for r in open_all), default=None),
             "oldest_open_high": max((f(r) for r in open_hi), default=None), "wait_reduction": red,
             "team_h_mo": sum(r["team_min"] * W(r) for r in rs) / 60 / months}
        d["median_after"] = d["median"] * (1 - red) if d["median"] is not None else None
        d["median_high_after"] = d["median_high"] * (1 - red) if d["median_high"] is not None else None
        if target is not None:
            d["target"] = target
            d["over_target"] = cnt([r for r in rs if r["resolved_at"] and f(r) > target]) + cnt(open_all)
        return d

    def priority(kind, key, t, name):
        ret_it = max(0.0, t["team_h_mo"] - t["after_team_h_mo"])
        ret_biz = max(0.0, t["lost_c_h_mo"] - t.get("after_lost_c_h_mo", t["lost_c_h_mo"])) if kind == "business" else 0.0
        return {"kind": kind, "key": key, "name": name, "n": t["n"], "per_week": t["per_week"], "tier": t["tier"],
                "team_h_mo": t["team_h_mo"], "after_team_h_mo": t["after_team_h_mo"], "it_hours_returned_mo": ret_it,
                "lost_c_h_mo": t["lost_c_h_mo"] if kind == "business" else 0.0, "business_hours_returned_mo": ret_biz,
                "med_ttr_h": t["med_ttr_h"], "after_med_ttr_h": t["med_ttr_h"] * (1 - t.get("wait_reduction", 0)),
                "full_pct": t["full_pct"], "third_pct": t["third_pct"], "mean_crit": t["mean_crit"], "open": t["open"],
                "cost_reduction_yr": (ret_it * it_rate + ret_biz * biz_rate) * 12}

    names = out["theme_names"]
    pri = [priority("business", k, out["tables"]["human"]["theme"][k], names.get(k, k)) for k in h["top3"]]
    nh = out["tables"]["nonhuman"]["sub_theme"]
    internal = sorted(((k, v) for k, v in nh.items() if out["sub_to_theme"].get(k) != "noise"), key=lambda kv: -(kv[1]["team_h_mo"] - kv[1]["after_team_h_mo"]))
    pri += [priority("internal", k, v, k.replace("_", " ")) for k, v in internal[:2] if v["team_h_mo"] - v["after_team_h_mo"] >= 0.25]
    ret_it_all = max(0.0, h["team_h_mo_all"] - h["after_team_h_mo_all"])
    ret_biz = max(0.0, h["lost_h_mo_conservative"] - h["after_lost_c_h_mo_business"])
    return {
        "team_size": team_size, "capacity_h_mo": cap,
        "utilization_pct": 100 * h["team_h_mo_all"] / cap if cap else None,
        "utilization_after_pct": 100 * h["after_team_h_mo_all"] / cap if cap else None,
        "fte": h["team_h_mo_all"] / A["fte_hours_per_month"], "fte_after": h["after_team_h_mo_all"] / A["fte_hours_per_month"],
        "reactive_pct": 100 * reactive / h["team_h_mo_all"] if h["team_h_mo_all"] else 0,
        "switch_pct": 100 * h["switch_h_mo_all"] / h["team_h_mo_all"] if h["team_h_mo_all"] else 0,
        "blocked_n": sum(W(r) for r in full), "blocked_n_mo": sum(W(r) for r in full) / months,
        "blocked_median_bh": _med([r["wait_bh"] for r in full]),
        "it_cost_yr": h["team_h_mo_all"] * 12 * it_rate, "business_cost_yr": h["lost_h_mo_conservative"] * 12 * biz_rate,
        "it_hours_returned_mo": ret_it_all, "business_hours_returned_mo": ret_biz,
        "cost_reduction_yr": (ret_it_all * it_rate + ret_biz * biz_rate) * 12,
        "med_ttr_h_business": _med([_days(r, now) * 24 for r in human if r["resolved_at"]]),
        "vuln": exposure(set(A["vuln_sub_themes"])), "patch": exposure(set(A["patch_sub_themes"])),
        "offboarding": exposure(set(A["offboarding_sub_themes"]), unit_days=False, target=A["offboarding_target_hours"]),
        "stale": round(sum(s["weight"] for s in out["stale"]["beyond"])), "open": out["stale"]["open"],
        "priorities": pri,
    }


def group_view(rows, W, months, stale_ids, top=12):
    """Per assignment group (method §5, a breakdown only: no figure changes). Tickets, Security / IT team hours, business
    team impacted hours (conservative), open and stale requests, so each leader sees the work their own groups carry."""
    with_group = [r for r in rows if r["group"]]
    g = defaultdict(lambda: {"n": 0.0, "team_min": 0.0, "lost_min_c": 0.0, "open": 0.0, "stale": 0.0, "business": 0.0})
    for r in with_group:
        x = g[r["group"]]
        x["n"] += W(r)
        x["team_min"] += r["team_min"] * W(r)
        x["business"] += W(r) if r["origin"] == "human_ask" else 0
        x["lost_min_c"] += r["lost_min_c"] * W(r) if r["origin"] == "human_ask" else 0
        x["open"] += W(r) if not r["resolved_at"] else 0
        x["stale"] += W(r) if r["id"] in stale_ids else 0
    items = sorted(g.items(), key=lambda kv: -kv[1]["team_min"])
    def row(label, xs):
        return {"label": label, "n_mo": sum(x["n"] for x in xs) / months, "business_n_mo": sum(x["business"] for x in xs) / months,
                "team_h_mo": sum(x["team_min"] for x in xs) / 60 / months, "lost_c_h_mo": sum(x["lost_min_c"] for x in xs) / 60 / months,
                "open": round(sum(x["open"] for x in xs)), "stale": round(sum(x["stale"] for x in xs))}
    res = [row(k, [v]) for k, v in items[:top]]
    if len(items) > top:
        res.append(row(f"{len(items) - top} other groups", [v for _, v in items[top:]]))
    total = sum(W(r) for r in rows)
    return {"coverage_pct": 100 * sum(W(r) for r in with_group) / total if total else 0, "groups": len(items), "rows": res}


def origin_detail(rows, W, months):
    """Tickets and team hours per origin, and one level down: the business by department (when the export carries
    one), alerts by category, the team's own and process-generated work by category."""
    def group(rs, key, top=8):
        g = defaultdict(lambda: [0.0, 0.0])
        for r in rs:
            k = key(r)
            g[k][0] += W(r)
            g[k][1] += r["team_min"] * W(r)
        items = sorted(g.items(), key=lambda kv: -kv[1][1])
        head, tail = items[:top], items[top:]
        res = [{"label": k, "n_mo": v[0] / months, "team_h_mo": v[1] / 60 / months} for k, v in head]
        if tail:
            res.append({"label": "other", "n_mo": sum(v[0] for _, v in tail) / months, "team_h_mo": sum(v[1] for _, v in tail) / 60 / months})
        return res
    by = lambda o: [r for r in rows if r["origin"] in o]  # noqa: E731
    biz = by(("human_ask",))
    with_dept = sum(1 for r in biz if r["department"])
    sub = lambda r: r["sub_theme"].replace("_", " ")  # noqa: E731
    return {
        "origins": group(rows, lambda r: r["origin"], top=4),
        "department_coverage_pct": 100 * with_dept / len(biz) if biz else 0,
        "business_by_department": group(biz, lambda r: r["department"] or "not recorded"),
        "business_by_theme": group(biz, lambda r: r["theme"]),
        "alerts_by_category": group(by(("system_alert",)), sub),
        "internal_by_category": group(by(("it_internal", "process_generated")), sub),
    }


CONFIG_EXTRA = {"organisation", "source_label", "source_labels", "as_of"}  # config keys that are not assumptions


def _merge(default, given):
    """A dict in config.json is laid over the default, so setting one entry keeps the others."""
    if isinstance(default, dict) and isinstance(given, dict):
        return {**default, **{k: _merge(default.get(k), v) for k, v in given.items()}}
    return given


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--events", required=True)
    ap.add_argument("--classify", required=True, help="folder with out_*.jsonl (and weights.json when sampled)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--config", help="config.json: any ASSUMPTIONS key, plus organisation, source_label")
    ap.add_argument("--taxonomy", default=str(HERE.parent / "references" / "taxonomy.json"))
    ap.add_argument("--timezone")
    ap.add_argument("--as-of", help="YYYY-MM-DD; default: the latest date in the data")
    ap.add_argument("--window-days", type=int)
    ap.add_argument("--allow-partial", action="store_true", help="compute even though some tickets in the batches have no judgement; the report states how many")
    a = ap.parse_args()
    cfg = json.loads(Path(a.config).read_text(encoding="utf-8")) if a.config else {}
    unknown = sorted(k for k in cfg if k not in ASSUMPTIONS and k not in CONFIG_EXTRA and not k.startswith("_"))
    if unknown:
        sys.exit(f"config.json has keys this script does not know: {', '.join(unknown)}. Nothing was computed, because an ignored key leaves a default "
                 f"in its place (for the hourly rates: it_hourly_rate, business_hourly_rate). Valid keys are those of ASSUMPTIONS in cost_model.py, plus {', '.join(sorted(CONFIG_EXTRA))}.")
    for k, v in cfg.items():
        if k in ASSUMPTIONS:
            ASSUMPTIONS[k] = _merge(ASSUMPTIONS[k], v)
    if a.timezone:
        ASSUMPTIONS["timezone"] = a.timezone
    if a.window_days:
        ASSUMPTIONS["window_days"] = a.window_days
    A = ASSUMPTIONS
    tz = get_tz(A["timezone"])
    out_dir = Path(a.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    tax = json.loads(Path(a.taxonomy).read_text(encoding="utf-8"))

    ev = {}
    for e in read_event_dicts(Path(a.events)):
        ev.setdefault(e["id"], e)
    cls = load_classifications(Path(a.classify), tax)
    wfile = Path(a.classify) / "weights.json"
    wdoc = json.loads(wfile.read_text(encoding="utf-8")) if wfile.exists() else {}
    weights = wdoc.get("weights") or {}
    census = wdoc.get("census") or {}
    weighted = bool(weights)

    # as-of and window (method §8): window_days back from the as-of date, shortened to the data actually present
    as_of = a.as_of or cfg.get("as_of") or A.get("as_of")
    if not as_of:
        latest = max(max(e["created_at"][:10], (e.get("resolved_at") or "")[:10], (e["extra"].get("updated") or "")[:10]) for e in ev.values())
        as_of = latest
    A["as_of"] = as_of
    now = datetime.fromisoformat(as_of).replace(hour=23, minute=59, tzinfo=timezone.utc)
    start = (date.fromisoformat(as_of) - timedelta(days=A["window_days"])).isoformat()
    parents_in = {k: e for k, e in ev.items() if not e["extra"].get("parent_key") and start <= e["created_at"][:10] <= as_of}
    earliest = min((e["created_at"][:10] for e in parents_in.values()), default=as_of)
    span = (date.fromisoformat(as_of) - date.fromisoformat(earliest)).days
    if span < A["window_days"]:
        print(f"note: the export covers {span} days, shorter than the {A['window_days']}-day window; rates use {span} days")
        A["window_days"] = max(span, 1)
    A["window_from"] = max(start, earliest)
    months = A["window_days"] / 30.4
    weeks = A["window_days"] / 7

    lite = all(e["extra"].get("lite") or not e["touches"] for e in ev.values())
    no_status = not lite and not any(t["kind"] == "status" for e in ev.values() for t in e["touches"])
    sources = Counter(e.get("source") for e in ev.values())
    # with several sources, one without any history is scored the lite way (method §2.1) while the others are scored in full
    lite_src = {s: all(e["extra"].get("lite") or not e["touches"] for e in ev.values() if e.get("source") == s) for s in sources}
    main_source = sources.most_common(1)[0][0] if sources else ""
    if main_source in SOURCE_STATES:
        for k, v in SOURCE_STATES[main_source].items():
            if k not in cfg:
                A[k] = v
    kids = defaultdict(list)
    for e in ev.values():
        if e["extra"].get("parent_key"):
            kids[e["extra"]["parent_key"]].append(e)
    rows = []
    for k, c in cls.items():
        # when sampled, a ticket counts only as part of the sample (with its weight) or by rule/family;
        # a judgement outside the sample would be counted twice, once itself and once through the weights
        if weighted and k not in weights and not c["_by_rule"]:
            continue
        if k in parents_in:
            r = score_event(parents_in[k], c, kids.get(k, []), now, tz, lite or lite_src.get(parents_in[k].get("source"), False))
            r["weight"] = float(weights.get(k, 1.0))
            rows.append(r)
    unclassified = len(parents_in) - len(rows)
    asked = set()  # every ticket the assistant was asked to judge: the batches, and the members of each family
    for b in Path(a.classify).glob("batch_*.jsonl"):
        asked |= {json.loads(line)["id"] for line in b.open(encoding="utf-8") if line.strip()}
    fm = Path(a.classify) / "family_members.json"
    if fm.exists():
        asked |= {i for members in json.loads(fm.read_text(encoding="utf-8")).values() for i in members}
    missing = sorted(k for k in asked if k in parents_in and k not in cls)
    if not rows:
        sys.exit(f"no classified tickets in the window ({len(parents_in)} tickets, {len(cls)} judgements read from {a.classify}). Nothing was computed. "
                 "Run classify_status.py --dir on that folder to see what is missing.")
    if missing and not a.allow_partial:
        sys.exit(f"{len(missing)} tickets in the batches have no judgement (first: {', '.join(missing[:5])}), so every total would come out low. "
                 "Run classify_status.py --dir on the classify folder and finish them, or pass --allow-partial to compute without them; the report then says how many are missing.")
    outside = sum(1 for e in ev.values() if not e["extra"].get("parent_key")) - len(parents_in)
    with (out_dir / "events_scored.jsonl").open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    recent_cut = (now - timedelta(days=A["recent_days"])).isoformat()
    A["recent_cut"] = recent_cut[:10]
    sets = {
        "all": rows,
        "human": [r for r in rows if r["origin"] == "human_ask"],
        "nonhuman": [r for r in rows if r["origin"] != "human_ask"],
        "human_recent": [r for r in rows if r["origin"] == "human_ask" and r["created_at"] >= recent_cut],
    }
    out = {"assumptions": A, "tier_by_sub": TIER_BY_SUB, "tier_by_theme": TIER_BY_THEME, "months": months, "tables": {},
           "organisation": cfg.get("organisation", ""), "source_label": cfg.get("source_label", ""), "source_labels": cfg.get("source_labels") or {}, "lite": lite, "no_status_history": no_status,
           "not_computable": LITE_NOT_COMPUTABLE if lite else NO_STATUS_NOT_COMPUTABLE if no_status else [], "estimated": LITE_ESTIMATED if lite else [],
           "sample": {**census, "weighted": weighted}, "unclassified_parents": unclassified, "outside_window": outside,
           "coverage": {"in_window": len(parents_in), "classified": len(rows), "missing_judgements": len(missing)}}
    # where the tickets came from, per source and how they were pulled (shown at the top of the report)
    by_src = defaultdict(list)
    for e in parents_in.values():
        by_src[(e.get("source") or "csv", e["extra"].get("source_via") or "")].append(e)
    out["sources"] = []
    for (src, via), es in sorted(by_src.items(), key=lambda kv: -len(kv[1])):
        with_c = sum(1 for e in es if any(t["kind"] in ("work", "requester_followup", "participant_reply") for t in e["touches"]))
        with_s = sum(1 for e in es if any(t["kind"] == "status" for t in e["touches"]))
        depth = "fields" if not with_c and not with_s else "comments" if not with_s else "full"
        out["sources"].append({"source": src, "via": via, "tickets": len(es), "with_comments": with_c, "with_status_history": with_s, "depth": depth,
                               "from": min(e["created_at"][:10] for e in es), "to": max(e["created_at"][:10] for e in es)})
    for name, rs in sets.items():
        m = months if name != "human_recent" else A["recent_days"] / 30.4
        wk = weeks if name != "human_recent" else A["recent_days"] / 7
        th = rollup(rs, "theme", m, wk, weighted)
        add_scores(th, lite)
        add_upside(th, rs, "theme", m, weighted)
        sub = rollup(rs, "sub_theme", m, wk, weighted)
        add_scores(sub, lite)
        add_upside(sub, rs, "sub_theme", m, weighted)
        out["tables"][name] = {"theme": th, "sub_theme": sub, "origin": rollup(rs, "origin", m, wk, weighted), "n": len(rs)}

    W = (lambda r: r["weight"]) if weighted else (lambda r: 1)
    human = sets["human"]
    monthly = defaultdict(Counter)
    for r in human:
        monthly[r["created_at"][:7]][r["theme"]] += W(r)
    out["monthly_human_by_theme"] = {m: dict(v) for m, v in sorted(monthly.items())}
    out["sub_to_theme"] = {r["sub_theme"]: r["theme"] for r in rows}
    out["theme_names"] = {t["id"]: t["name"] for t in tax["themes"]}
    out["counts"] = {"parents": len(rows), "children": sum(len(v) for v in kids.values() if v),
                     "responders": len({p for r in rows for p in r["responders"]})}

    # concurrent workload (method §7): open business requests per primary responder per day
    carry = defaultdict(lambda: defaultdict(int))
    if not lite:
        for r in human:
            d0 = parse_iso(r["created_at"]).date()
            d1 = (parse_iso(r["resolved_at"]) if r["resolved_at"] else now).date()
            for who in r["responders"][:1]:
                d = d0
                while d <= d1 and (d - d0).days < A["carry_max_days"]:
                    carry[who][d.isoformat()] += 1
                    d += timedelta(days=1)
    out["carry_load"] = {w: {"median": statistics.median(v.values()), "peak": max(v.values())} for w, v in carry.items() if len(v) > 20}

    # potential stale and orphaned requests (method §9)
    res = defaultdict(list)
    for r in rows:
        if r["resolved_at"]:
            res[r["theme"]].append((parse_iso(r["resolved_at"]) - parse_iso(r["created_at"])).total_seconds() / 86400)
    thr = {}
    for t, xs in res.items():
        xs.sort()
        thr[t] = max(xs[int(len(xs) * 0.9)], statistics.mean(xs) + 2 * statistics.pstdev(xs))
    stale = []
    open_rows = [r for r in rows if not r["resolved_at"]]
    for r in open_rows:
        age = (now - parse_iso(r["created_at"])).total_seconds() / 86400
        idle = (now - parse_iso(r["last_touch"])).total_seconds() / 86400 if r["last_touch"] else None
        if age > thr.get(r["theme"], 30):
            stale.append({"id": r["id"], "age": age, "idle": idle, "theme": r["theme"], "origin": r["origin"], "weight": W(r)})
    stale_ids = {s["id"] for s in stale}
    open_by_theme = Counter()
    for r in open_rows:
        open_by_theme[r["theme"]] += W(r)
    out["stale"] = {"threshold_days": thr, "open": round(sum(W(r) for r in open_rows)), "beyond": stale,  # counts weighted in a sampled run
                    "idle_known": any(s["idle"] is not None for s in stale),
                    "open_by_theme": {k: round(v) for k, v in open_by_theme.items()},
                    "lost_c_h_mo_excluding": sum(r["lost_min_c"] * W(r) for r in human if r["id"] not in stale_ids) / 60 / months}

    # rule or agentic systems already acting (method §12, generalised: any bot account; agent prefixes valued higher)
    agentic = {}
    if not lite:
        for r in rows:
            if not (r["agent_actions"] or r["rule_actions"]) or r["theme"] == "noise":
                continue
            g = agentic.setdefault(r["theme"], {"agent_actions": 0, "rule_actions": 0, "cases": 0, "equiv_min": 0.0, "systems": Counter(), "subs": Counter()})
            g["agent_actions"] += r["agent_actions"] * W(r)
            g["rule_actions"] += r["rule_actions"] * W(r)
            g["cases"] += W(r)
            g["equiv_min"] += (r["agent_actions"] * A["agent_action_min"] + r["rule_actions"] * A["rule_action_min"]) * W(r)
            g["systems"].update(r["bot_names"])
            g["subs"][r["sub_theme"]] += 1
    out["agentic"] = {t: {**g, "systems": [k for k, _ in g["systems"].most_common(3)], "subs": [k for k, _ in g["subs"].most_common(3)],
                          "h_mo": g["equiv_min"] / 60 / months} for t, g in agentic.items()}

    # headline (method §15.1)
    S = lambda rs, k: sum(r[k] * W(r) for r in rs)  # noqa: E731
    out["headline"] = {
        "team_h_mo_business": S(human, "team_min") / 60 / months,
        "team_h_mo_all": S(rows, "team_min") / 60 / months,
        "after_team_h_mo_business": sum(t["after_team_h_mo"] for t in out["tables"]["human"]["theme"].values()),
        "after_team_h_mo_all": sum(t["after_team_h_mo"] for t in out["tables"]["all"]["theme"].values()),
        "after_stake_h_mo_business": sum(t["after_stake_h_mo"] for t in out["tables"]["human"]["theme"].values()),
        "after_lost_c_h_mo_business": sum(t["after_lost_c_h_mo"] for t in out["tables"]["human"]["theme"].values()),
        "switch_h_mo_all": S(rows, "switch_min") / 60 / months,
        "lost_h_mo_upper": S(human, "lost_min") / 60 / months,
        "lost_h_mo_conservative": S(human, "lost_min_c") / 60 / months,
        "business_per_week": sum(W(r) for r in human) / weeks,
        "business_n": sum(W(r) for r in human),
        "waited_on_others": None if lite or no_status else sum(W(r) for r in human if r["stall_third_party_bh"] > 8),
        "responder_chases": None if lite else S(human, "resp_chases"),
        "top3": [k for k, _ in sorted(out["tables"]["human"]["theme"].items(), key=lambda kv: -kv[1]["score"])[:3]],
    }
    out["summary"] = summary(out, rows, human, W, months, now, cfg)
    out["origin_detail"] = origin_detail(rows, W, months)
    out["by_group"] = group_view(rows, W, months, stale_ids)
    # what was masked before any ticket was read (redact_events.py); shown at the top of the report
    masked = Counter()
    for e in parents_in.values():
        masked.update((e["extra"].get("redaction") or {}).get("masked") or {})
    people = {p["id"] for e in parents_in.values() for p in [e["requester"], *(e.get("participants") or [])] if str(p.get("id", "")).startswith("person_")}
    out["privacy"] = {"masked": all((e["extra"].get("redaction") or {}).get("version") for e in parents_in.values()),
                      "counts": dict(masked), "people": len(people)}
    (out_dir / "analysis.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")

    h = out["headline"]
    print(f"method {METHOD_VERSION} · as of {as_of} · window {A['window_days']} days ({months:.2f} months) · timezone {A['timezone']}")
    print(f"parents scored {len(rows)} (sub-tasks rolled up {out['counts']['children']}); unclassified parents in window: {unclassified}")
    if outside:
        print(f"{outside} tickets were opened outside the window ({A['window_from']} to {as_of}) and are not counted; set window_days or as_of to include them")
    if weighted:
        print(f"SAMPLED: {len(rows)} classified tickets stand for {sum(r['weight'] for r in rows):,.0f}; figures are extrapolated per theme")
    print(f"requests from the business: {h['business_n']:,.0f} ({h['business_per_week']:.1f} a week)")
    print(f"Security / IT team hours a month: business requests {h['team_h_mo_business']:.0f} · all origins {h['team_h_mo_all']:.0f}"
          f" · with agentic workflows {h['after_team_h_mo_business']:.0f} / {h['after_team_h_mo_all']:.0f}")
    print(f"business team impacted hours a month: conservative {h['lost_h_mo_conservative']:.0f} · upper {h['lost_h_mo_upper']:.0f}")
    print(f"top three themes by impact: {', '.join(h['top3'])}")
    s = out["summary"]
    util = f"{s['utilization_pct']:.0f}% of {s['team_size']} people's hours" if s["utilization_pct"] is not None else "team size unknown"
    print(f"capacity: {s['fte']:.1f} FTE equivalent ({util}); context switching is {s['switch_pct']:.0f}% of team hours; reactive work {s['reactive_pct']:.0f}%")
    print(f"estimated cost a year at {A['currency']}{A['it_hourly_rate']}/h team and {A['currency']}{A['business_hourly_rate']}/h business: "
          f"{A['currency']}{s['it_cost_yr']:,.0f} + {A['currency']}{s['business_cost_yr']:,.0f}; targeted reduction {A['currency']}{s['cost_reduction_yr']:,.0f}")
    v, o = s["vuln"], s["offboarding"]
    print(f"vulnerability remediation: {v['n']} tickets ({v['n_high']} critical/high, {v['open_high']} of them open), median {v['median_high'] if v['median_high'] is None else round(v['median_high'], 1)} days to remediate critical/high")
    print(f"offboarding: {o['n']} tickets, median {o['median'] if o['median'] is None else round(o['median'], 1)} hours to complete, {o.get('over_target', 0)} beyond {o.get('target')} hours")
    if lite:
        print("LITE MODE (no touch history in this export). Estimated: " + "; ".join(LITE_ESTIMATED))
        print("Not computable from this export: " + "; ".join(LITE_NOT_COMPUTABLE))
    elif no_status:
        print("PARTIAL (comments but no status history). Not computable from this export: " + "; ".join(NO_STATUS_NOT_COMPUTABLE))
    print("sources: " + "; ".join(f"{x['source']}{' via ' + x['via'] if x['via'] else ''} {x['tickets']} ({x['depth']})" for x in out["sources"]))
    if len({x["depth"] for x in out["sources"]}) > 1:
        print("note: the sources carry different depths of history; a source with no history is scored the lite way (direct minutes plus one interruption per"
              " request from the business), and coordination measures are computed only where comments and status history exist")
    if main_source in SOURCE_STATES:
        print(f"waiting-on-others states ({main_source}{' defaults' if 'third_party_states' not in cfg else ', from config'}): {', '.join(A['third_party_states'])}")
    print(f"wrote {out_dir / 'analysis.json'} and events_scored.jsonl")


if __name__ == "__main__":
    main()
