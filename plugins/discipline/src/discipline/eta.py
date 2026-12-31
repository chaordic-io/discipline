"""A run's ETA (docs/proposals/dag-runner.md §3.8 "ETA"; docs/SPEC.md §6.9 "Run status and the ETA"): a
range, the median to the 90th percentile, of how long the rest of a run takes.

Pure: the history, the graph, the times and the concurrency are passed in; nothing here reads a file, a
clock or a process.

- **Durations per node kind** come from earlier runs (`History`): an agent node's from the `kind: step`
  lines of the runs log, grouped by role, runner (the `runners` mapping of the step's `kind: run` line, the
  default runner for a line without one) and size (`size_of`: a task's changed lines, a unit's files, where
  the step's inputs carry them); any other node's from the `finished` events of earlier runs' event logs,
  by its kind and the stem of its id (`plan`, `commit`, `deliver`, ...). A group with fewer than
  `MIN_HISTORY` durations falls back to the coarser one (role and runner, then the role), and the estimate
  says the history is thin for that kind.
- **Over the critical path of the remaining graph at the run's concurrency** (`makespan`): the nodes that
  haven't finished, a running node with what is left of its estimate, scheduled as the runner schedules
  them (in the order they were added, within each kind's concurrency, no two with overlapping resources at
  once); with unlimited concurrency that is the critical path.
- **Nodes not added yet** (`EXPANSIONS`): a repair after a build, a fix after a review, delta passes after
  a fix, a batch repair after a batch, each weighted by how often it appeared before (`History.rate`): a
  parent's share lengthens the parent (`node`), a run's share is one more node after the rest (`run`).
- **Labels:** a lower bound while the run is early (before its first batch closes: the caller says) or
  while a node has no history at all (it counts as no time); `thin` names the kinds with fewer than
  `MIN_HISTORY` earlier durations (the proposal's convention).
"""
from __future__ import annotations

import statistics
from dataclasses import dataclass, field
from typing import Iterable

from . import review
from .graph import FINISHED, Graph
from .tasks import overlaps

MIN_HISTORY = review.TIMED_STEPS_MINIMUM  # fewer earlier durations of a kind, and its history is thin (5)
DEFAULT_RUNNER = "claude-code"            # the runner of a step line whose run names none (the JS workflows')
# Sizes: a task's changed lines and a unit's files, in buckets (upper bounds, inclusive), so a large task
# isn't estimated from small ones. A step or node whose inputs carry neither is unsized ("").
LINE_SIZES = ((100, "lines<=100"), (500, "lines<=500"))
FILE_SIZES = ((5, "files<=5"), (20, "files<=20"))
# Nodes a run adds as it goes, after a parent role: (parent role, the role added, scope, its bound). `node`:
# per parent node (a builder's one repair); `run`: once per run that has the parent (one fixer per review).
EXPANSIONS = (("builder", "repairer", "node", 1), ("fixer", "delta-reviewer", "node", 2),
              ("reviewer", "fixer", "run", 1), ("builder", "batch-repairer", "run", 1))


def median(values: Iterable[float]) -> float | None:
    values = list(values)
    return float(statistics.median(values)) if values else None


def p90(values: Iterable[float]) -> float | None:
    """The 90th percentile by nearest rank (`review.p90`, the one the ceilings and the `steps` signal use)."""
    top = review.p90(list(values))
    return None if top is None else float(top)


def _count(value) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int) and value >= 0:
        return value
    if isinstance(value, list):
        return len(value)
    return None


def _bucket(n: int, sizes: tuple[tuple[int, str], ...], name: str) -> str:
    for top, label in sizes:
        if n <= top:
            return label
    return f"{name}>{sizes[-1][0]}"


