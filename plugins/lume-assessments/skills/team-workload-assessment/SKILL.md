---
name: team-workload-assessment
description: Security / IT Team Workload Assessment (formerly the Ticket Impact Assessment) for a Security / IT service desk. Turns service-desk tickets (Jira, ServiceNow or Azure DevOps with full history; Zendesk, Freshservice or any CSV; a Slack help-channel export; or tickets pulled through a connected MCP server) into a shareable HTML report that themes the requests, prices them in Security / IT team hours and business team impacted hours, finds stale and orphaned requests, measures utilization, cost, time to remediate vulnerabilities and to offboard leavers, ranks themes by impact and shows the targeted return of agentic, context-driven workflows. Use it whenever someone wants to understand what their IT, security or help desk spends its time on, which requests hurt the business most, how long requests wait, where tickets go stale, or wants a data-backed case for improving the service desk, even if they only say "analyse our helpdesk tickets", "where does IT's time go", "run a ticket impact assessment", attach a ticket CSV, ask how to get their tickets out of Jira, ServiceNow or Azure DevOps for this, or ask how to add another source to an assessment they already have.
license: Apache-2.0 (LICENSE.txt and NOTICE.txt in this folder)
---

# Security / IT Team Workload Assessment

You turn a service-desk export into the **Security / IT Team Workload Assessment** report, following method **v1.2** (`references/team-workload-assessment-method.md`, the single source of truth; if anything here disagrees with it, the method wins). Everything runs locally on the user's own export with the Python scripts in `scripts/` (standard library only). The scripts do every number; your job is the judgement the scripts cannot make: mapping columns, classifying tickets, and writing the recommendation. Credentials and personal data are masked, and people replaced by pseudonyms, on the user's computer before you read any ticket (step 2), so the batches carry placeholders and pseudonyms instead of passwords, phone numbers and the names of people the import saw. Masking is pattern-based and has stated limits (step 2).

## Where you are running

This skill works in any assistant that can read these files and run Python 3.9 or later: a chat app with a code tool (Claude, ChatGPT, Microsoft Copilot, Gemini) or a coding agent on the user's machine (Claude Code, Cowork, Codex, Gemini CLI, GitHub Copilot). Before step 1, check what you have, because three things change how you work. The skill never connects to a ticket system itself and never handles a token: tickets arrive as exported files, or through a connector the user has set up in their assistant.

- **Can you run the scripts?** Run `python3 scripts/classify_status.py --help`. If you cannot run Python, or cannot read the files in this folder, say so and stop. Never produce the report, or any figure in it, by reading the export and estimating: every number comes from the scripts.
- **Can you hand work to parallel workers** (sub-agents or separate sessions)? That decides the profile in step 3 and how you classify in step 4.
- **Do you have a connector (MCP server) to the user's ticket system?** Then you can pull the tickets yourself instead of asking for an export: `references/connectors.md`. If you do not, the user exports a file; never ask for an API token or password, and never use one pasted into the chat.

Paths in this file are relative to the folder that holds this `SKILL.md`. If the skill arrived as an attached zip, unzip it first and work from there.

The work has seven steps. Tell the user briefly what you are doing at each one, because the full run takes a while on a large export.

## Words you use (binding, method §1)

These apply to the report and to everything you say about it, because the report is meant to be shared with people outside IT:

- "Automation" names only what already exists in the customer's data: ticketing rules, bots, scripts ("existing rules and automation"). What an agentic system does, or would do, is never "automation" or "automated": say agentic workflows, context-driven workflows, agent actions, institutional knowledge.
- Hours returned go back to planned work. Never frame a result as headcount removed.
- Never say "AI" (AI agent, AI-powered, …). Say agent, agentic workflow.
- Every hours figure names its party: **Security / IT team hours** or **business team impacted hours**. Never "lost hours", never a bare "hours".
- Requests "from the business" means from people outside the Security / IT team. Never "from people" or "from users".
- A requester who could not proceed "could not do the task", never "was fully blocked".
- Judgement stays with people in every tier. Nothing you write may read as removing people.

These rules govern your prose. They do not steer classification: use the taxonomy's theme and sub-theme names as they are (a request about an AI tool belongs in `ai_tool_setup_or_limits`), because those names describe what the business asked for.

## Step 1 · Intake

Find the export (an attached file, a path the user gave, or ask).

