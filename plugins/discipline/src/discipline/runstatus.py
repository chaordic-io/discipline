"""What a person sees of runs: `discipline run status [RUN] [--watch] [--json]` (docs/proposals/dag-runner.md
§3.1, §3.8; docs/SPEC.md §6.9 "Run status and the ETA"), and the rows `discipline report` shows.

Read-only: it reads the runs' folders (`runs.py`), the runs log, for a stall the process table and, for one
run's pull or merge request, the forge (`forge.view`); it never writes or signals anything.

- **Every run** (no RUN): the running and stopped ones and those that finished in the last day, each with
  its scope, progress (nodes done of those known), ETA (`eta.py`), cost so far, and why it stopped.
- **One run:** its nodes as done, running, waiting, failed, blocked or stopped; elapsed time; the last
  activity of running nodes; stalls (`runners.Liveness`'s rule: past its idle limit with no event and no
  CPU time gained by the run's processes between two samples); cost so far; a waiting delivery's "deliver
  with `discipline run deliver <run>`" (unless the target has the run's branch since); a stopped run's
  reason and what a person does next; the gates of each delivery by rebase (`gates`: each commit's seconds,
  `gateSeconds` their sum), from the deliver nodes' results and run.json's `delivery` (a `run deliver` by
  hand); the pull or merge request of a run delivering by `delivery.via: pr` (run.json's `request`), its state
  read from the forge (`gh pr view`, `glab mr view`: `forge.view`) when one run is shown, as recorded when every
  run is listed.
- **A run's state:** `finished` (its last event `run-stopped` with `done`), `stopped` (a `run-stopped`
  that is resumable, or a process gone without one: a crash), `running` (its process alive).
- **`--watch`** redraws when an events file changes (polled: standard library only); one run's watch ends
  once the run isn't running. **`--json`** prints `shape`-versioned JSON (one object per draw with
  `--watch`).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable, Iterable, TextIO

from . import eta, forge, run as runmod, runners, runs, worktrees
from .graph import Graph

SHAPE = 1                # the version of the --json shape; a change that drops or renames a key raises it
DAY = 86400.0            # a finished run is listed for a day after it ended
POLL = 0.5               # seconds between two looks at the events files under --watch
SAMPLE_GAP = 1.0         # seconds between the two CPU samples that tell a quiet node from a stalled one
NODE_STATES = ("done", "running", "waiting", "failed", "blocked", "stopped")
CRASHED = "its process ended without stopping it (a crash, a kill or a restart of the machine)"


# ---- reading one run -----------------------------------------------------------------------------------


def _number(value) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _tokens(value) -> int | None:
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    if isinstance(value, dict):
        parts = [v for k, v in value.items() if k in ("input", "output") and isinstance(v, int) and not isinstance(v, bool)]
        return sum(parts) if parts else None
    return None


def lifecycle(events: list[dict]) -> dict[str, dict]:
    """Each node's last lifecycle event (`started`, `finished` or `stopped`), when it last started, its last
    activity (a start or a heartbeat), and its cost and tokens summed over its finished attempts."""
    out: dict[str, dict] = {}
    for e in events:
        node = e.get("node")
        if not isinstance(node, str):
            continue
        at = _number(e.get("at"))
        row = out.setdefault(node, {"last": "", "started": None, "activity": None, "finished": None, "cost": None, "tokens": None})
        kind = e.get("event")
        if kind == "started":
            row.update(last="started", started=at, activity=at, finished=None)
        elif kind == "heartbeat":
            row["activity"] = at
        elif kind == "finished":
            row.update(last="finished", finished=at)
            cost, tokens = _number(e.get("cost")), _tokens(e.get("tokens"))
            if cost is not None:
                row["cost"] = (row["cost"] or 0.0) + cost
            if tokens is not None:
                row["tokens"] = (row["tokens"] or 0) + tokens
        elif kind == "node-stopped":
            row.update(last="stopped", finished=at)
    return out


def run_state(run: runs.Run, events: list[dict], alive: bool) -> tuple[str, dict | None]:
    """(running | stopped | finished, the stop: {reason, next, at, resumable} or None)."""
    last = events[-1] if events else {}
    if last.get("event") == "run-stopped":
        stop = {"reason": str(last.get("reason") or ""), "next": str(last.get("next") or ""),
                "at": _number(last.get("at")), "resumable": last.get("done") is not True,
                "kept": str(last.get("kept") or "")}
        return ("finished" if last.get("done") is True else "stopped"), stop
    if alive:
        return "running", None
    return "stopped", {"reason": CRASHED, "next": f"resume it with `discipline run resume {run.id}`",
                       "at": _number(last.get("at")), "resumable": True, "kept": ""}


def node_state(graph_state: str, life: str, alive: bool) -> str:
    if life == "started":
        return "running" if alive else "stopped"
    if life == "stopped" and graph_state not in ("done", "failed", "blocked"):
        return "stopped"
    return {"ready": "waiting"}.get(graph_state, graph_state)


def concurrency(events: list[dict], graph: Graph, options: dict) -> dict[str, int]:
    """The run's concurrency per node kind as seen so far: the most nodes of a kind that ran at once (at
    least 1), and the build stage's `concurrency` option for agents where the run was given one."""
    seen: dict[str, int] = {}
    now: dict[str, int] = {}
    on: set[str] = set()
    for e in events:
        node = e.get("node")
        if not isinstance(node, str) or node not in graph:
            continue
        kind = graph[node].kind
        if e.get("event") == "started" and node not in on:
            on.add(node)
            now[kind] = now.get(kind, 0) + 1
            seen[kind] = max(seen.get(kind, 0), now[kind])
        elif e.get("event") in ("finished", "node-stopped") and node in on:
            on.discard(node)
            now[kind] -= 1
    want = options.get("concurrency") if isinstance(options, dict) else None
    if isinstance(want, int) and not isinstance(want, bool) and want > 0:
        seen["agent"] = max(seen.get("agent", 1), want)
    return {k: max(1, v) for k, v in seen.items()}


