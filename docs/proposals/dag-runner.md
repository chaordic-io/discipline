---
title: The DAG runner - discipline run, pipeline files, run worktrees and delivery by merge, run status with ETA, the Claude Code adapter
status: building             # proposal | accepted | building | built | dropped
date: 2026-12-30
accepted-by: [maintainer]    # who accepted it (names or roles); set by `discipline proposals accept`
accepted: 2026-12-31         # the date it was accepted
area: [build, review]
decisions: [docs/decisions/2026-12-31-runs-get-their-own-worktrees-in-phase-2-and-the-runner-needs.md, docs/decisions/2026-12-31-the-run-graph-bounds-growth-along-the-chain-of-expansions-an.md, docs/decisions/2026-12-31-runner-liveness-reads-process-tree-cpu-time-from-ps-not-stre.md, docs/decisions/2026-12-31-the-claude-code-adapter-reads-the-one-json-result-of-claude-.md, docs/decisions/2026-12-31-the-role-mapping-s-names-and-capabilities-are-checked-by-run.md, docs/decisions/2026-12-31-pipeline-files-have-fixed-stage-kinds-and-roles-checked-by-t.md, docs/decisions/2026-12-31-claims-and-locks-are-o-excl-files-under-a-flock-in-git-s-com.md, docs/decisions/2026-12-31-a-delivery-merges-in-a-temporary-worktree-and-gates-it-throu.md, docs/decisions/2026-12-31-the-build-pipeline-is-a-program-of-steps-replayed-from-the-r.md, docs/decisions/2026-12-31-the-runner-s-command-nodes-run-the-cli-in-the-run-s-worktree.md, docs/decisions/2026-12-31-the-build-s-review-stage-runs-the-review-pipeline-inside-the.md, docs/decisions/2026-12-31-run-stop-signals-the-run-s-process-which-ends-its-children-s.md, docs/decisions/2026-12-31-run-status-reads-a-run-from-outside-it-stalls-by-two-cpu-sam.md] # the docs/decisions/ files this proposal led to
---

> Points marked *(convention)* are settled here without asking. The
> questions in §Q are the user's call. Statements about laws, standards or third-party behaviour cite a
> source; those marked **(verify)** must be checked against the primary source before the step that
> implements them. The spec and `docs/decisions/` are updated in the build steps, not here.

## Request

Phase 2 of docs/proposals/harness-independence.md (§7), which set the direction and the design this
proposal builds on (§3.2-3.9 there): the DAG runner in the CLI, pipeline files, `run status` with an
ETA, and the Claude Code adapter at parity with today's workflows. The maintainer (2026-12-30) asked for
everything phase 2 needs to be ready for an unattended build overnight, and while answering its
questions moved two things into this phase: a worktree and branch per run, so runs can go in parallel
(previously phase 5), and no sandbox requirement: "Agents are free to act within the bounds they have,
whether full access on host, or in a sandbox" (this reverses harness-independence §Q 3, §3.3
"Permissions"). Their answers are in §Q-a.

## Summary

- **`discipline run build|review`** runs the loops as a graph in the CLI, in a process of its own
  (`--detach` by default from a session), with `run status [--watch] [--json]`, `run stop`, `run resume`
  and `run doctor`. Its control flow ports the two workflows; their decisions already live in CLI
  commands (`build plan`, `build commit`, `review plan`, ...), which the runner calls in-process.
- **The graph:** typed nodes (`command`, `agent`, `review`, `commit`, `deliver`, `approval`), edges from
  data and `depends-on`, growth with a bound on every expansion (one repair, `maxDelta` delta passes),
  locks on owned paths, an event log per run, and resume from it after a crash.
- **Runners:** an adapter contract (`role, prompt, schema, cwd, model, limits → result, usage,
  events`), a scripted fake runner for tests, and the Claude Code adapter around `claude -p
  --output-format json --json-schema`, which reports cost, tokens, the session for a nudge and
  permission denials. Roles map to runners and models in `runners:` in the project settings; the
  default is Claude Code with its default model for every role.
- **Permissions:** agents run with their harness's full permissions (bypass) wherever discipline runs;
  discipline doesn't detect or require a sandbox. Read-only roles also get the harness's tool limits
  and keep the post-hoc checks (`review touched`, pinned trees).
