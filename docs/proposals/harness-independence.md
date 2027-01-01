---
title: Harness independence - a DAG runner in the CLI, any agent CLI as a runner, evidence and cost at every step
status: building             # proposal | accepted | building | built | dropped
date: 2026-12-28
accepted-by: [maintainer]    # who accepted it (names or roles); set by `discipline proposals accept`
accepted: 2026-12-28         # the date it was accepted
area: [build, review]
decisions: [docs/decisions/2026-12-28-discipline-orchestrates-any-agent-cli-and-builds-no-harness.md] # the docs/decisions/ files this proposal led to
---

> Points marked *(convention)* are settled here without asking. The
> questions in §Q are the user's call. Statements about laws, standards or third-party behaviour cite a
> source; those marked **(verify)** must be checked against the primary source before the step that
> implements them. The spec and `docs/decisions/` are updated in the build steps, not here, except
> SPEC §0, which the maintainer changed while this was written (§Purpose fit).

## Request

The maintainer (2026-12-28): discipline depends on Claude Code, and coming work must also run with
Copilot and/or Codex. They want accepted proposals to start build and verification automatically, with
verification possibly done by a different tool or model than the build; review lenses fully
configurable; recurring kinds of issue turned into learnings that adapt the loop; and evidence collected
at every step. Their reading: the method should live outside the harness, not depend on one or be ported
to each. In the discussion that followed they set the direction: harness agnostic without building a
harness of our own, a DAG runner rather than a step runner, main never broken. Their answers to the
questions raised are in §Q-a.

## Summary

- **The boundary:** discipline calls no model API and runs no agent's tool loop. It decides what runs
  when and checks the results; Claude Code, Codex, Copilot or Pi run each agent step through their own
  command line (SPEC §0, changed 2026-12-28).
- **A DAG runner in the CLI** (`discipline run build|review`) replaces the control flow of
  `workflows/build-loop.js` and `review-loop.js`. The graph grows while it runs (slicing adds tasks, a
  review adds fixes); repairs and delta passes are bounded expansions, so it never has cycles. Its state
  is in the repository, so a run resumes after a crash and any session can attach to it.
- **Runners:** each agent step is "role, brief, output schema, directory" given to an adapter around a
  harness's headless mode. Roles map to runners and models in the project's settings; the default uses
  one runner for all roles, and verification by another model is one line of configuration.
- **Interactive sessions are clients:** any harness starts a run with `discipline run build --detach`,
  watches it with `discipline run status`, and answers its questions where they are today (assumptions,
  stops). The run outlives the session.
- **Pipelines as files from day one:** the build and review pipelines are generated JSON
  (`init` writes the defaults; `upgrade` writes what a project uses today), composed from a fixed set
  of node types. The fixed rules (the gate before every commit, read-only roles, only accepted proposals
  built) are the runner's, not the file's.
