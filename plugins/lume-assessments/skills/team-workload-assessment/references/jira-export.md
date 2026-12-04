# Getting tickets out of Jira

Read this when the user's desk runs on Jira or Jira Service Management and they have no tickets in hand yet. Walk them through it one step at a time.

A Jira desk is one **project** (its key is the prefix of every ticket, e.g. `HELP-123`). There are two supported ways to get its tickets, and they give different reports. This skill does not connect to Jira itself and never handles a Jira token.

| Route | Report | Who can do it | Effort |
|---|---|---|---|
| **Through a connector** (an Atlassian / Jira MCP server connected to the assistant) | full when comments and change history are pulled: interruptions, hand-offs, time waiting on stakeholders outside the team, people involved, reminders, concurrent workload | whoever has the connector connected; it sees what that person can see | no export |
| **CSV from the issue navigator** | lite: volume, themes, time to resolution, business team impacted hours, stale requests | anyone who can search the project | a few clicks |

## Option A · Through a connector

Check whether you have a Jira or Atlassian connector before proposing this. If you do, follow `references/connectors.md`: search the project for the window (`project = HELP AND created >= -180d ORDER BY created ASC`), page to the end, and for each ticket pull its comments and change history. Save what the connector returns as you go.

- If the connector returns Jira's own REST shape (issues with a `fields` object, and a `changelog` when asked for with `expand=changelog`), save each page as `{"issues": [...]}` and import with `python3 scripts/import_jira_json.py --input bid-work/pulled/ --out bid-work/events.jsonl --site-url https://<site>.atlassian.net`.
- If it returns a trimmed or summarised shape, write the plain records described in `references/connectors.md` and import with `import_records.py --source jira`.

If no connector is connected, say so and offer Option B. The user can also connect one in their assistant's own settings and come back; do not ask for an API token, and if a user pastes one into the chat, do not use it: tell them to revoke it and create a new one.

**Already have JSON?** If the user's own team has saved Jira search results with `expand=changelog` (from their own tooling), `import_jira_json.py` reads those files directly.

## Option B · CSV

1. **Filters → View all issues** (or the project's Issues view). Switch to JQL and enter: `project = HELP AND created >= -180d ORDER BY created ASC`
2. **Export → Export CSV (all fields)**. "All fields" matters: it includes Reporter, Assignee, Created, Resolved, Status, Request Type, Parent and the Comment columns.
3. Jira usually caps one export at 1,000 tickets. If the search shows more, export by date range (`created >= 2026-05-01 AND created < 2026-06-01`, and so on); `import_csv.py` takes one file at a time, so tell the user you will combine them, then concatenate the files keeping one header row.

Then the two-step `import_csv.py inspect` / `run` in SKILL.md. Dates come in the exporting user's format (`25/Oct/26 2:03 PM`) and timezone; ask for the timezone.

## Try it first on the sample

`assets/sample/jira/` holds an invented Jira Service Management project (key HELP) in both forms: JSON pages with comments and change history, and the CSV. Running the assessment on the JSON pages shows the user what the full report looks like before they connect anything.

## Which statuses mean waiting on stakeholders outside the team

After a JSON import, list the statuses seen (the cost model prints the ones it uses) and ask the user which mean waiting on an approver, reviewer, vendor or change board. Put them in `config.json` as `third_party_states`. The defaults are Jira Service Management's common ones: Waiting for approval, Escalated, Awaiting implementation, plus two review states.
