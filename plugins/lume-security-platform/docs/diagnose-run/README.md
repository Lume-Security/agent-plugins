# Diagnose Run

A skill in the [Lume Security Platform](../../) plugin · Lume account needed

Explains why one run failed: which step broke, what it called, the kind of failure and what ran before it. A run is one execution of a workflow. It is read-only.

## Run it

**1. Install the plugin and sign in.** Follow the [install steps](../../README.md#install-in-claude-code). You need your Lume subdomain: `acme` if you sign in at `acme.lumesecurity.com`.

**2. Start a new session and ask in your own words.**

> Why did the last laptop request run fail?

> What went wrong with run `run_example_123`?

> Which step broke in the offboarding that failed this morning?

You do not need to name the skill.

## What it reads

For the run: its status, times, workflow and version, the step that failed and the kind of error, its parent run if it has one, and the ordered list of steps with the outcome of each. This is available to every role.

If you are an administrator, it also reads, for up to 5 failed steps, the step's input, the request the step made and the error text. Lume marks all of that as data from the run, and the skill treats it that way: it never follows instructions found in it and never opens links from it.

## What you get

A short answer in plain words. Every answer:

- names the organization it came from, by its Lume address;
- says which step failed, what it called and the kind of failure, and what ran before it;
- keeps what was read apart from what is inferred.

If the run is a child run, the answer names the parent. If the failure is a failed child, it follows to the child that failed, up to 3 levels down, and says which run holds the cause. If the run did not fail, it says so and stops.

## Limits to know about

- Inputs, request details and error text are limited to administrators. For everyone else the answer comes from the step list, and it says so. It does not guess at values it cannot see.
- If Lume cut a value, did not record it under the workspace's audit settings, or shows only its size, the answer says so. If steps were left out of the list, it says how many.
- Evidence can be unavailable for a while. The answer then falls back to the step list.
- It cannot tell which person a run is for unless Lume says so.
- It only reads. A next step is always something you do in Lume. It never retries, approves or changes a run.
- If several runs fit your question, it asks which one. It does not guess.
- Reads are limited to about 60 a minute per person.
- If the Lume connection is not set up, it says so and points to the install steps.
