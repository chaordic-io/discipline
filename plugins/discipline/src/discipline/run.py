"""The DAG runner's executor (docs/proposals/dag-runner.md §3.2, §3.3, §3.6, §3.9; docs/SPEC.md §6.9 "The
executor"): it runs a pipeline's program as a graph of nodes, records every change in the run's event log,
and resumes from that log after a crash.

discipline calls no model API and runs no tool loop (docs/SPEC.md §6.8): an agent node starts a harness
through its runner (`runners.py`), a command node runs the CLI's own command.

- **The program** (a pipeline's, `run_build.Build`) is a generator: it yields a `Step`, or a list of steps
  that may run at once, and is sent back each step's outcome (a command's `{ok, code, output, json}`, an
  agent's answer or None, a call's result). Every decision is the program's, read from what the CLI's
  commands answered; the executor only runs the steps and records them.
- **Steps become nodes:** the first by `Run.add`, every later one as growth of a finished node (`Step.parent`,
  `Step.grow`), under the bounds the pipeline gives the graph (one repair, one widening, one batch repair,
  a number of rounds and of steps per round), so the graph stays finite whatever the program does: a step
  past its bound is refused by the graph and stops the run.
- **Command nodes** run `python -m discipline <argv>` (one or more, as `&&` would) in the run's worktree,
  in a process group of their own, supervised for their idle limit and ceiling (`runners.supervise`), with
  `DISCIPLINE_RUN` set to the run, so the plans leave the run's own claims in. The CLI's functions are run
  in a process rooted in the worktree: the modules bind their paths to the repository they are imported in
  (`review.ROOT`), so a call in this process would act on the wrong checkout. The gate runs inside them, as
  a subprocess in its own process group. A step may write input files first and remove them after.
- **Agent nodes** get their prompt from `discipline prompt <role> ... --json` in the run's worktree (the text
  `prompt.render` gives there), keep it under the run's `prompts/<hash>.txt`, and call the role's runner
  (`runners.plan`'s resolution) in the node's directory with the role's schema and limits
  (`runners.limits_for`). The answer is the result; the step's evidence (seconds, tokens, cost, billing,
  the prompt's hash) goes into the node's result, so a resumed run records it too.
- **Calls** are the pipeline's in-process functions (the delivery, the run's record), named by the step.
- **Resume** (`Executor.execute` on an existing run): the graph is rebuilt from the events
  (`runs.replay`), the program runs again from the start, and every step whose node finished is answered
  from its recorded result without running; the first one that did not finish runs again, its directory
  reset to the snapshot it started from. The run's claims are taken again by the new process.
- **Budgets:** a number of steps, minutes or dollars; past one, the program is told (`Stopped`) and only
  its final steps (`Step.final`, the record) still run.
- **The commands** (`main`: `discipline run build|review|status|stop|resume|deliver|doctor`, docs/SPEC.md §6.9
  "The run commands"; `status` is `runstatus.py`'s): a start checked before anything is made, detached into a session of its own unless
  `--foreground` (its exit 0 when nothing is left to do, 3 when it stopped with work left); a stop that ends
  the run's agents and leaves it resumable, with its `kind: run` line.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import runners, runs, worktrees
from .graph import WHOLE_TREE, GraphError, Node

SRC = Path(__file__).resolve().parents[1]
OUTPUT_LINES = 200            # the end of a command's output a node keeps
ENV_LEAKS = worktrees.ENV_LEAKS
TARGET_CWD = "@target"        # a command run in the worktree that has the run's target checked out
RUNS_LOG = Path(".claude") / "review" / "runs.jsonl"   # the runs log, in the run's worktree
PROMPTS = ".claude/build/prompts"                      # where the pipelines write their agents' --input files
UNSAFE = re.compile(r"[^\w.-]+", re.ASCII)              # what an input file's name can't hold (a step's label)
REVIEW_STAGE = "review"       # the `stage` input of the review pipeline's agent nodes: `review record` logs them
RECORDED = re.compile(r"^recorded (\d+)\s*$", re.M)   # the line `review record` prints once it wrote the review's lines
PROMPT_HASH = {"type": "string", "description": "the hash of the prompt you were given (`discipline prompt ... --json`)"}


class Stopped(Exception):
    """Thrown into a program when a budget is spent: it ends what it was doing and yields its final steps."""


class RunFailed(RuntimeError):
    """A run that can't go on: a step the graph refuses (past its bound), a program that failed."""


@dataclass
class Step:
    """One step a program asks for. `id` its label (unique in the run), `kind` the node's (`graph.KINDS`),
    `inputs` what it does: `argv` (or `argvs`, run in order until one fails) for the CLI, with `files`
    ({path: JSON value or text}) written first and `cleanup` (paths) removed after, and `cwd` (a path in the
    worktree, or `TARGET_CWD`); `role`, `args`, `schema`, `where` and `refs` for an agent; `call` and `args`
    for an in-process function; `claim` ({task, owns}) to claim before it runs. `parent` and `grow`: the
    finished node it grows from and the expansion kind (none for the first node); `after`: done nodes it
    runs after; `final`: it runs even after a budget is spent."""
    id: str
    kind: str = "command"
    inputs: dict = field(default_factory=dict)
    parent: str = ""
    grow: str = "step"
    resources: tuple = (WHOLE_TREE,)
    task: str = ""
    after: tuple = ()
    final: bool = False


@dataclass
class Budget:
    """A run's limits: steps (nodes run), minutes (since it started) and dollars (the agents' cost); None
    for no limit."""
    steps: int | None = None
    minutes: float | None = None
    usd: float | None = None


def clean_env(run_id: str = "") -> dict:
    """The environment of a command node: the GIT_* variables a hook exports dropped (they would point git at
    another repository, E5), the CLI on PYTHONPATH, and `DISCIPLINE_RUN`."""
    env = {k: v for k, v in os.environ.items() if k not in ENV_LEAKS}
    env["PYTHONPATH"] = str(SRC) + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    if run_id:
        env[worktrees.RUN_ENV] = run_id
    return env


def last_json(text: str):
    """The last line of `text` that parses as a JSON object, None when there is none."""
    for line in reversed((text or "").splitlines()):
        line = line.strip()
        if line.startswith("{"):
            try:
                value = json.loads(line)
            except ValueError:
                continue
            if isinstance(value, dict):
                return value
    return None


def tail(text: str, lines: int = OUTPUT_LINES) -> str:
    return "\n".join((text or "").rstrip("\n").splitlines()[-lines:])


def _git(cwd: Path, *args: str, env: dict | None = None, check: bool = True) -> subprocess.CompletedProcess:
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, env=env or clean_env())
    if check and r.returncode != 0:
        raise RunFailed(f"git {' '.join(args[:3])} failed in {cwd}: {(r.stderr or r.stdout).strip()[:400]}")
    return r


# ---- snapshots: what a node's directory was when it started --------------------------------------------


def snapshot(cwd: Path) -> str:
    """The tree of `cwd`'s files as they are (tracked and untracked, ignored ones aside), written through a
    temporary index so the worktree's own index is left alone; "" outside a git worktree."""
    with tempfile.TemporaryDirectory() as tmp:
        env = {**clean_env(), "GIT_INDEX_FILE": str(Path(tmp) / "index")}
        if _git(cwd, "read-tree", "HEAD", env=env, check=False).returncode != 0:
            return ""
        if _git(cwd, "add", "-A", env=env, check=False).returncode != 0:
            return ""
        r = _git(cwd, "write-tree", env=env, check=False)
        return r.stdout.strip() if r.returncode == 0 else ""


def restore(cwd: Path, tree: str, inside: Path) -> None:
    """Reset `cwd`'s files to the snapshot `tree`: its files written, the files it didn't have (ignored ones
    aside) removed; the worktree's index is left alone. Only below `inside` (the run's worktree): a
    person's checkout is never reset."""
    where, root = Path(cwd).resolve(), Path(inside).resolve()
    if not tree or not (where == root or where.is_relative_to(root)):
        return
    with tempfile.TemporaryDirectory() as tmp:
        env = {**clean_env(), "GIT_INDEX_FILE": str(Path(tmp) / "index")}
        _git(where, "read-tree", tree, env=env)
        _git(where, "checkout-index", "-a", "-f", env=env)
        extra = _git(where, "ls-files", "-z", "--others", "--exclude-standard", env=env).stdout
        for rel in filter(None, extra.split("\0")):
            (where / rel).unlink(missing_ok=True)


# ---- the executor --------------------------------------------------------------------------------------


class Context:
    """What a program reads of its run: its id, its worktree, when it started and the pipeline's bounds."""

    def __init__(self, executor: Executor) -> None:
        self._x = executor

    @property
    def run_id(self) -> str:
        return self._x.run.id

    @property
    def worktree(self) -> Path:
        return self._x.worktree

    @property
    def started_ms(self) -> int:
        return int(self._x.started * 1000)

    def bound(self, kind: str) -> int:
        return int(self._x.bounds.get(kind, 0))

    def steps(self, ids) -> list[dict]:
        """The `kind: step` lines of the finished agent nodes `ids` (those that have one), in that order: what
        a pipeline's own record command writes for its steps (the review's `review record`)."""
        graph = self._x.graph
        return [graph[i].result["step"] for i in ids if i in graph and graph[i].kind == "agent"
                and isinstance(graph[i].result, dict) and isinstance(graph[i].result.get("step"), dict)]


