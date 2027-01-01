---
title: 'Pull requests with gh and merge requests with glab: push, create or edit, the body from the records, state in run status, autoMerge'
proposal: docs/proposals/node-worktrees-and-delivery.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/forge.py, plugins/discipline/src/discipline/run_build.py, plugins/discipline/src/discipline/runstatus.py, plugins/discipline/tests/test_forge.py, plugins/discipline/tests/test_run_build.py, plugins/discipline/tests/test_runstatus.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [node-worktrees-and-delivery/03] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [§6.9]                 # the docs/SPEC.md section(s)
acceptance: []               # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
---

## Brief

Proposal §3.4, §Q-a 2, 3, 7, 8. A new `forge.py` behind `via: pr` with two forges: GitHub through `gh`
and GitLab through `glab` (§Q-a 7: both now), chosen from the remote's host (and a `delivery.forge`
override if the host is neither github.com nor gitlab.com). After a batch commit (or the squash): push
the run's or proposal's branch (never the target, never forced), create the pull/merge request the first
time and edit it after; the title and body written from the records by a template (tasks and their
briefs' first lines, the review's outcome, assumptions built, the gate that ran, cost and time), no
agent writing any of it. The run reads the request's state (`gh pr view --json`, `glab mr view`) when it
closes and in `run status`; it doesn't wait for CI and ends "delivered as pull request #N". A person
merges unless `delivery.autoMerge: true` (then `gh pr merge --auto` / `glab mr merge
--auto-merge` with `integrate`'s method). `via: pr` requires `commits.push: agent` and never pushes the
default branch (§Q-a 3); pushing follows `commits.push` everywhere, never a blanket "a person pushes"
(§Q-a 8). Done: tests with fake `gh` and `glab` executables recording their arguments (create, edit,
view, auto-merge; the body from a fixed record set), refusal without `commits.push: agent`, and
`run status` showing the request's state.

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
