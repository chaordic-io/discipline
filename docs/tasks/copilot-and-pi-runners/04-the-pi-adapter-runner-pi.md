---
title: 'The Pi adapter: runner pi'
proposal: docs/proposals/copilot-and-pi-runners.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/runner_pi.py, plugins/discipline/tests/test_runner_pi.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [copilot-and-pi-runners/02] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [§6.9]                 # the docs/SPEC.md section(s)
acceptance: []               # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
---

## Brief

Proposal §3.4, §3.5, §Q-a 2, with the fixtures of task 01. `runner_pi.py`, runner `pi`, registered as
`claude-code` is: `pi --mode json --session-id <id> [--provider] [--model] [--thinking]
--append-system-prompt <role instructions file>`, nudges with `--session <id>`; writing roles the
default tools; read-only roles `--tools read,grep,find,ls,bash` with capability read_only "checked"
(runners.py's refusal accepts it; the after-node checks fail a change); reading the JSONL (the last
assistant `message_end`, usage and `cost.total` summed over assistant messages, the model, aborted or
finalError as `error`); billing by provider (api key: api; an OAuth subscription: subscription; else
the setting, else unknown); `runners.pi.provider` and `model`. Done: parser tests on every fixture and on
tricky inputs (partial lines, no message_end, usage across messages), command lines against a fake
executable, billing cases.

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
