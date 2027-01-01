---
title: 'Merge queues through auto-merge (GitHub''s merge queue, GitLab''s merge trains), refused combinations, docs on merge_group CI'
proposal: docs/proposals/node-worktrees-and-delivery.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/forge.py, plugins/discipline/src/discipline/check.py, plugins/discipline/tests/test_forge.py, plugins/discipline/tests/test_check.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [node-worktrees-and-delivery/04] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [§6.9]                 # the docs/SPEC.md section(s)
acceptance: []               # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
---

## Brief

Proposal §3.4, §Q-a 6 (and 7). Merge queues through auto-merge: with `queue: merge-queue` (only with
`via: pr`, refused otherwise by `discipline check`), auto-merge enters GitHub's merge queue when the
target's protection requires one, and GitLab's merge trains (**verify** `glab`'s flags for adding to a
train) for a GitLab remote. `discipline check` refuses `queue: merge-queue` with `via: merge`, and warns
when auto-merge is off (the queue then waits for a person to enqueue). The docs say a project's CI must
also run on `merge_group` events (GitHub) for the queue to pass. Done: fake-forge tests for enqueueing on
both forges, the refused combinations in check tests.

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
