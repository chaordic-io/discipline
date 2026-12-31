---
title: 'Runs get their own worktrees in phase 2, and the runner needs no sandbox'
date: 2026-12-31
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [maintainer]         # who decided (names or roles); empty when an agent decided alone
area: [build, review]        # one or two of the spec's areas, e.g. invoicing
spec: ["6.8"]                # the docs/SPEC.md section(s)
tests: []                    # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: docs/proposals/dag-runner.md # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

The questions of docs/proposals/dag-runner.md (harness-independence phase 2), answered by the maintainer
on 2026-12-30. Two answers changed the accepted harness-independence design.

## Decision

- **A worktree and branch per run in phase 2**, so several runs go in parallel: "No, let's do worktrees
  per run already, such that we can run parallel runs." Runs claim tasks and units in git's common
  directory and deliver each gated batch commit to the target by merge, one delivery at a time
  (dag-runner §3.6). Rebase, squash, pull requests, merge queues and a worktree for every node stay in
  phase 5.
- **No sandbox awareness:** "Project should not be sandbox aware. Agents are free to act within the
  bounds they have, whether full access on host, or in a sandbox." The runner gives agents their
  harness's full permissions (bypass) wherever it runs, and doesn't declare, detect or require a
  sandbox. The read-only roles keep their harness's tool limits and the post-hoc checks. The README
  says in plain words that on a machine with no sandbox, an agent can do whatever the user running it
  can. This reverses harness-independence §Q 3 ("the runner refuses to start agents with full
  permissions unless the project declares a sandbox") and that proposal's §3.3 text on it.

## Alternatives turned down

- One run per repository in phase 2, with claims and run worktrees in phase 5: the recommendation;
  turned down so runs can go in parallel now.
- Claims without run worktrees: two runs would edit one checkout.
- A declared sandbox with a check command, refused without (the recommendation), or a declared name
  only: turned down; the project shouldn't need to know where it runs.
- Per-role allow lists instead of bypass: any tool missing from a list stops a headless agent mid-step.
