---
title: 'Read-only nodes are pinned by steps of the pipeline program, and a checkpoint''s age is kept in a record beside its ref'
date: 2027-01-02
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [runner]               # one or two of the spec's areas, e.g. invoicing
spec: [§6.9]                 # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_worktrees.py, plugins/discipline/tests/test_run_review.py, plugins/discipline/tests/test_run_build.py]
superseded-by:               # set later: the file of the decision that replaced it
from: node-worktrees-and-delivery/06 # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Task node-worktrees-and-delivery/06 (proposal §3.5, §Q-a 5): read-only nodes on pinned worktrees, and checkpoints
of writing nodes pruned after 14 days. Two technical choices had to be made: where the worktrees are made and
removed, and how a checkpoint's age is known.

## Decision

- **Pinning is in the program, not the executor.** The review program (`run_review.Review.pinned`) yields a
  `pin-nodes` call step before a group of read-only agent steps and an `unpin-nodes` call step after them (final,
  so it runs past a spent budget, and also when a budget stops the review at the agents). The agents get the
  worktree through the executor's existing `where` input (an absolute directory), so `run.py` is unchanged. The
  same pattern writes checkpoints: a `checkpoint` call step after a writing agent whose answer is None, and
  `run_review.checkpoint_interrupted` before a resume for the nodes a crash or `run stop` left running.
- **Each reader's worktree is compared with its own tree once set up** (`pin_nodes`' `trees`), not the run's
  tree, so what `worktreeSetup` makes isn't counted as the node's edit.
- **A checkpoint's age** is in a JSON record beside it, `<git common dir>/discipline/checkpoints/<run>/<node>.json`
  ({ref, tree, node, run, at, reason, path}); pruning reads `at`, and keeps a checkpoint whose record is gone.
- **Ref names:** the node id as one component (letters, digits, `_`, `-`), with 8 hex digits of its hash after
  it when it had other characters, so `build:a/01` and `build:a-01` never share a ref and no `/` makes a
  directory/file clash between refs.

## Alternatives turned down

- **Pinning in the executor** (`run.Executor.perform_agent` making and removing the worktree around every
  read-only agent): one place for every pipeline, but `run.py` is outside the task's paths, and the program
  already owns every other step of the review; the executor's `where` input was enough.
- **The checkpoint's age from a reflog** (`update-ref --create-reflog`): a ref to a tree has no commit date, and
  reading reflog entries of non-commit objects is fragile across git versions; `refs/discipline/` gets no reflog
  by default either.
- **The age from the run id's timestamp**: a run can live and be resumed far longer than its start suggests.
- **Comparing each reader against the run's tree**: a `worktreeSetup` that writes an unignored file would fail
  every reader.
- **Falling back to the run's worktree when a reader's worktree can't be made**: it would run a reader unconfined
  exactly when something is wrong; the node is not run and counts as failed instead.

## Conventions taken during the build

- Node worktrees live in `.discipline/worktrees/.nodes/<run>/<node>`: `.nodes` can't be a run id (which starts
  with a letter or digit), and the folder is ignored already by the `.gitignore` of `*` there.
- The review plan (`.claude/review/run.json`, ignored) is copied into each reader's worktree, as `review show`,
  `review context` and the pinned trees' diffs read it there.