def history_for(run: runs.Run, primary: Path) -> eta.History:
    """The earlier runs' durations: the runs log of the primary worktree and of the run's worktree (a line in
    both counted once), and the event logs of the other runs."""
    rows: list[dict] = []
    seen: set[str] = set()  # the lines of the logs read before: the run's worktree has the target's log too
    wt = Path(str(run.info().get("worktree") or ""))
    for path in [primary / runmod.RUNS_LOG, *([wt / runmod.RUNS_LOG] if str(wt) not in ("", ".") else [])]:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        lines = text.splitlines()
        for line in lines:
            if line in seen:
                continue
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict):
                rows.append(row)
        seen.update(lines)
    others = []
    base = runs.runs_dir(primary)
    if base.is_dir():
        others = [runs.read_events(p / runs.EVENTS) for p in sorted(base.iterdir())
                  if p.is_dir() and not p.name.startswith(".") and p.name != run.id]
    return eta.History.from_records(rows, others)


def delivery(run: runs.Run, graph: Graph, events: list[dict], primary: Path) -> dict | None:
    """The run's last delivery when it didn't deliver: `waiting` (with "deliver with `discipline run deliver
    <run>`") unless the target has the run's branch since (`run deliver` by hand), or `stopped` (what
    conflicted, or the gate that failed). None when it delivered or never tried."""
    last, last_at = None, None
    for e in events:
        node = e.get("node")
        if e.get("event") == "finished" and isinstance(node, str) and node in graph and graph[node].kind == "deliver":
            last = e.get("result") if isinstance(e.get("result"), dict) else {"state": "stopped", "reason": e.get("reason") or ""}
            last_at = e.get("at")
    info = run.info()
    # `worktrees.deliver` notes its latest result in run.json (`delivery`, with `at`), by hand too: when that
    # is as late as the deliver node's own result, it wins (a `run deliver` that delivered and then removed
    # the run's branch leaves nothing for the ancestry check below to find).
    noted = info.get("delivery")
    if isinstance(noted, dict) and isinstance(noted.get("state"), str):
        noted_at = iso_seconds(noted.get("at"))
        if last is None or (noted_at is not None and (not isinstance(last_at, (int, float)) or noted_at >= int(last_at))):
            last = noted
    if not last or last.get("state") == "delivered":
        return None
    branch, target = str(info.get("branch") or worktrees.branch_of(run.id)), str(info.get("target") or "")
    if branch and target and subprocess.run(["git", "merge-base", "--is-ancestor", f"refs/heads/{branch}", f"refs/heads/{target}"],
                                            cwd=primary, capture_output=True, env=runmod.clean_env()).returncode == 0:
        return None
    reason = str(last.get("reason") or "")
    if last.get("state") == "waiting":
        return {"state": "waiting", "reason": reason, "next": f"deliver with `discipline run deliver {run.id}`"}
    return {"state": "stopped", "reason": reason,
            "next": f"resolve what it names on {branch}, then deliver with `discipline run deliver {run.id}`"}


