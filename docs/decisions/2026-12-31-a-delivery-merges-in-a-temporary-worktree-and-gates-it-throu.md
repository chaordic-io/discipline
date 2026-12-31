---
title: 'A delivery merges in a temporary worktree and gates it through the CLI there; a target not checked out moves by compare-and-swap'
date: 2026-12-31
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [build]                # one or two of the spec's areas, e.g. invoicing
spec: ["6.9"]                # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_worktrees.py] # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: dag-runner/06          # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Task dag-runner/06 (docs/proposals/dag-runner.md §3.6, §Q-a 4): delivery by merge, gated on exactly the
merged tree, never touching the target when the merge conflicts or fails its gate, never forcing.

## Decision

- When the target moved, the merge (`git merge --no-ff --no-commit <target>`) is made in a temporary,
  detached worktree at the run's commit, under `.discipline/worktrees/`, removed whatever happens. The
  full gate runs there through the CLI itself (`python -m discipline gate --json` in that folder), so the
  project's gate command, the code tree it keys the cache by and the runs-log line are exactly those of
  any other gate run; the `Verified:` line comes from that run's result (`gate`, or `gate (cached)`), as
  `build commit` works it out (decision 2026-12-14, the Verified line is worked out from the records).
- A target checked out in a worktree is fast-forwarded with `git merge --ff-only` in that worktree (the
  brief's rule, checked by the tests: it keeps non-conflicting uncommitted changes, and refuses otherwise).
  A target not checked out is moved with `git update-ref refs/heads/<target> <new> <old>`, which moves it
  only if it is still where the delivery found it: never a force.
- After a merge delivery the run's branch moves to the merge commit (fast-forward in its worktree), so the
  run's next batch builds on it and its next delivery is a fast-forward.

## Alternatives turned down

- **Merging in the run's own worktree:** a conflict or a failing gate would leave the run's tree mid-merge
  or with a merge commit to undo; the temporary worktree leaves the run as it was.
- **Calling `gate.gate_run` in-process:** it runs in `review.ROOT`, fixed at import for the primary
  worktree; changing the module globals for one call would be fragile and could mix records between trees.
- **`git branch -f` or `git push . <new>:<target>` for a target not checked out:** the first forces; the
  second refuses non-fast-forwards but doesn't detect a target that moved to another fast-forward of the
  same history between the read and the write; `update-ref` with the old value does.
- **`build stamp` in the temporary worktree for the `Verified:` line:** it would also name the review when
  the ledger covers the target's changes, but `build commit` names only what that call ran; the delivery
  keeps to the gate it ran.
