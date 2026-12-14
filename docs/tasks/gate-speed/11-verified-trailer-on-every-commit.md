---
title: 'Verified: trailer on every commit'
proposal: docs/proposals/gate-speed.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/skills/, README.md, plugins/discipline/src/discipline/build.py, plugins/discipline/src/discipline/check.py, plugins/discipline/src/discipline/trace.py, plugins/discipline/src/discipline/signals.py, plugins/discipline/src/discipline/report.py, plugins/discipline/src/discipline/tasks.py, plugins/discipline/src/discipline/cli.py, plugins/discipline/workflows/build-loop.js, plugins/discipline/tests/test_build.py, plugins/discipline/tests/test_check.py, plugins/discipline/tests/test_trace.py, plugins/discipline/tests/test_signals.py, plugins/discipline/tests/test_report.py, plugins/discipline/tests/test_plugin.py, .claude/review/units.json] # the paths this task changes; nobody else edits them meanwhile
depends-on: [gate-speed/10]  # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: []                     # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_build.py, plugins/discipline/tests/test_check.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
---

## Brief

<!-- What to build, precisely enough for an agent that knows nothing else: the proposal's build step,
the spec sections and decisions it rests on, and what done looks like (the acceptance tests). -->
Build step 11 of docs/proposals/gate-speed.md (§3.8, second bullet). "We stamp each commit with how
it was verified. The stamp even includes 'none'."
- `build commit` adds `Verified: <what ran on the committed tree>`: `gate` (or `gate (cached)` when the
  cache was used), `review` when `--reviewed`, `smoke` when it ran (task 12), `affected` for the batch's
  per-task checks. `discipline build stamp [--none "<reason>"]` prints the line for a person's own commit
  (running nothing; it reports what the records show ran on the current tree). `Verified: none (<reason>)`
  is valid.
- `discipline check` warns about commits since `commits.since` without a `Verified:` line, like the
  existing trailer warning; `discipline trace` shows it per commit; retro counts commits by stamp, and the
  report shows the share verified.
- Tests: the trailer written per combination; parsing (case, extra spaces, `none` with and without a
  reason); the warning over a real git repo; trace and retro over fixtures.

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
