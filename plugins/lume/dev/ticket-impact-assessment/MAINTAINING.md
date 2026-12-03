# Maintaining the ticket-impact-assessment skill

For maintainers. Not needed to use the skill. The repository-wide rules (catalogs, versions, releasing) are in
[`docs/MAINTAINING.md`](../../../../docs/MAINTAINING.md) at the repository root.

## Where things are

```
plugins/lume/
  skills/ticket-impact-assessment/     the skill: SKILL.md, references/, scripts/, assets/sample/, evals/
  dev/ticket-impact-assessment/        verify.py, package.py, refresh_fixtures.py, fixtures/, TESTING.md
  docs/ticket-impact-assessment/       example report, one-page run guide, prompt for chat assistants
  dist/                                built zips (not committed)
```

## Checks

```bash
python3 plugins/lume/dev/ticket-impact-assessment/verify.py
```

Runs every importer, the four samples end to end against the stored classifications in `fixtures/`, a check that no
script makes a network call, and the merged four-source report. It should end with `ALL CHECKS PASSED`. Run it before
every pull request that touches the skill. [`TESTING.md`](TESTING.md) lists what each check covers and what has not been
tested.

After changing the sample data (`scripts/make_sample_data.py`), run `python3 plugins/lume/dev/ticket-impact-assessment/refresh_fixtures.py --work <folder>`,
classify the tickets it lists by following `references/classifier-instructions.md`, and run it again with `--new`.

A change to how a number is computed goes into `references/ticket-impact-assessment-method.md` first, with a new method
version, and then into the scripts.

## Downloadable zips

```bash
python3 plugins/lume/dev/ticket-impact-assessment/package.py
```

builds, into `plugins/lume/dist/`:

| File | What it is |
|---|---|
| `ticket-impact-assessment.zip` | the skill in a folder, for assistants that take a skill upload and for skills folders |
| `ticket-impact-assessment-flat.zip` | the same skill with `SKILL.md` at the zip root, to attach to a chat with `prompt.txt` |
| `ticket-impact-assessment-plugin.zip` | the whole plugin, for Cowork |
| `ticket-impact-assessment-kit-v<version>.zip` | the three zips with the run guide (HTML and PDF), the example report and `prompt.txt` |

It also rebuilds `docs/ticket-impact-assessment/example-report.html` and its screenshot from all four samples. The
screenshot and the PDF need Google Chrome (`CHROME=/path/to/chrome`); without it the script keeps the committed
screenshot and skips the PDF. Attach the zips to the GitHub release for the plugin version (`lume-v<version>`), so
people who cannot use a plugin marketplace have something to download.

## Open

- The report ends with the context-graph section and the appendix. Whether it should close with a section on what Lume
  adds is undecided.
- Only Claude Code has been run end to end. `TESTING.md` lists the other assistants and what to record for each.
