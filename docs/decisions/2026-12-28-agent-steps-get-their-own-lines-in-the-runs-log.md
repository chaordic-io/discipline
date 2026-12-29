---
title: Agent steps get their own lines in the runs log
date: 2026-12-28
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [build, review]        # one or two of the spec's areas, e.g. invoicing
spec: ["6.1"]                # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_build.py, plugins/discipline/tests/test_review.py, plugins/discipline/tests/test_build_loop.py, plugins/discipline/tests/test_signals.py, plugins/discipline/tests/test_report.py]
superseded-by:               # set later: the file of the decision that replaced it
from: harness-independence/02 # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Build step 2 of docs/proposals/harness-independence.md (§3.9, "Evidence and cost"): each agent step the
loops spawn is recorded (role, label, model, prompt hash, inputs, result, start, seconds, tokens, cost,
billing), as the baseline the phase-2 benchmark and the ETA need. The task asked for the shape in
`.claude/review/runs.jsonl` to be chosen: a `steps` list on the run's line, or lines of their own.

## Decision

- Each step is a line of its own, `{kind: "step", run, ...}`, carrying its run's id, like the gate runs'
  `kind: gate` lines (docs/decisions/2026-12-14-gate-runs-get-their-own-line-in-the-runs-log.md).
  `review.step_row` checks and normalises one (`ValueError` on a malformed step, which `discipline build
  record` and `discipline review record` turn into a refusal with a message, writing nothing);
  `review.steps()` reads them; `review.runs()` skips them as it skips gate lines.
- The steps are written in the same append as their run's line, and only when the run's line is written
  (`review.append_run(row, step_lines)`): recording again writes neither twice. The duplicate check looks
  at loop-run lines only, since step lines carry the run's id too.
- The workflows send the steps to the record step they already have; the record step itself is not
  among them (it writes them). The steps are untimed in Claude Code workflows: the runtime gives a script
  no clock (`Date` breaks resume), so a step's `started` is its run's start and its `seconds` is null
  (docs/decisions/2026-12-28-agent-steps-in-claude-code-workflows-stay-untimed-until-the-.md, harness-independence#a12). This amends the first version of this decision, which had the
  workflows time each `agent()` call with `Date.now()`: never add it back. The agent
  returns its prompt's hash beside its result (`promptHash`), from `discipline prompt … --json | grep -o
  '"hash": "…"'`, so the prompt is read once and the plain command stays what the agent follows.
- Claude Code's workflow `agent()` returns the agent's result only (checked in the runtime's API
  reference, Claude Code 2.1.358: `agent(prompt, {label, phase, schema, model, effort, isolation, …})`,
  no usage), so tokens and cost are null and billing `unknown`: never estimated.

## Alternatives turned down

- **A `steps` list on the run's line:** one line per run stays the rule for loop runs, but a long build
  run's line would hold every step (hundreds of objects on one line, harder to read and diff), and the
  phase-2 runner, which finishes nodes one by one, would have to hold every step until the run ends
  instead of appending each as it finishes (the proposal's §3.8 events, §3.9 "one line per node").
- **The record command computing the prompt hash itself:** by record time the inputs have moved on (a
  builder's task file is `built`, a review run's plan is marked), so the hash would not be of the prompt
  the agent got.
- **Running `discipline prompt … --json` as the agent's pointer:** the agent would read its brief as a
  JSON string, and the other tests and tools that follow the pointer command (`tests/test_prompt.py`
  `follow`) read plain text.
- **Estimating tokens from prompt length:** the task (and §3.9) forbids estimates; "cost unknown" is the
  honest record.

## Conventions taken during the build

- Bookkeeping steps (plan, prepare, integrate, commit, the input steps…) have the role `command`
  (the proposal's §3.2 node type); `result` is one kebab-case word of at most 40 characters.
- `seconds`, where a runtime does give one, is rounded to a tenth (null in Claude Code workflows, above); a step whose agent call throws is recorded `failed` before the error
  goes on.
- `review record` adds the run's tree (its plan snapshot) to each step's inputs unless the step names one.
