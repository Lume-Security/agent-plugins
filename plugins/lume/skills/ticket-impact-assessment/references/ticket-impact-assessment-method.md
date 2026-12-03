<!-- Published copy of the Security / IT Ticket Impact Assessment method, version v1.2.
     Rules, defaults and numbers match the source method document; customer names and internal file paths are removed.
     How this skill implements it, and where it deviates, is in references/implementation-notes.md. -->

# Security / IT Ticket Impact Assessment: method

Method version **v1.2**, 2026-12-01 (v1 locked 2026-10-26, v1.1 2026-11-17). Owner: Lume Security.

## 1. Vocabulary rules

These apply to every surface a customer reads.

- "Automation" and "automated" describe only automation that already exists in the customer's data: ticketing-system rules, bots, scripts. What an agentic system does, or would do, is always "agentic workflows", "context-driven workflows", "agent actions". Never say automation for the upside.
- Never "AI" anything. Say Lume Security Platform, Lume Security Agent, Lume Security Intelligence. One exception: the name of a ticket category describes what the customer asked for and keeps the customer's own term, so a category about their AI tools is named that way (for example "AI tool setup or limits", "AI governance").
- Every hours figure names its party: **Security / IT team hours** or **business team impacted hours**. Never "lost", never a bare "hours".
- Requests "from the business" means requests from people outside the Security / IT team. Never "from people".
- A requester who could not proceed "could not do the task". Never "fully blocked".
- Plain statistics. "Median" and "80th percentile" are fine; explain the 80th percentile below the chart, not in the legend.
- Judgement stays with people in every tier. No tier may read as removing people, and hours returned are capacity returned to planned work, never headcount removed.
- Cost figures and every "after" or target figure are marked estimated.

## 2. Inputs and the normalized record

Every source maps to one `InterruptEvent` (see `scripts/bid_common.py`). The core reads only this shape.

| Field | Needed for | If missing |
|---|---|---|
| id, source, created_at, summary, requester | everything | not computable |
| resolved_at | time to resolution, waiting, stale | treat as open |
| body, thread_text | classification | classify on summary only, lower confidence |
| touches with actor and kind (comments, status, hand-offs) | interruptions, glance rule, chases, participants | **lite mode** (section 2.1) |
| parent key, sub-tasks | rollup of steps into the parent | each ticket counts alone |
| status history | waiting on stakeholders outside the team, stall | waiting share not computed |
| worklog minutes | calibrating direct minutes | classifier estimate only |

A parent ticket is the unit. Sub-tasks roll into their parent: their touches count toward the parent's sessions and their existence counts as evidence of real work.

### 2.1 Lite mode

Most CSV exports have no change history and only partial comments. When touches are missing, the implementation must still produce the report, compute what it can, and print which measures were not computable:

- **Computable:** volume, themes, time to resolution, business team impacted hours, stale requests, impact score from the measures that exist.
- **Estimated:** Security / IT team hours become direct minutes plus one interruption per business request.
- **Not computable, and said so:** waiting on stakeholders outside the team, people involved, concurrent workload, chases, the glance rule, agentic work already done.

## 3. Identification rules

- **Responders (the Security / IT team):** any human account assigned to, or making an internal comment on, at least **5** tickets in the window. Status changes alone never qualify, since approvers and requesters move statuses too. An explicit responder list overrides discovery.
- **Bots:** Jira `accountType = app`; emails starting `svc.`; names or emails containing `automation`, `agent for jira`, `merge agent`, or starting `svc `; system senders containing `microsoftexchange`, `alerts@microsoft`, `noreply`, `no-reply`, `donotreply`, `do-not-reply`. Bots are never participants.
- **Agentic systems:** the Lume account (display name starting `svc lume`) and the ticketing system's rule engine (other bot accounts). Counted separately in section 12.
- **Origin** of each parent ticket, assigned by the classifier:
  - `human_ask`: a person outside the Security / IT team asked for something or reported a problem.
  - `it_internal`: a Security / IT team member filed work for the team.
  - `process_generated`: opened by a process (Lume, a rule engine, a schedule, an HR-driven joiner or leaver).
  - `system_alert`: a machine-sent email or alert landed as a ticket.

## 4. Classification

- **Taxonomy:** `taxonomy.json` v2, 13 themes plus `other`, each with sub-themes, and a sub-theme alias table that folds invented names back in. A classifier may invent a sub-theme with a note; the alias table is how those are absorbed.
- **Per-ticket output:** origin, theme, sub-theme, blocking (`full`, `degraded`, `background`, `none`), direct minutes, criticality 1 to 5, third party needed, chase touches, confidence. The schema and rules are in `references/classifier-instructions.md`.
- **Blocking and criticality are about the requester's work.** Non-business origins get `none` and 1 unless a named person is clearly waiting.
- **Batching:** about 50 tickets per model call. Repeated machine-generated families (alerts, bounces, per-application leaver notices, recurring checks) may be classified by rule. Every business request gets an individual judgement.
- **Sampling** (skill only, when the export is too large): classify every business request up to 1,500, a stratified sample of the rest, and extrapolate per theme. Print the sample size.

