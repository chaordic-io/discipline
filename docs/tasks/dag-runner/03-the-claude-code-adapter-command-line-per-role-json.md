---
title: 'The Claude Code adapter: command line per role, JSON and schema parsing, cost, tokens and billing, permission denials, nudges by --resume; recorded outputs and the live suite'
proposal: docs/proposals/dag-runner.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/runner_claude.py, plugins/discipline/tests/test_runner_claude.py, plugins/discipline/tests/runner_cases/claude-code/, plugins/discipline/tests/live/] # the paths this task changes; nobody else edits them meanwhile
depends-on: [dag-runner/02]  # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [6.8]                  # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_runner_claude.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-31T01:25:26.648Z'
base: 22c1716d7de79cd339310c1f7dcacf43e2725d0d
built: '2026-12-31T01:36:25.131Z'
built-tree: 7eadcf066c072511df619253caf9ee93fa247b72
units: [records]
blocked-by:
---

## Brief

Build step 3 of docs/proposals/dag-runner.md (§2 "Claude Code headless", §3.3 "The Claude Code adapter",
"Permissions"; §5 "Runners", "Live"): the first real runner, registered as `claude-code` in task 02's
registry.

**`src/discipline/runner_claude.py`:**
- **The command line per role:** `claude -p --output-format json --json-schema <the role's schema>
  --agent <the role's plugin agent> --plugin-dir <this plugin's folder> [--model M]
  --dangerously-skip-permissions`, run in the node's directory, the prompt on standard input (never in an
  argument). Read-only roles (reviewer, skeptic, second-verifier, delta-reviewer) run as
  `discipline:review-reader` and add `--disallowedTools Edit Write MultiEdit NotebookEdit`; the plugin's
  hooks still apply as an extra. For the writing roles' agent types, use what `workflows/build-loop.js`
  and `review-loop.js` give each role today (a role with none runs without `--agent`).
- **Parsing** the one JSON object: `structured_output` (the answer), `result`, `is_error`, `subtype`,
  `terminal_reason`, `session_id`, `num_turns`, `duration_ms`, `total_cost_usd`, `usage`, `modelUsage`,
  `permission_denials`, mapped to task 02's contract and endings; a non-empty `permission_denials` fails
  the node naming the tool. Nudges go to the same session with `--resume <session_id>`.
- **Billing:** `api` when `ANTHROPIC_API_KEY` is set, else the runner's `billing` setting when there is
  one (task 04 adds it; read it if present), else `unknown`. Capabilities: schema, read-only tools,
  resume, tokens and cost. A missing `claude` executable is an `error` ending that names it.
- **Recorded outputs:** `tests/runner_cases/claude-code/` holds real outputs of `claude -p` (success, a
  schema failure, a prose question, a permission denial, an error, a timeout's partial output), each a
  JSON file saying what the case is and the claude version it came from. Record them with a real `claude`
  where one is available (nothing personal: no paths under a home folder); otherwise write them from the
  documented fields and say so under Built. The tests replay them (E5, E10).
- **The live suite:** `tests/live/` runs the adapter for real only when `DISCIPLINE_LIVE=1` (skipped
  otherwise, so `make test` never calls a model): a writing role that edits a file in a temporary
  repository, a read-only role refused an edit, a schema answer. Check how the Makefile discovers tests
  so the folder neither breaks nor slows the gate.

Verify, and record under Built (proposal Assumptions, **(verify)**): whether `claude -p --agent <plugin
agent> --plugin-dir <plugin>` applies the agent's tool list and the plugin's hooks headless. If it can't
be checked here, say so; `tasks built --strict` stays what confines a builder either way.

All paths under `src/`, `tests/` and `skills/` are in `plugins/discipline/`. Standard library only, Python
3.10+, no third-party test libraries. Read the proposal's §3 in full before starting; the decision
docs/decisions/2026-12-31-runs-get-their-own-worktrees-in-phase-2-and-the-runner-needs.md and the boundary
in docs/SPEC.md §6.8 (discipline calls no model API and runs no tool loop) hold for every task of this
proposal. Spec: describe what this task builds in docs/SPEC.md §6.9 "The DAG runner" (create the section
after §6.8 if it is not there yet, one sub-heading per piece, marked as phase 2 in progress); task 12 makes
the section whole. The JS workflows stay the default: change nothing in `workflows/`.

Done: the tests below pass and the fast gate is green.

## Tests

- `tests/test_runner_claude.py` (acceptance): the command line for each role (read-only roles get the
  review-reader agent and the disallowed tools; the prompt goes on stdin; `--model` only when set); every
  recorded case in `tests/runner_cases/claude-code/` classified to its ending with its usage (cost, tokens,
  model) and billing; a nudge resumes the session; a missing executable; the subprocess path exercised
  through a stub `claude` script on `PATH` in a temporary folder that prints a recorded case, so no model
  is called.
- `tests/live/`: skipped unless `DISCIPLINE_LIVE=1`.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->

- **Verified (proposal Assumptions, (verify)), claude 2.1.358, 2026-12-31:** `claude -p --agent <plugin agent>
  --plugin-dir plugins/discipline` applies the agent's tool list headless (run as `discipline:review-reader`, the
  session had no Write tool) and the plugin's hooks see the agent's type: run as `discipline:builder` with a
  `.claude/build/task.json` owning `a.txt`, a Write of `b.txt` was refused by the builder guard and reported in
  `permission_denials` (`tests/runner_cases/claude-code/permission-denial.json`). The review reader refused a
  Bash write on its own before the hook was reached, so the read-only guard's Bash rule was not seen to fire
  headless; `--disallowedTools` and the post-hoc checks hold either way.
