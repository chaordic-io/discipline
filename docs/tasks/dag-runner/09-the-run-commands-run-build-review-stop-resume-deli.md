---
title: 'The run commands: run build, review, stop, resume, deliver and doctor, detaching, budgets, the usage guard, evidence lines'
proposal: docs/proposals/dag-runner.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/run.py, plugins/discipline/src/discipline/cli.py, plugins/discipline/tests/test_run_cli.py, README.md, plugins/discipline/README.md] # the paths this task changes; nobody else edits them meanwhile
depends-on: [dag-runner/08, dag-runner/04] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [6.1, 6.8]             # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_run_cli.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-31T05:41:24.517Z'
base: 2ad524c801012fb5c241a9a2e2f5e3c89ae41d84
built: '2026-12-31T06:55:43.143Z'
built-tree: 64c4e45351fdafbc9eb4594577c62cb0f8efa13f
units: [cli, method, records]
blocked-by:
widened: [README.md, plugins/discipline/README.md] # the paths the build loop added to `owns` (`discipline build widen`): once per task
---

## Brief

Build step 9 of docs/proposals/dag-runner.md (§3.1 "Commands", §3.2 "Stops", §3.9 "Evidence"; §2
"Processes"): the commands people and other harnesses run.

- **`discipline run build [--proposal P ...] [--max N] [--budget steps=N,minutes=M,usd=X] [--target
  BRANCH] [--foreground]`** and **`discipline run review [--units U ...] [--lenses L ...] [--max-units N]
  [--budget ...]`** start a run. By default they detach (a child in its own session,
  `subprocess.Popen(..., start_new_session=True)`, its output into the run's folder) and print the run id
  and `discipline run status <id>`; `--foreground` stays attached (CI, tests). The target defaults to the
  current branch. A budget stops the run gracefully when reached (steps started, wall-clock minutes, USD
  where the runner reports cost; a USD budget with a runner that can't report cost is refused at start).
  **The usage guard** as the loops have it: `--stop-at`, `--stop-at-5h`, read from the quota snapshot the
  workflows read today; Claude Code only, refused with another runner.
- **`discipline run stop RUN`** ends its agents (a signal to the process group) and stops it, resumable;
  **`run resume RUN`** continues from its events (task 01); **`run deliver RUN`** retries a delivery that
  waited (task 06); **`run doctor [--runner R]`** probes each mapped runner headless in a throwaway worktree
  with what its roles need (a write, a read-only read refused a write, a shell command, a schema answer)
  and lists what it refuses or misreports. `run status` is task 10's: name it in the help as coming, or
  leave it out until then; never print a command that doesn't work.
- Wire `run` into `cli.py` and its help text; every refusal is one line saying what was wrong, with a
  non-zero exit.
- **Evidence:** the run's `kind: run` line (task 07) is written for a stopped run too.
- The runner never pushes unless `commits.push` is `agent`, and never forces.

All paths under `src/`, `tests/` and `skills/` are in `plugins/discipline/`. Standard library only, Python
3.10+, no third-party test libraries. Read the proposal's §3 in full before starting; the decision
docs/decisions/2026-12-31-runs-get-their-own-worktrees-in-phase-2-and-the-runner-needs.md and the boundary
in docs/SPEC.md §6.8 (discipline calls no model API and runs no tool loop) hold for every task of this
proposal. Spec: describe what this task builds in docs/SPEC.md §6.9 "The DAG runner" (create the section
after §6.8 if it is not there yet, one sub-heading per piece, marked as phase 2 in progress); task 12 makes
the section whole. The JS workflows stay the default: change nothing in `workflows/`.

Done: the tests below pass and the fast gate is green.

## Tests

- `tests/test_run_cli.py` (acceptance), against real temporary repositories with the fake runner: `run
  build --foreground` end to end; a detached run prints its id and runs in its own session; `run stop` ends
  it and its children, and `run resume` finishes it; each budget kind stops the run with its reason; a USD
  budget refused for a runner without cost; `run deliver` after a delivery that waited; `run doctor` lists
  a capability the fake runner is scripted to refuse; argument errors exit non-zero with one line.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->

- Paths widened by the build loop: README.md, plugins/discipline/README.md (README.md, plugins/discipline/README.md: the claims tests need both READMEs to name discipline run); listed as docs/assumptions/dag-runner.md#a73; dag-runner/12 ordered after it.