def size_of(inputs: object) -> str:
    """A step's or node's size from its inputs (or their `refs`): `lines` (a task's changed lines, a number)
    or `files` (a unit's files, a number or a list), in buckets; "" when it carries neither."""
    if not isinstance(inputs, dict):
        return ""
    refs = inputs.get("refs") if isinstance(inputs.get("refs"), dict) else inputs
    lines = refs.get("lines")
    if isinstance(lines, int) and not isinstance(lines, bool) and lines >= 0:
        return _bucket(lines, LINE_SIZES, "lines")
    files = _count(refs.get("files"))
    if files is not None:
        return _bucket(files, FILE_SIZES, "files")
    return ""


def stem(node_id: str) -> str:
    """A node id's stem: what comes before its first `:` (`plan:3` -> `plan`)."""
    return node_id.split(":", 1)[0]


@dataclass
class Guess:
    """A node kind's estimate: median and p90 seconds (None without history), how many durations it rests on,
    and whether that is thin."""
    median: float | None
    p90: float | None
    n: int
    thin: bool


@dataclass
class History:
    """Durations of earlier runs by group: (role, runner, size) for agent steps, (kind, stem) for the other
    nodes; and, for the expected nodes, how many steps of each role each earlier run had."""
    agents: dict[tuple[str, str, str], list[float]] = field(default_factory=dict)
    others: dict[tuple[str, str], list[float]] = field(default_factory=dict)
    roles_per_run: dict[str, dict[str, int]] = field(default_factory=dict)

    @classmethod
    def from_records(cls, rows: Iterable[dict], events: Iterable[Iterable[dict]] = ()) -> History:
        """From a runs log's lines (`kind: step` and the runs' own lines; gate lines ignored) and the event
        logs of earlier runs (each a list of events)."""
        rows = [r for r in rows if isinstance(r, dict)]
        mapping: dict[str, dict] = {}
        for r in rows:
            if r.get("kind") != review.STEP_KIND and isinstance(r.get("runners"), dict) and isinstance(r.get("run"), str):
                mapping[r["run"]] = r["runners"]
        h = cls()
        for r in rows:
            if r.get("kind") != review.STEP_KIND or not isinstance(r.get("role"), str):
                continue
            run_id = str(r.get("run") or "")
            per = h.roles_per_run.setdefault(run_id, {})
            per[r["role"]] = per.get(r["role"], 0) + 1
            seconds = review.step_seconds(r)
            if seconds is None:
                continue
            got = (mapping.get(run_id) or {}).get(r["role"])
            runner = got.get("runner") if isinstance(got, dict) and isinstance(got.get("runner"), str) else DEFAULT_RUNNER
            h.agents.setdefault((r["role"], runner, size_of(r.get("inputs"))), []).append(seconds)
        for log in events:
            kinds: dict[str, str] = {}
            for e in log:
                if not isinstance(e, dict):
                    continue
                if e.get("event") == "added":
                    for d in e.get("nodes") or []:
                        if isinstance(d, dict) and isinstance(d.get("id"), str):
                            kinds[d["id"]] = str(d.get("kind") or "")
                elif e.get("event") == "finished" and not e.get("reused") and isinstance(e.get("node"), str):
                    kind = kinds.get(e["node"], "")
                    seconds = review.measure(e.get("duration"))
                    if kind and kind != "agent" and seconds is not None and e.get("state") in ("done", "failed"):
                        h.others.setdefault((kind, stem(e["node"])), []).append(float(seconds))
        return h

    def agent(self, role: str, runner: str = DEFAULT_RUNNER, size: str = "") -> Guess:
        """The estimate of an agent node: from its role, runner and size where that group has `MIN_HISTORY`
        durations, else role and runner, else the role (thin when even that has fewer)."""
        groups = [[v for (r, rn, s), vs in self.agents.items() if r == role and rn == runner and s == size for v in vs],
                  [v for (r, rn, _), vs in self.agents.items() if r == role and rn == runner for v in vs],
                  [v for (r, _, _), vs in self.agents.items() if r == role for v in vs]]
        return _guess(groups)

    def other(self, kind: str, node_stem: str) -> Guess:
        """The estimate of a command, call, commit or delivery node: from its kind and stem, else its kind."""
        groups = [list(self.others.get((kind, node_stem), [])),
                  [v for (k, _), vs in self.others.items() if k == kind for v in vs]]
        return _guess(groups)

    def rate(self, parent: str, child: str, scope: str, bound: int) -> float:
        """How often `child` followed `parent` before: per parent step (`node`, at most `bound`), or the share of
        runs with the parent that had the child (`run`). 0 with no run that had the parent."""
        with_parent = [r for r in self.roles_per_run.values() if r.get(parent)]
        if not with_parent:
            return 0.0
        if scope == "run":
            return sum(1 for r in with_parent if r.get(child)) / len(with_parent)
        parents = sum(r[parent] for r in with_parent)
        children = sum(r.get(child, 0) for r in with_parent)
        return min(float(bound), children / parents)


