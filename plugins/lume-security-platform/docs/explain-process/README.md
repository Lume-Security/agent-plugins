# Explain Process

A skill in the [Lume Security Platform](../../) plugin · Lume account needed

Explains in plain language what a workflow does, step by step: what starts it, who is asked to approve what, where it waits, where it branches and how it ends. It is read-only.

## Run it

**1. Install the plugin and sign in.** Follow the install steps for [Claude Code](../../README.md#install-in-claude-code) or the [Claude app](../../README.md#install-in-the-claude-app). You need your Lume subdomain: `acme` if you sign in at `acme.lumesecurity.com`.

**2. Start a new session and ask in your own words.**

> Walk me through the offboarding process.

> What happens when someone requests access?

> Who approves a new laptop?

You do not need to name the skill.

## What it reads

The list of workflows, to find yours by name, and then the outline of that workflow. It reads no run data. For runs, see [Monitor Runs](../monitor-runs/README.md).

## What you get

A numbered walk-through in plain language, with nested steps grouped under their parent. Every answer names the organization it came from, by its Lume address.

A long workflow is read page by page, 60 steps at a time. The walk-through is given once every page is read.

## Limits to know about

- If Lume shortened or cut something (text, branches, calls, waits or triggers), the answer says which steps and what. Open the workflow in Lume for the full detail.
- If a later page cannot be read, the answer says it covers steps 1 to N only and does not describe an ending.
- It finds a workflow by name, reading on page by page until it is found. If there are several matches it asks which one, and it never picks a near match without asking.
- It explains the published version unless you ask for another.
- It does not show expressions or tool ids unless you ask and your role allows it.
- Reads are limited to about 60 a minute per person.
- If the Lume connection is not set up, it says so and points to the install steps.