**No export yet, or not sure how to get one?** That is the most common starting point, so help with it rather than stopping. Ask which tool the desk runs on, then read the matching guide and walk the user through it one step at a time, waiting for each file:
- Jira / Jira Service Management → `references/jira-export.md`
- ServiceNow → `references/servicenow-export.md`
- Azure DevOps Boards → `references/azure-devops-export.md`
- a connector to the ticket system is connected to you, and the user prefers that to exporting → `references/connectors.md`
- anything else → `references/export-guide.md`

When a file arrives, look at it before computing anything: the importers print what they found and what is missing (no history column, unreadable dates, tasks without parents). If the export is thin, say what one more step would add to the report and let the user choose; a lite report now is often worth more to them than a full one next week.

If the user just wants to see what this does, use the synthetic sample `assets/sample/service-desk-sample.csv` (452 invented tickets from "Example Holdings", including leavers, vulnerability findings and updates, patching, audit evidence requests, incident investigations and security alerts, with a department per requester) with its ready-made `assets/sample/config.json` (skip the intake questions), and say it is synthetic. For a ServiceNow-shaped demo, or to show what an export with history adds, use `assets/sample/servicenow/` (incident, requested item, catalog task, request and metric CSVs for the same kind of invented desk). For a Jira-shaped demo use `assets/sample/jira/`: `page-001.json` and `page-002.json`, Jira search results with comments and change history (import the folder with `import_jira_json.py` for the full report), and `jira-export.csv`, the same tickets as an issue-navigator CSV (lite). For an Azure DevOps-shaped demo use `assets/sample/azure-devops/`: an invented security and infrastructure board (project "Security Engineering") as work items with their updates and comments (import the folder with `import_azure_devops.py`). Every sample carries the same kinds of security work: vulnerability updates, patching, audit evidence and incident investigation. To show one report over several sources, import each sample to its own events file and combine them with `merge_events.py`. Each sample folder has a ready-made `config.json` (timezone America/New_York, as of 2026-09-30). Pick the sample that matches the tool the user said they run; if they did not say, use the CSV sample and mention the other three.

Make a work folder next to the export (in a chat sandbox, wherever you keep files the user can download), e.g. `bid-work/`. Then ask, in one message, only what you cannot infer. Each has a default, so the user can just say "go":

| Question | Default |
|---|---|
| Organisation name for the title | none |
| Timezone of the service desk (business hours are 09:00 to 17:00 there) | UTC; ask, it matters for waiting time |
| Who is on the Security / IT team? (names or a file) | discovered: anyone assigned to, or commenting internally on, 5+ tickets; the importer writes the list to `team-members.txt` for the user to check |
| What should the report call the team? (`team_label`) | "Security / IT team"; set it when the export covers more, e.g. "Security, IT and digital teams" |
| Any agent accounts acting on tickets (display-name prefixes)? | none; every bot counts as a rule engine |
| Status names that mean "waiting on stakeholders outside the team" (approval, review, CAB) | method §7 list; read the real status names from the import output before asking |
| Window (`window_days`): six months or twelve? | 180 days back from the latest date in the export. Offer 360: it shows annual audit, access-review and patch cycles, but a busy desk's export then passes ServiceNow's 10,000-row limit, so export a quarter at a time |
| Fully loaded hourly cost of a Security / IT team member and of a business employee (`it_hourly_rate`, `business_hourly_rate`, `currency`) | $75 and $60; say they are placeholders, the cost figures are marked estimated |
| Team size, if not everyone on the team shows up in tickets (`team_size`) | the discovered team members; used for utilization |
| Will the report be shared outside the team? (anonymise names) | no; people are already pseudonyms in every report (step 2), and `--anonymise` replaces those with "Requester 12" / "Team member B" |
| Do they want an editable business case as well as the report? | no; offer it when someone has to win budget or buy-in (step 7) |

Write the answers to `bid-work/config.json`; any key of `ASSUMPTIONS` in `scripts/cost_model.py` can be set there, spelt exactly as it is there (the hourly rates are `it_hourly_rate` and `business_hourly_rate`). `cost_model.py` stops on a key it does not know, so a misspelt key never leaves a default in the report unnoticed. The timezone must be an IANA name or a fixed offset such as `+03:00`; the scripts stop when it cannot be loaded, and a fixed offset always works. On the command line write a negative offset with an equals sign, `--timezone=-05:00`, or some Python versions read it as an option:

```json
{"organisation": "Example Holdings", "source_label": "ServiceNow export", "timezone": "America/New_York",
 "agent_accounts": [], "third_party_states": ["Awaiting Approval"], "window_days": 180}
```

