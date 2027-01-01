---
title: 'Live trial: the watcher on this repository with a small daily cap'
proposal: docs/proposals/start-on-acceptance.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [docs/proposals/start-on-acceptance.md] # the paths this task changes; nobody else edits them meanwhile
depends-on: [start-on-acceptance/02] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: []                     # the docs/SPEC.md section(s)
acceptance: []               # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
---

## Brief

Proposal §5 (the watcher only, §Q-a 3). With the maintainer's login, on the subscription: run
`discipline run watch --daily usd=<small, e.g. 5>` on this repository against a throwaway branch (never
main), commit an answered assumption or a small accepted change to that branch, and see the watcher
start one run, not restart it on the same head after it stops with work left, and stop at the daily
cap; then `--stop`. Also start it once without any budget and check the warning. Results (runs started,
cost, anything surprising) in the proposal's Built section; any defect found becomes a fix task with a
regression test. Remove the throwaway branch and worktrees afterwards.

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