- **Worktrees for everything that runs at once, branches for what is shared:** every node that writes
  gets a worktree, a run gets its own worktree and branch, and the run delivers to its target by merge
  (default), rebase (every rebased commit gated) or squash (the default for a proposal's branch).
- **Visibility:** an event log per run; `discipline run status [--watch]` with the graph's state, the
  last activity of running steps, stalls, and an ETA range from earlier runs over the critical path.
- **Evidence and cost at every step:** each node records its role, runner, model, prompt hash, inputs,
  result, duration, tokens and cost where the harness reports them, under API billing or a subscription
  (shown as API-equivalent).
- **A retro that runs itself and earns autonomy:** triggered by the size of the work since the last one,
  which each retro sets for the next; escaped defects, recurring findings and loop time as signals; a
  shift-left ladder (gate check, then brief or principle, then checklist); per kind of change, `suggest`
  or `auto` set by an operator, with every approval and revocation recorded.
- **Order:** this proposal builds phase 1 (the groundwork that works with today's loops, 5 steps);
  phases 2-8 (§7) each get a proposal of their own, built in that order. The Claude Code workflows are
  deprecated once the runner matches them on a benchmark, and removed in a later release.

## Assumptions

- A harness's headless mode can take a prompt, run in a given directory, and return a final answer we
  can parse as JSON. Whether each one also enforces an output schema, restricts tools or reports tokens
  is checked per adapter (§2), and an adapter declares what it can do. *(convention)*
- Subscription use is allowed only where the provider's terms permit it (the maintainer: "where T&C
  permit it, such as for personal use"); discipline records which billing a step ran under and never
  decides it. (§2, **(verify)** per provider)
- All agents run inside a sandbox that lives outside the process (rig here); within it, trust is what
  the sandbox permits, and the post-hoc checks stay as the second line. (§Q-a 4)

## Purpose fit

SPEC §0, success: "agents work unattended for days on accepted proposals without drift"; "every change
is reviewed and leaves evidence". Today both hold only inside Claude Code, and evidence stops at the
loop's records: what each agent step was given and cost is not kept.

This touches a non-goal: "hosting or orchestrating agents outside Claude Code". The maintainer changed it
on 2026-12-28 (decision 2026-12-28-discipline-orchestrates-any-agent-cli-and-builds-no-harness): the
non-goal is now building an agent harness. Orchestrating harnesses through their command lines is in
scope; calling a model API or running an agent's tool loop is not.

## 1. Current state

- **Already harness-neutral:** the CLI (`plugins/discipline/src/discipline/`, about 11,000 lines,
  standard library only) and the records it keeps: decisions, proposals, tasks, assumptions, work files,
  and the append-only state in `.claude/review/`. The method's guides are served outside Claude Code
  by `discipline doc <name>` (`src/discipline/doc.py:12`).
- **Tied to Claude Code by name only:** the `.claude/` paths (`review.py:111`, `build.py:129`),
  `CLAUDE_PROJECT_DIR` (`review.py:107`), `CLAUDE.md` (`init.py:36`), the usage snapshot from the Claude
  Code status line (`review.py:958`, `cmd_quota` at `review.py:983`).
- **Tied to Claude Code in substance:**
  - the control flow and every prompt of both loops, in `workflows/build-loop.js` (747 lines) and
    `workflows/review-loop.js` (761 lines), which run on Claude Code's workflow runtime (`agent`,
    `pipeline`, `workflow`, `phase`) with Claude agent types;
  - the hooks (`hooks/readonly_guard.py`, `hooks/session_hooks.py`): the read-only reviewer, the
    builder's confinement, session resume;
  - the packaging of the skills and agent definitions (21 files), whose text is neutral.
- **Second line of defence, already built:** `discipline review touched` (nothing changed during the
  read-only phases), `discipline build integrate` (a worktree's work refused when the repository changed
  outside the records and other tasks' paths), `discipline tasks built --strict` (changes outside the
  task's paths refused).
- **Worktrees:** used only for parallel tasks (`build prepare --worktree`, `build.concurrency` > 1); a
  batch builds in place, in the checkout people work in.
- **Lenses:** the profile's rules for the built-in lenses are code (`lenses.py:256` `decide`); a
  project adds its own (`customLenses`), changes the checklists (overlays) and turns lenses on or off
  (`overrides`).
- **Retro:** run by hand (`/discipline:retro`); it proposes changes for a person to accept; rework is
  measured by blame (`signals.py:707`). Nothing records escaped defects, loop time as a trend, or
  autonomy.
- **Evidence:** the review history, `runs.jsonl` (loop and gate runs), the `Verified:` trailer. Agent
  steps leave no record of what they were given, which runner and model ran them, or what they cost.

## 2. Requirements and sources

- **Headless modes (verify each before its adapter is built):**
  - Claude Code: `claude -p` with `--output-format json`, which reports the result and, as far as we
    know, usage and cost (https://code.claude.com/docs/en/cli-reference) **(verify)**.
  - Codex: `codex exec`, its sandbox modes and its event output (https://developers.openai.com/codex/cli)
    **(verify)**.
  - GitHub Copilot CLI: its non-interactive mode and model selection
    (https://docs.github.com/en/copilot/how-tos/use-copilot-agents/use-copilot-cli) **(verify)**.
  - Pi (the `pi` coding agent): its print and JSON or RPC modes, its providers and models, and whether
    it asks for permissions at all (as far as we know it has no permission prompts, which suits a
    sandbox that sets the limits) (https://github.com/badlogic/pi-mono) **(verify)**.
  - Antigravity (Google's `agy` CLI; added by the maintainer 2026-12-30): `agy -p` with
    `--output-format json|stream-json`, `--json-schema` (the answer in `structured_output`), `--model`,
    `--conversation <id>` to continue a session; JSON with `status`, `response`, `conversation_id`,
    `usage` (tokens, no cost); modes `default|accept-edits|auto|plan` and
    `--dangerously-skip-permissions`; a tool it can't get approval for headless is skipped with a stderr
    notice and exit 0, so the adapter must read stderr; `plan` is a prompt prefix, not a read-only
    mode; reads `AGENTS.md` and `GEMINI.md`, and its own `.agents/` folder (rules, skills, agents,
    hooks); signs in with a cached Google account or `GEMINI_API_KEY` with `modelProvider: gemini`
    (https://antigravity.google/docs/cli/headless/, https://antigravity.google/docs/cli/modes/,
    https://antigravity.google/docs/rules/) **(verify)**; terms on automated use **(verify)**.
- **Instruction files:** `AGENTS.md` is read by Codex and by Copilot's coding agent; Claude Code reads
  `CLAUDE.md`, which can import another file with `@AGENTS.md` (https://agents.md,
  https://code.claude.com/docs/en/memory) **(verify)**.
- **git:** a branch can be checked out in only one worktree at a time (`git worktree` documentation,
  https://git-scm.com/docs/git-worktree); `git rebase` reports old and new commit IDs to the
  `post-rewrite` hook (https://git-scm.com/docs/githooks#_post_rewrite); `git bisect --first-parent`
  follows only the first parent of merges (https://git-scm.com/docs/git-bisect).
- **Merge queues:** GitHub's merge queue gates each merge on the result of merging it after those ahead
  of it (https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/configuring-pull-request-merges/managing-a-merge-queue)
  **(verify)**.
- **Subscription terms:** each provider's terms on automated use of a subscription **(verify)** before
  its adapter offers subscription billing.

## 3. Design

### 3.1 The boundary

discipline orchestrates and verifies; harnesses act. A harness is the agent's loop with its tools,
context and permissions: discipline never implements one, never calls a model API, and never depends
on one harness's runtime for its control flow. What it owns: the graph, the records, the checks, the
prompts, and the evidence.

### 3.2 The DAG runner

- `discipline run build|review [--detach] [--proposal P ...] [--max N] [--budget …]`, and `discipline run
  status|stop|resume [RUN]`. One run at a time per worktree; several runs per repository, each in its own
  worktree, started detached and followed with `run status`.
- **Several runs at once,** coordinated through the repository, not through each other:
  - *claims:* a run claims a task when it starts it, and the units it reviews (as `review plan` claims
    units today), under git's common directory, so every worktree sees them; another run's plan skips
    claimed tasks and units, and the path locks of §3.2 hold across runs. A claim names its run and
    lapses when that run's process is gone, so a crashed run frees its work *(convention)*;
  - *scope:* `--proposal` limits a run to some proposals; without it, runs share the ready queue and
    the claims decide who takes what;
  - *delivery* is one run at a time (§3.6), each merged and gated on the result of the one before;
  - *limits shared by all runs:* the usage and cost budgets count every run, and `run.maxParallel`
    bounds the agents running at once across runs, so two runs don't double the load on the machine
    or the quota *(convention: a default of `build.concurrency` × 2)*.
- **Nodes:** `command` (a `discipline` command or the gate), `agent` (a role, a brief, a schema),
  `review`, `commit`, `approval` (waits for a person), `retro`. Each node has inputs, outputs, a time
  limit and a retry policy.
- **Edges:** data and dependency; task `depends-on` becomes edges between task sub-graphs.
- **Growth:** a node may add nodes: slicing adds a task's sub-graph; a review adds a fix node and a delta
  review; a failing gate adds the repair. Every expansion has a bound (one repair, `maxDelta` delta
  passes), so the graph is always acyclic and finite.
- **Locks:** owned paths, and the working tree of a batch, are resources; nodes whose paths overlap never
  run at once. Concurrency is a setting per node kind.
- **State in the repository:** the graph and its events under `.discipline/runs/<run>/` (git-ignored,
  local) and the records that outlive the run where they are today (runs log, history, ledger, tasks).
  A crashed run resumes from its events; a node whose inputs hash to a finished node's is not run again
  *(convention: as the gate cache does)*.
- **Stops** are today's: a failing gate after its repair, an incomplete review, the usage or cost
  budget, a question that blocks. A stopped run says why and what a person does next.

### 3.3 Runners, roles and models

- **The adapter contract:** `run(role, prompt, schema, cwd, model, limits) → {result, usage, events}`.
  An adapter wraps one harness's headless mode, parses its final answer against the schema (one retry
  with the parse error), streams its output into the run's events, and declares its capabilities:
  read-only mode, tool restriction, schema enforcement, token and cost reporting.
- **Roles:** builder, slicer, repairer, reviewer, skeptic, second verifier, fixer, delta reviewer,
  retro. A role the runner can't meet (a reviewer on a runner with no read-only mode, where the project
  requires one) is refused at plan time, not discovered mid-run.
- **Mapping:** `runners` in the project's settings, per role: runner, model, effort. The default is one
  runner and its default model for every role (§Q-a 6: no change of model for its own sake); verifying
  with another model or tool is one line.
- **Prompts are the CLI's:** `discipline prompt <role> …` builds the prompt every runner gets, from the
  same parts the workflows use today (briefs, review context, checklists from before the change,
  overlays), so there is one prompt per role whatever runs it (E2, E10).

- **When a step is finished** is decided by the checks after it, never by the agent's word or the
  process's exit code: a headless agent that stops at a question exits as if it had finished.
  - *The contract leaves no room to ask:* the prompt says no one is there to answer; a question the
    spec doesn't settle is built on the recommendation and reported as an assumption, and only a
    blocking one (the usual very high bar) is returned under `blocking`, which makes the node `blocked`,
    recorded for people, while the run goes on with the rest.
  - *The adapter classifies every ending:* a schema-valid result; a limit (turns, time); an error; or
    an ending with no valid result, often a question in prose. For the last it continues the same
    session where the harness can resume one **(verify)**, once or twice, with "no one can answer:
    build your recommendation and report it as an assumption", or with the parse error; then the node
    fails as a flake. It never starts the step over silently.
  - *The repository decides done:* a builder's node is finished only when `tasks built --strict`
    passes; a reviewer's only when every pending lens has its coverage, nothing it had to read is
    skipped and `review touched` is clean (today's partial-review rule). A step that stopped early
    leaves a failed or partial node, never a false "done".
  - *Liveness is time since the last sign of life, not a deadline:* a node is stalled when nothing has
    happened for its idle limit: no output from the runner and no activity in its process tree (a
    silent tool call, such as a four-minute gate run, is activity). A stalled node is ended and counts
    as a failure. A ceiling, a multiple of the node kind's 90th-percentile duration from earlier runs,
    catches an agent that stays busy without converging (re-running failing tests forever); the run's
    budget bounds the whole. *(convention: idle limit and multiple are settings with defaults)*
  - *Counted:* nudges, limits and flakes per runner and model go into the evidence, so the retro and
    the benchmark show which runner stops early, and how often.
  - *Permissions:* a headless agent refused a tool it needs also stops early. Every agent runs with
    full permissions in its harness (the harness's bypass mode **(verify per harness)**), and the
    sandbox sets the limits. The exceptions are stated per role: read-only roles also use the
    harness's read-only mode where it has one, on top of their pinned worktree and `review touched`.
    *(Superseded 2026-12-30, §Q-a 11: discipline doesn't declare or require a sandbox.)* The runner
    gave full permissions only inside a sandbox the project declares; without one it refused to start. What the sandbox must withhold is
    the project's to set and document in `ENVIRONMENT.md`: credentials that push or publish (pushing
    stays with whoever `commits.push` names), secrets beyond the model's own key, and network egress
    the work doesn't need.
  - *Bypass is not complete:* harnesses keep some prompts even in their bypass mode (the maintainer
    has seen Claude Code ask before its first workflow run and before certain deletions under
    `--dangerously-skip-permissions`). Headless, such a prompt can't be answered and the agent stops
    or works around it. So:
    - agents don't do what the runner can: orchestration (no workflow or sub-agent tools inside a
      step: the graph is the runner's), git operations, worktree and branch removal and other
      deletions outside the work are command nodes the runner runs itself, where only the sandbox
      applies;
    - each adapter pre-approves what its roles need through the harness's own settings, on top of the
      bypass mode **(verify per harness)**;
    - a permission refusal is an ending of its own: the adapter reads it from the runner's output
      where the harness reports it **(verify)**, fails the node with the tool and input named (no
      nudge: repeating it won't help), and the retro counts refusals by role and runner;
    - `discipline run doctor` probes each runner headless, in a throwaway worktree, with the actions
      its roles need, and lists what it refuses before a real run meets it.

### 3.4 Interactive sessions

- Any harness starts and follows a run through the CLI: `discipline run build --detach`, then `discipline
  run status`. The skills become thin: `/discipline:build-loop` runs those two commands.
- The run outlives the session; a new session, another tool or CI attaches with `discipline run status`.
- Questions reach people where they do today: the assumption checklists and the run's stops.
- `AGENTS.md` is the shared instruction file (§3.11); a harness needs only to run shell commands and read
  it.
- The Claude Code hooks stay as a Claude Code extra: a faster first stop, never what the method relies
  on.

### 3.5 Enforcement

Agents run inside a sandbox outside their process (rig here); trust is what it permits. The checks that
don't depend on a harness become the first line everywhere: a worktree per writing node, `integrate`,
`tasks built --strict`, `review touched`, and read-only nodes on a worktree pinned to the tree they
judge. An adapter uses its harness's own read-only or sandbox mode where it has one.

### 3.6 Worktrees, branches and delivery

- **Three levels:**

  | Level | Where | Holds |
  |---|---|---|
  | the target | the person's branch, or `main` | gated commits only |
  | the run | its own worktree and run branch from the target | gated batch commits only |
  | a node | a worktree and task branch; read-only nodes on a pinned tree | work in progress; crash checkpoints as tree snapshots under `refs/discipline/…`, never commits |

- **Main is never broken:** every commit on the target's first-parent line passed the full gate on
  exactly its tree. A failing batch is repaired on the run branch or left there.
- **Delivery,** `delivery: {target, unit: run | proposal, via: merge | pr, integrate: merge | rebase |
  squash, queue: local | merge-queue}`:
  - **merge** (default when a run delivers): fast-forward when the target hasn't moved, else a merge
    commit gated on its own; the run's commits keep their IDs;
  - **rebase:** every rebased commit is gated on its new tree before the target moves (cached where a
    code tree repeats), the time shown in the report; the run records the map from old to new IDs so
    the ledger trees, task `base` fields and evidence resolve; rebasing without gating each commit is
    refused;
  - **squash** (default when a proposal's branch delivers, as `commits.granularity: proposal` does
    today): one gated commit carrying every `Task:` and `Proposal:` trailer, the tasks' trees kept
    pinned so each task's diff can be recovered.
  - Concurrent runs deliver one at a time (a local lock, or the merge queue), each gated on the result.
- **Commits are command nodes, as today** (`discipline build commit`; builders have never committed):
  - *when:* the commit node depends on every task of the batch verified (`tasks built --strict`), the
    review of their units complete, and each task that needs a person approved; the batch closes by
    `build.batch` as today. The node itself runs the full gate and refuses on any of these, so its
    place in the graph is a plan, not the guarantee;
  - *the message:* the subject and trailers come from the records, as today (the task's title, or the
    batch's tasks; `Task:`, `Proposal:`, `Approved-by:`, `Verified:`). New: a body saying what changed
    and why, from the builder's reported summary and the review's outcome (findings fixed, assumptions
    built), checked by the command (length, no trailer lines of its own) before it is used, so an agent
    writes the prose and never the trailers;
  - *then:* delivery to the target and pushing are nodes of their own, by `delivery` and
    `commits.push`.
- **Detect, then ask:** whether work that is green but unfinished may reach the target decides `unit`
  and `via`. Bootstrap and `upgrade` detect it from CI (a deploy on every push to the target: each
  commit ships; a release on `v*` tags: it doesn't), show what they found and why, ask "Does every
  commit on <target> reach users?" when they can't tell, and default to the safe side (`unit:
  proposal`, `via: pr`) without an answer. For this repository: tag releases, so `unit: run`, `via:
  merge`, agents commit, the maintainer pushes.
- **Projects pay for worktrees in setup:** `worktreeSetup`, a command run in each new worktree
  (dependencies, environments), with the project's caches shared *(convention)*; the gate cache moves to
  git's common directory, so a pass counts in every worktree.

### 3.7 Pipelines as configuration

- `.discipline/pipelines/build.json` and `review.json`: nodes from the fixed set (§3.2), their order,
  dependencies, roles, concurrency and bounds. JSON, keeping the standard library rule (E11).
- **Generated:** `init` writes the defaults; `upgrade` writes what the project runs today, from
  `project.json` (gate, affected gate, smoke, batch, concurrency, commits, delivery). The file shows
  exactly what runs.
- **Following the plugin's improvements:** the file is a full copy; `discipline pipelines diff
  --default` shows how it differs from the current default, and `/discipline:upgrade` offers each
  change (§Q-a 8).
- `discipline check` validates the files: known node types, no cycles, every role mapped, and nothing
  that removes a fixed rule (a commit not preceded by the full gate, a writing role marked read-only,
  building an unaccepted proposal).

### 3.8 Progress and ETA

- **Events:** every run appends to `.discipline/runs/<run>/events.jsonl`: node added, started,
  heartbeat (the last activity from the runner's output), finished with result, duration and cost.
  The same events are the evidence of §3.9.
- **`discipline run status` without a run** lists every run of the repository (running, stopped,
  finished today): its scope, progress, ETA, cost so far and why it stopped; with a run, its graph.
- **`discipline run status [RUN] [--watch] [--json]`:** the graph's nodes as done, running, waiting,
  blocked or stopped, elapsed times, the last activity of running steps, and stalls (a step silent past
  its expected time).
- **ETA:** a duration range (median to 90th percentile) per node kind from earlier runs, by role,
  runner and size (a task's changed lines, a unit's files); the critical path through the remaining
  graph at the configured concurrency; nodes not yet added (fixes after a review, a repair) estimated
  from how often they appeared before. Early in a run it is wide and labelled a lower bound; with too
  little history it says so, as `retro` signals do.
- **Elsewhere:** the status feeds `discipline report`, a status line where a harness has one, and a
  notification when a run stops for a person.

### 3.9 Evidence and cost

- Each agent node records: run, node, role, runner, model, prompt hash (the prompt kept under the run),
  input refs (the tree, the task, the findings), the result, duration, tokens and cost where the
  runner reports them, and billing (`api`, `subscription`, `unknown`). Under a subscription the cost is
  shown as API-equivalent and labelled so; a runner that reports nothing records "cost unknown".
- What outlives the run goes to `runs.jsonl` (one line per node: role, runner, model, seconds, tokens,
  cost, outcome), so `retro` and `report` show the cost per step, per task, per fixed finding and per
  run.
- `--budget` stops a run before a limit in agent steps, minutes or money, as the usage guard does today.

### 3.10 Lenses fully configurable

The built-in lenses' rules move from `lenses.py` `decide` into data (a lens registry: name, checklist,
when the profile turns it on, second opinion), which a project can extend or override. The built-in
registry ships with the plugin; `discipline lenses show` explains each lens's state as today.

### 3.11 Names and paths

`AGENTS.md` becomes the instruction file `init` writes, with a `CLAUDE.md` that imports it; `.claude/review/`
and `.claude/build/` move to `.discipline/`. `/discipline:upgrade` moves the files with a migration note
(E13); for one release the CLI reads the old paths when the new ones are missing and `discipline check`
warns.

### 3.12 Retro: triggers, signals, autonomy

- **When it runs:** as the last node of a run when the work since the last retro passes a size (changed
  lines or tasks). Each retro sets the next threshold from how much of its data was thin (signals with
  status `little` or `none`) and how many of its recent changes were accepted. Below the threshold no
  retro runs, and the run logs that it skipped one.
- **New signals:**
  - **escaped defects:** a fix whose blame points at lines committed as reviewed, and a finding in code
    the same lens passed before. Fixes are recognised by a `Fixes: <commit | task>` trailer that the
    build loop and the working skill write, and by fix tasks;
  - **loop time:** each node kind's duration as a trend, and the run's total against a time budget.
- **The shift-left ladder:** for a recurring kind of finding or an escaped defect, the retro proposes
  the cheapest rung that would stop it: a gate check (deterministic), then the builder's brief or a
  principle of the project's own (`ENGINEERING.md`, E14 on), then a checklist overlay. A lesson that
  would hold in any project is flagged for the plugin's maintainer, never written into the plugin by a
  project's retro.
- **Optimising time as well as correctness:** the retro proposes speed-ups (the affected gate, batch
  size and concurrency, a lens that never finds anything, a slow unit split, caching), each with the
  time saved and what it risks; one that checks less must show from the escaped-defect signal that it
  lets nothing more through.
- **Autonomy, earned and set by an operator:** per kind of change (overlays and checklists, settings,
  gate checks, principles, pipelines) a level, `suggest` (waits for a person) or `auto` (applied until
  revoked). Every change is a record: proposed, approved (by whom, when), applied automatically, revoked
  (by whom, when, why). `discipline retro revoke <kind> --by <person> --reason …` drops that kind back to
  `suggest` and lists the changes already made, which one command undoes. After N accepted changes of a
  kind with none reverted, the retro suggests promoting it; a person decides. `auto` may add checks and
  tune speed settings; removing or loosening a check (a lens, a gate step, a checklist item) always waits
  for a person, and the fixed rules are never in reach.

### 3.13 Starting automatically

An acceptance is a committed record, so it is the trigger. `discipline run build --watch-acceptances`
(local, detached) starts a run when a new acceptance is committed; a CI job on the acceptance commit
runs the same command. Local and detached is the default (§Q-a 2); the standing permission and its
bounds stay as they are.

### 3.14 Deprecating the Claude Code workflows

Once the runner matches them on the benchmark (§5), `/discipline:build-loop` and `/discipline:review-loop`
start `discipline run`, and the JS workflows are deprecated with a migration note; a later release
removes them.

## 4. Options considered

- **Porting the method to each harness:** three copies of the control flow drifting apart (E2).
  Turned down.
- **Building our own harness** (calling model APIs, running the tool loop): turned down by the
  maintainer; harnesses do that better and keep improving.
- **A step runner rather than a DAG:** can't express task dependencies, parallel nodes or growth while
  running without special cases. Turned down.
- **Keeping Claude Code as the orchestrator, delegating steps to other CLIs from its agents:** a quick
  route to cross-model verification, but still needs Claude Code to run. Turned down as the end state.
- **Allowing broken commits on the target for release-train projects:** turned down; branches and tree
  snapshots give the same room without breaking bisect or hotfixes (§Q-a 4).
- **Extending the default pipeline with overrides instead of a full copy:** gets improvements without
  migration but hides what runs. Turned down for the copy plus `pipelines diff`.
- **Asking every project whether main is production:** replaced by detect, then ask, then the safe
  default.
- **A retro that changes the method unattended from the start:** turned down; autonomy is earned per
  kind of change and never reaches the checks' removal.

## 5. Tests and verification

- **Runner:** graph construction, growth and bounds, locks, resume from events, and the fixed rules,
  with fake runners (scripted results) against real temporary git repositories (`tests/test_team.py`
  `Repo`); property tests over random graphs: acyclic, every node finished or explained.
- **Adapters:** recorded real outputs of each harness (results, malformed JSON, timeouts, usage
  reports) replayed in tests (E5, E10); a slower suite runs each harness live, outside the gate.
- **Delivery:** merge, rebase and squash against real repositories with a target that moved, including
  a semantic conflict the gate catches and the old-to-new ID map after a rebase.
- **ETA:** estimates over seeded histories, and its behaviour with too little data.
- **Benchmark (phase 3):** replay of this repository's finished proposals from the commit each task
  started from, through the JS workflows and the runner, several runs each: gate passed, acceptance
  tests, diff size, findings raised, fixed and refuted, cost and time; "roughly the same" means within
  the spread between runs of the same loop. Reviews also on seeded defects: fixed findings from the
  history with the code as it was before the fix (shared with docs/proposals/evals.md's harvest).
- README, SPEC, CHANGELOG and skill claims pinned to the code, as today.

## 6. Build steps

Phase 1: the groundwork that works with today's loops and is needed by every later phase.

| # | Step | Estimate |
|---|---|---|
| 1 | `discipline prompt <role>`: the prompts of both workflows built by the CLI, the workflows calling it; tests that pin each role's prompt parts | 1.5 h |
| 2 | Evidence per agent step: the workflows record role, model, prompt hash, inputs, result and duration per step in `runs.jsonl`; `retro` and `report` show cost and time per step (the baseline the benchmark and the ETA need) | 1 h |
| 3 | The lens registry: the built-in lenses' rules as data, extendable by the project; `lenses show` unchanged | 1 h |
| 4 | The `Fixes:` trailer and the escaped-defect signal in `retro` and `report` | 1 h |
| 5 | Docs: SPEC §6 (the boundary, evidence, lens registry, escaped defects), README, CHANGELOG with migration, the follow-up proposals of §7 listed in STATUS | 30 min |

## 7. Phases after this proposal

Each gets a proposal of its own, built in this order, citing this one for its direction.

| Phase | What | Depends on |
|---|---|---|
| 2 | The DAG runner, pipeline files, `run status` with ETA, the Claude Code adapter (parity with the workflows); a worktree and branch per run, claims, delivery by merge (docs/proposals/dag-runner.md) | 1 |
| 3 | The benchmark of the workflows against the runner; then the workflows deprecated | 2 |
| 4 | The Copilot and Pi adapters, roles mapped to runners, cost and billing per step | 2 |
| 5 | Worktrees for every node, delivery by rebase and squash, pull requests and merge queues, detect then ask (run worktrees and merge moved to phase 2) | 2 |
| 6 | `AGENTS.md` and `.discipline/`, with the migration | 2 |
| 7 | The retro's triggers and self-sizing, loop-time signals, the shift-left ladder, autonomy levels | 1, 2 |
| 8 | Starting on acceptance (local watcher, CI job); later, removing the workflows | 3, 5 |
| 9 | The Codex and Antigravity adapters (after 0.9.0, which is released once phase 8 is done) | 4 |

## Q. Questions for the user

1. **How to build this.** Options: (a) accept this proposal as the direction and build phase 1 from it;
   each later phase gets its own proposal *(recommended: phases 2-8 each need design detail and
   questions of their own)*, (b) one proposal holding every phase's build steps.
2. **Phase order.** Options: (a) as in §7 *(recommended: the runner and the benchmark first, so every
   later phase builds on code that has shown it matches today's loops)*, (b) the Codex, Copilot or Pi
   adapter earlier (phase 4 straight after 2), if the work that needs them is close.

3. **Full permissions outside a declared sandbox.** Options: (a) the runner refuses to start agents
   with full permissions unless the project declares a sandbox *(recommended: a bypass mode on a bare
   machine gives agents everything the user has)*, (b) it warns and runs, (c) it falls back to each
   harness's own permission prompts, which stop headless agents early.

## Q-a. Answers

The maintainer, 2026-12-28, in the conversation this proposal came from:

1. **The goal shifts:** harness agnostic, without building a harness. The non-goal's wording confirmed:
   "building an agent harness: discipline calls no model API and runs no agent's tool loop; it
   orchestrates harnesses through their command lines." A DAG runner, not a step runner.
2. **Where runs happen:** any of local, CI or a dedicated runner; local and detached is the default, as
   today. Total and per-step costs collected where possible, under API billing and subscriptions where
   the terms permit.
3. **The Claude Code workflows:** deprecated, then removed in a later release, after a benchmark of the
   old and new flows shows outcomes and quality roughly the same.
4. **Trust:** all agents run sandboxed inside rig, outside the process; trust is what the sandbox
   permits. Main is never broken. Worktrees for parallel building and verification, branches for what is
   shared (§3.6, as recommended).
5. **Retro:** runs automatically after large builds, or builds that add up to large, and sets its own
   size and frequency; escaped defects and recurring findings, shifted left into principles where they
   fit; loop time optimised with correctness. Autonomy earned and configurable by operators: "suggest
   and human approves" or "suggest and implement automatically, until told otherwise", with both the
   approvals and the "told otherwise" recorded. `auto` never weakens a check; a revoke lists the changes
   made rather than undoing them (as recommended).
6. **Cross-model verification:** a default and configurable; "no need to change models just because".
7. **Names:** move from `CLAUDE.md` and `.claude/`.
8. **Pipelines:** configurable for build and verification from day one, the sensible defaults generated
   (or, for migrating projects, what they use so far). A full copy with `pipelines diff` (as
   recommended).
9. **Delivery:** agents commit automatically under a branching strategy; merge, rebase and squash all
   allowed, merge the default for runs and squash for proposal branches; whether unfinished work may
   reach the target is detected from CI, then asked, then the safe default.
10. **§Q 1-3:** recommendations accepted: phase 1 is built from this proposal and each later phase gets
    a proposal of its own; the phases in the order of §7; the runner refuses full permissions without a
    declared sandbox. Pi joins the harnesses to support, with Codex and Copilot in phase 4.
11. **2026-12-30:** Antigravity (`agy`) joins the harnesses of phase 4. Answering phase 2's questions
    (docs/proposals/dag-runner.md §Q-a), the maintainer moved a worktree and branch per run, claims and
    delivery by merge into phase 2, and reversed §Q 3: discipline is not sandbox aware, agents run with
    their harness's full permissions wherever it runs (decision
    2026-12-31-runs-get-their-own-worktrees-in-phase-2-and-the-runner-needs). §3.3 "Permissions" and
    §3.6 are read with that change.
- Accepted by maintainer, 2026-12-28.
12. **2027-01-01:** the maintainer narrowed phase 4 to Copilot (a licence is there) and Pi (independent of
    the AI provider); Codex and Antigravity move to a new phase 9. 0.9.0 is released once phase 8 is done.
    (docs/decisions/2027-01-01-phase-4-is-copilot-and-pi-codex-and-antigravity-move-to-phas.md)

## Built

Phase 1 (§6, build steps 1-5), built 2026-12-28 and 2026-12-29; what it adds up to is docs/SPEC.md §6.8.
The loops still run only on Claude Code; phases 2-8 (§7) are each a proposal of their own, not written yet.

- **Step 1, `discipline prompt <role>`** (docs/tasks/harness-independence/01-the-prompt-command-both-workflows-prompts-built-by.md;
  SPEC §6.6): every role's prompt (builder, reviewer, fixer and the rest) in both workflows built by the
  CLI, the role agents pointed at it; the bookkeeping steps run their commands as before (SPEC §6.6);
  the text compared with the former templates on 98 prompts, all identical. Decision
  docs/decisions/2026-12-28-the-loops-agents-get-their-prompts-from-discipline-prompt.md.
- **Step 2, evidence per agent step** (docs/tasks/harness-independence/02-evidence-per-agent-step-in-runs-jsonl-cost-and-tim.md;
  SPEC §6.1): a `kind: step` line per agent in `runs.jsonl` (role, label, model, prompt hash, inputs,
  result, time, tokens, cost, billing); `cost.steps` in `discipline retro` and the report. Claude Code's
  workflow runtime reports no usage and gives the script no clock, so time, tokens and cost are logged as
  unknown until the runner of phase 2. Decision
  docs/decisions/2026-12-28-agent-steps-get-their-own-lines-in-the-runs-log.md.
- **Step 3, the lens registry** (docs/tasks/harness-independence/03-the-lens-registry-the-built-in-lenses-rules-as-dat.md;
  SPEC §6.7): the built-in rules as data (`lenses.json`), `customLenses` with `when`, `overrides.rules`;
  `discipline lenses show` unchanged. Decision
  docs/decisions/2026-12-28-the-lens-rules-are-a-small-json-rule-language-in-a-registry.md.
- **Step 4, `Fixes:` and escaped defects** (docs/tasks/harness-independence/04-the-fixes-trailer-and-the-escaped-defect-signal-in.md;
  SPEC §6.1): the trailer read by `trace`, written by `build commit` for fix tasks, and the `escaped`
  signal in `retro` and `report`. Decision
  docs/decisions/2026-12-29-escaped-defects-are-read-from-blame-and-the-review-trees-nev.md.
- **Step 5, the docs** (docs/tasks/harness-independence/05-docs-for-harness-independence-phase-1.md): SPEC
  §6.8 (the boundary and phase 1), the README (which harness runs the loops, the trailer, the registry,
  per-step figures), the `CHANGELOG.md` "Unreleased" section with its migration, the retro guide's cost
  row, and the roadmap item in `.agents/STATUS.md` with phases 2-8 as next.
- The assumptions built on are in docs/assumptions/harness-independence.md (a1-a19).
