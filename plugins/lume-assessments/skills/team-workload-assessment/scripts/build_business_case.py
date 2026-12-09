#!/usr/bin/env python3
"""analysis.json → an editable business case (Markdown) for the person who has to win budget and buy-in.

  python3 build_business_case.py --analysis work/analysis [--narrative work/narrative.json] --out work/business-case.md

Two pages a reader can tailor: the problem in the assessment's own figures, the agentic workflows to fund first with
their targeted return, the security exposure they reduce, what stays with people, and an investment table left for
the reader to fill in. Every figure comes from analysis.json, rounded as the report rounds it; estimated figures are
marked. It names no person: the assessment's figures are by theme, never by individual. Markdown opens in any editor
and converts to a document with one step (paste into a document editor, or convert with the tool you already use).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def f0(x):
    return "–" if x is None else f"{x:,.0f}"


def f1(x):
    return "–" if x is None else f"{x:,.1f}"


def money(cur, x):
    return "–" if x is None else (f"{cur}{round(x, -2):,.0f}" if x >= 1000 else f"{cur}{x:,.0f}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--analysis", required=True, help="the folder cost_model.py wrote")
    ap.add_argument("--narrative", help="narrative.json; its priority_why sentences are reused when present")
    ap.add_argument("--report-name", default="the Team Workload Assessment report", help="how to refer to the full report")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    T = json.loads((Path(a.analysis) / "analysis.json").read_text(encoding="utf-8"))
    N = json.loads(Path(a.narrative).read_text(encoding="utf-8")) if a.narrative and Path(a.narrative).exists() else {}
    A, H, S = T["assumptions"], T["headline"], T["summary"]
    cur = A.get("currency", "$")
    team = A.get("team_label") or "Security / IT team"
    Team = team[:1].upper() + team[1:]
    org = T.get("organisation") or "the organisation"
    why = N.get("priority_why") or {}
    tiers = A["upside_tiers"]
    pri = S["priorities"]

    L = []
    w = L.append
    w(f"# Business case: agentic workflows for the {team}")
    w("")
    w(f"*{org} · {A['window_days']} days to {A['as_of']} · from {f0(T['counts']['parents'])} requests and tickets · method {A['method_version']}. "
      "Figures marked * are estimates from the assessment's stated assumptions; replace any of them with your own.*")
    w("")
    w("## The problem")
    w("")
    w(f"- **{Team} time.** The team spends **{f0(H['team_h_mo_all'])} {team} hours a month** on ticket work "
      f"({f1(S['fte'])} full-time equivalents), {f0(H['team_h_mo_business'])} of them on requests from the business. "
      f"{f0(S['reactive_pct'])}% of it is reactive: work the team did not plan.")
    if S.get("utilization_pct") is not None:
        w(f"- **Capacity.** That is {f0(S['utilization_pct'])}% of {S['team_size']} team members' working hours.*")
    w(f"- **Cost to the team.** About **{money(cur, S['it_cost_yr'])} a year** at {cur}{A['it_hourly_rate']} an hour fully loaded.*")
    w(f"- **Cost to the business.** People outside the team lose **{f0(H['lost_h_mo_conservative'])} business team impacted hours a month** "
      f"waiting on requests (conservative; {f0(H['lost_h_mo_upper'])} on the upper assumptions), about **{money(cur, S['business_cost_yr'])} a year**.*")
    if S.get("blocked_n"):
        w(f"- **Work stopped.** {f0(S['blocked_n'])} requests left the requester unable to do the task, for a median of "
          f"{f1((S.get('blocked_median_bh') or 0))} business hours each.")
    v, o = S["vuln"], S["offboarding"]
    if v["n"]:
        w(f"- **Security exposure.** {f0(v['n_high'])} critical or high vulnerability tickets, {f0(v['open_high'])} still open; "
          f"critical or high take a median of {f1(v['median_high'])} days to remediate.")
    if o["n"]:
        w(f"- **Leavers.** Access is removed a median of {f0(o['median'])} hours after the request, against a {o.get('target')}-hour target; "
          f"{f0(o.get('over_target'))} of {f0(o['n'])} missed it or are still open.")
    if S.get("stale"):
        w(f"- **Stale work.** {f0(S['stale'])} open requests are past the normal range for their kind of work.")
    w("")
    w("## What to fund first")
    w("")
    w("| Workflow | What the agent does | " + f"{Team} hours returned / month* | Business team impacted hours returned / month* | Median time to resolve* | Cost reduction / year* |")
    w("|---|---|---|---|---|---|")
    for p in pri:
        tier = tiers.get(p["tier"], {}).get("label", p["tier"])
        ttr = f"{f0(p['med_ttr_h'])} → {f0(p['after_med_ttr_h'])} h" if p.get("med_ttr_h") is not None else "–"
        biz = f0(p["business_hours_returned_mo"]) if p["kind"] == "business" else "–"
        w(f"| {p['name'][:1].upper() + p['name'][1:]} | {tier} | {f1(p['it_hours_returned_mo'])} | {biz} | {ttr} | {money(cur, p['cost_reduction_yr'])} |")
    w("")
    for p in pri:
        if why.get(p["key"]):
            w(f"- **{p['name'][:1].upper() + p['name'][1:]}.** {why[p['key']]}")
    if any(why.get(p["key"]) for p in pri):
        w("")
    w("## The return")
    w("")
    w(f"- **{f0(S['it_hours_returned_mo'])} {team} hours a month** go back to planned work "
      f"({f1(S['fte'] - S['fte_after'])} full-time equivalents of capacity; no headcount is removed).*")
    w(f"- **{f0(S['business_hours_returned_mo'])} business team impacted hours a month** returned to the people waiting on requests.*")
    w(f"- **{money(cur, S['cost_reduction_yr'])} a year** at the stated rates.*")
    if v["n"] and v.get("median_high_after") is not None:
        w(f"- **Exposure.** Critical or high vulnerabilities closed in a median of about {f1(v['median_high_after'])} days instead of {f1(v['median_high'])}.*")
    if o["n"] and o.get("median_after") is not None:
        w(f"- **Leavers.** Access removed in a median of about {f0(o['median_after'])} hours instead of {f0(o['median'])}.*")
    w("")
    w("## Investment")
    w("")
    w("Fill in from the proposal you are evaluating.")
    w("")
    w("| Item | One-time | Recurring (a year) |")
    w("|---|---|---|")
    for p in pri:
        w(f"| {p['name'][:1].upper() + p['name'][1:]} | | |")
    w("| Internal time (reviews, approvals, access) | | |")
    w("| **Total** | | |")
    w("")
    w(f"Year-one return = {money(cur, S['cost_reduction_yr'])} cost reduction* ÷ (one-time + recurring). Payback in months = one-time ÷ (monthly cost reduction − monthly recurring).")
    w("")
    w("## What stays with people")
    w("")
    w("Judgement stays with the team in every workflow. Agents gather the context, prepare the change and propose it; a person decides, "
      "and the approved steps run the same way every time and are recorded.")
    w("")
    for key in sorted({p["tier"] for p in pri}):
        t = tiers.get(key)
        if t:
            w(f"- **{t['label']}:** {t['still_human']}.")
    w("")
    w("## Assumptions and evidence")
    w("")
    w(f"- Window: {A['window_days']} days to {A['as_of']}; {A['capacity_hours_per_person_month']} working hours per team member a month.")
    w(f"- Rates: {cur}{A['it_hourly_rate']} an hour for the {team}, {cur}{A['business_hourly_rate']} for the business, fully loaded estimates.")
    w("- Hands-on minutes per ticket are estimated from the ticket text, not time tracking. Targets apply the tier reductions in the report's appendix.")
    if T.get("lite"):
        w("- Built from an export without change history: coordination and waiting on stakeholders outside the team are not measured.")
    if (T.get("sample") or {}).get("weighted"):
        w(f"- Built from a sample of {f0(T['counts']['parents'])} classified tickets, extrapolated per theme.")
    if (T.get("privacy") or {}).get("masked"):
        w("- Credentials and personal data were masked on the computer that ran the assessment before any ticket was read.")
    w(f"- The full figures, method and every assumption are in {a.report_name}.")
    w("")
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text("\n".join(L), encoding="utf-8")
    print(f"business case written → {a.out} ({len(pri)} workflows; fill in the investment table)")


if __name__ == "__main__":
    main()
