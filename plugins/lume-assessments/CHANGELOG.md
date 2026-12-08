# Changelog

One changelog for the `lume-assessments` plugin. Each entry names the skill it changes. The plugin version (`.claude-plugin/plugin.json`) and a
skill's method version move separately: a release can fix an importer without changing a number; a method change is
always listed.

## 1.1.0 (2026-12-08) · team-workload-assessment method v1.2

- **Credentials and personal data are masked before any ticket is read.** New step `scripts/redact_events.py`, run after
  import (and after merge) and before classification. It masks passwords, PINs, one-time codes, API keys, tokens,
  client secrets, connection-string passwords, private keys, credentials in URLs and well-known token formats; and
  email addresses, phone numbers, government and national id numbers, payment card numbers (Luhn-checked), bank
  account and IBAN numbers, dates of birth, street addresses and IP addresses. Every person becomes a stable keyed-hash
  pseudonym (`person_3f9a1c7e`) in the person fields and in the text; bot and system accounts keep their names. The key
  and lookup stay in `people-key.json` in the work folder. `prepare_batches.py` refuses events that have not been
  masked. The report's sources box says what was masked.
- **No names in the printouts.** The importers write the discovered team to `team-members.txt` instead of printing
  names, and `import_csv.py inspect` shows no values from person columns and masks the sample text.
- **ServiceNow record types.** `import_servicenow.py` reads the Task type column (`sys_class_name`) when the export has
  one, so a `task` list export works; security incidents (SIR) and vulnerable items (VIT) are named; unknown record
  types are counted and named; procurement and asset bookkeeping types are flagged and can be left out with
  `--exclude-types`. The printout adds the record types and how many tickets have no assignment group or assignee.
- **The work by assignment group.** A new card in "Where the work comes from": tickets, Security / IT team hours,
  business team impacted hours, open and stale requests per assignment group, when the export carries groups.
- **`team_label`** in `config.json` renames the measured team in the report when the export covers more than security
  and IT. The title keeps the assessment's name.
- **Editable business case.** `scripts/build_business_case.py` writes a two-page Markdown case from `analysis.json`: the
  problem, the workflows to fund first with their targeted return, the exposure they reduce, what stays with people,
  the assumptions and an investment table to fill in.
- **ServiceNow export guide rewritten.** A step 0 to find every assignment group and record type the teams work in
  (grouped views, no-address-bar steps, the question to ask), the full column list per record type, encoded export
  URLs per record type, six or twelve months, and why the ticket text stays in the export.
- **Intake** asks six months or twelve, and what to call the team. **Run guide** and docs updated; new
  `docs/team-workload-assessment/handoff-email.md` to forward to whoever runs the ServiceNow export (also in the kit).
- **Figures.** No rule changes. On the CSV sample, masking gives the six sign-in risk alerts one pseudonym length, so
  they now share a template and form a seventh machine family (7 families covering 112 tickets, 325 judged in 7
  batches); the headline is unchanged (30 / 64 / 124). The stored fixtures were refreshed, and `refresh_fixtures.py`
  now reuses a family judgement only for the same template.

## 1.0.0 (2026-12-03) · team-workload-assessment method v1.2

- First release of the `lume-assessments` plugin: assessments a Security / IT team runs on its own data, with no Lume
  account. Its first skill is `team-workload-assessment`, the Security / IT Team Workload Assessment. Install is
  `lume-assessments@lume-security`; in Claude Code the skill is `lume-assessments:team-workload-assessment`.
- **Renamed.** The skill was the Security / IT Ticket Impact Assessment (`ticket-impact-assessment`) in its own
  repository. The skill id, its folder, the zips, the method file (`references/team-workload-assessment-method.md`) and
  the default report file name all change; the method, the scripts and every figure are the same. If you installed
  `ticket-impact-assessment@lume-security` from the earlier repository, remove it and install `lume-assessments`.
- The checks, the stored classifications and the packaging script are in `dev/team-workload-assessment/`; the example
  report, the one-page run guide and the chat prompt are in `docs/team-workload-assessment/`.
- The downloadable zips are no longer committed. `dev/team-workload-assessment/package.py` builds them into `dist/`.

Fixes from review before the first release (team-workload-assessment):

