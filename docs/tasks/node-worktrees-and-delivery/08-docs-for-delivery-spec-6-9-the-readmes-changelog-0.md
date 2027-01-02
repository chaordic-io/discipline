---
title: 'Docs for delivery: SPEC §6.9, the READMEs, CHANGELOG 0.9.0 (what users should run), /discipline:working'
proposal: docs/proposals/node-worktrees-and-delivery.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [README.md, plugins/discipline/README.md, CHANGELOG.md, plugins/discipline/skills/working/] # the paths this task changes; nobody else edits them meanwhile
depends-on: [node-worktrees-and-delivery/06, node-worktrees-and-delivery/07] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [§6.9]                 # the docs/SPEC.md section(s)
acceptance: []               # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2027-01-02T00:44:38.682Z'
base: 1faa2fa19bd1b6c128ceb7ca3fa1e706241ed299
built: '2027-01-02T00:51:18.154Z'
built-tree: 34758d7ec05bf2619b8a591277bead34b9b2d4a6
units: [cli, feedback, gate, method, records, review-loop]
blocked-by:
---

## Brief

Proposal §6 step 8. SPEC §6.9 gains the delivery section (settings, squash, rebase, pull/merge
requests on GitHub and GitLab, merge queues, node worktrees and checkpoints, detect then ask); the
README and plugins/discipline/README.md describe the delivery modes in plain words; CHANGELOG.md's 0.9.0
section says what users should run (`/discipline:upgrade` to choose delivery; nothing changes without
it); `/discipline:working` describes proposal branches and pull requests where it describes delivery.
Pushing is described by `commits.push`, never as "a person pushes" (§Q-a 8). Done: the claims test pins
the README's commands to the CLI; `discipline check` clean.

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
