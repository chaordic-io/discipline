---
title: 'darkbench''s build half with each runner: its proposal, then the runs and report --compare'
proposal: docs/proposals/copilot-and-pi-runners.md
status: draft                # draft | ready | building | built | blocked | dropped
owns: []                     # the paths this task changes; nobody else edits them meanwhile
depends-on: [copilot-and-pi-runners/06] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: []                     # the docs/SPEC.md section(s)
acceptance: []               # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
---

## Brief

Proposal §5 item 4, §6 step 7, §Q-a 4. Draft until tasks 01-06 are done and darkbench's
discipline-runner-arm is built. Write a proposal in darkbench (in /workspace/darkbench, under its own
rules: its own 0.8.1 loop builds it): the Copilot CLI and Pi in its run image, their logins (the
maintainer's, mounted like the Claude Code login of its A5), and a `discipline-run` configuration with
`runners.default.runner` set to `copilot`, and one to `pi` (Copilot provider). Once built there, the
pilot's instances with each, compared with the Claude Code runner arm by `report --compare` (no margin);
the results in this proposal's Built section.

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