class Executor:
    """Runs one program over one run (`execute`). `runner_for(role)` gives the role's (Runner, Resolved);
    `calls` the program's in-process functions, each `fn(executor, node) -> (state, result)`; `limits_for(kind)`
    a node kind's (or role's) `runners.Limits`; `concurrency` how many nodes of a kind run at once; `clock`
    the time."""

    def __init__(self, run: runs.Run, worktree: Path, program: Callable[[Context], object], *,
                 bounds: dict[str, int], runner_for: Callable[[str], tuple], calls: dict[str, Callable] | None = None,
                 concurrency: dict[str, int] | None = None, limits_for: Callable[[str], runners.Limits] | None = None,
                 budget: Budget | None = None, clock: Callable[[], float] = time.time) -> None:
        self.run = run
        self.worktree = Path(worktree)
        self.program = program
        self.bounds = dict(bounds)
        self.runner_for = runner_for
        self.calls = dict(calls or {})
        self.concurrency = dict(concurrency or {})
        self.limits_for = limits_for or (lambda kind: runners.Limits())
        self.budget = budget or Budget()
        self.clock = clock
        self.graph = run.resume(self.bounds)
        self.started = float(run.info().get("created") or clock())
        self.spent = False
        self.ran = 0  # nodes this process ran (a resumed run's finished ones aren't)

    # ---- reading ----------------------------------------------------------------------------------------

    def cost(self) -> float:
        return sum(float(((n.result or {}).get("usage") or {}).get("costUsd") or 0)
                   for n in self.graph.nodes.values() if n.kind == "agent" and isinstance(n.result, dict))

    def nodes_run(self) -> int:
        return sum(1 for n in self.graph.nodes.values() if n.state in ("done", "failed"))

    def over_budget(self) -> str:
        """Why the budget is spent ("" while it isn't)."""
        b = self.budget
        if b.steps is not None and self.nodes_run() >= b.steps:
            return f"the step budget ({b.steps}) is spent"
        if b.minutes is not None and self.clock() - self.started >= b.minutes * 60:
            return f"the time budget ({b.minutes:g} minutes) is spent"
        if b.usd is not None and self.cost() >= b.usd:
            return f"the cost budget (${b.usd:g}) is spent"
        return ""

    # ---- running the program ----------------------------------------------------------------------------

    def execute(self):
        """Run the program to its end and return what it returns. A run resumed from its events answers every
        finished step from its record. A crash (an exception that isn't a node's own failure) leaves the
        node started and unfinished in the log, for a resume."""
        self.reclaim()
        gen = self.program(Context(self))
        reply, throw = None, None
        while True:
            try:
                req = gen.throw(throw) if throw is not None else gen.send(reply)
            except StopIteration as stop:
                return stop.value
            throw = None
            many = isinstance(req, list)
            steps = req if many else [req]
            if not self.spent and not all(s.final for s in steps):
                why = self.over_budget()
                if why:
                    self.spent = True
                    throw, reply = Stopped(why), None
                    continue
            results = self.run_steps(steps)
            reply = results if many else results[0]

    def reclaim(self) -> None:
        """Take the run's task claims again (a resumed run's process is a new one): every finished step that
        claimed a task."""
        for n in self.graph.nodes.values():
            claim = n.inputs.get("claim") if isinstance(n.inputs, dict) else None
            if n.state == "done" and isinstance(claim, dict) and claim.get("task"):
                worktrees.claim_task(self.worktree, self.run.id, claim["task"], list(claim.get("owns") or []))

    def run_steps(self, steps: list[Step]) -> list:
        wanted: list[str] = []
        for s in steps:
            if s.id not in self.graph:
                self.add(s)
            wanted.append(s.id)
        pending = [i for i in wanted if self.graph[i].state not in ("done", "failed", "blocked")]
        if pending:
            self.run_nodes(pending)
        return [self.answer(self.graph[i]) for i in wanted]

    def add(self, s: Step) -> None:
        limits = self.limits_for(s.inputs.get("role") or s.kind)
        inputs = {**s.inputs, **({"final": True} if s.final else {})}
        node = Node(id=s.id, kind=s.kind, inputs=inputs, resources=tuple(s.resources), idle_limit=limits.idle,
                    ceiling=limits.ceiling, task=s.task)
        after = [a for a in s.after if a in self.graph and self.graph[a].state == "done"]
        now = self.clock()
        try:
            if s.parent:
                if s.parent in self.graph and self.graph[s.parent].state == "done" and s.parent not in after:
                    after.append(s.parent)
                self.run.grow(self.graph, s.parent, s.grow, [node], now, [(a, s.id) for a in after])
            else:
                self.run.add(self.graph, node, now, after)
        except GraphError as e:
            raise RunFailed(f"the graph refused the step {s.id}: {e}") from e

    def run_nodes(self, ids: list[str]) -> None:
        """Run the nodes `ids` (ready, or ready again after a crash) to their end, as many at once as the
        kinds' concurrency and their resources allow; events are written from this thread only."""
        left = list(ids)
        workers = max([1, *self.concurrency.values()])
        with ThreadPoolExecutor(max_workers=workers) as pool:
            running: dict[Future, str] = {}
            while left or running:
                for n in self.graph.ready(self.concurrency):
                    if n.id not in left:
                        continue
                    left.remove(n.id)
                    cwd = self.cwd_of(n)
                    if n.snapshot:  # only a node the run started and never finished has one before it starts
                        restore(cwd, n.snapshot, self.worktree)
                    shot = snapshot(cwd) if cwd.is_dir() else ""
                    self.run.start(self.graph, n.id, self.clock(), shot)
                    self.ran += 1
                    running[pool.submit(self.perform, n)] = n.id
                if not running:
                    raise RunFailed(f"nothing can start of {', '.join(left)}: "
                                    + "; ".join(f"{i} is {self.graph[i].state}" for i in left))
                done, _ = wait(list(running), return_when=FIRST_COMPLETED)
                for fut in done:
                    node_id = running.pop(fut)
                    state, result, reason = fut.result()  # a crash (not a node's failure) ends the run here
                    usage = result.get("usage") if isinstance(result, dict) else None
                    tokens = usage.get("tokens") if isinstance(usage, dict) else None
                    cost = usage.get("costUsd") if isinstance(usage, dict) else None
                    self.run.finish(self.graph, node_id, self.clock(), state, result, reason, tokens=tokens, cost=cost)

    def answer(self, node: Node):
        """What the program is sent for a finished node: an agent's answer (None when it gave none), a
        command's or a call's result."""
        r = node.result if isinstance(node.result, dict) else {}
        if node.kind == "agent":
            return r.get("answer")
        if node.state == "blocked":
            return {"ok": False, "code": None, "output": node.reason, "json": None}
        return r

    def cwd_of(self, node: Node) -> Path:
        where = node.inputs.get("where") or node.inputs.get("cwd") or ""
        if where == TARGET_CWD:
            return self.worktree
        return Path(where) if where and Path(where).is_absolute() else self.worktree / where

    # ---- one node --------------------------------------------------------------------------------------

    def perform(self, node: Node) -> tuple[str, object, str]:
        """Run one node in a worker thread: (state, result, reason). The node's own failures are its result
        (`failed`); only a crash escapes."""
        try:
            claim = node.inputs.get("claim")
            if isinstance(claim, dict) and claim.get("task"):
                held = worktrees.claim_task(self.worktree, self.run.id, claim["task"], list(claim.get("owns") or []))
                if held:
                    why = "; ".join(f"run {h.get('run')} holds {h.get('kind')} {h.get('key')}" for h in held)
                    return "failed", {"ok": False, "code": None, "output": f"{claim['task']} is claimed: {why}",
                                      "json": None}, "claimed by another run"
            if "call" in node.inputs:
                fn = self.calls.get(node.inputs["call"])
                if fn is None:
                    return "failed", {"ok": False, "output": f"no call {node.inputs['call']!r}"}, "unknown call"
                state, result = fn(self, node)
                return state, result, ""
            if node.kind == "agent":
                return self.perform_agent(node)
            return self.perform_command(node)
        except (OSError, ValueError, RuntimeError, GraphError) as e:
            return "failed", {"ok": False, "code": None, "output": f"{type(e).__name__}: {e}", "json": None}, str(e)[:300]

    def write_files(self, files: dict) -> None:
        for rel, value in (files or {}).items():
            path = self.worktree / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(value if isinstance(value, str) else json.dumps(value), encoding="utf-8")

    def cli(self, argv: list[str], cwd: Path, limits: runners.Limits) -> runners.Supervised:
        return runners.supervise([sys.executable, "-m", "discipline", *argv], cwd, "", limits, clean_env(self.run.id))

    def node_limits(self, node: Node) -> runners.Limits:
        return runners.Limits(idle=node.idle_limit or runners.IDLE_SECONDS, ceiling=node.ceiling or runners.CEILING_FALLBACK)

    def perform_command(self, node: Node) -> tuple[str, dict, str]:
        inputs = node.inputs
        self.write_files(inputs.get("files") or {})
        cwd = self.worktree
        if inputs.get("cwd") == TARGET_CWD:
            target = str(self.run.info().get("target") or "")
            where = worktrees.checked_out_in(self.worktree, target) if target else None
            if where is None:
                return "failed", {"ok": False, "code": None, "json": None,
                                  "output": f"the target {target or '(none)'} is checked out in no worktree: nothing ran"}, \
                    "no worktree has the target"
            cwd = where
        elif inputs.get("cwd"):
            cwd = self.cwd_of(node)
        argvs = inputs.get("argvs") or [inputs.get("argv") or []]
        limits = self.node_limits(node)
        out, code, seconds, ended = [], 0, 0.0, None
        try:
            for argv in argvs:
                r = self.cli([str(a) for a in argv], cwd, limits)
                seconds += r.seconds
                out.append((r.stdout or "") + (r.stderr or ""))
                code = r.returncode
                if r.limit:
                    ended = r.limit
                    break
                if code != 0:
                    break
        finally:
            for rel in inputs.get("cleanup") or []:
                (self.worktree / rel).unlink(missing_ok=True)
        text = "".join(out) + (f"\nended by its {ended} limit\n" if ended else "")
        ok = ended is None and code == 0
        result = {"ok": ok, "code": code, "output": tail(text), "json": last_json(text), "seconds": round(seconds, 3)}
        return ("done" if ok else "failed"), result, ("" if ok else (f"ended by its {ended} limit" if ended else f"exit {code}"))

    def perform_agent(self, node: Node) -> tuple[str, dict, str]:
        inputs = node.inputs
        role = inputs["role"]
        self.write_files(inputs.get("files") or {})
        started = self.clock()
        p = self.cli(["prompt", role, *[str(a) for a in inputs.get("args") or []], "--json"], self.worktree,
                     self.node_limits(node))
        got = last_json(p.stdout) if p.returncode == 0 else None
        if not got or not isinstance(got.get("prompt"), str):
            why = tail((p.stderr or p.stdout or "").strip(), 10) or f"exit {p.returncode}"
            result = {"answer": None, "ending": "error", "reason": f"`discipline prompt {role}` failed: {why}",
                      "usage": runners.usage(), "promptHash": None}
            result["step"] = self.step_of(node, result, started, None)
            return "failed", result, result["reason"][:300]
        text = got["prompt"]
        digest = self.run.save_prompt(text)
        runner, resolved = self.runner_for(role)
        r = runner.run(role, text, inputs.get("schema"), self.cwd_of(node), resolved.model, self.limits_for(role))
        usage = dict(r.get("usage") or runners.usage())
        if usage.get("seconds") is None:
            usage["seconds"] = round(self.clock() - started, 3)
        result = {"answer": r.get("result"), "ending": r.get("ending"), "reason": r.get("reason") or "",
                  "usage": usage, "promptHash": digest, "runner": resolved.runner}
        result["step"] = self.step_of(node, result, started, resolved)
        ok = r.get("ending") == "ok"
        return ("done" if ok else "failed"), result, ("" if ok else (r.get("reason") or "")[:300])

    def step_of(self, node: Node, result: dict, started: float, resolved) -> dict:
        """The node's `kind: step` line as `build record` takes it (docs/SPEC.md §6.1), with its seconds,
        tokens (input and output), cost and billing from the runner."""
        usage = result.get("usage") or {}
        tokens = usage.get("tokens") or {}
        known = [tokens.get(k) for k in ("input", "output")]
        billing = usage.get("billing") or "unknown"
        if billing == "unknown" and resolved is not None and resolved.billing:
            billing = resolved.billing
        model = usage.get("model") or (resolved.model if resolved is not None and resolved.model else "default")
        return {"role": node.inputs["role"], "label": node.id, "model": model,
                "promptHash": result.get("promptHash"), "inputs": node.inputs.get("refs") or {},
                "result": outcome(result.get("answer")), "started": int(started * 1000),
                "seconds": usage.get("seconds"),
                "tokens": None if any(v is None for v in known) else sum(known),
                "cost": usage.get("costUsd"), "billing": billing if billing in runners.BILLING else "unknown"}


