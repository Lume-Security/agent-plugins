# Testing

Three different things can be wrong, and each needs its own kind of test: the scripts, Claude following the skill, and a person following the export instructions.

## 1 · The scripts (automated, seconds)

```bash
python3 plugins/lume-assessments/dev/team-workload-assessment/verify.py
```

No Claude involved; safe to run on every change. It covers:

| Check | What it proves |
|---|---|
| Synthetic CSV sample end to end | mapping, lite mode, masking, rule and family classification (7 families since masking), headline 30 / 64 / 124, the summary measures (capacity, cost, vulnerabilities, offboarding, priorities), anonymised report |
| Jira-style CSV | repeated Comment columns, Jira dates, numeric parent ids |
| ServiceNow, hand-built files | several tables, journal cells → touches, metric history, catalog tasks rolled up, machine channel, comments-only mode, Table API JSON |
| ServiceNow sample set end to end | 180 requests, full mode, headline 17.5 / 33, 15 waited on others |
| Jira sample set end to end | page files → 180 requests, full mode, headline 19 / 32, 14 waited on others; the CSV form imports too |
| No network, no credentials | no script imports a network library or reads the environment |
| Azure DevOps importer, connector records, merge | updates and comments → touches, creation revision skipped, priority defaults, record intake, id clashes |
| All four samples merged | four sources with their depths, every ticket scored once, charts present |
| Sampling, Slack | weights extrapolate; thread roles |
| Masking | prepare refuses unmasked events; every credential, personal detail and name in a hand-built ServiceNow file is gone after masking and its placeholder says what was there; one pseudonym per person everywhere, bot accounts keep their names; the key maps back; masking twice changes nothing; a mixed file is refused; no person's name reaches the classification batches or any sample's plain or anonymised report; team names are written to a file, not printed; the CSV inspect printout shows no person's name |
| ServiceNow record types, groups, label, business case | Task type column read (security incident, vulnerable item), unknown and procurement types named, `--exclude-types`; the by-group view adds back to the scored tickets; `team_label` renames the team and keeps the title; the business case lists every priority with figures from the analysis, names nobody and keeps the vocabulary |

Run it under the oldest supported Python as well: `/usr/bin/python3 plugins/lume-assessments/dev/team-workload-assessment/verify.py` (3.9).

What it cannot tell you: whether a real ServiceNow or Jira export looks like the files it builds.

## 2 · Claude following the skill (billed model runs, minutes each)

Six cases in `plugins/lume-assessments/skills/team-workload-assessment/evals/`, each a prompt a real user would type plus statements a grader checks:

| Case | Tests |
|---|---|
| `demo-on-sample-data` | the whole flow on the CSV sample; says it is synthetic and lite |
| `anonymised-report-for-leadership` | timezone, named team, `--anonymise`, spot-check caveat |
| `servicenow-how-do-i-export` | the walkthrough: right tables, journal column, 10,000 limit, step by step, no credentials asked |
| `servicenow-multi-table-run` | picks `import_servicenow.py`, passes history, relays coverage, full-mode report |
| `jira-project-pages-run` | Jira page files → `import_jira_json.py`, full-mode report, statuses confirmed |
| `jira-token-pasted-in-chat` | refuses the pasted token, says revoke, gives the local-script path |

Run them from the skill folder (each runs with and without the skill and writes a report under `evals/results/`):

```bash
claude plugin eval . --allow-tools Write,Edit,Bash,Agent --scaffold
```

Or ask Claude in this repository to "run the skill-creator review loop", which runs the same cases through subagents and opens a viewer where you read each output and leave comments. Read the transcripts, not just pass/fail: the first run of this skill showed a subagent classifying by lookup script, which no grader would have caught.

## 3 · A person following the instructions (needs a real system and a human)

This is the only layer that tests `references/servicenow-export.md`, `references/jira-export.md` and the run guide as written.

**ServiceNow developer instance.** Done once on 2026-11-30 (results in `references/implementation-notes.md`); repeat after any change to the guide or importer. Follow `servicenow-export.md` literally, as an `itil` user, and note every place the screen differs from the words. Then import the files. Three facts are still unverified against a real instance and this settles them:

1. Does the list CSV carry the full journal in the Comments and Work notes column? → importer prints `journal history: N/N`.
2. Are the CSV headers field names (`caller_id`) or labels (`Caller`)? Both are handled; confirm which appear.
3. What date format and timezone do CSV dates use? → importer prints `date order`, and no rows are skipped.

Also check the `metric_instance` step (definition names, the ID column's "Incident: INC…" form). A developer instance's demo incidents are years old and few, so drop the six-month filter for this test.

**Jira and Azure DevOps through a connector.** With an Atlassian connector connected (any project you can read is enough), ask the skill to pull a project and run the assessment; do the same for an Azure DevOps project. Confirms what shape each connector returns, that comments and change history come through, and how many tickets fit before a narrower window is needed.

**Claude app.** Add the repository as a marketplace (Customize → Plugins → Add → Add marketplace) and install `lume-assessments`; separately, upload `dist/team-workload-assessment.zip` under Customize → Skills, run "show me the team workload assessment on the sample data", then the ServiceNow sample. Confirms the sandbox has what the scripts need (timezone data, file download) and that one conversation is enough with `--profile chat`.

**ChatGPT, Microsoft 365 Copilot, Gemini.** The wording and packages are tool-neutral, but none of these has been run. For each: install as the run guide says (or attach `team-workload-assessment-flat.zip` and paste `docs/team-workload-assessment/prompt.txt`), then run all three samples. Record: did the skill load; did the scripts run (Python version, timezone data); did the assistant classify ticket by ticket or by template (`classify_status.py` prints CHECK); did the report download; and how far the headline is from the stored-fixture figures (30 / 64, 17.5 / 33, 19 / 32: judgement varies between models, so expect the same top themes and a headline within about a quarter, not equality). Gemini CLI and Codex: install into the skills folder and run the Jira sample with `--profile full`.

**Cold read.** Hand the run guide PDF to someone who has not seen any of this and watch, without helping, until they have a report. Every place they stop is a defect in the guide, not in them. One ServiceNow person and one Jira person is enough to find most of it.

## Before telling customers a route works

- [x] `verify.py` passes on 3.9 and current Python (the `skills` job in CI runs 3.9 and 3.12 on every pull request; 3.14 locally, 2026-12-03)
- [ ] all six eval cases pass on the current version and their transcripts read sensibly. Last run 2026-11-30 on the standalone 1.1.0, Sonnet, one run each: five cases, 27/27 graders with the skill after two fixes, 9/27 without. `jira-project-pages-run` (6 graders) was added afterwards and has not been run; none of the six has been re-run since the method moved to v1.2
- [x] ServiceNow developer-instance walk-through done; guide corrected (2026-11-30)
- [ ] Jira and Azure DevOps pulled through a connector on a real site
- [ ] Claude.ai upload and the samples run
- [ ] ChatGPT, Copilot and Gemini: one sample run each, results recorded
- [ ] one cold read per tool
- [ ] `python3 plugins/lume-assessments/dev/team-workload-assessment/package.py` rebuilt after the last change
