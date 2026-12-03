# Getting an export out of each tool

The richer the export, the more of the report is computed. Ticket history (comments with authors and times, status changes, assignee changes) is what turns lite mode into full mode.

| Tool | Best export | Mode |
|---|---|---|
| Jira / Jira Service Management | Pulled through a Jira connector with comments and change history (`import_jira_json.py` or `import_records.py`) | full |
| Jira / JSM | Issue navigator → Export → CSV (all fields) (`import_csv.py`) | lite |
| ServiceNow | Incident, Requested Item and Catalog Task lists with the Comments and Work notes column → Export → CSV (`import_servicenow.py`) | full with a status-history export; otherwise everything except waiting on stakeholders outside the team |
| Azure DevOps Boards | Pulled through an Azure DevOps connector with updates and comments (`import_azure_devops.py`) | full |
| Azure DevOps Boards | Query → Export to CSV (`import_csv.py`) | lite |
| Zendesk | Admin Center → Reports / Views → export CSV | lite |
| Freshservice | Tickets → Export → CSV, all fields | lite |
| Slack help channel | Workspace export (admin), the channel's folder plus `users.json` (`import_slack.py`) | full |
| Anything else | Any CSV with one row per ticket | lite |
| Any tool with a connector (MCP) in the assistant | Pulled through the connector and saved as records (`import_records.py`) | full when comments and change history are pulled, otherwise lite |

## Step-by-step guides

- **Jira / Jira Service Management:** `references/jira-export.md` (through a connector, or CSV).
- **Azure DevOps:** `references/azure-devops-export.md` (through a connector, or a query exported to CSV).
- **Through a connector, and combining several sources:** `references/connectors.md`.
- **ServiceNow:** `references/servicenow-export.md` (which tables, which columns, the 10,000-row limit, optional status history). Import with `scripts/import_servicenow.py`, not the generic CSV importer.

## Columns the CSV importer recognises

Matching ignores case and punctuation. `inspect` proposes a mapping; edit `mapping.json` for anything it gets wrong. Required: **id, summary, created, requester**.

| Field | Recognised headers (first match wins) |
|---|---|
| id | Issue key, Key, Number, Ticket ID, Ticket number, ID, Request ID |
| summary | Summary, Short description, Subject, Title |
| description | Description, Body, Details |
| requester | Reporter, Requester, Caller, Requested for, Opened by, Requested by, Created by, Contact |
| requester_email | Requester email, Reporter email, Caller email, Email |
| assignee | Assignee, Assigned to, Agent, Technician, Owner |
| created | Created, Opened at, Created at, Created time, Created date, sys_created_on |
| resolved | Resolved, Resolved at, Resolution date, Solved at (falls back to closed) |
| closed | Closed, Closed at, Closed time |
| updated | Updated, sys_updated_on, Last updated time (used for "idle" on open tickets) |
| status, priority, category | Status / State, Priority / Urgency, Category / Subcategory |
| request_type | Custom field (Request Type), Request type, Ticket type, Type, Issue type |
| parent | Parent, Parent id, Parent key (sub-tasks roll into their parent when the parent is in the file; Jira's numeric parent ids are matched through the Issue id column) |
| comments | Comment (all of Jira's repeated Comment columns), Comments, Work notes, Comments and work notes |
| worklog | Time spent (Jira: seconds), Time worked (hh:mm:ss) |

Dates: ISO, Jira's `25/Oct/26 2:03 PM`, and day-first or month-first numeric dates (`date_order` in `mapping.json`). Timestamps without an offset are read in the `--timezone` you pass.
