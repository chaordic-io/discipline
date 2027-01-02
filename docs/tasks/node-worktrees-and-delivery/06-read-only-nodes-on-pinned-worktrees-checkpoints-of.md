---
title: Read-only nodes on pinned worktrees; checkpoints of writing nodes and their pruning
proposal: docs/proposals/node-worktrees-and-delivery.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/worktrees.py, plugins/discipline/src/discipline/run_build.py, plugins/discipline/src/discipline/run_review.py, plugins/discipline/src/discipline/build.py, plugins/discipline/tests/test_worktrees.py, plugins/discipline/tests/test_run_build.py, plugins/discipline/tests/test_run_review.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [node-worktrees-and-delivery/05] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [§6.9]                 # the docs/SPEC.md section(s)
acceptance: []               # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2027-01-01T23:43:55.296Z'
base: 794e9dfd19b5a682c89e5af362f7e737fbae68e3
built: '2027-01-02T00:09:11.266Z'
built-tree: a5b3cc9d0f47cf63d5a885c50334edf55bff845f
units: [records]
blocked-by:
---

## Brief

Proposal §3.5, §Q-a 5. Read-only nodes (reviewer, skeptic, second verifier, delta reviewer) run in a
detached worktree at the tree they review, made from the run's worktree and removed after the node, for
every runner; `review touched` still fails a node that edited. Writing nodes stay as today (the run's
worktree, a task worktree when `build.concurrency` > 1). When a writing node ends other than `ok` (a
stall, a ceiling, a crash, `run stop`), its worktree's tree is stored as
`refs/discipline/checkpoints/<run>/<node>` (a tree object via `git write-tree` on a temporary index,
never a commit), and the repair or a resume can start from it; `discipline build cleanup` and run
removal prune checkpoints older than 14 days. `worktreeSetup` runs in every worktree a node gets. Done:
real-git tests that a read-only node's edit never reaches the run's branch and fails the node, a
checkpoint is written on a stall and restored by the repair, pruning removes old checkpoints only.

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

- `worktrees.py`: `pin_nodes`, `unpin_nodes` (read-only nodes' detached worktrees in
  `.discipline/worktrees/.nodes/<run>/<node>`, `worktreeSetup` run there), `checkpoint`, `restore_checkpoint`,
  `checkpoints`, `prune_checkpoints` (14 days); `finish` removes a run's leftover node worktrees and prunes.
- `run_review.py`: readers between `pin`/`unpin` steps; an edit fails `unpin` and counts as `review touched`'s;
  `checkpoint` after a fixer that ends other than ok; `resumer` checkpoints interrupted writing nodes.
- `run_build.py`: `checkpoint` after every writing agent with no answer; a stalled builder goes to its repair,
  which starts from the checkpoint (`restore` step). `build.py`: `discipline build cleanup` prunes.
- Decision: docs/decisions/2027-01-02-read-only-nodes-are-pinned-by-steps-of-the-pipeline-program-.md.
- Assumptions (spec markers a27–a31, in this order): a stalled builder gets the repair; crash/stop checkpoints at
  resume; a reader without a worktree doesn't run; a delta reviewer's edit fails the delta review; a checkpoint
  without its record is never pruned.
