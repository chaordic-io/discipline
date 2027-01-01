---
title: 'discipline delivery detect; bootstrap and upgrade ask and write delivery:'
proposal: docs/proposals/node-worktrees-and-delivery.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/delivery.py, plugins/discipline/src/discipline/cli.py, plugins/discipline/tests/test_delivery.py, plugins/discipline/skills/bootstrap/, plugins/discipline/skills/upgrade/] # the paths this task changes; nobody else edits them meanwhile
depends-on: [node-worktrees-and-delivery/01] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [§6.9]                 # the docs/SPEC.md section(s)
acceptance: []               # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
---

## Brief

Proposal §3.6, §Q-a 1. `discipline delivery detect [--json]` reads the CI files it knows (GitHub
Actions first, then GitLab CI's `rules`/`only` on the default branch and tags) and reports, with file
and line: deploys on every push to <target> / releases on tags / can't tell. The bootstrap skill and
`/discipline:upgrade` run it, show what it found, and ask "Does every commit on <target> reach users?"
only when it can't tell; every commit ships: `unit: proposal`, `via: pr`; tags ship: `unit: run`, `via:
merge`; no answer: `unit: proposal`, `via: pr` with a comment saying why. They write the `delivery:`
block only with the person's answer; an existing project keeps phase 2's behaviour until upgrade asks
(§Q-a 1). Done: detect tests over small CI files of each kind (push-to-deploy, tag releases, neither,
GitLab), the JSON shape, and the skills naming only commands that exist.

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
