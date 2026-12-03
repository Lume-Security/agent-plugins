# Getting work items out of Azure DevOps

Read this when the desk (or the security backlog) runs on Azure DevOps Boards and the user has not exported yet. Walk them through it one step at a time.

An Azure DevOps desk is one **project** in an **organisation** (`https://dev.azure.com/<organisation>/<project>`), often narrowed to some work item types (Issue, Task, a custom "Service Request") or one area path. Ask which, before exporting everything.

| Route | Report | Who can do it | Effort |
|---|---|---|---|
| **Through a connector** (an Azure DevOps MCP server connected to the assistant) | full when each work item's updates and comments are pulled: interruptions, hand-offs, time waiting on stakeholders outside the team, people involved, reminders, concurrent workload | whoever has the connector connected; it sees what that person can see | no export |
| **Query → Export to CSV** | lite: volume, themes, time to resolution, business team impacted hours, stale requests | anyone who can run a query | a few clicks |

This skill does not connect to Azure DevOps itself and never handles a personal access token.

## Option A · Through a connector

Check whether you have an Azure DevOps connector before proposing this. If you do, follow `references/connectors.md`: query the work items created in the window for the project (and the types or area path that make up the desk), then for each one pull its **updates** (state and assignee changes) and its **comments**. Add those two lists to the work item as `updates` and `comments`, save each page as `{"org_url": "https://dev.azure.com/<organisation>", "project": "<project>", "workItems": [...]}`, and import:

```bash
python3 scripts/import_azure_devops.py --input bid-work/pulled/ --out bid-work/events.jsonl --timezone <tz> --via "Azure DevOps connector"
```

If the connector returns a trimmed shape instead of work items with a `fields` map, write the plain records described in `references/connectors.md` and import with `import_records.py --source azure_devops`.

If no connector is connected, say so and offer Option B. Do not ask for a personal access token, and if a user pastes one into the chat, do not use it: tell them to revoke it and create a new one.

**Already have JSON?** If the user's own team has saved work items from the REST API with their updates and comments, `import_azure_devops.py` reads those files directly.

## Option B · CSV

1. **Boards → Queries → New query**: Created Date `>=` `@Today - 180`, plus the work item types or area path that make up the desk.
2. **Column options**: add ID, Work Item Type, Title, State, Assigned To, Created By, Created Date, Closed Date (and Resolved Date if the process has it), Changed Date, Area Path, Tags, Priority, Parent, Description.
3. Run it, then **⋯ → Export to CSV**.

Then the two-step `import_csv.py inspect` / `run` in SKILL.md. Check the proposed mapping with the user: `inspect` recognises the usual headers, but the columns are whatever the query shows.

## What to check after the import

- **Who is the requester?** Azure DevOps has no requester field; the importer uses Created By. If the team files work items on behalf of the business, most requests will look like the team's own work. Ask whether a field holds who asked (often a custom one) and pass `--requester-field Custom.RequestedBy`.
- **Which work is service-desk work?** A Boards project often mixes planned delivery work (user stories, features) with requests. Leave the planned work out of the query (by work item type or area path), or the report prices the roadmap as interruptions.
- **Which states mean waiting on stakeholders outside the team?** The importer prints the states it saw. There is no standard set in Azure DevOps (processes are customised), so ask, and put them in `config.json` as `third_party_states`.
- **Priority.** Every new work item defaults to priority 2, so only priority 1 (or a Severity of critical or high, where the type has one) is read as high.
- Comments have no public/internal flag in Azure DevOps, so the team is discovered from assignments alone; pass `--responders` if the printed list misses someone.
