---
title: 'Live runs with copilot and pi, and phase 3''s review cases once per runner'
proposal: docs/proposals/copilot-and-pi-runners.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [bench/results/]       # the paths this task changes; nobody else edits them meanwhile
depends-on: [copilot-and-pi-runners/05] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: []                     # the docs/SPEC.md section(s)
acceptance: []               # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
---

## Brief

Proposal §5 items 1-3. With the maintainer's logins, on the subscription (costs at list price):
`discipline run doctor` with both runners; one small ready task of this repository (or a throwaway one
in a temporary repository if none is ready) built end to end with every role on `copilot`, then on
`pi`; phase 3's 60 seeded review cases (`bench/`), one attempt with each runner's reviewers, reported
beside Claude Code's with `bench report` (no margin). Results (ran, cost, nudges, flakes, denials, the
review figures) in the proposal's Built section; any defect found becomes a fix task with a
regression test.

Models: on the Copilot allowance, OpenAI (`gpt-*`) models only, never `claude-*`, for `copilot` and for Pi on `github-copilot` (decision 2027-01-01-on-the-copilot-allowance-agents-use-openai-models-not-anthro).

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
