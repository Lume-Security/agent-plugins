# Exporting from ServiceNow

Read this when the user's desk runs on ServiceNow and they have not exported yet, or their export is missing something. Walk them through it one step at a time and wait for each file; do not paste the whole page at them.

ServiceNow has no "project". Every piece of work is a record in the **Task** table, which has one sub-table per kind of work (incidents, requested items, changes, and so on). Teams are **assignment groups** (the Groups table, `sys_user_group`); each task points to the group that owns it in its **Assignment group** field and to a person in **Assigned to**. A request works like a shopping cart: a Request (REQ) holds Requested Items (RITM), and each requested item spawns Catalog Tasks (SCTASK) for the groups that fulfil it.

Any role that can see the lists can export them (usually `itil`). Nothing below needs an administrator except the optional history step.

## Step 0 · Find where the work lives

The assessment is only as complete as the list of places the work is tracked, so settle that first, with someone who sees across the teams being assessed (a head of IT, CIO, CISO, or chief digital or data officer). Ask them:

1. **Which assignment groups** belong to the teams being assessed: security, IT, and any teams under the CIO or a digital or data leader. Include the service desk, infrastructure, network, identity and access, applications and data, and vendor or contractor groups that work tickets for them.
2. **Which record types** those groups work in: incidents, requests and requested items, catalog tasks, change requests and change tasks, problems, security incidents, vulnerable items, GRC or audit issues, project tasks, and any custom tables, including ones a monitoring tool or process creates.
3. **What is tracked outside ServiceNow** (Jira, Azure DevOps, a chat help channel, a shared mailbox, spreadsheets). Each can be added as a second source.

If they would rather show than list, two views answer it on one screen. In the address bar, after the instance name (`https://<instance>.service-now.com/`), paste:

- by record type: `task_list.do?sysparm_query=sys_created_on%3E%3Djavascript%3Ags.daysAgoStart(365)%5EGROUPBYsys_class_name`
- by team: `task_list.do?sysparm_query=sys_created_on%3E%3Djavascript%3Ags.daysAgoStart(365)%5EGROUPBYassignment_group`

Each group header shows its record count; click one to open it. Keep the `%3E%3D` and `%5E` as they are: typed as `>=` and `^`, some browsers and the newer UI drop the query and show an empty list.

Without the address bar: **All** (top left) → type `task.list` in the filter box → Enter; the funnel icon above the list → **Created · on or after · 12 months ago** → **Run**; right-click the **Task type** (or **Assignment group**) column header → **Group By**. **Reports → Create new** charts the same counts without exporting anything.

## Step 1 · Filter each list to the window

Open each record type's list (`incident.list`, `sc_req_item.list`, `sc_task.list`, `change_request.list`, `problem.list`, `sn_si_incident.list`, `sn_vul_vulnerable_item.list`, …) and in the filter (funnel icon) set **Opened** · **on or after** · the window, then add **Assignment group** · **is one of** · the groups from step 0, and Run. Use the same filter on every list.

Six months (180 days) is enough for a credible report; twelve months (360 days) shows annual audit, access-review and patch cycles. A twelve-month export of a busy desk will pass the 10,000-row limit (step 3): export a quarter at a time.

## Step 2 · Add the columns that matter

A list export contains only the columns visible in the list, so add them first: the gear icon above the list (Personalize List Columns), move each column from Available to Selected, OK. The export URLs in step 3 pick the columns for you instead.

The columns below are the ones the importer reads. Extra columns are harmless; the importer ignores what it does not use.

| Record type (list) | Columns |
|---|---|
| Incident (`incident`) | Number, Sys ID, Short description, Description, Caller, Caller → Department, Opened by, Created by, Assigned to, Assignment group, Opened, Resolved, Closed, Updated, State, On hold reason, Category, Subcategory, Channel (older releases: Contact type), Priority, Reassignment count, Reopen count, Parent incident, Time worked, **Comments and Work notes** |
| Requested Item (`sc_req_item`) | Number, Sys ID, Short description, Description, Request, Requested for, Request → Requested for, Request → Requested for → Department, Item, Opened by, Created by, Assigned to, Assignment group, Opened, Closed, Updated, State, Approval, Stage, Priority, Reassignment count, Time worked, **Comments and Work notes** |
| Catalog Task (`sc_task`) | Number, Sys ID, Short description, Description, **Request item**, Assigned to, Assignment group, Opened, Closed, Updated, State, Priority, Reassignment count, Time worked, **Comments and Work notes** |
| Request (`sc_request`), only if Requested Item has no Requested for | Number, Requested for, Opened by |
| Change Request (`change_request`) | Number, Sys ID, Short description, Description, Opened by, Created by, Assigned to, Assignment group, Opened, Closed, Updated, State, Approval, Category, Priority, Reassignment count, Time worked, **Comments and Work notes** |
| Change Task, Problem Task | Number, Sys ID, Short description, Description, **Parent**, Assigned to, Assignment group, Opened, Closed, Updated, State, **Comments and Work notes** |
| Problem (`problem`) | Number, Sys ID, Short description, Description, Opened by, Assigned to, Assignment group, Opened, Resolved, Closed, Updated, State, Category, Subcategory, Priority, **Comments and Work notes** |
| Any other record type (security incidents, vulnerable items, GRC issues, custom tables) | Number, Sys ID, **Task type**, Short description, Description, Opened by, Assigned to, Assignment group, Opened, Closed, Updated, State, Priority, Parent, **Comments and Work notes** |

