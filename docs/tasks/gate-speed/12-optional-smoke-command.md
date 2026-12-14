---
title: Optional smoke command
proposal: docs/proposals/gate-speed.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [README.md, plugins/discipline/src/discipline/tasks.py, plugins/discipline/src/discipline/build.py, plugins/discipline/src/discipline/check.py, plugins/discipline/src/discipline/cli.py, plugins/discipline/workflows/build-loop.js, plugins/discipline/skills/, plugins/discipline/tests/test_tasks.py, plugins/discipline/tests/test_build.py, plugins/discipline/tests/test_check.py, plugins/discipline/tests/test_plugin.py, .claude/review/units.json] # the paths this task changes; nobody else edits them meanwhile
depends-on: [gate-speed/11]  # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: []                     # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_tasks.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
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