GATE_KEYS = ("commit", "subject", "seconds", "verified")


def gated(graph: Graph, events: list[dict], info: dict) -> list[dict]:
    """The deliveries by rebase that gated commits, oldest first: {node, state, how, target, commit,
    gateSeconds, gates: [{commit, subject, seconds, verified}]}, from the deliver nodes' results (a landing's
    too) and run.json's `delivery` (`worktrees.deliver` notes it there, a `run deliver` by hand too; one a
    node's result already lists is not listed twice). A stopped one carries the gates that ran, its failing
    commit last."""
    out: list[dict] = []

    def add(node: str, d: object) -> None:
        if not isinstance(d, dict) or not isinstance(d.get("gates"), list):
            return
        gates = [{k: g.get(k) for k in GATE_KEYS} for g in d["gates"] if isinstance(g, dict)]
        if not gates:
            return
        total = _number(d.get("gateSeconds"))
        if total is None:
            total = round(sum(_number(g["seconds"]) or 0.0 for g in gates), 1)
        row = {"node": node, "state": str(d.get("state") or ""), "how": str(d.get("how") or ""),
               "target": str(d.get("target") or ""), "commit": str(d.get("commit") or ""), "gateSeconds": total,
               "gates": gates}
        if not any(o["gates"] == row["gates"] and o["commit"] == row["commit"] for o in out):
            out.append(row)
    for e in events:
        node = e.get("node")
        if e.get("event") == "finished" and isinstance(node, str) and node in graph and graph[node].kind == "deliver":
            add(node, e.get("result"))
    add("", info.get("delivery"))
    return out


def gates_line(d: dict) -> str:
    """One delivery's gates in a line: "delivered (rebase) to main: 3 commits gated in 12.0 s"."""
    n = len(d["gates"])
    return (f"{d['state'] or 'delivery'} ({d['how'] or 'rebase'})" + (f" to {d['target']}" if d["target"] else "")
            + f": {n} commit{'s' if n != 1 else ''} gated in {d['gateSeconds']:g} s")


def request(info: dict, primary: Path, live: bool = False) -> dict | None:
    """The run's pull or merge request (`delivery.via: pr`; run.json's `request`, noted by its request node):
    {forge, number, url, branch, target, state, draft, checks, autoMerge, live, reason}, None when it has none.
    `state` is the request's (open, merged, closed), or `stopped` when the request node failed (`reason`). With
    `live`, the state is read from the forge now (`forge.view`); when that fails, the recorded state stays and
    `reason` says why."""
    noted = info.get("request")
    if not isinstance(noted, dict):
        return None
    seen = noted.get("request") if isinstance(noted.get("request"), dict) else {}
    out = {"forge": str(noted.get("forge") or ""), "number": noted.get("number"), "url": str(noted.get("url") or ""),
           "branch": str(noted.get("branch") or ""), "target": str(noted.get("target") or ""),
           "state": str(seen.get("state") or "") if noted.get("state") == "delivered" else "stopped",
           "draft": bool(seen.get("draft")), "checks": str(seen.get("checks") or ""), "autoMerge": bool(seen.get("autoMerge")),
           "live": False, "reason": str(noted.get("reason") or "")}
    number = noted.get("number")
    if live and out["forge"] in forge.FORGES and isinstance(number, int) and not isinstance(number, bool):
        try:
            now = forge.view(primary, out["forge"], number)
        except (forge.ForgeError, OSError, subprocess.SubprocessError) as e:
            out["reason"] = f"its state now could not be read: {e}"
        else:
            out.update({k: now[k] for k in ("state", "draft", "checks", "autoMerge") if k in now}, live=True, reason="")
            out["url"] = str(now.get("url") or out["url"])
    return out


