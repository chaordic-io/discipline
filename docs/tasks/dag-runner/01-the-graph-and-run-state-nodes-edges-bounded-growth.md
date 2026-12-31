---
title: 'The graph and run state: nodes, edges, bounded growth, path locks, the scheduler, .discipline/runs/<run>/ with run.json and events.jsonl, resume and input-hash reuse'
proposal: docs/proposals/dag-runner.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/graph.py, plugins/discipline/src/discipline/runs.py, plugins/discipline/tests/test_graph.py, plugins/discipline/tests/test_runs.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: []               # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [6.8]                  # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_graph.py, plugins/discipline/tests/test_runs.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-31T00:54:45.712Z'
base: 88c0e841eeecdfe7634152997ee00a6d20dea7be
built: '2026-12-31T01:07:28.740Z'
built-tree: b4afd1b63fc2b72318f412f6e56f742839395cd6
units: [records]
blocked-by:
---

## Brief

Build step 1 of docs/proposals/dag-runner.md (§3.2 "The graph", "State", "Resume"; §5 "The graph"): the
engine's data model and scheduler, with no runner and no CLI command yet.

**`src/discipline/graph.py`:** a graph of typed nodes, kinds `command`, `agent`, `review`, `commit`,
`deliver`, `approval`. Each node has an id, its kind, inputs (a JSON-able mapping), its resources (path
locks: a task's owned paths, or the run's whole working tree for a batch step), an idle limit, a ceiling
and a retry policy (data only here; enforcement is task 02's), and a state: waiting, ready, running, done,
failed, blocked, stopped. Edges are dependencies (a node runs once all its predecessors are done); a
task's `depends-on` becomes edges between the task sub-graphs.
- **Growth:** a finished node may add nodes and edges (slicing adds tasks, verification adds the one
  repair, a review adds a fix and up to `maxDelta` delta passes, a failing commit gate adds the one batch
  repair). Every expansion is bounded: an expansion names its kind, and the graph refuses more than the
  bound per parent (the bounds are inputs, e.g. `repairs: 1`, `maxDelta: 2`). Adding a node or edge that
  would close a cycle raises an error; never a loop.
- **Scheduler:** given the graph and a concurrency per node kind, `ready()` returns the nodes that can
  start now: predecessors done, no resource overlap with a running node (paths overlap when equal or one
  is a folder of the other: reuse the overlap function `tasks.py` uses for `owns`, don't copy it), within
  the kind's concurrency. Pure functions over the graph: no processes, and time passed in rather than read,
  so it is testable.

**`src/discipline/runs.py`:** run state in `.discipline/runs/<run>/` of the primary worktree (the first
entry of `git worktree list --porcelain`), so every worktree finds every run:
- `run.json` (scope, target, branch, worktree, pid, settings) and `events.jsonl`, append-only, one JSON
  object per line: node added (kind, inputs, resources, parents), started (with the snapshot its worktree
  started from), heartbeat, finished (result, duration, tokens, cost, all optional), and run-level events
  (started; stopped with the reason and what a person does next). `prompts/<hash>.txt` keeps each agent
  node's prompt by its SHA-256 (`prompt.prompt_hash`). A run id is unique and sorts by time (for example
  `YYYYMMDD-HHMMSS-<4 hex>`).
- **Resume:** the graph is rebuilt from the events alone; a node that started and has no finished event
  is ready again (the caller resets its worktree to the recorded snapshot, as `build prepare --resume`
  does today); a node whose inputs hash (canonical JSON, SHA-256) to a finished node's reuses that result
  instead of running, as the gate cache does. A torn last line (a crash mid-write) is ignored, never an
  error.
- Listing runs: every run folder with its `run.json` and last event.

`.discipline/` is git-ignored in users' repositories by task 11; here only the tests' temporary
repositories write it.

All paths under `src/`, `tests/` and `skills/` are in `plugins/discipline/`. Standard library only, Python
3.10+, no third-party test libraries. Read the proposal's §3 in full before starting; the decision
docs/decisions/2026-12-31-runs-get-their-own-worktrees-in-phase-2-and-the-runner-needs.md and the boundary
in docs/SPEC.md §6.8 (discipline calls no model API and runs no tool loop) hold for every task of this
proposal. Spec: describe what this task builds in docs/SPEC.md §6.9 "The DAG runner" (create the section
after §6.8 if it is not there yet, one sub-heading per piece, marked as phase 2 in progress); task 12 makes
the section whole. The JS workflows stay the default: change nothing in `workflows/`.

Done: the tests below pass and the fast gate (`make lint` and the affected tests) is green.

## Tests

- `tests/test_graph.py` (acceptance): construction and edges; `depends-on` edges between task sub-graphs;
  growth within its bound and refused beyond it; a cycle refused with an error; the scheduler never starts
  a node before its predecessors, never two with overlapping resources (equal paths, a folder and a file in
  it), and keeps to the concurrency per kind. **Property tests** (seeded `random`, a few hundred graphs, the
  seed in the failure message): random graphs with random growth stay acyclic and finite, and a simulated
  execution (nodes finishing in random order, some failing) ends with every node done, failed, or blocked
  with a reason, with no moment at which two running nodes' resources overlap.
- `tests/test_runs.py` (acceptance), against real temporary git repositories (`tests/test_team.py`
  `Repo`): run state lands in the primary worktree's `.discipline/runs/` also when called from a linked
  worktree; events round-trip; **a crash at every event** (the log cut after each line in turn, and
  mid-line) resumes to a consistent graph that reruns only the unfinished nodes; input-hash reuse; listing
  runs.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->

- Growth bounds are counted along the chain of expansions, an expansion counting once; an expansion of a
  kind with no bound is refused (assumption; decision
  docs/decisions/2026-12-31-the-run-graph-bounds-growth-along-the-chain-of-expansions-an.md).
- A node may grow as it finishes, in the same `finished` event, so a crash never splits the two.
- A kind with no concurrency given runs one node at a time (assumption).
- The input hash covers the node's kind as well as its inputs; reuse is within one run (assumption).
- The whole working tree is the resource `**` (`graph.WHOLE_TREE`), which `tasks.overlaps` reads as
  overlapping every path.
- Any line of `events.jsonl` that doesn't parse, or doesn't apply to the graph rebuilt so far, is skipped.

- `plugins/discipline/src/discipline/graph.py` added to review unit records as `plugins/discipline/src/discipline/graph.py` (11 of 28 covered files in plugins/discipline/src/discipline/ are in records; by `discipline tasks built`)
- `plugins/discipline/src/discipline/runs.py` added to review unit records as `plugins/discipline/src/discipline/runs.py` (11 of 28 covered files in plugins/discipline/src/discipline/ are in records; by `discipline tasks built`)
- `plugins/discipline/tests/test_graph.py` added to review unit records as `plugins/discipline/tests/test_graph.py` (10 of 24 covered files in plugins/discipline/tests/ are in records; by `discipline tasks built`)
- `plugins/discipline/tests/test_runs.py` added to review unit records as `plugins/discipline/tests/test_runs.py` (10 of 24 covered files in plugins/discipline/tests/ are in records; by `discipline tasks built`)
