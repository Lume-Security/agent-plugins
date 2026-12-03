# Security policy

## Reporting a vulnerability

Please report security problems privately, not in a public issue or pull request.

- On GitHub: open this repository's **Security** tab and choose **Report a vulnerability**. That opens a private advisory only the maintainers can see.
- If you cannot use GitHub, contact Lume Security through https://lumesecurity.com and ask for the security team; do not put details of the problem in the first message.

Include what you found, the plugin and its version (the `version` in `plugins/<plugin>/.claude-plugin/plugin.json`), and the smallest steps that show it. Reproduce it with sample or invented data. Please do not send real exports, tokens or anything else from your organisation.

We aim to acknowledge a report within five working days and to tell you what we plan to do about it. Please give us reasonable time to fix a problem before making it public.

## What counts

The plugins here are folders of instructions and scripts that run inside your own assistant. Things we want to hear about:

- a script that makes a network call, or reads or writes outside the files and folders it was given, when its plugin says it does not
- a way for the content of an input file to make a script run code or overwrite files
- instructions in a `SKILL.md` or its reference files that could lead an assistant to mishandle a credential, or to change a system the skill says it only reads
- anything in a plugin's sample data that is not synthetic

Out of scope: how a particular assistant or a connector you installed handles your data. Those run under your agreement with their provider; report problems with them to that provider.

## Supported versions

Fixes are made to the latest released version of each plugin.
