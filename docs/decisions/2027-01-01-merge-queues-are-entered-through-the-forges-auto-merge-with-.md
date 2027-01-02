---
title: 'Merge queues are entered through the forges'' auto-merge, with no method flag on GitHub'
date: 2027-01-01
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [delivery]             # one or two of the spec's areas, e.g. invoicing
spec: [§6.9]                 # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_forge.py, plugins/discipline/tests/test_check.py]  # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: node-worktrees-and-delivery/05 # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Task node-worktrees-and-delivery/05 (proposal §3.4, §Q-a 6 and 7): `delivery.queue: merge-queue` puts a run's
pull request in GitHub's merge queue, and a merge request in GitLab's merge train, "through auto-merge when the
target's protection requires the queue". How a request enters, and what `integrate` means there, was open.

## Decision

- Nothing of discipline's own queues: the request node's auto-merge step is the way in. On GitHub `gh pr merge
  <N> --auto` **without** `--merge|--squash|--rebase` when `queue: merge-queue` (gh 2.108's help: on a branch that
  requires a merge queue "no merge strategy is required"; the queue's settings choose the method), so `integrate`
  doesn't apply there. On GitLab the same `glab mr merge <N> --auto-merge --yes [--squash|--rebase]` as without a
  queue: with merge trains on, auto-merge adds the request to the train (GitLab's merge trains docs), and `glab`
  has no train flag.
- The request node reads `delivery.queue` itself from the project settings at its worktree
  (`forge.project_queue`) when its caller doesn't pass it, so the build pipeline's `deliver` stage and the run's
  executor needed no new input.
- `discipline check` warns when the queue is on with `via: pr` and `autoMerge` off (a person enqueues then); the
  refusal of `queue: merge-queue` with `via: merge` stays `config.delivery_issues`' (task 01).

## Alternatives turned down

- **Pass `integrate`'s method flag to `gh pr merge --auto` on a queued branch too:** gh's help doesn't say the
  flag is accepted there, and the queue sets the method anyway; left out rather than rely on undocumented
  behaviour.
- **Add the pull request to the queue through the GraphQL API (`enqueuePullRequest`):** discipline reaches forges
  only through their command lines (decision 2027-01-01, a run's request is found by its branch), and auto-merge
  does the same once checks pass.
- **GitLab's merge trains API (`POST /merge_trains/merge_requests/:iid`) through `glab api`:** auto-merge already
  routes to the train, and it keeps one command for both cases.
- **A `queue` input on the pipeline's `deliver` stage:** the pipeline and `run_build.py` belong to other tasks;
  reading the settings where the request is made is enough, and a pipeline input can be added later.
