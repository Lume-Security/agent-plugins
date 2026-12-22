# Monitor Runs

A skill in the [Lume Security Platform](../../) plugin · Lume account needed

Shows what is running, what finished, what failed, and why a run failed. A run is one execution of a workflow. It is read-only.

## Run it

**1. Install the plugin and sign in.** Follow the install steps for [Claude Code](../../README.md#install-in-claude-code) or the [Claude app](../../README.md#install-in-the-claude-app). You need your Lume subdomain: `acme` if you sign in at `acme.lumesecurity.com`.

**2. Start a new session and ask in your own words.**

> What failed today?

> Did the offboarding finish?

> Did the last access request run finish?

You do not need to name the skill.

## What it reads

Workflow names, and for each run its status, the step it is on, when it started and finished, and for a failure the step that failed and the kind of error. It reads nothing else.

## What you get

A short answer in plain words. Every answer:

- names the organization it came from, by its Lume address;
- says the filter and the time window it used, in UTC;
- says it covers the runs you can see, because what you can read depends on your role in Lume.

An empty list is reported that way: "no failed runs among the runs you can see in this window". It is never reported as "nothing failed".

## Limits to know about

- It cannot tell which person a run is for. Ask about one person and it lists the recent runs of the workflow with their start times, and you open Lume to see which is theirs.
- It does not show what a run is waiting for, nor a run's inputs or outputs. Open the run in Lume for those.
- A status it does not know, such as waiting or paused, is reported as Lume gives it.
- Lists are short by default. If there are more runs, it says so and offers to show them.
- Reads are limited to about 60 a minute per person.
- If the Lume connection is not set up, it says so and points to the install steps.