- **Report safety.** Theme and sub-theme names are escaped before they reach the report, and a classifier-written
  `sub_theme` must be lower-case letters, digits and underscores (at most 60). A ticket could otherwise steer markup
  into the HTML file.
- **Targeted return.** The "after" team hours now keep click minutes, as method section 11 says; reductions apply to
  direct minutes and interruptions only. Hours returned were overstated in full-mode runs (the merged example: 90 → 88
  hours a month).
- **Sampled runs.** Counts of vulnerability, patching and offboarding tickets, open tickets, tickets over target and
  stale requests are weighted like the hours beside them. They were raw sample counts.
- **Jira JSON.** An issue whose parent is not in the export (older than the window, or an epic in another project) is
  counted alone and the importer says how many; it was dropped from every total.
- **Missing judgements stop the run.** `cost_model.py` exits when a ticket in the batches has no judgement or when
  nothing is classified; `--allow-partial` computes anyway and the report states how many are missing.
  `classify_status.py` requires one valid judgement per family. `prepare_batches.py` refuses to run over existing
  judgements (`--discard-judgements` to start again).
- **Config and timezone.** An unknown key in `config.json` stops the run, and a partial dict is laid over the
  defaults. A timezone that cannot be loaded stops the run where it used to become UTC without changing what the report printed.
- **Anonymised reports.** The narrative is scrubbed as well as ticket summaries. The README states the limit: a person
  named only inside ticket text can survive.
- **Checks.** `verify.py` covers each of the above, searches every sample's anonymised report for every person in
  its events (team included), and checks imports on the syntax tree.
- **Method section 1.** States the existing exemption: a ticket category keeps the customer's own term, so one about
  their AI tools is named that way.

### Earlier history, as the standalone plugin ticket-impact-assessment

These entries use the standalone plugin's own version numbers (1.0.0 to 1.9.1), which ended when it moved here. They are
not versions of the `lume-assessments` plugin; `lume-assessments` 1.0.0 contains everything below.

#### standalone 1.9.1 (2026-12-02) · method v1.2

- Report wording: business team impacted hours are described as business team work interrupted or delayed while
  requests were open (the capacity the business teams lose to waiting), and "someone outside the team" / "waiting on
  others" becomes "stakeholders outside the Security / IT team" throughout the report, the method text, the guides and
  the script messages. No figure or calculation changes.

#### standalone 1.9.0 (2026-12-02) · method v1.2

- **Removed `export_jira.py` and `export_azure_devops.py`.** The skill no longer connects to a ticket system or handles
  a token. Tickets arrive as exported files, or through a connector (MCP server) the user has set up in their own
  assistant. The Jira and Azure DevOps guides, `connectors.md`, `SKILL.md` and the run guide are rewritten to match;
  `import_jira_json.py` and `import_azure_devops.py` still read JSON a team already has.
- `dev/verify.py` now checks that no script imports a network library or reads the environment.
- `SECURITY.md` added.
- README and run guide: the business question is the impact on the business teams (interrupted and delayed work,
  capacity lost to waiting, risk that stays open), and requests that depend on stakeholders outside the Security / IT
  team. A prompt to try each sample.

#### standalone 1.8.0 (2026-12-02) · method v1.2

- Renamed to `ticket-impact-assessment`: the skill and plugin id, the skill folder, the zips, the method file
  (`references/ticket-impact-assessment-method.md`) and the default report file name. The public repository is
  `lume-security/ticket-impact-assessment`. The title stays "Security / IT Ticket Impact Assessment". If you installed
  an earlier version, remove `security-it-ticket-impact-assessment` and install `ticket-impact-assessment`.
- README rewritten for a public repository; maintainer notes moved to `dev/MAINTAINING.md`.

#### standalone 1.7.2 (2026-12-02) · method v1.2

- `NOTICE` names the copyright holder as Lume Security Inc.

#### standalone 1.7.1 (2026-12-02) · method v1.2

- Licensed under Apache-2.0: `LICENSE` and `NOTICE` at the root, a copy of each in the skill folder so the zips carry
  them, `license` in `plugin.json` and in the skill's front matter.

#### standalone 1.7.0 (2026-12-02) · method v1.2

