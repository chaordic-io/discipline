---
title: 'Pull requests with gh and merge requests with glab: push, create or edit, the body from the records, state in run status, autoMerge'
proposal: docs/proposals/node-worktrees-and-delivery.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/forge.py, plugins/discipline/src/discipline/run_build.py, plugins/discipline/src/discipline/runstatus.py, plugins/discipline/tests/test_forge.py, plugins/discipline/tests/test_run_build.py, plugins/discipline/tests/test_runstatus.py, plugins/discipline/src/discipline/config.py, plugins/discipline/tests/test_config.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [node-worktrees-and-delivery/03] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [§6.9]                 # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_forge.py, plugins/discipline/tests/test_run_build.py, plugins/discipline/tests/test_runstatus.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2027-01-01T23:16:52.517Z'
base: 97df7792d2e8344e34f6315e088413d27ac25099
built: '2027-01-01T23:37:40.597Z'
built-tree: 254ac39b5ac62b93b521596b41ce7a6bec949380
units: [records]
blocked-by:
widened: [plugins/discipline/src/discipline/config.py, plugins/discipline/tests/test_config.py] # the paths the build loop added to `owns` (`discipline build widen`): once per task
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

- tests/test_forge.py: the remote URL parser (tricky inputs, and a round trip over every URL form), the forge
  from the host and `delivery.forge`, the push refusals, checks in a word, the brief's first line, the body from a
  fixed record set (golden), the records read from a real repository; the request node with fake `gh` and `glab`
  (create, edit, draft then ready, auto-merge by `integrate`, view), pushing to a real bare remote; refusals
  without `commits.push: agent`, of the target and default branch, of an unknown host, a failing or missing tool,
  a rejected push.
- tests/test_run_build.py: a `via: pr` run opens one pull request and edits it, main untouched, ends "delivered
  as pull request #1" with nothing left; refused without agents pushing; a failing request stops the run; a
  proposal's merge request is a draft until its last task, then ready and merging itself by squash.
- tests/test_runstatus.py: the request as recorded and read live (`gh pr view`), the list and the report with
  no forge call, a state that can't be read, a request that stopped.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->

- Decision docs/decisions/2027-01-01-a-run-s-pull-or-merge-request-is-found-by-its-branch-through.md: the
  request is found by its branch through the forge each time, not kept by number.
- `delivery.forge` (`github` | `gitlab`, no default) is in config.py's `delivery:` schema and read by
  `config.delivery_forge`, kept out of `DELIVERY_DEFAULTS` (phase 2's behaviour and the deliver stage's keys).
- The assumptions the builder reported are listed by the build loop in docs/assumptions/node-worktrees-and-delivery.md.

- Paths widened by the build loop: plugins/discipline/src/discipline/config.py, plugins/discipline/tests/test_config.py (plugins/discipline/src/discipline/config.py: The `delivery:` schema (PROJECT['delivery'], unknown=PROBLEM) has to accept `forge: github | gitlab`, the override the brief asks for when the host is neither github.com nor gitlab.com. forge.py and run_build.call_request already read it, but `discipline check` refuses the key. The SPEC's '`delivery:` settings' bullet should name it in the same change.; plugins/discipline/tests/test_config.py: It likely pins the delivery schema's 'a mapping {target?, unit?, via?, integrate?, queue?, autoMerge?}' message and keys, so it needs the new key's cases (accepted values, an unknown value refused).); listed as docs/assumptions/node-worktrees-and-delivery.md#a24.
