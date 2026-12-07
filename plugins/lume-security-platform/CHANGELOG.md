# Changelog

One changelog for the `lume-security-platform` plugin. Each entry names the skill it changes.

## 1.0.0 (2026-12-04)

- First release. Connects your assistant to the Lume Security Platform, read-only. At install it asks for your Lume subdomain only (`acme` for `acme.lumesecurity.com`), not a full address.
- `monitor-runs`: check on workflow runs, and see why one failed. It says which filter and UTC window it used, says the answer covers the runs you can see, and does not guess which run belongs to a person.
- `explain-process`: explain in plain language what a workflow does, page by page. It says what was shortened or cut, and does not describe an ending it did not read.
- Both skills stop with a pointer to the install steps when the Lume connection is missing, find a workflow by name across every page, report a status as Lume gives it, and name the organization an answer came from.
