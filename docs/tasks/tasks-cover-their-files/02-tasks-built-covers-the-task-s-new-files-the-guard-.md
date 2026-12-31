---
title: 'tasks built covers the task''s new files; the guard allows review cover; the builder and repairer prompts'
proposal: docs/proposals/tasks-cover-their-files.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/tasks.py, plugins/discipline/tests/test_tasks.py, plugins/discipline/hooks/readonly_guard.py, plugins/discipline/tests/test_guard.py, plugins/discipline/src/discipline/prompt.py, plugins/discipline/tests/test_prompt.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [tasks-cover-their-files/01] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [6.1, 6.3, 6.6]        # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_tasks.py, plugins/discipline/tests/test_guard.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-30T22:44:34.511Z'
base: e5f0142e16e766be2d981a16e08c0e1ba4acd627
built: '2026-12-30T22:57:28.879Z'
built-tree: 0892047f7406dca9f35950b196742d1f7e51638a
units: [records, review-loop]
blocked-by:
---

## Brief

Build step 2 of docs/proposals/tasks-cover-their-files.md (§3.4, §3.5; §5 "`tasks built`", "Guard",
"Claims", "Regression"). Builds on task 01's cover function and `discipline review cover`.

- **In `tasks.built`** (tasks.py): before `check_built` and the gate, with and without `--strict`, run the
  cover step for the files the task added (in `changed_since(base, now)` and absent from the base tree)
  that no unit covers, then take the snapshot tree again so the units change is part of what is verified.
  Report what it added: a line per path in the text output, and a `covered` list (`{path, unit, why}`) in
  `--json`, so the build loop's verify output and the task's Built section show it. The units change then
  goes through `units_change_refusal` as today: no new acceptance rule.
- **When the rule can't choose:** `built` fails (TaskError; the task stays building) naming the files, the
  candidate units and the command `discipline review cover <file> --unit <id>`.
- **The guard** (hooks/readonly_guard.py, `builder_reason`): builders and repairers may run `discipline
  review cover` (the BUILDER_BASH pattern must keep not matching it: say so in a comment, pin it in a
  test); every other edit of units.yaml/units.json by a task that doesn't own them is still denied, and a
  slicer may not run it. Hooks stay quiet and fast; any error lets the call through (CLAUDE.md).
- **The prompts** (prompt.py, `builder_prompt`, used for the builder and the repairer): new files are
  covered when the task is verified; when verification asks for a unit, run the command it names. Only
  that, and only now that the command exists (E10).

Rests on SPEC §6.1 ("New files and units.json"), §6.3 (only adding paths), §6.6 (the loops' prompts come
from the CLI).

Done: the tests below pass; the configs-in-yaml/01 and /02 stops (runs wf_e821512e-7cf and
wf_fe326a16-3d0) can't recur.

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->

- plugins/discipline/tests/test_tasks.py, real git in temporary folders: a task that adds a module beside
  others in a unit is covered and passes `tasks built --strict`, its added path accepted by
  `units_change_refusal`; a task whose new file has no clear unit fails naming the command, then passes
  after `discipline review cover <file> --unit <id>`. Regression: the configs-in-yaml/01 shape (a new
  module, its test and a new case folder) is verified with no person involved, and fails without the change.
- plugins/discipline/tests/test_guard.py: a builder and a repairer may run `discipline review cover`, may
  not edit units.yaml or units.json; a slicer may not run it.
- plugins/discipline/tests/test_prompt.py: the builder and repairer prompts name `discipline review cover`,
  and a claims test checks the command they name exists in the CLI.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->

- `tasks.cover_new_files` runs `review.cover` for the task's new uncovered files; `tasks.built` takes
  the snapshot again after it and returns the covered files as a fifth value. SPEC §6.1 updated.
- Assumed (reported to the workflow): when the rule places some files and leaves others open, the
  placed ones are written and the failure names them ("added meanwhile"), as `review cover` does.
- Assumed: the Built-section note is written when the units are edited, so it stays when a later check
  fails and the retry has nothing left to cover.
- Assumed: each `covered` entry also carries `include` (the path added, e.g. `tests/cases/**`).
- Assumed: a slicing agent may run `discipline review cover --dry-run` (it writes nothing).
