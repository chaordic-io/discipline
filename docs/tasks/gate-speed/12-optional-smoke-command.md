---
title: Optional smoke command
proposal: docs/proposals/gate-speed.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [README.md, plugins/discipline/src/discipline/tasks.py, plugins/discipline/src/discipline/build.py, plugins/discipline/src/discipline/check.py, plugins/discipline/src/discipline/cli.py, plugins/discipline/workflows/build-loop.js, plugins/discipline/skills/, plugins/discipline/tests/test_tasks.py, plugins/discipline/tests/test_build.py, plugins/discipline/tests/test_check.py, plugins/discipline/tests/test_plugin.py, .claude/review/units.json] # the paths this task changes; nobody else edits them meanwhile
depends-on: [gate-speed/11]  # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: []                     # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_tasks.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-14T17:03:27.287Z'
base: f1d8aef14af955f5c944cb9738249fabf129fc8a
built: '2026-12-14T17:19:58.301Z'
built-tree: 799cf7e8ade52a0eb041bd63365e7dcb7a9f4e38
units: [cli, gate, method, records, review-loop]
blocked-by:
---

## Brief

<!-- What to build, precisely enough for an agent that knows nothing else: the proposal's build step,
the spec sections and decisions it rests on, and what done looks like (the acceptance tests). -->
Build step 12 of docs/proposals/gate-speed.md (§3.8, third bullet). Project-specific: lint and tests
stay the gate; smoke is for products with something to run.
- `project.json` `smoke`: an optional command that starts the product and checks it from outside. Unset,
  nothing changes. Set: `tasks built --strict` runs it after the gate passes; `build commit` runs it
  after the gate; a failure fails like the gate, with the tail of its output. The `Verified:` line names
  it (task 11). Timing is recorded as for the gate (scope `smoke`).
- Bootstrap asks for it only when the product has something to run (web apps, services, mobile and
  desktop apps); `/discipline:stack` lists examples marked as examples (an HTTP health check after
  start-up, a browser script, a CLI invocation). The bootstrap project.json template documents the key;
  `discipline check` validates its type.
- Tests: unset, passing, failing, a command that hangs past a timeout (`smoke.timeout`, default 300 s).

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
- `smoke` is a string or `{"command", "timeout"}` (the brief's `smoke.timeout`); `discipline check`
  validates both forms (`tasks.smoke_problems`).
- Runner `tasks.run_smoke`: own process group, stdin closed, output to a temporary file, group killed at
  the timeout and anything left running stopped when it ends; never reused; timed as a gate row of scope
  `smoke` with its step; a pass is cached (scope `smoke`) so `build stamp` names it. Decision:
  docs/decisions/2026-12-14-the-smoke-command-runs-in-its-own-process-group-is-never-reu.md.
- `tasks built` runs it only with `--strict`; `build commit` refuses with `build.SMOKE_FAILS`, which the
  build loop repairs like a failing gate.
- Tests: tests/test_tasks.py `SmokeTest` (unset, passing, failing, hanging past the timeout, leftovers
  stopped, the base's command, settings and problems), tests/test_build.py (commit, refusal, stamp,
  the workflow constant), tests/test_check.py, tests/test_plugin.py (template, skills, workflow prompts).