Worth adding while the list is open, for scoping the work afterwards (the assessment itself does not use them): Impact, Urgency, Configuration item, Business service, Close code, and on changes Type, Risk and planned start and end dates.

What each column gives the report:

- **Comments and Work notes** is the important one. It carries each ticket's whole conversation with dates and names: interruptions, people involved, reminders and follow-ups all come from it. If the column chooser does not offer it, add **Additional comments** and **Work notes** instead. Without any of them the report still runs, in lite mode.
- **Description** and **Short description** are what each ticket is judged from.
- **Caller**, **Requested for**, **Opened by** tell requests from the business apart from the team's own work; the **Department** columns give the report's "by department" breakdown.
- **Assigned to** and **Assignment group** give the team's load and the by-group view.
- **Task type** names the record type when one file holds several (a `task` list export).
- **Sys ID** matches the optional status history (step 4) to the tickets; **Time worked** is used where the desk logs time.

Ticket text often carries passwords, phone numbers or other personal data. Export it anyway: the skill masks credentials and personal data, and gives every person a pseudonym, on the computer that runs it, before any ticket is read (SKILL.md step 2). Nothing leaves that computer but the report.

## Step 3 · Export

Right-click any column header → **Export** → **CSV** (not Excel: its headers differ), wait for the dialog, then **Download**. Save each record type as its own file: `incident.csv`, `sc_req_item.csv`, `sc_task.csv`, and so on.

**More than 10,000 rows.** ServiceNow stops an export at 10,000 rows by default (the list footer shows the total). Narrow the Opened filter to a quarter at a time and export several files; the importer takes any number and drops duplicates.

**Export URLs.** The same export from the address bar, which also picks the columns. Replace `<instance>` and the assignment groups; `daysAgoStart(360)` is the window. Each opens a CSV download:

```
https://<instance>.service-now.com/incident_list.do?CSV&sysparm_query=opened_at%3E%3Djavascript%3Ags.daysAgoStart(360)&sysparm_fields=number,sys_id,short_description,description,caller_id,caller_id.department,opened_by,sys_created_by,assigned_to,assignment_group,opened_at,resolved_at,closed_at,sys_updated_on,state,hold_reason,category,subcategory,contact_type,priority,reassignment_count,reopen_count,parent_incident,time_worked,comments_and_work_notes

https://<instance>.service-now.com/sc_req_item_list.do?CSV&sysparm_query=opened_at%3E%3Djavascript%3Ags.daysAgoStart(360)&sysparm_fields=number,sys_id,short_description,description,request,requested_for,request.requested_for,request.requested_for.department,cat_item,opened_by,sys_created_by,assigned_to,assignment_group,opened_at,closed_at,sys_updated_on,state,approval,stage,priority,reassignment_count,time_worked,comments_and_work_notes

https://<instance>.service-now.com/sc_task_list.do?CSV&sysparm_query=opened_at%3E%3Djavascript%3Ags.daysAgoStart(360)&sysparm_fields=number,sys_id,short_description,description,request_item,assigned_to,assignment_group,opened_at,closed_at,sys_updated_on,state,priority,reassignment_count,time_worked,comments_and_work_notes

https://<instance>.service-now.com/change_request_list.do?CSV&sysparm_query=opened_at%3E%3Djavascript%3Ags.daysAgoStart(360)&sysparm_fields=number,sys_id,short_description,description,opened_by,sys_created_by,assigned_to,assignment_group,opened_at,closed_at,sys_updated_on,state,approval,category,priority,reassignment_count,time_worked,comments_and_work_notes

https://<instance>.service-now.com/problem_list.do?CSV&sysparm_query=opened_at%3E%3Djavascript%3Ags.daysAgoStart(360)&sysparm_fields=number,sys_id,short_description,description,opened_by,assigned_to,assignment_group,opened_at,resolved_at,closed_at,sys_updated_on,state,category,subcategory,priority,comments_and_work_notes

https://<instance>.service-now.com/task_list.do?CSV&sysparm_query=opened_at%3E%3Djavascript%3Ags.daysAgoStart(360)%5Esys_class_name%3D<table>&sysparm_fields=number,sys_id,sys_class_name,short_description,description,opened_by,assigned_to,assignment_group,opened_at,closed_at,sys_updated_on,state,priority,parent,comments_and_work_notes
```

The last one is for any other record type: put its table name in place of `<table>` (for example `sn_si_incident` or `sn_vul_vulnerable_item`). To limit any of them to the teams from step 0, add `%5Eassignment_group.nameIN<Group A>,<Group B>` to the query, with spaces in group names written as `%20`. To split a year into quarters, use two dates instead of one, for example `opened_at%3E%3Djavascript%3Ags.daysAgoStart(360)%5Eopened_at%3Cjavascript%3Ags.daysAgoStart(270)`.

