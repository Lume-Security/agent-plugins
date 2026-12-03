# Lume

[Agent Skills](https://agentskills.io) from [Lume Security](https://lumesecurity.com) for Security and IT teams, in one plugin. Each skill runs inside the assistant you already use, on files you give it or through connectors you have set up there.

## Skills

| Skill | What it does | Ask it |
|---|---|---|
| [`ticket-impact-assessment`](#ticket-impact-assessment) | Turns Security / IT service-desk tickets into a report of where team hours go, the impact on the business teams, stale requests and what to fix first | *Show me the ticket impact assessment on the sample data.* |

More skills will be added to this plugin over time. Installing or updating the plugin gives you all of them; an assistant loads a skill only when what you ask matches it.

## Install

**Claude Code**

```bash
claude plugin marketplace add lume-security/agent-plugins
```

```bash
claude plugin install lume@lume-security
```

**Claude app** (claude.ai and the desktop app, including Cowork; Pro, Max, Team and Enterprise plans)

1. Open **Customize → Plugins → Add → Add marketplace** and enter `lume-security/agent-plugins`.
2. Install `lume` from the Lume Security marketplace.
3. Make sure code execution is on (**Settings → Capabilities**); the skills run Python on the files you attach.

On a Free plan, or to add one skill only, upload the skill's zip instead: **Customize → Skills → + → Create skill → Upload a skill**. On Team and Enterprise plans an owner can add the plugin for everyone under **Organization settings → Plugins & skills**; that route takes an uploaded plugin zip or a private copy of this repository, not a public one.

**ChatGPT app** (Business, Enterprise and Edu workspaces)

- For a workspace: an admin opens **Admin → Plugins → Add → Import marketplace**, gives this repository's URL, and makes `lume` available. Members then install it from the Plugins page.
- For yourself: **Plugins → Skills → Add → Upload from your computer**, and choose the skill's zip. An admin must have turned on skills and skill uploading under **Workspace settings → Permissions & roles**.

**Codex**

```bash
codex plugin marketplace add lume-security/agent-plugins
```

Then open `/plugins` in Codex and install `lume` from the Lume Security marketplace.

**GitHub Copilot CLI**

```bash
copilot plugin marketplace add lume-security/agent-plugins
```

```bash
copilot plugin install lume@lume-security
```

In VS Code, add `lume-security/agent-plugins` under **Chat: Plugins: Marketplaces** in settings, then install from the plugin browser.

Start a new session after installing. To get a newer version later, update the plugin (`claude plugin update lume@lume-security`).

**Other assistants, and single skills.** Each skill is a plain folder under [`skills/`](skills/) and is also published as a zip on this repository's [releases](https://github.com/lume-security/agent-plugins/releases) page.

| Assistant | How |
|---|---|
| Microsoft 365 Copilot | In Copilot Chat: Agents → More agents → Add → Upload skill, and choose the skill's `-flat.zip` (`SKILL.md` at the zip root). Needs the Microsoft 365 Copilot licence. An agent built in Agent Builder takes the same zip under Configure → Skills |
| Gemini app, Gemini Enterprise | Skills → Create → Upload the skill's zip. In Gemini Enterprise an admin turns skills on first |
| Gemini CLI | `gemini skills install https://github.com/lume-security/agent-plugins --path plugins/lume/skills/<skill>` |
| Any coding agent with a skills folder | Copy the skill's folder into it, for example `~/.claude/skills/`, `~/.codex/skills/` or `.github/skills/` |
| Anything else that runs Python on attachments | Attach the skill's `-flat.zip` to a new chat and paste the skill's prompt file |

**What has been tested.** The skills have been run end to end in Claude Code. The other routes follow each vendor's documentation as of December 2026 and have not all been run by us yet; each skill's testing notes say which. Two things to check first in a chat app: that it runs a skill's Python scripts on an attached file (documented for the Claude app, not stated for the ChatGPT app), and that your export fits its upload limit.

## Requirements

- An assistant that can read a skill's files and run Python 3.9 or later.
- No Python packages to install: the scripts use the standard library only.

---

## ticket-impact-assessment

**Security / IT Ticket Impact Assessment.** Turns your Security / IT service-desk tickets into a report leadership can read: where the team's hours go, what impact that work has on the business teams, which requests have gone stale, what to fix first, and how much of the work agentic, context-driven workflows could take on while the judgement stays with your team.

The numbers come from Python scripts that ship with the skill; the assistant maps columns, classifies tickets and writes the recommendation.

![Example report built from the synthetic sample data](docs/ticket-impact-assessment/example-report.png)

[The full example report](docs/ticket-impact-assessment/example-report.html) (download and open in a browser) is built from the invented sample data in this repository. There is also a [one-page run guide](docs/ticket-impact-assessment/run-guide.html) to hand to whoever will run it.

### Try it

After installing, start a new session and ask:

> Show me the ticket impact assessment on the sample data that comes with the skill.

That runs the whole flow on 452 invented tickets in a few minutes and gives you one HTML report. Then point it at your own export:

> Run a ticket impact assessment on ~/Downloads/incidents.csv

No export yet? Ask *"How do I get our tickets out of Jira for a ticket impact assessment?"* (or ServiceNow, or Azure DevOps) and the skill walks you through it. In Claude Code you can also call the skill by name: `/lume:ticket-impact-assessment`.

### What it answers

- How many Security / IT team hours a month go to requests from the business, and how many to the team's own security work (patching, vulnerabilities, audit evidence, incident investigation)?
- What impact does this work have on the business teams: interrupted and delayed work, capacity lost to waiting, and risk that stays open while security work is unfinished?
- Which requests depend on stakeholders outside the Security / IT team, such as approvers, application owners and vendors?
- Which open requests are stale or orphaned?
- How long do critical vulnerabilities take to remediate, and leavers to lose their access?
- Which themes should be fixed first, and what is the targeted return of doing so?

### Where the tickets can come from

| Source | How | What the report computes |
|---|---|---|
| Jira / Jira Service Management | through the Jira connector in your assistant, with comments and change history | everything |
| Azure DevOps Boards | through the Azure DevOps connector in your assistant, with updates and comments | everything |
| ServiceNow | list exports of incidents, requested items and catalog tasks with the comments column | everything except time waiting on stakeholders outside the team; everything with a status-history export |
| Slack help channel | workspace export | everything |
| Any other ticket system with a connector (MCP server) | the assistant pulls the tickets through the connector you have set up and saves them as records | everything when comments and change history are pulled |
| Zendesk, Freshservice, or any tool | a CSV with one row per ticket (also Jira and Azure DevOps CSV exports) | volume, themes, time to resolution, business impact, stale requests, ranking. Coordination measures need history, and the report says so |

The skill does not connect to your ticket system itself. Tickets reach it one of two ways: a file you export, or a connector (MCP server) you have already set up in your own assistant. Several sources can be combined into one report; it opens with a list of the sources it was built from. Step-by-step export instructions: [Jira](skills/ticket-impact-assessment/references/jira-export.md), [ServiceNow](skills/ticket-impact-assessment/references/servicenow-export.md), [Azure DevOps](skills/ticket-impact-assessment/references/azure-devops-export.md), [connectors](skills/ticket-impact-assessment/references/connectors.md), [everything else](skills/ticket-impact-assessment/references/export-guide.md).

### What you get

One self-contained HTML file you can open, print or forward:

- **Summary**: Security / IT team hours a month, business team impacted hours, cost at your hourly rates, and each figure today beside its target.
- **Priorities and recommendation**: the themes to fix first, why, and the targeted return.
- **The last 60 days**: the requests that cost the most, and the security work alongside them.
- **Where the work comes from**, volume by month, time to resolution, team cost and business impact by theme, coordination.
- **Stale and orphaned requests** to resolve or close.
- **Impact ranking** with drill-downs by sub-request.
- **Upside** with agentic workflows, and the context each workflow depends on.
- **Every assumption**, printed, so a reader can challenge any number.

Add `--anonymise` (or ask for an anonymised copy) before the report leaves the team: people become "Requester 12" and "Team member B", and ticket links are dropped.

### How it works

1. **Intake.** The skill asks a few questions (timezone, who is on the team, hourly rates); every one has a default.
2. **Import.** A script turns the export into one common record per ticket and prints what it found and what is missing.
3. **Prepare.** Sub-tasks roll into their parents, machine noise is set aside, and tickets are batched. Large exports are sampled, and the report states the sample size.
4. **Classify.** The assistant reads each ticket and assigns a theme, how far the requester was held up, and the hands-on minutes, following [the taxonomy](skills/ticket-impact-assessment/references/taxonomy.json).
5. **Compute.** A script prices every ticket. No figure in the report is estimated by the assistant.
6. **Recommend.** The assistant writes the recommendation from the computed numbers.
7. **Report.** A script builds the HTML file.

The method behind the numbers is written down in full: [method v1.2](skills/ticket-impact-assessment/references/ticket-impact-assessment-method.md).

### Your data

- The scripts run where your assistant runs them, read only the files you give them, and make no network calls. The skill never asks for, reads or stores a credential for your ticket system.
- If you use a connector, it is the one you set up in your own assistant, under that assistant's permissions. The skill only reads through it; it never creates, edits or comments on a ticket.
- Ticket text is read by the assistant you use, under that assistant's terms. Nothing is sent to Lume Security or anyone else.
- Never paste an API token into a chat. The skill is written to refuse one and tell you to revoke it.
- The sample data is synthetic: the organisation, people and tickets are invented.

### Sample data

In [`skills/ticket-impact-assessment/assets/sample/`](skills/ticket-impact-assessment/assets/sample/), all from the invented firm "Example Holdings":

| Sample | What it is | Prompt to try it |
|---|---|---|
| `service-desk-sample.csv` | 452 tickets as a single CSV | *Show me the ticket impact assessment on the sample data that comes with the skill.* |
| `servicenow/` | a multi-table ServiceNow export with the journal column and state history | *Run the ticket impact assessment on the ServiceNow sample.* |
| `jira/` | a Jira Service Management project, as JSON with change history and as a CSV | *Run the ticket impact assessment on the Jira sample.* |
| `azure-devops/` | a security and infrastructure board, as work items with updates and comments | *Run the ticket impact assessment on the Azure DevOps sample.* |
| all four | one report across every source, like the example report | *Run the ticket impact assessment across all four samples as one report.* |

Each sample has a ready-made configuration, so these prompts run without questions and take a few minutes. The CSV sample gives the lighter report; the other three show what comment and status history add. Each includes vulnerability updates, patching, audit evidence requests and incident investigations alongside everyday requests. The example report above is built from all four together.

### Limits to know about

- Hands-on minutes per ticket are the assistant's estimate from the ticket text, not from time tracking. The report marks estimated figures.
- Classification is a judgement. Two runs on the same export can differ slightly; the report prints the confidence spread.
- Requests that never became a ticket (chat, email, a tap on the shoulder) are not counted.
- The Azure DevOps and connector paths are checked against documentation and sample files, not yet against a live system.
- Targets are estimates of what agentic workflows could return, not commitments.

---

## Repository layout of this plugin

```
.claude-plugin/plugin.json          the manifest (version, description)
skills/<skill>/                     one folder per skill: SKILL.md, references/, scripts/, assets/
docs/<skill>/                       example outputs and guides for people
dev/<skill>/                        checks, stored test data and packaging for maintainers
CHANGELOG.md                        one changelog; each entry names the skill it changes
```

## Contributing

Issues and pull requests are welcome, especially importers for other ticket systems and corrections to the export guides. Before opening a pull request, run from the repository root:

```bash
python3 scripts/sync.py --check
```

```bash
python3 plugins/lume/dev/ticket-impact-assessment/verify.py
```

The second should finish with `ALL CHECKS PASSED`. Maintainer notes for each skill are in its `dev/` folder, for example [`dev/ticket-impact-assessment/MAINTAINING.md`](dev/ticket-impact-assessment/MAINTAINING.md).

Please do not attach real ticket exports to issues. Reproduce problems with the sample data or with invented rows.

## Security

Please report a security problem privately, not in a public issue. [SECURITY.md](../../SECURITY.md) at the repository root says how.

## Changelog and license

See [CHANGELOG.md](CHANGELOG.md). [Apache License 2.0](../../LICENSE); copyright 2026 Lume Security Inc. See [NOTICE](NOTICE). The sample data is synthetic.