## Step 2 · Import

Pick the importer by what the export is. All write `bid-work/events.jsonl`.

- **ServiceNow** (one or more list exports or Table API files; incidents, requested items, catalog tasks, optional status history):
  ```bash
  python3 scripts/import_servicenow.py --input incident.csv sc_req_item.csv sc_task.csv [more.csv …] [--history metric_instance.csv] --out bid-work/events.jsonl --timezone <tz> [--responders "A,B"] [--exclude-types "<type>,<type>"]
  ```
  Read its printout: record types, journal coverage, status-history coverage, states seen, tasks without parents, and how many tickets have no assignment group. Ask about record types it does not know or flags as probably not the team's work (procurement, asset bookkeeping) before counting them. Before the export, `references/servicenow-export.md` step 0 helps the user find every assignment group and record type the teams work in. `references/servicenow-export.md` says what to do about each. Show the user the states it saw and ask which mean waiting on stakeholders outside the team if they differ from the defaults it prints.
- **Jira JSON with history** (issues pulled through a Jira connector and saved, or any saved REST search with `expand=changelog`): `python3 scripts/import_jira_json.py --input jira-export/ --out bid-work/events.jsonl [--site-url …] [--responders …]`
- **Azure DevOps work items** (pulled through an Azure DevOps connector, or saved from the REST API, with their `updates` and `comments`): `python3 scripts/import_azure_devops.py --input ado-export/ --out bid-work/events.jsonl --timezone <tz> [--requester-field …] [--responders …]`. Read `references/azure-devops-export.md` for what to check afterwards (who the requester is, which work item types are service-desk work).
- **Tickets pulled through a connector**, saved as plain records: `python3 scripts/import_records.py --input bid-work/pulled/ --out bid-work/events.jsonl --source <tool> --via "<connector name>" --timezone <tz>` (`references/connectors.md` has the record shape).
- **CSV (any other tool, or a Jira or Azure DevOps CSV):** two steps, because a wrong column silently corrupts every number:
  ```bash
  python3 scripts/import_csv.py inspect --input tickets.csv --mapping bid-work/mapping.json
  ```
  Show the user the proposed mapping (it prints sample values) and confirm the four that matter most: ticket id, created date, resolved date, requester. Check the date order line; if it says ambiguous, look at the values and set `"date_order"` to `dayfirst` or `monthfirst`. Edit `mapping.json` for anything wrong (`"columns": {"resolved": ["Resolved Time"]}`), then:
  ```bash
  python3 scripts/import_csv.py run --input tickets.csv --mapping bid-work/mapping.json --out bid-work/events.jsonl --timezone <tz> [--responders "A,B"]
  ```
  Column names per tool are in `references/export-guide.md`; read it if the user asks how to export, or if `inspect` misses a required field.
- **Slack help channel** (workspace export folder): `python3 scripts/import_slack.py --export-dir slack-export --channel help-it --out bid-work/events.jsonl [--responders …]`

How much history the export carries decides how much is computed, and the cost model prints which case applies:

- **Full** (comments and status history: Jira JSON, Azure DevOps JSON, ServiceNow with journal and status history, Slack, connector pulls that include both): everything.
- **Comments only** (ServiceNow with the journal column but no status history): everything except time spent waiting on stakeholders outside the team.
- **Lite** (a plain CSV, method §2.1): volume, themes, time to resolution, business team impacted hours, stale requests and the ranking are computed; Security / IT hours are estimated; waiting on stakeholders outside the team, people involved, concurrent workload, reminders, the glance rule and agentic work already done are not computable. 

Tell the user up front which case they are in and what one more export step would add.

**Then mask, every time, before anything is read for classification:**

```bash
python3 scripts/redact_events.py --events bid-work/events.jsonl
```

It masks credentials (passwords, PINs, keys, tokens, connection strings) and personal data (email addresses, phone numbers, id, card and account numbers, dates of birth, addresses, IP addresses) in every ticket's text, and replaces every person with a stable pseudonym (`person_3f9a1c7e`) in the person fields and in the text. Bot and system accounts keep their names. `prepare_batches.py` refuses events that have not been masked. With several sources, merge first and mask the merged file once. Relay its counts to the user ("masked 37 credentials and 412 email addresses; 89 people have pseudonyms"), and say that some things can survive: a person named only inside ticket text, who never appears as a requester, assignee, participant or commenter; a bare first or last name that is also an ordinary word (Will, Page), or written in lowercase; and an unusual credential format, such as a password written with no label. Ask the user to spot-check a few tickets.

