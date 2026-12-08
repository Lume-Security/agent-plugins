#!/usr/bin/env python3
"""Render the Security / IT Team Workload Assessment report (one self-contained HTML file, method v1.2 §15).

  python3 build_report.py --analysis work/analysis --out work/report.html \
      [--narrative work/narrative.json] [--anonymise]

Reads analysis/analysis.json and analysis/events_scored.jsonl from cost_model.py. narrative.json is optional
prose the assistant writes after reading the numbers: {"recommendation": [{"title", "text", "action"}], "origin_note": "...",
"priority_why": {"<theme or sub-request id>": "one sentence"}}; the targeted-return figures are always taken from the analysis;
without it the recommendation is generated from the numbers. --anonymise replaces people's names with
"Requester 7" / "Team member B", scrubs names and email addresses from ticket summaries and drops ticket links,
so the report can be shared outside the team.
"""
from __future__ import annotations

import argparse
import html
import json
import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
AP = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
AP.add_argument("--analysis", required=True)
AP.add_argument("--out", required=True)
AP.add_argument("--narrative")
AP.add_argument("--taxonomy", default=str(HERE.parent / "references" / "taxonomy.json"))
AP.add_argument("--anonymise", "--anonymize", action="store_true")
ARGS = AP.parse_args()

T = json.loads((Path(ARGS.analysis) / "analysis.json").read_text(encoding="utf-8"))
EV = [json.loads(l) for l in (Path(ARGS.analysis) / "events_scored.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
TAX = json.loads(Path(ARGS.taxonomy).read_text(encoding="utf-8"))
NARR = json.loads(Path(ARGS.narrative).read_text(encoding="utf-8")) if ARGS.narrative and Path(ARGS.narrative).exists() else {}
A = T["assumptions"]; NAMES = T["theme_names"]; TIERS = A["upside_tiers"]; HL = T["headline"]
H = T["tables"]["human"]; ALL = T["tables"]["all"]; NH = T["tables"]["nonhuman"]
LITE = T["lite"]; months = T["months"]
NOSTAT = LITE or T.get("no_status_history", False)  # no status history: time spent waiting on outside stakeholders is unknown
W = lambda e: e.get("weight", 1.0)  # noqa: E731
SM = T["summary"]; OD = T["origin_detail"]; CUR = A.get("currency", "$")

# how much of the window was classified (stated at the top; a gap is stated as a gap)
_cov = T.get("coverage") or {}
_miss = _cov.get("missing_judgements", 0)
if T["sample"].get("weighted"):
    _classified_txt = f"{T['counts']['parents']:,} requests and tickets classified, as a sample of the {_cov.get('in_window', 0):,} in the window" if _cov else f"{T['counts']['parents']:,} requests and tickets classified"
elif _miss:
    _classified_txt = f"{_cov['classified']:,} of {_cov['in_window']:,} requests and tickets in the window classified"
else:
    _classified_txt = f"{T['counts']['parents']:,} requests and tickets classified"
partial_note = (f"<p class=more><b>Incomplete:</b> {_miss:,} tickets in the window have no classification and are left out of every figure in this report, "
                "so the totals are lower than the true ones. Finish classifying them and rebuild.</p>") if _miss else ""


# Theme and sub-theme ids are written by the classifier from ticket text, so they are escaped here, once, and used raw below.
def nm(t): return NAMES.get(t) or html.escape(str(t).replace("_", " "))
def sub_nm(s): return html.escape(str(s).replace("_", " "))
def f0(x): return "–" if x is None else f"{x:,.0f}"
def f1(x): return "–" if x is None else f"{x:,.1f}"
def esc(s): return html.escape(str(s))
def money(x): return f"{CUR}{round(x, -2):,.0f}" if x >= 1000 else f"{CUR}{x:,.0f}"
def fd(x): return "–" if x is None else (f"{x:,.0f}" if x >= 10 else f"{x:,.1f}")


# ---------- anonymisation: people become stable pseudonyms; summaries lose names and email addresses
PSEUDO = {}
if ARGS.anonymise:
    team = sorted({p for e in EV for p in e["responders"]} | set(T["carry_load"]))
    for i, p in enumerate(team):
        PSEUDO[p] = "Team member " + (chr(65 + i) if i < 26 else f"A{i}")
    for i, p in enumerate(sorted({e["requester"] for e in EV} - set(PSEUDO))):
        PSEUDO[p] = f"Requester {i + 1}"
    _tokens = {}
    for real, alias in PSEUDO.items():
        for part in re.split(r"[\s,.]+", real):
            if len(part) >= 3 and part[:1].isupper():
                _tokens.setdefault(part, alias)
    _name_re = re.compile(r"\b(" + "|".join(re.escape(k) for k in sorted(set(PSEUDO) | set(_tokens), key=len, reverse=True) if k) + r")\b") if PSEUDO else None


def who(name):
    return PSEUDO.get(name, name) if ARGS.anonymise else name


def scrub(text):
    if not ARGS.anonymise:
        return text
    text = re.sub(r"\S+@\S+\.\w+", "[email]", text)
    if _name_re:
        text = _name_re.sub(lambda m: "[name]", text)
    return text


def _scrub_all(x):
    """The narrative is written by the assistant after reading tickets, so it can carry a name or an address too."""
    if isinstance(x, str):
        return scrub(x)
    if isinstance(x, list):
        return [_scrub_all(v) for v in x]
    if isinstance(x, dict):
        return {k: _scrub_all(v) for k, v in x.items()}
    return x


NARR = _scrub_all(NARR)


def system_name(name):
    """Bot accounts keep their names (they are not people), but lose an email domain when anonymised."""
    return re.sub(r"@\S+", "", name) if ARGS.anonymise else name


def link(e, label=None):
    label = esc(label or e["id"])
    return label if ARGS.anonymise or not e.get("raw_ref", "").startswith("http") else f"<a href='{esc(e['raw_ref'])}'>{label}</a>"


# ---------- headline numbers
human = [e for e in EV if e["origin"] == "human_ask"]
pg = [e for e in EV if e["origin"] == "process_generated"]; sa = [e for e in EV if e["origin"] == "system_alert"]
team_h, team_all = HL["team_h_mo_business"], HL["team_h_mo_all"]
lost_h, lost_c = HL["lost_h_mo_upper"], HL["lost_h_mo_conservative"]
after_team, after_all = HL["after_team_h_mo_business"], HL["after_team_h_mo_all"]
top3 = HL["top3"]
n_resp = T["counts"]["responders"]
org = T.get("organisation") or ""
source = T.get("source_label") or ""

# ---------- the recent window, as the team lived it
cut = A["recent_cut"]
recent = [e for e in human if e["created_at"] >= cut]


BLOCK_WORD = {"full": "could not do the task", "degraded": "slowed", "background": "not held up", "none": "not held up"}


def pill(text, kind=""):
    """A small label; kind bad / warn / ok adds a status dot beside the words (never colour alone)."""
    return f"<span class='pill {kind}'>{text}</span>"


BLOCK_PILL = {"full": ("requester could not do the task", "bad"), "degraded": ("requester was slowed", "warn"),
              "background": ("requester not held up", ""), "none": ("requester not held up", "")}


def narrative(e):
    d = datetime.fromisoformat(e["created_at"][:19]).strftime("%-d %b")
    resp = ", ".join(who(x) for x in e["responders"][:3]) or "the team"
    if e["resolved_at"]:
        days = (datetime.fromisoformat(e["resolved_at"][:19]) - datetime.fromisoformat(e["created_at"][:19])).total_seconds() / 86400
        end = f"resolved after {days:.1f} days" if days >= 1 else f"resolved in {max(days * 24, 0):.0f} hours"
    else:
        end = "still open"
    if LITE or not e["sessions"]:  # no history for this ticket (a lite source, or nothing recorded yet)
        middle = f"Handled by {esc(resp)}; {end}."
    else:
        stall = f", {e['stall_third_party_bh']:.0f} business hours of it waiting on stakeholders outside the team" if e["stall_third_party_bh"] > 4 else ""
        rem = f", with {e['resp_chases']} reminder{'s' if e['resp_chases'] > 1 else ''}" if e["resp_chases"] else ""
        middle = (f"{e['participants']} people were involved ({esc(resp)}); the Security / IT team picked it up {e['sessions']} separate "
                  f"time{'s' if e['sessions'] != 1 else ''}{rem}; {end}{stall}.")
    lab, kind = BLOCK_PILL[e["blocking"]]
    return (f"<li><div class=when>{d}</div>"
            f"<div class=what><div class=t>{esc(scrub(e['summary'][:110]))}</div>"
            f"<div class=m>Asked by {esc(who(e['requester']))}. {middle}</div>"
            f"<div class=tags>{nm(e['theme'])} · {sub_nm(e['sub_theme'])} · {link(e)}</div></div>"
            f"<div class=cost><b>{e['wait_bh']:.0f}</b><span>business hours waiting</span>{pill(lab, kind)}</div></li>")


SEC_SUBS = set(A["vuln_sub_themes"]) | set(A["patch_sub_themes"]) | set(A["offboarding_sub_themes"]) | {
    "phishing_or_suspected_compromise", "incident_or_third_party_breach", "endpoint_or_web_policy_change", "access_review_or_recertification",
    "vendor_or_access_review_cycle", "security_review_or_assessment"}


def is_security(e):
    return e["sub_theme"] in SEC_SUBS or e["theme"] == "security_ops"


def narrative_sec(e):
    d = datetime.fromisoformat(e["created_at"][:19]).strftime("%-d %b")
    resp = ", ".join(who(x) for x in e["responders"][:3]) or "the team"
    days = ((datetime.fromisoformat(e["resolved_at"][:19]) if e["resolved_at"] else datetime.fromisoformat(A["as_of"]) + timedelta(hours=23)) - datetime.fromisoformat(e["created_at"][:19])).total_seconds() / 86400
    if e["resolved_at"]:
        state = pill(f"completed after {days:.1f} days" if days >= 1 else f"completed in {max(days * 24, 0):.0f} hours", "ok")
    else:
        state = pill(f"still open after {days:.0f} days", "warn")
    src = {"human_ask": f"Asked by {esc(who(e['requester']))}", "it_internal": "Raised by the Security / IT team", "system_alert": "Raised by a monitor", "process_generated": "Raised by a process"}[e["origin"]]
    crit = pill("critical or high", "bad") if (e["criticality"] >= A["high_criticality"]) else ""
    return (f"<li><div class=when>{d}</div>"
            f"<div class=what><div class=t>{esc(scrub(e['summary'][:120]))}</div>"
            f"<div class=m>{src}. Handled by {esc(resp)}.</div>"
            f"<div class=tags>{nm(e['theme'])} · {sub_nm(e['sub_theme'])} · {link(e)}</div></div>"
            f"<div class=cost><b>{e['team_min'] / 60:.1f}</b><span>Security / IT team hours</span>{state}{crit}</div></li>")


recent_top = sorted(recent, key=lambda e: -(e["team_min"] + e["lost_min_c"]))[:9]
_top_ids = {e["id"] for e in recent_top}
recent_sec_all = [e for e in EV if e["created_at"] >= cut and is_security(e)]
def _bucket(e):
    return ("leaver" if e["sub_theme"] in A["offboarding_sub_themes"] else "vulnerability" if e["sub_theme"] in A["vuln_sub_themes"]
            else "patching" if e["sub_theme"] in A["patch_sub_themes"] else "other")


_by_bucket = {}
for e in sorted((e for e in recent_sec_all if e["id"] not in _top_ids), key=lambda e: -(e["criticality"] * 60 + e["team_min"])):
    _by_bucket.setdefault(_bucket(e), []).append(e)
recent_sec = []  # a mix: leavers, vulnerabilities, patching and the rest in turn, the costliest of each first
while len(recent_sec) < 9 and any(_by_bucket.values()):
    for b in ("leaver", "vulnerability", "patching", "other"):
        if _by_bucket.get(b) and len(recent_sec) < 9:
            recent_sec.append(_by_bucket[b].pop(0))
_off = [e for e in recent_sec_all if e["sub_theme"] in A["offboarding_sub_themes"]]
_vul = [e for e in recent_sec_all if e["sub_theme"] in A["vuln_sub_themes"] + A["patch_sub_themes"]]
recent_team = sum(e["team_min"] * W(e) for e in recent) / 60
recent_lost_c = sum(e["lost_min_c"] * W(e) for e in recent) / 60
recent_full = sum(W(e) for e in recent if e["blocking"] == "full")

# ---------- chart data
SKIP = ("noise", "recurring_checks", "other")
theme_order = [k for k, _ in sorted(H["theme"].items(), key=lambda kv: -kv[1]["team_h_mo"]) if k not in SKIP]
_asof = datetime.fromisoformat(A["as_of"]); _start = datetime.fromisoformat(A["window_from"])
months_keys = [m for m in T["monthly_human_by_theme"] if not (_start.day != 1 and m == _start.strftime("%Y-%m"))]
_in_progress = _asof.strftime("%Y-%m") if (_asof + timedelta(days=1)).day != 1 else None
top7 = theme_order[:7]
monthly = []
for m in months_keys:
    d = T["monthly_human_by_theme"][m]
    row = {"label": m + (" (in progress)" if m == _in_progress else "")}
    for k in top7:
        row[nm(k)] = d.get(k, 0)
    row["Other"] = sum(v for k, v in d.items() if k not in top7)
    monthly.append(row)
ORIGIN_LABEL = {"human_ask": "requests from the business", "process_generated": "process-generated", "it_internal": "Security / IT internal", "system_alert": "system alerts"}
SER_N, SER_H = "tickets / month", "Security / IT team hours / month"
_od = {r["label"]: r for r in OD["origins"]}
origin_rows = [{"label": ORIGIN_LABEL[o], SER_N: _od[o]["n_mo"], SER_H: _od[o]["team_h_mo"]} for o in ORIGIN_LABEL if o in _od]
HAS_DEPT = OD["department_coverage_pct"] >= 50
_biz = OD["business_by_department"] if HAS_DEPT else OD["business_by_theme"]
biz_rows = [{"label": r["label"] if HAS_DEPT else nm(r["label"]), SER_N: r["n_mo"], SER_H: r["team_h_mo"]} for r in _biz]
alert_rows = [{"label": r["label"], SER_N: r["n_mo"], SER_H: r["team_h_mo"]} for r in OD["alerts_by_category"]]
internal_rows = [{"label": r["label"], SER_N: r["n_mo"], SER_H: r["team_h_mo"]} for r in OD["internal_by_category"]]
ttr_rows = [{"label": nm(k), "median": H["theme"][k]["med_ttr_h"], "80th percentile": H["theme"][k]["p80_ttr_h"]} for k in theme_order]
team_rows = [{"label": nm(k), "direct work": H["theme"][k]["direct_h_mo"], "context switching": H["theme"][k]["switch_h_mo"]} for k in theme_order]
stake_rows = [{"label": nm(k), "conservative": H["theme"][k]["lost_c_h_mo"], "upper": H["theme"][k]["lost_h_mo"]} for k in theme_order]
coord_rows = [{"label": nm(k), "people per request": H["theme"][k]["mean_participants"]} for k in theme_order]
coord2_rows = [{"label": nm(k), "depended on stakeholders outside the team %": H["theme"][k]["third_pct"], "waited over a business day on those stakeholders %": H["theme"][k]["stall_share_pct"]} for k in theme_order]
third_rows = [{"label": nm(k), "depended on stakeholders outside the team %": H["theme"][k]["third_pct"]} for k in theme_order]
nh_subs = sorted(NH["sub_theme"].items(), key=lambda kv: -kv[1]["team_h_mo"])[:10]
nh_rows = [{"label": sub_nm(k), "today": v["team_h_mo"], "with agentic workflows": v["after_team_h_mo"]} for k, v in nh_subs]
carry = sorted(T["carry_load"].items(), key=lambda kv: -kv[1]["median"])[:8]
origin_share = {o: 100 * ALL["origin"][o]["n"] / max(1, sum(v["n"] for v in ALL["origin"].values())) for o in ALL["origin"]}

# ---------- ranking + drill-downs
rank = sorted(H["theme"].items(), key=lambda kv: -kv[1]["score"])


def rank_table():
    coord_h = ("" if LITE else "<th>People / req</th>") + ("" if NOSTAT else "<th>Waited &gt;1 day on outside stakeholders</th>")
    hd = f"<tr><th>Theme</th><th>Score</th><th>Requests / wk</th><th>Sec/IT h / mo</th><th>Business h impacted / mo (cons.)</th><th>Criticality</th>{coord_h}<th>Median TTR</th></tr>"
    body = ""
    top = max([t["score"] for k, t in rank if k not in ("noise", "other")] or [1]) or 1
    for k, t in rank:
        if k in ("noise", "other"):
            continue
        coord = ("" if LITE else f"<td>{f1(t['mean_participants'])}</td>") + ("" if NOSTAT else f"<td>{f0(t['stall_share_pct'])}%</td>")
        score = f"<span class=sc><span><i style='width:{100 * t['score'] / top:.0f}%'></i></span><b>{f1(t['score'])}</b></span>"
        body += f"<tr><td>{nm(k)}</td><td>{score}</td><td>{f1(t['per_week'])}</td><td>{f0(t['team_h_mo'])}</td><td>{f0(t['lost_c_h_mo'])}</td><td>{f1(t['mean_crit'])}</td>{coord}<td>{f0(t['med_ttr_h'])} h</td></tr>"
    return f"<table>{hd}{body}</table>"


def subs_of(theme):
    return sorted(((k, v) for k, v in H["sub_theme"].items() if T["sub_to_theme"].get(k) == theme), key=lambda kv: -kv[1]["score"])


def drill(theme):
    subs = subs_of(theme)
    coord_h = ("" if LITE else "<th>People</th>") + ("" if NOSTAT else "<th>Waited &gt;1 day on outside stakeholders</th>")
    hd = f"<tr><th>Sub-request</th><th>n</th><th>/ wk</th><th>Sec/IT h / mo</th><th>Business h impacted / mo (cons.)</th><th>Typical TTR</th>{coord_h}<th>Could not do the task</th><th class=lft>Tier</th></tr>"
    body = ""
    for k, v in subs:
        coord = ("" if LITE else f"<td>{f1(v['mean_participants'])}</td>") + ("" if NOSTAT else f"<td>{f0(v['stall_share_pct'])}%</td>")
        body += f"<tr><td>{sub_nm(k)}</td><td>{f0(v['n'])}</td><td>{f1(v['per_week'])}</td><td>{f0(v['team_h_mo'])}</td><td>{f0(v['lost_c_h_mo'])}</td><td>{f0(v['med_ttr_h'])} h</td>{coord}<td>{f0(v['full_pct'])}%</td><td class=lft>{TIERS[v['tier']]['label']}</td></tr>"
    top_sub = subs[0][0] if subs else ""
    ex = sorted((e for e in human if e["theme"] == theme and e["sub_theme"] == top_sub), key=lambda e: -(e["team_min"] + e["lost_min_c"]))[:3]
    detail = (lambda e: f"{e['wait_bh']:.0f} business hours, {BLOCK_WORD[e['blocking']]}") if LITE else (lambda e: f"{e['participants']} people, {e['sessions']} IT sessions, {e['wait_bh']:.0f} business hours, {BLOCK_WORD[e['blocking']]}")
    exl = "".join(f"<li>{link(e)} <i>{esc(scrub(e['summary'][:100]))}</i> — {detail(e)}</li>" for e in ex)
    return f"<h3>{nm(theme)}</h3><table>{hd}{body}</table><p><b>Largest sub-request: {sub_nm(top_sub)}.</b> Examples:</p><ul class=examples>{exl}</ul>"


# ---------- recommendation: the assistant's prose when given, otherwise generated from the numbers
TIER_ACTION = {
    "knowledge": "Agentic workflow: answer from captured institutional knowledge, with a person reviewing only the new or wrong answers.",
    "propose_approve": "Agentic workflow: the agent gathers the evidence, prepares the change and proposes it to the right approver; a person decides, the workflow enacts and records it.",
    "perform": "Agentic workflow: the agent performs the known steps and reports; a person reviews the record and the exceptions it raises.",
    "human": "The judgement and the hands-on work stay with a person; the agent gathers the context, drafts, chases the follow-ups and records the outcome.",
}


def auto_reco():
    items = []
    for i, k in enumerate(top3):
        t = H["theme"][k]
        subs = subs_of(k)
        s, sv = (subs[0] if subs else ("", None))
        third = "" if LITE else f", and {f0(t['third_pct'])}% depended on stakeholders outside the team"
        sub_txt = f" The largest sub-request is {sub_nm(s)}: {f0(sv['n'])} requests with a {f0(sv['med_ttr_h'])}-hour median." if sv else ""
        share = 100 * t["direct_h_mo"] / t["team_h_mo"] if t["team_h_mo"] else 0
        split = f" About {f0(share)}% of those Security / IT team hours is direct work; the rest is the team picking requests up again."
        items.append({"title": f"{['First', 'Second', 'Third'][i]}: {nm(k)}.",
                      "text": f"{f1(t['per_week'])} requests a week, {f0(t['team_h_mo'])} Security / IT team hours a month, a median of {f0(t['med_ttr_h'])} hours to resolve{third}.{sub_txt}{split}",
                      "action": TIER_ACTION[t["tier"]]})
    return items


PRI = SM["priorities"]
PRI_BIZ = [x for x in PRI if x["kind"] == "business"]
PRI_INT = [x for x in PRI if x["kind"] == "internal"]


def roi_parts(x):
    """The targeted return for one priority, from the analysis: (figure, what it is) for hours returned, a shorter wait
    (the exposure window on security work) and cost."""
    parts = [(f"{f1(x['it_hours_returned_mo'])} h / mo", f"Security / IT team hours returned ({f1(x['team_h_mo'])} → {f1(x['after_team_h_mo'])})")]
    if x["business_hours_returned_mo"] >= 0.5:
        parts.append((f"{f0(x['business_hours_returned_mo'])} h / mo", "business team impacted hours returned"))
    if x["med_ttr_h"]:
        verb = "resolve" if x["kind"] == "business" else "complete"
        if x["med_ttr_h"] >= 48:
            parts.append((f"{fd(x['med_ttr_h'] / 24)} → {fd(x['after_med_ttr_h'] / 24)} days", f"median time to {verb}"))
        else:
            parts.append((f"{fd(x['med_ttr_h'])} → {fd(x['after_med_ttr_h'])} hours", f"median time to {verb}"))
    parts.append((f"{money(x['cost_reduction_yr'])} / yr", "cost reduction at the stated rates"))
    return parts


def roi_chips(x, label="Target*"):
    return (f"<div class=roi><span class=roil>{label}</span>"
            + "".join(f"<div class=chip><b>{v}</b><span>{l}</span></div>" for v, l in roi_parts(x)) + "</div>")


def why(x):
    custom = (NARR.get("priority_why") or {}).get(x["key"])
    if custom:
        return esc(custom)
    if x["kind"] == "business":
        third = "" if LITE and not x["third_pct"] else f", and {f0(x['third_pct'])}% depended on stakeholders outside the team"
        return (f"{f1(x['per_week'])} requests a week costing {f0(x['lost_c_h_mo'])} business team impacted hours a month; "
                f"{(f0(x['full_pct']) + '% left the requester unable to do the task') if x['full_pct'] >= 10 else 'a median of ' + fd(x['med_ttr_h']) + ' hours to resolve'}{third}.")
    return (f"{f0(x['n'])} tickets taking {f1(x['team_h_mo'])} Security / IT team hours a month that recur whatever the business asks for"
            f"{'; ' + str(int(x['open'])) + ' still open' if x['open'] else ''}.")


def cap(s):
    return s[:1].upper() + s[1:]


pri_list = "<div class=pris>" + "".join(
    f"<div class=pri><div class=n>{i + 1}</div><div><div class=ph><b>{esc(cap(x['name']))}</b>"
    f"{pill('internal Security / IT process' if x['kind'] == 'internal' else 'requests from the business')}</div>"
    f"<p>{why(x)}</p>{roi_chips(x)}</div></div>" for i, x in enumerate(PRI)) + "</div>"

reco_items = NARR.get("recommendation") or auto_reco()
_paired = len(reco_items) == len(PRI_BIZ)
reco = "<div class=pris>" + "".join(
    f"<div class=pri><div class=n>{i + 1}</div><div><div class=ph><b>{esc(x.get('title', ''))}</b></div>"
    f"<p>{esc(x.get('text', ''))}</p><div class=act>{esc(x.get('action', ''))}</div>"
    + (roi_chips(PRI_BIZ[i], "Targeted ROI once the agentic workflow is in place*") if _paired and i < len(PRI_BIZ) else "")
    + "</div></div>" for i, x in enumerate(reco_items)) + "</div>"
if PRI_INT:
    reco += ("<h3>Internal Security / IT processes to take next</h3><div class=pris>" + "".join(
        f"<div class=pri><div class=n>{len(reco_items) + i + 1}</div><div><div class=ph><b>{esc(cap(x['name']))}</b></div>"
        f"<p>{why(x)}</p><div class=act>{TIER_ACTION[x['tier']]}</div>{roi_chips(x, 'Targeted ROI*')}</div></div>" for i, x in enumerate(PRI_INT)) + "</div>")
reco += (f"<p class=muted>* Estimated. Hours are modelled from ticket evidence; the targets apply the tier reductions listed in the appendix; cost uses "
         f"{CUR}{A['it_hourly_rate']} an hour for the Security / IT team and {CUR}{A['business_hourly_rate']} an hour for the business. Judgement stays with your team in every case.</p>")
if not NARR.get("recommendation"):
    reco += "<p class=muted>Generated from the numbers. Add a narrative file to replace this with a written recommendation.</p>"

# ---------- appendix tables
tax_rows = "".join(f"<tr><td><b>{esc(t['name'])}</b></td><td>{esc(t['definition'])}</td><td class=muted>{', '.join(sub_nm(s) for s in t['sub_themes'])}</td></tr>" for t in TAX["themes"])
conf = [e["confidence"] for e in EV]
conf_hist = {b: sum(1 for c in conf if b <= c < b + 0.1 or (b == 0.9 and c >= 1.0)) for b in [0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]}
tier_rows = "".join(f"<tr><td>{k.replace('_', ' ')}</td><td>{v['label']}</td><td>{v['still_human']}</td><td>−{f0(v['sessions'] * 100)}%</td><td>−{f0(v['wait'] * 100)}%</td><td>−{f0(v['chases'] * 100)}%</td></tr>" for k, v in TIERS.items())

# ---------- context layers each improvement depends on (method §14): rationale, decisions, expertise, state + capture note
LAYERS = {
    "application_access": (1, 1, 1, 1, "Why each application has its approver and audit scope; precedent from past grants; the owner registry people carry in their heads; live groups and licences"),
    "sharepoint_folder_access": (0, 1, 1, 1, "Past grants on the same folders; who really owns each site; current permission state"),
    "external_portal_or_data_room": (1, 1, 1, 0, "Why vendor portals are gated as they are; past onboardings per vendor; who administers each"),
    "data_platform_access": (1, 1, 1, 1, "Why environments are separated; past grants per data set; workspace ownership; current role assignments"),
    "distribution_list_membership": (0, 0, 0, 1, "Current membership and the write path to the mail system"),
    "admin_or_privileged_access": (1, 1, 1, 1, "Why privileged and break-glass roles are controlled as they are; past exceptions; who may hold which role; current role state"),
    "application_error_or_crash": (0, 1, 1, 0, "What fixed it last time; the workarounds the desk knows"),
    "ai_tool_setup_or_limits": (1, 1, 0, 1, "Why limits are set where they are; past increases and who approved; live consumption and seats"),
    "install_or_update": (0, 1, 1, 1, "Past approvals of the same software; packaging quirks; device state"),
    "new_application_request": (1, 0, 1, 0, "Why the security review asks what it asks; the review checklist as the reviewers apply it"),
    "travel_or_conditional_access_block": (1, 1, 0, 1, "Why destinations are treated differently; past travel approvals; sign-in policy configuration; calendar"),
    "password_reset_or_lockout": (0, 0, 0, 1, "Current lockout state and the verification path"),
    "mfa_or_authenticator": (0, 0, 1, 1, "Re-registration steps as the desk does them; current authenticator state"),
    "sso_or_profile_issue": (0, 1, 1, 1, "Past fixes per application; application-by-application sign-in quirks; current assignment state"),
    "quarantine_or_blocked_sender": (1, 1, 0, 1, "Why some senders are released and others not; past releases; live quarantine"),
    "shared_mailbox_or_delegation": (0, 1, 1, 1, "Past delegations; mailbox ownership; current delegation state"),
    "monitor_or_dock_or_peripheral": (0, 0, 1, 1, "Troubleshooting the desk knows; asset and peripheral inventory"),
    "laptop_performance_or_fault": (0, 1, 1, 1, "What fixed similar faults; known fixes; device health from device management"),
    "new_hire_onboarding": (1, 1, 1, 1, "Why departments get the profiles they get; past hires as precedent; the exceptions the IT lead carries; live directory"),
    "termination_offboarding": (1, 1, 1, 1, "Why vendor and contractor leavers differ; past offboardings; the runbook as practised; live directory and licences"),
    "leaver_access_confirmation": (0, 1, 1, 1, "Which applications have needed a manual confirmation before; who confirms what; current access per application"),
    "deployment_or_release": (1, 1, 1, 0, "Why the change procedure has its gates; past releases; environment-specific steps"),
    "integration_or_api": (0, 1, 1, 1, "Past integration changes; the inventory in people's heads; current configuration"),
    "daily_health_check": (0, 0, 1, 1, "What a healthy room or service looks like to the person who checks it; live service health"),
    "monitoring_dashboard_review": (0, 1, 1, 1, "Who was told about which failure before; routing the reviewer knows; live dashboards"),
    "message_center_or_service_health_review": (1, 0, 1, 0, "Why some vendor changes matter here; what the reviewer filters on"),
    "endpoint_or_web_policy_change": (1, 1, 1, 1, "Why the baseline is set as it is; past exceptions; current endpoint and web-filter state"),
    "phishing_or_suspected_compromise": (0, 1, 1, 1, "Past triage outcomes; the triage runbook as practised; live sign-in and mail logs"),
    "database_or_storage": (0, 1, 1, 1, "Past scaling decisions; environment limits; current capacity"),
    "dev_environment_or_vm": (1, 1, 1, 1, "Why builds are standardised; past exceptions per project; the build standard; current machine state"),
}


_OWNERSHIP = re.compile(r"owner|owns|inventory|registry|administers|who may hold|asset", re.I)


def layers_for(sub, tier):
    """(discovery and inventory, state and relationships, rationale, decisions and expertise, capture note).
    LAYERS keeps the four v1 marks (rationale, decisions, expertise, state); decisions and expertise merge, and inventory
    is needed wherever live state is read or the note depends on knowing who owns what."""
    r, d, x, s, note = LAYERS[sub] if sub in LAYERS else {"knowledge": (0, 1, 1, 0, ""), "propose_approve": (1, 1, 1, 1, ""), "perform": (0, 0, 1, 1, ""), "human": (0, 1, 1, 1, "")}[tier]
    return (1 if s or _OWNERSHIP.search(note) else 0, s, r, 1 if d or x else 0, note)


top_subs = [k for k, _ in sorted(H["sub_theme"].items(), key=lambda kv: -kv[1]["score"])[:14]]
nh_top = [k for k, _ in nh_subs[:4]]
LAYER_SHORT = ["Inventory", "State", "Rationale", "Decisions", "Workflow"]


def _ret(v):
    return max(0.0, v["team_h_mo"] - v["after_team_h_mo"])


def need_card(k, v):
    """One sub-request: what its workflow returns, and which layers of the graph it has to read before it can act."""
    tier = v["tier"]
    L = layers_for(k, tier)
    wf = tier in ("propose_approve", "perform")
    chips = "".join(f"<span class='lc{' on' if x else ''}'><i>{i + 1}</i>{LAYER_SHORT[i]}</span>" for i, x in enumerate(L[:4]))
    chips += f"<span class=arw>→</span><span class='lc wf{' on' if wf else ''}'><i>5</i>{'Workflow enacts' if wf else 'Agent assists'}</span>"
    note = f"<p><b>To discover, connect or capture:</b> {esc(L[4][0].lower() + L[4][1:])}.</p>" if L[4] else ""
    name = re.sub(r"\b(mfa|sso|ai|vm|api|vpn)\b", lambda m: m.group(1).upper(), cap(sub_nm(k)), flags=re.I)
    return (f"<div class=need><div class=nh><b>{name}</b><span>{f1(_ret(v))} h / mo returned*</span></div>"
            f"<div class=nt>{TIERS[tier]['label']}</div><div class=chain>{chips}</div>{note}</div>")


need_cards = "".join(need_card(k, H["sub_theme"][k]) for k in top_subs)
need_cards_nh = "".join(need_card(k, NH["sub_theme"][k]) for k in nh_top if k not in top_subs)
layer_counts = [0, 0, 0, 0, 0]
layer_hours = [0.0] * 5
for k, v in H["sub_theme"].items():
    if T["sub_to_theme"].get(k) in ("noise", "other"):
        continue
    L = layers_for(k, v["tier"])
    marks = list(L[:4]) + [1 if v["tier"] in ("propose_approve", "perform") else 0]
    for i in range(5):
        layer_hours[i] += _ret(v) * marks[i]
        layer_counts[i] += marks[i] if k in top_subs else 0
ret_total = sum(_ret(v) for k, v in H["sub_theme"].items() if T["sub_to_theme"].get(k) not in ("noise", "other"))
_wf_subs = [k for k in top_subs if H["sub_theme"][k]["tier"] in ("propose_approve", "perform")]

# ---------- potential stale and orphaned requests (method §9)
ST = T["stale"]; EVI = {e["id"]: e for e in EV}
stale = ST["beyond"]
stale_human = [s for s in stale if s["origin"] == "human_ask"]
SW = lambda s: s.get("weight", 1.0)  # noqa: E731  a sampled ticket stands for several, so counts add weights
wn = lambda xs: round(sum(W(x) for x in xs))  # noqa: E731
idle_n = round(sum(SW(s) for s in stale if (s["idle"] or 0) > A["stale_idle_days"]))
by_stale = Counter(); by_idle = Counter()
for s in stale:
    by_stale[s["theme"]] += SW(s)
    if (s["idle"] or 0) > A["stale_idle_days"]:
        by_idle[s["theme"]] += SW(s)
idle_col = ST["idle_known"]


def days_or_dash(x):
    return "–" if x is None else f"{x:.0f} d"



stale_theme_rows = "".join(f"<tr><td>{nm(t)}</td><td>{ST['open_by_theme'].get(t, 0)}</td><td>{f0(n)}</td>{f'<td>{f0(by_idle[t])}</td>' if idle_col else ''}<td>{ST['threshold_days'].get(t, 30):.0f} d</td></tr>" for t, n in by_stale.most_common())
stale_list = "".join(
    f"<tr><td>{link(EVI[s['id']])}</td><td class=lft>{esc(scrub(EVI[s['id']]['summary'][:70]))}</td><td class=lft>{esc(who(EVI[s['id']]['requester'])[:22])}</td>"
    f"<td class=lft>{esc(who((EVI[s['id']]['responders'] or ['unassigned'])[0]))}</td><td>{s['age']:.0f} d</td><td>{days_or_dash(s['idle'])}</td><td class=lft>{BLOCK_WORD[EVI[s['id']]['blocking']]}</td></tr>"
    for s in sorted(stale_human, key=lambda s: -(s["idle"] if s["idle"] is not None else s["age"]))[:15])

# ---------- rule or agentic systems already acting (method §12, detected from bot accounts)
AG = T["agentic"]
done_h = {t: g["h_mo"] for t, g in AG.items()}
UP = ["existing rules and automation", "proposed agentic workflows", "manual human work"]
upside_rows = [{"label": nm(k), UP[0]: done_h.get(k, 0.0),
                UP[1]: max(0.0, H["theme"][k]["team_h_mo"] - H["theme"][k]["after_team_h_mo"]),
                UP[2]: H["theme"][k]["after_team_h_mo"]} for k in theme_order]
agentic_rows = ""
for t, g in sorted(AG.items(), key=lambda kv: -kv[1]["h_mo"]):
    if g["agent_actions"] + g["rule_actions"] < 20 or t in ("noise", "other"):
        continue
    agentic_rows += (f"<tr><td>{nm(t)}</td><td class=lft>{esc(', '.join(system_name(s) for s in g['systems']))}</td><td>{f0(g['agent_actions'] / months)}</td><td>{f0(g['rule_actions'] / months)}</td>"
                     f"<td>{f0(g['cases'])}</td><td>{f1(g['h_mo'])}</td><td class='lft muted'>{', '.join(sub_nm(s) for s in g['subs'])}</td></tr>")

# ---------- charts, drawn here as SVG so the report reads the same where scripts do not run (file previews, mail, PDF)
import math  # noqa: E402

SV = [f"var(--s{i})" for i in range(1, 9)]
# many-part stacks need hues further apart than the cool set: seven distinct hues, and grey for Other
MV = [f"var(--m{i})" for i in range(1, 9)]


def _nice(v):
    v = v or 1
    pw = 10 ** math.floor(math.log10(v))
    f = v / pw
    return (1 if f <= 1 else 2 if f <= 2 else 2.5 if f <= 2.5 else 5 if f <= 5 else 10) * pw


def _fmt(v):
    if abs(v) >= 100:
        return f"{round(v):,}"
    r = round(v * 10) / 10
    return f"{r:,.1f}".rstrip("0").rstrip(".")


def _g(x):
    return f"{x:.1f}".rstrip("0").rstrip(".")


def _table(rows, series, unit=""):
    return ("<details><summary>Table view</summary><table><tr><th></th>" + "".join(f"<th>{esc(x)}</th>" for x in series) + "</tr>"
            + "".join(f"<tr><td>{esc(r['label'])}</td>" + "".join(f"<td>{_fmt(r.get(x) or 0)}{unit}</td>" for x in series) + "</tr>" for r in rows) + "</table></details>")


def _legend(series, colors):
    return "<div class=legend>" + "".join(f"<span><i style='background:{colors[j]}'></i>{esc(x)}</span>" for j, x in enumerate(series)) + "</div>"


def hbar(rows, series, mode="", title="", unit="", colors=None, note=""):
    if not rows:
        return "<p class=muted>No data.</p>"
    Wd, L, R = 960, 210, 70
    grouped, stacked = mode == "grouped", mode == "stacked"
    bh = min(14, 44 / len(series)) if grouped else 18
    gap = 2 if grouped else 0
    row_h = len(series) * (bh + gap) + 14 if grouped else 30
    Ht = len(rows) * row_h + 36
    val = lambda r, k: r.get(k) or 0  # noqa: E731
    mx = _nice(max((sum(val(r, k) for k in series) if stacked else max(val(r, k) for k in series)) for r in rows) * 1.05 or 1)
    x = lambda v: L + (Wd - L - R) * v / mx  # noqa: E731
    C = [SV[i] for i in colors] if colors else SV
    h = f'<svg viewBox="0 0 {Wd} {_g(Ht)}" role="img" aria-label="{esc(title)}">'
    for i in range(5):
        v = mx * i / 4
        h += f'<line x1="{_g(x(v))}" x2="{_g(x(v))}" y1="8" y2="{_g(Ht - 24)}" stroke="var(--grid)" stroke-width="1"/><text class="axis" x="{_g(x(v))}" y="{_g(Ht - 8)}" text-anchor="middle">{_fmt(v)}</text>'
    h += f'<line x1="{L}" x2="{L}" y1="8" y2="{_g(Ht - 24)}" stroke="var(--axis)"/>'
    for i, r in enumerate(rows):
        y0 = 10 + i * row_h
        h += f'<text class="lbl" x="{L - 8}" y="{_g(y0 + (row_h / 2 - 4 if grouped else 13))}" text-anchor="end">{esc(r["label"])}</text>'
        acc = 0
        for j, k in enumerate(series):
            v = val(r, k)
            if stacked:
                x0, w, y = x(acc), max(0, x(acc + v) - x(acc) - (2 if acc > 0 else 0)), y0
                acc += v
                if acc > 0 and j > 0:
                    x0 += 2
            else:
                x0, w, y = L, x(v) - L, y0 + j * (bh + gap)
            if w > 0:
                h += f'<rect data-s="{esc(k)}" data-v="{v}" data-u="{unit}" data-l="{esc(r["label"])}" x="{_g(x0)}" y="{_g(y)}" width="{_g(w)}" height="{_g(bh)}" rx="2" fill="{C[j]}"/>'
            if grouped:
                h += f'<text class="val" x="{_g(x(v) + 6)}" y="{_g(y + bh - 3)}">{_fmt(v)}{unit}</text>'
        if not grouped:
            tot = acc if stacked else max(val(r, k) for k in series)
            h += f'<text class="val" x="{_g(x(tot) + 6)}" y="{_g(y0 + 13)}">{_fmt(tot)}{unit}</text>'
    return (_legend(series, C) if len(series) > 1 else "") + h + "</svg>" + (f"<p class=note>{note}</p>" if note else "") + _table(rows, series, unit)


def columns(rows, series, title=""):
    if not rows:
        return "<p class=muted>No full months in the window.</p>"
    Wd, Ht, L, B, Tp, R = 960, 300, 50, 36, 12, 12
    slot = (Wd - L - R) / len(rows)
    bw = min(44, slot * 0.6)
    mx = _nice(max(sum(r.get(k) or 0 for k in series) for r in rows) * 1.05 or 1)
    y = lambda v: Tp + (Ht - Tp - B) * (1 - v / mx)  # noqa: E731
    h = f'<svg viewBox="0 0 {Wd} {Ht}" role="img" aria-label="{esc(title)}">'
    for i in range(5):
        v = mx * i / 4
        h += f'<line x1="{L}" x2="{Wd - R}" y1="{_g(y(v))}" y2="{_g(y(v))}" stroke="var(--grid)"/><text class="axis" x="{L - 6}" y="{_g(y(v) + 4)}" text-anchor="end">{_fmt(v)}</text>'
    h += f'<line x1="{L}" x2="{Wd - R}" y1="{_g(y(0))}" y2="{_g(y(0))}" stroke="var(--axis)"/>'
    for i, r in enumerate(rows):
        cx, acc = L + slot * i + slot / 2, 0
        for j, k in enumerate(series):
            v = r.get(k) or 0
            if v <= 0:
                continue
            y1, y0 = y(acc + v), y(acc)
            hh = max(0, y0 - y1 - (2 if acc > 0 else 0))
            h += f'<rect data-s="{esc(k)}" data-v="{v}" data-u="" data-l="{esc(r["label"])}" x="{_g(cx - bw / 2)}" y="{_g(y1)}" width="{_g(bw)}" height="{_g(hh)}" rx="2" fill="{MV[j]}"/>'
            acc += v
        h += f'<text class="axis" x="{_g(cx)}" y="{Ht - 12}" text-anchor="middle">{esc(r["label"])}</text><text class="val" x="{_g(cx)}" y="{_g(y(acc) - 6)}" text-anchor="middle">{_fmt(acc)}</text>'
    return _legend(series, MV) + h + "</svg>" + _table(rows, series)


_SER = [SER_N, SER_H]
_OUT = "depended on stakeholders outside the team %"
CHARTS = {
    "c_origin": hbar(origin_rows, _SER, "grouped", "Tickets and Security / IT team hours a month by origin"),
    "c_biz": hbar(biz_rows, _SER, "grouped", "Requests from the business, tickets and team hours a month"),
    "c_alerts": hbar(alert_rows, _SER, "grouped", "System alerts by category, tickets and team hours a month"),
    "c_internal": hbar(internal_rows, _SER, "grouped", "Internal and process-generated work by category, tickets and team hours a month"),
    "c_monthly": columns(monthly, [nm(k) for k in theme_order[:7]] + ["Other"], "Requests from the business by month and theme"),
    "c_ttr": hbar(ttr_rows, ["median", "80th percentile"], "grouped", "Time to resolution by theme", " h"),
    "c_team": hbar(team_rows, ["direct work", "context switching"], "stacked", "Security / IT team hours a month by theme", " h"),
    "c_stake": hbar(stake_rows, ["conservative", "upper"], "grouped", "Business team impacted hours a month by theme", " h"),
    "c_coord": hbar(coord_rows, ["people per request"], title="People involved per request"),
    "c_coord2": (hbar(third_rows, [_OUT], title="Share of requests that depended on stakeholders outside the team", unit="%") if NOSTAT else
                 hbar(coord2_rows, [_OUT, "waited over a business day on those stakeholders %"], "grouped", "Share of requests waiting on stakeholders outside the team", "%")),
    "c_third": hbar(third_rows, [_OUT], title="Share of requests that depended on stakeholders outside the team", unit="%"),
    "c_upside": hbar(upside_rows, UP, "stacked", "Agentic potential by theme", " h", colors=[2, 3, 0]),
    "c_nh": hbar(nh_rows, ["today", "with agentic workflows"], "grouped", "Internal Security / IT processes, today and with agentic workflows", " h", colors=[0, 3]),
}

# ---------- page
_DARK = ("color-scheme:dark;--page:#0d0d0d;--surface:#1a1a19;--ink:#f0efec;--ink2:#c3c2b7;--muted:#9a978f;--grid:#2c2c2a;--axis:#383835;--border:rgba(255,255,255,.10);"
         "--s1:#9872ff;--s2:#009984;--s3:#3d7bea;--s4:#3fa32b;--s5:#a550b2;--s6:#1e9dcc;--s7:#6f5ae0;--s8:#16996d;--m1:#9085e9;--m2:#199e70;--m3:#d95926;--m4:#3987e5;--m5:#c98500;--m6:#d55181;--m7:#0ca30c;--m8:#77756f;--accent:#3d7bea;--warnbg:#2a2412;"
         "--tint:rgba(152,114,255,.13);--goodbg:rgba(63,163,43,.16);--ok:#2fb486;--warn:#d99a1c;--bad:#e66767")
CSS = """
:root{color-scheme:light;--page:#f9f9f7;--surface:#fcfcfb;--ink:#0b0b0b;--ink2:#52514e;--muted:#6f6d68;--grid:#e1e0d9;--axis:#c3c2b7;--border:rgba(11,11,11,.10);
--s1:#7048d8;--s2:#12967f;--s3:#2a6fe0;--s4:#4a962c;--s5:#96309f;--s6:#2f9fd6;--s7:#543dcc;--s8:#137f30;--m1:#6250d6;--m2:#1baf7a;--m3:#eb6834;--m4:#2a78d6;--m5:#eda100;--m6:#e87ba4;--m7:#008300;--m8:#8f8d86;--accent:#2a6fe0;--warnbg:#fff6e0;
--tint:rgba(112,72,216,.06);--goodbg:rgba(74,150,44,.10);--ok:#12865d;--warn:#b97700;--bad:#c93a39}
@media (prefers-color-scheme:dark){:root:not([data-theme=light]){__DARK__}}
:root[data-theme=dark]{__DARK__}
*{box-sizing:border-box} html{scroll-behavior:smooth;scroll-padding-top:12px}
body{margin:0;background:var(--page);color:var(--ink);font:15px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif;-webkit-font-smoothing:antialiased}
.shell{max-width:1260px;margin:0 auto;padding:0 20px;display:grid;grid-template-columns:196px minmax(0,1fr);gap:40px}
nav.toc{position:sticky;top:0;align-self:start;max-height:100vh;overflow:auto;padding:40px 0 24px;font-size:13px}
nav.toc .tt{font-size:11px;font-weight:600;letter-spacing:.06em;text-transform:uppercase;color:var(--muted);margin:0 0 8px 12px}
nav.toc a{display:block;padding:4px 12px;border-left:2px solid var(--grid);color:var(--ink2);text-decoration:none;line-height:1.35}
nav.toc a:hover{color:var(--ink)} nav.toc a.on{border-left-color:var(--accent);color:var(--ink);font-weight:600}
main{min-width:0;padding:36px 0 80px}
@media (max-width:1080px){.shell{display:block;padding:0 16px} nav.toc{display:none}}
h1{font-size:30px;line-height:1.2;letter-spacing:-.01em;margin:0 0 12px}
.meta{display:flex;flex-wrap:wrap;gap:6px;margin:0 0 4px} .meta span{font-size:12.5px;color:var(--ink2);background:var(--surface);border:1px solid var(--border);border-radius:999px;padding:3px 11px}
h2{font-size:21px;line-height:1.3;letter-spacing:-.005em;margin:56px 0 4px;padding-top:20px;border-top:1px solid var(--grid)}
h2 .num{font-size:12px;font-weight:600;color:var(--muted);font-variant-numeric:tabular-nums;letter-spacing:.04em;margin-right:10px;vertical-align:2px}
h2.first{margin-top:28px} .h2sub{color:var(--ink2);margin:0 0 14px;max-width:78ch}
h3{font-size:15.5px;margin:24px 0 6px} .card>h3:first-child{margin-top:0}
p{margin:8px 0} main>p{max-width:84ch} .lead{font-size:16px;font-weight:500;line-height:1.5;margin:10px 0 12px;max-width:78ch}
.muted{color:var(--muted);font-size:13px} a{color:var(--accent)}
.card{background:var(--surface);border:1px solid var(--border);border-radius:12px;padding:18px 20px;margin:12px 0;overflow-x:auto}
.card.warn{background:var(--warnbg)}
.herogrid{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.3fr);gap:12px;margin:16px 0 12px} .herogrid .card{margin:0}
@media (max-width:760px){.herogrid{grid-template-columns:1fr}}
.k{font-size:13px;font-weight:600;color:var(--ink2)} .hero{font-size:64px;font-weight:650;line-height:1.05;letter-spacing:-.02em;margin:6px 0 8px;font-variant-numeric:tabular-nums}
.ret{background:var(--goodbg);border-color:transparent} .ret .stats{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px;margin-top:14px}
.ret .stats b{display:block;font-size:30px;font-weight:650;line-height:1.15;letter-spacing:-.01em;font-variant-numeric:tabular-nums} .ret .stats b small{font-size:13px;font-weight:500;color:var(--ink2);letter-spacing:0}
.ret .stats span{display:block;font-size:12.5px;color:var(--ink2);line-height:1.4;margin-top:4px}
@media (max-width:520px){.ret .stats{grid-template-columns:1fr}}
.bas{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:18px 32px;margin-top:10px}
.ba .bal{font-size:13px;color:var(--ink2);margin-bottom:6px;line-height:1.35} .ba .bar{display:grid;grid-template-columns:52px 1fr 46px;align-items:center;gap:8px;font-size:12.5px;color:var(--ink2);margin:4px 0}
.ba .track i{display:block;height:12px;min-width:2px;border-radius:0 3px 3px 0;background:var(--axis)} .ba .after .track i{background:var(--s4)} .ba .bar b{text-align:right;color:var(--ink);font-variant-numeric:tabular-nums}
.grp{display:flex;align-items:center;gap:8px;font-size:12px;font-weight:600;letter-spacing:.05em;text-transform:uppercase;color:var(--ink2);margin:24px 0 0} .grp i{width:8px;height:8px;border-radius:2px}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(165px,1fr));gap:10px;margin:8px 0 4px} .tiles.six{grid-template-columns:repeat(3,minmax(0,1fr))}
@media (max-width:680px){.tiles.six{grid-template-columns:repeat(auto-fit,minmax(150px,1fr))}}
.tile{background:var(--surface);border:1px solid var(--border);border-radius:12px;padding:13px 15px}
.tile .l{font-size:12.5px;color:var(--ink2);line-height:1.35;min-height:2.7em} .tile .v{font-size:27px;font-weight:650;line-height:1.15;letter-spacing:-.01em;margin:4px 0;font-variant-numeric:tabular-nums}
.tile .v small{font-size:13px;font-weight:500;color:var(--ink2);letter-spacing:0} .tile .d{font-size:12px;color:var(--muted);line-height:1.4}
.pris{display:grid;gap:10px;margin:10px 0} .pri{display:grid;grid-template-columns:30px minmax(0,1fr);gap:14px;background:var(--surface);border:1px solid var(--border);border-radius:12px;padding:16px 18px}
.card .pri{background:var(--page)}
.pri>.n,.layer>.n{width:28px;height:28px;border-radius:50%;background:var(--ink);color:var(--page);font-size:13px;font-weight:600;display:flex;align-items:center;justify-content:center;font-variant-numeric:tabular-nums}
.ph{display:flex;flex-wrap:wrap;align-items:center;gap:8px;font-size:16px;line-height:1.35;min-height:28px} .pri p{margin:4px 0 0;color:var(--ink2)}
.act{margin-top:10px;padding:10px 12px;background:var(--tint);border-radius:8px;font-size:14px}
.roi{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px} .roil{flex-basis:100%;font-size:11px;font-weight:600;letter-spacing:.05em;text-transform:uppercase;color:var(--ink2)}
.chip{flex:1 1 150px;max-width:250px;background:var(--goodbg);border-radius:8px;padding:7px 11px} .chip b{display:block;font-size:16px;font-variant-numeric:tabular-nums;white-space:nowrap} .chip span{display:block;font-size:12px;color:var(--ink2);line-height:1.35}
.pill{display:inline-flex;align-items:center;gap:5px;font-size:11.5px;font-weight:500;color:var(--ink2);background:var(--page);border:1px solid var(--border);border-radius:999px;padding:1px 9px;white-space:nowrap}
.pill.bad::before,.pill.warn::before,.pill.ok::before{content:"";width:6px;height:6px;border-radius:50%} .pill.bad::before{background:var(--bad)} .pill.warn::before{background:var(--warn)} .pill.ok::before{background:var(--ok)}
ul.ev{list-style:none;padding:0;margin:8px 0 12px;background:var(--surface);border:1px solid var(--border);border-radius:12px}
ul.ev li{display:grid;grid-template-columns:52px minmax(0,1fr) 190px;gap:14px;padding:13px 18px;border-bottom:1px solid var(--grid)} ul.ev li:last-child{border-bottom:0}
.when{font-size:12.5px;font-weight:600;color:var(--ink2);padding-top:2px;white-space:nowrap} .what .t{font-weight:600;line-height:1.4} .what .m{font-size:13.5px;color:var(--ink2);margin-top:2px} .what .tags{font-size:12px;color:var(--muted);margin-top:4px}
.cost{display:flex;flex-direction:column;align-items:flex-end;gap:3px;text-align:right} .cost b{font-size:22px;font-weight:650;line-height:1.1;font-variant-numeric:tabular-nums} .cost>span:not(.pill){font-size:12px;color:var(--muted);margin-bottom:2px}
@media (max-width:680px){ul.ev li{grid-template-columns:1fr;gap:6px} .cost{flex-direction:row;flex-wrap:wrap;align-items:baseline;text-align:left;gap:6px}}
.chart{position:relative} .chart svg{width:100%;height:auto;display:block} .legend{display:flex;flex-wrap:wrap;gap:14px;font-size:13px;color:var(--ink2);margin:6px 0 2px} .legend i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:6px;vertical-align:-1px}
.tip{position:absolute;pointer-events:none;background:var(--surface);border:1px solid var(--border);border-radius:6px;padding:6px 9px;font-size:13px;box-shadow:0 2px 8px rgba(0,0,0,.12);display:none;white-space:nowrap}
table{border-collapse:collapse;width:100%;font-size:13.5px;margin:8px 0;color:var(--ink)} th,td{text-align:left;padding:7px 10px;border-bottom:1px solid var(--grid);vertical-align:top;color:var(--ink)}
th{font-size:11.5px;font-weight:600;letter-spacing:.03em;text-transform:uppercase;color:var(--muted);border-bottom-color:var(--axis);vertical-align:bottom} tr:last-child td{border-bottom:0} tr:hover td{background:var(--tint)}
details,summary,.tip{color:var(--ink)} .note{color:var(--ink2);font-size:13px;margin:0 0 6px}
td:not(:first-child),th:not(:first-child){text-align:right;font-variant-numeric:tabular-nums} td:not(:first-child){white-space:nowrap} td:first-child{white-space:nowrap} .tax td:first-child{white-space:normal} .tax td:not(:first-child),.tax th:not(:first-child){text-align:left;white-space:normal}
.sc{display:inline-flex;align-items:center;gap:8px} .sc>span{width:64px;height:6px;background:var(--grid);border-radius:3px;overflow:hidden} .sc i{display:block;height:100%;background:var(--s1)}
details{margin:6px 0} summary{cursor:pointer;color:var(--ink2);font-size:13px} details.fold>summary{font-size:15.5px;font-weight:600;color:var(--ink)} details.fold[open]>summary{margin-bottom:8px}
ul.examples{padding-left:20px} ul.examples li{margin:0 0 4px;font-size:14px}
.ctr{text-align:center!important} td.lft,th.lft{text-align:left!important;white-space:normal!important}
.needs{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:10px;margin:10px 0}
.need{background:var(--surface);border:1px solid var(--border);border-radius:12px;padding:14px 16px} .need p{margin:10px 0 0;font-size:13px;color:var(--ink2);line-height:1.45}
.nh{display:flex;justify-content:space-between;align-items:baseline;gap:10px} .nh b{font-size:15px} .nh span{font-size:12.5px;font-weight:600;color:var(--ok);white-space:nowrap;font-variant-numeric:tabular-nums} .nt{font-size:12.5px;color:var(--muted);margin-top:1px}
.chain{display:flex;flex-wrap:wrap;align-items:center;gap:5px;margin-top:10px} .arw{color:var(--muted);font-size:13px}
.lc{display:inline-flex;align-items:center;gap:5px;font-size:11.5px;color:var(--muted);border:1px dashed var(--axis);border-radius:999px;padding:2px 9px 2px 3px;white-space:nowrap}
.lc i{font-style:normal;font-size:10.5px;font-weight:600;width:16px;height:16px;border-radius:50%;display:inline-flex;align-items:center;justify-content:center;background:var(--grid);color:var(--muted)}
.lc.on{color:var(--ink);border:1px solid transparent;background:var(--tint);font-weight:500} .lc.on i{background:var(--s1);color:#fff} .lc.wf.on{background:var(--goodbg)} .lc.wf.on i{background:var(--s4)}
.vs{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;margin:14px 0} .vs>div{border:1px solid var(--border);border-radius:12px;padding:14px 16px;background:var(--surface)} .vs>div.with{background:var(--goodbg);border-color:transparent}
.vs .k{margin-bottom:6px} .vs ul{margin:0;padding-left:18px;font-size:13.5px;color:var(--ink2)} .vs li{margin:3px 0}
@media (max-width:680px){.vs{grid-template-columns:1fr}}
.srcs{margin:14px 0 0;padding:14px 18px} .srcs .k{margin-bottom:8px} .src{display:flex;flex-wrap:wrap;align-items:baseline;gap:6px 12px;padding:7px 0;border-top:1px solid var(--grid);font-size:13.5px} .src b{font-size:14px} .src span{color:var(--ink2)}
.srcs .more{margin:10px 0 0;padding-top:10px;border-top:1px solid var(--grid);font-size:13px;color:var(--ink2);line-height:1.5} .srcs .more q{quotes:none;font-style:italic;color:var(--ink)}
.graph{border:1px solid var(--border);border-radius:12px;background:var(--page);padding:4px 16px;margin:14px 0 0} .gl{font-size:11px;font-weight:600;letter-spacing:.06em;text-transform:uppercase;color:var(--muted);padding:10px 0 0}
.layer{display:grid;grid-template-columns:28px minmax(0,1fr) 150px;gap:14px;padding:13px 0;border-top:1px solid var(--grid)} .gl+.layer{border-top:0} .layer p{margin:2px 0 0;font-size:13.5px;color:var(--ink2)}
.layer.act{border:0;border-radius:12px;background:var(--goodbg);padding:13px 16px;margin:0 0 14px}
.meter{font-size:12px;color:var(--muted);text-align:right;line-height:1.35} .meter b{font-size:20px;font-weight:650;color:var(--ink)} .meter em{display:block;font-style:normal;margin-top:3px} .meter span{display:block;height:6px;background:var(--grid);border-radius:3px;overflow:hidden;margin:4px 0} .meter i{display:block;height:100%;background:var(--s1)} .act .meter i{background:var(--s4)}
.flow{text-align:center;font-size:12.5px;color:var(--muted);padding:8px 0}
@media (max-width:680px){.layer{grid-template-columns:28px minmax(0,1fr)} .meter{grid-column:2;text-align:left}}
dl.assume{display:grid;grid-template-columns:max-content 1fr max-content 1fr;gap:4px 16px;margin:0;font-size:11.5px;line-height:1.4;color:var(--ink2)} dl.assume dt{font-weight:600;color:var(--ink);white-space:nowrap} dl.assume dd{margin:0}
@media (max-width:820px){dl.assume{grid-template-columns:max-content 1fr}}
text.axis,.axis text,.axis tspan{fill:var(--ink2);font-size:12px} .lbl{fill:var(--ink2);font-size:12px} .val{fill:var(--ink2);font-size:12px}
@media (max-width:640px){.hero{font-size:48px} main{padding:20px 0 60px}}
@media print{nav.toc,.tip{display:none!important} .shell{display:block;max-width:none;padding:0} body{background:#fff;font-size:12.5px} main{padding:0}
 .card,.tile,.pri,ul.ev li,.layer,.need,tr{break-inside:avoid} h2,h3{break-after:avoid} h2{margin-top:30px}}
""".replace("__DARK__", _DARK)

JS = r"""
const S = ['--s1','--s2','--s3','--s4','--s5','--s6','--s7','--s8'].map(v=>`var(${v})`);
function tipFor(el){ let t=el.querySelector('.tip'); if(!t){t=document.createElement('div');t.className='tip';el.appendChild(t);} return t; }
function fmt(v){ return Math.abs(v)>=100? Math.round(v).toLocaleString() : (Math.round(v*10)/10).toLocaleString(); }
function esc(s){ return String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c])); }
function hover(el){ const tip=tipFor(el); el.querySelectorAll('rect').forEach(rc=>{ rc.addEventListener('mousemove',e=>{tip.style.display='block'; tip.innerHTML=`<b>${esc(rc.dataset.l)}</b><br>${esc(rc.dataset.s)}: ${fmt(+rc.dataset.v)}${rc.dataset.u||''}`; const b=el.getBoundingClientRect(); tip.style.left=(e.clientX-b.left+12)+'px'; tip.style.top=(e.clientY-b.top-10)+'px';}); rc.addEventListener('mouseleave',()=>tip.style.display='none'); }); }
document.querySelectorAll('.chart').forEach(el=>hover(el));
const links=[...document.querySelectorAll('nav.toc a')];
if(links.length && 'IntersectionObserver' in window){
  const byId=Object.fromEntries(links.map(a=>[a.getAttribute('href').slice(1),a]));
  const io=new IntersectionObserver(es=>es.forEach(e=>{ if(e.isIntersecting){ links.forEach(a=>a.classList.remove('on')); byId[e.target.id]&&byId[e.target.id].classList.add('on'); } }),{rootMargin:'0px 0px -75% 0px'});
  document.querySelectorAll('main h2[id]').forEach(h=>io.observe(h));
}
window.addEventListener('beforeprint',()=>document.querySelectorAll('details').forEach(d=>d.open=true));
"""

subtitle_bits = [x for x in (org, source) if x]
subtitle = " · ".join(subtitle_bits + [f"{A['window_days']} days to {A['as_of']}",
                                       f"{T['counts']['parents']:,} requests and tickets classified, {HL['business_n']:,.0f} of them from the business, people outside the Security / IT team"])
sample_note = ""
if T["sample"].get("weighted"):
    s = T["sample"]
    sample_note = (f"<b>Sample:</b> the export was too large to judge every ticket, so {s.get('sample_business', 0):,} of {s.get('likely_business', 0):,} likely requests from the business and "
                   f"{s.get('sample_other', 0):,} of {s.get('likely_other', 0):,} other tickets were classified individually, stratified by request type and month, and the results extrapolated per theme. ")
lite_card = ""
if LITE:
    lite_card = ("<div class='card warn'><p><b>Computed from a ticket export without change history.</b> Volume, themes, time to resolution, business team impacted hours, "
                 "potential stale requests and the impact ranking are computed in full. Estimated: " + esc("; ".join(T["estimated"])) + ". "
                 "Not computable from this export, and left out of this report: " + esc("; ".join(T["not_computable"])) + ". "
                 "An export with comments and status history (for example Jira with its changelog) fills these in.</p></div>")
if NOSTAT and not LITE:
    lite_card = ("<div class='card warn'><p><b>Computed from ticket comments without status history.</b> Interruptions, people involved, reminders and "
                 "concurrent workload are computed from the comment history. Not computable from this export: " + esc("; ".join(T["not_computable"])) + ". "
                 "A status-history export fills this in.</p></div>")
waited_tile = (f"<div class=tile><div class=l>Requests that waited on stakeholders outside the team</div><div class=v>{f0(HL['waited_on_others'])}</div><div class=d>sat more than a business day with an approver, reviewer or owner; each one is a loop the Security / IT team had to keep open and chase</div></div>"
               if not NOSTAT else
               f"<div class=tile><div class=l>Requests that depended on stakeholders outside the team</div><div class=v>{f0(sum(W(e) for e in human if e['third_party']))}</div><div class=d>an approver, reviewer, vendor or manager, as judged from the request; how long they waited is not computable from this export</div></div>")
per_person = f" across {n_resp} team members" if n_resp else ""
origin_note = NARR.get("origin_note") or (
    f"{f0(origin_share.get('human_ask', 0))}% of what lands in the queue is a person from the business asking for something. "
    f"Process-generated tickets ({f0(origin_share.get('process_generated', 0))}%), the Security / IT team's own tickets ({f0(origin_share.get('it_internal', 0))}%) "
    f"and system alerts ({f0(origin_share.get('system_alert', 0))}%) make up the rest. All of it costs team time; only the requests from the business have someone waiting.")
coordination = (f"""
<div class=card><h3>People involved per request</h3><p class=muted>Every distinct person who had to act: the requester, the Security / IT team members, approvers, managers, vendors. More people means more hand-offs to track.</p><div class=chart id=c_coord></div></div>
<div class=card><h3>How often requests depend on stakeholders outside the Security / IT team</h3><p class=muted>Share of requests that depended on a stakeholder outside the Security / IT team and the requester (an approver, reviewer, application owner or vendor), and share that sat more than a business day waiting for them. Each one is a loop the team has to keep open, remember and chase, and the requester waits meanwhile. Written reminders are rarer than the waiting suggests ({f0(HL['responder_chases'])} detected across all requests from the business, a lower bound from comment phrasing), which says the chasing happens outside the ticket.</p>{'<p class=note><b>How long they waited is not shown: this export has no status history.</b></p>' if NOSTAT else ''}<div class=chart id=c_coord2></div></div>
<div class=card><h3>Concurrent workload per team member</h3><p class=muted>How many open requests from the business each Security / IT team member was carrying at the same time, on a typical day and at the peak. Every open request is a loop to remember and follow up on.</p>
<table><tr><th>Team member</th><th>Typical open requests</th><th>Peak</th></tr>{"".join(f"<tr><td>{esc(who(k))}</td><td>{f0(v['median'])}</td><td>{f0(v['peak'])}</td></tr>" for k, v in carry)}</table></div>"""
                if not LITE else
                """<div class=card><h3>How often requests depend on stakeholders outside the Security / IT team</h3><p class=muted>Share of requests that depended on a stakeholder outside the Security / IT team (an approver, reviewer, vendor or manager), as judged from the request text. People per request, time spent waiting on those stakeholders and concurrent workload need comment and status history, which this export does not have.</p><div class=chart id=c_third></div></div>""")
realized = (f"""<div class=card><h3>Already realized: rule or agentic systems already acting</h3>
<p>Where a bot account (a ticketing-system rule engine, a workflow tool or an agent) already acts on tickets in this window, what it does and what that is worth in hands-on time. Agent actions are valued at {A['agent_action_min']} minutes each{(' (accounts named ' + esc(', '.join(A['agent_accounts'])) + ')') if A['agent_accounts'] else ''}; rule actions at {A['rule_action_min']} minute each, since most are a field update, not a task.</p>
<table><tr><th>Theme</th><th class=lft>Systems acting</th><th>Agent actions / mo</th><th>Rule actions / mo</th><th>Cases touched</th><th>Hands-on hours / mo returned</th><th class=lft>Where they act</th></tr>{agentic_rows or '<tr><td colspan=7 class=muted>No theme had 20 or more bot actions in the window.</td></tr>'}</table>
<p class=muted>The tiers above are static per sub-request, so work a system already handles can be counted again in the upside (method v1 known limit); this table shows what is already done.</p></div>"""
            if not LITE else
            "<div class=card><h3>Already realized</h3><p class=muted>Rule or agentic systems acting on tickets are detected from bot accounts in the ticket history, which this export does not have.</p></div>")
stale_idle_txt = (f", and {idle_n} of those have had no touch of any kind for more than {A['stale_idle_days']} days" if idle_col else "")

# ---------- summary tiles (v1.2): capacity, business impact, security exposure
def tile(label, value, detail="", unit=""):
    return f"<div class=tile><div class=l>{label}</div><div class=v>{value}{f' <small>{unit}</small>' if unit else ''}</div>{f'<div class=d>{detail}</div>' if detail else ''}</div>"


V, PT, OF = SM["vuln"], SM["patch"], SM["offboarding"]
util_tile = (tile("Team utilization on tickets*", f"{f0(SM['utilization_pct'])}%", f"of {SM['team_size']} team members' working hours ({A['capacity_hours_per_person_month']} h a month each); {f0(SM['utilization_after_pct'])}% with agentic workflows")
             if SM["utilization_pct"] is not None else "")
_ttr = SM["med_ttr_h_business"] or 0
cap_tiles = "".join([
    tile("Total Security / IT team load, all work", f0(team_all), f"hours a month{per_person}; {f0(after_all)} with agentic workflows", "h / mo"),
    tile("Full-time equivalents on tickets", f1(SM["fte"]), f"at {A['fte_hours_per_month']} hours a month; {f1(SM['fte_after'])} with agentic workflows, capacity returned to planned work, not headcount removed", "FTE"),
    util_tile,
    tile("Reactive share of team time", f"{f0(SM['reactive_pct'])}%", "requests from the business and alerts, work the team did not plan; the rest is internal and scheduled work"),
    tile("Estimated team cost of ticket work*", money(SM["it_cost_yr"]), f"a year at {CUR}{A['it_hourly_rate']} an hour fully loaded", "/ yr"),
])
biz_tiles = "".join([
    tile("Requests from the business", f0(HL["business_per_week"]), f"{HL['business_n']:,.0f} in the window, from people outside the Security / IT team", "/ week"),
    tile("Business team impacted hours", f0(lost_c), f"business team work interrupted or delayed while requests were open; conservative, {f0(lost_h)} on the upper assumptions", "h / mo"),
    tile("Requests where the requester could not do the task", f0(SM["blocked_n"]), f"blocked for a median of {fd(SM['blocked_median_bh'])} business hours each, as judged from the request text"),
    tile("Median time to resolve a request", fd(_ttr / 24) if _ttr >= 48 else fd(_ttr), "from opened to resolved, requests from the business", "days" if _ttr >= 48 else "hours"),
    tile("Estimated cost of impacted hours*", money(SM["business_cost_yr"]), f"a year at {CUR}{A['business_hourly_rate']} an hour, conservative", "/ yr"),
])
vuln_detail = (f"{V['open_high']} still open{', the oldest for ' + fd(V['oldest_open_high']) + ' days' if V['open_high'] else ''}; {V['n']} vulnerability tickets in all"
               if V["n"] else "none identified in this export")
sec_tiles = "".join([
    tile("Critical or high vulnerability tickets", f0(V["n_high"]), vuln_detail),
    tile("Time to remediate critical or high", fd(V["median_high"]) if V["median_high"] is not None else "–",
         (f"median days from finding to closed; the slowest 1 in 10 took over {fd(V['p90_high'])} days" if V["median_high"] is not None else "no remediated critical or high tickets in the window"), "days"),
    tile("Patch cycles and emergency patches", f0(PT["n"]), (f"median {fd(PT['median'])} days to complete; {f1(PT['team_h_mo'])} team hours a month" if PT["median"] is not None else "none identified in this export")),
    tile("Time to offboard a leaver", fd(OF["median"]) if OF["median"] is not None else "–",
         (f"median hours from request to access removed; {OF.get('over_target', 0)} of {OF['n']} took longer than {OF.get('target')} hours or are still open" if OF["n"] else "no offboarding tickets identified"), "hours"),
    tile("Potential stale or orphaned requests", f0(SM["stale"]), f"open beyond the normal range for their theme, of {SM['open']} open"),
])
_ret_h, _ret_b = SM["it_hours_returned_mo"], SM["business_hours_returned_mo"]
ret_card = (f"<div class='card ret'><div class=k>Targeted return with agentic, context-driven workflows*</div><div class=stats>"
            f"<div><b>{f0(_ret_h)} <small>h / mo</small></b><span>Security / IT team hours returned to planned work ({f1(SM['fte'] - SM['fte_after'])} FTE)</span></div>"
            f"<div><b>{f0(_ret_b)} <small>h / mo</small></b><span>business team impacted hours returned to the business</span></div>"
            f"<div><b>{money(SM['cost_reduction_yr'])} <small>/ yr</small></b><span>at the stated hourly rates</span></div></div></div>")


def ba(label, before, after):
    """One measure today and at target, as two bars on the same scale."""
    m = max(before, after, 1e-9)
    return (f"<div class=ba><div class=bal>{label}</div>"
            f"<div class=bar><span>Today</span><div class=track><i style='width:{100 * before / m:.1f}%'></i></div><b>{f0(before)}</b></div>"
            f"<div class='bar after'><span>Target*</span><div class=track><i style='width:{100 * after / m:.1f}%'></i></div><b>{f0(after)}</b></div></div>")


before_after = ("<div class=card><h3>Today and with agentic workflows in place*</h3><div class=bas>"
                + ba("Security / IT team hours a month, requests from the business", team_h, after_team)
                + ba("Security / IT team hours a month, all work", team_all, after_all)
                + ba("Business team impacted hours a month, conservative", lost_c, HL["after_lost_c_h_mo_business"]) + "</div></div>")

# one-sentence readings shown above the charts
_th = H["theme"]
lead_ttr = lead_team = lead_stake = ""
if theme_order:
    _k = max(theme_order, key=lambda k: _th[k]["med_ttr_h"] or 0)
    lead_ttr = f"<p class=lead>{cap(nm(_k))} takes longest to resolve: a median of {f0(_th[_k]['med_ttr_h'])} hours, and {f0(_th[_k]['p80_ttr_h'])} hours at the 80th percentile.</p>"
    _k = theme_order[0]
    lead_team = f"<p class=lead>{cap(nm(_k))} takes the most team time: {f0(_th[_k]['team_h_mo'])} of the {f0(team_h)} Security / IT team hours a month spent on requests from the business.</p>"
    _k = max(theme_order, key=lambda k: _th[k]["lost_c_h_mo"])
    lead_stake = f"<p class=lead>{cap(nm(_k))} has the largest impact on the business teams: {f0(_th[_k]['lost_c_h_mo'])} business team impacted hours a month on the conservative assumptions, {f0(_th[_k]['lost_h_mo'])} on the upper.</p>"

SECS = []


def sec(anchor, title, short=None, sub=""):
    """A numbered section heading that also lands in the page navigation."""
    SECS.append((anchor, short or title))
    return (f"<h2 id={anchor}{' class=first' if len(SECS) == 1 else ''}><span class=num>{len(SECS):02d}</span>{title}</h2>"
            + (f"<p class=h2sub>{sub}</p>" if sub else ""))


LAYER_TXT = [
    ("Discovery and inventory", "What exists and who owns it: every identity, application, device, group, vendor and data store, found continuously across your systems instead of kept in a spreadsheet. Nothing can be governed, patched or offboarded that nobody knows is there: the application with no owner, the contractor account no leaver process covers, the server missing from the patch ring."),
    ("State and relationships", "The live state of each of those entities (memberships, licence seats, device health, patch level, sign-in policy, quarantine queues) and how they connect: who reports to whom, which group grants which application, which server runs which service, which vendor holds which data. Read at run time, so a proposal reflects the environment as it is. The relationships are what let an agent answer \"who owns this?\" and \"what else does this change touch?\"."),
    ("Rationale", "How your team operates and why: why that exception is permanent, why this application needs a second approver. It exists in no system, only in a few people, and the way to capture it is to ask while the decision is live."),
    ("Decisions and expertise", "Precedent and know-how. A resolved ticket records that a contractor got ninety days; it does not record that ninety days is the rule unless a flag applies, or which path provisions which application, or which fix worked last time. Structuring past decisions and the expertise your best people carry into something that can be queried is the work, and it compounds with every action taken."),
    ("Agentic workflows", "Knowing when an agent should reason and when a deterministic workflow should run, and composing the two: the agent reads the graph, judges the case and proposes; a person decides; the workflow enacts the approved steps the same way every time and writes the outcome back into the graph."),
]


def layer(i, tail):
    title, text = LAYER_TXT[i]
    share = 100 * layer_hours[i] / ret_total if ret_total else 0
    return (f"<div class='layer{' act' if i == 4 else ''}'><div class=n>{i + 1}</div><div><b>{title}</b><p>{esc(text)}</p></div>"
            f"<div class=meter><b>{f0(layer_hours[i])}</b> of {f0(ret_total)} h / mo<span><i style='width:{share:.0f}%'></i></span>{tail}"
            f"<em>{layer_counts[i]} of the {len(top_subs)} highest-impact sub-requests</em></div></div>")


layers_html = ("<div class=graph><div class=gl>The context graph · four layers of context</div>"
               + "".join(layer(i, "of the targeted return* on requests from the business depends on it") for i in range(4)) + "</div>"
               + "<div class=flow>↓ read by the agent, decided by a person, written back after every action ↓</div>"
               + layer(4, "of the targeted return* is enacted through a workflow once the context is in hand"))
_ex = _wf_subs[0] if _wf_subs else (top_subs[0] if top_subs else "")
_ex_note = layers_for(_ex, H["sub_theme"][_ex]["tier"])[4] if _ex else ""
with_without = (
    "<div class=vs><div><div class=k>A workflow that only sees the ticket</div><ul>"
    "<li>knows what the requester typed, and nothing about what exists, who owns it or what state it is in</li>"
    "<li>can route, remind and close</li>"
    "<li>every lookup, every decision and every follow-up stays with the Security / IT team, so the hours stay where they are</li></ul></div>"
    "<div class=with><div class=k>A workflow that reads the context graph</div><ul>"
    "<li>knows the entity, its owner, its live state and how your team has decided the same question before</li>"
    "<li>prepares the change with the evidence attached and proposes it to the right person</li>"
    "<li>enacts what was approved the same way every time and writes the outcome back, so the next request starts further ahead</li></ul>"
    + (f"<p class=muted style='margin:8px 0 0'>For {sub_nm(_ex)}, that context is: {esc(_ex_note[0].lower() + _ex_note[1:])}.</p>" if _ex_note else "")
    + "</div></div>")


def dd(term, text):
    return f"<dt>{term}</dt><dd>{text}</dd>"


_cap = ("no cap" if A.get("switch_max_share_of_direct") is None else "never more than the request's own direct minutes")
assumptions = "".join([
    dd("Window", f"{A['window_days']} days to {A['as_of']}; recent = last {A['recent_days']} days"),
    dd("Context switching", f"{A['switch_cost_min']} min per re-entry to do real work, at most {A['switch_max_per_request']} per request, {_cap}; none on scheduled work, half on internal tickets"),
    dd("Re-entry", f"one person's touches within {A['session_gap_min']} min count once; status moves, field edits and closes are {A['click_min']}-min clicks"),
    dd("Direct minutes", "estimated per ticket from its text and comments, not from worklogs"),
    dd("Business hours", f"{A['business_day_start']:02d}:00–{A['business_day_end']:02d}:00 {esc(A['timezone'])}, Mon–Fri; a wait is capped at {A['wait_cap_business_hours']} business hours"),
    dd("Impacted share of a wait", "could not do the task 100% / slowed 40% / background 10% (upper); 50% / 15% / 2% (conservative)"),
    dd("New hires", "impacted from the start date until the request completes; half in the conservative case"),
    dd("Follow-ups", f"{A['requester_followup_min']} min per requester follow-up; reminders are found by phrase and are a lower bound"),
    dd("Waiting on outside stakeholders", f"business hours in: {esc(', '.join(A['third_party_states']))}"),
    dd("Alerts and process tickets", f"counted in full only when they show real human work; otherwise {A['glance_min']} min as a glance"),
    dd("Capacity", f"{A['capacity_hours_per_person_month']} working hours per team member a month; 1 FTE = {A['fte_hours_per_month']} hours a month"),
    dd("Cost*", f"{CUR}{A['it_hourly_rate']} an hour for the Security / IT team, {CUR}{A['business_hourly_rate']} for the business; estimates, set your own"),
    dd("Critical or high", f"priority says critical or high, or the blocked work was judged {A['high_criticality']} or more out of 5"),
    dd("Offboarding target", f"{A['offboarding_target_hours']} hours from request to access removed"),
    dd("Targets*", "today's hours and waits less the tier reductions in the appendix; estimates, not commitments"),
    dd("Method", f"version {esc(A['method_version'])}"),
])

# The report ends with the context-graph section and the appendix.

SRC_NAME = {"jira": "Jira", "servicenow": "ServiceNow", "azure_devops": "Azure DevOps", "zendesk": "Zendesk", "freshservice": "Freshservice",
            "slack": "Slack help channel", "csv": "Ticket export (CSV)", "connector": "Ticket system"}
DEPTH = {"full": ("comments and status history", "ok"), "comments": ("comments, no status history", "warn"), "fields": ("ticket fields only, no history", "warn")}
_srcs = T.get("sources") or []
_labels = T.get("source_labels") or {}


def src_row(x, only):
    name = _labels.get(x["source"]) or (source if only and source else SRC_NAME.get(x["source"], x["source"].replace("_", " ").title()))
    how = f"pulled through {x['via']}" if x.get("via") else "from an export file"
    return (f"<div class=src><b>{esc(name)}</b><span>{x['tickets']:,} requests and tickets · {x['from']} to {x['to']} · {esc(how)}</span>"
            f"{pill(DEPTH[x['depth']][0], DEPTH[x['depth']][1])}</div>")


# the work per assignment group, when the export carries one: each leader sees what their own groups carry
_BG = T.get("by_group") or {}
if _BG.get("groups", 0) >= 2 and _BG.get("coverage_pct", 0) >= 30:
    _bg_rows = "".join(f"<tr><td class=lft>{esc(r['label'])}</td><td>{f1(r['n_mo'])}</td><td>{f1(r['business_n_mo'])}</td><td>{f1(r['team_h_mo'])}</td>"
                       f"<td>{f0(r['lost_c_h_mo'])}</td><td>{r['open']:,}</td><td>{r['stale']:,}</td></tr>" for r in _BG["rows"])
    group_card = (f"<div class=card><h3>The work, by assignment group</h3><p class=muted>{f0(_BG['coverage_pct'])}% of tickets carry an assignment group; "
                  f"{_BG['groups']} groups in all, largest Security / IT team time first. Business team impacted hours are conservative and count requests from the business only.</p>"
                  "<table><tr><th class=lft>Assignment group</th><th>Tickets / month</th><th>From the business / month</th><th>Security / IT team hours / month</th>"
                  f"<th>Business team impacted hours / month</th><th>Open</th><th>Stale</th></tr>{_bg_rows}</table></div>")
elif _BG.get("groups", 0) >= 2:
    group_card = (f"<div class=card><h3>The work, by assignment group</h3><p class=muted>Only {f0(_BG['coverage_pct'])}% of tickets carry an assignment group, "
                  "too few to break the work down by group. Add the Assignment group column to the export, or ask the owners to fill it in.</p></div>")
else:
    group_card = ""

_PV = T.get("privacy") or {}
_PV_LABELS = [("credential", "credential", "credentials"), ("email", "email address", "email addresses"), ("phone", "phone number", "phone numbers"),
              ("id_number", "id number", "id numbers"), ("card_number", "card number", "card numbers"), ("account_number", "bank account number", "bank account numbers"),
              ("date_of_birth", "date of birth", "dates of birth"), ("address", "street address", "street addresses"), ("ip_address", "IP address", "IP addresses")]
_pv_bits = [f"{n:,} {one if n == 1 else many}" for k, one, many in _PV_LABELS for n in [(_PV.get("counts") or {}).get(k, 0)] if n]
privacy_note = ("<p class=more><b>Personal data:</b> before any ticket was read, credentials and personal data were masked on the computer that "
                "ran this assessment" + (f" ({', '.join(_pv_bits)})" if _pv_bits else "") + ", and every person was given a stable pseudonym"
                + ("; this copy names them by role" if ARGS.anonymise else "") + ". A name that appears only inside ticket text can survive; spot-check before sharing.</p>") if _PV.get("masked") else ""

sources_card = ("<div class='card srcs'><div class=k>Sources of information</div>"
                + ("".join(src_row(x, len(_srcs) == 1) for x in _srcs) or f"<div class=src><b>{esc(source or 'Ticket export')}</b></div>")
                + "<p class=more>This report covers only what is in the source" + ("s" if len(_srcs) > 1 else "") + " above; requests that never became a ticket "
                "(chat, email, a tap on the shoulder) are not in these figures. It can be extended with more sources: other queues or projects, "
                "Jira, ServiceNow, Azure DevOps, Zendesk, Freshservice, a Slack help channel, or any other tool as a CSV or through a connector. "
                "Ask the skill that produced it, for example <q>How do I add our Azure DevOps work items to this assessment?</q>, "
                "and it will walk you through the export or pull the tickets through a connector, then rebuild the report.</p>" + privacy_note + partial_note + "</div>")

meta = "".join(f"<span>{esc(x)}</span>" for x in ([org] if org else []) + [
    f"{A['window_days']} days to {A['as_of']}", _classified_txt,
    f"{HL['business_n']:,.0f} from the business, people outside the Security / IT team", f"method {A['method_version']}"])

body = f"""
<h1>Security / IT Team Workload Assessment</h1>
<div class=meta>{meta}</div>
{sources_card}

{sec('summary', 'Summary')}
<div class=herogrid>
<div class=card>
<div class=k>Security / IT team hours a month spent on requests from the business</div>
<div class=hero>{f0(team_h)}</div>
<div class=muted>Direct work plus the cost of picking each request up again, across {A['window_days']} days. {f0(team_all)} hours a month across all work, {f1(SM['fte'])} full-time equivalents.</div>
</div>
{ret_card}
</div>
{before_after}
<div class=grp><i style="background:var(--s1)"></i>Team capacity</div><div class=tiles>{cap_tiles}</div>
<div class=grp><i style="background:var(--s2)"></i>Business impact</div><div class='tiles six'>{biz_tiles}{waited_tile}</div>
<div class=grp><i style="background:var(--s3)"></i>Security exposure</div><div class=tiles>{sec_tiles}</div>
{lite_card}

{sec('priorities', 'What to prioritise, why, and the targeted return*', 'Priorities')}
{pri_list}
<p class=muted>* Estimated. Hours are modelled from ticket evidence and the assumptions below; targets apply the tier reductions in the appendix to today's figures; cost uses the stated hourly rates. Judgement stays with your team throughout: the hours returned go back to planned work.</p>

{sec('assumptions', 'Assumptions')}
<div class=card>{('<p class=muted>' + sample_note + '</p>') if sample_note else ''}<dl class=assume>{assumptions}</dl></div>

{sec('recent', f"The last {A['recent_days']} days, as the team lived them", f"Last {A['recent_days']} days", 'Averages over months are easy to argue with; the work of the last two months is what the team still remembers. This section prices that alone.')}
<div class='tiles six'>
{tile('Requests from the business', f0(sum(W(e) for e in recent)), f'since {cut}')}
{tile('Security / IT team hours', f0(recent_team), f"in the {A['recent_days']} days")}
{tile('Business team impacted hours', f0(recent_lost_c), 'conservative')}
{tile('Requests where the requester could not do the task', f0(recent_full), 'as judged from the request text; the rest were slowed or not held up')}
{tile('Leavers and access removals', wn(_off), f"{wn([e for e in _off if not e['resolved_at']])} still open")}
{tile('Vulnerability and patching tickets', wn(_vul), f"{wn([e for e in _vul if e['criticality'] >= A['high_criticality']])} critical or high, {wn([e for e in _vul if not e['resolved_at']])} still open")}
</div>
<h3>Requests from the business that cost the most</h3>
<p class=muted>Security / IT team time and business team time combined.</p>
<ul class=ev>{"".join(narrative(e) for e in recent_top)}</ul>
<h3>Security work in the same {A['recent_days']} days</h3>
<p class=muted>Leavers, vulnerabilities, patching, access reviews and security alerts, whoever raised them. Nobody in the business is waiting on most of these, so they do not show in impacted hours; what they carry is exposure while they stay open.</p>
{('<ul class=ev>' + "".join(narrative_sec(e) for e in recent_sec) + '</ul>') if recent_sec else '<p class=muted>No security tickets were identified in this period.</p>'}

{sec('origin', 'Where the work comes from', 'Where work comes from')}
<p class=lead>{esc(origin_note)}</p>
<div class=card><div class=chart id=c_origin></div><p class=muted>Two bars per origin: how many tickets arrive a month, and the Security / IT team hours they take. A long first bar with a short second one is volume the team only glances at.</p></div>
<div class=card><h3>The business, by {'department' if HAS_DEPT else 'theme'}</h3>{'' if HAS_DEPT else '<p class=muted>This export has no department for the requester, so requests are shown by theme. Add the requester’s department to the export to see who is asking.</p>'}<div class=chart id=c_biz></div></div>
{group_card}
<div class=card><h3>System alerts, by category</h3><div class=chart id=c_alerts></div></div>
<div class=card><h3>The team's own and process-generated work, by category</h3><div class=chart id=c_internal></div></div>

{sec('volume', 'Types of requests by month', 'Volume by month')}
<div class=card><div class=chart id=c_monthly></div><p class=muted>Requests from the business. Full months only; the current month is marked in progress. Themes beyond the top seven are folded into Other.</p></div>

{sec('ttr', 'Time to resolution')}
{lead_ttr}
<div class=card><div class=chart id=c_ttr></div><p class=note>Hours from the request being opened to it being resolved, resolved requests only. The 80th percentile is the point four in five requests resolve within; the slowest fifth take longer than this, and that tail is what the business notices.</p></div>

{sec('teamcost', 'Security / IT team cost by theme', 'Team cost by theme')}
{lead_team}
<div class=card><div class=chart id=c_team></div><p class=muted>Direct work is the classifier's hands-on estimate; context switching is {A['switch_cost_min']} min for each re-entry to do real work, at most {A['switch_max_per_request']} per request, never more than the request's own direct work, and charged only on reactive work. Across all work it is {f0(SM['switch_pct'])}% of team hours.</p></div>

{sec('impact', 'Business team impacted hours by theme', 'Business impact by theme')}
{lead_stake}
<div class=card><div class=chart id=c_stake></div><p class=muted>Hours of business team work interrupted or delayed while a request was open, under the conservative and the upper assumptions about how far the requester was held up. This is the capacity the business teams lose to waiting; the risk carried while security work stays open is shown under security exposure in the summary.</p></div>

{sec('coordination', 'Coordination')}
{coordination}

{sec('stale', 'Potential stale and orphaned requests', 'Stale requests', 'Open beyond the typical resolution time for their theme.')}
<div class=tiles>
{tile('Still open', ST['open'], 'requests and tickets in the window')}
{tile('Beyond the normal range', wn(stale), "open longer than their theme's slowest 1 in 10 and two standard deviations of the mean")}
{tile(f"Untouched for over {A['stale_idle_days']} days", idle_n, 'no comment, assignment or status change by anyone') if idle_col else ''}
{tile('Asked by someone from the business', wn(stale_human), 'someone may still be waiting')}
</div>
<div class=card>
<p>These are the requests most likely to be orphaned: resolved in practice but never closed, waiting on someone who has moved on, or forgotten.</p>
<p class=muted>Because they are still open, these requests sit at the waiting-time cap in the business team impacted hours. Excluding them, the conservative figure is {f0(ST['lost_c_h_mo_excluding'])} hours a month instead of {f0(lost_c)}.</p>
<table><tr><th>Theme</th><th>Open</th><th>Beyond normal range</th>{'<th>Untouched &gt;' + str(A['stale_idle_days']) + ' d</th>' if idle_col else ''}<th>Normal range ends at</th></tr>{stale_theme_rows}</table>
<h3>Requests from the business to resolve or close</h3>
<table><tr><th>Ticket</th><th class=lft>Request</th><th class=lft>Asked by</th><th class=lft>Assigned</th><th>Age</th><th>Idle</th><th class=lft>Requester</th></tr>{stale_list}</table>
<p class=muted>Idle is days since the last comment, assignment or status change by anyone{'' if not LITE else ' (from the export’s last-updated date, when it has one)'}. The agentic workflow for this list is a weekly sweep that asks the requester whether the need still exists, closes the ones that do not, and re-queues the ones that do with the context attached.</p>
</div>

{sec('ranking', 'Impact ranking')}
<div class=card>{rank_table()}<p class=muted>Score = 30% Security / IT team hours + 25% business team impacted hours + 20% criticality of the blocked work + 15% coordination load (reminders, people, waits on outside stakeholders) + 10% recurrence, each normalised to the highest theme.{' Coordination is not computable from this export, so the other four weights are scaled up to sum to 100%.' if LITE else ''}</p></div>

{sec('drill', 'Drill-downs', sub='The three highest-ranked themes, by sub-request.')}
{"".join('<div class=card>' + drill(t) + '</div>' for t in top3)}

{sec('recommendation', 'Recommendation')}
{reco}

{sec('upside', 'Upside with agentic, context-driven workflows', 'Upside')}
<p class=lead>On requests from the business, Security / IT team time would fall from {f0(team_h)} to {f0(after_team)} hours a month, and the business team impacted hours (conservative) from {f0(lost_c)} to {f0(HL['after_lost_c_h_mo_business'])}. Across all origins, Security / IT team time would fall from {f0(team_all)} to {f0(after_all)} hours a month.</p>
<div class=card><div class=chart id=c_upside></div><p class=muted>Each bar is the theme's work in Security / IT team hours a month. Blue is work existing rules and automation already do today (ticketing rules, bots, scripts), valued at the hands-on time a person would have spent. Green is today's hours that the proposed agentic workflows would take on. Purple is the manual work that stays with people.</p><p class=muted>Each sub-request carries a tier: answered from captured institutional knowledge; agent prepares and proposes and a person approves; agent performs and reports; or the judgement and hands-on work stay with a person while the agent gathers context, drafts and tracks. Judgement stays with the team in every tier; what changes is how much of the gathering, drafting, chasing and recording the team still does by hand. The appendix lists the reductions and what the person still does.</p></div>
{realized}
<div class=card><h3>Internal Security / IT processes</h3><p class=muted>Patching, vulnerability remediation, reviews, checks and alerts: the biggest families of work the team raises itself or a process or monitor raises for it, today and with agentic workflows. These hours recur whatever the business asks for.</p><div class=chart id=c_nh></div>
<p class=muted>{'' if LITE else f'Much of this work is triggered by a process or a monitor, and many of these tickets are only glanced at. A process-generated ticket or an alert is counted only when it shows real human work: a comment of substance beyond a stock phrase like "Checklist completed", sub-tasks, or activity across days with a hand-off; the rest count {A["glance_min"]} minutes each. By that rule {sum(e["real_work"] for e in pg):,} of {len(pg):,} process-generated tickets and {sum(e["real_work"] for e in sa):,} of {len(sa):,} alerts carried real work. '}No interruption cost is charged on scheduled work, and the tier reductions are halved for process-generated tickets because the trigger is already handled and only the remainder is in play.</p></div>

{sec('context', 'How to realize true efficiency with a context-aware agentic workflow', 'Context graph')}
<p class=lead>The upside above does not come from a rule engine alone. A workflow can only act on what it knows exists and understands.</p>
<p>That knowledge is a <b>context graph</b>: the security brain that agentic decisions and workflows draw on. It has four layers of context and a fifth that acts on them, and the mix each sub-request needs tells you where to invest rather than just asking the team to be more efficient. The investment is in discovering and connecting the first two, capturing the next two, and composing the fifth.</p>
{layers_html}
{with_without}
<h3>What each of the highest-impact workflows has to know before it can act</h3>
<p class=muted>One card per sub-request, highest impact first. The figure is the Security / IT team hours a month its workflow is targeted to return. The lit steps are the layers of the graph that workflow reads; a workflow cannot run ahead of a layer it depends on, so each lit step is work to do first. Where the last step says "Agent assists", the judgement and the hands-on work stay with a person and the agent gathers, drafts and tracks.</p>
<div class=needs>{need_cards}</div>
{('<h3>Internal Security / IT processes</h3><div class=needs>' + need_cards_nh + '</div>') if need_cards_nh else ''}
<p class=muted>* Estimated, from the tier reductions in the appendix. Hours counted against a layer are the targeted return of every sub-request from the business that reads that layer, so the layers overlap and do not add up.</p>

{sec('appendix', 'Appendix')}
<details class='card fold'><summary>Taxonomy v{esc(TAX['version'])}</summary><table class=tax><tr><th>Theme</th><th>Definition</th><th>Sub-requests</th></tr>{tax_rows}</table></details>
<details class='card fold' open><summary>Upside tiers</summary><table class=tax><tr><th>Tier</th><th>What the agent does</th><th>What the person still does</th><th>IT sessions</th><th>Business waiting</th><th>Reminders</th></tr>{tier_rows}</table></details>
<details class='card fold'><summary>Classification confidence</summary><table><tr><th>Confidence</th><th>Tickets</th></tr>{"".join(f"<tr><td>{b:.1f}–{b + 0.1:.1f}</td><td>{n}</td></tr>" for b, n in conf_hist.items())}</table><p class=muted>{sum(1 for c in conf if c < 0.5)} tickets below 0.5. {T['counts']['parents']:,} parent tickets were classified; {T['counts']['children']:,} sub-tasks roll up into their parent's effort.{'' if not T.get('unclassified_parents') else ' ' + str(T['unclassified_parents']) + ' parent tickets in the window were not classified and are not counted.'}</p></details>
<p class=muted>Generated {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} with the Security / IT Team Workload Assessment method {esc(A['method_version'])}, published by Lume Security.{' Names are anonymised.' if ARGS.anonymise else ''}</p>
"""
for _id, _svg in CHARTS.items():
    body = body.replace(f"<div class=chart id={_id}></div>", f"<div class=chart id={_id}>{_svg}</div>")
toc = "<nav class=toc aria-label='Sections'><div class=tt>In this report</div>" + "".join(f"<a href='#{a}'>{esc(t)}</a>" for a, t in SECS) + "</nav>"
page = f"""<!doctype html>
<html lang=en><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>Security / IT Team Workload Assessment{(' · ' + esc(org)) if org else ''}</title>
<style>{CSS}</style></head><body><div class=shell>{toc}<main>{body}</main></div>
<script>
{JS}
</script></body></html>"""
_label = A.get("team_label") or "Security / IT team"
if _label != "Security / IT team":  # the measured team, renamed when the export covers more than security and IT; the title keeps the assessment's name
    page = page.replace("Security / IT team", esc(_label)).replace("Security / IT Team hours", esc(_label[:1].upper() + _label[1:]) + " hours")
Path(ARGS.out).parent.mkdir(parents=True, exist_ok=True)
Path(ARGS.out).write_text(page, encoding="utf-8")
print(f"report written → {ARGS.out} ({len(page):,} bytes){' · anonymised' if ARGS.anonymise else ''}{' · lite mode' if LITE else ''}")
