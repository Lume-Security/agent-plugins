# Security policy

## Reporting a vulnerability

Please report security problems privately, not in a public issue or pull request.

- On GitHub: open this repository's **Security** tab and choose **Report a vulnerability**. That opens a private advisory only the maintainers can see.
- If you cannot use GitHub, email security-help@lumesecurity.com. Email is not end-to-end encrypted: if the details are sensitive, say so in a first message and we will set up a private advisory or another channel with you.

Include what you found, the plugin and its version (the `version` in `plugins/<plugin>/.claude-plugin/plugin.json`), and the smallest steps that show it. Reproduce it with sample or invented data. Please do not send real exports, tokens or anything else from your organisation.

We aim to acknowledge a report within five working days and to tell you what we plan to do about it. We work to fix confirmed problems and publish a GitHub security advisory within 90 days of the report, sooner where we can; we will agree a later date with you if a fix needs it. Please keep the problem private until the advisory is out or the 90 days have passed.

If you would like credit, we name you in the advisory. We do not run a bug bounty.

## Safe harbor

We will not take legal action against you, or ask anyone else to, for research done in good faith under this policy: you report to us privately, stay within the scope below, use sample or invented data, do not access or keep anyone else's data, and do not degrade any service. If in doubt about whether something is in scope, ask us first.

## What counts

The plugins here are folders of instructions and scripts that run inside your own assistant. Things we want to hear about:

- a script that makes a network call, or reads or writes outside the files and folders it was given, when its plugin says it does not
- a way for the content of an input file to make a script run code or overwrite files
- instructions in a `SKILL.md` or its reference files that could lead an assistant to mishandle a credential, or to change a system the skill says it only reads
- anything in a plugin's sample data that is not synthetic

Out of scope: how a particular assistant or a connector you installed handles your data. Those run under your agreement with their provider; report problems with them to that provider.

## Supported versions

Fixes are made to the latest released version of each plugin.
