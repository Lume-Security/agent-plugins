# Lume Security Agent Plugins

[Agent Skills](https://agentskills.io) published by [Lume Security](https://lumesecurity.com) for Security and IT teams, packaged as plugins you install into your own assistant: the Claude app, Claude Code, the ChatGPT app, Codex or GitHub Copilot.

Each plugin runs inside the assistant you already use, on files or connectors you give it. A plugin's own README says what it reads and where your data goes.

## Plugins and skills

<!-- One row per plugin, then one row per skill in it. A plugin's own README has the detail for each skill. -->

| Name | Type | What it does |
|---|---|---|
| [`lume`](plugins/lume/) | Plugin | Skills for Security and IT teams, in one install. More skills are added over time; installing or updating the plugin gives you all of them. |
| [`ticket-impact-assessment`](plugins/lume/#ticket-impact-assessment) | Skill in `lume` | Security / IT Ticket Impact Assessment. Turns service-desk tickets into a report of where team hours go, the impact on the business teams, stale requests and what to fix first. |

## Install

Add this repository as a plugin marketplace once, then install the plugin.

**Claude app.** Open **Customize → Plugins → Add → Add marketplace**, enter `lume-security/agent-plugins`, and install `lume`.

**Claude Code.**

```bash
claude plugin marketplace add lume-security/agent-plugins
```

```bash
claude plugin install lume@lume-security
```

**ChatGPT, Codex, GitHub Copilot, Microsoft 365 Copilot, Gemini and others.** See [install for every assistant](docs/INSTALL.md), which also covers plans, admin set-up and the zip downloads.

Start a new session after installing, then ask for what you want. Each plugin's README lists its skills and a prompt to try for each.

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
