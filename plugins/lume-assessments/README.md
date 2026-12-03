# Lume Assessments

Assessments a Security / IT team can run on its own data, from [Lume Security](https://lumesecurity.com). Each one is an [Agent Skill](https://agentskills.io) that runs inside the assistant you already use, reads the files or connectors you give it, and hands back a report.

**No Lume account is needed.** Nothing is sent to Lume Security. The scripts use the Python standard library only and make no network calls.

![Example report from the team-workload-assessment skill, built from synthetic sample data](docs/team-workload-assessment/example-report.png)

## Skills

| Skill | What it does | What it needs | Try it |
|---|---|---|---|
| [`team-workload-assessment`](docs/team-workload-assessment/) | Turns Security / IT service-desk tickets into a report of where team hours go, the impact on the business teams, stale requests and what to fix first | A ticket export (CSV or JSON), or a ticket-system connector in your assistant | *Show me the team workload assessment on the sample data.* |

More assessments will be added to this plugin. Installing or updating it gives you all of them; an assistant loads a skill only when what you ask matches it.

## Get started

**1. Install the plugin.**

In the Claude app, open **Customize → Plugins → Add → Add marketplace**, enter `lume-security/agent-plugins`, and install `lume-assessments`. Code execution must be on under **Settings → Capabilities**.

In Claude Code:

```bash
claude plugin marketplace add lume-security/agent-plugins
```

```bash
claude plugin install lume-assessments@lume-security
```

Using ChatGPT, Codex, GitHub Copilot, Microsoft 365 Copilot or Gemini? See [install for every assistant](../../docs/INSTALL.md).

**2. Start a new session.** A skill installed mid-session is not picked up until the next one.

**3. Ask for what you want, in your own words.** You do not need to name the skill.

> Show me the team workload assessment on the sample data that comes with the skill.

That runs the whole flow on 452 invented tickets in a few minutes and gives you one HTML report, like [this example](docs/team-workload-assessment/example-report.html) (download and open in a browser).

**4. Run it on your own data.**

> Run a team workload assessment on ~/Downloads/incidents.csv

In Claude Code you can also call a skill by name, for example `/lume-assessments:team-workload-assessment`.

## team-workload-assessment

**Security / IT Team Workload Assessment.** Answers, from your own tickets:

- How many Security / IT team hours a month go to requests from the business, and how many to the team's own security work?
- What does that work cost the business teams in interrupted and delayed work?
- Which requests wait on approvers, application owners and vendors outside the team?
- Which open requests are stale or orphaned?
- Which themes should be fixed first, and what is the targeted return?

It reads Jira, ServiceNow, Azure DevOps, a Slack help channel, any CSV with one row per ticket, or tickets pulled through a connector you have set up. The output is one self-contained HTML file you can open, print or forward, with every assumption printed.

**[Full guide to team-workload-assessment →](docs/team-workload-assessment/)** covers sources, export steps, what the report contains, the sample data and the limits. The method behind the numbers is written down in full: [method v1.2](skills/team-workload-assessment/references/team-workload-assessment-method.md).

## Your data

- The scripts run where your assistant runs them, read only the files you give them, and make no network calls. A skill never asks for, reads or stores a credential.
- If you use a connector, it is the one you set up in your own assistant, under that assistant's permissions. The skills only read through it.
- Your data is read by the assistant you use, under that assistant's terms. Nothing is sent to Lume Security or anyone else.
- Never paste an API token into a chat. The skills are written to refuse one and tell you to revoke it.
- The sample data is synthetic: the organisation, people and tickets are invented.

## Repository layout of this plugin

```
.claude-plugin/plugin.json          the manifest (version, description)
skills/<skill>/                     one folder per skill: SKILL.md, references/, scripts/, assets/
docs/<skill>/                       the guide for each skill, with example outputs
dev/<skill>/                        checks, stored test data and packaging for maintainers
CHANGELOG.md                        one changelog; each entry names the skill it changes
```

## Contributing

Issues and pull requests are welcome, especially importers for other ticket systems and corrections to the export guides. Before opening a pull request, run from the repository root:

```bash
python3 scripts/sync.py --check
```

```bash
python3 plugins/lume-assessments/dev/team-workload-assessment/verify.py
```

The second should finish with `ALL CHECKS PASSED`. Maintainer notes for each skill are in its `dev/` folder, for example [`dev/team-workload-assessment/MAINTAINING.md`](dev/team-workload-assessment/MAINTAINING.md).

Please do not attach real ticket exports to issues. Reproduce problems with the sample data or with invented rows.

## Security

Please report a security problem privately, not in a public issue. [SECURITY.md](../../SECURITY.md) at the repository root says how.

## Changelog and license

See [CHANGELOG.md](CHANGELOG.md). [Apache License 2.0](../../LICENSE); copyright 2026 Lume Security Inc. See [NOTICE](NOTICE). The sample data is synthetic.
