"""A run's state (docs/proposals/dag-runner.md §3.2 "State", "Resume"; docs/SPEC.md §6.9): the folder
`.discipline/runs/<run>/` of the primary worktree (the first in `git worktree list --porcelain`), so every
worktree of the repository finds every run.

- `run.json`: the run's scope, target, branch, worktree, pid and settings (written whole, atomically).
- `events.jsonl`: append-only, one JSON object per line, each with `event` and `at` (seconds, passed in):
  `run-started`; `added` (nodes with their kind, inputs, resources and parents, the edges they gain into
  existing nodes, and the expansion that added them: one line per change, so a crash never leaves half
  an expansion); `linked` (edges between existing nodes); `started` (a node, with the snapshot its
  worktree started from); `heartbeat`; `finished` (state, result, reason, and the optional duration,
  tokens and cost, or the node whose result it reused; the expansion the node makes as it ends, in the
  same line); `node-stopped`; `run-stopped` (the reason and what
  a person does next).
- `prompts/<hash>.txt`: each agent node's prompt, by its SHA-256 (`prompt.prompt_hash`).

**Resume** (`replay`): the graph is rebuilt from the events alone. A node that started and has no
finished event is ready to run again, its `snapshot` kept so the caller can reset its worktree to it, as
`build prepare --resume` does. Recorded growth is applied without checking the expansion bounds again:
the log holds only growth the graph accepted when it happened, so a resume with other bounds, or none,
rebuilds the same graph; the bounds given to `replay` limit only the growth that comes after. A line that doesn't parse (a crash mid-write) is skipped, never an error,
and the next append starts on a line of its own.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import secrets
import subprocess
import tempfile
from pathlib import Path

from .graph import Graph, GraphError, Node
from .prompt import prompt_hash

RUNS = Path(".discipline") / "runs"
RUN_FILE = "run.json"
EVENTS = "events.jsonl"
PROMPTS = "prompts"


class RunError(RuntimeError):
    """A run that can't be found or made: not in a git repository, an unknown run id."""


