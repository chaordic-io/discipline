---
title: 'tasks built accepts units.json changes covering the task''s new files'
proposal: docs/proposals/gate-speed.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/skills/, README.md, plugins/discipline/src/discipline/tasks.py, plugins/discipline/src/discipline/review.py, plugins/discipline/tests/test_tasks.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [gate-speed/08]  # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: []                     # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_tasks.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
---

## Brief

<!-- What to build, precisely enough for an agent that knows nothing else: the proposal's build step,
the spec sections and decisions it rests on, and what done looks like (the acceptance tests). -->
Build step 9 of docs/proposals/gate-speed.md (§3.7, second bullet). A follow-up from building
0.7.0 (.agents/STATUS.md): tasks that add files failed unless they owned `.claude/review/units.json`.
- `tasks built --strict` accepts a change to `.claude/review/units.json` outside the task's paths when it
  only adds paths covering files the task itself added: a new path (or glob matching only them) in an
  existing unit's `paths`, or a new unit whose paths match only them. Any other change (removing,
  renaming, changing lenses or context, a glob that also matches files the task didn't add) still needs
  the task to own the file, and the refusal says so.
- Tests in `tests/test_tasks.py` with real git repos: each accepted shape, each refused shape, and the
  old behaviour for a task that owns units.json.

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
