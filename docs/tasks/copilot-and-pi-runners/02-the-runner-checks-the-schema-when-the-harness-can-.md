---
title: 'The runner checks the schema when the harness can''t, and role instructions from the agent files'
proposal: docs/proposals/copilot-and-pi-runners.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/runners.py, plugins/discipline/tests/test_runners.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [copilot-and-pi-runners/01] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [§6.9]                 # the docs/SPEC.md section(s)
acceptance: []               # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
---

## Brief

Proposal §3.1, §3.2, §Q-a 1. In runners.py: `needs()` asks every role for an answer that can be
checked: `schema` (the harness enforces it) or `resume` (the runner validates and nudges); a runner
with neither is refused at plan time as now. For a runner without `schema`, a helper builds the
prompt's schema block ("Answer with one JSON object matching this schema, last in your reply") and
reads the last JSON object in the reply; `classify` and the nudges stay as they are. Add
`role_instructions(role)`: the role's agent file (`agents/builder.md`, `agents/review-reader.md`, … as
`runner_claude.agent_for` chooses them) without its front matter. Done: tests for `needs` with each
capability combination, property tests that any answer `validate` accepts is read back the same from a
reply with text around it, and `role_instructions` for every role.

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
