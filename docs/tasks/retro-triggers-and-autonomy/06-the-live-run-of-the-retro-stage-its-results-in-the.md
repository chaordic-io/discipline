---
title: 'The live run of the retro stage, its results in the proposal''s Built section'
proposal: docs/proposals/retro-triggers-and-autonomy.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [docs/proposals/retro-triggers-and-autonomy.md] # the paths this task changes; nobody else edits them meanwhile
depends-on: [retro-triggers-and-autonomy/05] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: []                     # the docs/SPEC.md section(s)
acceptance: []               # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
---

## Brief

Proposal §5 "Live". Once enough has been built since the first retro for `retro due` to say `due`
(or with a threshold lowered for the trial in a throwaway copy), one build run of this repository with
the `retro` stage on; the proposal it writes is left for the maintainer to review. Record in the
proposal's Built section: whether it ran or was skipped and why, the numbers, the proposal written, its
cost, and anything that broke (each fix a task with a regression test).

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