- Every sample now carries vulnerability updates, patching (cycles, third-party patches, exception requests), audit
  evidence requests and collection, and incident investigations: 24 more tickets in the CSV sample (452), 30 more in
  the ServiceNow and Jira samples (180 requests each). Existing sample tickets keep their ids and content.
- New Azure DevOps sample, `assets/sample/azure-devops/`: 64 work items from an invented security and infrastructure
  board, as the download helper writes them, with updates and comments.
- The example report in `handover/` is built from all four samples merged (876 requests and tickets), so it shows the
  sources box with four sources and a report across them.
- In a run that mixes sources, a source with no history at all is now scored the lite way (direct minutes plus one
  interruption per request from the business) while the others are scored in full. Single-source runs are unchanged.
- `dev/refresh_fixtures.py` rebuilds the stored classifications after the sample data changes.
- Sample headline figures changed with the new tickets (CSV sample: 30 / 64 Security / IT team hours a month). The
  method is unchanged.

#### standalone 1.6.2 (2026-12-02) · method v1.2

- The requests-by-month chart, the one chart with eight parts per bar, uses seven hues that are further apart (violet,
  teal, orange, blue, amber, pink, green) with grey for Other, and wider bars. The other charts keep the purple, teal,
  blue and green set.

#### standalone 1.6.1 (2026-12-02) · method v1.2

- Charts are drawn into the report file itself instead of by a script when it opens, so they show wherever scripts do
  not run: file previews, mail attachments, document libraries, PDF converters. The script that remains only adds the
  hover values and the section highlight. No figure changes.

#### standalone 1.6.0 (2026-12-02) · method v1.2

- **Azure DevOps** as a ticket source: `export_azure_devops.py` downloads a project's work items with their updates and
  comments (read-only, personal access token from the environment), `import_azure_devops.py` turns them into events in
  full mode, and a Boards query exported to CSV imports in lite mode. Guide: `references/azure-devops-export.md`.
  Checked against a local stand-in server and Microsoft's REST documentation; not yet run against a live organisation.
- **Connector (MCP) intake**: `import_records.py` reads plain ticket records, so an assistant with a connector to the
  ticket system can pull tickets itself, save them and import them. `references/connectors.md` says what to pull, the
  record shape and when an export is the better route.
- **Several sources in one report**: `merge_events.py` combines events files; ids that clash across sources are prefixed.
- The report opens with a **Sources of information** box (each source, ticket count, date range, export or connector,
  how much history it carries) and tells the reader they can ask the skill how to add more. `analysis.json` gains
  `sources`; `config.json` takes `source_labels`.
- Charts use a purple, teal, blue and green palette (checked for colour-blind separation in light and dark).
- The context-graph section drops the dependency table. Each layer now shows how many hours a month of the targeted
  return depend on it, a side-by-side shows what a workflow can do with and without the graph, and each
  highest-impact sub-request is a card with the layers its workflow has to read before it can act.
- No figure in the report changes.

#### standalone 1.5.0 (2026-12-02) · method v1.2

- The report is laid out for reading: a section list down the side that follows the scroll, numbered sections, a summary
  that sets today's figures beside the targeted return and shows each as a today / target bar, priorities and
  recommendations as cards with the targeted return as figures, the last-60-days requests as a list with the cost and
  the requester's state at the right, a one-sentence reading above the main charts, a score bar in the impact ranking,
  the context graph drawn as five layers with how many of the highest-impact sub-requests depend on each, and the
  longer appendix tables folded. Print opens every folded table and hides the section list. No figure changes.
- Stale requests and drill-down examples say "could not do the task" / "slowed" instead of the internal labels.

#### standalone 1.4.0 (2026-12-01) · method v1.2

- The skill and plugin id, the skill folder, the zip names and the repository folder are renamed from the old
  discovery name to `security-it-ticket-impact-assessment`. Anyone who installed the old id should uninstall it
  and install the new one. Older entries below use the new names.

#### standalone 1.3.3 (2026-12-01) · method v1.2

- The method copy is renamed `references/security-it-ticket-impact-assessment-method.md` (was `method-v1.md`),
  matching the source document's new name.

#### standalone 1.3.2 (2026-12-01) · method v1.2