def _guess(groups: list[list[float]]) -> Guess:
    for values in groups:
        if len(values) >= MIN_HISTORY:
            return Guess(median(values), p90(values), len(values), False)
    values = next((g for g in reversed(groups) if g), [])
    return Guess(median(values), p90(values), len(values), True)


@dataclass
class Item:
    """A node to schedule: its id, kind, resources, low and high seconds (what is left, for a running one),
    the ids it runs after, and whether it is running already."""
    id: str
    kind: str
    resources: tuple[str, ...]
    low: float
    high: float
    after: tuple[str, ...] = ()
    running: bool = False


def makespan(items: list[Item], concurrency: dict[str, int] | None, high: bool = False) -> float:
    """How long `items` take, scheduled as the runner schedules: the running ones from the start, then in the
    order given once their predecessors (among `items`) are done, within each kind's concurrency (1 for a
    kind not given; 0 or less: no limit) and never two with overlapping resources at once. `high` uses the
    high seconds."""
    limits = concurrency or {}
    known = {i.id for i in items}
    left = {i.id: {a for a in i.after if a in known} for i in items}
    by_id = {i.id: i for i in items}
    clock, running, done = 0.0, {}, set()  # running: id -> the time it ends

    def length(i: Item) -> float:
        return max(0.0, i.high if high else i.low)

    def fits(i: Item) -> bool:
        cap = limits.get(i.kind, 1)
        if cap > 0 and sum(1 for r in running if by_id[r].kind == i.kind) >= cap:
            return False
        return not any(overlaps(list(i.resources), list(by_id[r].resources)) for r in running)

    for i in items:
        if i.running:
            running[i.id] = length(i)
    while len(done) < len(items):
        for i in items:
            if i.id not in running and i.id not in done and not (left[i.id] - done) and fits(i):
                running[i.id] = clock + length(i)
        if not running:  # can't happen with an acyclic graph; never loop
            return clock + sum(length(i) for i in items if i.id not in done)
        clock = min(running.values())
        for node_id in [n for n, t in running.items() if t <= clock]:
            del running[node_id]
            done.add(node_id)
    return clock


@dataclass
class Estimate:
    """The ETA: `low` (median) to `high` (p90) seconds from now; `lower_bound` and why; the kinds whose
    history is `thin`; the nodes with no history (`unestimated`, counted as no time); the expected nodes not
    added yet."""
    low: float
    high: float
    lower_bound: bool
    why: list[str]
    thin: list[str]
    unestimated: list[str]
    expected: list[dict]

    def as_dict(self) -> dict:
        return {"low": round(self.low, 1), "high": round(self.high, 1), "lowerBound": self.lower_bound,
                "why": list(self.why), "thin": list(self.thin), "unestimated": list(self.unestimated),
                "expected": list(self.expected)}


def _role(node) -> str:
    inputs = node.inputs if isinstance(node.inputs, dict) else {}
    return str(inputs.get("role") or "")


def _lengths(guess: Guess) -> tuple[float, float]:
    return guess.median or 0.0, guess.p90 or guess.median or 0.0


