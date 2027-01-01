---
title: 'The review benchmark reviews each case in a throwaway repository borrowing objects, set up by the arm''s own CLI'
date: 2027-01-01
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [review]               # one or two of the spec's areas, e.g. invoicing
spec: []                     # the docs/SPEC.md section(s)
tests: [bench/tests/test_review.py]
superseded-by:               # set later: the file of the decision that replaced it
from: runner-benchmark/03    # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Task runner-benchmark/03 (docs/proposals/runner-benchmark.md §3.1 review half, §3.3): `bench/bench.py review`
reviews one harvested case with 0.8.1's workflow or the runner, "in a clean worktree at its tree, with only
that unit and its lenses pending". How the checkout is made and how the pending pairs are set were open.

## Decision

- **The checkout** is a new repository in a temporary folder whose object store borrows the source
  repository's (`.git/objects/info/alternates`), on a branch `main` whose first commit is `git commit-tree`
  of the case's tree (fixed identity and date), reset `--hard` onto it. The pinned discipline (v0.8.1 or the
  runner's commit) is a second such checkout. Both are removed after the review. Nothing is written to the
  source repository: no ref, no worktree, and the runner's own run worktrees and branches land inside the
  throwaway repository.
- **Only the case's unit is pending, in full, under every lens it has:** a setup commit in which the arm's
  own CLI (the pinned checkout's `bin/discipline`) ran `review baseline` over everything and then `review
  requeue` of the unit's lenses. A requeued pair has no reviewed hash left, so both versions' plans review
  it in full rather than as a diff. Checked by hand with the real v0.8.1 CLI and this branch's on a pinned
  tree of this repository: the plan selects only the unit, every lens, no `since`.
- **The workflow arm's configs:** the JSON files 0.8.1 reads, converted from the YAML ones and in their
  place (one source of truth), in the same setup commit.

## Alternatives turned down

- **`git worktree add` in this repository:** registers worktrees and needs a branch here for the runner's
  target, and the runner's run worktrees would then be made in this repository's primary checkout; a run
  that crashed would leave state in the repository being benchmarked.
- **`git clone --shared`:** the same borrowing, but copies every ref (the review trees, all branches) into
  each throwaway repository for nothing.
- **Writing the ledger from the bench with this checkout's library:** the content hashes are each version's
  own computation; a hash 0.8.1 computes differently would leave every pair stale in the workflow arm. The
  arm's own CLI writes what its loop reads.
- **Dropping the unit's ledger rows to make it "never reviewed":** edits an append-only file by hand, and
  would depend on its format in both versions; `requeue` is the command both have for "due again in full".
- **Scoping by the arms' own options alone (`--units`, the workflow's `units` arg):** the brief's runner
  command names the unit, but whether a slash prompt under `claude -p` passes args to 0.8.1's workflow is
  unverified (darkbench's probe ran a workflow without args); the ledger scopes both arms the same way,
  and the runner's `--units` only restates it.