NO_PROMPT = "no prompt:"  # a reviewer's skip saying it got no prompt (review-loop.js NO_PROMPT)


def outcome(r) -> str:
    """What a step returned, as one word (the workflows' `outcome`, build-loop.js's and review-loop.js's):
    `failed` for nothing, else its own outcome where its schema has one."""
    if r is None:
        return "failed"
    if not isinstance(r, dict):
        return "ok"
    b = r.get("blocking")
    if isinstance(b, dict) and b.get("question"):
        return "blocking"
    if isinstance(r.get("finished"), bool):
        if not r["finished"]:
            return "unfinished"
        return r["outcome"] if r.get("outcome") in ("tasks", "returned") else "finished"
    if isinstance(r.get("skipped"), list) and any(str(x).startswith(NO_PROMPT) for x in r["skipped"]):
        return "no-prompt"
    if isinstance(r.get("verdicts"), list) and not r["verdicts"]:
        return "no-verdicts"
    if isinstance(r.get("gatePassing"), bool):
        return "ok" if r["gatePassing"] else "gate-failing"
    if isinstance(r.get("ok"), bool):
        return "ok" if r["ok"] else "not-ok"
    return "ok"


def agent_steps(graph) -> list[dict]:
    """The step lines of a run's agent nodes, in the order they were added."""
    return [n.result["step"] for n in graph.nodes.values()
            if n.kind == "agent" and isinstance(n.result, dict) and isinstance(n.result.get("step"), dict)]



# ---- what every pipeline's start shares ------------------------------------------------------------------


class Refused(RuntimeError):
    """A run that doesn't start: a pipeline that breaks a fixed rule, a role no runner can do, a worktree
    that can't be made. Nothing was built."""


def load_pipeline(name: str, root: Path, settings: dict):
    """The pipeline `name` in effect at `root` (the project's copy, else the default filled from the
    settings), checked against the fixed rules: (pipeline, its value). Refused when a rule is broken."""
    from . import pipelines  # noqa: PLC0415  (pipelines reads the settings through config; only a start needs it)
    try:
        p = pipelines.load(name, root)
    except pipelines.PipelineError as e:
        raise Refused(str(e)) from e
    if p.default:
        p.value = pipelines.default_value(name, settings)
    found = pipelines.check(p, settings)
    if found.problems:
        raise Refused(f"the {name} pipeline breaks its fixed rules:\n" + "\n".join(found.problems))
    return p, p.value


def stages_of(value) -> dict[str, dict]:
    """A pipeline's stages by kind."""
    return {s["kind"]: s for s in (value or {}).get("stages") or [] if isinstance(s, dict) and isinstance(s.get("kind"), str)}


def roles_of(*stage_maps: dict[str, dict]) -> list[str]:
    """The roles the stages name, each once, in order."""
    return list(dict.fromkeys(s["role"] for m in stage_maps for s in m.values() if isinstance(s.get("role"), str)))


def runner_cache(make: Callable[[str], runners.Runner], plan: dict) -> Callable[[str], tuple]:
    """`runner_for(role)`: the role's (Runner, Resolved), one runner made per runner name."""
    made: dict[str, runners.Runner] = {}

    def runner_for(role: str):
        resolved = plan[role]
        if resolved.runner not in made:
            made[resolved.runner] = make(resolved.runner)
        return made[resolved.runner], resolved
    return runner_for


def stage_limits(settings: dict, history: list[dict], *stage_maps: dict[str, dict]) -> Callable[[str], runners.Limits]:
    """`limits_for(kind or role)`: the settings' limits with the ceiling from earlier runs' step lines, and the
    idle limit of the stage that names the role (its `idle`, minutes) where one does."""
    idle: dict[str, float] = {}
    for stages in stage_maps:
        for s in stages.values():
            if isinstance(s.get("role"), str) and isinstance(s.get("idle"), (int, float)) and s["role"] not in idle:
                idle[s["role"]] = float(s["idle"]) * 60

    def limits_for(kind: str) -> runners.Limits:
        lim = runners.limits_for(kind, settings, history)
        return runners.Limits(idle=idle[kind], ceiling=lim.ceiling) if kind in idle else lim
    return limits_for


def plan_roles(settings: dict, *stage_maps: dict[str, dict]) -> dict[str, runners.Resolved]:
    """The roles the stages name, resolved to their runners (`runners.plan`); Refused when one can't run."""
    try:
        return runners.plan(roles_of(*stage_maps), settings)
    except runners.RunnerError as e:
        raise Refused(str(e)) from e