## 5. Security / IT team hours

Per parent ticket, over its own and its sub-tasks' responder touches.

1. **Sessions:** one responder's touches within **30 minutes** count as one session.
2. **Work session:** a session with a substantive comment (40 or more characters and not a stock phrase such as "Checklist completed", "See notes", "Done") or a hand-off to a person.
3. **Interruptions** = work sessions, capped at **2** per request. Beyond that it is a project being worked, not an interruption.
4. **Clicks:** every other session (status moves, field edits, closes) counts **2 minutes**. A session that only closes a step an agent created counts as a click.
5. **Switch cost:** **10 minutes** per interruption, multiplied by origin: business requests 1.0, alerts 1.0, internal 0.5, process-generated 0. Interruption research (Mark, Gonzalez and Harris) reports about 23 minutes to fully resume an interrupted task; that is time to resume, not time lost, so the method charges 10.
6. **Switch cap:** the switch cost charged on a request is never more than that request's own direct minutes. Re-entry overhead cannot exceed the work itself.
7. **Glance rule:** a process-generated ticket or an alert counts only when it shows real human work: a substantive comment, sub-tasks, or activity on two or more days with a hand-off. Otherwise it is a glance: **2 minutes**, no sessions.
8. **Security / IT minutes** = direct minutes + min(interruptions × 10 × origin factor, direct minutes) + clicks × 2.

Context switching should land well under a third of team hours. With the v1 values (23 minutes, cap of 3, no switch cap) it was about half, which readers did not find believable. Those values remain available as parameters and reproduce the v1 reference figures.

### 5.1 Capacity and cost

- **Full-time equivalents** = Security / IT team hours a month ÷ **160**.
- **Utilization** = Security / IT team hours a month ÷ (team size × **160** hours). Team size is the discovered responders unless given.
- **Reactive share** = team hours on business requests and alerts ÷ all team hours.
- **Cost** = hours × a fully loaded hourly rate. Defaults **$75** for the Security / IT team and **$60** for the business; both are parameters the customer should set, and every cost figure is marked estimated.
- Hours returned are capacity returned to planned work. Never present them as headcount removed.

### 5.2 Security exposure

Computed from the same tickets, for all origins:

- **Critical or high:** the ticket's priority says critical or high, or its criticality is 4 or more.
- **Vulnerabilities** (sub-theme `vulnerability_remediation`): tickets, critical or high count, open now and the age of the oldest, median and slowest-1-in-10 days from opened to closed.
- **Patching** (sub-theme `patching_cycle`): tickets, median days to complete, team hours a month.
- **Offboarding** (sub-themes `termination_offboarding`, `leaver_access_confirmation`, `access_removal`): median hours from request to access removed, and how many took longer than the target of **24 hours** or are still open.
- A ticket export shows when the ticket closed, not when the system was actually patched or the account disabled. Say so where it matters.

## 6. Business team impacted hours

For business requests.

- **Waiting** = business hours from created to resolved (or to the as-of date if open), capped at **160** business hours. Business hours are **09:00 to 17:00, Monday to Friday**, in the customer's timezone (for example America/New_York).
- **Impacted** = waiting × blocked fraction, in two scenarios:

| Blocking | Upper | Conservative |
|---|---|---|
| full | 1.0 | 0.5 |
| degraded | 0.4 | 0.15 |
| background | 0.1 | 0.02 |
| none | 0 | 0 |

- **New hires:** the new hire, not the person who filed the request, is the impacted party. They count as fully impacted from their start date (parsed from the request) until completion; 50% in the conservative scenario.
- **Follow-ups:** each requester follow-up adds 10 minutes; each requester reminder 10 minutes.
- Lead with the conservative figure; show the upper one beside it. Compare like with like: a conservative "before" is compared only with a conservative "after".

## 7. Coordination

- **People involved:** distinct humans who acted on the ticket or its steps, requester included, bots excluded.
- **Needed someone outside the team:** classifier's third-party flag.
- **Waited over a business day on others:** business hours spent in the third-party waiting states, more than 8. Default states: Waiting for approval, Awaiting Cyber Review, Awaiting CAB approval, Escalated, Awaiting implementation. Configurable per customer.
- **Reminders:** phrase rules over short comments (`scripts/cost_model.py` CHASE). A lower bound only; the chasing mostly happens outside the ticket. Do not chart it.
- **Concurrent workload:** open business requests per primary responder per day, median and peak, each request counted at most 120 days.

## 8. Time and windows

