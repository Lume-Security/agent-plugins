# Lume Security plugins

[Agent Skills](https://agentskills.io) published by [Lume Security](https://lumesecurity.com) for Security and IT teams, packaged as plugins you install into your own assistant: the Claude app, Claude Code, the ChatGPT app, Codex or GitHub Copilot.

Each plugin runs inside the assistant you already use, on files or connectors you give it. A plugin's own README says what it reads and where your data goes.

## Plugins

<!-- One row per plugin: name linked to its folder, and what it does in one sentence. A plugin can hold several skills; its own README lists them. -->

| Plugin | What it does |
|---|---|
| [`lume`](plugins/lume/) | Skills for Security and IT teams, added to over time. Today: the [Security / IT Ticket Impact Assessment](plugins/lume/#ticket-impact-assessment), which turns service-desk tickets into a report of where team hours go, the impact on the business teams, stale requests and what to fix first. |

## Install

Add this repository as a plugin marketplace once, then install the plugins you want. `<plugin>` is a name from the table above.

**Claude app** (claude.ai and the desktop app, including Cowork)

Open **Customize → Plugins → Add → Add marketplace**, enter `lume-security/agent-plugins`, and install the plugin. Needs a Pro, Max, Team or Enterprise plan, with code execution turned on.

**ChatGPT app** (Business, Enterprise and Edu workspaces)

A workspace admin opens **Admin → Plugins → Add → Import marketplace** and gives this repository's URL; members then install the plugin from the Plugins page. To add a single skill for yourself, upload its zip under **Plugins → Skills → Add**.

**Claude Code**

```bash
claude plugin marketplace add lume-security/agent-plugins
claude plugin install <plugin>@lume-security
```

**Codex**

```bash
codex plugin marketplace add lume-security/agent-plugins
```

Then open `/plugins` in Codex and install the plugin from the Lume Security marketplace.

**GitHub Copilot CLI**

```bash
copilot plugin marketplace add lume-security/agent-plugins
copilot plugin install <plugin>@lume-security
```

In VS Code, add `lume-security/agent-plugins` under **Chat: Plugins: Marketplaces** in settings, then install from the plugin browser.

For example, `claude plugin install lume@lume-security`. Start a new session after installing. A plugin's own README lists its skills, what to ask each one and what it needs (for example, Python).

**Other assistants.** Every skill is a plain folder at `plugins/<plugin>/skills/<skill>/`, and each is published as a zip on the [releases](https://github.com/lume-security/agent-plugins/releases) page. An assistant that supports Agent Skills can load the folder or the zip directly (Microsoft 365 Copilot, Gemini, any coding agent with a skills folder); the plugin's README lists the options.

## Repository layout

```
.claude-plugin/marketplace.json    the catalog (Claude Code); edited by hand
.github/plugin/marketplace.json    the same catalog for GitHub Copilot; generated
.agents/plugins/marketplace.json   the same catalog for Codex; generated
plugins/<plugin>/                  one folder per plugin
plugins/<plugin>/skills/<skill>/    one folder per skill in that plugin
scripts/sync.py                    regenerates and checks the generated files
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