- **Recorded outputs** are real `claude -p` runs (haiku, in a scratch git repository; the scratch path replaced
  by `/tmp/repo`, `credential_expires_at` dropped). The timeout case is a run sent TERM 15 s in: claude printed
  nothing, so its partial output is empty. Expectations live in the test, the case files stay raw.
- **Live suite** run once here (`DISCIPLINE_LIVE=1 python3 -m unittest discover -s tests/live`, haiku): 3 passed.
  `unittest discover -s tests` doesn't descend into `tests/live/` (not a package), so the gate never runs it.
- **Conventions:** `--disallowedTools` is placed last (it takes every argument after it); `--resume` comes before
  it. `answers` is a writing role with no agent, as the build loop's answers step has none.
- **Assumptions** (reported for docs/assumptions/dag-runner.md): an unknown role is an `error` ending before
  anything runs; the model is the `modelUsage` entry that cost most; cache tokens are creation plus reads; with
  `structured_output` null the `result` text is parsed (so a harness-refused schema answer is nudged as prose);
  `error_max_budget_usd` is the `budget` limit; the billing setting is read as `runners.claude-code.billing` in
  the project settings; `claude-code` is registered when `runner_claude` is imported (task 04, which owns
  `runners.py`, imports it with the role mapping).

- `plugins/discipline/src/discipline/runner_claude.py` added to review unit records as `plugins/discipline/src/discipline/runner_claude.py` (14 of 31 covered files in plugins/discipline/src/discipline/ are in records; by `discipline tasks built`)
- `plugins/discipline/tests/live/test_live_claude.py` added to review unit records as `plugins/discipline/tests/live/**` (13 of 27 covered files in plugins/discipline/tests/ are in records; by `discipline tasks built`)
- `plugins/discipline/tests/runner_cases/claude-code/budget.json` added to review unit records as `plugins/discipline/tests/runner_cases/**` (13 of 27 covered files in plugins/discipline/tests/ are in records; by `discipline tasks built`)
- `plugins/discipline/tests/runner_cases/claude-code/error.json` added to review unit records as `plugins/discipline/tests/runner_cases/**` (13 of 27 covered files in plugins/discipline/tests/ are in records; by `discipline tasks built`)
- `plugins/discipline/tests/runner_cases/claude-code/nudged.json` added to review unit records as `plugins/discipline/tests/runner_cases/**` (13 of 27 covered files in plugins/discipline/tests/ are in records; by `discipline tasks built`)
- `plugins/discipline/tests/runner_cases/claude-code/permission-denial.json` added to review unit records as `plugins/discipline/tests/runner_cases/**` (13 of 27 covered files in plugins/discipline/tests/ are in records; by `discipline tasks built`)
- `plugins/discipline/tests/runner_cases/claude-code/prose-question.json` added to review unit records as `plugins/discipline/tests/runner_cases/**` (13 of 27 covered files in plugins/discipline/tests/ are in records; by `discipline tasks built`)
- `plugins/discipline/tests/runner_cases/claude-code/read-only-agent.json` added to review unit records as `plugins/discipline/tests/runner_cases/**` (13 of 27 covered files in plugins/discipline/tests/ are in records; by `discipline tasks built`)
- `plugins/discipline/tests/runner_cases/claude-code/schema-failure.json` added to review unit records as `plugins/discipline/tests/runner_cases/**` (13 of 27 covered files in plugins/discipline/tests/ are in records; by `discipline tasks built`)
- `plugins/discipline/tests/runner_cases/claude-code/success.json` added to review unit records as `plugins/discipline/tests/runner_cases/**` (13 of 27 covered files in plugins/discipline/tests/ are in records; by `discipline tasks built`)
- `plugins/discipline/tests/runner_cases/claude-code/timeout.json` added to review unit records as `plugins/discipline/tests/runner_cases/**` (13 of 27 covered files in plugins/discipline/tests/ are in records; by `discipline tasks built`)
- `plugins/discipline/tests/test_runner_claude.py` added to review unit records as `plugins/discipline/tests/test_runner_claude.py` (13 of 27 covered files in plugins/discipline/tests/ are in records; by `discipline tasks built`)
