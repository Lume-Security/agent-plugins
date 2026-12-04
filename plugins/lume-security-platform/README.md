# Lume Security Platform

Connects your assistant to the Lume Security Platform so you can ask about your organization's workflows and runs in your own words. It is read-only: it cannot start, change or stop anything.

## Who can use it

People with an account at an organization that uses the Lume Security Platform. You need the address you use to open Lume in your browser, for example `yourcompany.lumesecurity.com`.

## Skills

| Skill | What it does | Try it |
|---|---|---|
| `monitor-runs` | Shows what is running, what finished, what failed, and why a run failed | *What failed today?* |
| `explain-process` | Explains in plain language what a workflow does and who approves what | *Walk me through the offboarding process.* |

You do not need to name a skill. Ask in your own words.

What you can see depends on your role in Lume. If something is not available to you, your assistant says so.

## Install in Claude Code

**In Claude Code.** Run `/plugin`, add the marketplace `lume-security/agent-plugins`, and install `lume-security-platform`. When it asks for **Your Lume address**, type the address you use to open Lume in your browser, without `https://`, for example `yourcompany.lumesecurity.com`. Then start a new session.

**From a terminal.** The command line does not ask for the address, so give it with `--config`:

```bash
claude plugin marketplace add lume-security/agent-plugins
```

```bash
claude plugin install lume-security-platform@lume-security --config lume_address=yourcompany.lumesecurity.com
```

Then start a new session.

## Other assistants

Codex, GitHub Copilot and other clients cannot ask for the address at install, so the plugin's server does not work there until you add it yourself. Add a remote MCP server (streamable HTTP) named `lume`, with your own Lume address:

```
https://yourcompany.lumesecurity.com/mcp
```

The skills in this plugin are plain folders, so a client that loads Agent Skills can use them once the server is added.

## Signing in

The first time you use it, your assistant opens your browser and asks you to sign in to Lume. You will see:

- A consent screen. It warns that the client runs on your own machine. That is expected for an assistant on your computer.
- A request to choose an organization. Choose the one that matches your Lume address.

After you approve, go back to your assistant and ask again.

## More than one organization

Most people have one Lume address and can skip this.

The plugin connects to one Lume address. If you work in more than one organization, add each other address by hand as its own connection, with a name that tells them apart:

```
claude mcp add --transport http lume-secondorg https://secondorg.lumesecurity.com/mcp
```

Each connection has its own sign-in. At each sign-in, choose the organization that matches that address. What you can read is decided separately in each organization.

When more than one connection is present, the skills ask which organization you mean. You can also say it in your question.

## What to know

- **Read-only.** It can look at workflows and runs. It cannot change them.
- **Your assistant's provider sees what you read.** Whatever Lume returns is sent to the model provider behind your assistant, like anything else you show it.
- **Reads are recorded.** Lume records who read what: your name, the operation, and which workflow or run.
- **Rate limit.** About 60 reads a minute per person.
- **It does not show** what a run is waiting for, nor its inputs or outputs. Open the run in Lume for those.

## Troubleshooting

| You see | What to do |
|---|---|
| "Not a member" | Sign in to Lume in your browser once first, then try again. |
| Wrong organization | Sign in again and choose the organization that matches your Lume address. |
| Not signed in, or a refused call | Sign in again when your assistant asks. If it keeps failing, check the address you typed. |
| An operation is missing | It is not available to you. Ask your Lume administrator. |

## License

Apache License 2.0. See the repository [LICENSE](../../LICENSE).
