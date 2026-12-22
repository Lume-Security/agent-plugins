# Lume Security Agent Plugins

[Agent Skills](https://agentskills.io) published by [Lume Security](https://lumesecurity.com) for Security and IT teams, packaged as plugins you install into your own assistant: the Claude app, Claude Code, the ChatGPT app, Codex, GitHub Copilot and others.

Each plugin runs inside the assistant you already use, on files or connectors you give it. The table says whether a plugin needs a Lume account; a plugin's own README says what it reads and where your data goes.

## Plugins and skills

<!-- One row per plugin, then one row per skill in it. A plugin's own README has the detail for each skill. -->

| Name | Type | Lume account | What it does |
|---|---|---|---|
| [Lume Assessments](plugins/lume-assessments/) | Plugin | Not needed | Assessments a Security / IT team runs on its own data. Each skill reads files or connectors you give it and hands back a report. More are added over time; installing or updating the plugin gives you all of them. |
| [Team Workload Assessment](plugins/lume-assessments/docs/team-workload-assessment/) | Skill in Lume Assessments | Not needed | Turns Security / IT service-desk tickets into a report of where team hours go, the impact on the business teams, stale requests and what to fix first. |
| [Lume Security Platform](plugins/lume-security-platform/) | Plugin | Needed | Connects your assistant to the Lume Security Platform, read-only. Ask what is running, why a run failed, or what a workflow does. In Claude Code's `/plugin` screen it asks for your Lume subdomain when you install it; other assistants need the server added by hand. |
| [Monitor Runs](plugins/lume-security-platform/docs/monitor-runs/) | Skill in Lume Security Platform | Needed | Shows what is running, what finished, what failed, and why a run failed. |
| [Explain Process](plugins/lume-security-platform/docs/explain-process/) | Skill in Lume Security Platform | Needed | Explains in plain language what a workflow does, step by step, and who approves what. |
| [Diagnose Run](plugins/lume-security-platform/docs/diagnose-run/) | Skill in Lume Security Platform | Needed | Explains why one run failed: which step broke, what that step does and the kind of failure. |
| [Find My Request](plugins/lume-security-platform/docs/find-my-request/) | Skill in Lume Security Platform | Needed | Finds the requests Lume holds for one ticket key, and says whether each is still open. |

## Install

Add this repository as a plugin marketplace once, then install the plugin you want. The examples install Lume Assessments, whose install name is `lume-assessments`.

**Claude app.** Open **Customize → Plugins → Add → Add marketplace**, enter `lume-security/agent-plugins`, and install `lume-assessments`.

**Claude Code.**

```bash
claude plugin marketplace add lume-security/agent-plugins
```

```bash
claude plugin install lume-assessments@lume-security
```

**ChatGPT, Codex, GitHub Copilot, Microsoft 365 Copilot, Gemini and others.** See [install for every assistant](docs/INSTALL.md), which also covers plans, admin set-up and the zip downloads.

## Use it

Start a new session after installing, then ask for what you want in your own words. To see a skill work before giving it your own data:

> Show me the team workload assessment on the sample data that comes with the skill.

Then point it at your own export:

> Run a team workload assessment on ~/Downloads/incidents.csv

Each plugin's README lists its skills with a prompt to try, and each skill has a guide with its sources, outputs and limits: [Team Workload Assessment](plugins/lume-assessments/docs/team-workload-assessment/), [Monitor Runs](plugins/lume-security-platform/docs/monitor-runs/README.md), [Explain Process](plugins/lume-security-platform/docs/explain-process/README.md), [Diagnose Run](plugins/lume-security-platform/docs/diagnose-run/README.md) and [Find My Request](plugins/lume-security-platform/docs/find-my-request/README.md).

## Repository layout

```
.claude-plugin/marketplace.json    the catalog (Claude Code); edited by hand
.github/plugin/marketplace.json    the same catalog for GitHub Copilot; generated
.agents/plugins/marketplace.json   the same catalog for Codex; generated
plugins/<plugin>/                  one folder per plugin
plugins/<plugin>/skills/<skill>/    one folder per skill in that plugin
scripts/sync.py                    regenerates and checks the generated files
docs/INSTALL.md                    install steps for every assistant
docs/MAINTAINING.md                adding a plugin, releasing, getting listed
```

## Contributing

Issues and pull requests are welcome. [`plugins/README.md`](plugins/README.md) describes what a plugin folder must contain. Before opening a pull request, run:

```bash
python3 scripts/sync.py --check
```

A skill that ships scripts also has its own checks at `plugins/<plugin>/dev/<skill>/verify.py`; run the ones for the skill you changed.

Please do not attach real exports or anything else from your organisation to an issue. Reproduce problems with sample or invented data.

## Security

Please report a security problem privately, not in a public issue. [SECURITY.md](SECURITY.md) says how.

## License

[Apache License 2.0](LICENSE). Copyright 2026 Lume Security Inc. See [NOTICE](NOTICE).
