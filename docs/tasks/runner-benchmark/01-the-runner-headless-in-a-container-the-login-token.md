---
title: 'The runner headless in a container: the login token reaches every agent node, no TTY, HOME outside the work, billing recorded as subscription on a login'
proposal: docs/proposals/runner-benchmark.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/runner_claude.py, plugins/discipline/tests/test_runner_claude.py, plugins/discipline/src/discipline/runners.py, plugins/discipline/tests/test_runners.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: []               # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [6.9]                  # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_runner_claude.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
---

## Brief

docs/proposals/runner-benchmark.md §2, §3.5 and build step 1. In darkbench's run container Claude Code
runs on the maintainer's login (`claude setup-token`; the token in the environment, `HOME` elsewhere, no
TTY). The runner starts one `claude -p` per agent node (runner_claude.py): make sure the token and the
login-related environment reach every node's process (and nothing else that leaks, as ENV_LEAKS already
drops), and that `run build --foreground --json` behaves with no TTY. Record `billing` as `subscription`
when Claude Code runs on a login rather than an API key (it records `unknown` today: read how
runner_claude decides billing), keeping `api` for an API key; costs stay Claude Code's `total_cost_usd`,
the API list-price equivalent. Update SPEC §6.9's billing text.

## Tests

Tests with recorded outputs and a stub `claude` (as test_runner_claude does): the token variable reaches
the node's environment; billing is `subscription` on a login, `api` with an API key, `unknown` when it
can't be told; no TTY needed.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
