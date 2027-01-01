---
title: 'The Copilot adapter: runner copilot'
proposal: docs/proposals/copilot-and-pi-runners.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/runner_copilot.py, plugins/discipline/tests/test_runner_copilot.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [copilot-and-pi-runners/02] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [§6.9]                 # the docs/SPEC.md section(s)
acceptance: []               # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
---

## Brief

Proposal §3.3, §3.5, with the fixtures of task 01. `runner_copilot.py`, runner `copilot`, registered
as `claude-code` is: the command line (`-p`, `--output-format json`, `--no-ask-user`,
`--no-auto-update`, `--model`, `--resume`), the role instructions and the project's CLAUDE.md (when
there is no AGENTS.md) at the head of the prompt, the schema block; writing roles `--allow-all` with the
GitHub MCP server denied; read-only roles limited to reading plus the read-only shell allowlist (one
constant); reading the JSONL (answer, tokens, credits as cost, session, denials); billing
(subscription for a Copilot login, api for BYOK, else the setting, else unknown); effort only if task
01 found a flag. Capabilities: schema False, read_only True, resume as task 01 found. Done: parser
tests on every fixture, command lines against a fake executable (as test_runner_claude.py), billing
cases.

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
