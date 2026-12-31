---
title: 'The build''s review stage runs the review pipeline inside the build run''s own graph'
date: 2026-12-31
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [build]                # one or two of the spec's areas, e.g. invoicing
spec: ["6.9"]                # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_run_review.py, plugins/discipline/tests/test_run_build.py] # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: dag-runner/08          # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Building the review pipeline and the build pipeline's review stage (task dag-runner/08). The build loop
calls the review loop as a nested workflow (`workflow('discipline:review-loop', {units})`); the brief asks
for a `review` node that expands into the review sub-graph over the batch's units.

## Decision

The review pipeline is one program (`run_review.Review`, a generator of steps like the build's), and the
build's review stage runs it inside the build run: a `review` node for the batch, and the review's steps
grown from it in the same graph, the same event log and the same run worktree, with node ids from the
build's allocator. The review's agent nodes carry `stage: review`, so the build's `kind: run` line counts
only its own agents and the review's are logged by `review record`, as the two workflows log theirs. A
review on its own (`run_review.start`) runs the same program as a run's whole graph. Each delta review is a
`delta` expansion bounded by `maxDelta`. docs/SPEC.md §6.9, "The build pipeline" and "The review pipeline".

## Alternatives turned down

- **A nested run of its own** (a review run started by the build run, with its own worktree, events and
  claims): the review must judge the batch's uncommitted work in the build's worktree, so a second worktree
  would need that work copied or committed first, and the build's resume would have to resume another
  run too; one graph resumes as one.
- **One review node run as a single opaque call** (the review program run to its end inside a node): the
  reviewers, skeptics and fixer would be invisible to the graph (no step events, no idle limits per agent,
  no resume from the middle of a review, no ETA per node for task 10).
- **Rewriting the review program as a static graph built up front:** what the review runs next depends on
  every answer (verdicts, the fixer's report, the delta review), so it grows as it goes, as the build
  program does.

## Conventions taken during the build

- The review's agents run at the build stage's agent concurrency, as the executor's concurrency is per
  node kind; a run of its own uses the review stage's.
