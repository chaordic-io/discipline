---
title: Docs for the feedback loop
proposal: docs/proposals/feedback-loop.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [docs/SPEC.md, README.md, CHANGELOG.md, plugins/discipline/skills/bootstrap/, plugins/discipline/skills/working/, plugins/discipline/skills/upgrade/, plugins/discipline/src/discipline/init.py, plugins/discipline/tests/test_plugin.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [feedback-loop/03, feedback-loop/04, feedback-loop/05] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: []                     # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_plugin.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
---

## Brief

<!-- What to build, precisely enough for an agent that knows nothing else: the proposal's build step,
the spec sections and decisions it rests on, and what done looks like (the acceptance tests). -->
Build step 6 of docs/proposals/feedback-loop.md (§3 Design, §5 Tests, §Q-a Answers).
- `docs/SPEC.md`: a section for the feedback loop (signals, retro, report, overlays) linking the skills.
- `README.md`: the report, `discipline retro`, `/discipline:retro` and overlays where they belong (the
  command table, the software factory table, how the parts fit); claims only what is built.
- `CHANGELOG.md`: fold "Unreleased" into 0.7.0 with migration notes (`kind`, `runs.jsonl` union merge,
  `.claude/report.html` in `.gitignore`, overlays). Do not bump versions: the maintainer releases.
  Also a migration note for the reserved lens names: `discipline check` now fails a profile whose
  `customLenses` has a lens named `builder` or after a plugin skill (`stack`, `working`, `answers`, ...;
  the error lists them all), names that were valid in 0.6.0. Say how to rename one: the key in
  `.agents/profile.json` (and in `overrides`), its checklist file if named after it, and the lens in
  `.claude/review/units.json` (`discipline lenses apply`); the ledger's entries for the old name no
  longer match, so the renamed lens is reviewed afresh. `/discipline:upgrade` applies it.
- Bootstrap templates: `.gitignore` gets `.claude/report.html` (via `init.py`); `/discipline:working`
  mentions the retro at the end of a proposal; `/discipline:upgrade` knows overlays are the project's.

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
