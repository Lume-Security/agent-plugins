# Team Workload Assessment

A skill in the [Lume Assessments](../../) plugin · no Lume account needed

The Security / IT Team Workload Assessment turns your service-desk tickets into one report leadership can read. It shows where the Security / IT team's hours go, what that work costs the business teams, which requests have gone stale, what to fix first, and how much of the work agentic, context-driven workflows could take on while the judgement stays with your team.

![Example report, built from synthetic sample data](example-report.png)

The numbers come from Python scripts that ship with the skill. The assistant maps columns, classifies tickets and writes the recommendation; it never estimates a figure.

## Contents

- [Run it](#run-it)
- [Where the tickets can come from](#where-the-tickets-can-come-from)
- [What you get](#what-you-get)
- [Your data](#your-data)
- [What it answers](#what-it-answers)
- [How it works](#how-it-works)
- [Sample data](#sample-data)
- [Limits to know about](#limits-to-know-about)

## Run it

**1. Install the plugin.** In Claude Code:

```bash
claude plugin marketplace add lume-security/agent-plugins
```

```bash
claude plugin install lume-assessments@lume-security
```

In the Claude app, open **Customize → Plugins → Add → Add marketplace**, enter `lume-security/agent-plugins`, and install `lume-assessments`. For ChatGPT, Codex, GitHub Copilot, Microsoft 365 Copilot or Gemini, see [install for every assistant](../../../../docs/INSTALL.md).

**2. Start a new session and try the sample.** It takes a few minutes and asks no questions:

> Show me the team workload assessment on the sample data that comes with the skill.

You get one HTML report on 452 invented tickets, like [this example](example-report.html) (download and open in a browser).

**3. Run it on your own tickets.** Point it at an export:

> Run a team workload assessment on ~/Downloads/incidents.csv

Or, if your assistant has a connector to your ticket system:

> Run a team workload assessment on the last six months of our IT service desk project in Jira.

The skill asks a few questions first (timezone, who is on the team, hourly rates). Every one has a default, so you can accept them and adjust later.

| If you want to | Ask |
|---|---|
| Get tickets out of your system | *How do I get our tickets out of Jira for a team workload assessment?* (or ServiceNow, or Azure DevOps) |
| Combine sources | *Add our ServiceNow export to the assessment as a second source.* |
| Share the report outside the team | *Give me an anonymised copy of the report.* |
| Question a number | *How is business team impacted hours calculated?* |
| Change an assumption | *Use $90 an hour for the Security / IT team and rebuild the report.* |

In Claude Code you can also call the skill by name: `/lume-assessments:team-workload-assessment`. There is a [one-page run guide](run-guide.html) to hand to whoever will run it, a [handoff email](handoff-email.md) for whoever runs the ServiceNow export, and a [prompt](prompt.txt) for assistants that take the skill as an attached zip.

## Where the tickets can come from

| Source | How | What the report computes |
|---|---|---|
| Jira / Jira Service Management | through the Jira connector in your assistant, with comments and change history | everything |
| Azure DevOps Boards | through the Azure DevOps connector in your assistant, with updates and comments | everything |
| ServiceNow | list exports of incidents, requested items, catalog tasks and any other record type your groups work in (changes, problems, security incidents, vulnerable items), with the comments column | everything except time waiting on stakeholders outside the team; everything with a status-history export |
| Slack help channel | workspace export | everything |
| Any other ticket system with a connector (MCP server) | the assistant pulls the tickets through the connector you have set up and saves them as records | everything when comments and change history are pulled |
| Zendesk, Freshservice, or any tool | a CSV with one row per ticket (also Jira and Azure DevOps CSV exports) | volume, themes, time to resolution, business impact, stale requests, ranking. Coordination measures need history, and the report says so |

The skill does not connect to your ticket system itself. Tickets reach it one of two ways: a file you export, or a connector (MCP server) you have already set up in your own assistant. Several sources can be combined into one report; it opens with a list of the sources it was built from. Step-by-step export instructions: [Jira](../../skills/team-workload-assessment/references/jira-export.md), [ServiceNow](../../skills/team-workload-assessment/references/servicenow-export.md), [Azure DevOps](../../skills/team-workload-assessment/references/azure-devops-export.md), [connectors](../../skills/team-workload-assessment/references/connectors.md), [everything else](../../skills/team-workload-assessment/references/export-guide.md).

## What you get

One self-contained HTML file you can open, print or forward:

- **Summary**: Security / IT team hours a month, business team impacted hours, cost at your hourly rates, and each figure today beside its target.
- **Priorities and recommendation**: the themes to fix first, why, and the targeted return.
- **The last 60 days**: the requests that cost the most, and the security work alongside them.
- **Where the work comes from**, volume by month, time to resolution, team cost and business impact by theme, coordination.
- **Stale and orphaned requests** to resolve or close.
- **Impact ranking** with drill-downs by sub-request.
- **Upside** with agentic workflows, and the context each workflow depends on.
- **Every assumption**, printed, so a reader can challenge any number.
- **The work by assignment group**, when the export carries one, so each leader sees what their own groups carry.

Ask for an **editable business case** as well and you get a two-page Markdown file from the same figures: the problem, the workflows to fund first with their targeted return, the exposure they reduce, what stays with people, and an investment table to fill in.

People appear only as pseudonyms in every report (see [Your data](#your-data)). Add `--anonymise` (or ask for an anonymised copy) before the report leaves the team: people become "Requester 12" and "Team member B", and ticket links are dropped. A person named only inside a ticket's text, who never asked or worked on a ticket, can survive, so spot-check the summaries before sending.

## Your data

- The scripts run where your assistant runs them, read only the files you give them, and make no network calls. The skill never asks for, reads or stores a credential for your ticket system.
- **Masked before it is read.** After import, and before the assistant reads any ticket, `redact_events.py` masks credentials (passwords, PINs, keys, tokens, connection strings, credentials in URLs) and personal data (email addresses, phone numbers, government and national id numbers, payment card and bank account numbers, dates of birth, street addresses, IP addresses), and replaces every person with a stable pseudonym, in the person fields and in the text. Bot and system accounts keep their names. The classification step refuses tickets that have not been masked. The pseudonym key and the team list stay in your work folder (`people-key.json`, `team-members.txt`) for you to look people up; the assistant is told never to open them. Pattern matching has limits: an unusual credential format can be missed (so can a password written without a label), and a person named only in ticket text, who never appears as a requester, assignee, participant or commenter, is not known to the script.
- If you use a connector, it is the one you set up in your own assistant, under that assistant's permissions. The skill only reads through it; it never creates, edits or comments on a ticket.
- Ticket text is read by the assistant you use, under that assistant's terms. Nothing is sent to Lume Security or anyone else.
- Never paste an API token into a chat. The skill is written to refuse one and tell you to revoke it.
- The sample data is synthetic: the organisation, people and tickets are invented.

## What it answers

- How many Security / IT team hours a month go to requests from the business, and how many to the team's own security work (patching, vulnerabilities, audit evidence, incident investigation)?
- What impact does this work have on the business teams: interrupted and delayed work, capacity lost to waiting, and risk that stays open while security work is unfinished?
- Which requests depend on stakeholders outside the Security / IT team, such as approvers, application owners and vendors?
- Which open requests are stale or orphaned?
- How long do critical vulnerabilities take to remediate, and leavers to lose their access?
- Which themes should be fixed first, and what is the targeted return of doing so?

## How it works

1. **Intake.** The skill asks a few questions (timezone, who is on the team, hourly rates); every one has a default.
2. **Import.** A script turns the export into one common record per ticket and prints what it found and what is missing.
3. **Prepare.** Sub-tasks roll into their parents, machine noise is set aside, and tickets are batched. Large exports are sampled, and the report states the sample size.
4. **Classify.** The assistant reads each ticket and assigns a theme, how far the requester was held up, and the hands-on minutes, following [the taxonomy](../../skills/team-workload-assessment/references/taxonomy.json).
5. **Compute.** A script prices every ticket. No figure in the report is estimated by the assistant.
6. **Recommend.** The assistant writes the recommendation from the computed numbers.
7. **Report.** A script builds the HTML file.

The method behind the numbers is written down in full: [method v1.2](../../skills/team-workload-assessment/references/team-workload-assessment-method.md).

## Sample data

In [`skills/team-workload-assessment/assets/sample/`](../../skills/team-workload-assessment/assets/sample/), all from the invented firm "Example Holdings":

| Sample | What it is | Prompt to try it |
|---|---|---|
| `service-desk-sample.csv` | 452 tickets as a single CSV | *Show me the team workload assessment on the sample data that comes with the skill.* |
| `servicenow/` | a multi-table ServiceNow export with the journal column and state history | *Run the team workload assessment on the ServiceNow sample.* |
| `jira/` | a Jira Service Management project, as JSON with change history and as a CSV | *Run the team workload assessment on the Jira sample.* |
| `azure-devops/` | a security and infrastructure board, as work items with updates and comments | *Run the team workload assessment on the Azure DevOps sample.* |
| all four | one report across every source, like the example report | *Run the team workload assessment across all four samples as one report.* |

Each sample has a ready-made configuration, so these prompts run without questions and take a few minutes. The CSV sample gives the lighter report; the other three show what comment and status history add. Each includes vulnerability updates, patching, audit evidence requests and incident investigations alongside everyday requests. The [example report](example-report.html) is built from all four together.

## Limits to know about

- Hands-on minutes per ticket are the assistant's estimate from the ticket text, not from time tracking. The report marks estimated figures.
- Classification is a judgement. Two runs on the same export can differ slightly; the report prints the confidence spread.
- Requests that never became a ticket (chat, email, a tap on the shoulder) are not counted.
- The Azure DevOps and connector paths are checked against documentation and sample files, not yet against a live system.
- Targets are estimates of what agentic workflows could return, not commitments.

## For maintainers

The skill itself is in [`skills/team-workload-assessment/`](../../skills/team-workload-assessment/); `SKILL.md` there is what the assistant reads. Checks, stored test data and packaging are in [`dev/team-workload-assessment/`](../../dev/team-workload-assessment/).