def estimate(graph: Graph, history: History, now: float, concurrency: dict[str, int] | None = None,
             runners: dict[str, str] | None = None, early: bool = False, running: Iterable[str] = (),
             started: dict[str, float] | None = None) -> Estimate:
    """The rest of the run behind `graph` from `now`: the nodes that haven't finished (`running`: the ids
    running now, `started`: when each started), each from its kind's history (`runners`: role -> runner),
    plus the nodes the run is expected to add (`EXPANSIONS`), at `concurrency`. `early`: the run's first
    batch hasn't closed, so more work will come than the graph knows (a lower bound)."""
    runners = runners or {}
    started = started or {}
    running = set(running)
    thin: dict[str, None] = {}
    unestimated: list[str] = []
    items: list[Item] = []
    roles: dict[str, str] = {}
    have_role: dict[str, int] = {}
    for n in graph.nodes.values():
        role = _role(n) if n.kind == "agent" else ""
        if role:
            have_role[role] = have_role.get(role, 0) + 1
        if n.state in FINISHED and n.id not in running:
            continue
        if role:
            guess, label = history.agent(role, runners.get(role, DEFAULT_RUNNER), size_of(n.inputs)), role
        else:
            guess, label = history.other(n.kind, stem(n.id)), f"{n.kind} {stem(n.id)}"
        if guess.thin:
            thin[label] = None
        if guess.median is None:
            unestimated.append(n.id)
        low, high = _lengths(guess)
        for parent, child, scope, bound in EXPANSIONS:
            if scope == "node" and parent == role:
                rate = history.rate(parent, child, scope, bound)
                c_low, c_high = _lengths(history.agent(child, runners.get(child, DEFAULT_RUNNER)))
                low, high = low + rate * c_low, high + rate * c_high
        if n.id in running:
            spent = max(0.0, now - started.get(n.id, now))
            low, high = max(0.0, low - spent), max(0.0, high - spent)
        roles[n.id] = role
        items.append(Item(n.id, n.kind, tuple(n.resources), low, high, tuple(sorted(graph.preds.get(n.id, ()))),
                          n.id in running))
    expected: list[dict] = []
    for parent, child, scope, bound in EXPANSIONS:
        rate = history.rate(parent, child, scope, bound)
        if rate <= 0:
            continue
        if scope == "node":
            pending = sum(1 for r in roles.values() if r == parent)
            if pending:
                expected.append({"role": child, "after": parent, "weight": round(rate * pending, 3)})
        elif have_role.get(parent) and not have_role.get(child):
            c_low, c_high = _lengths(history.agent(child, runners.get(child, DEFAULT_RUNNER)))
            expected.append({"role": child, "after": parent, "weight": round(rate, 3)})
            items.append(Item(f"expected:{child}", "agent", (), rate * c_low, rate * c_high, tuple(i.id for i in items)))
    low, high = makespan(items, concurrency), makespan(items, concurrency, high=True)
    why = []
    if early:
        why.append("the run's first batch hasn't closed: more work will come")
    if unestimated:
        why.append(f"{len(unestimated)} node{'s' if len(unestimated) != 1 else ''} with no history counted as no time")
    return Estimate(low, max(low, high), bool(why), why, list(thin), unestimated, expected)


def say(e: Estimate | dict | None) -> str:
    """The ETA in a line: `12–25 min`, with its labels."""
    if e is None:
        return "–"
    d = e.as_dict() if isinstance(e, Estimate) else e
    low, high = duration(d["low"]), duration(d["high"])
    text = low if low == high else f"{low}–{high}"
    labels = []
    if d.get("lowerBound"):
        labels.append("lower bound")
    if d.get("thin"):
        labels.append(f"history thin for {', '.join(d['thin'])}")
    return f"{text} ({'; '.join(labels)})" if labels else text


def duration(seconds: float | None) -> str:
    """Seconds as `45 s` (under two minutes), `12 min`, `2 h 05 min`."""
    if seconds is None:
        return "–"
    s = max(0, int(round(seconds)))
    if s < 120:
        return f"{s} s"
    minutes = round(s / 60)
    if minutes < 60:
        return f"{minutes} min"
    h, m = divmod(minutes, 60)
    return f"{h} h {m:02d} min"
