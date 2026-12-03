# Exporting from ServiceNow

Read this when the user's desk runs on ServiceNow and they have not exported yet, or their export is missing something. Walk them through it one step at a time and wait for each file; do not paste the whole page at them.

ServiceNow has no "project". A service desk's work is spread over a few tables, so the export is two or three files, not one:

| Table | List to open | What it holds | Needed? |
|---|---|---|---|
| Incident | type `incident.list` in the navigator filter | things that broke | yes |
| Requested Item | `sc_req_item.list` | things people asked for (access, software, hardware) | yes, if the desk uses the catalog |
| Catalog Task | `sc_task.list` | the steps the team does to fulfil a requested item | recommended; rolls into its requested item |
| Request | `sc_request.list` | the shopping-cart wrapper around requested items | only if Requested Item has no "Requested for" |
| Change Request, Problem | `change_request.list`, `problem.list` | changes and root-cause work | optional |

Any role that can see the lists can export them (usually `itil`). Nothing below needs an administrator except the optional history step.

## Step 1 · Filter each list to the window

In the list's filter (funnel icon): **Opened** · **relative** · **on or after** · **6 months ago**, then Run. To limit to one desk, add **Assignment group** · **is** · the group. Use the same filter on every table.

## Step 2 · Add the columns that matter

A ServiceNow export contains only the columns visible in the list, so add them first: the gear icon above the list (Personalize List Columns); move each column from Available to Selected and press OK.

| Table | Columns to have |
|---|---|
| Incident | Number, Short description, Description, Caller, Opened by, Assigned to, Assignment group, Opened, Resolved, Closed, Updated, State, On hold reason, Category, Subcategory, Channel (older releases: Contact type), Priority, Reassignment count, **Comments and Work notes** |
| Requested Item | Number, Short description, Description, Request, Item, Requested for, Opened by, Assigned to, Assignment group, Opened, Closed, Updated, State, Approval, Stage, **Comments and Work notes** |
| Catalog Task | Number, Short description, **Request item**, Assigned to, Assignment group, Opened, Closed, Updated, State, **Comments and Work notes** |
| Request (if used) | Number, Requested for, Opened by |

**Comments and Work notes is the important one.** It carries each ticket's whole conversation with dates and names, and it is what lets the report measure interruptions, people involved, reminders and follow-ups. If the column chooser does not offer it, add **Additional comments** and **Work notes** instead. Without any of them the report still runs, in lite mode.

## Step 3 · Export

Right-click any column header → **Export** → **CSV** (not Excel: its headers differ), wait for the dialog, then **Download**. Save as `incident.csv`, `sc_req_item.csv`, `sc_task.csv`.

**More than 10,000 rows.** ServiceNow stops an export at 10,000 rows by default (the list footer shows the total). Narrow the Opened filter to a month or a quarter at a time and export several files; the importer takes any number and drops duplicates. The same can be done from the address bar, which also picks the columns for you:

```
https://<instance>.service-now.com/incident_list.do?CSV&sysparm_query=opened_at>=javascript:gs.monthsAgoStart(6)^opened_at<javascript:gs.monthsAgoStart(3)&sysparm_fields=number,short_description,description,caller_id,opened_by,assigned_to,assignment_group,opened_at,resolved_at,closed_at,sys_updated_on,state,hold_reason,category,subcategory,contact_type,priority,reassignment_count,comments_and_work_notes
```

## Step 4 · Optional: status history, for "waiting on stakeholders outside the team"

Time spent on hold or awaiting approval needs the history of state changes. The easiest source is the metrics table, which most `itil` users can read:

1. Type `metric_instance.list` in the navigator filter.
2. Filter: **Definition** · **is one of** · *Incident State Duration*, *Assigned to Duration*, and **Created** on or after 6 months ago.
3. Columns: Definition, ID, Value, Start, End. Export → CSV as `metric_instance.csv`.

Give `--history` one of the two sources, not both, or every change is counted twice. Out of the box these two definitions exist for incidents only; requested items get status history only if the customer has defined a metric for them. An administrator can instead export `sys_audit` (Table name is incident, Field name is one of state, assigned_to; columns documentkey, tablename, fieldname, oldvalue, newvalue, user, sys_created_on, and add **Sys ID** to the incident export so they can be matched). `sys_audit` is very large: filter by date first. It stores raw values, so state numbers are mapped with the out-of-box labels and an instance with customised states should use the metrics export instead.

## Step 5 · Two things to tell the assistant

- **The timezone of the person who exported.** CSV dates are written in the exporting user's timezone and date format, with no offset.
- **Who is on the Security / IT team**, or let it be discovered (anyone assigned to, or writing work notes on, 5 or more tickets).

## Importing

```bash
python3 scripts/import_servicenow.py --input incident.csv sc_req_item.csv sc_task.csv \
    --history metric_instance.csv --out bid-work/events.jsonl --timezone America/New_York
```

Read its printout to the user. It says, per file, what it found; how many tickets have journal history and status history; which states it saw; and how many catalog tasks could not find their requested item. Act on what it flags:

| It says | Do |
|---|---|
| `journal history: 0/N` | the Comments and Work notes column was not in the export: back to step 2 |
| `status and assignment history: 0/N` | fine; say that waiting on stakeholders outside the team will not be computed, or do step 4 |
| `N rows skipped: unreadable opened date` | pass `--date-order dayfirst` or `monthfirst` to match the user's date format |
| `catalog/change tasks have no parent` | the Request item column was missing from the Catalog Task export |
| states you do not recognise | ask which mean "waiting on stakeholders outside the team" and set `third_party_states` in `config.json` |

Waiting-on-others states default to: On Hold, Awaiting Vendor, Awaiting Change, Awaiting Problem, Pending, Awaiting Approval, Waiting for Approval, Requested. "On Hold" includes holds that wait on the caller when the history does not carry the hold reason; say so if the user asks why the figure is high.

## Table API instead of CSV

For someone comfortable with the REST API, `GET /api/now/table/incident?sysparm_display_value=all&sysparm_limit=1000&sysparm_offset=0&sysparm_query=opened_at>=javascript:gs.monthsAgoStart(6)&sysparm_fields=…` saved to a `.json` file imports the same way, page by page. With `display_value=all` the dates are taken from the raw value (UTC), so the timezone question goes away.

## What a real export looks like

Checked against a ServiceNow developer instance (November 2026), so you can recognise a good file:

- The header row holds field names, not labels: `number`, `caller_id`, `opened_at`, `request.requested_for`, `comments_and_work_notes`.
- Dates look like `2026-10-07 02:42:59`, in the exporting user's timezone, unless that user changed their date format.
- A journal cell holds every entry, newest first, each starting with a line like `2026-10-04 10:15:15 - Rob Phillips (Work notes)`. The labels seen are Work notes, Additional comments and Comments (system entries such as auto-close).
- A list export without added columns has about ten columns and no description or journal: that is the sign step 2 was skipped.
- Catalog tasks may be numbered `TASK…` or `SCTASK…`; both are recognised.
- Tickets opened by "Guest" come from an unauthenticated portal and are people, not machines.
