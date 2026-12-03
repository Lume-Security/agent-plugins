# Lume Security plugins

[Agent Skills](https://agentskills.io) published by [Lume Security](https://lumesecurity.com) for Security and IT teams, packaged as plugins you install into your own assistant: Claude Code, Codex or GitHub Copilot.

Each plugin runs inside the assistant you already use, on files or connectors you give it. A plugin's own README says what it reads and where your data goes.

## Plugins

<!-- One row per plugin: name linked to its folder, and what it does in one sentence. -->

| Plugin | What it does |
|---|---|
| *None published yet* | |

## Install

Add this repository as a plugin marketplace once, then install the plugins you want. `<plugin>` is a name from the table above.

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

Start a new session after installing. A plugin's own README says what to ask it and what it needs (for example, Python).

**Other assistants.** Every skill is a plain folder at `plugins/<plugin>/skills/<skill>/`. An assistant that supports Agent Skills can load that folder directly; the plugin's README lists the options.

## Repository layout

```
.claude-plugin/marketplace.json    the catalog (Claude Code); edited by hand
.github/plugin/marketplace.json    the same catalog for GitHub Copilot; generated
.agents/plugins/marketplace.json   the same catalog for Codex; generated
plugins/<plugin>/                  one folder per plugin
scripts/sync.py                    regenerates and checks the generated files
docs/MAINTAINING.md                adding a plugin, releasing, getting listed
```

## Contributing

Issues and pull requests are welcome. [`plugins/README.md`](plugins/README.md) describes what a plugin folder must contain. Before opening a pull request, run:

```bash
python3 scripts/sync.py --check
```

Please do not attach real exports or anything else from your organisation to an issue. Reproduce problems with sample or invented data.

## Security

Please report a security problem privately, not in a public issue. [SECURITY.md](SECURITY.md) says how.

## License

[Apache License 2.0](LICENSE). Copyright 2026 Lume Security Inc. See [NOTICE](NOTICE).