## Step 4 · Optional: status history, for "waiting on stakeholders outside the team"

Time spent on hold or awaiting approval needs the history of state changes. The easiest source is the metrics table, which most `itil` users can read:

1. Type `metric_instance.list` in the navigator filter.
2. Filter: **Definition** · **is one of** · *Incident State Duration*, *Assigned to Duration*, and **Created** on or after the start of the window.
3. Columns: Definition, ID, Value, Start, End. Export → CSV as `metric_instance.csv`.

Give `--history` one of the two sources, not both, or every change is counted twice. Out of the box these two definitions exist for incidents only; requested items get status history only if the customer has defined a metric for them. An administrator can instead export `sys_audit` (Table name is incident, Field name is one of state, assigned_to; columns documentkey, tablename, fieldname, oldvalue, newvalue, user, sys_created_on, and add **Sys ID** to the incident export so they can be matched). `sys_audit` is very large: filter by date first. It stores raw values, so state numbers are mapped with the out-of-box labels and an instance with customised states should use the metrics export instead.

## Step 5 · Two things to tell the assistant

- **The timezone of the person who exported.** CSV dates are written in the exporting user's timezone and date format, with no offset.
- **Who is on the team**, or let it be discovered (anyone assigned to, or writing work notes on, 5 or more tickets). The importer writes the list it found to `team-members.txt` next to the events for the user to check; it does not print the names.

## Importing

```bash
python3 scripts/import_servicenow.py --input incident.csv sc_req_item.csv sc_task.csv [more.csv …] \
    --history metric_instance.csv --out bid-work/events.jsonl --timezone America/New_York [--exclude-types "<type>,<type>"]
python3 scripts/redact_events.py --events bid-work/events.jsonl
```

Read its printout to the user. It says, per file, what it found; the record types; how many tickets have journal history and status history; which states it saw; how many tickets have no assignment group or assignee; and how many catalog tasks could not find their requested item. Act on what it flags:

| It says | Do |
|---|---|
| `journal history: 0/N` | the Comments and Work notes column was not in the export: back to step 2 |
| `status and assignment history: 0/N` | fine; say that waiting on stakeholders outside the team will not be computed, or do step 4 |
| `N rows skipped: unreadable opened date` | pass `--date-order dayfirst` or `monthfirst` to match the user's date format |
| `catalog/change tasks have no parent` | the Request item (or Parent) column was missing from the task export |
| `record types this importer does not know` | ask whether that record type is the team's work; it is counted as tickets either way |
| `probably not the team's work` | procurement or asset bookkeeping (transfer order lines, for example): ask, and re-import with `--exclude-types` to leave them out |
| `data quality: no assignment group` high | the by-group view leaves those tickets out; add the Assignment group column, or say the groups are not filled in |
| states you do not recognise | ask which mean "waiting on stakeholders outside the team" and set `third_party_states` in `config.json` |

The record type is read from the **Task type** column when the export has one (`sys_class_name`), otherwise from the number prefix (INC, RITM, SCTASK or TASK, REQ, CHG, PRB, CTASK, PTASK, SIR, VIT). Security incidents and vulnerable items are named as such, so the classifier sees what they are.

Waiting-on-others states default to: On Hold, Awaiting Vendor, Awaiting Change, Awaiting Problem, Pending, Awaiting Approval, Waiting for Approval, Requested. "On Hold" includes holds that wait on the caller when the history does not carry the hold reason; say so if the user asks why the figure is high.

## Table API instead of CSV

For someone comfortable with the REST API, `GET /api/now/table/incident?sysparm_display_value=all&sysparm_limit=1000&sysparm_offset=0&sysparm_query=opened_at>=javascript:gs.daysAgoStart(360)&sysparm_fields=…` saved to a `.json` file imports the same way, page by page. With `display_value=all` the dates are taken from the raw value (UTC), so the timezone question goes away. The REST API needs its own sign-in; a browser session alone is refused.

## What a real export looks like

Checked against a ServiceNow developer instance (November and December 2026), so you can recognise a good file:

- The header row holds field names, not labels: `number`, `caller_id`, `opened_at`, `request.requested_for`, `comments_and_work_notes`.
- Dates look like `2026-10-07 02:42:59`, in the exporting user's timezone, unless that user changed their date format.
- A journal cell holds every entry, newest first, each starting with a line like `2026-10-04 10:15:15 - Rob Phillips (Work notes)`. The labels seen are Work notes, Additional comments and Comments (system entries such as auto-close).
- A list export without added columns has about ten columns and no description or journal: that is the sign step 2 was skipped.
- Catalog tasks may be numbered `TASK…` or `SCTASK…`; both are recognised.
- Tickets opened by "Guest" come from an unauthenticated portal and are people, not machines.
- A `task` list holds every record type, including some that are not service work (transfer order lines, follow-on tasks); the importer names them so you can ask.
- Many records can have no assignment group, especially on older or demo instances; the importer's data-quality line says how many.