It writes `people-key.json` (the pseudonym key and who is behind each pseudonym) next to the events, and the importer writes `team-members.txt` next to its output (in `bid-work/imports/` each importer run overwrites it, so check it after each import). All of these hold real names and stay on the user's computer: never open them, quote them or paste them into the conversation, never attach them to the report, and tell the user to keep them. If the user asks who a pseudonym is, tell them to look it up in `people-key.json` themselves.

**More than one source, or adding one later.** A desk is often spread over several places (two Jira projects, Jira plus an Azure DevOps board, tickets plus a Slack help channel). Import each to its own file under `bid-work/imports/` (for example `imports/jira.jsonl`, `imports/ado.jsonl`) and leave those files unmasked, combine them with `python3 scripts/merge_events.py --inputs bid-work/imports/a.jsonl bid-work/imports/b.jsonl --out bid-work/events.jsonl`, then mask the merged file (the step above) before step 3. The files in `imports/` hold real names and stay on the user's computer, like `people-key.json`. The report opens with a **Sources of information** box listing each source, its ticket count, date range, how it was pulled and how much history it carries, and it tells the reader they can ask you to add more. When a user comes back with that question ("how do I add our Azure DevOps work items?"), read the matching guide, import the new source into `bid-work/imports/` too, merge every source in `imports/` again into a fresh `bid-work/events.jsonl` (replacing the masked one, which `redact_events.py` would refuse to mix with unmasked events), run `redact_events.py` on it (the same `people-key.json` keeps every person's pseudonym, as long as `events.jsonl` stays in the same folder), and re-run from step 3. If the first source was imported straight into `events.jsonl` and masked, import it again into `imports/` first. The classifications already written for unchanged batches can be reused only if `prepare_batches.py` produces the same batches, so check with `classify_status.py` rather than assuming. Name the sources for the report with `"source_labels": {"jira": "Jira project HELP", "azure_devops": "Azure DevOps · IT Service Desk"}` in `config.json`.

## Step 3 · Prepare classification batches

```bash
python3 scripts/prepare_batches.py --events bid-work/events.jsonl --out bid-work/classify --profile <full|chat>
```

If the folder already holds judgements (`out_*.jsonl`) the script stops: batches and family ids are numbered by position, so after a new import old judgements would land on different tickets. Use a new `--out` folder, or pass `--discard-judgements` to delete them and start again.

Use `--profile full` where you can hand batches to parallel workers (most coding agents). Use `--profile chat` in a chat app or anywhere you classify every batch yourself in one conversation: it caps the individual judgements at about 400 so the run finishes in one sitting.

