---
title: Units that always need a person
proposal: docs/proposals/gate-speed.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/skills/, README.md, plugins/discipline/src/discipline/build.py, plugins/discipline/src/discipline/tasks.py, plugins/discipline/src/discipline/check.py, plugins/discipline/src/discipline/review.py, plugins/discipline/src/discipline/lenses.py, plugins/discipline/src/discipline/cli.py, plugins/discipline/workflows/build-loop.js, plugins/discipline/skills/bootstrap/, plugins/discipline/tests/test_build.py, plugins/discipline/tests/test_tasks.py, plugins/discipline/tests/test_check.py, plugins/discipline/tests/test_build_loop.py, plugins/discipline/tests/run_workflow.js, plugins/discipline/tests/test_plugin.py, .claude/review/units.json] # the paths this task changes; nobody else edits them meanwhile
depends-on: [gate-speed/12]  # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: []                     # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_build.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
---

## Brief

<!-- What to build, precisely enough for an agent that knows nothing else: the proposal's build step,
the spec sections and decisions it rests on, and what done looks like (the acceptance tests). -->
Build step 13 of docs/proposals/gate-speed.md (§3.8, fourth bullet). Areas that always need a person
before an agent commits (billing, user data, security, logging in, credentials), chosen per project.
- `units.json`: a unit may set `"human": true` (default false); `discipline check` validates it.
- A task whose recorded units include such a unit is built, verified and reviewed as usual, but `build
  commit` refuses to commit it without an approval for the current tree, naming the unit. `discipline
  tasks list` and `build plan` show it as waiting for approval; the build loop logs it and goes on with
  other tasks (it doesn't stop), and tasks depending on it wait.
- `discipline build approve <task> [--by <name>]` (default: git user.name) records `approved`,
  `approved-by` and `approved-tree` in the task's front matter. `build commit` then commits it with an
  `Approved-by:` trailer. A tree changed after approval needs approving again.
- Bootstrap suggests marking such units where the product has these areas; the README and SPEC are task
  06's.
- Tests with real git repos: refused without approval, committed with it, refused after the tree
  changed, the loop going on with other tasks, the check's validation.

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
