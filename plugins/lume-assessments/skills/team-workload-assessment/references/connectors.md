# Pulling tickets through a connector (MCP)

Read this when the assistant you are running in has a connector to the ticket system (this skill has no connection of its own: it relies on the connectors in the user's assistant, or on exported files) (an MCP server for Jira / Atlassian, ServiceNow, Azure DevOps, Zendesk, Freshservice, Linear, a help-desk tool, …) and the user would rather not export files. The connector replaces only the export: the numbers still come from the scripts, on files you save locally.

## When to use it

- Check which tools you have before proposing it. If no connector for the user's ticket system is connected, say so and use the export guide for that tool instead; do not ask the user for credentials or tokens in the chat.
- It suits a desk of up to a few thousand tickets. Beyond that, pull a narrower window or one queue at a time, or use a file export, so the pull does not fill your context.
- A connector acts as the signed-in user: you only see what they can see. Say which project, queue or filter you pulled, and read only (search and get calls; never create, edit, comment or transition).

## What to pull

1. **The list.** Search for every ticket created in the window (default 180 days) in the desk's project or queue, page through to the end, and tell the user the count before going on. Ask for the fields in the record below.
2. **The history, per ticket.** Comments (author, time, text, internal or public) and the change history (status and assignee changes with author and time). This is what makes the report full instead of lite. If the connector has no call for history, or the volume makes it impractical, pull the list only and tell the user the report will be lite and what a file export would add.
3. **Save as you go.** Write each page of results to a file in `bid-work/pulled/` as soon as you have it, then drop it from your working memory. Never hold the whole pull in the conversation, and never compute a figure from what you read: the scripts do that.

Where you can run code, write a small loop that pages through the connector and writes the files, rather than making hundreds of calls by hand.

## What to save

If the connector returns the tool's own REST shape, save it as it is and use that tool's importer:

| Connector returns | Save | Import with |
|---|---|---|
| Jira issues with `fields` (and `changelog` when asked for with `expand=changelog`) | `{"issues": [...]}` per page | `import_jira_json.py` |
| Azure DevOps work items with `fields`; add each one's `updates` and `comments` lists to the work item | `{"workItems": [...]}` per page | `import_azure_devops.py --via "<connector name>"` |

For anything else (ServiceNow, Zendesk, Freshservice, Linear, a trimmed or summarised Jira result), write one plain record per ticket, as JSON lines:

```json
{"id": "INC0012345", "summary": "Cannot reach the finance share", "description": "…",
 "created": "2026-09-01T09:12:00-04:00", "resolved": "2026-09-02T15:00:00-04:00", "updated": "2026-09-02T15:00:00-04:00",
 "status": "Closed", "priority": "2 - High", "type": "Incident", "request_type": "Access", "category": "File shares",
 "requester": {"name": "Ana Ruiz", "email": "ana@example.com", "department": "Finance"},
 "assignee": "Sam Lee", "parent": null, "url": "https://…", "labels": [],
 "comments": [{"at": "2026-09-01T10:02:00-04:00", "author": "Sam Lee", "text": "Asked the share owner to approve.", "internal": true}],
 "history": [{"at": "2026-09-01T10:02:00-04:00", "author": "Sam Lee", "field": "status", "from": "New", "to": "Awaiting Approval"}]}
```

Required: `id`, `summary`, `created`, `requester`. Copy values as the connector gave them; do not summarise comment text, tidy names or guess a missing date (leave it out). Keep the offset on every timestamp; if the connector gives none, pass the desk's `--timezone`. Then:

```bash
python3 scripts/import_records.py --input bid-work/pulled/ --out bid-work/events.jsonl --source servicenow --via "ServiceNow connector" --timezone <tz>
```

`--source` is the tool the tickets live in (`jira`, `servicenow`, `azure_devops`, `zendesk`, `freshservice`, …); `--via` is shown in the report's sources box. Read the printout (how many records carry comments and status history, the statuses seen, the team it discovered) exactly as for a file import, and carry on with step 3 of SKILL.md.

## More than one source

Import each source to its own file, then combine them before step 3:

```bash
python3 scripts/merge_events.py --inputs bid-work/jira-events.jsonl bid-work/ado-events.jsonl --out bid-work/events.jsonl
```

The report lists every source with its ticket count, date range, how it was pulled and how much history it carries. Give each a readable name with `"source_labels": {"jira": "Jira project HELP", "azure_devops": "Azure DevOps · IT Service Desk"}` in `config.json`. When one source has history and another does not, the coordination measures undercount for the one without; say so.
