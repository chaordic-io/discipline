---
title: 'CHANGELOG for the watcher (0.9.0) and for the workflows'' removal (the release after)'
proposal: docs/proposals/start-on-acceptance.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [CHANGELOG.md]         # the paths this task changes; nobody else edits them meanwhile
depends-on: [start-on-acceptance/03] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: []                     # the docs/SPEC.md section(s)
acceptance: []               # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
---

## Brief

Proposal §6 step 6 without the CI job (§Q-a 3). CHANGELOG.md: in 0.9.0's section, `discipline run
watch` (what it does, optional budgets with the warning, no service installed); in the section of the
release after 0.9.0 (written when task 04 is built, or added then), the workflows' removal with its
migration note. Done: the release check (`.github/release.py`) still reads 0.9.0's section; the claims
test passes.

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
