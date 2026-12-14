---
title: The checks come from before the change
proposal: docs/proposals/gate-speed.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/skills/, README.md, plugins/discipline/src/discipline/review.py, plugins/discipline/src/discipline/overlays.py, plugins/discipline/src/discipline/lenses.py, plugins/discipline/src/discipline/tasks.py, plugins/discipline/src/discipline/build.py, plugins/discipline/src/discipline/trace.py, plugins/discipline/src/discipline/cli.py, plugins/discipline/workflows/review-loop.js, plugins/discipline/workflows/build-loop.js, plugins/discipline/tests/test_checks_from_base.py, plugins/discipline/tests/test_review.py, plugins/discipline/tests/test_overlays.py, plugins/discipline/tests/test_tasks.py, plugins/discipline/tests/test_build.py, plugins/discipline/tests/test_review_context.py, plugins/discipline/tests/test_plugin.py, plugins/discipline/tests/run_workflow.js, .claude/review/units.json] # the paths this task changes; nobody else edits them meanwhile
depends-on: [gate-speed/09]  # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: []                     # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_checks_from_base.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-14T15:52:28.018Z'
base: ce15bdeba00d65de06b1690b0e6bd466a5fcd80f
built: '2026-12-14T16:17:46.280Z'
built-tree: 65a63685a294741e8512e3fefb3db84102d3a11a
units: [cli, feedback, method, records, review-loop]
blocked-by:
---

## Brief

<!-- What to build, precisely enough for an agent that knows nothing else: the proposal's build step,
the spec sections and decisions it rests on, and what done looks like (the acceptance tests). -->
Build step 10 of docs/proposals/gate-speed.md (§3.8, first bullet). "If a change can modify the
check that judges it, the check is broken."
- While a task is verified (`tasks built`) and reviewed (the review loop, `review checklist`, `review
  context`), discipline's review configuration is read from the task's `base` commit (`git show
  <base>:<path>`), not the working tree: lens checklists (built-in ones come from the plugin and are not
  affected; project lens checklists named in the profile are), overlays in `.agents/overlays/`,
  `.agents/review-context.md`, units' `lenses` and `context` in `.claude/review/units.json`, the profile's
  lenses, and `gate`, `affectedGate`, `smoke` in `.claude/review/project.json`. A unit's own new paths
  (task 09) still count for coverage. Outside a task, the base is the tree the unit was last reviewed at
  (`trees.jsonl`); a never-reviewed unit uses HEAD.
- `discipline review context <unit>` adds "This change edits the checks themselves: <files>" when the
  unit's change touches any of them; the review loop's prompts carry it.
- Tests in `tests/test_checks_from_base.py` with real git repos: a task that edits an overlay, a project
  checklist, units.json lenses or the gate command is judged by the old ones; the next task by the new;
  files absent at base; the context line.

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->

docs/SPEC.md §6.3; decision docs/decisions/2026-12-14-a-unit-is-judged-by-the-checks-of-its-base-until-its-change-.md
(the base applies while the unit has a pair unreviewed under it, then the working tree's, so a unit whose
only change is to its checks never waits forever). New: `discipline review checklist <lens> --unit <unit>`,
`discipline review specifics [--unit <unit> ...]`, `checksBase`/`checksEdited` in the plan and
`checksEdited` in `review context --json`. Assumptions (listed by the build loop in
docs/assumptions/gate-speed.md): `build commit` keeps the working tree's gate; configuration absent at
the base means the working tree's (a missing `gate` too; `affectedGate` and `smoke` stay absent); a unit
new in the change keeps only lenses the base lists; `checksEdited` is scoped to the unit's own checks.
Three tests in tests/test_tasks.py now set the gate before the task starts (§6.3 makes a gate edited
mid-task irrelevant to that task).