- **Window:** 180 days by default. **Recent window:** the last 60 days, priced on its own and narrated.
- **Time to resolution:** median and 80th percentile, resolved tickets only. Note below the chart: the 80th percentile is the point four in five requests resolve within; the slowest fifth is what the business notices.
- **Monthly charts:** full months only; drop a partial first month; label the current month "(in progress)".

## 9. Potential stale and orphaned requests

- **Normal range per theme** = the larger of the 90th percentile and mean + 2 standard deviations of resolved durations.
- **Beyond normal range:** open tickets older than their theme's normal range. **Untouched:** of those, no touch of any kind for more than 30 days.
- Report business impacted hours with and without them, since open tickets sit at the waiting cap.

## 10. Impact score

Per theme, each input normalized to the highest theme, then weighted:

| Input | Weight |
|---|---|
| Security / IT team hours per month | 0.30 |
| Business team impacted hours per month (upper) | 0.25 |
| Mean criticality | 0.20 |
| Coordination: reminders per request + people / 3 + waited-over-a-day share | 0.15 |
| Requests per week | 0.10 |

The top three themes by score are the recommendation.

## 11. Upside tiers

Every sub-request carries a tier (defaults in `scripts/cost_model.py` TIER_BY_SUB, falling back to TIER_BY_THEME, then `propose_approve`).

| Tier | What the agent does | What the person still does | IT sessions | Business waiting | Reminders |
|---|---|---|---|---|---|
| knowledge | Answers from captured institutional knowledge | Reviews when wrong or new | −90% | −95% | −95% |
| propose_approve | Prepares and proposes | Reads the evidence, decides, owns the exception | −70% | −60% | −90% |
| perform | Performs and reports | Reviews the record and raised exceptions | −95% | −90% | −95% |
| human | Gathers context, drafts, chases, records | The decision and the physical or engineering work | −20% | −20% | −50% |

- Reductions apply to direct minutes and interruptions, multiplied by an origin factor: business requests and alerts 1.0, IT-internal 0.7, process-generated 0.5.
- **Known limit in v1:** tiers are static per sub-request, so work an agentic system already handles is cut again. Section 12 shows what is already done; a per-case "already agentic" flag is the v2 fix.

## 12. Agentic work already done

