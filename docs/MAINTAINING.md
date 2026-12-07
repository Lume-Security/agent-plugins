# Maintaining this repository

For the people who publish plugins here. Customers do not need this page.

## What is written by hand and what is generated

| File | Read by | How it changes |
|---|---|---|
| `.claude-plugin/marketplace.json` | Claude Code | by hand |
| `plugins/<plugin>/.claude-plugin/plugin.json` | Claude Code, GitHub Copilot | by hand |
| `.github/plugin/marketplace.json` | GitHub Copilot | `python3 scripts/sync.py` |
| `.agents/plugins/marketplace.json` | Codex | `python3 scripts/sync.py` |
| `plugins/<plugin>/.codex-plugin/plugin.json` | Codex | `python3 scripts/sync.py` |
| `plugins/<plugin>/.mcp.json` | Claude Code, GitHub Copilot | by hand, only in a plugin that carries an MCP server |
| `plugins/<plugin>/mcp.json` | Codex | `python3 scripts/sync.py`, from `.mcp.json`, and only when no server holds a placeholder |

Never edit a generated catalog. In a generated Codex manifest, the fields shared with the Claude manifest (`name`, `version`, `description`, `author`, `homepage`, `repository`, `license`, `keywords`) and `skills` are overwritten on every run; any other key you add, such as `interface`, is kept.

The `check` workflow runs `python3 scripts/sync.py --check` on every pull request and on `main`. Its `sync-tests` job runs the script's tests, and its `skills` job runs every `plugins/*/dev/*/verify.py`, each on Python 3.9 and 3.12. Keep `scripts/sync.py` and its tests working on 3.9.

The marketplace name is `lume-security`. Customers type it in every install command (`<plugin>@lume-security`), so it does not change.

## Adding a plugin

1. Create `plugins/<plugin>/` as [`plugins/README.md`](../plugins/README.md) describes.
2. Add its entry to `.claude-plugin/marketplace.json`.
3. Run `python3 scripts/sync.py`.
4. Run `claude plugin validate .` and `claude plugin validate plugins/<plugin>`.
5. Try it from a local copy before merging: `claude plugin marketplace add /path/to/this/repo`, then `claude plugin install <plugin>@lume-security`, and run the skill once in a new session.
6. Add a row for the plugin to the table in the root `README.md`, and a row below it for each of its skills. The table says whether a Lume account is needed.

## Adding a skill to an existing plugin

1. Create `plugins/<plugin>/skills/<skill>/` with its `SKILL.md`; put checks and stored test data in `plugins/<plugin>/dev/<skill>/` and anything for people to read in `plugins/<plugin>/docs/<skill>/`.
2. Write the skill's guide at `plugins/<plugin>/docs/<skill>/README.md`. Add a row to the skills table in the plugin's `README.md` and a short section below it that links to the guide. Add a row for the skill to the table in the root `README.md`, under its plugin.
3. Raise the plugin's `version` (a new skill is a minor version), add a `CHANGELOG.md` entry that names the skill, and run `python3 scripts/sync.py`. The catalogs do not list skills, so nothing else changes.
4. Check the description in the skill's front matter against the plugin's other skills: an assistant picks a skill by its description, so two that overlap will be confused.

## Releasing a change to a plugin

Raise `version` in `plugins/<plugin>/.claude-plugin/plugin.json`, add a `CHANGELOG.md` entry, run `python3 scripts/sync.py`, and merge. Installed copies stay on the old version until the number goes up.

## Moving a plugin in from its own repository

1. Copy its `.claude-plugin/plugin.json` and `skills/` into `plugins/<plugin>/`, with its README, changelog and any NOTICE. Set `repository` in the manifest to this repository.
2. Do not copy its `.claude-plugin/marketplace.json`. This repository's catalog replaces it.
3. Packaged zips, development fixtures and test tooling either move under `plugins/<plugin>/` or stay behind; nothing of one plugin's goes at the repository root.
4. Follow "Adding a plugin" from step 2.
5. In the old repository, delete `.claude-plugin/marketplace.json` and point its README here. Two repositories must not both declare a marketplace named `lume-security`: a customer who added the old one would keep reading the old catalog.