- **A worktree and branch per run:** each run works in `.discipline/worktrees/<run>/` on
  `discipline/run/<run>`, claims the tasks and units it takes (in git's common directory, so every run
  sees them), and delivers each gated batch commit to the target by merge: a fast-forward when the
  target hasn't moved, else a merge commit gated on its own tree. Several runs go at once; one delivers
  at a time.
- **Pipeline files from day one:** `.discipline/pipelines/build.yaml` and `review.yaml`, generated, a
  full copy of what runs (stages from a fixed set, their roles, concurrency and bounds); `discipline
  pipelines show|init|diff --default`; `discipline check` refuses a pipeline that drops a fixed rule.
- **`run status` with an ETA** from earlier runs' step durations over the critical path, and stalls
  (a step silent past its idle limit).
- **Order and size:** 12 build steps, about 24 h. The JS workflows stay the default until phase 3's
  benchmark (harness-independence §Q-a 3); one live run on this repository closes this phase (§5).

## Assumptions

- `claude -p --agent <plugin agent> --plugin-dir <plugin>` applies the agent's tool list and the
  plugin's hooks to a headless session, as in an interactive one. If the hooks don't see the agent's
  type, the builder guard doesn't confine builders headless; `tasks built --strict` still refuses work
  outside a task's paths, as it is the check that decides. **(verify)** in step 3.
- Run worktrees under the project folder (`.discipline/worktrees/`, git-ignored) work as the task
  worktrees under `.claude/build/worktrees/` do today. *(convention)*

## Purpose fit

SPEC §0, success: "agents work unattended for days on accepted proposals without drift". Today the loops
run only inside a Claude Code session, one at a time, in the checkout people work in. The runner makes
the loop a process of its own that outlives a session, runs several at once, and records time and cost
per step, which phase 1 could only leave empty. It stays inside the boundary (SPEC §6.8): it calls no
model API and runs no tool loop; it starts harnesses through their command lines.

## 1. Current state

- **The control flow** is in `plugins/discipline/workflows/build-loop.js` (760 lines; phases Plan,
  Build, Verify, Review, Commit, Record) and `review-loop.js` (757 lines; Plan, Review, Verify, Fix,
  Delta, Record), on Claude Code's workflow runtime. Most decisions are already CLI commands the
  workflows call: `build plan` (what to start, `build.py:239`), `build prepare` (`:302`), `build
  integrate` (`:341`), `tasks built --strict`, `build repair` (`:726`), `build commit` (`:630`), `build
  record` (`:1063`), `review plan|record|touched|requeue`.
- **The prompts** are the CLI's: `discipline prompt <role>` (phase 1, `prompt.py`) for builder,
  repairer, batch-repairer, slicer, reviewer, skeptic, second-verifier, fixer and delta-reviewer. The
  answers step reads `discipline doc answers` and has no role of its own yet.
- **Evidence:** a `kind: step` line in `runs.jsonl` per agent (phase 1), with time, tokens and cost
  unknown under the workflow runtime.
- **Worktrees:** only for parallel tasks (`build prepare --worktree`, `.claude/build/worktrees/`); a
  batch builds in place, in the checkout people use. The gate cache is `.claude/review/gate.jsonl`,
  one per worktree.
- **Tests of the loops:** `tests/test_build_loop.py` (69 scenarios through `tests/run_workflow.js`, with
  scripted agents) and the review-loop scenarios in `test_review.py`, `test_review_context.py` and
  `test_checks_from_base.py`.
- **Missing:** a process that runs the loops without a Claude Code session, parallel runs, a pipeline
  anyone can read, progress beyond `tasks list` and `review status`, and time and cost per step.

## 2. Requirements and sources

