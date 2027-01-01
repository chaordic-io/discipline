---
title: 'Live runs of the delivery modes, on throwaway GitHub and GitLab repositories'
proposal: docs/proposals/node-worktrees-and-delivery.md
status: draft                # draft | ready | building | built | blocked | dropped
owns: []                     # the paths this task changes; nobody else edits them meanwhile
depends-on: [node-worktrees-and-delivery/08] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: []                     # the docs/SPEC.md section(s)
acceptance: []               # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
---

## Brief

Proposal §5, §6 step 9, §Q-a 3, 7. Draft until the maintainer names a throwaway GitHub repository and a
throwaway GitLab project (with `gh` and `glab` logged in). Then live runs of each mode on a small task:
`unit: proposal` with squash, `integrate: rebase`, `via: pr` on GitHub and `via: pr` on GitLab (with
auto-merge and, where the host allows, the merge queue / merge train), a stalled writing node resumed
from its checkpoint. Results (what ran, the requests opened, cost, anything that broke) in the
proposal's Built section; each defect found becomes a fix task with a regression test.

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
