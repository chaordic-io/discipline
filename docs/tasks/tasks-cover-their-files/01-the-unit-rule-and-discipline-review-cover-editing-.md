---
title: 'The unit rule and discipline review cover, editing units.yaml or units.json in place'
proposal: docs/proposals/tasks-cover-their-files.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/review.py, plugins/discipline/tests/test_review.py, plugins/discipline/src/discipline/config.py, plugins/discipline/tests/test_config.py, plugins/discipline/src/discipline/cli.py, README.md] # the paths this task changes; nobody else edits them meanwhile
depends-on: []               # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [6.1, 6.3]             # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_review.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-30T21:31:33.470Z'
base: fe9b73a82d5983cf66998ef026e52b1fe9d6dccd
built: '2026-12-30T22:28:24.222Z'
built-tree: c53b993aedc8816c4edfd2f93ed2a2ee77e05a68
units: [cli, method, records, review-loop]
blocked-by:
---

## Brief

Build step 1 of docs/proposals/tasks-cover-their-files.md (§3.1, §3.2, §3.3; §5 "The rule", "The
command"). Today `review.uncovered(files)` (review.py) lists the files under the roots that no unit
covers, and `discipline check` (check.py) fails on them; nothing adds them to a unit, so the build loop
stopped twice on 2026-12-30.

Build, in review.py:
- **The rule (§3.1)**, a function choosing the unit for one uncovered file `f`: count the files in `f`'s
  folder that a unit covers (working-tree files, by `review.unit_of`); the unit with the most wins. A
  folder with no covered files defers to its parent, up to the `roots` entry. A tie at the first folder
  that has covered files, or nothing covered up to the root, chooses nothing. It returns the unit (or
  None), the candidates on a tie, and the reason as text, e.g. "3 of 4 files in
  plugins/discipline/src/discipline/ are in records".
- **What is added (§3.2):** the file's exact path when its folder already has files; `<folder>/**` once
  for a new folder whose files are all new and all go to the same unit (the outermost new folder). A glob
  never matches a file the task didn't add.
- **The command (§3.3):** `discipline review cover [FILE...] [--unit ID] [--dry-run] [--json]`. No files:
  every uncovered file. `--unit` decides the files the rule left open, and overrides the rule. One line per
  file (the path added, the unit, why). Exit 1 when a file is left without a unit, naming the candidate
  units and the command to run (`discipline review cover <file> --unit <id>`). Refused, nothing written: a
  file already covered, outside `roots`, or left out by the global exclude; an unknown `--unit`. A second
  run changes nothing.
- **Editing in place** (docs/proposals/configs-in-yaml.md §3.4; CLAUDE.md "Users' repositories are
  someone else's"): the paths are appended at the end of the unit's `include`, nothing removed or
  reordered. units.yaml through `yamlconf.set_in_file` (task configs-in-yaml/03); the older units.json by
  an in-place text edit that keeps every other byte (in config.py or review.py), both checked by reading
  the result back (docs/decisions/2026-12-30-config-edits-in-place-are-checked-by-reading-the-result-back.md).
  Which file holds the units: `config.path("units")`.
- Expose the logic as a function task 02's `tasks built` can call with a list of files, returning what it
  added and what it could not decide, without printing.
- List `review cover` in cli.py's command help beside the other review commands.

Rests on SPEC §6.1 ("New files and units.json": a path added by a task that doesn't own the units must
pass `tasks.units_change_refusal`, covering only files the task added) and §6.3 (checks from before a
change: only adding paths). The SPEC text itself is task 05's.

Done: the tests below pass, and in a temporary repository with an uncovered new module `discipline check`
fails before `discipline review cover` and passes after it.

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->

In plugins/discipline/tests/test_review.py, against real temporary git repositories (`Repo` in
tests/test_team.py), never this one:
- the rule over a table of layouts: a clear majority; a tie (no unit, both candidates named); an empty
  folder deferring to its parent; a new folder (added as `<folder>/**`); a file outside the roots and an
  excluded file (refused);
- the command: exactly the expected paths added and every other byte of units.yaml kept (comments,
  layout), and the same for a units.json; `--unit` overrides the rule; `--dry-run` writes nothing; the
  exit codes and refusal messages; a second run changes nothing;
- the configs-in-yaml/01 shape (a new module beside others, its test module, a new `yaml_cases/` folder)
  covered as §3.1's examples say, and the added paths accepted by `tasks.units_change_refusal`.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
