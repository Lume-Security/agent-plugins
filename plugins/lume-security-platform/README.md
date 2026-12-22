# Lume Security Platform

Connects your assistant to the Lume Security Platform so you can ask about your organization's workflows and runs in your own words. It is read-only: it cannot start, change or stop anything.

## Who can use it

People with an account at an organization that uses the Lume Security Platform. You need the first part of your Lume address, called the subdomain. If you sign in at `acme.lumesecurity.com`, it is `acme`.

## Skills

| Skill | What it does | Try it |
|---|---|---|
| `monitor-runs` | Shows what is running, what finished, what failed, and why a run failed | *What failed today?* |
| `explain-process` | Explains in plain language what a workflow does and who approves what | *Walk me through the offboarding process.* |
| `diagnose-run` | Explains why one run failed: which step broke, what that step does and the kind of failure | *Why did the last access request run fail?* |
| `find-my-request` | Finds the requests Lume holds for one ticket key, and says whether each is still open | *Where is my request for ticket HELP-204?* |

You do not need to name a skill. Ask in your own words.

### Monitor Runs

Shows what is running, what finished, what failed, and why a run failed. Guide: [docs/monitor-runs](docs/monitor-runs/README.md).

### Explain Process

Explains in plain language what a workflow does and who approves what. Guide: [docs/explain-process](docs/explain-process/README.md).

### Diagnose Run

Explains why one run failed: which step broke, what that step does and the kind of failure. Administrators also get the request the failed step made and its error text. Guide: [docs/diagnose-run](docs/diagnose-run/README.md).

### Find My Request

Finds the requests Lume holds for one ticket key, with the workflow and whether each is still open. It needs a ticket key; it does not find requests by person. Guide: [docs/find-my-request](docs/find-my-request/README.md).

What you can see depends on your role in Lume. If something is not available to you, your assistant says so. Answers say they cover the runs you can see.

## Install in Claude Code

**In Claude Code.** Run `/plugin`, add the marketplace `lume-security/agent-plugins`, and install `lume-security-platform`. When it asks for **Your Lume subdomain**, type only the first part of your Lume address: `acme` if you sign in at `acme.lumesecurity.com`. Do not type `https://` or the rest of the address. Then start a new session.

**From a terminal.** The command line does not ask for the subdomain, so give it with `--config`:

```bash
claude plugin marketplace add lume-security/agent-plugins
```

```bash
claude plugin install lume-security-platform@lume-security --config lume_subdomain=acme
```

Then start a new session.

## Install in the Claude app

This covers claude.ai, the desktop app and Cowork. The Claude app does not ask for your Lume subdomain, so installing the plugin gives you the skills but not the connection. You add the connection yourself, once, as a custom connector. On the plugin's page the `lume` connector shows as **Not connected** until you do.

Use your own subdomain in place of `acme` in the address:

```
https://acme.lumesecurity.com/mcp
```

**1. Install the plugin.** Open **Customize → Plugins → Add → Add marketplace**, enter `lume-security/agent-plugins`, and install `lume-security-platform`.

**2. Add the connector.**

- **Team and Enterprise plans.** An owner does this once for everyone. Open **Organization settings → Connectors → Add → Custom → Web**. Enter the address above and choose **Continue**. Name it `lume`. Leave the sign-in method on OAuth with Claude's OAuth client, and choose **Add**.
- **Pro and Max plans.** Open the connectors page, choose **Add → Add custom connector**, and fill in the same form.

The **Set up** button beside `lume` on the plugin's page opens the same form. Its address box can be empty. Type the address above.

**3. Connect and sign in.** Each person opens the connectors page, finds `lume`, chooses **Connect** and signs in to Lume. See [Signing in](#signing-in).

**4. Start a new chat and ask.** If the answer does not come from Lume, open **+ → Connectors** in the chat and check that `lume` is on.

Things to know:

- **Leave Auto-connect off.** It asks Lume to trust a sign-in issuer for your whole organization. Lume does not support that. Each person signs in with **Connect**.
- **An organization's connector goes to one Lume address.** Everyone who connects reads from that organization in Lume, each with their own sign-in and their own role.
- **Updates.** New skills arrive when the marketplace syncs. To get them now, open the marketplace and choose **Check for updates**. Start a new chat afterwards: a chat that was already open may not have the new skill.

## Other assistants

Codex, GitHub Copilot and other clients cannot ask for the subdomain at install, so the plugin's server does not work there until you add it yourself.

- **Codex.** The plugin ships no server there. Add a remote MCP server (streamable HTTP) named `lume`:

  ```
  https://acme.lumesecurity.com/mcp
  ```

- **GitHub Copilot.** The server entry the plugin carries has an unfilled placeholder in its address, so it cannot connect. Add the server by hand under a different name than `lume`, for example `lume-acme`, with the address above, so the two do not clash. We have not tested this in Copilot yet.

Use your own subdomain in place of `acme`. The skills in this plugin are plain folders, so a client that loads Agent Skills can use them once the server is added.

## Signing in

The first time you use it, your assistant opens your browser and asks you to sign in to Lume. You will see:

- A consent screen. It warns that the client runs on your own machine. That is expected for an assistant on your computer.
- A request to choose an organization. Choose the one that matches your Lume address.

After you approve, go back to your assistant and ask again.

## More than one organization

Most people have one Lume address and can skip this.

The plugin connects to one Lume address, set by the subdomain you gave at install. If you work in more than one organization, add each other address by hand as its own connection, with a name that tells them apart:

```
claude mcp add --transport http <name> https://<subdomain>.lumesecurity.com/mcp
```

Each connection has its own sign-in. At each sign-in, choose the organization that matches that address. What you can read is decided separately in each organization.

When more than one connection is present, the skills ask which organization you mean. You can also say it in your question. Every answer names the organization it came from, so you can tell if you are signed in to the wrong one.

## What to know

- **Read-only.** It can look at workflows and runs. It cannot change them.
- **Your assistant's provider sees what you read.** Whatever Lume returns is sent to the model provider behind your assistant, like anything else you show it.
- **Reads are recorded.** Lume records who read what: your name, the operation, and which workflow or run.
- **Rate limit.** About 60 reads a minute per person.
- **It does not show** what a run is waiting for. Outputs are not shown. The request a failed step made and its error text are shown only to administrators, and only in `diagnose-run`. Open the run in Lume for the rest.

## Troubleshooting

| You see | What to do |
|---|---|
| "Not a member" | Sign in to Lume in your browser once first, then try again. |
| Wrong organization | Sign in again and choose the organization that matches your Lume address. |
| Not signed in, or a refused call | Sign in again when your assistant asks. If it keeps failing, check the subdomain you typed. |
| "Failed to connect", or no Lume tools at all | The subdomain may be wrong. A typo, `https://` or a full address in the setting all give an address that does not exist. Set it again (`/plugin`, or reinstall with `--config lume_subdomain=<subdomain>`) and start a new session. |
| An operation is missing | It is not available to you. Ask your Lume administrator. |

## License

Apache License 2.0. See the repository [LICENSE](../../LICENSE).
