---
title: 'Merge queues through auto-merge (GitHub''s merge queue, GitLab''s merge trains), refused combinations, docs on merge_group CI'
proposal: docs/proposals/node-worktrees-and-delivery.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/forge.py, plugins/discipline/src/discipline/check.py, plugins/discipline/tests/test_forge.py, plugins/discipline/tests/test_check.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [node-worktrees-and-delivery/04] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [§6.9]                 # the docs/SPEC.md section(s)
acceptance: []               # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2027-01-01T23:37:42.223Z'
base: 1efc3cf5b4817127e6e9603e6846c15221f84edd
built: '2027-01-01T23:43:53.271Z'
built-tree: 3385ef7fcccef710b3fc05979b905382ccbe2f2d
units: [gate, records]
blocked-by:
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

- `forge.auto_merge(..., queue)`: on GitHub with `queue: merge-queue`, `gh pr merge <N> --auto` without a method
  flag (the queue sets it); on GitLab the same `glab mr merge --auto-merge` (merge trains take auto-merge). Verified
  against gh 2.108's help, GitHub's merge queue docs, GitLab's merge trains docs and glab's generated `mr merge`
  docs; not run against a real queue (step 9). Decision 2027-01-01 "Merge queues are entered through the forges'
  auto-merge".
- `forge.deliver_request` reads `delivery.queue` from the project settings at its worktree when not given one
  (`run_build.py` is not this task's), records `queue` in its result, and the body says whether the request enters
  the queue by itself or waits for a person.
- `discipline check` warns (section `delivery`, `config.delivery_issues`) when `queue: merge-queue` with `via: pr` has
  `autoMerge` off; the refusal with `via: merge` was task 01's (`config.delivery_issues`), now also tested end to
  end in tests/test_check.py `MergeQueueTest`.
- SPEC §6.9 "Merge queues": the above, and the CI a queue needs (`on: merge_group`, merge train pipelines).
