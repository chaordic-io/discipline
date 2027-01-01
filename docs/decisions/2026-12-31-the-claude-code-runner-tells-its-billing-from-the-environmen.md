---
title: 'The Claude Code runner tells its billing from the environment only, never from stored credentials or claude auth status'
date: 2026-12-31
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [runner]               # one or two of the spec's areas, e.g. invoicing
spec: [6.9]                  # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_runner_claude.py]  # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: runner-benchmark/01    # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Task runner-benchmark/01 (docs/proposals/runner-benchmark.md build step 1): the runner recorded
`billing: unknown` for Claude Code running on the maintainer's login in darkbench's container, where it
should say `subscription`.

## Decision

`runner_claude.detected_billing` reads only the environment the node's `claude -p` gets, in Claude
Code's order of credentials: a cloud provider (`CLAUDE_CODE_USE_BEDROCK`/`_VERTEX`/`_FOUNDRY`) is
`api`; a gateway's `ANTHROPIC_AUTH_TOKEN` tells nothing; `ANTHROPIC_API_KEY` is `api`;
`CLAUDE_CODE_OAUTH_TOKEN` (`claude setup-token`) is `subscription`. Otherwise the
`runners.claude-code.billing` setting, else `unknown`. The node's environment is the run's less
`LEAKS` (the same as `run.ENV_LEAKS`, pinned by a test), so the token and `HOME` reach every node.

## Alternatives turned down

- Run `claude auth status --json` once per runner (it reports `authMethod: claude.ai` and the plan for a
  stored login): an extra process per run, an output format discipline has no recorded cases of, and
  tests that would reach the real `claude` on PATH unless every one stubs it; a stored login can be
  told by the setting instead.
- Read `~/.claude/.credentials.json`: discipline would read a file holding the user's login secrets,
  and on macOS the login is in the keychain, so it would tell only on some systems.
- Treat `ANTHROPIC_AUTH_TOKEN` as `api`: a gateway may bill anything; `unknown` (or the setting) never
  claims what can't be told.