def primary_worktree(cwd: Path | str) -> Path:
    """The primary worktree of the repository `cwd` is in: the first entry of `git worktree list
    --porcelain`, the same from every linked worktree."""
    r = subprocess.run(["git", "worktree", "list", "--porcelain"], cwd=cwd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RunError(f"not in a git repository: {cwd} ({r.stderr.strip()})")
    for line in r.stdout.splitlines():
        if line.startswith("worktree "):
            return Path(line[len("worktree "):])
    raise RunError(f"git listed no worktree for {cwd}")


def runs_dir(cwd: Path | str) -> Path:
    """`.discipline/runs/` of the primary worktree."""
    return primary_worktree(cwd) / RUNS


def new_run_id(now: float) -> str:
    """A run id that sorts by time: `YYYYMMDD-HHMMSS-<4 hex>`, the time `now` in UTC."""
    stamp = dt.datetime.fromtimestamp(now, dt.timezone.utc).strftime("%Y%m%d-%H%M%S")
    return f"{stamp}-{secrets.token_hex(2)}"


def _write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def read_events(path: Path) -> list[dict]:
    """The events of an `events.jsonl`: each line that parses as a JSON object with an `event`; a torn or
    broken line (a crash mid-write) is skipped. A missing file has none."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return []
    out = []
    for line in text.splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and isinstance(row.get("event"), str):
            out.append(row)
    return out


class Run:
    """One run's folder. Each change to its graph goes through here, so the graph is changed first (and
    refused there, recording nothing) and then recorded."""

    def __init__(self, folder: Path) -> None:
        self.folder = Path(folder)
        self.id = self.folder.name

    @property
    def events_file(self) -> Path:
        return self.folder / EVENTS

    # ---- the run -----------------------------------------------------------------------------------

    @classmethod
    def create(cls, cwd: Path | str, now: float, scope: object = None, target: str = "", branch: str = "",
               worktree: str = "", pid: int | None = None, settings: dict | None = None) -> Run:
        """A new run in the primary worktree's `.discipline/runs/`, with its `run.json` and a
        `run-started` event."""
        base = runs_dir(cwd)
        base.mkdir(parents=True, exist_ok=True)
        while True:
            run_id = new_run_id(now)
            try:
                (base / run_id).mkdir()
                break
            except FileExistsError:
                continue
        run = cls(base / run_id)
        info = {"id": run_id, "created": now, "scope": scope, "target": target, "branch": branch,
                "worktree": worktree, "pid": pid if pid is not None else os.getpid(), "settings": settings or {}}
        _write_atomic(run.folder / RUN_FILE, json.dumps(info, indent=2, sort_keys=True) + "\n")
        run.append({"event": "run-started", "at": now})
        return run

    @classmethod
    def open(cls, cwd: Path | str, run_id: str) -> Run:
        folder = runs_dir(cwd) / run_id
        if not run_id or "/" in run_id or run_id.startswith(".") or not (folder / RUN_FILE).is_file():
            raise RunError(f"no run {run_id}")
        return cls(folder)

    def info(self) -> dict:
        """`run.json`, {} when it is missing or broken."""
        try:
            value = json.loads((self.folder / RUN_FILE).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return value if isinstance(value, dict) else {}

    def update(self, **fields) -> dict:
        """`run.json` with `fields` changed (a new pid on resume), written whole."""
        info = {**self.info(), **fields}
        _write_atomic(self.folder / RUN_FILE, json.dumps(info, indent=2, sort_keys=True) + "\n")
        return info

    def append(self, event: dict) -> dict:
        """One event, as one line; after a torn last line it starts on a line of its own."""
        line = json.dumps(event, sort_keys=True, ensure_ascii=False)
        with open(self.events_file, "a+b") as fh:
            fh.seek(0, os.SEEK_END)
            lead = b""
            if fh.tell() > 0:
                fh.seek(-1, os.SEEK_END)
                if fh.read(1) != b"\n":
                    lead = b"\n"
            fh.write(lead + line.encode("utf-8") + b"\n")
            fh.flush()
        return event

    def events(self) -> list[dict]:
        return read_events(self.events_file)

    def last_event(self) -> dict | None:
        events = self.events()
        return events[-1] if events else None

    def stop(self, now: float, reason: str, next_step: str) -> dict:
        """The run stops: why, and what a person does next."""
        return self.append({"event": "run-stopped", "at": now, "reason": reason, "next": next_step})

    # ---- prompts -----------------------------------------------------------------------------------

    def save_prompt(self, text: str) -> str:
        """An agent node's prompt kept as `prompts/<hash>.txt`; the hash."""
        h = prompt_hash(text)
        path = self.folder / PROMPTS / f"{h}.txt"
        if not path.is_file():
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path.with_suffix(".tmp"), "wb") as fh:
                fh.write(text.encode("utf-8"))
            os.replace(path.with_suffix(".tmp"), path)
        return h

    def prompt(self, h: str) -> str | None:
        """The prompt kept under hash `h`, None when there is none."""
        if len(h) != 64 or any(c not in "0123456789abcdef" for c in h):
            return None
        path = self.folder / PROMPTS / f"{h}.txt"
        return path.read_text(encoding="utf-8") if path.is_file() else None

    # ---- the graph's changes, recorded ---------------------------------------------------------------

    def add(self, graph: Graph, node: Node, now: float, after: tuple[str, ...] | list[str] = ()) -> Node:
        """`Graph.add`, recorded."""
        return self.insert(graph, [node], [(p, node.id) for p in after], now)[0]

    def grow(self, graph: Graph, parent: str, kind: str, nodes: list[Node], now: float,
             edges: list[tuple[str, str]] | tuple = ()) -> list[Node]:
        """`Graph.grow`, recorded as one event."""
        return self.insert(graph, nodes, list(edges), now, growth=(parent, kind))

    def link(self, graph: Graph, before: str, after: str, now: float) -> None:
        """`Graph.link`, recorded."""
        self.link_all(graph, [(before, after)], now)

    def link_all(self, graph: Graph, edges: list[tuple[str, str]], now: float) -> None:
        """Edges between existing nodes (a task's `depends-on`, `graph.link_tasks`'s edges), recorded."""
        graph.insert([], edges)
        if edges:
            self.append({"event": "linked", "at": now, "edges": [list(e) for e in edges]})

    def insert(self, graph: Graph, nodes: list[Node], edges: list[tuple[str, str]], now: float,
               growth: tuple[str, str] | None = None) -> list[Node]:
        graph.insert(nodes, edges, growth=growth)
        event = {"event": "added", "at": now, **_added(nodes, edges)}
        if growth is not None:
            event["growth"] = {"parent": growth[0], "kind": growth[1]}
        self.append(event)
        return nodes

    def start(self, graph: Graph, node_id: str, now: float, snapshot: str = "") -> Node:
        node = graph.start(node_id, now, snapshot)
        self.append({"event": "started", "at": now, "node": node_id, "snapshot": snapshot})
        return node

    def heartbeat(self, graph: Graph, node_id: str, now: float) -> None:
        graph.heartbeat(node_id, now)
        self.append({"event": "heartbeat", "at": now, "node": node_id})

    def finish(self, graph: Graph, node_id: str, now: float, state: str = "done", result: object = None,
               reason: str = "", tokens: dict | int | None = None, cost: float | None = None,
               expansion: tuple[str, list[Node], list[tuple[str, str]]] | None = None) -> Node:
        """`Graph.finish`, recorded with its duration and, when known, its tokens and cost; with
        `expansion` (kind, nodes, edges), the growth it makes, in the same event."""
        node = graph.finish(node_id, now, state, result, reason, expansion)
        event = {"event": "finished", "at": now, "node": node_id, "state": state, "result": result}
        if expansion is not None:
            kind, nodes, edges = expansion
            event["growth"] = {"kind": kind, **_added(nodes, list(edges))}
        if reason:
            event["reason"] = reason
        if node.started_at is not None:
            event["duration"] = now - node.started_at
        if tokens is not None:
            event["tokens"] = tokens
        if cost is not None:
            event["cost"] = cost
        self.append(event)
        return node

    def stop_node(self, graph: Graph, node_id: str, now: float, reason: str = "") -> Node:
        node = graph.stop(node_id, now, reason)
        self.append({"event": "node-stopped", "at": now, "node": node_id, "reason": reason})
        return node

    def reuse(self, graph: Graph, node_id: str, now: float) -> Node | None:
        """A ready node whose kind and inputs hash to a done node's takes that node's result instead of
        running (recorded as started and finished, naming the node reused); None, changing nothing, when
        no done node matches."""
        source = graph.reusable(node_id)
        if source is None:
            return None
        graph.start(node_id, now)
        node = graph.finish(node_id, now, "done", source.result)
        self.append({"event": "started", "at": now, "node": node_id, "snapshot": ""})
        self.append({"event": "finished", "at": now, "node": node_id, "state": "done", "result": source.result,
                     "reused": source.id, "duration": 0})
        return node

    def resume(self, bounds: dict[str, int] | None = None) -> Graph:
        """The graph rebuilt from this run's events (`replay`)."""
        return replay(self.events(), bounds)


