---
title: Batches in the build loop
proposal: docs/proposals/gate-speed.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/skills/, README.md, plugins/discipline/src/discipline/build.py, plugins/discipline/src/discipline/tasks.py, plugins/discipline/src/discipline/cli.py, plugins/discipline/workflows/build-loop.js, plugins/discipline/tests/test_build.py, plugins/discipline/tests/test_build_loop.py, plugins/discipline/tests/test_tasks.py, plugins/discipline/tests/test_plugin.py, plugins/discipline/tests/run_workflow.js, .claude/review/units.json] # the paths this task changes; nobody else edits them meanwhile
depends-on: [gate-speed/01, gate-speed/03, gate-speed/04] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: []                     # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_build.py, plugins/discipline/tests/test_build_loop.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
---

## Brief

<!-- What to build, precisely enough for an agent that knows nothing else: the proposal's build step,
the spec sections and decisions it rests on, and what done looks like (the acceptance tests). -->
Build step 5 of docs/proposals/gate-speed.md (§3.4 Batches, §5, §Q-a) and decision
docs/decisions/2026-12-14-one-commit-per-batch-every-commit-passes-the-full-gate.md: one commit per
batch, every commit passes the full gate.
- `project.json` `build.batch: {tasks: N, lines: M}`, default `{tasks: 1}` (today's behaviour). Without
  an `affectedGate` the batch is 1 whatever the setting.
- `build plan` / the build loop: tasks built one after another (or in parallel worktrees as today), each
  verified with `tasks built --strict --affected`; dependent tasks may share a batch once the earlier one
  verified. The batch closes at N tasks, M changed lines, a task with `alone: true` in its front matter
  (new optional field, default no; `tasks new --alone`), nothing more ready, or a usage stop. Then one
  review of the batch's units, one full gate (cached if unchanged), one commit with every task's
  trailers (subject names the tasks; body lists each with its title).
- A failing batch gate: one repair builder with the gate output and every task of the batch, confined
  to their joint paths; gate again; still failing: nothing committed, tasks stay building, the loop stops.
- Closing rules as pure functions with table tests (`tests/test_build.py`); the loop in
  `tests/test_build_loop.py`.

- When this lands, update the retro skill's `gates`/`quality` rows (plugins/discipline/skills/retro/SKILL.md) to name `build.batch` (assumption from review method#1, docs/assumptions/gate-speed.md).

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
