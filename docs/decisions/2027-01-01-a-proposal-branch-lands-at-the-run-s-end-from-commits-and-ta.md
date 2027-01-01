---
title: 'A proposal branch lands at the run''s end from commits and task files; runs start on it'
date: 2027-01-01
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [build]                # one or two of the spec's areas, e.g. invoicing
spec: [§6.9]                 # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_worktrees.py, plugins/discipline/tests/test_run_build.py] # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: node-worktrees-and-delivery/02 # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Task node-worktrees-and-delivery/02 builds proposal branches and their squash (proposal §3.2). The brief says
when a proposal lands ("when its last task is done") but not where in a run that happens, how a run finds
the proposal's earlier work, or how "done" is read on a branch the person's checkout doesn't have.

## Decision

- **Where:** the landing is one `land` step at the run's end, after the run's record is committed and
  delivered to the proposal branch, so the record goes into the squash and nothing lands on the target
  after it (`run_build.Build.land`, `worktrees.land_proposal`). It runs at every end of a run with
  `unit: proposal`: a proposal not done yet is `pending` and nothing changes; one done in an earlier run
  whose landing failed lands at the next run's end.
- **Done** is read from the proposal branch itself: every task file of the proposal there is `built` with a
  commit carrying its `Task:` trailer between the target and the branch's tip, or `dropped`, or `built` on the
  target already (`worktrees.proposal_state`). The `Approved-by:` and `Fixes:` trailers of the squash are
  gathered from those commits; the pinned tree of a task is the tree of its newest such commit.
- **Runs start on the branch:** before its first plan, a run is moved to the proposal branch's tip
  (`worktrees.start_on_proposal`, a fast-forward, or `git reset --keep` when the target moved on), so the
  plan sees the tasks built there. The branch is recorded in the run's `run.json` (`proposalBranch`), where
  `worktrees.deliver` (so also `discipline run deliver`) and `worktrees.finish` read it.
- **Pins** are refs to the tree objects themselves (`refs/discipline/tasks/<proposal>/<NN>`), not commits
  wrapping them as `refs/review/trees/` does: the task file's `built-tree` is a tree ID, and a ref to it is
  enough to keep it.

## Alternatives turned down

- **Landing right after the batch that finishes the last task:** the run's record commit would come after the
  squash, and delivering it would either recreate the proposal branch or merge the run's unsquashed history
  into the target.
- **Reading "done" with `tasks.is_done` (the review ledger):** `tasks` is bound to the checkout it was
  imported in, not to a branch; a commit on the proposal branch is made only after the review (`build commit
  --reviewed`) and any approval, so the commit with the task's trailer is the same signal, readable from git.
- **Starting runs from the target and merging the proposal branch in at delivery:** the run's plan would see
  the proposal's earlier tasks as `ready` on the target and build them again.
- **Reusing `build.message` for the squash commit:** it needs `tasks.Task` objects and `trace.fix_of`, bound to
  the checkout; the squash takes its trailers from the branch's commits instead.
- **Changing `run.py` to make the run's worktree from the proposal branch:** outside this task's paths; the
  move at the run's start gets the same result inside them.

## Conventions taken during the build

- The squash commit's body lists `- <task>: <title>` for each task, as `build commit` does for a batch.
- The remote branch is deleted from `branch.<target>.remote`, else `origin`, only when it is there.