def _added(nodes: list[Node], edges: list[tuple[str, str]]) -> dict:
    """Nodes and edges as an event records them: each node with its parents, and the edges into nodes
    that were there before."""
    ids = {n.id for n in nodes}
    specs = [{**n.spec(), "parents": sorted(a for a, b in edges if b == n.id)} for n in nodes]
    return {"nodes": specs, "edges": [[a, b] for a, b in edges if b not in ids]}


def _from_added(e: dict) -> tuple[list[Node], list[tuple[str, str]]]:
    nodes = [Node.from_spec(d) for d in e.get("nodes") or []]
    edges = [(p, d["id"]) for d in e.get("nodes") or [] for p in d.get("parents") or []]
    return nodes, edges + [(a, b) for a, b in e.get("edges") or []]


def replay(events: list[dict], bounds: dict[str, int] | None = None) -> Graph:
    """The graph the events describe, with every node that started and didn't finish ready to run again
    (its `snapshot` kept). Events that don't apply (a node the log never added, a change the graph
    refuses) are skipped, as a torn line is: the log is a record, and a resume goes on from what holds.
    Recorded growth isn't checked against `bounds` again (it was accepted when it happened); `bounds`
    limit the growth after the resume."""
    graph = Graph(bounds)
    graph.check_bounds = False
    for e in events:
        kind = e.get("event")
        try:
            if kind == "added":
                nodes, edges = _from_added(e)
                growth = e.get("growth")
                graph.insert(nodes, edges, growth=(growth["parent"], growth["kind"]) if growth else None)
            elif kind == "linked":
                graph.insert([], [(a, b) for a, b in e.get("edges") or []])
            elif kind == "started":
                node = graph[e["node"]]
                if node.state in ("running", "stopped"):  # an attempt the run never finished
                    graph.restart(node.id)
                graph.start(node.id, e.get("at") or 0, e.get("snapshot") or "")
            elif kind == "heartbeat":
                graph.heartbeat(e["node"], e.get("at") or 0)
            elif kind == "finished":
                growth = e.get("growth")
                expansion = (growth["kind"], *_from_added(growth)) if growth else None
                graph.finish(e["node"], e.get("at") or 0, e.get("state") or "done", e.get("result"), e.get("reason") or "",
                             expansion)
            elif kind == "node-stopped":
                graph.stop(e["node"], e.get("at") or 0, e.get("reason") or "")
        except (GraphError, KeyError, TypeError, ValueError):
            continue
    graph.check_bounds = True
    for node in graph.in_state("running", "stopped"):
        graph.restart(node.id)
    return graph


def list_runs(cwd: Path | str) -> list[dict]:
    """Every run of the repository, oldest first: its id, its `run.json` ({} when missing or broken) and
    its last event (None when it has none)."""
    base = runs_dir(cwd)
    if not base.is_dir():
        return []
    out = []
    for folder in sorted(p for p in base.iterdir() if p.is_dir() and not p.name.startswith(".")):
        run = Run(folder)
        out.append({"id": run.id, "run": run.info(), "last": run.last_event()})
    return out
