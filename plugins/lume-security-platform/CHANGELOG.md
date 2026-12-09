# Changelog

One changelog for the `lume-security-platform` plugin. Each entry names the skill it changes.

## 1.1.0 (2026-12-08)

- `diagnose-run`: explain why one run failed. It says which step failed, what that step does and the kind of failure. It follows a failed child run to the run that holds the cause. For administrators it also reads the failed step's request and error text, and treats them as data from the run. For everyone else it says that detail is limited to administrators and answers from the failed step and the kind of failure. It keeps what was read apart from what is inferred, and only suggests next steps for the person to take in Lume.
- `monitor-runs`: its description no longer claims "why did this run fail", which `diagnose-run` now answers, so the two are not confused.

## 1.0.0 (2026-12-04)

- First release. Connects your assistant to the Lume Security Platform, read-only. At install it asks for your Lume subdomain only (`acme` for `acme.lumesecurity.com`), not a full address.
- `monitor-runs`: check on workflow runs, and see why one failed. It says which filter and UTC window it used, says the answer covers the runs you can see, and does not guess which run belongs to a person.
- `explain-process`: explain in plain language what a workflow does, page by page. It says what was shortened or cut, and does not describe an ending it did not read.
- Both skills stop with a pointer to the install steps when the Lume connection is missing, find a workflow by name across every page, report a status as Lume gives it, and name the organization an answer came from.