def request_line(req: dict) -> str:
    """A run's request in a line: "pull request #12 (open, checks passing) https://..." (as recorded unless live)."""
    if req["state"] == "stopped" or req["number"] is None:
        return f"request stopped: {req['reason']}"
    return forge.state_text(req) + ("" if req["live"] else " (as recorded" + (f"; {req['reason']})" if req["reason"] else ")"))


def iso_seconds(value: object) -> float | None:
    """Seconds since the epoch of an ISO 8601 UTC time such as `2026-12-31T10:00:00Z`; None when it isn't one."""
    if not isinstance(value, str) or not value:
        return None
    try:
        when = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=dt.timezone.utc)
    return when.timestamp()


def default_sampler(pid: int) -> dict[int, float]:
    return runners.tree_cpu(pid, runners.process_table())


def stalls(nodes: list[dict], pid: object, now: float, sampler: Callable[[int], dict[int, float]],
           sleep: Callable[[float], None]) -> list[dict]:
    """The running nodes past their idle limit with no CPU time gained by the run's processes over
    `SAMPLE_GAP` seconds (`runners.Liveness`); the samples are taken only when a node is past its limit."""
    quiet = [n for n in nodes if n["state"] == "running" and n["idleFor"] is not None and n["idleFor"] >= n["idleLimit"]]
    if not quiet:
        return []
    gained = False
    if isinstance(pid, int) and not isinstance(pid, bool) and pid > 0:
        first = sampler(pid)
        sleep(SAMPLE_GAP)
        gained = runners.Liveness(0, now, first).sample(sampler(pid), now + SAMPLE_GAP)
    out = []
    for n in quiet:
        if gained:
            continue
        out.append({"node": n["id"], "idleFor": n["idleFor"], "idleLimit": n["idleLimit"],
                    "why": f"no event for {eta.duration(n['idleFor'])} (its idle limit is {eta.duration(n['idleLimit'])}) "
                           "and the run's processes gained no CPU time"})
    return out


def early(scope: dict, graph: Graph) -> bool:
    """Whether the run's first batch hasn't closed: a build run's until a commit finished; a review run's
    until its reviewers are in the graph (its plan is known)."""
    if (scope or {}).get("pipeline") == "review":
        return not any(n.kind == "agent" and (n.inputs or {}).get("role") == "reviewer" for n in graph.nodes.values())
    return not any(n.kind == "commit" and n.state in ("done", "failed") for n in graph.nodes.values())


def view(run: runs.Run, now: float | None = None, alive: bool | None = None,
         sampler: Callable[[int], dict[int, float]] = default_sampler, sleep: Callable[[float], None] = time.sleep,
         with_eta: bool = True, live: bool = False) -> dict:
    """One run as `run status RUN --json` prints it (`SHAPE`); `live` reads its request's state from the forge."""
    now = time.time() if now is None else now
    info = run.info()
    events = run.events()
    if alive is None:
        alive = runmod.running(info)
    primary = runs.primary_worktree(run.folder)
    state, stop = run_state(run, events, alive)
    alive = state == "running"
    graph = runs.replay(events)
    life = lifecycle(events)
    nodes = []
    for n in graph.nodes.values():
        lf = life.get(n.id) or {}
        st = node_state(n.state, lf.get("last", ""), alive)
        activity = lf.get("activity")
        nodes.append({"id": n.id, "kind": n.kind, "state": st, "role": str((n.inputs or {}).get("role") or ""),
                      "task": n.task, "started": lf.get("started"), "finished": lf.get("finished") if st != "running" else None,
                      "seconds": (round((lf["finished"] if st != "running" else now) - lf["started"], 1)
                                  if lf.get("started") is not None and (st == "running" or lf.get("finished") is not None) else None),
                      "lastActivity": activity if st == "running" else None,
                      "idleFor": round(now - activity, 1) if st == "running" and activity is not None else None,
                      "idleLimit": float(n.idle_limit or runners.IDLE_SECONDS),
                      "reason": n.reason, "cost": lf.get("cost"), "tokens": lf.get("tokens")})
    costs = [n["cost"] for n in nodes if n["cost"] is not None]
    tokens = [n["tokens"] for n in nodes if n["tokens"] is not None]
    created = _number(info.get("created")) or (_number(events[0].get("at")) if events else None) or now
    end = (stop or {}).get("at") if state != "running" else None
    scope = info.get("scope") if isinstance(info.get("scope"), dict) else {}
    settings = info.get("settings") if isinstance(info.get("settings"), dict) else {}
    estimate = None
    if with_eta and state == "running":
        mapping = {r: v.get("runner") for r, v in (settings.get("runners") or {}).items() if isinstance(v, dict)}
        running_ids = [n["id"] for n in nodes if n["state"] == "running"]
        estimate = eta.estimate(graph, history_for(run, primary), now, concurrency(events, graph, settings.get("options") or {}),
                                {r: str(v) for r, v in mapping.items() if v}, early(scope, graph), running_ids,
                                {n["id"]: n["started"] for n in nodes if n["state"] == "running" and n["started"] is not None}).as_dict()
    return {"shape": SHAPE, "id": run.id, "pipeline": str(scope.get("pipeline") or "build"), "scope": scope,
            "state": state, "pid": info.get("pid"), "target": str(info.get("target") or ""),
            "branch": str(info.get("branch") or ""), "worktree": str(info.get("worktree") or ""),
            "created": created, "elapsed": round((end if end is not None else now) - created, 1),
            "progress": {"done": sum(1 for n in nodes if n["state"] == "done"), "known": len(nodes)},
            "counts": {s: sum(1 for n in nodes if n["state"] == s) for s in NODE_STATES},
            "cost": round(sum(costs), 6) if costs else None, "tokens": sum(tokens) if tokens else None,
            "eta": estimate, "nodes": nodes,
            "stalls": stalls(nodes, info.get("pid"), now, sampler, sleep) if alive else [],
            "delivery": delivery(run, graph, events, primary), "gates": gated(graph, events, info),
            "request": request(info, primary, live), "stopped": stop}


