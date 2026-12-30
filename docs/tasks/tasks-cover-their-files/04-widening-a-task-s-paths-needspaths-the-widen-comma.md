---
title: 'Widening a task''s paths: needsPaths, the widen command, the loop''s second build, the assumption'
proposal: docs/proposals/tasks-cover-their-files.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/build.py, plugins/discipline/tests/test_build.py, plugins/discipline/workflows/build-loop.js, plugins/discipline/tests/run_workflow.js, plugins/discipline/tests/test_build_loop.py, plugins/discipline/src/discipline/prompt.py, plugins/discipline/tests/test_prompt.py, plugins/discipline/src/discipline/tasks.py, plugins/discipline/tests/test_tasks.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [tasks-cover-their-files/03] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [6.1, 6.3, 6.6]        # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_build.py, plugins/discipline/tests/test_build_loop.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
---

## Brief

Build step 4 of docs/proposals/tasks-cover-their-files.md (§3.6; §5 "Widening", "The loop"). The gap it
closes: configs-in-yaml/05 broke tests in modules it didn't own, and a person had to widen its paths.

- **The results:** the builder's and repairer's result schema (build-loop.js `BUILT`) gets `needsPaths`, a
  list of `{path, why}`: files the task must change and doesn't own (tests pinning the old behaviour, a
  link to a renamed file). The builder and repairer prompts (prompt.py) ask for it only after the agent
  has tried inside the task's paths.
- **The command:** `discipline build widen <id> <path>... --why TEXT` (build.py) checks the paths and adds
  them to the task's `owns`. Refused, with the reason and nothing written: the gate's own definition (the
  files whose earlier version judges a change, SPEC §6.3, `checks_from`); `.claude/review/` state; a path
  owned by another task that is building, or built and not yet reviewed; a path outside the repository's
  roots; a second widening of the same task (once per task, recorded on the task). A ready or draft task
  of the same proposal owning a widened path gets this task added to its `depends-on`; refused when that
  would make a cycle.
- **The record:** each widening is an assumption in `docs/assumptions/<proposal>.md`, written through the
  assumptions module as `discipline assumptions add` writes them, naming the task, the paths and the
  reason, with the options: confirmed (the one built); "should have been a task of its own"; other.
- **The loop** (workflows/build-loop.js): when a builder or repairer reports `needsPaths`, the loop runs
  the widen command, then builds the task once more, the brief saying what was widened and why. A refusal,
  or a second request, stops the loop with the reason, as a failed verification does now. The guard
  already denies agents `discipline build`; that stays.

Rests on SPEC §6.1 (the build loop), §6.3, §6.6, and
docs/decisions/2026-12-28-the-loops-agents-get-their-prompts-from-discipline-prompt.md.

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->

- plugins/discipline/tests/test_build.py, real git in temporary folders: widening is refused for a gate
  file, review state, a path a building (or built, unreviewed) task owns, and outside the roots; a ready
  task owning the path is ordered after this one, and a cycle is refused; a second widening is refused;
  the assumption is written with the task, paths, reason and options.
- plugins/discipline/tests/test_build_loop.py with tests/run_workflow.js: a repair reporting `needsPaths`
  leads to a widening and a second build; a second request stops the loop.
- plugins/discipline/tests/test_prompt.py: the builder and repairer prompts ask for `needsPaths`, and the
  claims test sees that the commands they name exist.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
