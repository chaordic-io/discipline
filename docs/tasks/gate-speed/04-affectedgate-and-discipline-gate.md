---
title: affectedGate and discipline gate
proposal: docs/proposals/gate-speed.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/gate.py, README.md, plugins/discipline/src/discipline/tasks.py, plugins/discipline/src/discipline/build.py, plugins/discipline/src/discipline/cli.py, plugins/discipline/src/discipline/check.py, plugins/discipline/workflows/build-loop.js, plugins/discipline/workflows/review-loop.js, plugins/discipline/skills/, plugins/discipline/tests/test_gate_cache.py, plugins/discipline/tests/test_tasks.py, plugins/discipline/tests/test_build.py, plugins/discipline/tests/test_plugin.py, plugins/discipline/tests/test_check.py, .claude/review/units.json] # the paths this task changes; nobody else edits them meanwhile
depends-on: [gate-speed/03]  # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: []                     # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_tasks.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-14T13:27:38.243Z'
base: 3c521850cea5cdfd4267344c6fbae4ff9403fd16
built: '2026-12-14T13:45:22.919Z'
built-tree: 2692e7f88ac37f48119dbac08a325e6e78f6ac8f
units: [cli, gate, method, records, review-loop]
blocked-by:
---

## Brief

<!-- What to build, precisely enough for an agent that knows nothing else: the proposal's build step,
the spec sections and decisions it rests on, and what done looks like (the acceptance tests). -->
Build step 4 of docs/proposals/gate-speed.md (§3.3 affectedGate, §5, §Q-a).
- `project.json` `affectedGate`: a command with `{files}` (changed files, space separated, shell quoted)
  or, without `{files}`, given them on standard input. `discipline gate [--affected] [--since <rev>]`
  runs the full or the affected gate (changed files against `--since`, default the task's base / HEAD);
  no affectedGate configured means `--affected` runs the full gate and says so. Timing (task 02) and the
  cache (task 03) apply to both scopes, keyed by scope.
- `tasks built --affected` uses the affected gate in place of the full one (for batches, task 05).
- Builder and fixer prompts (build-loop.js, review-loop.js) name `discipline gate --affected` instead of
  prose when an affectedGate is set. Bootstrap asks for one in the stack batch; `/discipline:stack` gains
  the capability item "the gate can run only the affected checks, and in parallel", with examples
  marked as examples (Go test cache, nx affected, pytest --testmon). The bootstrap project.json template
  gains the key. `discipline check` validates the setting's type.
- Tests: `{files}` with spaces and quotes, standard input, no changed files, deleted files, unset.

- When this lands, update the retro skill's `gates`/`quality` rows (plugins/discipline/skills/retro/SKILL.md) to name `affectedGate` (assumption from review method#1, docs/assumptions/gate-speed.md).

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->

- `discipline gate` (`tasks.gate_main`), `tasks built --affected`, `affectedGate` in `build plan`'s
  settings and the bootstrap template, `discipline check`'s type check, the builder's and the fixer's
  prompts, bootstrap batch 2 question 7, the stack capability row, the retro `gates`/`quality` rows.
- Conventions: docs/decisions/2026-12-14-the-affected-gate-gets-code-files-only-deletions-run-the-ful.md
  (code files only, deleted files left out, deletions only run the full gate, no changes run nothing,
  cache rows carry `scope`). Assumptions as reported by the builder, listed in docs/assumptions/gate-speed.md.
- Known limit: in a parallel build's worktree, `discipline gate --affected` falls back to the full
  gate, because the worktree inherits `.claude/review/snapshot.index.lock` from the snapshot it starts
  from and `review.snapshot_tree` then can't take its lock (outside this task's paths).
