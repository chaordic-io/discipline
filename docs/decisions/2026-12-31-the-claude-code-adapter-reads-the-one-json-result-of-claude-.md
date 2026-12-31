---
title: The Claude Code adapter reads the one JSON result of claude -p and keeps recorded outputs raw
date: 2026-12-31
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [build, review]        # one or two of the spec's areas, e.g. invoicing
spec: ['6.9']                # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_runner_claude.py]  # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: dag-runner/03          # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Task dag-runner/03 builds the first adapter for a real harness, `claude-code` (docs/proposals/dag-runner.md
§3.3), and had to settle how it reads what `claude -p` prints and how its tests replay real outputs.

## Decision

- The adapter runs `claude -p --output-format json` and reads the one result object it prints at exit
  (whole output, else the last `type: result` line). Liveness comes from the process tree, as for every runner
  (docs/decisions/2026-12-31-runner-liveness-reads-process-tree-cpu-time-from-ps-not-stre.md).
- `structured_output` is the answer; when it is null the `result` text goes through the common
  classification, so a question in prose and an answer the harness's own schema check refused are both nudged.
  `is_error` or an `error*` subtype is a harness failure, `error_max_budget_usd` the `budget` limit,
  `permission_denials` the denials (`tool_name`, `tool_input`).
- Usage: cost `total_cost_usd`; tokens input, output, and cache as creation plus reads; the model the
  `modelUsage` entry that cost the most; seconds the runner's own timing, not `duration_ms`.
- Recorded outputs in `tests/runner_cases/claude-code/` are raw `claude -p` output (with what the case is, how
  it was made and the claude version); what each classifies to lives in the test, so re-recording a case
  changes only data.
- Roles map to agents in a table in the adapter (taken from the workflows' `agentType`); a role not in it is
  refused, so a typo never runs a read-only role with write tools.

## Alternatives turned down

- **`--output-format stream-json --verbose`**: gives events while running, but liveness already comes from the
  process tree, and the final result object carries everything the contract needs; streaming would add a parser
  for a format that changes more often.
- **Expected endings inside the case files**: keeps data and expectation together, but mixes recorded output
  with our interpretation of it; a re-recorded case would have to be hand-edited.
- **The model from `--model`**: what was asked for is not what ran (aliases, fallbacks); usage is reported, never
  estimated, so with no `modelUsage` the model is unknown.
- **An unknown role running with no agent**: forgiving, but a misspelt read-only role would get write tools.
- **Passing `--max-budget-usd` from the node's budget**: the brief's command line has no such flag and the
  runner's budget decides about nudges; left for the budget work of task 09.

## Tried and abandoned

- Checking the read-only guard's Bash rule headless: the review reader refused the write on its own each time,
  so the hook was never reached; the builder guard was checked instead (it fired, and claude reported it in
  `permission_denials`).