- **Claude Code headless** (https://code.claude.com/docs/en/cli-reference; checked on claude 2.1.358,
  2026-12-30): `claude -p "<prompt>" --output-format json --json-schema '<schema>'` returns one JSON
  object with `structured_output` (the parsed answer), `result`, `is_error`, `subtype`,
  `terminal_reason`, `session_id`, `num_turns`, `duration_ms`, `total_cost_usd`, `usage` (input,
  output, cache tokens), `modelUsage` (per model, with `costUSD`) and `permission_denials` (a list).
  Flags seen in `--help`: `--agent`, `--agents`, `--plugin-dir`, `--model`, `--fallback-model`,
  `--resume <session>`, `--session-id`, `--max-budget-usd`, `--allowedTools`, `--disallowedTools`,
  `--permission-mode`, `--dangerously-skip-permissions`, `--add-dir`, `--output-format stream-json`
  with `--verbose`. Whether stream-json is needed for liveness, or the process tree is enough, is
  **(verify)** in step 2.
- **git:** a branch can be checked out in only one worktree (https://git-scm.com/docs/git-worktree);
  `git merge --ff-only` in a worktree keeps uncommitted changes that don't conflict, and refuses when
  they would be overwritten (https://git-scm.com/docs/git-merge) **(verify)**; refs and
  `git rev-parse --git-common-dir` are shared by all worktrees (https://git-scm.com/docs/git-rev-parse).
- **Append-only records** merge by keeping both sides (`.gitattributes` `merge=union` for the ledger,
  history, trees and runs log, already in place), so a run branch merged into the target keeps both
  sides' rows.
- **Processes:** a detached run is a child in its own session (`subprocess.Popen(...,
  start_new_session=True)`), stopped by a signal to its process group; standard library only.

## 3. Design

### 3.1 Commands

- `discipline run build [--proposal P ...] [--max N] [--budget steps=N,minutes=M,usd=X] [--target
  BRANCH] [--foreground]`: starts a build run. From a terminal or a session it detaches and prints the
  run id and `discipline run status <id>`; `--foreground` keeps it attached (CI, tests).
- `discipline run review [--units U ...] [--lenses L ...] [--max-units N] [--budget ...]`: a review
  run, as `/discipline:review-loop` is today.
- `discipline run status [RUN] [--watch] [--json]`: without a run, every run of the repository
  (running, stopped, finished in the last day) with scope, progress, ETA, cost so far and why it
  stopped; with one, its graph (§3.8).
- `discipline run stop RUN`: ends its agents and stops it, resumable. `discipline run resume RUN`:
  continues from its events. `discipline run deliver RUN`: retries a delivery that waited (§3.6).
- `discipline run doctor [--runner R]`: probes each mapped runner headless in a throwaway worktree with
  what its roles need (a write, a read-only read, a shell command, a schema answer) and lists what it
  refuses or misreports, before a real run meets it.
- `discipline pipelines show|init|diff [--default]` (§3.7).
- Usage guard as today: `--stop-at`, `--stop-at-5h` (the quota snapshot, Claude Code only).

### 3.2 The graph

- **Nodes:** `command` (a CLI function or the gate, run in-process or as a subprocess), `agent` (a role,
  its prompt from `discipline prompt`, a schema, a directory), `review` (a review sub-graph), `commit`,
  `deliver`, `approval` (waits for `discipline build approve`; the run goes on with other work). Each has
  inputs, outputs, an idle limit, a ceiling and a retry policy.
- **Edges:** data and dependency; a task's `depends-on` becomes edges between task sub-graphs.
- **Growth:** a node may add nodes: slicing adds tasks' sub-graphs, verification adds the one repair, a
  review adds the fix and up to `maxDelta` delta passes, a failing commit gate adds the one batch
  repair. Every expansion has its bound, so the graph stays acyclic and finite; adding a node that would
  close a cycle is an error, never a loop.
- **Locks:** a task's owned paths and the run's working tree in a batch are resources; nodes whose
  resources overlap never run at once. Concurrency per node kind comes from the pipeline (§3.7).
- **State:** `.discipline/runs/<run>/` in the primary worktree (the first in `git worktree list`), so
  every worktree finds every run: `run.json` (scope, target, branch, worktree, pid, settings), `events.jsonl`
  (node added, started, heartbeat, finished with result, duration, tokens, cost), `prompts/` (each
  agent node's prompt, by hash). Git-ignored. The records that outlive the run stay where they are
  (runs log, history, ledger, trees, tasks). *(convention)*
- **Resume:** the graph is rebuilt from the events; a node that started and didn't finish runs again
  (its worktree reset to its start snapshot, as `build prepare --resume` does); a node whose inputs hash
  to a finished node's is not run again *(convention: as the gate cache does)*.
- **Stops** are today's: a failing gate after its repair, an incomplete review, a budget or usage limit,
  a blocking question. A stopped run says why and what a person does next, in `run status` and in the
  final event.

### 3.3 Runners, roles, permissions

- **The adapter contract:** `run(role, prompt, schema, cwd, model, limits) → {result, usage, events}`;
  each adapter declares its capabilities (schema enforcement, read-only tools, resume, token and cost
  reporting). A role the runner can't meet is refused at plan time.
- **Endings** (harness-independence §3.3): a schema-valid result; a limit (idle, ceiling, budget); an
  error; a permission denial (the tool and input named, no nudge); or no valid result (often a question
  in prose), which gets up to two nudges in the same session (`--resume`): "no one can answer: build your
  recommendation and report it as an assumption", or the parse error; then the node fails as a flake.
  The checks after the node decide whether it is done (`tasks built --strict`, the review's coverage and
  `review touched`), never the exit code.
- **Liveness:** a node is stalled when its idle limit passes with no output and no CPU time gained in
  its process tree (read with `ps`; a four-minute gate run is activity). The ceiling is a multiple of
  the node kind's 90th-percentile duration from earlier runs, with a fixed fallback until there is
  history. Both are settings with defaults *(convention: idle 10 minutes, ceiling 3 × p90, fallback 60
  minutes)*.
- **The Claude Code adapter:** `claude -p <prompt> --output-format json --json-schema <schema> --agent
  <the role's plugin agent> --plugin-dir <this plugin> [--model M] --dangerously-skip-permissions`, in
  the node's directory, the prompt on standard input. Read-only roles (reviewer, skeptic, second
  verifier, delta reviewer) run as `discipline:review-reader` with `--disallowedTools Edit Write
  MultiEdit NotebookEdit` as well; the read-only guard and the builder guard still apply through the
  plugin's hooks, as an extra. It records `total_cost_usd`, the tokens and the model from the output;
  billing is `api` when the environment has an API key, otherwise what `runners.<name>.billing` says,
  otherwise `unknown` *(convention)*. A non-empty `permission_denials` fails the node with the tool named.
- **Permissions (§Q-a 3):** every agent gets its harness's full permissions; discipline doesn't detect,
  declare or require a sandbox, and the limits are whatever the environment sets. The README says so in
  plain words: on a machine with no sandbox, an agent can do whatever the user running it can. The
  runner itself still never pushes unless `commits.push` says agents push, and never forces.
- **Mapping:** `runners:` in the project settings: `default: {runner: claude-code, model: ...}` and
  `roles: {<role>: {runner, model, effort}}`. Phase 2 ships one runner, `claude-code`, and the fake
  runner for tests (`fake`, refused outside tests). Verification by another model is one line.
- **The answers role:** `discipline prompt answers` (new), from `discipline doc answers`, so every agent
  node's prompt comes from one command.

### 3.4 What the pipelines do (parity)

The build pipeline is the build loop's: process answered assumptions (agent `answers`); slice accepted
proposals without tasks (agent `slicer`, `build sliced`); review and commit tasks built earlier;
`build plan`; per task `build prepare`, agent `builder`, `build integrate`, `tasks built --strict
[--affected]`, one `repairer`; when the batch closes, the review sub-graph over its units, then `build
commit --reviewed` with the batch repair once, `deliver`, `build push` when agents push; `build
record`. The review pipeline is the review loop's: `review plan`, a reviewer per unit, a skeptic per
unit, the second verifier for refuted serious findings, `review touched`, the fixer, up to `maxDelta`
delta reviews, `review record`. Every branch of the workflows that `test_build_loop.py` and the review
tests pin has a scenario against the runner with the fake runner and the same outcome (§5).

### 3.5 Interactive sessions

`/discipline:build-loop` and `/discipline:review-loop` stay on the workflows until phase 3; the
working skill and the README mention `discipline run` as the way to run the loops outside Claude Code or in parallel. Any
harness that runs shell commands can start a run and follow it with `discipline run status`.

### 3.6 Run worktrees, claims and delivery

- **A run's worktree and branch:** `discipline/run/<run>` from the target's head, checked out in
  `.discipline/worktrees/<run>/` (git-ignored), with `worktreeSetup` (a project command, optional) run in
  it first. Every node of the run works there, or in a task worktree made from it when
  `build.concurrency` > 1. The person's checkout is never built in.
- **Claims:** a run claims a task when its sub-graph starts, and the units its review plans, as files
  under `<git common dir>/discipline/claims/`, each naming its run and process; another run's plan skips
  claimed tasks and units, and the path locks of §3.2 hold across runs through the same files. A claim
  lapses when its run's process is gone. A task's status changes on the run branch, so the claim is what
  other runs see before the delivery.
- **The gate cache moves to git's common directory,** so a pass counts in every worktree (the file
  under `.claude/review/` is read when the new one is missing, for one release).
- **Delivery by merge (§Q-a 4):** after each gated batch commit on the run branch, under a delivery
  lock in the common directory:
  - the target hasn't moved: the target is fast-forwarded to the run's commit;
  - it has: a merge of the target into a temporary worktree at the run's commit, gated by the full gate
    on exactly that tree, committed as a merge with `Verified:`; then the target is fast-forwarded to it;
  - fast-forwarding a target checked out in a worktree is `git merge --ff-only` in that worktree, which
    keeps the person's uncommitted changes and refuses when they would be overwritten; then the
    delivery waits, the run goes on building on its branch, and `run status` says "deliver with
    `discipline run deliver <run>`";
  - a merge that conflicts, or whose gate fails, stops delivery for that run, never the target: the run
    branch keeps the work and `run status` says what conflicted.
  Rebase, squash, pull requests and merge queues stay in phase 5.
- **Records across runs:** the ledger, history, trees and runs log merge by union, as today; review
  trees are refs, shared by all worktrees.
- **The end of a run:** after the last delivery, its worktree and branch are removed when delivered,
  and kept with a note in `run status` when not *(convention)*.

### 3.7 Pipeline files

- `.discipline/pipelines/build.yaml` and `review.yaml` (born YAML, as configs-in-yaml says), a full
  copy: `version`, then `stages`, each a kind from a fixed set (build: `answers, slice, pending, plan,
  build, verify, repair, review, commit, batch-repair, deliver, push, record`; review: `plan, review,
  verify, second-verify, touched, fix, delta, record`), with its role, concurrency, idle limit and
  bounds (`repairs: 1`, `maxDelta: 2`). The engine turns stages into the graph; a file can drop an
  optional stage (`answers`), reorder independent ones, and tune numbers.
- **Generated:** `discipline pipelines init` writes the defaults (from the plugin's
  `src/discipline/pipelines/`), filled from the project's settings (batch, concurrency, review limits);
  `discipline init` runs it. `discipline pipelines diff --default` shows how a project's copy differs
  from the current default. When the files are missing the runner uses the defaults and says so.
- **Fixed rules, checked by `discipline check` and again when a run starts:** a known version and
  stage kinds; `commit` after `verify` and `review`; nothing that drops the full gate before a commit,
  marks a writing role read-only, or builds an unaccepted proposal; every role mapped to a runner.

### 3.8 Progress and ETA

- `run status RUN`: the nodes as done, running, waiting, blocked or stopped; elapsed time; the last
  activity of running steps; stalls; cost so far. `--watch` redraws on new events; `--json` for tools.
- **ETA:** a range (median to 90th percentile) per node kind from the step lines of earlier runs (role,
  runner, and size: a task's changed lines, a unit's files), over the critical path of the remaining
  graph at the run's concurrency; nodes not added yet (repairs, fixes, delta passes) estimated from how
  often they appeared before. Early in a run it is labelled a lower bound; with fewer than 5 earlier
  steps of a kind it says the history is thin *(convention)*.
- `discipline report` shows the runs; a run that stops for a person prints so in `run status` and its
  last event.

### 3.9 Evidence

Each agent node writes its `kind: step` line to `runs.jsonl` as phase 1 defined it, now with seconds,
tokens, cost and billing from the adapter; the run's own line (`kind: run`) carries the pipeline's hash,
the runner mapping and the totals. `retro` and `report` read them unchanged.

## 4. Options considered

- **Translating the JS workflows line by line:** rejected; most of their decisions are CLI commands
  already, and the graph adds growth and locks the workflows express as loops. The parity scenarios
  (§5) are the measure, not the shape of the code.
- **Several runs sharing one checkout with claims only:** turned down by the maintainer (§Q-a 2); two
  runs would edit one tree.
- **Requiring a declared sandbox before bypass:** accepted in harness-independence §Q 3, reversed by the
  maintainer (§Q-a 3): the project shouldn't need to know where it runs.
- **Per-role allow lists instead of bypass:** tighter, but any tool missing from a list stops a headless
  agent mid-step; turned down (§Q-a 3).
- **All three delivery modes now:** turned down for merge only (§Q-a 4); rebase and squash need the
  old-to-new ID map and per-commit gating, phase 5.
- **Run state in git's common directory:** invisible to people; `.discipline/runs/` in the primary
  worktree instead (§Q-a 1), with claims and locks, which need atomic sharing, in the common directory.

## 5. Tests and verification

- **The graph:** construction, growth and bounds, locks, resume from events (a crash at every event),
  input-hash reuse; property tests over random graphs and random growth: acyclic, every node finished or
  explained, no two nodes with overlapping resources running at once.
- **Runners:** the fake runner's scripts; ending classification over recorded Claude Code outputs
  (success, schema failure, prose question, permission denial, error, timeout), kept in
  `tests/runner_cases/claude-code/` and replayed (E5, E10); liveness with a child that is silent but
  busy, and one that is silent and idle.
- **Parity:** the build-loop scenarios of `test_build_loop.py` and the review-loop scenarios, run
  through the runner with the fake runner against real temporary repositories (`tests/test_team.py`
  `Repo`), each with the workflow's outcome.
- **Worktrees and delivery:** real repositories: two runs claiming from one queue; fast-forward; a
  moved target with a clean merge, a conflicting one and one whose gate fails; a target checked out
  with unrelated and with conflicting uncommitted changes; a crashed run's claims lapsing.
- **Pipelines:** parsing, the defaults round-trip, every fixed rule refused, `diff --default`.
- **ETA:** seeded histories, thin history, the critical path at concurrency 1 and 3.
- **Live (outside the gate):** `tests/live/` runs the Claude Code adapter for real when
  `DISCIPLINE_LIVE=1`; `run doctor` against Claude Code.
- **The phase's acceptance:** once all steps are committed and the full gate passes, one live
  `discipline run build --budget usd=3` on this repository on one small ready task (or `run review` of
  one unit when none is ready); its result, time and cost reported, and anything it finds fixed with a
  regression test (§Q-a 5).

## 6. Build steps

| # | Step | Paths | Depends on | Estimate |
|---|---|---|---|---|
| 1 | The graph and run state: nodes, edges, growth with bounds, locks, the scheduler, `.discipline/runs/<run>/` with `run.json` and `events.jsonl`, resume, input-hash reuse | `src/discipline/graph.py`, `src/discipline/runs.py`, `tests/test_graph.py`, `tests/test_runs.py` | - | 3 h |
| 2 | The adapter contract, the fake runner, ending classification, nudges, liveness (idle limit by output and process-tree CPU, ceiling from p90) | `src/discipline/runners.py`, `tests/test_runners.py` | 1 | 2 h |
| 3 | The Claude Code adapter: command line per role, JSON and schema parsing, cost, tokens and billing, permission denials, nudges by `--resume`; recorded outputs; the live suite | `src/discipline/runner_claude.py`, `tests/test_runner_claude.py`, `tests/runner_cases/claude-code/**`, `tests/live/**` | 2 | 2 h |
| 4 | Roles to runners: `runners:` in the settings, plan-time refusal of a role a runner can't meet, `discipline check` on the mapping; `discipline prompt answers` | `src/discipline/runners.py`, `src/discipline/prompt.py`, `src/discipline/check.py`, `tests/test_runners.py`, `tests/test_prompt.py`, `tests/test_check.py` | 3 | 1.5 h |
| 5 | Pipeline files: the default `build.yaml` and `review.yaml`, loading, the fixed rules, `discipline pipelines show\|init\|diff`, `discipline check` on them | `src/discipline/pipelines.py`, `src/discipline/pipelines/**`, `tests/test_pipelines.py`, `src/discipline/check.py`, `src/discipline/cli.py` | 1, 4 | 2 h |
| 6 | Run worktrees and branches, `worktreeSetup`, claims and locks in the common directory, the gate cache moved there, delivery by merge under a lock | `src/discipline/worktrees.py`, `tests/test_worktrees.py`, `src/discipline/gate.py`, `src/discipline/review.py`, `tests/test_gate_cache.py` | 1 | 3 h |
| 7 | The executor and the build pipeline: stages to graph, command and agent nodes, verify, repair, commit, deliver, record; the build-loop scenarios against the fake runner | `src/discipline/run.py`, `src/discipline/run_build.py`, `tests/test_run_build.py` | 2, 4, 5, 6 | 3 h |
| 8 | The review pipeline, and the build pipeline's review stage through it; the review-loop scenarios against the fake runner | `src/discipline/run_review.py`, `tests/test_run_review.py`, `src/discipline/run.py` | 7 | 2.5 h |
| 9 | The commands: `run build\|review\|stop\|resume\|deliver\|doctor`, detaching, budgets, the usage guard, evidence lines | `src/discipline/run.py`, `src/discipline/cli.py`, `tests/test_run_cli.py` | 8 | 2 h |
| 10 | `run status` with the ETA, stalls and cost; `discipline report` showing runs | `src/discipline/eta.py`, `src/discipline/runstatus.py`, `tests/test_eta.py`, `tests/test_runstatus.py`, `src/discipline/run.py`, `src/discipline/report.py`, `tests/test_report.py` | 9 | 2 h |
| 11 | `init` and upgrade: the pipeline files and the `.gitignore` lines for `.discipline/runs/` and `.discipline/worktrees/` in users' repositories, the upgrade skill's step; this repository's own pipeline files | `src/discipline/init.py`, `tests/test_init.py` (new), `skills/bootstrap/**`, `skills/upgrade/**`, `.gitignore`, `.discipline/pipelines/**` | 5 | 1 h |
| 12 | Docs: SPEC §6.8 and a new §6.9 (the runner), README (commands, permissions in plain words), CHANGELOG with migration, the working skill, STATUS | `docs/SPEC.md`, `README.md`, `CHANGELOG.md`, `plugins/discipline/README.md`, `skills/working/**`, `.agents/STATUS.md`, `tests/test_plugin.py` | 1-11 | 1.5 h |

Paths under `src/` and `tests/` and `skills/` are in `plugins/discipline/`. New files are added to review
units by `tasks built` (docs/proposals/tasks-cover-their-files.md). Total about 25.5 h.

## Q. Questions for the user

1. **Where phase 2's new files go before phase 6.** (a) `.discipline/` now (runs, worktrees,
   pipelines), where they end up *(recommended)*, (b) under `.claude/` until phase 6 moves them.
2. **Several runs at once.** (a) one run per repository, claims with phase 5 *(recommended at the
   time)*, (b) claims now in one checkout, (c) a worktree per run now, so runs go in parallel.
3. **A sandbox before full permissions.** (a) a declared name and a check command, refused without
   *(recommended at the time)*, (b) a declared name only, (c) no sandbox awareness.
4. **Delivery in this phase.** (a) merge only; rebase, squash and PRs in phase 5 *(recommended)*, (b)
   all three now.
5. **A live run at the end.** (a) one small live run, `--budget usd=3`, after the gate *(recommended)*,
   (b) none until phase 3.

## Q-a. Answers

The maintainer, 2026-12-30, in the conversation this proposal came from:

1. (a) `.discipline/` now.
2. (c): "No, let's do worktrees per run already, such that we can run parallel runs." Run worktrees,
   claims and delivery by merge move from phase 5 into this phase (§3.6).
3. (c): "Project should not be sandbox aware. Agents are free to act within the bounds they have,
   whether full access on host, or in a sandbox." Reverses harness-independence §Q 3; the Claude Code
   adapter runs with bypass and the read-only roles' tool limits, "but see prior answer on sandboxes"
   (§3.3).
4. (a) merge only.
5. (a) one small live run.
- Accepted by maintainer, 2026-12-31. Recommendations accepted.