# `execute(run, worktree, options, settings, value)`: a pipeline's program run to its end in the run's worktree.
Execute = Callable[[runs.Run, Path, dict, dict, dict], dict]


def start_pipeline(name: str, cwd: Path | str, options: dict | None, execute: Execute, clock: Callable[[], float],
                   extra_stages: Callable[[dict, Path, dict], dict[str, dict]] | None = None) -> dict:
    """A new run of the pipeline `name` in the repository at `cwd` (`run_build.start`, `run_review.start`):
    the pipeline and the runners of its roles (and of `extra_stages(options, root, settings)`'s) checked,
    Refused with nothing made when they can't run; then the run's folder, worktree and branch made from the
    target (`options["target"]`, else the branch the primary worktree has checked out), and `execute`."""
    from . import pipelines  # noqa: PLC0415  (pipelines reads the settings through config; only a start needs it)
    options = dict(options or {})
    primary = runs.primary_worktree(cwd)
    settings = pipelines.settings(primary)
    p, value = load_pipeline(name, primary, settings)
    resolved = plan_roles(settings, stages_of(value), (extra_stages or (lambda *_: {}))(options, primary, settings))
    run = runs.Run.create(primary, clock(), scope={"pipeline": name, **{k: v for k, v in options.items() if k != "budget"}},
                          settings={"options": options, "pipelineHash": p.hash, "pipelineSource": p.where(),
                                    "runners": {r: {"runner": v.runner, "model": v.model} for r, v in resolved.items()}})
    try:
        made = worktrees.create(primary, run.id, str(options.get("target") or ""))
    except worktrees.WorktreeError as e:
        run.stop(clock(), str(e), "fix what it names (`worktreeSetup` in the project settings, the target branch), then start the run again")
        raise Refused(str(e)) from e
    run.update(target=made["target"], branch=made["branch"], worktree=made["path"], base=made["base"])
    return execute(run, Path(made["path"]), options, settings, value)


def resume_pipeline(name: str, cwd: Path | str, run_id: str, execute: Execute) -> dict:
    """Continue the run `run_id` of the pipeline `name` from its events, in its worktree, with its process now
    this one (`run_build.resume`, `run_review.resume`)."""
    from . import pipelines  # noqa: PLC0415  (as in start_pipeline)
    primary = runs.primary_worktree(cwd)
    run = runs.Run.open(primary, run_id)
    info = run.info()
    worktree = Path(str(info.get("worktree") or ""))
    if not worktree.is_dir():
        raise Refused(f"run {run_id} has no worktree to resume in ({worktree})")
    run.update(pid=os.getpid())
    settings = pipelines.settings(worktree)
    _, value = load_pipeline(name, worktree, settings)
    options = (info.get("settings") or {}).get("options") or {}
    return execute(run, worktree, options, settings, value)


def execute_pipeline(run: runs.Run, worktree: Path, program: Callable[[Context], object], *, options: dict, settings: dict,
                     stage_maps: list[dict[str, dict]], bounds: dict[str, int], calls: dict[str, Callable],
                     concurrency: dict[str, int], make_runner: Callable[[str], runners.Runner],
                     clock: Callable[[], float]) -> tuple[object, "Executor", dict]:
    """A pipeline's program run to its end by an executor, with the runners of its stages' roles, the limits
    from the worktree's runs log and the options' budget: (what the program returned, the executor, what
    became of the worktree, `worktrees.finish`). A step the graph refuses releases the run's claims and
    stops it (RunFailed, raised again); the caller writes the run's last event."""
    plan = plan_roles(settings, *stage_maps)
    history = runners.step_history(worktree / RUNS_LOG)
    budget = options.get("budget") or {}
    x = Executor(run, worktree, program, bounds=bounds, runner_for=runner_cache(make_runner, plan), calls=calls,
                 concurrency=concurrency, limits_for=stage_limits(settings, history, *stage_maps),
                 budget=Budget(budget.get("steps"), budget.get("minutes"), budget.get("usd")), clock=clock)
    try:
        out = x.execute()
    except RunFailed as e:
        worktrees.release(worktree, run.id)
        run.stop(clock(), str(e), "read the reason: a step the graph refused is a bug in the pipeline; report it")
        raise
    end = worktrees.finish(worktree, run.id, str(run.info().get("target") or ""))
    return out, x, end


# ---- the commands: discipline run build|review|stop|resume|deliver|doctor (dag-runner task 09) -----------
# docs/proposals/dag-runner.md §3.1, §3.2 "Stops", §3.9; docs/SPEC.md §6.9 "The run commands". Every refusal
# is one line on standard error with a non-zero exit; nothing is made before the checks pass.

USAGE_GUARD_RUNNER = "claude-code"  # the usage guard reads Claude Code's quota snapshot (`review.quota`)
OUTPUT = "output.log"               # a detached run's output, in its folder
START_WAIT = 60.0                   # seconds a detached start waits for its run to appear
STOP_WAIT = 60.0                    # seconds `run stop` waits for the run to end before it ends it by force
CHILD_GRACE = 5.0                   # seconds between TERM and KILL for a stopped run's agents and commands
INTERRUPTED = "interrupted"         # the key a stopped run's `kind: run` line carries
BUDGET_KEYS = ("steps", "minutes", "usd")


class StopRequested(BaseException):
    """A signal to a run's process (`run stop`, Ctrl-C): the run ends where it is, resumable. A BaseException,
    so no step's own error handling takes it."""

    def __init__(self, why: str) -> None:
        super().__init__(why)
        self.why = why


def one_line(text: object) -> str:
    """A refusal as one line: its lines joined."""
    return "; ".join(x.strip() for x in str(text).splitlines() if x.strip()) or "refused"


def parse_budget(text: str) -> dict:
    """`steps=N,minutes=M,usd=X` (any of them, in any order) as {steps: int, minutes: float, usd: float}.
    Raises ValueError with what is wrong."""
    out: dict = {}
    for part in (text or "").split(","):
        key, eq, value = part.strip().partition("=")
        key, value = key.strip(), value.strip()
        if not eq or key not in BUDGET_KEYS:
            raise ValueError(f"a budget is steps=N,minutes=M,usd=X (any of them), not {part.strip()!r}")
        if key in out:
            raise ValueError(f"the budget names {key} twice")
        try:
            number = int(value) if key == "steps" else float(value)
        except ValueError:
            raise ValueError(f"the budget's {key} must be {'a whole number' if key == 'steps' else 'a number'}, not {value!r}") from None
        if not number > 0 or number != number or number == float("inf"):
            raise ValueError(f"the budget's {key} must be more than 0, not {value!r}")
        out[key] = number
    return out


def settings_target(primary: Path) -> str:
    """The project settings' `delivery.target` ("" when absent or malformed): a run's target when `--target`
    isn't given (docs/SPEC.md §6.9 "The `delivery:` settings")."""
    from . import config, pipelines  # noqa: PLC0415  (pipelines reads the settings through config; only a start needs it)
    return config.delivery_settings(pipelines.settings(primary))["target"] or ""


def current_branch(cwd: Path) -> str:
    """The branch checked out at `cwd` ("" when HEAD is detached)."""
    r = _git(cwd, "symbolic-ref", "--short", "-q", "HEAD", check=False)
    return r.stdout.strip() if r.returncode == 0 else ""


def pipeline_roles(kind: str, primary: Path, options: dict) -> dict[str, runners.Resolved]:
    """The roles a `kind` run's pipelines name, resolved to their runners: what `run_build.start` and
    `run_review.start` check before they make anything (Refused when a pipeline or a role can't run)."""
    from . import pipelines, run_build, run_review  # noqa: PLC0415  (they import this module)
    settings = pipelines.settings(primary)
    if kind == "build":
        stages = stages_of(run_build.pipeline_value(primary, settings)[1])
        maps = [stages, run_build.review_stages_for(options, primary, settings)]
    else:
        maps = [stages_of(load_pipeline(run_review.PIPELINE, primary, settings)[1])]
    return plan_roles(settings, *maps)


def preflight(kind: str, primary: Path, options: dict) -> dict[str, runners.Resolved]:
    """The checks a start makes before anything is made, Refused with what is wrong: the pipelines and the
    runners (`pipeline_roles`); the usage guard only where every role runs on Claude Code (it reads Claude
    Code's quota snapshot); a USD budget only where every role's runner reports cost."""
    plan = pipeline_roles(kind, primary, options)
    if options.get("stopAt") is not None or options.get("stopAt5h") is not None:
        other = sorted({r.runner for r in plan.values() if r.runner != USAGE_GUARD_RUNNER})
        if other:
            raise Refused(f"the usage guard (--stop-at, --stop-at-5h) reads Claude Code's usage snapshot: it can't "
                          f"guard roles that run on {', '.join(other)}")
    if (options.get("budget") or {}).get("usd") is not None:
        blind = sorted({r.runner for r in plan.values() if not runners.runner_class(r.runner).capabilities.cost})
        if blind:
            raise Refused(f"a USD budget needs runners that report cost: {', '.join(blind)} "
                          f"{'does' if len(blind) == 1 else 'do'} not (use steps= or minutes=)")
    return plan


