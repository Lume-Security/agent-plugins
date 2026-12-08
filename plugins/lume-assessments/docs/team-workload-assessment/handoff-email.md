# Handoff email: the ServiceNow export for a team workload assessment

Forward this to the people who know where your teams' work is tracked and who can export it: usually a leader who sees across the teams (head of IT, CIO, CISO, chief digital or data officer) and your ServiceNow platform owner. Fill in the brackets. Everything below the line is written for them.

---

**Subject:** ServiceNow export for our team workload assessment

Hi [names],

We're running a team workload assessment on our ServiceNow tickets: where the security, IT and [other teams] hours go, what that costs the teams waiting on us, which requests go stale, and where agentic workflows could take work off people's plates. It runs on our own computer in our own assistant; the ticket data does not leave our environment.

**[Leader], where is the work tracked?**

In ServiceNow, work is not stored by project. It sits in record types (tables), and each team is an **assignment group**. Could you list:

1. **Every assignment group** for the teams we're assessing: security, IT, and the teams under [the CIO / the digital or data leader]. Include the service desk, infrastructure, network, identity and access, applications and data, and any vendor or contractor groups that work tickets for us.
2. **Every record type those groups work in:** incidents, requests and requested items, catalog tasks, change requests and change tasks, problems, security incidents, vulnerable items, GRC or audit issues, project tasks, and any custom tables, including ones a monitoring tool or process creates.
3. **Anything tracked outside ServiceNow:** Jira, Azure DevOps, a chat help channel, a shared mailbox or a spreadsheet. Those can be added too.

A rough list is plenty. The more complete it is, the better the assessment shows where the hours go.

**[Platform owner], what to export once the list is in**

Records opened in the last [six / twelve] months, filtered to those assignment groups, one CSV per record type. The quickest way is an export link per record type: replace `<instance>`, paste it in the browser, and the CSV downloads with the right columns.

- Incidents: `https://<instance>.service-now.com/incident_list.do?CSV&sysparm_query=opened_at%3E%3Djavascript%3Ags.daysAgoStart(360)&sysparm_fields=number,sys_id,short_description,description,caller_id,caller_id.department,opened_by,sys_created_by,assigned_to,assignment_group,opened_at,resolved_at,closed_at,sys_updated_on,state,hold_reason,category,subcategory,contact_type,priority,reassignment_count,reopen_count,parent_incident,time_worked,comments_and_work_notes`
- Requested items: `https://<instance>.service-now.com/sc_req_item_list.do?CSV&sysparm_query=opened_at%3E%3Djavascript%3Ags.daysAgoStart(360)&sysparm_fields=number,sys_id,short_description,description,request,requested_for,request.requested_for,request.requested_for.department,cat_item,opened_by,sys_created_by,assigned_to,assignment_group,opened_at,closed_at,sys_updated_on,state,approval,stage,priority,reassignment_count,time_worked,comments_and_work_notes`
- Catalog tasks: `https://<instance>.service-now.com/sc_task_list.do?CSV&sysparm_query=opened_at%3E%3Djavascript%3Ags.daysAgoStart(360)&sysparm_fields=number,sys_id,short_description,description,request_item,assigned_to,assignment_group,opened_at,closed_at,sys_updated_on,state,priority,reassignment_count,time_worked,comments_and_work_notes`
- Change requests: `https://<instance>.service-now.com/change_request_list.do?CSV&sysparm_query=opened_at%3E%3Djavascript%3Ags.daysAgoStart(360)&sysparm_fields=number,sys_id,short_description,description,opened_by,sys_created_by,assigned_to,assignment_group,opened_at,closed_at,sys_updated_on,state,approval,category,priority,reassignment_count,time_worked,comments_and_work_notes`
- Problems: `https://<instance>.service-now.com/problem_list.do?CSV&sysparm_query=opened_at%3E%3Djavascript%3Ags.daysAgoStart(360)&sysparm_fields=number,sys_id,short_description,description,opened_by,assigned_to,assignment_group,opened_at,resolved_at,closed_at,sys_updated_on,state,category,subcategory,priority,comments_and_work_notes`
- Any other record type (put its table name, such as `sn_si_incident` or `sn_vul_vulnerable_item`, in place of `<table>`): `https://<instance>.service-now.com/task_list.do?CSV&sysparm_query=opened_at%3E%3Djavascript%3Ags.daysAgoStart(360)%5Esys_class_name%3D<table>&sysparm_fields=number,sys_id,sys_class_name,short_description,description,opened_by,assigned_to,assignment_group,opened_at,closed_at,sys_updated_on,state,priority,parent,comments_and_work_notes`

Use `daysAgoStart(180)` for six months. To keep only our groups, add `%5Eassignment_group.nameIN<Group A>,<Group B>` to the query (spaces in names as `%20`). ServiceNow stops an export at 10,000 rows: if a list is bigger, export it a quarter at a time.

If you'd rather use the list view: filter **Opened, on or after** the window and **Assignment group is one of** the groups, add the columns above with the gear icon, then right-click a column header → **Export** → **CSV**.

**Optional, for time spent waiting on approvals and on hold:** the `metric_instance` list filtered to *Incident State Duration* and *Assigned to Duration* over the same window, with the columns Definition, ID, Value, Start, End.

**Please keep the description and the Comments and Work notes columns,** even though tickets sometimes hold passwords or personal details. They are what the assessment reads to measure hand-offs, follow-ups and waiting. Before anything is read, the assessment masks credentials and personal data and replaces every person with a pseudonym, on our own computer. Only the report, with people anonymised, is shared.

Send the files to [name] by [date]. Happy to walk through it on a short call if that's easier.

Thanks,
[Your name]
