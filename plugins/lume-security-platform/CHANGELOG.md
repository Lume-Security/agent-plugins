# Changelog

One changelog for the `lume-security-platform` plugin. Each entry names the skill it changes.

## 1.2.0 (2026-12-21)

- `find-my-request`: find the requests Lume holds for one ticket key. It lists each with its workflow, a time and whether it is still open, and says how Lume found it. It asks for a ticket key and does not find requests by person. When the list is empty, when part of the lookup failed or when there are more than are listed, it says so and never reports that no request exists.

## 1.1.1 (2026-12-10)

- `diagnose-run`, `monitor-runs`: when Lume gives a plain reason for a failed step, they report it. A person who is not an administrator now gets a reason, where before they were told only that the detail is limited to administrators.

## 1.1.0 (2026-12-08)

- `diagnose-run`: explain why one run failed. It says which step failed, what that step does and the kind of failure. It follows a failed child run to the run that holds the cause. For administrators it also reads the failed step's request and error text, and treats them as data from the run. For everyone else it says that detail is limited to administrators and answers from the failed step and the kind of failure. It keeps what was read apart from what is inferred, and only suggests next steps for the person to take in Lume.
- `diagnose-run`: when Lume says which form a failed step's request is in, it reports that: with the run's values filled in, or as the workflow wrote it. It no longer expects a step input on every failed step.
- `monitor-runs`: for a failed run it now reads the cause when the person can see it, and says so in plain words. For a waiting run it says what the run waits for, the longest the wait can last, and what happens when the wait runs out, read from the workflow as published.
- `monitor-runs`: when Lume shows who or what a run is for, it uses that to find a person's run instead of asking them to look. When Lume shows the time a wait ends, it reports that time and does not work one out.
- `diagnose-run`, `monitor-runs`: when Lume lists a run's steps and their outcomes, they use the list to say how far the run got and which steps finished before a failure. They no longer say Lume cannot show this.
- `monitor-runs`: its description no longer claims "why did this run fail", which `diagnose-run` now answers, so the two are not confused.

## 1.0.0 (2026-12-04)

- First release. Connects your assistant to the Lume Security Platform, read-only. At install it asks for your Lume subdomain only (`acme` for `acme.lumesecurity.com`), not a full address.
- `monitor-runs`: check on workflow runs, and see why one failed. It says which filter and UTC window it used, says the answer covers the runs you can see, and does not guess which run belongs to a person.
- `explain-process`: explain in plain language what a workflow does, page by page. It says what was shortened or cut, and does not describe an ending it did not read.
- Both skills stop with a pointer to the install steps when the Lume connection is missing, find a workflow by name across every page, report a status as Lume gives it, and name the organization an answer came from.
