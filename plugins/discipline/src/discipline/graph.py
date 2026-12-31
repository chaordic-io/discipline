"""The DAG runner's graph (docs/proposals/dag-runner.md §3.2, docs/SPEC.md §6.9): typed nodes, the edges
between them, growth with a bound on every expansion, path locks, and the scheduler that says which nodes
can start now.

Pure data and pure functions: no processes, no clock (every time is passed in), no files. The run's event
log (`runs.py`) records each change made here and rebuilds the graph from it.

- **Nodes** have an id, a kind (`KINDS`), inputs (a JSON-able mapping), resources (path locks: a task's
  owned paths, or `WHOLE_TREE` for a step over the run's whole working tree), an idle limit, a ceiling and
  a retry policy (data only: the runner enforces them), an optional task, and a state (`STATES`).
- **Edges** are dependencies: a node becomes ready once all its predecessors are done; it is blocked,
  with the reason, once one of them failed or is blocked. A task's `depends-on` becomes edges between the
  task sub-graphs (`link_tasks`).
- **Growth:** a finished node (done or failed) may add nodes and edges, as an expansion of a named kind
  (`repair`, `delta`, ...). Every expansion kind has a bound, given when the graph is made; an unknown
  kind is refused, and so is an expansion past its bound. The bound counts the parent's own expansions
  of that kind and those of the kind along the chain of expansions that added the parent, so a repair
  can't add a repair of its own: the graph stays finite. An edge that would close a cycle is refused.
  Every change is checked whole before any of it is made: a refused change leaves the graph as it was.
- **The scheduler** (`Graph.ready`): the ready nodes that can start now, in the order they were added:
  no resource overlapping a running node's (or another chosen one's; `tasks.overlaps`, as for `owns`),
  within the concurrency of its kind.
"""

from __future__ import annotations

import hashlib
import heapq
import json
from dataclasses import dataclass, field
from typing import Iterable

from .tasks import overlaps

KINDS = ("command", "agent", "review", "commit", "deliver", "approval")
STATES = ("waiting", "ready", "running", "done", "failed", "blocked", "stopped")
FINISHED = ("done", "failed", "blocked")
# A resource that overlaps every path (`tasks.overlaps` reads a path with an empty prefix as the whole
# tree): a step over the run's whole working tree, a batch's commit.
WHOLE_TREE = "**"
# A kind with no concurrency given runs one node at a time.
DEFAULT_CONCURRENCY = 1


class GraphError(ValueError):
    """A change the graph refuses: an unknown kind, a duplicate or unknown node, a cycle, an expansion
    past its bound, a state change out of order. The graph is left as it was."""