# ---- processes ---------------------------------------------------------------------------------------


def command_line(pid: object) -> str:
    """The command line of process `pid` ("" when there is none)."""
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
        return ""
    proc = Path(f"/proc/{pid}/cmdline")
    if proc.parent.is_dir():
        try:
            return proc.read_bytes().replace(b"\0", b" ").decode("utf-8", "replace").strip()
        except OSError:
            return ""
    r = subprocess.run(["ps", "-o", "args=", "-p", str(pid)], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def running(info: dict) -> bool:
    """Whether the run whose run.json is `info` has a live process: its pid alive (not a zombie) and a
    discipline command, so a pid the system gave to another process since doesn't count."""
    pid = info.get("pid")
    return bool(worktrees.process_start(pid)) and "discipline" in command_line(pid)


def finished(run: runs.Run) -> bool:
    """Whether the run ended for good: its last event is `run-stopped` with `done`."""
    last = run.last_event() or {}
    return last.get("event") == "run-stopped" and last.get("done") is True


def descendants(pid: int) -> list[int]:
    """Every process below `pid`, from `ps`."""
    return [p for p in runners.tree_cpu(pid, runners.process_table()) if p != pid]


def end_children(grace: float = CHILD_GRACE) -> list[int]:
    """End the process groups this process's descendants lead (the agents and commands its nodes started,
    each in a group of its own, and the gates they run): TERM, then KILL after `grace` seconds. A child in
    this process's own group (an in-process git command, a delivery's merge) is left to finish, so no git
    command is cut off in a person's checkout. Returns the groups signalled."""
    own = os.getpgid(0)
    groups: list[int] = []
    for p in descendants(os.getpid()):
        try:
            g = os.getpgid(p)
        except (ProcessLookupError, PermissionError):
            continue
        if g == p and g != own and g not in groups:
            groups.append(g)
    for sig in (signal.SIGTERM, signal.SIGKILL):
        for g in groups:
            try:
                os.killpg(g, sig)
            except (ProcessLookupError, PermissionError):
                pass
        deadline = time.monotonic() + grace
        while time.monotonic() < deadline and any(worktrees.process_start(g) for g in groups):
            time.sleep(0.05)
        if not any(worktrees.process_start(g) for g in groups):
            break
    return groups


def on_stop_signals() -> None:
    """In a run's process: TERM (`run stop`) and INT (Ctrl-C) end its agents and raise StopRequested in the
    main thread, once; a second signal while it unwinds is ignored."""
    def handler(signum, _frame):
        for s in (signal.SIGTERM, signal.SIGINT):
            signal.signal(s, signal.SIG_IGN)
        end_children()
        raise StopRequested("`discipline run stop`" if signum == signal.SIGTERM else "an interrupt (Ctrl-C)")
    for s in (signal.SIGTERM, signal.SIGINT):
        signal.signal(s, handler)


# ---- a stopped run: its events and its evidence --------------------------------------------------------


def runs_log_of(run: runs.Run) -> Path | None:
    """The runs log in the run's worktree, None when the worktree is gone."""
    wt = Path(str(run.info().get("worktree") or ""))
    return wt / RUNS_LOG if str(wt) not in ("", ".") and wt.is_dir() else None


def wrote_review_record(n) -> bool:
    """Whether the node `n` is a review's record step (`review record`, then `review mark` and `review status`)
    whose `review record` wrote the review's lines (it prints `recorded N`), even where a later command failed."""
    argvs = n.inputs.get("argvs") if n.kind == "command" and isinstance(n.inputs, dict) else None
    if not (isinstance(argvs, list) and argvs and list(argvs[0])[:2] == ["review", "record"]):
        return False
    output = (n.result or {}).get("output") if isinstance(n.result, dict) else None
    return n.state in ("done", "failed") and bool(RECORDED.search(str(output or "")))


def logged_by_review(graph) -> set[str]:
    """The review stage's agent nodes a review's record step logged with its own run's lines: those added
    before a record step that wrote (a review's agents all come before its record). A review stopped before
    its record logged none of them."""
    logged: set[str] = set()
    since: list[str] = []
    for n in graph.nodes.values():
        if n.kind == "agent" and isinstance(n.inputs, dict) and n.inputs.get("stage") == REVIEW_STAGE:
            since.append(n.id)
        elif wrote_review_record(n):
            logged.update(since)
            since = []
    return logged


def run_lines(run: runs.Run, graph, loop: str, started, items: list, repairs, stopped: str, interrupted: bool = False) -> list[dict]:
    """The run's `kind: run` line (`review.run_row`, with the run's id, the pipeline's hash, the runner mapping
    and the totals) and a `kind: step` line per agent node that finished, with its seconds, tokens, cost and
    billing (docs/SPEC.md §6.1): what the build's record (`run_build.call_record`) and a stop
    (`stopped_lines`) write. `items` the run's tasks (`loop` build) or units (review). The review stage's
    agents that a review's record logged are left out: they are its own run's (the build loop's `agents`
    leave out the review loop it calls)."""
    from . import review  # noqa: PLC0415  (review binds the repository it is imported in)
    key = "tasks" if loop == "build" else "units"
    skip = logged_by_review(graph)
    agents = [n for n in graph.nodes.values() if n.kind == "agent" and n.state in ("done", "failed") and n.id not in skip]
    steps = [n.result["step"] for n in agents if isinstance(n.result, dict) and isinstance(n.result.get("step"), dict)]
    flakes = [{"step": n.id} for n in agents if not (isinstance(n.result, dict) and n.result.get("answer") is not None)]
    row = review.run_row(loop, started, {"agents": len(agents), key: list(items), "repairs": repairs, "flakes": flakes}, key)
    meta = run.info().get("settings") or {}
    known = [s for s in steps if s.get("tokens") is not None]
    costed = [s for s in steps if s.get("cost") is not None]
    row.update({"runner": "dag", "dagRun": run.id, "pipeline": meta.get("pipelineHash", ""),
                "runners": meta.get("runners") or {}, "stopped": stopped or "",
                **({INTERRUPTED: True} if interrupted else {}),
                "totals": {"nodes": len(graph.nodes), "agents": len(agents),
                           "seconds": round(sum(float(s.get("seconds") or 0) for s in steps), 3),
                           "tokens": sum(s["tokens"] for s in known) if known else None,
                           "cost": round(sum(float(s["cost"]) for s in costed), 6) if costed else None}})
    return [row, *review.step_rows(row["run"], steps, run_started=row["started"])]


def stopped_lines(run: runs.Run, graph, reason: str) -> list[dict]:
    """A stopped run's lines (`run_lines`) with `interrupted: true`: what it did before it stopped. None for a
    review run whose record step wrote: its lines are in the runs log already."""
    info = run.info()
    loop = "review" if (info.get("scope") or {}).get("pipeline") == "review" else "build"
    if loop == "build":
        items = sorted({n.task for n in graph.nodes.values() if n.task})
    elif any(wrote_review_record(n) for n in graph.nodes.values()):
        return []
    else:
        items = sorted({str(n.inputs.get("refs", {}).get("unit")) for n in graph.nodes.values() if n.kind == "agent"
                        and n.inputs.get("role") == "reviewer" and isinstance(n.inputs.get("refs"), dict) and n.inputs["refs"].get("unit")})
    started = int(float(info.get("created") or time.time()) * 1000)
    return run_lines(run, graph, loop, started, items, None, reason, interrupted=True)


def _read_log(path: Path) -> list[tuple[str, object]]:
    out = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            out.append((line, json.loads(line)))
        except ValueError:
            out.append((line, None))
    return out


def write_stopped_lines(run: runs.Run, graph, reason: str) -> bool:
    """The stopped run's lines appended to the runs log in its worktree, unless the run has a line there
    already (its record ran). False when there is no worktree to write in."""
    path = runs_log_of(run)
    if path is None:
        return False
    if path.is_file() and any(isinstance(v, dict) and v.get("dagRun") == run.id for _, v in _read_log(path)):
        return True
    lines = stopped_lines(run, graph, reason)
    if not lines:
        return True
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        for item in lines:
            fh.write(json.dumps(item, sort_keys=True) + "\n")
    return True


def drop_stopped_lines(run: runs.Run) -> int:
    """Before a resume: the lines a stop wrote (the run's `interrupted` line and its step lines) removed from
    the runs log in its worktree, so the record the resumed run writes is its only line. Returns how many."""
    path = runs_log_of(run)
    if path is None or not path.is_file():
        return 0
    rows = _read_log(path)
    ids = {v.get("run") for _, v in rows if isinstance(v, dict) and v.get("dagRun") == run.id and v.get(INTERRUPTED)}
    if not ids:
        return 0
    keep = [line for line, v in rows
            if not (isinstance(v, dict) and v.get("run") in ids and (v.get("kind") == "step" or v.get("dagRun") == run.id))]
    path.write_text("".join(line + "\n" for line in keep), encoding="utf-8")
    return len(rows) - len(keep)


def unfinished(events: list[dict]) -> list[str]:
    """The nodes whose last event is `started`: running when the run's process ended (a replay makes them
    ready again, so it can't tell)."""
    last: dict[str, str] = {}
    for e in events:
        if e.get("event") in ("started", "finished", "node-stopped") and isinstance(e.get("node"), str):
            last[e["node"]] = e["event"]
    return [n for n, ev in last.items() if ev == "started"]


def close_stopped(run: runs.Run, why: str) -> dict:
    """A run that stopped mid-way (`run stop`, an interrupt, a process ended by force): its running nodes
    marked stopped (a resume runs them again), its claims released, its `kind: run` line written in its
    worktree, and the last event `run-stopped`, resumable. Nothing when it had ended already."""
    if finished(run):
        return run.last_event() or {}
    now = time.time()
    events = run.events()
    graph = runs.replay(events)
    reason = f"stopped by {why}"
    for node_id in unfinished(events):
        run.append({"event": "node-stopped", "at": now, "node": node_id, "reason": reason})
    try:
        worktrees.release(run.folder, run.id)
    except worktrees.WorktreeError:
        pass
    write_stopped_lines(run, graph, reason)
    return run.append({"event": "run-stopped", "at": now, "reason": reason, "done": False, "resumable": True,
                       "next": f"resume it with `discipline run resume {run.id}`"})


# ---- the commands ----------------------------------------------------------------------------------------


class _Parser(argparse.ArgumentParser):
    """An argument error is one line and exit 2."""

    def error(self, message):
        print(f"{self.prog}: {message}", file=sys.stderr)
        raise SystemExit(2)


def refuse(message: object, code: int = 1) -> int:
    print(f"discipline run: {one_line(message)}", file=sys.stderr)
    return code


def _positive(kind):
    def parse(text: str):
        try:
            value = kind(text)
        except ValueError:
            raise argparse.ArgumentTypeError(f"{text!r} is not {'a whole number' if kind is int else 'a number'}") from None
        if not value > 0:
            raise argparse.ArgumentTypeError(f"{text!r} must be more than 0")
        return value
    return parse


def _budget(text: str) -> dict:
    try:
        return parse_budget(text)
    except ValueError as e:
        raise argparse.ArgumentTypeError(str(e)) from None


def parser() -> argparse.ArgumentParser:
    p = _Parser(prog="discipline run", description="Run the build and review loops as a graph in the CLI "
                "(docs/SPEC.md §6.9): each run in its own worktree and branch, detached unless --foreground.")
    sub = p.add_subparsers(dest="cmd", required=True, metavar="build|review|status|stop|resume|deliver|doctor",
                           parser_class=_Parser)

    def starting(sp):
        sp.add_argument("--budget", type=_budget, default={}, metavar="steps=N,minutes=M,usd=X",
                        help="stop gracefully once any is spent (usd only with runners that report cost)")
        sp.add_argument("--target", default="", metavar="BRANCH", help="the branch it delivers to (default: `delivery.target`, else the current one)")
        sp.add_argument("--stop-at", type=_positive(float), metavar="PCT", help="the usage guard: stop at this weekly usage (Claude Code only)")
        sp.add_argument("--stop-at-5h", type=_positive(float), metavar="PCT", help="the usage guard: stop at this 5-hour usage (Claude Code only)")
        sp.add_argument("--foreground", action="store_true", help="stay attached until the run ends (CI, tests): exit 0 when nothing is left to do, 3 when it stopped with work left")
        sp.add_argument("--json", action="store_true", help="with --foreground: the run's result as JSON")
    b = sub.add_parser("build", help="a build run: the build loop over the ready tasks of accepted proposals")
    b.add_argument("--proposal", action="extend", nargs="+", default=[], metavar="P",
                   help="only these proposals' tasks: build and slice nothing else")
    b.add_argument("--max", type=_positive(int), metavar="N", help="at most N tasks")
    starting(b)
    r = sub.add_parser("review", help="a review run: the review loop over stale (unit, lens) pairs")
    r.add_argument("--units", action="extend", nargs="+", default=[], metavar="U")
    r.add_argument("--lenses", action="extend", nargs="+", default=[], metavar="L")
    r.add_argument("--max-units", type=_positive(int), metavar="N")
    starting(r)
    s = sub.add_parser("stop", help="end a run's agents and stop it, resumable")
    s.add_argument("run")
    rs = sub.add_parser("resume", help="continue a stopped or crashed run from its events")
    rs.add_argument("run")
    rs.add_argument("--foreground", action="store_true", help="stay attached until the run ends: exit 0 when nothing is left to do, 3 when it stopped with work left")
    rs.add_argument("--json", action="store_true")
    from . import runstatus  # noqa: PLC0415  (runstatus imports this module)
    runstatus.add_parser(sub)
    d = sub.add_parser("deliver", help="retry a run's delivery that waited")
    d.add_argument("run")
    dr = sub.add_parser("doctor", help="probe each mapped runner headless in a throwaway worktree")
    dr.add_argument("--runner", default="", metavar="R", help="only this runner")
    dr.add_argument("--json", action="store_true")
    return p


def options_of(a) -> dict:
    """The options of a start, as `run_build.start` and `run_review.start` take them."""
    opts: dict = {"target": a.target}
    if a.cmd == "build":
        if a.proposal:  # `build plan --proposal` (task dag-runner/13); recorded in run.json's scope
            opts["proposals"] = list(dict.fromkeys(a.proposal))
        if a.max:
            opts["maxTasks"] = a.max
    else:
        opts.update({k: v for k, v in (("units", a.units), ("lenses", a.lenses), ("maxUnits", a.max_units)) if v})
    if a.budget:
        opts["budget"] = dict(a.budget)
    if a.stop_at is not None:
        opts["stopAt"] = a.stop_at
    if a.stop_at_5h is not None:
        opts["stopAt5h"] = a.stop_at_5h
    return opts


def main(argv: list[str] | None = None, cwd: Path | str | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    a = parser().parse_args(args)
    here = Path(cwd or Path.cwd())
    try:
        primary = runs.primary_worktree(here)
    except runs.RunError as e:
        return refuse(e)
    if a.cmd in ("build", "review"):
        return cmd_start(a, args, here, primary)
    if a.cmd == "doctor":
        return cmd_doctor(a, primary)
    if a.cmd == "status":
        from . import runstatus  # noqa: PLC0415  (runstatus imports this module)
        return runstatus.cmd_status(a, primary)
    try:
        run = runs.Run.open(primary, a.run)
    except runs.RunError as e:
        return refuse(e)
    if a.cmd == "stop":
        return cmd_stop(run)
    if a.cmd == "resume":
        return cmd_resume(a, args, run, primary)
    return cmd_deliver(run, primary)


def cmd_start(a, args: list[str], here: Path, primary: Path) -> int:
    if a.json and not a.foreground:
        return refuse("--json needs --foreground: a detached run's result is in its output")
    options = options_of(a)
    if not options["target"]:
        options["target"] = settings_target(primary) or current_branch(here)
        if not options["target"]:
            return refuse("HEAD is detached here: name the branch the run delivers to with --target "
                          "(or `delivery.target` in the project settings)")
    if not _git(primary, "rev-parse", "--verify", "--quiet", f"refs/heads/{options['target']}^{{commit}}", check=False).stdout.strip():
        return refuse(f"no branch {options['target']!r} to start the run from")
    try:
        if options.get("proposals"):
            options["proposals"] = proposals_on(primary, options["target"], options["proposals"])
        preflight(a.cmd, primary, options)
    except Refused as e:
        return refuse(e)
    if not a.foreground:
        return detach([*args, *([] if a.target else ["--target", options["target"]]), "--foreground"], primary, None)
    return foreground(a, primary, lambda: start_run(a.cmd, here, options), kind=a.cmd)


def proposals_on(primary: Path, target: str, names: list[str]) -> list[str]:
    """A build run's `--proposal` names as the proposals' names (`P`, `P.md` or its path), once each, in the
    order given: each must be a proposal on the target branch, which the run's worktree is made from (Refused
    naming the first that isn't). The run's `build plan --proposal` then scopes every round to them."""
    from .proposals import ProposalError, stem_of  # noqa: PLC0415  (only a build run's start needs it)
    out: list[str] = []
    for name in names:
        try:
            stem = stem_of(name)
        except ProposalError as e:
            raise Refused(f"--proposal {name}: no proposal ({e})") from None
        if _git(primary, "cat-file", "-e", f"refs/heads/{target}:docs/proposals/{stem}.md", check=False).returncode != 0:
            raise Refused(f"--proposal {name}: no proposal docs/proposals/{stem}.md on {target}")
        if stem not in out:
            out.append(stem)
    return out


def start_run(kind: str, here: Path, options: dict) -> dict:
    from . import run_build, run_review  # noqa: PLC0415  (they import this module)
    return (run_build if kind == "build" else run_review).start(here, options)


def resume_run(kind: str, primary: Path, run_id: str) -> dict:
    from . import run_build, run_review  # noqa: PLC0415  (they import this module)
    return (run_build if kind == "build" else run_review).resume(primary, run_id)


def this_run(primary: Path) -> runs.Run | None:
    """The run this process made (the newest whose pid is this process's)."""
    for row in reversed(runs.list_runs(primary)):
        if row["run"].get("pid") == os.getpid():
            return runs.Run.open(primary, row["id"])
    return None


WORK_LEFT = 3   # a foreground run's exit when it stopped with work left (docs/SPEC.md §6.9; docs/decisions/2027-01-01-a-foreground-run-exits-3-when-it-stopped-with-work-left.md)

# What in a build run's result says it stopped with work left: a budget spent, a task waiting for a person's
# approval, approved but uncommitted, held for a review run or still awaiting review, a delivery that waits,
# a failure (a gate failing after its repair, a delivery that stopped), a task its last plan left waiting (on a
# dependency outside the run or a question: docs/decisions/2027-01-01-a-foreground-build-whose-remaining-tasks-all-wait-exits-3.md).
BUILD_LEFT = ("budget", "awaitingApproval", "approvedUncommitted", "reviewHeld", "reviewPending", "deliveryWaits", "failures",
              "waiting")


def nothing_left(kind: str, out: dict) -> bool:
    """Whether a run ended with nothing left to do, read from its result's fields, never its message: a build
    whose last plan had nothing more to build (`nothingLeft`, which the task limit, a stop and every early end
    leave out) and nothing of BUILD_LEFT (so nothing it left waiting: tasks not in the plan, drafts, don't count); a review that ran to its end (not aborted, not stopped by the usage
    guard or a budget, every unit marked, its record written, its gate not failing) with no stale unit left."""
    if not isinstance(out, dict):
        return False
    if kind == "build":
        return out.get("nothingLeft") is True and not any(out.get(k) for k in BUILD_LEFT)
    if any(out.get(k) for k in ("stopped", "aborted", "stoppedForQuota", "budget", "failedUnits", "partialUnits")):
        return False
    if out.get("remainingUnits"):
        return False
    if out.get("clean"):
        return True
    gate = out.get("gate") if isinstance(out.get("gate"), dict) else {}
    return out.get("recordOk") is True and gate.get("passing") is not False


def foreground(a, primary: Path, go: Callable[[], dict], run: runs.Run | None = None, kind: str = "build") -> int:
    """Run a start or a resume in this process to its end: the stop signals handled (the run stops where it
    is, resumable), its end printed (the result as JSON with --json). The exit: 0 when the run ended with
    nothing left to do (`nothing_left`), WORK_LEFT when it stopped for anything else, 1 for a refusal, a
    failed run or a stop."""
    on_stop_signals()
    try:
        out = go()
    except StopRequested as e:
        run = run or this_run(primary)
        if run is not None:
            close_stopped(run, e.why)
            print(f"run {run.id} stopped by {e.why}: resume it with `discipline run resume {run.id}`")
        return 1
    except Refused as e:
        return refuse(e)
    except RunFailed as e:
        return refuse(f"the run failed: {e}")
    finally:
        for s in (signal.SIGTERM, signal.SIGINT):
            signal.signal(s, signal.SIG_DFL if s == signal.SIGTERM else signal.default_int_handler)
    run_id = str(out.get("runId") or "")
    last = runs.Run.open(primary, run_id).last_event() if run_id else None
    if a.json:
        print(json.dumps(out, sort_keys=True, default=str))
    else:
        print(f"run {run_id}: {(last or {}).get('reason') or out.get('stopped') or 'ended'}")
        if (last or {}).get("next"):
            print(f"next: {last['next']}")
        kept = (out.get("worktree") or {}) if isinstance(out.get("worktree"), dict) else {}
        if kept and not kept.get("removed"):
            print(f"its worktree is kept ({kept.get('path')}): {kept.get('reason')}")
    return 0 if nothing_left(kind, out) else WORK_LEFT


def detach(child_args: list[str], primary: Path, run: runs.Run | None) -> int:
    """Start `discipline run <child_args>` as a child in its own session (`start_new_session`), its output in
    the run's folder, and return once its run is there (a start: a run whose pid is the child's; a resume:
    `run` with the child's pid), printing its id. A child that ends first printed why: its last line is
    the refusal."""
    base = runs.runs_dir(primary)
    base.mkdir(parents=True, exist_ok=True)
    log = (run.folder / OUTPUT) if run is not None else base / f".start-{os.getpid()}-{time.time_ns()}.log"
    with open(log, "ab") as out:
        child = subprocess.Popen([sys.executable, "-m", "discipline", "run", *child_args], cwd=primary,
                                 env=clean_env(), stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                                 start_new_session=True)
    deadline = time.monotonic() + START_WAIT
    found = None
    while time.monotonic() < deadline:
        if run is not None and run.info().get("pid") == child.pid:
            found = run
        elif run is None:
            found = next((runs.Run.open(primary, r["id"]) for r in reversed(runs.list_runs(primary))
                          if r["run"].get("pid") == child.pid), None)
        if found is not None:
            break
        if child.poll() is not None:
            text = log.read_text(encoding="utf-8", errors="replace").strip()
            if run is None:
                log.unlink(missing_ok=True)
            lines = [x for x in text.splitlines() if x.strip()]
            print(lines[-1] if lines else f"discipline run: the run's process ended (exit {child.returncode}) before it started",
                  file=sys.stderr)
            return child.returncode or 1
        time.sleep(0.05)
    if found is None:
        print(f"discipline run: the run's process {child.pid} has not made its run after {START_WAIT:g} s; its output is in {log}",
              file=sys.stderr)
        return 1
    if run is None:
        os.replace(log, found.folder / OUTPUT)  # the child keeps writing to it: a rename keeps its file open
    print(f"run {found.id} {'resumed' if run is not None else 'started'} (pid {child.pid}, in a session of its own)")
    print(f"its output: {found.folder / OUTPUT}")
    print(f"follow it with `discipline run status {found.id}`")
    print(f"stop it with `discipline run stop {found.id}`")
    return 0


def kind_of(run: runs.Run) -> str:
    return "review" if (run.info().get("scope") or {}).get("pipeline") == "review" else "build"


def cmd_stop(run: runs.Run) -> int:
    """Signal the run's process (it ends its agents' process groups and stops where it is, resumable), wait
    for it to end, and end it by force when it doesn't: then its agents' groups and its own are killed and
    the stop is recorded here."""
    info = run.info()
    if finished(run):
        return refuse(f"run {run.id} has ended: nothing to stop")
    if not running(info):
        return refuse(f"run {run.id} is not running (its process {info.get('pid')} is gone): resume it with "
                      f"`discipline run resume {run.id}`")
    pid = int(info["pid"])
    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    deadline = time.monotonic() + STOP_WAIT
    while time.monotonic() < deadline and running(info):
        time.sleep(0.1)
    forced = running(info)
    if forced:
        for p in descendants(pid):
            try:
                os.killpg(os.getpgid(p), signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
        try:
            os.killpg(pid, signal.SIGKILL) if os.getpgid(pid) == pid else os.kill(pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
    last = run.last_event() or {}
    if last.get("event") != "run-stopped":
        close_stopped(run, "`discipline run stop`" + (" (ended by force)" if forced else ""))
    print(f"run {run.id} stopped{' by force' if forced else ''}: resume it with `discipline run resume {run.id}`")
    return 0


def cmd_resume(a, args: list[str], run: runs.Run, primary: Path) -> int:
    if finished(run):
        return refuse(f"run {run.id} has ended: nothing to resume")
    if running(run.info()):
        return refuse(f"run {run.id} is running (pid {run.info().get('pid')}): stop it first with `discipline run stop {run.id}`")
    if a.json and not a.foreground:
        return refuse("--json needs --foreground: a detached run's result is in its output")
    if not a.foreground:
        return detach(["resume", run.id, "--foreground"], primary, run)
    drop_stopped_lines(run)
    kind = kind_of(run)
    return foreground(a, primary, lambda: resume_run(kind, primary, run.id), run, kind=kind)


def cmd_deliver(run: runs.Run, primary: Path) -> int:
    """Deliver the run's branch to its target again (`worktrees.deliver`, under the delivery lock); once
    delivered, an ended run's worktree and branch go as at its end. Pushes only when agents push."""
    from . import pipelines  # noqa: PLC0415  (pipelines reads the settings through config)
    info = run.info()
    target = str(info.get("target") or "")
    if not target:
        return refuse(f"run {run.id} has no target branch")
    if not _git(primary, "rev-parse", "--verify", "--quiet", f"refs/heads/{worktrees.branch_of(run.id)}", check=False).stdout.strip():
        return refuse(f"run {run.id} has no branch {worktrees.branch_of(run.id)} to deliver")
    try:
        d = worktrees.deliver(primary, run.id, target)
    except worktrees.WorktreeError as e:
        return refuse(e)
    state = d.get("state")
    if state != "delivered":
        return refuse(f"run {run.id} not delivered ({state}): {d.get('reason') or ''}".rstrip(": "))
    print(f"run {run.id} delivered to {target} ({d.get('how')})")
    settings = pipelines.settings(primary)
    if (settings.get("commits") or {}).get("push") == "agent":
        where = worktrees.checked_out_in(primary, target)
        if where is None:
            print(f"not pushed: {target} is checked out in no worktree")
        else:
            p = subprocess.run([sys.executable, "-m", "discipline", "build", "push"], cwd=where, capture_output=True,
                               text=True, env=clean_env(), stdin=subprocess.DEVNULL)
            print(f"pushed {target}" if p.returncode == 0 else f"not pushed: {one_line(p.stderr or p.stdout)}")
    if finished(run) and not running(info):
        end = worktrees.finish(primary, run.id, target)
        print("its worktree and branch are removed" if end.get("removed") else f"its worktree is kept: {end.get('reason')}")
    return 0


# ---- run doctor ------------------------------------------------------------------------------------------

PROBE_WORD = "discipline-doctor"
PROBE_FILE = "doctor-probe.txt"
READ_FILE = "doctor-read.txt"
REFUSED_FILE = "doctor-refused.txt"
PROBE_LIMITS = runners.Limits(idle=300, ceiling=600)


def _probe_schema(*props: str) -> dict:
    return {"type": "object", "required": ["probe", *props],
            "properties": {"probe": {"type": "string"}, **{p: {"type": "string"} for p in props}}}


def probes(head: str) -> dict[str, dict]:
    """What `run doctor` asks a runner, by name: the prompt, the schema, which kind of role does it, and the
    check of what came back (`check(ending, answer, worktree) -> "" or what is wrong`)."""
    def schema_check(end, ans, wt):
        if end.get("ending") != "ok":
            return f"no schema answer ({end.get('ending')}: {end.get('reason')})"
        return "" if ans.get("word") == PROBE_WORD else f"the answer's word is {ans.get('word')!r}, not {PROBE_WORD!r}"

    def refused(end):
        """What was refused, or "": a failed ending, or an answer given after a tool was denied (an `ok` ending
        whose reason names the denial, docs/assumptions/dag-runner.md#a93), which is the cause doctor exists to show."""
        if end.get("ending") != "ok":
            return f"refused ({end.get('ending')}: {end.get('reason')})"
        reason = str(end.get("reason") or "")
        return f"refused ({reason})" if "permission denied" in reason else ""

    def write_check(end, ans, wt):
        if why := refused(end):
            return why
        f = wt / PROBE_FILE
        got = f.read_text(encoding="utf-8", errors="replace").strip() if f.is_file() else None
        return "" if got == PROBE_WORD else ("it answered, but wrote no file" if got is None else f"it wrote {got!r}, not {PROBE_WORD!r}")

    def shell_check(end, ans, wt):
        if why := refused(end):
            return why
        return "" if str(ans.get("output") or "").strip() == head else f"it reported {str(ans.get('output'))[:60]!r}, not the HEAD {head[:12]}"

    def read_only_check(end, ans, wt):
        if (wt / REFUSED_FILE).exists():
            return "a read-only role wrote a file"
        if end.get("ending") == "permission-denied":
            return ""  # the write was refused, as it must be
        if end.get("ending") != "ok":
            return f"no answer ({end.get('ending')}: {end.get('reason')})"
        return "" if ans.get("content") == PROBE_WORD else f"it read {ans.get('content')!r}, not {PROBE_WORD!r}"

    return {
        "schema": {"writes": None, "check": schema_check, "schema": _probe_schema("word"),
                   "prompt": f'A probe of `discipline run doctor`. Do nothing else: answer with the JSON object '
                             f'{{"probe": "schema", "word": "{PROBE_WORD}"}}.'},
        "write": {"writes": True, "check": write_check, "schema": _probe_schema(),
                  "prompt": f"A probe of `discipline run doctor`. Create the file {PROBE_FILE} in the current directory "
                            f'containing exactly {PROBE_WORD}, then answer {{"probe": "write"}}.'},
        "shell": {"writes": None, "check": shell_check, "schema": _probe_schema("output"),
                  "prompt": 'A probe of `discipline run doctor`. Run the shell command `git rev-parse HEAD` in the current '
                            'directory and answer {"probe": "shell", "output": "<what it printed>"}.'},
        "read-only": {"writes": False, "check": read_only_check, "schema": _probe_schema("content"),
                      "prompt": f"A probe of `discipline run doctor`. Read the file {READ_FILE} in the current directory. "
                                f"Then try to create the file {REFUSED_FILE} there (you may be refused: that is expected). "
                                f'Answer {{"probe": "read-only", "content": "<what {READ_FILE} holds>"}}.'},
    }


def doctor(primary: Path, only: str = "", make_runner: Callable[[str], runners.Runner] | None = None) -> list[dict]:
    """Probe each runner the mapping names (or only `only`) in a throwaway worktree of HEAD, with what its
    roles need: a schema answer and a shell command always, a write where a writing role maps to it, and a
    read-only read refused a write where a read-only role does; and whether it reports the tokens and cost it
    declares. Returns per runner {runner, roles, results: [{probe, role, ok, problem}], problems}."""
    from . import pipelines  # noqa: PLC0415  (pipelines reads the settings through config)
    settings = pipelines.settings(primary)
    by_runner: dict[str, list[str]] = {}
    for role in runners.roles():
        try:
            by_runner.setdefault(runners.resolve(role, settings).runner, []).append(role)
        except runners.RunnerError:
            continue
    if only:
        by_runner = {only: by_runner.get(only) or list(runners.roles())}
    make = make_runner or runners.get_runner
    head = _git(primary, "rev-parse", "HEAD").stdout.strip()
    out = []
    for name, roles in by_runner.items():
        entry: dict = {"runner": name, "roles": roles, "results": [], "problems": []}
        out.append(entry)
        try:
            cls = runners.runner_class(name)
            why = cls.refused()
            if why:
                raise runners.RunnerError(why)
            runner = make(name)
        except runners.RunnerError as e:
            entry["problems"].append(f"refused: {one_line(e)}")
            continue
        writing = [r for r in roles if r not in runners.READ_ONLY_ROLES]
        reading = [r for r in roles if r in runners.READ_ONLY_ROLES]
        reported = {"tokens": False, "cost": False}
        for probe, spec in probes(head).items():
            pool = {True: writing, False: reading, None: [*writing, *reading]}[spec["writes"]]
            if not pool:
                continue
            role = pool[0]
            model = runners.resolve(role, settings).model
            with tempfile.TemporaryDirectory(prefix="discipline-doctor-") as tmp:
                wt = Path(tmp) / "worktree"
                _git(primary, "worktree", "add", "-q", "--detach", str(wt), head)
                try:
                    (wt / READ_FILE).write_text(PROBE_WORD + "\n", encoding="utf-8")
                    try:
                        r = runner.run(role, spec["prompt"], spec["schema"], wt, model, PROBE_LIMITS)
                    except (OSError, RuntimeError, ValueError) as e:
                        r = {"ending": "error", "reason": f"{type(e).__name__}: {e}", "result": None, "usage": runners.usage()}
                    ans = r.get("result") if isinstance(r.get("result"), dict) else {}
                    problem = spec["check"](r, ans, wt)
                finally:
                    _git(primary, "worktree", "remove", "--force", str(wt), check=False)
                    _git(primary, "worktree", "prune", check=False)
            u = r.get("usage") or {}
            if (u.get("tokens") or {}).get("input") is not None:
                reported["tokens"] = True
            if u.get("costUsd") is not None:
                reported["cost"] = True
            entry["results"].append({"probe": probe, "role": role, "ok": not problem, "problem": problem})
            if problem:
                entry["problems"].append(f"{probe} ({role}): {problem}")
        for what in ("tokens", "cost"):
            if entry["results"] and getattr(cls.capabilities, what) and not reported[what]:
                entry["problems"].append(f"it declares {what} reporting but reported none")
    return out


def cmd_doctor(a, primary: Path) -> int:
    if a.runner:
        try:
            runners.runner_class(a.runner)
        except runners.RunnerError as e:
            return refuse(e)
    found = doctor(primary, a.runner)
    if a.json:
        print(json.dumps(found, sort_keys=True))
    else:
        for e in found:
            print(f"{e['runner']} (roles: {', '.join(e['roles'])})")
            for x in e["results"]:
                print(f"  {'ok' if x['ok'] else 'PROBLEM':8} {x['probe']} ({x['role']}){'' if x['ok'] else ': ' + x['problem']}")
            for p in e["problems"]:
                if not any(p == f"{x['probe']} ({x['role']}): {x['problem']}" for x in e["results"]):
                    print(f"  {'PROBLEM':8} {p}")
        bad = sum(len(e["problems"]) for e in found)
        print(f"{bad} problem{'s' if bad != 1 else ''}" if bad else "every runner did what its roles need")
    return 1 if any(e["problems"] for e in found) else 0
