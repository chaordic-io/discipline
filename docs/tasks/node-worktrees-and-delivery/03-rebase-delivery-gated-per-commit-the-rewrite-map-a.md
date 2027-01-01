---
title: 'Rebase delivery gated per commit, the rewrite map and its readers'
proposal: docs/proposals/node-worktrees-and-delivery.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/worktrees.py, plugins/discipline/src/discipline/run_build.py, plugins/discipline/src/discipline/trace.py, plugins/discipline/src/discipline/tasks.py, plugins/discipline/tests/test_worktrees.py, plugins/discipline/tests/test_run_build.py, plugins/discipline/tests/test_trace.py, plugins/discipline/src/discipline/runstatus.py, plugins/discipline/tests/test_runstatus.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [node-worktrees-and-delivery/02] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [§6.9]                 # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_worktrees.py, plugins/discipline/tests/test_trace.py, plugins/discipline/tests/test_run_build.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2027-01-01T22:43:24.051Z'
base: 8cd94b0f007093a65c590de718044669c15083c1
built: '2027-01-01T23:04:24.800Z'
built-tree: 8eb8f6d5ae976bec38c04b999e6f637390431dfa
units: [records]
blocked-by:
widened: [plugins/discipline/src/discipline/runstatus.py, plugins/discipline/tests/test_runstatus.py] # the paths the build loop added to `owns` (`discipline build widen`): once per task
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

- Tests: `test_worktrees.RebaseDeliveryTest` (real git: a clean rebase of three commits, each gated oldest first,
  the map written; a conflict; a middle commit failing its gate with the target untouched; the gate cache
  skipping a tree that passed; the mode kept in run.json for `run deliver`; the map's reader over gone,
  abbreviated, chained, looping and unreadable entries; dropped commits; a proposal landing by rebase),
  `test_trace.RewrittenCommitTest` (`discipline trace` resolving a rewritten, garbage-collected `base` and a
  `Fixes:` value through the map), `test_run_build` (a run delivering by rebase with its gate time in the log and
  result; a proposal landing by rebase; the log line's format).
- The map is read from `git log` pairs, not a `post-rewrite` hook (decision
  2027-01-01-the-rewrite-map-pairs-a-rebase-s-commits-from-git-log).
- Assumptions reported for docs/assumptions/node-worktrees-and-delivery.md: the run's branch follows to the
  rebased commits once delivered; the map is written only when the target moved; a proposal's batches go to
  its branch by merge and only its landing rebases (lifting #a9); `run deliver` retries the mode run.json
  names; only a `base` that is gone is looked up.
- `discipline run status` shows each delivery by rebase that gated commits (`gates`: the deliver nodes' and the
  landing's results, and run.json `delivery` from a `run deliver` by hand, each once), with each commit's seconds;
  the list shows the last one. Tested in `test_runstatus` (`test_the_gates_of_a_delivery_by_rebase`; the JSON
  keys test gains `gates`, a new key, so `shape` stays 1).

- Paths widened by the build loop: plugins/discipline/src/discipline/runstatus.py, plugins/discipline/tests/test_runstatus.py (plugins/discipline/src/discipline/runstatus.py: The brief asks for the per-commit gate time in `run status`. `view`, `run_text` and `list_text` only show deliveries that waited or stopped, so they must read `gates` and `gateSeconds` from run.json `delivery` and the deliver nodes' results.; plugins/discipline/tests/test_runstatus.py: The tests for that `run status` output (text and --json) go here.); listed as docs/assumptions/node-worktrees-and-delivery.md#a16.