SUMMARY_KEYS = ("shape", "id", "pipeline", "scope", "state", "target", "created", "elapsed", "progress", "cost",
                "tokens", "eta", "stalls", "delivery", "gates", "request", "stopped")


def summary(v: dict) -> dict:
    """A run as the list shows it."""
    return {k: v[k] for k in SUMMARY_KEYS}


def listed(v: dict, now: float) -> bool:
    """Running and stopped runs, and finished ones that ended in the last day."""
    if v["state"] != "finished":
        return True
    end = (v.get("stopped") or {}).get("at")
    return end is None or now - end <= DAY


def every_run(cwd: Path | str, now: float | None = None, alive: Callable[[dict], bool] | None = None,
              sampler: Callable[[int], dict[int, float]] = default_sampler, sleep: Callable[[float], None] = time.sleep,
              listed_only: bool = True) -> list[dict]:
    """Every run of the repository, newest first, as views (`listed` ones only unless `listed_only` is False)."""
    now = time.time() if now is None else now
    out = []
    for row in reversed(runs.list_runs(cwd)):
        run = runs.Run(runs.runs_dir(cwd) / row["id"])
        v = view(run, now, (alive or runmod.running)(run.info()), sampler, sleep)
        if not listed_only or listed(v, now):
            out.append(v)
    return out


# ---- drawing -------------------------------------------------------------------------------------------


def scope_text(scope: dict) -> str:
    """A run's scope in a few words: its pipeline, then its options (`maxTasks 3`, `units core, cli`)."""
    parts = [str(scope.get("pipeline") or "build")]
    for k, v in scope.items():
        if k in ("pipeline", "target") or v in (None, "", [], {}):
            continue
        parts.append(f"{k} {', '.join(map(str, v)) if isinstance(v, list) else v}")
    return ", ".join(parts)


def money(cost: float | None) -> str:
    return "–" if cost is None else f"${cost:.2f}"


def why_stopped(v: dict) -> str:
    stop = v.get("stopped") or {}
    return str(stop.get("reason") or "")


