# Implementation notes (skill, method v1)

How this skill implements `team-workload-assessment-method.md`, where it deliberately differs from the hosted Lume version, and how it was checked.

## Pipeline

`import_*` → `events.jsonl` (one InterruptEvent per ticket, `bid_common.py`) → `prepare_batches.py` (parents only, rule noise, machine families, sampling, batches of 50) → the assistant writes `out_*.jsonl` → `classify_status.py --expand` → `cost_model.py` (`analysis.json`, `events_scored.jsonl`) → `build_report.py` (one HTML file).

## Deviations from the method, by design

- **§12 already realized** is generalised: "rule or agentic systems already acting", detected from bot accounts (method §3 bot rules). Accounts whose display name starts with a prefix in `agent_accounts` are valued at 5 minutes an action, every other bot at 1 minute. No product is named.
- **§13 realized value on a workflow** (the joiner and leaver before-and-after) is not in the skill. It needs a known first-agent date and a baseline per family, which a one-off export does not carry.
- **Parameters** that were customer-specific in the reference run are inputs: timezone, responder list, third-party waiting states, agent accounts, organisation name.
- **Window:** 180 days back from the as-of date (default: the latest date in the export); when the export is shorter, rates use the span actually present.
- **Lite mode (§2.1):** the score drops the coordination input and scales the other four weights to sum to 1; Security / IT minutes are direct minutes plus one interruption on each request from the business; the coordination section, concurrent workload and the already-realized table are replaced by a statement that they are not computable.
- **Sampling (§4):** every likely request from the business up to 1,500 (300 with `--profile chat`, for chat apps, where one conversation classifies everything) (likely = requester is neither a bot nor on the team), a stratified sample beyond that and of other tickets (default 600, 100 with `--profile chat`; strata = likely origin × request type × month). Each sampled ticket carries weight stratum size ÷ sampled; sums, counts and shares are weighted, medians and percentiles are taken over the sample.
- **Families (§4):** machine-sent tickets whose summaries share a template (numbers, dates, keys and trailing names removed) and occur 5+ times are classified once per family; bounces and auto-replies from system senders are classified by rule. Nothing from a person is rule-classified.
- **Comments-only mode** (extends §2.1): when touches exist but no status history does (ServiceNow with the journal column and no metrics export, Jira JSON without a changelog, Slack), waiting on stakeholders outside the team is reported as not computable rather than zero; everything else is computed as in full mode.
- **ServiceNow units:** incidents and requested items are the parents; catalog tasks roll into their requested item; request (REQ) rows are not counted. Requested items have no resolved date, so a closed state plus the last update stands in. Work-note authors count as internal commenters for responder discovery. Waiting-on-others defaults for ServiceNow data: On Hold, Awaiting Vendor, Awaiting Change, Awaiting Problem, Pending, Awaiting Approval, Waiting for Approval, Requested.
- **Anonymise** (not in the method): names to stable pseudonyms, names and emails scrubbed from summaries, links dropped.

## Verification

1. **Real data, full mode.** The cost model and the Jira importer were checked field for field against an earlier implementation of the method on a real service desk's tickets. None of that data is in this skill.
2. **Synthetic data, lite mode.** `assets/sample/service-desk-sample.csv` (452 invented tickets: the original 360, 68 security tickets added in 1.3.0 and 24 vulnerability-update, patching, audit-evidence and incident-investigation tickets added in 1.7.0) run end to end: the CSV mapping detected ServiceNow, 15 tickets were rule-classified, 6 machine families covered 106, and the assistant (Claude, for the stored fixtures) classified the other 331 in 7 batches. Result with `assets/sample/config.json` under method v1.2: 249 requests from the business, **30** Security / IT team hours a month on them, **64** across all work (0.4 FTE, context switching 10% of team hours), **124** conservative business team impacted hours, 27 critical or high vulnerability tickets with a 12-day median to remediate, 37 offboarding tickets with a 60-hour median.
3. **Repeatable checks.** `python3 plugins/lume-assessments/dev/team-workload-assessment/verify.py` in the repository re-runs the synthetic checks: every importer, all four samples end to end, sampling, the merged multi-source report, and a check that no script makes a network call.

## ServiceNow, checked on a real instance (2026-11-30)

Run against a ServiceNow developer instance's own exports (67 incidents, 6 requested items, 1 catalog task, metrics and audit rows): every non-empty journal cell parsed with no entries missed (86 entries across 38 tickets), headers were field names, dates ISO-like without an offset, `metric_instance` and `sys_audit` had the column shapes assumed, and the list's Export → CSV menu and column labels matched the guide. Three fixes came out of it: "Guest" openers are people, `sys_audit` logs each incident state change twice (as `state` and `incident_state`), and audit rows name logins, which are now matched to people's names. Not exercised there: exports above 10,000 rows, non-default date formats, customised state labels.