## Plugins that carry an MCP server

`lume-security-platform` is the first. A plugin declares its MCP server in `.mcp.json` at the plugin root, which Claude Code and GitHub Copilot read. Write it by hand. It must be a JSON object holding an object named `mcpServers` with at least one server; the script fails on anything else, such as `[]` or `null`.

`scripts/sync.py` generates `mcp.json` beside it for Codex. It checks every server, whatever order they are in, and fails on a server that is not an object or has a `type` other than `http`, `sse` or `stdio` (a server with a `command` and no `type` counts as `stdio`). Then it looks for a placeholder anywhere in each server entry: `${user_config.` or `${CLAUDE_PLUGIN_ROOT}`, in the `url`, `headers`, `command`, `args` or `env`. Codex cannot fill either in.

- **No placeholder in any server.** It writes `mcp.json` with the same servers and changes the transport `http` to `streamable-http`.
- **A placeholder in any one server.** It writes no `mcp.json` for the whole plugin, so the result does not depend on server order. It prints one `note:` line naming the plugin and the servers, and `--check` fails if an `mcp.json` exists. The error says whether the cause is a placeholder, a missing `.mcp.json` or a bad one.

Never edit `mcp.json`. A plugin that goes to Codex with no server, as `lume-security-platform` does, must say in its README how to add the server by hand.

Claude Code asks for each `userConfig` value when the plugin is installed from `/plugin` and substitutes it into `.mcp.json`. `claude plugin install` on the command line does not ask; use `--config KEY=VALUE`. The `userConfig` schema takes `type`, `title`, `description`, `sensitive` and `required`; `claude plugin validate` refuses a `pattern`, so a value cannot be checked at install and the setting's description must say what to type. Neither Copilot nor Codex substitutes `${user_config.*}`, so the plugin's README tells those users to add the server by hand with their own address. In Copilot the bundled entry carries the unfilled placeholder, so the hand-added server needs a different name.

Run the script's tests with `python3 scripts/test_sync.py`, on 3.9 and on a current Python. They run the script in a temporary copy of the layout and never write into the checkout.

## Getting listed in each vendor's directory

Customers can install from this repository without any listing. A listing only makes a plugin show up in the vendor's own browser. Each plugin is listed separately.

**Anthropic.** Submit at https://claude.ai/directory/manage → Submit new → Plugin bundle, from a claude.ai account whose connected GitHub account has push access here. The plugin path is `plugins/<plugin>`. Run `claude plugin validate plugins/<plugin> --profile directory` first; the directory also runs a safety scan and a policy review. After the first version is published, new commits on `main` are picked up automatically.

**OpenAI (Codex and ChatGPT).** Upload a zip of `plugins/<plugin>/` at https://platform.openai.com/plugins. The listing needs `displayName`, `shortDescription`, `longDescription`, `developerName`, `category`, `logo` and `composerIcon` under `interface` in `.codex-plugin/plugin.json`; add them by hand, and `sync.py` keeps them. The account needs organisation owner rights or the Apps Management Write permission, and a verified organisation.

**GitHub Copilot.** Open the external plugin issue form on https://github.com/github/awesome-copilot (see its `CONTRIBUTING.md`). It needs this repository to be public, a release tag, and the full 40-character commit SHA of that tag. Tag a plugin release as `<plugin>-v<version>`.

## What has been checked

- Claude Code: `claude plugin validate` passes on this layout, empty and with one plugin.
- Claude app and ChatGPT app: the steps in [INSTALL.md](INSTALL.md) (add this repository as a marketplace under Customize → Plugins in Claude; import it as a marketplace in the ChatGPT workspace admin console, which reads `.agents/plugins/marketplace.json` or `.claude-plugin/marketplace.json`) follow each vendor's documentation as of December 2026. Neither has been done from this repository yet. In the Claude app an organisation-wide sync needs a private or internal repository, so point customers who want that at an uploaded plugin zip.
- Codex and GitHub Copilot: the catalog and manifest shapes follow each vendor's documentation and a public repository that serves all three. Neither has been installed from this repository yet. Do that with the first plugin, before telling customers it works, and correct this page and [INSTALL.md](INSTALL.md) with what you find.