def list_text(views: list[dict]) -> str:
    if not views:
        return "no runs (running, stopped, or finished in the last day)\n"
    lines = []
    for v in views:
        p = v["progress"]
        head = (f"{v['id']}  {v['state']}  {scope_text(v['scope'])}" + (f" -> {v['target']}" if v["target"] else "")
                + f"  {p['done']}/{p['known']} nodes done  elapsed {eta.duration(v['elapsed'])}  cost {money(v['cost'])}")
        if v["eta"] is not None:
            head += f"  ETA {eta.say(v['eta'])}"
        lines.append(head)
        if v["stalls"]:
            lines.append(f"    stalled: {', '.join(s['node'] for s in v['stalls'])}")
        if v["delivery"]:
            lines.append(f"    delivery {v['delivery']['state']}: {v['delivery']['next']}")
        if v.get("gates"):
            lines.append(f"    last gated delivery: {gates_line(v['gates'][-1])}")
        if v.get("request"):
            lines.append(f"    {request_line(v['request'])}")
        if v["state"] != "running":
            lines.append(f"    {'ended' if v['state'] == 'finished' else 'stopped'}: {why_stopped(v)}")
    return "\n".join(lines) + "\n"


def run_text(v: dict, now: float | None = None) -> str:
    now = time.time() if now is None else now
    p = v["progress"]
    out = [f"run {v['id']}: {v['state']}, {scope_text(v['scope'])}" + (f" -> {v['target']}" if v["target"] else ""),
           f"progress: {p['done']} of {p['known']} nodes done ("
           + ", ".join(f"{c} {s}" for s, c in v["counts"].items() if c) + ")" if p["known"] else "progress: no nodes yet",
           f"elapsed: {eta.duration(v['elapsed'])}",
           f"cost so far: {money(v['cost'])}" + (f" ({v['tokens']:,} tokens)" if v["tokens"] is not None else "")]
    if v["eta"] is not None:
        out.append(f"ETA: {eta.say(v['eta'])}")
        for why in v["eta"]["why"]:
            out.append(f"  ({why})")
    if v["nodes"]:
        out.append("nodes:")
        width = max(len(n["id"]) for n in v["nodes"])
        for n in v["nodes"]:
            extra = []
            if n["role"]:
                extra.append(n["role"])
            if n["state"] == "running":
                extra.append(f"started {eta.duration(now - n['started'])} ago" if n["started"] is not None else "started")
                if n["lastActivity"] is not None:
                    extra.append(f"last activity {eta.duration(n['idleFor'])} ago")
            elif n["seconds"] is not None:
                extra.append(eta.duration(n["seconds"]))
            if n["cost"] is not None:
                extra.append(money(n["cost"]))
            if n["reason"] and n["state"] in ("failed", "blocked", "stopped"):
                extra.append(n["reason"])
            out.append(f"  {n['state']:<8} {n['id']:<{width}}  {', '.join(extra)}".rstrip())
    for s in v["stalls"]:
        out.append(f"stalled: {s['node']}: {s['why']}")
    for g in v.get("gates") or []:
        out.append("gated delivery" + (f" {g['node']}" if g["node"] else "") + f": {gates_line(g)}")
        for c in g["gates"]:
            secs = _number(c["seconds"])
            out.append(f"  {str(c['commit'] or '')[:12]}  {'?' if secs is None else f'{secs:g}'} s  "
                       f"{c['verified'] or ''}  {c['subject'] or ''}".rstrip())
    if v.get("request"):
        out.append(request_line(v["request"]))
    if v["delivery"]:
        d = v["delivery"]
        out.append(f"delivery {d['state']}" + (f": {d['reason']}" if d["reason"] else ""))
        out.append(f"  {d['next']}")
    stop = v.get("stopped")
    if stop:
        out.append(f"{'ended' if v['state'] == 'finished' else 'stopped'}: {stop['reason']}")
        if stop.get("next"):
            out.append(f"next: {stop['next']}")
        if stop.get("kept"):
            out.append(f"its worktree is kept: {stop['kept']}")
    return "\n".join(out) + "\n"


# ---- --watch -------------------------------------------------------------------------------------------


def signature(files: Iterable[Path]) -> tuple:
    """What changes when an event is appended to any of `files`: each one's size and modification time."""
    out = []
    for f in files:
        try:
            st = f.stat()
            out.append((str(f), st.st_size, st.st_mtime_ns))
        except OSError:
            out.append((str(f), None, None))
    return tuple(out)