- The source method document is now v1.2, and the skill's method copy matches it section by section (the
  temporary "changes since v1" block is gone). No script or number changes.

#### standalone 1.3.1 (2026-12-01) · method v1.2

- The team is named "Security / IT" throughout (was "IT / Security"): report, skill instructions, method copy, guides.

#### standalone 1.3.0 (2026-12-01) · method v1.2

- Renamed: Security / IT Ticket Impact Assessment (the skill and plugin id stay `security-it-ticket-impact-assessment`).
- Summary: team capacity (FTE, utilization, reactive share, estimated cost), business impact (blocked requests,
  median time to resolve, estimated cost), security exposure (critical or high vulnerability tickets, time to
  remediate, patch cycles, time to offboard a leaver, stale requests), and the themes to prioritise with why
  and a targeted return (hours returned, shorter time to resolve, cost). The recommendation carries the same return.
- Context switching: 10 minutes per re-entry, at most 2 per request, never more than the request's direct
  minutes (was 23 / 3 / no cap). On the sample it falls from about a third of team hours to 11%.
- Applies the v1.1 fix: the conservative business figure is compared with a conservative "after".
- Recent window lists security work; origins show tickets and hours, the business by department, alerts and
  internal work by category; importers read an optional department column.
- Upside chart: blue existing rules and automation, green proposed agentic workflows, orange manual human work.
  "Load that is not demand" is now "Internal Security / IT processes". Assumptions are a compact small-print grid.
- Context section rebuilt as a context graph: discovery and inventory, state and relationships, rationale,
  decisions and expertise, agentic workflows.
- Sample CSV: 68 security tickets added (leavers, vulnerability findings, patching, access reviews, alerts) and
  a department per requester; the original 360 tickets are unchanged. Sample headline is now 27 / 57 / 118.
- The method changes are drafted in the skill's method copy and are not yet in the source method document.

#### standalone 1.2.0 (2026-12-01) · method v1

- Tool-neutral: `SKILL.md`, the references and the script help no longer assume Claude. A new "Where you are
  running" section has the assistant check that it can run the scripts (and stop if it cannot, never
  estimating figures by reading), whether it has parallel workers, and whether it has network access.
- Packaging: `security-it-ticket-impact-assessment-flat.zip` (SKILL.md at the zip root) for Microsoft Copilot or to attach
  to any chat, and `prompt.txt` to paste with it where there is no skill install.
- Run guide and README: install steps for ChatGPT, Microsoft 365 Copilot, Gemini CLI, Codex and GitHub Copilot.
  These follow each provider's documentation and have not been run yet (see dev/TESTING.md).
- No change to any script's behaviour or to any number.

#### standalone 1.1.0 (2026-11-30) · method v1

- ServiceNow: `import_servicenow.py` takes incident, requested item, catalog task and request exports together
  (CSV or Table API JSON), reads the Comments and Work notes column into timestamped history, rolls catalog
  tasks into their requested items, flags machine-opened tickets by contact type, and takes an optional
  `metric_instance` or `sys_audit` export for status and assignment history.
- ServiceNow waiting states (On Hold, Awaiting Vendor, approval states) are the defaults for ServiceNow data.
- New middle mode, "comments only": when an export has comments but no status history, waiting on others is
  reported as not computable instead of zero. Applies to every source.
- Jira: `export_jira.py` downloads a project with its history using the user's own token (Cloud and Data Center).
- ServiceNow path checked against a real developer instance's exports; three fixes from it (Guest openers,
  doubled audit rows, audit logins matched to names).
- Jira sample set (`assets/sample/jira/`): JSON pages with history and the same tickets as a CSV.
- Step-by-step export guides Claude walks a user through: `references/jira-export.md`, `references/servicenow-export.md`.

#### standalone 1.0.0 (2026-10-25) · method v1

- First release: CSV (with column mapping), Jira JSON and Slack importers; lite mode; rule, family and
  sampled classification; cost model; HTML report with an anonymised mode; synthetic sample.
- `--profile chat` caps individual judgements at about 400 so a Claude.ai run fits one conversation.
- Hand-over kit (`dev/package.py`): run guide (HTML and PDF), anonymised example report, both zips.