- Count bot actions per theme, split into the Lume account and the rule engine. Exclude the noise theme.
- **Value:** for joiner and leaver cases Lume acted on, the pre-Lume baseline hands-on minutes minus what people still spend; elsewhere **5 minutes per Lume action** and **1 minute per rule action**.
- **Upside chart:** one stacked bar per theme: done by an agentic system today, can still move to agentic workflows (today's hours minus the tier remainder), stays with people (the tier remainder).
- **Already realized section:** a row per theme with agentic actions (system, actions per month, cases touched, hands-on hours returned), then the measured value for any workflow with a before-and-after baseline.

## 13. Realized value on a workflow (joiner and leaver)

- **Unit:** one provisioning request per joiner or leaver, steps rolled in. Per-application termination notices and reviewer replies are confirmation traffic, not cases.
- **Baseline:** cases before the agent's first action on that family. **Steady state:** the last 6 weeks; the ramp months between are excluded.
- **Measures per case:** hands-on minutes (direct + 2 per step clicked closed), Security / IT minutes, business impacted hours (new-hire rule), days to complete (median, closed cases), people involved per family, recorded steps.
- **Realized to date** = sum over agent-era cases of baseline minus actual. **Run rate** = (baseline − steady) × cases per month. Lead with the run rate.
- Print the caveats the data calls for: baseline size, volume changes, and any measure that moved the wrong way with its reason.

## 14. Context layers

The capability section is titled **How to realize true efficiency with a context-aware agentic workflow**. The layers together are the **context graph**, the security brain that agentic decisions and workflows draw on. Each of the top 14 sub-requests is marked on five columns (marks and capture notes in `scripts/build_report.py` LAYERS):

- **Discovery and inventory:** what exists and who owns it: identities, applications, devices, groups, vendors, data stores, found continuously across systems. Marked wherever live state is read or the capture note depends on knowing who owns what.
- **State and relationships:** the live state of those entities and how they connect (who reports to whom, which group grants which application, which server runs which service, which vendor holds which data), read at run time.
- **Rationale:** how the team operates and why.
- **Decisions and expertise:** precedent for exceptions, stakeholders and processes, together with what the best people know but have not written down. One column; v1 had two.
- **Agentic workflow:** knowing when an agent reasons and when a deterministic workflow runs, and composing them; the outcome is written back into the graph. Marked for the `propose_approve` and `perform` tiers.

## 15. Report

Title: **Security / IT Ticket Impact Assessment**. Section order:

1. Summary.
   - Headline: Security / IT team hours on business requests, what remains with agentic workflows, total hours and full-time equivalents.
   - One line with the targeted return: team hours returned, business team impacted hours returned, cost at the stated rates.
   - Tiles in three groups. **Team capacity:** total load, full-time equivalents, utilization, reactive share, estimated cost. **Business impact:** requests per week, business team impacted hours, requests where the requester could not do the task and their median blocked time, median time to resolve, estimated cost, requests that waited on stakeholders outside the team. **Security exposure:** critical or high vulnerability tickets, time to remediate, patch cycles, time to offboard a leaver, potential stale requests (section 5.2).
   - **What to prioritise, why, and the targeted return:** a bulleted list of the top three themes by score and up to two internal Security / IT processes (the non-business sub-requests with the most hours to return). Each has one sentence of why and a target: team hours returned a month, business team impacted hours returned a month, median time to resolve after the tier's waiting reduction, cost a year. Every target is marked estimated.
2. Assumptions, as a compact small-print grid.
3. The last 60 days, as the team lived them: the business requests that cost the most, then security work in the same period (leavers, vulnerabilities, patching, reviews, alerts), whoever raised it.
4. Where the work comes from: tickets a month and team hours a month per origin; then the business by department (by theme when the export has no department), alerts by category, and the team's own and process-generated work by category.
5. Volume: types of requests by month.
6. Time to resolution.
7. Security / IT team cost by theme (direct work and context switching).
8. Business team impacted hours by theme.
9. Coordination: people per request; how often requests depend on stakeholders outside the Security / IT team; concurrent workload per team member.
10. Potential stale and orphaned requests, beyond the typical resolution time for each theme.
11. Impact ranking.
12. Drill-downs for the top three themes.
13. Recommendation: one item per top-three theme, each ending with its targeted return once the agentic workflow is in place; then the internal Security / IT processes to take next.
14. Upside: the stacked chart with three segments, **existing rules and automation** (blue), **proposed agentic workflows** (green), **manual human work** (orange); already realized; **Internal Security / IT processes** (v1: "load that is not demand").
15. How to realize true efficiency with a context-aware agentic workflow (section 14).
16. Appendix: taxonomy, tiers with what the person still does, classification confidence.

Charts: grouped bars label every bar; axis text uses the secondary ink; tables set their ink explicitly for dark mode; every chart has a table view.

## 16. Parameters

All of these are inputs with these defaults and are printed in the Assumptions section.

| Parameter | Default |
|---|---|
| Window, recent window | 180 days, 60 days |
| Timezone, business hours | customer's; 09:00–17:00 Mon–Fri |
| Waiting cap | 160 business hours |
| Session gap | 30 minutes |
| Switch cost, interruption cap, switch cap, click | 10 minutes, 2 per request, the request's direct minutes, 2 minutes |
| Requester follow-up, reminder | 10 minutes, 10 minutes |
| Full-time equivalent, capacity per team member | 160 hours a month |
| Hourly rates (team, business) | $75, $60; estimates, set per customer |
| Critical or high | criticality 4 or more, or priority says so |
| Offboarding target | 24 hours |
| Glance | 2 minutes |
| Responder threshold | 5 tickets |
| Blocked fractions | section 6 |
| Third-party waiting states | section 7 |
| Score weights | section 10 |
| Tier reductions, origin factors | section 11 |
| Lume action, rule action value | 5 minutes, 1 minute |
| Steady-state window for realized value | 6 weeks |

## 17. Known limits

- Direct minutes are classifier estimates unless worklogs exist.
- Tiers are static (section 11).
- Reminders are a lower bound.
- Lite mode cannot see coordination.
- Security exposure is read from ticket open and close times, not from the systems themselves (section 5.2).
- Targets apply static tier reductions to today's figures; they are estimates, not commitments.
- The taxonomy was grounded on one customer; expect new sub-themes and absorb them through the alias table.

## Change log

- **v1.2, 2026-12-01:** renamed Security / IT Ticket Impact Assessment, and the team is "Security / IT" throughout. Context switching cut to 10 minutes per interruption, at most 2 per request, never more than the request's direct minutes (was 23, 3, no cap); requester reminders 10 minutes (was 23). New summary measures: full-time equivalents, utilization, reactive share, estimated cost at stated rates, blocked requests, vulnerability, patching and offboarding exposure (sections 5.1, 5.2). Summary and recommendation carry priorities with a targeted return. Recent window lists security work; origins show tickets and hours with department and category breakdowns. Upside segments renamed and recoloured; "load that is not demand" becomes Internal Security / IT processes. Context layers become the context graph: discovery and inventory, state and relationships, rationale, decisions and expertise, agentic workflow. First implemented in this skill (1.3.x).

- **v1.1, 2026-11-17:** "automated" allowed for automation already in the data, never for the upside; a conservative "before" is compared only with a conservative "after".

- **v1, 2026-10-26:** first locked version, from the analysis of one customer's service desk, January to October 2026.
