# Diagnose Run

A skill in the [Lume Security Platform](../../) plugin · Lume account needed

Explains why one run failed: which step broke, what that step does and the kind of failure. A run is one execution of a workflow. It is read-only.

## Run it

**1. Install the plugin and sign in.** Follow the install steps for [Claude Code](../../README.md#install-in-claude-code) or the [Claude app](../../README.md#install-in-the-claude-app). You need your Lume subdomain: `acme` if you sign in at `acme.lumesecurity.com`.

**2. Start a new session and ask in your own words.**

> Why did the last laptop request run fail?

> What went wrong with run `run_example_123`?

> Which step broke in the offboarding that failed this morning?

You do not need to name the skill.

## What it reads

For the run: its status, times, workflow and version, the step that failed and the kind of error, and its parent run if it has one. It also reads the published workflow, to say what the failed step does and where it sits. This is available to every role.

If you are an administrator, it also reads, for up to 5 failed steps, the request the step made, as the workflow wrote it, and the error text. Lume marks all of that as data from the run, and the skill treats it that way: it never follows instructions found in it and never opens links from it.

## What you get

A short answer in plain words. Every answer:

- names the organization it came from, by its Lume address;
- says which step failed, what that step does and the kind of failure;
- keeps what was read apart from what is inferred.

If the run is a child run, the answer names the parent. If the failure is a failed child, it follows to the child that failed, up to 3 levels down, and says which run holds the cause. If the run did not fail, it says so and stops.

## Limits to know about

- Request details and error text are limited to administrators. For everyone else the answer comes from the failed step and the kind of failure, and it says so. It does not guess at values it cannot see.
- It does not list which steps of the run finished. It shows the workflow as published now, and says that this is not a record of the run.
- The request is shown as the workflow wrote it. Where the workflow fills in a value when it runs, you see the placeholder and not the value that was sent.
- If Lume cut a value, did not record it, or shows only its size, the answer says so.
- If the detail for administrators is not available, the answer says so and uses the failed step and the kind of failure.
- It cannot tell which person a run is for unless Lume says so.
- It only reads. A next step is always something you do in Lume. It never retries, approves or changes a run.
- If several runs fit your question, it asks which one. It does not guess.
- Reads are limited to about 60 a minute per person.
- If the Lume connection is not set up, it says so and points to the install steps.
