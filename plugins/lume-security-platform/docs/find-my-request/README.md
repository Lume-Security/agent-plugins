# Find My Request

A skill in the [Lume Security Platform](../../) plugin · Lume account needed

Finds the requests Lume holds for one ticket key. A request is a run that Lume ties to a ticket. It is read-only.

## Run it

**1. Install the plugin and sign in.** Follow the install steps for [Claude Code](../../README.md#install-in-claude-code) or the [Claude app](../../README.md#install-in-the-claude-app). You need your Lume subdomain: `acme` if you sign in at `acme.lumesecurity.com`.

**2. Start a new session and ask with a ticket key.**

> Where is my request for ticket HELP-204?

> Is there a request in Lume for HELP-204?

> Is ticket HELP-204 still open in Lume?

You do not need to name the skill. If you leave the ticket key out, it asks for one.

## What it reads

For the ticket key: each request Lume holds, with its workflow, a time, whether it is still open, and how Lume found it. It reads the workflow list to give each workflow its name. If you ask for more and a request has a run id, it reads that run's status. This is available to every role.

## What you get

A short answer in plain words. Every answer:

- names the organization it came from, by its Lume address;
- lists each request with its workflow and whether it is still open;
- says what each time means: when Lume began tracking the request, or when the run was created;
- says when the list can be incomplete.

## Limits to know about

- It looks up one ticket key. It cannot find requests by a person's name, by who started them or by who they are for.
- An empty list does not prove that no request exists. A request can exist without being listed, and the answer says so.
- If part of the lookup failed, the answer says the list can be incomplete. It does not say nothing was found.
- It lists at most 20 requests for one key, and says so when there are more.
- It says whether a request is open. For a status, the steps or the reason for a failure, it needs a run id, and some requests have none here.
- It does not say whose request it is unless Lume shows that for the run.
- It only reads. A next step is always something you do. It never retries, approves or changes a request.
- Reads are limited to about 60 a minute per person.
- If the Lume connection is not set up, it says so and points to the install steps.
