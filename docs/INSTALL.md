# Installing a Lume Security plugin

Pick your assistant below. The examples install the [Lume Assessments](../plugins/lume-assessments/) plugin, whose install name is `lume-assessments`. Most plugins here install the same way, with the steps below. [Lume Security Platform](#lume-security-platform) is different: it needs your Lume address at install and a sign-in afterwards. Start a new session after installing.

| Your assistant | Go to |
|---|---|
| Claude app (claude.ai, desktop, Cowork) | [Claude app](#claude-app) |
| Claude Code | [Claude Code](#claude-code) |
| ChatGPT app | [ChatGPT app](#chatgpt-app) |
| Codex | [Codex](#codex) |
| GitHub Copilot | [GitHub Copilot](#github-copilot) |
| Microsoft 365 Copilot | [Microsoft 365 Copilot](#microsoft-365-copilot) |
| Gemini | [Gemini](#gemini) |
| Anything else | [Other assistants](#other-assistants) |
| Lume Security Platform (any assistant) | [Lume Security Platform](#lume-security-platform) |

**What you need.** For Lume Assessments, an assistant that can read a skill's files and run Python 3.9 or later. There are no Python packages to install: the scripts use the standard library only. For Lume Security Platform, an assistant that can connect to a remote MCP server, and a Lume account (see below).

## Claude app

Needs a Pro, Max, Team or Enterprise plan.

1. Open **Customize → Plugins → Add → Add marketplace** and enter `lume-security/agent-plugins`.
2. Install `lume-assessments` from the Lume Security marketplace.
3. Make sure code execution is on under **Settings → Capabilities**. The skills run Python on the files you attach.

Two other routes:

- **Free plan, or one skill only.** Upload the skill's zip: **Customize → Skills → + → Create skill → Upload a skill**.
- **For a whole organisation (Team and Enterprise).** An owner adds the plugin under **Organization settings → Plugins & skills**. That route takes an uploaded plugin zip or a private copy of this repository, not a public one.

## Claude Code

```bash
claude plugin marketplace add lume-security/agent-plugins
```

```bash
claude plugin install lume-assessments@lume-security
```

To get a newer version later:

```bash
claude plugin update lume-assessments@lume-security
```

## ChatGPT app

Needs a Business, Enterprise or Edu workspace.

- **For a workspace.** An admin opens **Admin → Plugins → Add → Import marketplace**, gives this repository's URL, and makes `lume-assessments` available. Members then install it from the Plugins page.
- **For yourself.** Open **Plugins → Skills → Add → Upload from your computer** and choose the skill's zip. An admin must have turned on skills and skill uploading under **Workspace settings → Permissions & roles**.

## Codex

```bash
codex plugin marketplace add lume-security/agent-plugins
```

Then open `/plugins` in Codex and install `lume-assessments` from the Lume Security marketplace.

## GitHub Copilot

In the Copilot CLI:

```bash
copilot plugin marketplace add lume-security/agent-plugins
```

```bash
copilot plugin install lume-assessments@lume-security
```

In VS Code, add `lume-security/agent-plugins` under **Chat: Plugins: Marketplaces** in settings, then install from the plugin browser.

## Microsoft 365 Copilot

Needs the Microsoft 365 Copilot licence.

In Copilot Chat, open **Agents → More agents → Add → Upload skill** and choose the skill's `-flat.zip`, which has `SKILL.md` at the zip root. An agent built in Agent Builder takes the same zip under **Configure → Skills**.

## Gemini

- **Gemini app and Gemini Enterprise.** Open **Skills → Create → Upload** and choose the skill's zip. In Gemini Enterprise an admin turns skills on first.
- **Gemini CLI.** Install one skill straight from this repository:

```bash
gemini skills install https://github.com/lume-security/agent-plugins --path plugins/lume-assessments/skills/team-workload-assessment
```

## Other assistants

- **A coding agent with a skills folder.** Copy the skill's folder from `plugins/lume-assessments/skills/` into it, for example `~/.claude/skills/`, `~/.codex/skills/` or `.github/skills/`.
- **Anything else that runs Python on attachments.** Attach the skill's `-flat.zip` to a new chat and paste the skill's prompt file, for example [`prompt.txt`](../plugins/lume-assessments/docs/team-workload-assessment/prompt.txt).

## Lume Security Platform

This plugin connects your assistant to your organization's Lume Security Platform. It needs a Lume account, and it is the one plugin here that is not just a folder of skills: it carries a connection to a server at your own Lume address.

- **One setting at install.** The plugin asks for your Lume subdomain: the first part of your Lume address, `acme` if you sign in at `acme.lumesecurity.com`. Claude Code asks for it in the `/plugin` screen. From a terminal, give it with `claude plugin install lume-security-platform@lume-security --config lume_subdomain=acme`.
- **A sign-in on first use.** Your assistant opens your browser and asks you to sign in to Lume.
- **Claude app (claude.ai, desktop, Cowork).** The app does not ask for the subdomain, so the plugin installs with its skills but without the connection. Add a custom connector at `https://<subdomain>.lumesecurity.com/mcp`, then choose **Connect** and sign in. On a Team or Enterprise plan an owner adds the connector once under **Organization settings → Connectors**. The [plugin's README](../plugins/lume-security-platform/README.md#install-in-the-claude-app) has the steps.
- **Other assistants.** Codex, GitHub Copilot and others cannot ask for the subdomain, so add the server by hand at `https://<subdomain>.lumesecurity.com/mcp`. The [plugin's README](../plugins/lume-security-platform/README.md) has the steps for each.
- **No Python and no zips.** It runs no scripts and has no zip downloads.

The ChatGPT app, Microsoft 365 Copilot and Gemini routes above upload skills as files. An upload does not carry the connection, and we have not tried this plugin there.

## The zips

The Lume Assessments skills are published as zips on this repository's [releases](https://github.com/lume-security/agent-plugins/releases) page. Lume Security Platform has none.

| Zip | Use it for |
|---|---|
| `<skill>.zip` | Claude app upload, ChatGPT upload, Gemini app and Gemini Enterprise |
| `<skill>-flat.zip` | Microsoft 365 Copilot, or attaching to any chat with the prompt file |
| `<skill>-plugin.zip` | The whole plugin as one upload, for Cowork or a Claude organisation owner |
| `<skill>-kit-v<version>.zip` | All of the above with the run guide and example report, to hand to someone else |

The release page also lists "Source code" downloads. Those are the whole repository, not an installable skill.

## What has been tested

The Lume Assessments skills have been run end to end in Claude Code. The other routes follow each vendor's documentation as of December 2026 and have not all been run by us yet; each skill's testing notes say which.

Two things to check first in a chat app:

- That it runs a skill's Python scripts on an attached file. This is documented for the Claude app and not stated for the ChatGPT app.
- That your export fits its upload limit.
