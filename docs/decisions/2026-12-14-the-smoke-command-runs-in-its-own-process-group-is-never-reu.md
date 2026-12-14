---
title: 'The smoke command runs in its own process group, is never reused, and is logged as a gate run of scope smoke'
date: 2026-12-14
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [build]                # one or two of the spec's areas, e.g. invoicing
spec: [docs/SPEC.md#the-smoke-command]  # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_tasks.py::SmokeTest, plugins/discipline/tests/test_build.py::BuildTest]
superseded-by:               # set later: the file of the decision that replaced it
from: gate-speed/12          # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Task gate-speed/12 (docs/proposals/gate-speed.md §3.8, third bullet): an optional `smoke` command in
`project.json` that starts the product and checks it from outside, run by `tasks built --strict` and
`build commit` after the gate, with a timeout (`smoke.timeout`, 300 s by default) and its timing recorded
"as for the gate (scope `smoke`)". How to run a command that starts a server, and how to record it, were
left to the build.

## Decision

- The runner is `tasks.run_smoke` (plugins/discipline/src/discipline/tasks.py), beside `checks_from`, so
  the smoke command of a task's base judges the task. It runs the command through the shell in a
  session of its own (`start_new_session`), standard input closed, output to a temporary file rather than
  pipes; at the timeout the whole process group is killed; when it ends (pass or fail) whatever is left in
  its process group is killed, so a server it started doesn't outlive the check or hold its port.
- A smoke pass is never reused: it runs every time `tasks built --strict` or `build commit` gets to it,
  even when the gate's pass on the same code was reused. A pass is still written to the local gate cache
  (scope `smoke`, keyed by the command and the code tree) so `discipline build stamp` can name `smoke`.
- Each run is a line in `runs.jsonl` with `kind: gate`, `scope: smoke`, and the same `step`, `tasks`,
  `tree`, `seconds` and `passed` as a gate run. `build.affected_verified` ignores smoke rows.
- `smoke` is a string (the command) or `{"command", "timeout"}`; `discipline check` validates the type.
- `build commit` refuses with `nothing committed: the smoke command …` (`build.SMOKE_FAILS`), and the
  build loop treats it as a failing gate (one batch repair).

## Alternatives turned down

- `subprocess.run(..., capture_output=True, timeout=…)`, as the gate runs: a background server the
  command starts inherits the pipes, so reading them waits until the server exits (past any timeout), and
  killing only the shell leaves the server running.
- Reusing a smoke pass on the same code, like the gate: the smoke checks the started product, which
  depends on more than the code tree (ports, services, the machine), and the brief says the commit runs
  it after the gate.
- A separate `smokeTimeout` key: the brief names `smoke.timeout`, which the object form gives while a
  plain string stays valid.
- Adding `smoke` to `gate.GATE_SCOPES` and running it through `gate.gate_run`: gate.py is outside this
  task's paths, and the smoke has no affected scope, no files and no cache reuse; the row is written with
  the same shape instead.

## Conventions taken during the build

- `tasks built` runs the smoke only with `--strict` (the brief's words), with or without `--affected`.
- Smoke rows keep their `step` (verify | commit): `discipline retro`'s first-time quality (signals.py)
  then counts a task's first verify row, which is the gate's when the gate ran.