It rolls sub-tasks into their parents, classifies obvious machine noise by rule, groups repeated machine-sent tickets into families, and writes batches of about 50. For large exports it samples (every likely request from the business up to the profile's cap, a stratified sample of the rest) and **prints the sample size; repeat that number to the user**, because the report's figures are extrapolated from it.

## Step 4 · Classify

Read `references/classifier-instructions.md` and `references/taxonomy.json` first. Then, for every `batch_NNN.jsonl`, write `out_NNN.jsonl` in the same folder: one JSON line per ticket, same order, the fields and rules in the instructions. Classify `families.jsonl` once per family into `out_families.jsonl`.

- Judge each ticket from its summary, body and comment excerpts. Every request from the business gets its own judgement.
- **Do not classify by template.** When many tickets share a title it is tempting to judge one and copy the answer to the rest, by hand or with a script. Don't: the title is the same but the body, comments, resolution time and who is waiting are not, and blocking, criticality, direct minutes and reminders are exactly what differ. A report built that way prices every "access request" identically and hides the slow, painful ones the reader most needs to see. The only tickets judged as a group are the machine-sent families in `families.jsonl`.
- **Too many to read one by one?** Reduce the number honestly instead: re-run step 3 with `--profile chat`, or lower `--max-business` / `--max-other`, so a stratified sample is judged properly and the report says so. A sample read carefully beats a full set judged by pattern.
- If you can run parallel workers, hand out batches in parallel: give each one the instructions path, the taxonomy path, its batch path and its output path, and nothing else. Otherwise work through the batches in order.
- When all are written:
  ```bash
  python3 scripts/classify_status.py --dir bid-work/classify --expand
  ```
  It exits non-zero and names the problem while any output is missing, short or invalid. Fix those and run it again until it is clean. If it lists invented sub-themes that clearly mean an existing one, add them to `sub_theme_aliases` in `references/taxonomy.json` (copy it into the work folder first and pass `--taxonomy` to the next scripts if you cannot edit the skill).

## Step 5 · Compute

```bash
python3 scripts/cost_model.py --events bid-work/events.jsonl --classify bid-work/classify --out bid-work/analysis --config bid-work/config.json
```

It stops, and names them, when a ticket in the batches has no judgement, because every total would come out low. Finish those. Pass `--allow-partial` only if the user accepts an incomplete report; the report then states how many tickets are missing. It prints the headline and, in lite mode, exactly which measures it could not compute. Read the printout and `bid-work/analysis/analysis.json` (`headline`, then `tables.human.theme` for the top three) before writing anything. Sanity-check: if Security / IT hours per team member look implausible (say over 160 a month each), a mapping or timezone is probably wrong; go back rather than publish.

## Step 6 · Write the recommendation

Write `bid-work/narrative.json` from the numbers in `analysis.json`:

```json
{"recommendation": [
  {"title": "Access and permissions first.", "text": "What the numbers say: volume, Security / IT team hours, time to resolution, the largest sub-request, where the time goes.", "action": "The agentic workflow that fits its tier, and what context it needs."}],
 "priority_why": {"access_permissions": "One sentence on why this is a priority, for the summary at the top.", "vulnerability_remediation": "…"},
 "origin_note": "One or two sentences on where the work comes from, from origin_detail."}
```

One recommendation item per top-three theme, in rank order, and one `priority_why` sentence per entry in `summary.priorities` (keyed by its `key`: the three themes plus up to two internal Security / IT processes). Do not write the targeted return yourself: the report takes hours returned, the shorter time to resolve and the cost from `analysis.json` and marks them estimated. `assets/sample/narrative.json` is a worked example for the sample data. Use only figures from `analysis.json`, rounded as the report rounds them; name the party of every hours figure; keep the judgement with people (the tiers in method §11 say what the person still does). If you skip this file the report generates a plainer recommendation from the numbers.

## Step 7 · Report

```bash
python3 scripts/build_report.py --analysis bid-work/analysis --narrative bid-work/narrative.json --out bid-work/team-workload-assessment.html [--anonymise]
```

People are pseudonyms in every report, because step 2 masked them before anything was read. `--anonymise` goes further: it replaces the pseudonyms with "Requester 12" / "Team member B", scrubs email-shaped text from ticket summaries and from the narrative you wrote, and drops ticket links; make that copy whenever the report leaves the team. With `team_label` set, the report calls the team by that name; its title keeps the assessment's name. Check a few summaries yourself, and tell the user to spot-check too: the scrubber only knows the pseudonyms, so it cannot remove a real name that masking missed.

**Business case (optional).** When the user needs to win budget or buy-in, also run:

```bash
python3 scripts/build_business_case.py --analysis bid-work/analysis --narrative bid-work/narrative.json --out bid-work/business-case.md
```

It writes an editable two-page case from the same figures: the problem, the workflows to fund first with their targeted return, the exposure they reduce, what stays with people, the assumptions, and an investment table for the user to fill in. It names no person. Offer to turn it into the user's own document format.

Then give the user the file and a short summary in chat: the Security / IT team hours a month on requests from the business and what would remain with agentic workflows, business team impacted hours (conservative, with the upper figure beside it), the top three themes, the stale-request count, and the caveats that apply (lite mode and what it leaves out, sampling and its size, direct minutes being estimates). Say how many tickets were judged individually and how many as machine families; if tickets fell outside the window, say how many, as the cost model printed it.

## Reference files

- `references/team-workload-assessment-method.md`: the method; read the section you need when a user questions a number.
- `references/implementation-notes.md`: how this skill implements the method, where it deviates, and how it was verified.
- `references/classifier-instructions.md`, `references/taxonomy.json`: classification.
- `references/jira-export.md`, `references/servicenow-export.md`, `references/azure-devops-export.md`: step-by-step export instructions to walk a user through.
- `scripts/redact_events.py`: the masking step; its docstring lists what it masks and its limits.
- `scripts/build_business_case.py`: the editable business case.
- `references/connectors.md`: pulling tickets through a connector (MCP) instead of an export, the record shape for `import_records.py`, and combining several sources.
- `references/export-guide.md`: the other tools, and the column names the generic CSV importer recognises.
