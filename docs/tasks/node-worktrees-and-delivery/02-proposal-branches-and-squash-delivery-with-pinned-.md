---
title: 'Proposal branches and squash delivery, with pinned task trees and every task''s trailers'
proposal: docs/proposals/node-worktrees-and-delivery.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/worktrees.py, plugins/discipline/src/discipline/run_build.py, plugins/discipline/src/discipline/build.py, plugins/discipline/tests/test_worktrees.py, plugins/discipline/tests/test_run_build.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [node-worktrees-and-delivery/01] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [§6.9]                 # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_worktrees.py, plugins/discipline/tests/test_run_build.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2027-01-01T22:27:54.557Z'
base: bdb226ef519c80eaedc83907968388cecc1a606e
built: '2027-01-01T22:43:22.295Z'
built-tree: 6f5cce010124d34da72686b5f5a5d054aa124c10
units: [records]
blocked-by:
---

## Brief

Proposal §3.2. With `unit: proposal`, a run scoped to a proposal (or a task of one) delivers to
`discipline/proposal/<name>`, made from the target when missing, by phase 2's gated merge. When the
proposal's last task is done, a `squash` step: in a temporary worktree at the target, `git merge
--squash` of the proposal branch, the full gate on that tree, one commit titled with the proposal's
title carrying every task's `Task:` trailer, `Proposal:`, `Approved-by:` where a task needed it and
`Verified:` from the gate; the target moves as phase 2's delivery moves it (fast-forward or
compare-and-swap, never forced). Before the squash each task's committed tree is pinned under
`refs/discipline/tasks/<proposal>/<NN>` and the task's `built-tree` points at it, so `discipline trace`
and the ledger still show each task's own diff. The proposal branch is deleted locally once the squash is
delivered (on the remote only when `commits.push` is `agent`). Done: tests against real git repositories
(tests/test_team.py `Repo`): a proposal of two tasks lands as one squash commit with both trailers, the
pinned trees resolve, a failing gate on the squash leaves the target untouched, a moved target is
handled as in phase 2.

<!-- What to build, precisely enough for an agent that knows nothing else: the proposal's build step,
the spec sections and decisions it rests on, and what done looks like (the acceptance tests). -->

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->

- `tests/test_worktrees.py` `ProposalLandingTest` (real git repositories): the proposal branch made from the
  target and the run's deliveries going there; a later run starting on it (fast-forward, and reset when the
  target moved); `pending` until every task is committed, nothing changed; two tasks landing as one squash
  commit titled "Invoicing" with both `Task:` trailers, `Proposal:`, `Approved-by:` and `Verified: gate`, each
  task's tree pinned (a tree ref), `built-tree` pointing at it and each task's own diff recoverable; a failing
  gate on the squash leaving the target and the branch untouched; a target moved before the landing (squash
  on top) and during the gate (`waiting`, never forced); a conflict; `integrate: merge`; the remote branch
  deleted only when agents push; the squash message read back by `git interpret-trailers`.
- `tests/test_run_build.py`: a run of two tasks with `unit: proposal, integrate: squash` landing as one
  commit; a proposal not done staying on its branch and the next run building only the rest and landing it; a
  failing gate on the squash stopping the run with main untouched; only the landed proposal pushed; a run
  without `--proposal` refused after its first plan; no `delivery:` block delivering exactly as phase 2.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->

- The landing is one `land` step at the run's end, after the record; "done" is read from the proposal branch's
  task files and commits; runs start on the proposal branch (decision
  2027-01-01-a-proposal-branch-lands-at-the-run-s-end-from-commits-and-ta).
- Assumptions reported for docs/assumptions/node-worktrees-and-delivery.md: a run with `unit: proposal` must
  name one proposal; runs are moved onto the proposal branch at their start; what "the last task is done"
  means; `integrate: rebase` with `unit: proposal` refused until task 03.