def watch(draw: Callable[[], tuple[str, bool]], files: Callable[[], list[Path]], out: TextIO, poll: float = POLL,
          sleep: Callable[[float], None] = time.sleep, max_draws: int | None = None,
          alive: Callable[[], object] | None = None) -> int:
    """Draw, then redraw each time `files` change, or what `alive` gives (whether the runs' processes are
    alive: a run whose process died writes nothing), polling every `poll` seconds. `draw` gives the text and
    whether to go on (a run that isn't running ends the watch after its last draw). Ctrl-C ends it."""
    draws = 0
    try:
        last = None
        while True:
            sig = (signature(files()), alive() if alive is not None else None)
            if sig != last:
                last = sig
                text, more = draw()
                if out.isatty():
                    out.write("\033[H\033[2J")
                out.write(text)
                out.flush()
                draws += 1
                if not more or (max_draws is not None and draws >= max_draws):
                    return 0
            sleep(poll)
    except KeyboardInterrupt:
        return 0


# ---- the command ---------------------------------------------------------------------------------------


def add_parser(sub) -> None:
    st = sub.add_parser("status", help="every run (running, stopped, finished in the last day), or one run's nodes")
    st.add_argument("run", nargs="?", default="", help="a run id: its nodes, stalls, cost, delivery and stop")
    st.add_argument("--watch", action="store_true", help="redraw when new events arrive (Ctrl-C ends it)")
    st.add_argument("--json", action="store_true", help="JSON for tools (one object per draw with --watch)")


def cmd_status(a: argparse.Namespace, primary: Path, out: TextIO | None = None, poll: float = POLL,
               max_draws: int | None = None) -> int:
    out = out or sys.stdout
    if a.run:
        try:
            run = runs.Run.open(primary, a.run)
        except runs.RunError as e:
            return runmod.refuse(e)

        def draw_one() -> tuple[str, bool]:
            v = view(run, live=True)
            text = json.dumps(v, sort_keys=True) + "\n" if a.json else run_text(v)
            return text, v["state"] == "running"
        if not a.watch:
            out.write(draw_one()[0])
            return 0
        return watch(draw_one, lambda: [run.events_file, run.folder / runs.RUN_FILE], out, poll, max_draws=max_draws,
                     alive=lambda: runmod.running(run.info()))

    def draw_all() -> tuple[str, bool]:
        views = every_run(primary)
        text = json.dumps({"shape": SHAPE, "runs": [summary(v) for v in views]}, sort_keys=True) + "\n" if a.json else list_text(views)
        return text, True

    def all_files() -> list[Path]:
        base = runs.runs_dir(primary)
        return sorted(p / runs.EVENTS for p in base.iterdir() if p.is_dir()) if base.is_dir() else []

    def all_alive() -> tuple:
        base = runs.runs_dir(primary)
        if not base.is_dir():
            return ()
        return tuple((p.name, runmod.running(runs.Run(p).info())) for p in sorted(base.iterdir())
                     if p.is_dir() and not p.name.startswith("."))
    if not a.watch:
        out.write(draw_all()[0])
        return 0
    return watch(draw_all, all_files, out, poll, max_draws=max_draws, alive=all_alive)


# ---- for discipline report -----------------------------------------------------------------------------


def report_rows(cwd: Path | str, now: float | None = None, since: float | None = None) -> list[dict]:
    """Every run (made at or after `since`, seconds), oldest first, as `discipline report` shows it: id, scope,
    when it was made, how long it took (so far), cost and outcome. No ETA and no CPU samples: a report reads
    records only."""
    now = time.time() if now is None else now
    out = []
    for row in runs.list_runs(cwd):
        run = runs.Run(runs.runs_dir(cwd) / row["id"])
        v = view(run, now, runmod.running(run.info()), sampler=lambda _pid: {}, sleep=lambda _s: None, with_eta=False)
        if since is not None and v["created"] < since:
            continue
        stop = v["stopped"] or {}
        outcome = {"running": "running", "finished": "ended", "stopped": "stopped"}[v["state"]]
        if stop.get("reason"):
            outcome += f": {stop['reason']}"
        if v["delivery"]:
            outcome += f"; delivery {v['delivery']['state']}"
        if v["request"]:
            req = v["request"]
            outcome += (f"; request stopped" if req["state"] == "stopped" else
                        f"; {forge.NOUNS.get(req['forge'], 'request')} {forge.SIGILS.get(req['forge'], '#')}{req['number']} {req['state']}")
        out.append({"id": v["id"], "scope": scope_text(v["scope"]), "target": v["target"], "created": v["created"],
                    "seconds": v["elapsed"], "cost": v["cost"], "state": v["state"], "outcome": outcome})
    return out
