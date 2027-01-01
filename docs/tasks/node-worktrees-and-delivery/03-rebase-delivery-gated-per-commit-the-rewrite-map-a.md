---
title: 'Rebase delivery gated per commit, the rewrite map and its readers'
proposal: docs/proposals/node-worktrees-and-delivery.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/worktrees.py, plugins/discipline/src/discipline/run_build.py, plugins/discipline/src/discipline/trace.py, plugins/discipline/src/discipline/tasks.py, plugins/discipline/tests/test_worktrees.py, plugins/discipline/tests/test_run_build.py, plugins/discipline/tests/test_trace.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [node-worktrees-and-delivery/02] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [§6.9]                 # the docs/SPEC.md section(s)
acceptance: []               # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
---

## Brief

Proposal §3.3, §Q-a 4. `integrate: rebase`, offered, never a default: in a temporary worktree at the
run's branch, `git rebase <target>`, then each rebased commit, oldest first, checked out and gated (the
gate cache skips a tree that passed); only when all pass does the target move to the last. A conflict or
a failing commit stops delivery with the target untouched and the run's branch as it was. The
old-to-new map (from `post-rewrite`, or `git rev-list` pairs) is written to `<git common
dir>/discipline/rewrites.jsonl` and the run's record; the readers of commit IDs (a task's `base`,
evidence, `Fixes:`, `discipline trace`) look a missing ID up there. The per-commit gate time is shown in
the run's report and `run status`. Done: real-git tests for a clean rebase of three commits, a conflict,
a middle commit failing its gate (target untouched), and `discipline trace` resolving a rewritten
`base` through the map.

<!-- What to build, precisely enough for an agent that knows nothing else: the proposal's build step,
the spec sections and decisions it rests on, and what done looks like (the acceptance tests). -->

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