def inputs_hash(kind: str, inputs: dict) -> str:
    """The SHA-256 of a node's kind and inputs as canonical JSON (sorted keys, no spaces, UTF-8): two nodes
    with equal hashes would do the same work, so one's result serves the other (`Graph.reusable`)."""
    text = json.dumps({"kind": kind, "inputs": inputs}, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass
class Node:
    """One step of a run. `state`, the times, `result`, `reason`, `snapshot` and `attempts` are the
    graph's to change; the rest is what the node was added with."""

    id: str
    kind: str
    inputs: dict = field(default_factory=dict)
    resources: tuple[str, ...] = ()
    idle_limit: float | None = None
    ceiling: float | None = None
    retry: dict = field(default_factory=dict)
    task: str = ""
    state: str = "waiting"
    reason: str = ""
    result: object = None
    snapshot: str = ""
    attempts: int = 0
    started_at: float | None = None
    finished_at: float | None = None
    last_activity: float | None = None
    grown_by: tuple[str, str] | None = None  # (parent, expansion kind) when an expansion added it

    def __post_init__(self) -> None:
        self.resources = tuple(self.resources)

    @property
    def hash(self) -> str:
        return inputs_hash(self.kind, self.inputs)

    def spec(self) -> dict:
        """What the node was added with, as JSON (the event log's form; `from_spec` reads it back)."""
        d = {"id": self.id, "kind": self.kind, "inputs": self.inputs, "resources": list(self.resources)}
        for key, value in (("idle", self.idle_limit), ("ceiling", self.ceiling)):
            if value is not None:
                d[key] = value
        if self.retry:
            d["retry"] = self.retry
        if self.task:
            d["task"] = self.task
        return d

    @classmethod
    def from_spec(cls, d: dict) -> Node:
        return cls(id=d["id"], kind=d["kind"], inputs=d.get("inputs") or {}, resources=tuple(d.get("resources") or ()),
                   idle_limit=d.get("idle"), ceiling=d.get("ceiling"), retry=d.get("retry") or {},
                   task=d.get("task") or "")


class Graph:
    """Nodes in the order they were added, their edges, and the bounds of each expansion kind."""

    def __init__(self, bounds: dict[str, int] | None = None) -> None:
        self.bounds: dict[str, int] = dict(bounds or {})
        self.nodes: dict[str, Node] = {}
        self.preds: dict[str, set[str]] = {}
        self.succs: dict[str, set[str]] = {}
        self.expansions: dict[tuple[str, str], int] = {}  # (parent, kind) -> expansions it made
        self.check_bounds = True  # off only while a log of growth the graph already accepted is replayed

    # ---- reading ----------------------------------------------------------------------------------

    def __contains__(self, node_id: str) -> bool:
        return node_id in self.nodes

    def __getitem__(self, node_id: str) -> Node:
        return self.nodes[node_id]

    def edges(self) -> list[tuple[str, str]]:
        return sorted((a, b) for a, bs in self.succs.items() for b in bs)

    def in_state(self, *states: str) -> list[Node]:
        return [n for n in self.nodes.values() if n.state in states]

    def order(self) -> list[str]:
        """The node ids in an order where every node comes after its predecessors (Kahn's algorithm)."""
        return _topological(list(self.nodes), self.preds, self.succs)

    def finished(self) -> bool:
        """Whether nothing is left to run: every node done, failed or blocked (a stopped node is left to
        run, after a resume)."""
        return all(n.state in FINISHED for n in self.nodes.values())

    def reusable(self, node_id: str) -> Node | None:
        """A done node, other than `node_id`, whose kind and inputs hash to the same as this one's: its
        result serves this node instead of a run, as the gate cache does. None when there is none."""
        h = self.nodes[node_id].hash
        return next((n for n in self.nodes.values() if n.id != node_id and n.state == "done" and n.hash == h), None)

    def chain(self, node_id: str) -> list[tuple[str, str]]:
        """The expansions that led to a node, nearest first: (parent, kind) of it, of its parent, ..."""
        out: list[tuple[str, str]] = []
        node = self.nodes.get(node_id)
        while node is not None and node.grown_by is not None:
            out.append(node.grown_by)
            node = self.nodes.get(node.grown_by[0])
        return out

    def ready(self, concurrency: dict[str, int] | None = None) -> list[Node]:
        """The nodes that can start now, in the order they were added: ready (every predecessor done), no
        resource overlapping that of a running node or of a node chosen before it, and within its kind's
        concurrency (`DEFAULT_CONCURRENCY` for a kind not given). Changes nothing."""
        limits = concurrency or {}
        running = self.in_state("running")
        count: dict[str, int] = {}
        held: list[tuple[str, ...]] = [n.resources for n in running]
        for n in running:
            count[n.kind] = count.get(n.kind, 0) + 1
        chosen: list[Node] = []
        for n in self.in_state("ready"):
            if count.get(n.kind, 0) >= limits.get(n.kind, DEFAULT_CONCURRENCY):
                continue
            if any(overlaps(list(n.resources), list(r)) for r in held):
                continue
            chosen.append(n)
            held.append(n.resources)
            count[n.kind] = count.get(n.kind, 0) + 1
        return chosen

    # ---- changing ---------------------------------------------------------------------------------

    def add(self, node: Node, after: Iterable[str] = ()) -> Node:
        """Add one node that runs after the nodes `after`."""
        self.insert([node], [(p, node.id) for p in after])
        return node

    def grow(self, parent: str, kind: str, nodes: list[Node], edges: Iterable[tuple[str, str]] = ()) -> list[Node]:
        """An expansion of kind `kind` by the finished node `parent`: `nodes` added, with `edges` (pairs of
        ids, new or existing; an existing node may only gain predecessors while it hasn't started).
        Refused past the kind's bound (see the module's text) or for a kind with no bound."""
        self.insert(nodes, list(edges), growth=(parent, kind))
        return nodes

    def link(self, before: str, after: str) -> None:
        """An edge between two existing nodes: `after` runs once `before` is done."""
        self.insert([], [(before, after)])

    def insert(self, nodes: list[Node], edges: list[tuple[str, str]], growth: tuple[str, str] | None = None) -> None:
        """Add `nodes` and `edges` at once, as an expansion `growth` (parent, kind) when given; checked
        whole first, so a refused change changes nothing."""
        new = {}
        for n in nodes:
            if n.kind not in KINDS:
                raise GraphError(f"node {n.id}: unknown kind {n.kind!r} (one of {', '.join(KINDS)})")
            if n.id in self.nodes or n.id in new:
                raise GraphError(f"node {n.id} is already in the graph")
            new[n.id] = n
        if growth is not None:
            self._check_growth(growth, bool(nodes))
        edges = [(a, b) for a, b in edges if b not in self.preds or a not in self.preds[b]]  # an edge twice is one
        for a, b in edges:
            for end in (a, b):
                if end not in self.nodes and end not in new:
                    raise GraphError(f"edge {a} -> {b}: no node {end}")
            if a == b:
                raise GraphError(f"edge {a} -> {b} would close a cycle")
            if b in self.nodes and self.nodes[b].state not in ("waiting", "ready", "blocked"):
                raise GraphError(f"edge {a} -> {b}: {b} has already started ({self.nodes[b].state})")
        ids = list(self.nodes) + list(new)
        preds = {k: set(self.preds.get(k, ())) for k in ids}
        succs = {k: set(self.succs.get(k, ())) for k in ids}
        for a, b in edges:
            preds[b].add(a)
            succs[a].add(b)
        if len(_topological(ids, preds, succs)) < len(ids):
            closing = next(f"{a} -> {b}" for a, b in edges if _reaches(succs, b, a))
            raise GraphError(f"edge {closing} would close a cycle")
        for n in new.values():
            n.state, n.grown_by = "waiting", growth
            self.nodes[n.id] = n
        self.preds, self.succs = preds, succs
        if growth is not None:
            self.expansions[growth] = self.expansions.get(growth, 0) + 1
        self._settle()

    def _check_growth(self, growth: tuple[str, str], adds: bool) -> None:
        parent, kind = growth
        if parent not in self.nodes:
            raise GraphError(f"expansion {kind} by {parent}: no node {parent}")
        if self.nodes[parent].state not in ("done", "failed"):
            raise GraphError(f"expansion {kind} by {parent}: {parent} hasn't finished ({self.nodes[parent].state})")
        if not adds:
            raise GraphError(f"expansion {kind} by {parent} adds no node")
        if not self.check_bounds:
            return
        if kind not in self.bounds:
            raise GraphError(f"expansion {kind} by {parent}: no bound for {kind} (bounded: {', '.join(sorted(self.bounds)) or 'none'})")
        used = self.expansions.get(growth, 0) + sum(1 for _, k in self.chain(parent) if k == kind)
        if used >= self.bounds[kind]:
            raise GraphError(f"expansion {kind} by {parent}: past its bound of {self.bounds[kind]}")

    def start(self, node_id: str, now: float, snapshot: str = "") -> Node:
        """A ready node starts at `now`, from the worktree snapshot `snapshot` (what a resume resets to)."""
        n = self._get(node_id)
        if n.state != "ready":
            raise GraphError(f"node {node_id} can't start: it is {n.state}")
        n.state, n.started_at, n.last_activity, n.snapshot = "running", now, now, snapshot
        n.finished_at, n.result, n.reason = None, None, ""
        n.attempts += 1
        return n

    def heartbeat(self, node_id: str, now: float) -> None:
        """A sign of life from a running node (for the runner's idle limit)."""
        n = self._get(node_id)
        if n.state == "running":
            n.last_activity = now

    def finish(self, node_id: str, now: float, state: str = "done", result: object = None, reason: str = "",
               expansion: tuple[str, list[Node], list[tuple[str, str]]] | None = None) -> Node:
        """A running node ends at `now`: done, failed, or blocked (with the reason); with `expansion` (kind,
        nodes, edges) it grows in the same change (`grow`), so a crash never records the one without the
        other. A refused expansion leaves the node running."""
        n = self._get(node_id)
        if n.state != "running":
            raise GraphError(f"node {node_id} can't finish: it is {n.state}")
        if state not in FINISHED:
            raise GraphError(f"node {node_id}: a node finishes as one of {', '.join(FINISHED)}, not {state!r}")
        n.state, n.finished_at, n.result, n.reason = state, now, result, reason
        if expansion is not None:
            kind, nodes, edges = expansion
            try:
                self.insert(nodes, list(edges), growth=(node_id, kind))
            except GraphError:
                n.state, n.finished_at, n.result, n.reason = "running", None, None, ""
                self._settle()
                raise
            return n
        self._settle()
        return n

    def stop(self, node_id: str, now: float, reason: str = "") -> Node:
        """A running node ended by a stop of its run (`run stop`): stopped, not finished, so a resume runs
        it again (`restart`)."""
        n = self._get(node_id)
        if n.state != "running":
            raise GraphError(f"node {node_id} can't stop: it is {n.state}")
        n.state, n.finished_at, n.reason = "stopped", now, reason
        return n

    def restart(self, node_id: str) -> Node:
        """A running or stopped node whose run ended before it did (a crash, a stop) is ready to run again;
        its `snapshot` stays, for the caller to reset its worktree to."""
        n = self._get(node_id)
        if n.state not in ("running", "stopped"):
            raise GraphError(f"node {node_id} can't restart: it is {n.state}")
        n.state, n.started_at, n.finished_at, n.last_activity, n.reason = "waiting", None, None, None, ""
        self._settle()
        return n

    def _get(self, node_id: str) -> Node:
        if node_id not in self.nodes:
            raise GraphError(f"no node {node_id}")
        return self.nodes[node_id]

    def _settle(self) -> None:
        """Each waiting, ready or blocked node's state from its predecessors': blocked (with the reason)
        when one failed or is blocked, ready when all are done, waiting otherwise. In order, so a block
        reaches every node after it."""
        for node_id in self.order():
            n = self.nodes[node_id]
            if n.state not in ("waiting", "ready", "blocked"):
                continue
            ps = [self.nodes[p] for p in sorted(self.preds[node_id])]
            bad = next((p for p in ps if p.state in ("failed", "blocked")), None)
            if bad is not None:
                n.state, n.reason = "blocked", f"after {bad.id}, which " + ("failed" if bad.state == "failed" else "is blocked")
            elif all(p.state == "done" for p in ps):
                n.state, n.reason = "ready", ""
            else:
                n.state, n.reason = "waiting", ""


def link_tasks(graph: Graph, depends_on: dict[str, list[str]]) -> list[tuple[str, str]]:
    """`task_edges` added to the graph; the edges."""
    edges = task_edges(graph, depends_on)
    graph.insert([], edges)
    return edges


def task_edges(graph: Graph, depends_on: dict[str, list[str]]) -> list[tuple[str, str]]:
    """A task's `depends-on` as edges between task sub-graphs (the nodes with that `task`): from every
    last node of each dependency's sub-graph (no successor in it) to every first node of the task's (no
    predecessor in it). A dependency with no nodes in the graph (done before the run) adds nothing.
    Changes nothing."""
    of: dict[str, list[str]] = {}
    for n in graph.nodes.values():
        if n.task:
            of.setdefault(n.task, []).append(n.id)
    edges: list[tuple[str, str]] = []
    for task, deps in depends_on.items():
        firsts = [i for i in of.get(task, []) if not graph.preds[i] & set(of[task])]
        for dep in deps:
            lasts = [i for i in of.get(dep, []) if not graph.succs[i] & set(of[dep])]
            edges.extend((a, b) for a in lasts for b in firsts)
    return edges


def _topological(ids: list[str], preds: dict[str, set[str]], succs: dict[str, set[str]]) -> list[str]:
    """`ids` in dependency order, stable to the order given; shorter than `ids` when there is a cycle."""
    left = {i: len(preds.get(i, ())) for i in ids}
    position = {i: k for k, i in enumerate(ids)}
    todo = [(position[i], i) for i in ids if left[i] == 0]
    heapq.heapify(todo)
    out: list[str] = []
    while todo:
        _, i = heapq.heappop(todo)
        out.append(i)
        for s in succs.get(i, ()):
            left[s] -= 1
            if left[s] == 0:
                heapq.heappush(todo, (position[s], s))
    return out


def _reaches(succs: dict[str, set[str]], start: str, goal: str) -> bool:
    seen, todo = {start}, [start]
    while todo:
        i = todo.pop()
        if i == goal:
            return True
        for s in succs.get(i, ()):
            if s not in seen:
                seen.add(s)
                todo.append(s)
    return False
