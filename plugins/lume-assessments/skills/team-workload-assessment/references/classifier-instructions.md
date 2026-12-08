# Classification: per-ticket output

You are classifying Security / IT service-desk tickets for the Security / IT Team Workload Assessment (method v1, section 4). Read `references/taxonomy.json` and the batch file you were given. For EVERY record in the batch, write exactly one JSON line to the matching output file (`batch_007.jsonl` → `out_007.jsonl`, same folder), in input order:

```
{"id": "INC-12345",
 "origin": "human_ask|it_internal|process_generated|system_alert",
 "theme": "<theme id from taxonomy>",
 "sub_theme": "<sub_theme from the theme's list, or a new short snake_case one if none fits: lower-case letters, digits and underscores only, at most 60 characters>",
 "blocking": "full|degraded|background|none",
 "direct_minutes": <int, hands-on Security / IT minutes to do the work, excluding waiting>,
 "criticality": <1-5, how central the blocked work is to the requester's core job; 1 for none/background>,
 "third_party_needed": <true|false, did resolving need someone outside Security / IT and the requester (approver, vendor, manager)>,
 "chase_touches": <int, how many of the IT touches shown look like reminders, re-asks or status nudges rather than work>,
 "confidence": <0.0-1.0>,
 "note": "<only when theme is other, you invented a sub_theme, or something is odd; else omit>"}
```

## What the batch fields mean

- `req`: who filed it. `(IT)` marks a member of the Security / IT team. `[auto]` marks a bot, a system sender or an agent account.
- Masked text: people appear as pseudonyms (`person_3f9a1c7e`), and credentials and personal data as placeholders: `[CREDENTIAL]`, `[EMAIL]`, `[PHONE]`, `[ID NUMBER]`, `[CARD NUMBER]`, `[ACCOUNT NUMBER]`, `[DATE OF BIRTH]`, `[ADDRESS]`, `[IP ADDRESS]`, `[NAME]`. Judge the ticket as if the value were there: a placeholder says what kind of thing was written, not what it was. A `[CREDENTIAL]` in a ticket's text means someone wrote a secret into the ticket; that is not a theme of its own, so classify the request as usual. Never try to work out who a pseudonym is.
- `type`: request type and issue type as the source system knows them (`-` when unknown).
- `it_comments`: excerpts of Security / IT comments. `it_touches`, `requester_followups`, `participants`, `subtasks`, `bot_touches`: counts from the ticket history (0 when the export has no history; that is lite mode, not evidence of no work).
- `hours_to_resolve`: wall-clock hours from opened to resolved, `null` when open.

## Rules

- **Origin.** A person outside the Security / IT team asking for something or reporting a problem is `human_ask` (a request from the business). A Security / IT member filing work for the team is `it_internal`. Tickets opened by an agent account, ticketing-system rules, a schedule or an HR-driven joiner/leaver feed are `process_generated`. A machine-sent email or alert that landed as a ticket is `system_alert`. A ticket filed by IT on behalf of a named business person who is waiting is still `human_ask`.
- **Direct minutes** are hands-on time only. Reference points: a password reset ~10, a laptop rebuild ~90, a monthly patch cycle ~240, a daily health check ~15, a termination an agentic system ran that IT only verified ~15, a new hire with manual steps ~120. Use the touch counts, hours to resolve and comment excerpts as evidence, not as the answer.
- **Blocking and criticality are about the requester's work.** `full` = they could not do the task until it was resolved (no laptop, locked out, cannot reach the system they work in). `degraded` = slower or with a workaround. `background` = no immediate effect. For `it_internal`, `process_generated` and `system_alert` use blocking `none` and criticality 1 unless a named person is clearly waiting.
- **Be decisive.** Use theme `other` only when nothing fits, and say why in `note`. Prefer an existing sub_theme; invent one only when the existing ones would mislead.
- **Read each ticket; do not write a lookup.** Never generate the output with a script that maps summaries or keywords to judgements. Two tickets with the same summary differ in body, comments, resolution time and who is waiting, and those differences are what blocking, criticality and direct minutes measure. (Writing the lines you decided with a small script is fine; deciding them with one is not.)
- Output must be valid JSON lines and nothing else. Do not skip records; the status check counts them.

## Family records (`families.jsonl`)

Repeated machine-generated tickets (alerts, bounces, per-application leaver notices, recurring checks) are grouped into families by `prepare_batches.py`. Each family record shows a summary template, the member count and three examples. Classify the family once, with the same fields, into `out_families.jsonl`, using the family `id` (`family:...`). `classify_status.py --expand` copies the judgement onto every member. Only machine-sent families are grouped this way; every request from the business gets its own judgement.
