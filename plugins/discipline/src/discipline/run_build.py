"""The build pipeline of the DAG runner (docs/proposals/dag-runner.md §3.4, the build half; §3.6; §3.9;
docs/SPEC.md §6.9 "The build pipeline"): what `/discipline:build-loop` does, run by the executor (`run.py`)
in a worktree and branch of the run's own.

Every decision stays in the CLI commands the build loop calls (`build.py`, `tasks.py`): this module only
orders them, as `workflows/build-loop.js` does, and reads what they answer. The stages, in the pipeline's
order (`pipelines/build.yaml`): the answers (agent `answers`, optional); the slicing of accepted proposals
without tasks (`build prepare --slice`, agent `slicer`, `build integrate --slice`); the review and commit of
tasks built earlier (`pending`); `build plan`; per task `build prepare` (the task claimed for the run first),
agent `builder`, `build integrate`, `tasks built --strict [--affected]`, one `repairer` (and one widening of
its paths, `build widen`); when the batch closes, the review stage, then `build commit [--reviewed]` with
the one batch repair (`build repair`, agent `batch-repairer`), the delivery of the commit to the target
(`worktrees.deliver`), `build push` only when `commits.push` is `agent`; and the run's record. With
`delivery.unit: proposal` (the `deliver` stage's `unit`), the run builds one proposal on its branch
(`worktrees.start_on_proposal`, before the first plan), and at its end the proposal lands on the target once
its last task is done (`worktrees.land_proposal`, by squash, merge or rebase), then is pushed when agents push.
With `delivery.integrate: rebase` (and `unit: run`) each delivery rebases the run's commits onto a target that
moved, gating each (`worktrees.deliver`); the time those gates took is in the run's log and result.
With `delivery.via: pr` (which needs `commits.push: agent`; the run refuses after its first plan otherwise) the
target is never moved here: after each batch commit (and the record) a `request` node pushes the run's branch
(with `unit: proposal`, the proposal's branch its batches went to) and creates or edits its pull request (`gh`)
or merge request (`glab`), its body written from the records (`forge.deliver_request`); a proposal's is a draft
until its last task is done, and with `delivery.autoMerge` a ready one merges itself. The run ends "delivered as
pull request #N" without waiting for CI.

A writing agent (builder, repairer, batch repairer, slicer, answers) that ends other than ok leaves its worktree's
tree as `refs/discipline/checkpoints/<run>/<node>`; a builder's then goes to the one repair, which starts from it
(node-worktrees-and-delivery §3.5).

The review stage is the review pipeline (`run_review.Review`, `pipelines/review.yaml`) over the units the
batch changed: a `review` node the review's steps grow from, as the build loop runs the review loop. A review
that doesn't complete stops the run with the batch verified and uncommitted in the run's worktree.

    start(cwd, options)        a new run: checks the pipeline and the runners, makes the run's worktree and
                               branch, runs it to its end
    resume(cwd, run_id)        a run continued from its events
"""
from __future__ import annotations

import itertools
import json
import subprocess
import time
from pathlib import Path
from typing import Callable

from . import config, forge, paths, pipelines, run_review, runners, runs, worktrees
from .graph import WHOLE_TREE
from .run import (PROMPT_HASH, UNSAFE, Context, Executor, Step, Stopped, agent_steps, clean_env, prompts, runs_log,
                  execute_pipeline, load_pipeline, resume_pipeline, run_lines, stages_of, start_pipeline)
from .run import Refused  # noqa: F401  (re-exported: callers of start and resume catch it from here)

PIPELINE = "build"

# ---- the agents' answers (the schemas of workflows/build-loop.js) ----------------------------------------

ASSUMPTION = {
    "type": "object",
    "properties": {
        "question": {"type": "string"},
        "options": {"type": "array", "items": {"type": "string"}, "description": "at least two; the one you built first"},
        "where": {"type": "string", "description": "the file (and line) it shows in"},
        "context": {"type": "string", "description": "what the spec leaves open, in a line or two"},
    },
    "required": ["question", "options"],
}
BUILT = {
    "type": "object",
    "properties": {
        "finished": {"type": "boolean", "description": "true when the task is built and your fast gate passes"},
        "blocking": {**ASSUMPTION, "description": "only when the brief leaves a blocking question: then you changed nothing"},
        "assumptions": {"type": "array", "items": ASSUMPTION},
        "summary": {"type": "string", "description": "what you changed and the tests you added, in a few lines"},
        "problems": {"type": "array", "items": {"type": "string"}, "description": "anything you could not finish or verify"},
        "needsPaths": {
            "type": "array",
            "description": "only after trying inside the task's paths: the files it must change and does not own, "
                           "each with why (then finished=false)",
            "items": {"type": "object", "properties": {"path": {"type": "string"}, "why": {"type": "string"}},
                      "required": ["path", "why"]},
        },
        "promptHash": PROMPT_HASH,
    },
    "required": ["finished", "assumptions", "summary", "problems"],
}
BATCH_BUILT = {
    **BUILT,
    "properties": {
        **{k: v for k, v in BUILT["properties"].items() if k != "needsPaths"},
        "assumptions": {"type": "array", "items": {**ASSUMPTION, "properties": {
            **ASSUMPTION["properties"],
            "task": {"type": "string", "description": "the id of the batch's task it belongs to"}}}},
    },
}
SLICED = {
    "type": "object",
    "properties": {
        "finished": {"type": "boolean", "description": "true when you wrote the tasks, or returned the proposal"},
        "outcome": {"type": "string", "enum": ["tasks", "returned"]},
        "tasks": {"type": "array", "items": {"type": "string"}, "description": "the ids of the tasks you wrote"},
        "drafts": {"type": "array", "items": {"type": "string"}, "description": "the draft tasks, each with its reason"},
        "reasons": {"type": "array", "items": {"type": "string"}, "description": "for a return: why it is back"},
        "summary": {"type": "string"},
        "problems": {"type": "array", "items": {"type": "string"}, "description": "anything you could not do"},
        "promptHash": PROMPT_HASH,
    },
    "required": ["finished", "summary"],
}
STEP = {
    "type": "object",
    "properties": {"ok": {"type": "boolean"}, "output": {"type": "string", "description": "a short summary"}},
    "required": ["ok", "output"],
}

# `discipline build commit` says these when the gate (build.py GATE_FAILS) or the smoke command fails.
GATE_FAILS = "nothing committed: the gate"
SMOKE_FAILS = "nothing committed: the smoke command"
# The builds of an integrated task after its first: the repair (once), and the build after a widening.
AGAIN = {
    "repair": {"resume": "resume", "agent": "repair", "check": "built-again", "release": "release"},
    "rebuild": {"resume": "resume-widened", "agent": "rebuild", "check": "built-widened", "release": "release-widened"},
}


def smoke_failed(output) -> bool:
    """Whether `build commit` was refused by the smoke command rather than the gate: the refusal that comes
    first decides (a failing gate's output may quote the smoke refusal, in a test of it)."""
    s = str(output or "")
    i, g = s.find(SMOKE_FAILS), s.find(GATE_FAILS)
    return i >= 0 and (g < 0 or i < g)


def built_json(output):
    """The JSON line a command printed last (`tasks built --json`, `build integrate --slice`), None if none."""
    for line in reversed(str(output or "").split("\n")):
        if line.strip().startswith("{"):
            try:
                value = json.loads(line)
            except ValueError:
                return None
            return value if isinstance(value, dict) else None
    return None


def needs_of(r) -> list[dict]:
    """What a builder or repairer said it must change outside the task's paths: the items with a path."""
    items = r.get("needsPaths") if isinstance(r, dict) else None
    out = []
    for x in items if isinstance(items, list) else []:
        if isinstance(x, dict) and isinstance(x.get("path"), str) and x["path"].strip():
            out.append({"path": x["path"].strip(), "why": str(x.get("why") or "").strip() or "no reason given"})
    return out


def full(batch: list[dict], lines: int, limits: dict) -> str:
    """Whether the open batch is full after a verification: the first three rules of build.py `batch_closes`,
    with its words; "" while another task may join."""
    if any(t.get("alone") for t in batch):
        return "a task in it stands alone"
    if len(batch) >= (limits.get("tasks") or 1):
        return f"it holds {len(batch)} task{'' if len(batch) == 1 else 's'}, the limit"
    if limits.get("lines") and lines >= limits["lines"]:
        return f"it changed {lines} lines, the limit is {limits['lines']}"
    return ""


def input_file(label: str, root: Path) -> str:
    """Where a bookkeeping step writes the input of the agent after it (`discipline prompt ... --input`), in
    the build scratch of the worktree at `root`."""
    return f"{prompts(root)}/{UNSAFE.sub('-', label)}.json"


def not_done(who: str, r) -> str:
    p = [x for x in ((r or {}).get("problems") or []) if x]
    listed = "\n".join(f"- {x}" for x in p) or "- (nothing said; check the brief against what was built)"
    return f"{who} stopped before finishing. What it reported as not done:\n{listed}"


def _ids(batch: list[dict]) -> list[str]:
    return [t["id"] for t in batch]


def _names(batch: list[dict]) -> str:
    return ", ".join(_ids(batch))


def _out(r) -> str:
    return str((r or {}).get("output") or "") if isinstance(r, dict) else ""


class Build:
    """The build pipeline's program (`run.Executor` runs it): `workflows/build-loop.js`'s control flow over the
    CLI's commands, each a step. `options`: maxTasks, concurrency, review (False: no review, the commit
    without `--reviewed`), stopAt, stopAt5h, proposals (the run's scope: `build plan --proposal`); `stages`
    the pipeline's stages by kind; `review_stages` the review pipeline's, which the review stage runs."""

    def __init__(self, options: dict, stages: dict[str, dict], review_stages: dict[str, dict] | None = None) -> None:
        self.opts = dict(options or {})
        self.stages = stages
        self.do_review = self.opts.get("review", True) is not False
        self.reviewer = run_review.Review({k: self.opts[k] for k in ("stopAt", "stopAt5h") if self.opts.get(k)},
                                          review_stages or {})
        q = []
        if self.opts.get("stopAt"):
            q += ["--stop-at", str(self.opts["stopAt"])]
        if self.opts.get("stopAt5h"):
            q += ["--stop-at-5h", str(self.opts["stopAt5h"])]
        self.quota_args = q

    # ---- steps --------------------------------------------------------------------------------------

    def _id(self, label: str) -> str:
        if label not in self.used:
            self.used.add(label)
            return label
        for n in itertools.count(2):
            if f"{label}#{n}" not in self.used:
                self.used.add(f"{label}#{n}")
                return f"{label}#{n}"
        raise AssertionError("unreachable")

    def cmd(self, label: str, *argvs: list, files: dict | None = None, cleanup=(), parent: str | None = None,
            grow: str = "step", kind: str = "command", claim: dict | None = None, cwd: str = "", task: str = "",
            final: bool = False) -> Step:
        inputs: dict = {"argvs": [[str(a) for a in argv] for argv in argvs]}
        if files:
            inputs["files"] = files
        if cleanup:
            inputs["cleanup"] = list(cleanup)
        if claim:
            inputs["claim"] = claim
        if cwd:
            inputs["cwd"] = cwd
        return Step(self._id(label), kind, inputs, parent=self.scope if parent is None else parent, grow=grow,
                    task=task, final=final)

    def agent(self, label: str, role: str, args: list, schema: dict, refs: dict, where: str = "",
              parent: str | None = None, grow: str = "step", task: str = "", resources=(WHOLE_TREE,)) -> Step:
        inputs = {"role": role, "args": [str(a) for a in args], "schema": schema, "refs": refs}
        if where:
            inputs["where"] = where
        return Step(self._id(label), "agent", inputs, parent=self.scope if parent is None else parent, grow=grow,
                    task=task, resources=tuple(resources))

    def call(self, label: str, name: str, kind: str = "command", final: bool = False, **args) -> Step:
        return Step(self._id(label), kind, {"call": name, **args}, parent=self.scope, final=final)

    def log(self, line: str) -> None:
        self.logs.append(line)

    def checkpoint(self, step: Step | None, task: str = ""):
        """A writing step that ended other than ok (a stall, a ceiling, a failure): the tree of its worktree
        kept as `refs/discipline/checkpoints/<run>/<node>` (`run_review.call_checkpoint`). The call's answer when
        one was written, else None."""
        if step is None:
            return None
        got = yield self.call(f"checkpoint:{step.id}", "checkpoint", node=step.id)
        if isinstance(got, dict) and got.get("state") == "written":
            self.log(f"{step.id} ended before finishing ({got.get('reason')}): its work is kept as {got.get('ref')}")
            self.results.setdefault("checkpoints", []).append({"node": step.id, "ref": got.get("ref"), "tree": got.get("tree"),
                                                               **({"task": task} if task else {})})
            return got
        return None

    @property
    def agents_commit(self) -> bool:
        return (self.settings.get("commits") or {}).get("by") == "agent"

    @property
    def agents_push(self) -> bool:
        return (self.settings.get("commits") or {}).get("push") == "agent" and "push" in self.stages

    @property
    def integrate(self) -> str:
        """How the run's own deliveries integrate: `rebase` when the `deliver` stage says so and the run delivers to
        its target (with `unit: proposal` its batches go to the proposal's branch by merge), else `merge`."""
        d = self.delivery
        return "rebase" if d["integrate"] == "rebase" and d["unit"] != "proposal" else "merge"

    @property
    def delivery(self) -> dict:
        """The delivery the pipeline's `deliver` stage names (filled from the `delivery:` settings), each key
        absent meaning phase 2's: `unit: run`, `via: merge`, `integrate: merge`, `autoMerge: false`."""
        stage = self.stages.get("deliver") or {}
        return {k: stage.get(k, config.DELIVERY_DEFAULTS[k]) for k in ("unit", "via", "integrate", "autoMerge")}

    @property
    def via_pr(self) -> bool:
        """`delivery.via: pr`: the run's work goes to its target through a pull or merge request (`request`)."""
        return self.delivery["via"] == "pr"

    # ---- the program ----------------------------------------------------------------------------------

    def __call__(self, ctx: Context):
        return self.main(ctx)

    def main(self, ctx: Context):
        self.ctx = ctx
        self.used: set[str] = set()
        self.scope = ""
        self.logs: list[str] = []
        self.results: dict = {"built": [], "committed": [], "assumptions": 0, "failures": [], "problems": [],
                              "rounds": 0, "sliced": [], "returned": [], "delivered": []}
        self.stopped: str | None = None
        self.settings: dict = {}
        self.limits = {"tasks": 1, "lines": None}
        self.open: list[dict] = []
        self.open_lines = 0
        self.started = 0
        self.tasks_started: list[str] = []
        self.repairs = 0
        self.answers_tried = -1
        self.pending_tried: set[str] = set()
        self.slice_tried: set[str] = set()
        self.skip_logged: set[str] = set()
        self.awaiting: list[str] = []
        self.approval_tried: set[str] = set()
        self.recheck_pending: list[str] = []
        self.resume_from: dict[str, str] = {}  # task: the node whose checkpoint its repair starts from
        self.held_this_round: list[dict] = []
        self.build_node: dict[str, str] = {}
        self.reviews: list[dict] = []
        self.proposal = ""
        self.refused = ""
        try:
            if self.delivery["unit"] == "proposal":
                yield from self.start_proposal()
            if not self.stopped:
                yield from self.rounds()
        except Stopped as e:
            self.stopped = self.stopped or f"{e}: the run stops; what it built and verified stays on its branch"
            self.results["budget"] = str(e)
        yield from self.end()
        return {"stopped": self.stopped, **self.results, "logs": self.logs,
                "run": {"started": ctx.started_ms, "tasks": self.tasks_started, "repairs": self.repairs}}

    def start_proposal(self):
        """`delivery.unit: proposal` (docs/proposals/node-worktrees-and-delivery.md §3.2): a run builds one
        proposal, on its branch `discipline/proposal/<name>` (made from the target when missing), and its
        batches are delivered there; the proposal lands on the target at the run's end once its last task is
        done (`land`)."""
        names = [str(n) for n in self.opts.get("proposals") or []]
        # A refusal stops the run after its first plan, which tells it whether agents commit its record.
        if len(names) != 1:
            self.refused = ("`delivery.unit` is proposal: a run builds one proposal, on the proposal's branch; start it "
                            "with `--proposal <name>`" + (f" (it names {len(names)})" if names else ""))
            return
        got = yield self.call("proposal-branch", "proposal-branch", proposal=names[0])
        if not isinstance(got, dict) or not got.get("branch"):
            self.refused = f"could not put the run on the branch of {names[0]}: {_out(got or {})[-300:]}"
            return
        self.proposal = names[0]
        self.log(f"building {names[0]} on {got['branch']}" + (" (made from the target)" if got.get("made") else ""))

    def rounds(self):
        r = self.results
        for rnd in itertools.count(1):
            self.round = rnd
            self.held_this_round = []
            if rnd > self.ctx.bound("round"):
                self.stopped = self.stopped or f"the round limit ({self.ctx.bound('round')}) is reached"
                return
            argv = ["build", "plan"]
            want = self.opts.get("concurrency")
            if want:
                argv += ["--max", str(want)]
            if self.open:
                argv += ["--batch", *_ids(self.open)]
            if self.opts.get("proposals"):  # the run's scope: only their tasks are built, only they sliced
                argv += ["--proposal", *map(str, self.opts["proposals"])]
            argv += self.quota_args
            step = self.cmd(f"plan:{rnd}", argv, parent=self.scope, grow="round")
            got = yield step
            self.scope = step.id
            plan = got.get("json") if got.get("ok") else None
            if not isinstance(plan, dict) or not isinstance(plan.get("selected"), list):
                yield from self.close_batch("the plan step failed")
                self.stopped = self.stopped or f"the plan step failed: {_out(got)[-300:]}"
                return
            r["rounds"] = rnd
            self.settings = plan.get("settings") or {}
            if self.via_pr and not self.agents_push and not self.refused:
                self.refused = ("`delivery.via` is pr, which pushes the run's branch: it needs `commits.push: agent`; "
                                "nothing was built")
            if self.refused:
                self.stopped = self.refused
                return
            self.limits = (plan.get("batch") or {}).get("limits") or {"tasks": 1, "lines": None}
            limit = self.opts.get("maxTasks") or (self.settings.get("build") or {}).get("maxTasks") or 8
            if not (plan.get("quota") or {}).get("ok", True):
                yield from self.close_batch("the usage limit is reached", quota=True)
                self.stopped = self.stopped or "usage limit reached"
                return
            answered = (plan.get("assumptions") or {}).get("answered") or 0
            if answered and answered != self.answers_tried and "answers" in self.stages:
                self.answers_tried = answered
                answers_step = self.agent(f"answers:{rnd}", "answers", [], STEP, {"answered": answered})
                done = yield answers_step
                if done is None:
                    yield from self.checkpoint(answers_step)
                if isinstance(done, dict) and done.get("ok"):
                    self.log(f"processed {answered} answered assumption(s)")
                    continue
                self.log("could not process the answered assumptions; building on")
            for s in [x for x in plan.get("skipped") or [] if isinstance(x, dict) and x.get("proposal")]:
                key = f"{s['proposal']}: {s.get('why')}"
                if key in self.skip_logged:
                    continue
                self.skip_logged.add(key)
                self.log(f"{s['proposal']} is accepted without tasks, and the loop doesn't write them: {s.get('why') or 'no reason given'}")
                r.setdefault("skipped", []).append({"proposal": s["proposal"], "why": s.get("why") or ""})
            to_slice = [] if self.open else [s for s in plan.get("toSlice") or []
                                             if isinstance(s, dict) and s.get("proposal") and s["proposal"] not in self.slice_tried]
            if to_slice:
                for s in to_slice:
                    self.slice_tried.add(s["proposal"])
                    why = yield from self.slice_proposal(s)
                    if why:
                        self.stopped = why
                        break
                if self.stopped:
                    return
                continue
            listed = [t for t in plan.get("reviewPending") or [] if isinstance(t, dict) and t.get("id")] \
                if self.do_review and not self.open else []
            held = [t for t in listed if isinstance(t.get("reviewing"), list) and t["reviewing"]]
            self.held_this_round = held
            if held:
                self.log(f"round {rnd}: " + ", ".join(f"{t['id']} ({', '.join(t['reviewing'])})" for t in held)
                         + f" awaiting review, left to the review run working on {'its' if len(held) == 1 else 'their'} units")
            pending = [t for t in listed if t not in held]
            if pending:
                again = [t for t in pending if t["id"] in self.pending_tried]
                if again:
                    lenses: dict[str, list[str]] = {}
                    for p in [p for t in again for p in t.get("pairs") or []]:
                        u, _, lens = str(p).partition(":")
                        if u and lens and lens not in lenses.setdefault(u, []):
                            lenses[u].append(lens)
                    requeue = ", ".join(f"`discipline review requeue --unit {u} {' '.join(f'--lens {x}' for x in ls)} --reason \"<why>\"`"
                                        for u, ls in lenses.items())
                    one = len(again) == 1
                    self.stopped = (f"{_names(again)} still await{'s' if one else ''} review after this run reviewed "
                                    f"{'it' if one else 'them'}: run /discipline:review-loop over {'its' if one else 'their'} units, "
                                    "then build again" + (f"; if that review finds every pair current (reviewed before the task "
                                                          f"was marked built), requeue the pending pairs first: {requeue}" if requeue else ""))
                    r["reviewPending"] = _ids(again)
                    return
                self.pending_tried.update(_ids(pending))
                self.log(f"round {rnd}: {_names(pending)} built earlier and awaiting review: reviewing "
                         f"{'and committing ' if self.agents_commit else ''}{'it' if len(pending) == 1 else 'them'} before building anything new")
                self.open = [{"owns": [], "brief": "", "title": t["id"], "file": "", **t,
                              "units": t["units"] if isinstance(t.get("units"), list) and t["units"]
                              else list(dict.fromkeys(str(p).split(":")[0] for p in t.get("pairs") or []))} for t in pending]
                yield from self.close_batch("built earlier, awaiting review")
                if self.stopped:
                    return
                continue
            approvals = [] if self.open else [t for t in plan.get("approval") or [] if isinstance(t, dict) and t.get("id")]
            self.note_approval([t for t in approvals if self.needs_approval(t)])
            approved_now = [t for t in approvals if t.get("approved") and t["id"] not in self.approval_tried] \
                if self.agents_commit else []
            if approved_now:
                for t in approved_now:
                    self.approval_tried.add(t["id"])
                    if t["id"] in self.recheck_pending:
                        self.recheck_pending.remove(t["id"])
                self.log(f"round {rnd}: " + ", ".join(f"{t['id']} (approved by {t.get('approvedBy') or 'a person'})" for t in approved_now)
                         + f": committing {'it' if len(approved_now) == 1 else 'them'} before building anything new")
                self.open = [{"owns": [], "brief": "", "title": t["id"], "file": "", **t} for t in approved_now]
                yield from self.close_batch("approved by a person", approved_only=True)
                if self.stopped:
                    return
                continue
            picked = plan["selected"][:max(0, limit - self.started)]
            # The task limit stops a run only when the plan still had tasks to pick; with none selected the
            # run ended with nothing left, whatever the counter says (task dag-runner/16).
            limited = bool(plan["selected"]) and self.started >= limit
            if not picked and self.open:
                why = (plan.get("batch") or {}).get("close") or (
                    f"task limit reached ({limit})" if limited else "nothing more is ready")
                yield from self.close_batch(why)
                if not self.stopped and limited:
                    self.stopped = f"task limit reached ({limit})"
                if self.stopped:
                    return
                continue
            if not picked:
                waiting = plan.get("waiting") or []
                self.stopped = (f"task limit reached ({limit})" if limited else
                                "nothing ready: every remaining task waits (see waiting)" if waiting else "nothing left to build")
                r["waiting"] = waiting
                r["blocked"] = plan.get("blocked") or []
                if not limited:
                    r["nothingLeft"] = True   # the plan had nothing more to build: a foreground run's exit reads it (run.nothing_left)
                return
            yield from self.build_round(rnd, picked)
            if self.stopped:
                return

    # ---- building one round ------------------------------------------------------------------------------

    def build_round(self, rnd: int, picked: list[dict]):
        r = self.results
        self.started += len(picked)
        self.tasks_started += _ids(picked)
        parallel = len(picked) > 1
        joining = f" (joining the batch of {_names(self.open)})" if self.open else ""
        self.log(f"round {rnd}: building {_names(picked)}{' in parallel worktrees' if parallel else ''}{joining}")
        joins = ["--batch", *_ids(self.open)] if self.open else []
        scope = ["--affected"] if (self.limits.get("tasks") or 1) > 1 else []
        preps = yield [self.cmd(f"prepare:{t['id']}", ["build", "prepare", t["id"], *(["--worktree"] if parallel else []), *joins],
                                claim={"task": t["id"], "owns": list(t.get("owns") or [])}, task=t["id"]) for t in picked]
        entries, steps = [], []
        for t, prep in zip(picked, preps):
            if not prep.get("ok"):
                entries.append({"task": t, "failed": f"could not prepare: {_out(prep)[-400:]}"})
                continue
            path = str((prep.get("json") or {}).get("path") or "")
            step = self.agent(f"build:{t['id']}", "builder", [t["id"], *(["--where", path] if parallel else [])], BUILT,
                              {"task": t["id"]}, where=path if parallel else "", task=t["id"],
                              resources=tuple(t.get("owns") or ()) if parallel else (WHOLE_TREE,))
            self.build_node[t["id"]] = step.id
            entries.append({"task": t, "step": step})
            steps.append(step)
        answers = (yield steps) if steps else []
        by_step = dict(zip([s.id for s in steps], answers))
        verified, unverified, halt = [], [], None
        for e in entries:
            t = e["task"]
            tid = t["id"]
            b = by_step.get(e["step"].id) if "step" in e else None
            if b is None and "step" in e:
                b = yield from self.stalled(t, e["step"], parallel)
            if e.get("failed") or b is None:
                r["failures"].append({"id": tid, "why": e.get("failed") or "the builder failed"})
                halt = halt or (f"{tid} could not be built (its worktree is kept; `discipline build cleanup` removes it)"
                                if parallel else f"{tid} could not be built and stays building")
                continue
            items = [{**x, "proposal": t.get("proposal"), "task": tid} for x in b.get("assumptions") or [] if isinstance(x, dict)]
            if isinstance(b.get("blocking"), dict):
                items.append({**b["blocking"], "proposal": t.get("proposal"), "task": tid, "blocking": True})
            if items:
                yield from self.list_assumptions(f"assumptions:{tid}", items, tid)
            if isinstance(b.get("blocking"), dict):
                yield self.cmd(f"integrate:{tid}", ["build", "integrate", tid], ["tasks", "set", tid, "ready"], task=tid)
                self.log(f"{tid} waits on a blocking question; nothing built")
                continue
            integrated = yield self.cmd(f"integrate:{tid}", ["build", "integrate", tid], task=tid)
            if not integrated.get("ok"):
                r["failures"].append({"id": tid, "why": f"could not integrate: {_out(integrated)[-600:]}"})
                halt = halt or f"{tid} could not be brought into the repository and stays building"
                continue
            problems = [x for x in b.get("problems") or [] if x]
            if problems:
                r["problems"].append({"id": tid, "finished": b.get("finished") is not False, "problems": problems})
            v = yield from self.verify_task(t, b, scope)
            if not v["ok"]:
                r["failures"].append({"id": tid, "why": v["why"]})
                halt = halt or v["halt"]
                unverified.append(tid)
                continue
            rec = built_json(_out(v["check"]))
            verified.append({**t, **({"units": rec["units"]} if rec and isinstance(rec.get("units"), list) else {}),
                             "approval": rec["approval"] if rec and isinstance(rec.get("approval"), list) else [],
                             "lines": int(rec.get("lines") or 0) if rec else 0})
            r["built"].append(tid)
        self.open += verified
        self.open_lines += sum(t["lines"] for t in verified)
        why = "a task failed" if halt else full(self.open, self.open_lines, self.limits)
        if self.open and why:
            yield from self.close_batch(why, unverified)
        elif self.open:
            self.log(f"the batch of {_names(self.open)} stays open ({self.open_lines} lines changed)")
        if halt and not self.stopped:
            self.stopped = halt

    def stalled(self, t: dict, step: Step, parallel: bool):
        """A builder that ended other than ok (a stall, its ceiling, a failure): its work kept as a checkpoint, and
        when the pipeline allows a repair, the builder's answer taken as "not finished", so the task is
        integrated and verified and its repair starts from that checkpoint (node-worktrees-and-delivery §3.5).
        None (the task fails, as before) when no checkpoint was written or no repair is allowed."""
        cp = yield from self.checkpoint(step, t["id"])
        if not cp or self.ctx.bound("repair") < 1:
            return None
        if not parallel:
            # Built in place: the repair's directory is the run's worktree, which the checkpoint is restored into.
            # (A task worktree's work comes in with `build integrate`, as a finished builder's does.)
            self.resume_from[t["id"]] = step.id
        return {"finished": False, "summary": "",
                "problems": [f"the builder ended before it finished ({cp.get('reason') or 'not ok'}); what it had done is "
                             f"in the tree (checkpoint {cp.get('ref')}): finish the task from there"]}

    def list_assumptions(self, label: str, items: list[dict], tid: str):
        file = paths.under("build", self.ctx.worktree, "assumptions.json")
        listed = yield self.cmd(label, ["assumptions", "add", "--json", file], files={file: items}, cleanup=[file])
        if listed.get("ok"):
            self.results["assumptions"] += len(items)
        else:
            self.results["failures"].append({"id": tid, "why": "could not list its assumptions: " + json.dumps(items)[:300]})

    # ---- verifying one task, its repair and widening ------------------------------------------------------

    def release(self, t: dict, kind: str):
        yield self.cmd(f"{AGAIN[kind]['release']}:{t['id']}", ["build", "integrate", t["id"]], task=t["id"])

    def build_again(self, t: dict, kind: str, data: dict):
        s = AGAIN[kind]
        tid = t["id"]
        inp = input_file(f"{s['agent']}:{tid}", self.ctx.worktree)
        parent = self.build_node.get(tid, self.scope)
        grow = "repair" if kind == "repair" else "step"
        resumed = yield self.cmd(f"{s['resume']}:{tid}", ["build", "prepare", tid, "--resume"], files={inp: data},
                                 parent=parent if kind == "repair" else None, grow=grow, task=tid)
        if not resumed.get("ok"):
            return {"confined": False, "output": _out(resumed)}
        self.repairs += 1
        from_checkpoint = self.resume_from.pop(tid, None) if kind == "repair" else None
        if from_checkpoint:
            got = yield self.call(f"restore:{tid}", "restore-checkpoint", node=from_checkpoint)
            if isinstance(got, dict) and got.get("state") == "restored":
                self.log(f"the repair of {tid} starts from the checkpoint of {from_checkpoint}")
        step = self.agent(f"{s['agent']}:{tid}", "repairer", [tid, "--input", inp], BUILT, {"task": tid, "input": inp}, task=tid)
        result = yield step
        if result is None:
            yield from self.checkpoint(step, tid)
        return {"confined": True, "result": result}

    def verify_task(self, t: dict, first: dict, scope: list[str]):
        """`tasks built --strict`, with one repair when it fails or the builder didn't finish, and one widening
        of the task's paths when a builder or repairer needs it (as build-loop.js `verifyTask`):
        {ok, check} or {ok: False, why, halt}."""
        tid = t["id"]
        stays = f"{tid} failed verification and stays building"
        cur, kind, repaired, widened, last = first, "build", False, False, None
        while True:
            needs = needs_of(cur)
            if needs:
                paths = ", ".join(x["path"] for x in needs)
                if widened:
                    yield from self.release(t, kind)
                    why = f"asked to widen its paths a second time ({paths}): one widening per task"
                    return {"ok": False, "why": why,
                            "halt": f"{tid} {why}; a person decides (a task of its own, or its paths by hand), and it stays building"}
                why = "; ".join(f"{x['path']}: {x['why']}" for x in needs)
                w = yield self.cmd(f"widen:{tid}", ["build", "widen", tid, f"--why={why}", "--", *[x["path"] for x in needs]],
                                   parent=self.build_node.get(tid, self.scope), grow="widen", task=tid)
                if not w.get("ok"):
                    if kind != "build":
                        yield from self.release(t, kind)
                    out = _out(w)[-600:]
                    return {"ok": False, "why": f"its paths could not be widened by {paths}: {out}",
                            "halt": f"{tid} could not widen its paths ({out[-300:]}) and stays building"}
                widened = True
                self.results.setdefault("widened", []).append({"id": tid, "paths": [x["path"] for x in needs]})
                self.log(f"{tid} could not be finished inside its paths: widened by {paths} (listed as an assumption "
                         "for a person to confirm); building it once more")
                said = [x for x in (cur or {}).get("problems") or [] if x]
                again = yield from self.build_again(t, "rebuild", {
                    "fixing": "\n".join(f"- {x}" for x in said) if said else "- (nothing else reported)", "widened": needs})
                if not again["confined"]:
                    return {"ok": False, "why": f"verification failed: could not confine the build after widening to the task: {again['output']}",
                            "halt": stays}
                if again["result"] is None:
                    yield from self.release(t, "rebuild")
                    return {"ok": False, "why": "verification failed: the build after widening its paths failed", "halt": stays}
                cur, kind = again["result"], "rebuild"
                continue
            if cur.get("finished") is False:
                check = {"ok": False, "output": not_done("The builder", cur) if kind == "build" else
                         f"the repair did not finish either: {'; '.join(cur.get('problems') or [])}" if kind == "repair"
                         else not_done("The build after widening its paths", cur)}
            elif kind == "build":
                check = yield self.cmd(f"built:{tid}", ["tasks", "built", tid, "--strict", *scope, "--json"], task=tid)
            else:
                check = yield self.cmd(f"{AGAIN[kind]['check']}:{tid}", ["build", "integrate", tid],
                                       ["tasks", "built", tid, "--strict", *scope, "--json"], task=tid)
            if check.get("ok"):
                return {"ok": True, "check": check}
            integrated = cur.get("finished") is not False
            if repaired or self.ctx.bound("repair") < 1:
                if kind != "build" and not integrated:
                    yield from self.release(t, kind)
                return {"ok": False, "why": f"verification failed: {_out(check)[-600:]}", "halt": stays}
            repaired, last = True, check
            again = yield from self.build_again(t, "repair", {"fixing": _out(check)})
            if not again["confined"]:
                return {"ok": False, "why": f"verification failed: could not confine the repair to the task: {again['output']}",
                        "halt": stays}
            if again["result"] is None:
                yield from self.release(t, "repair")
                return {"ok": False, "why": f"verification failed: {_out(last)[-600:]}", "halt": stays}
            cur, kind = again["result"], "repair"

    # ---- slicing an accepted proposal ---------------------------------------------------------------------

    def slice_proposal(self, s: dict):
        """Write one proposal's tasks (or return it): "" when done, else why the run stops."""
        name = s["proposal"]
        r = self.results
        confined = yield self.cmd(f"confine-slice:{name}", ["build", "prepare", "--slice", name])
        if not confined.get("ok"):
            why = f"could not confine the slicing: {_out(confined)[-400:]}"
            r["failures"].append({"id": name, "why": why})
            return f"the tasks of {name} are not written: {why}"
        slicer = self.agent(f"slice:{name}", "slicer", [name], SLICED, {"proposal": name})
        got = yield slicer
        if got is None:
            yield from self.checkpoint(slicer)
        if got is None or got.get("finished") is False:
            end = yield self.cmd(f"sliced:{name}", ["build", "integrate", "--slice", name, "--failed"])
            why = (f"the slicing agent did not finish: {'; '.join(got.get('problems') or []) or got.get('summary') or 'nothing said'}"
                   if got is not None else "the slicing agent failed")
            r["failures"].append({"id": name, "why": f"{why}; {_out(end)[-300:]}"})
            return f"the tasks of {name} are not written: {why}; nothing of it is built"
        end = yield self.cmd(f"sliced:{name}", ["build", "integrate", "--slice", name, *(["--commit"] if self.agents_commit else [])])
        done = built_json(_out(end)) if end.get("ok") else None
        if not done or not isinstance(done.get("outcome"), str):
            why = _out(end)[-400:]
            r["failures"].append({"id": name, "why": f"the slicing was refused: {why}"})
            return f"the tasks of {name} are not written: {why}; nothing of it is built"
        committed = f" (committed {done['committed']})" if done.get("committed") else ""
        if done["outcome"] == "returned":
            reasons = done.get("reasons") if isinstance(done.get("reasons"), list) else []
            said = "; ".join(reasons) or 'see its "Returned" section'
            self.log(f"{name} is returned to its author{committed}: {said}")
            r["returned"].append({"proposal": name, "reasons": reasons, "questions": done.get("questions") or 0})
        else:
            written = done.get("tasks") if isinstance(done.get("tasks"), list) else []
            drafts = done.get("drafts") if isinstance(done.get("drafts"), list) else []
            ds = f" ({len(drafts)} draft{'' if len(drafts) == 1 else 's'}, waiting for a session: {', '.join(drafts)})" if drafts else ""
            self.log(f"wrote {len(written)} task{'' if len(written) == 1 else 's'} for {name}{ds}{committed}")
            r["sliced"].append({"proposal": name, "tasks": written, "drafts": drafts})
        if done.get("committed"):
            return (yield from self.deliver(f"slice:{name}"))
        return ""

    # ---- closing a batch: review, commit, deliver, push ------------------------------------------------

    def needs_approval(self, t: dict) -> bool:
        return isinstance(t.get("approval"), list) and bool(t["approval"]) and not t.get("approved")

    def note_approval(self, waiting: list[dict]) -> None:
        for t in waiting:
            if t["id"] in self.recheck_pending:
                self.recheck_pending.remove(t["id"])
            if t["id"] in self.awaiting:
                continue
            self.awaiting.append(t["id"])
            self.log(f"{t['id']} changes {', '.join(t['approval'])}, which needs a person's approval before it is committed: "
                     f"it waits (`discipline build approve {t['id']}`, then `discipline build commit {t['id']}` or the next run); "
                     "building on with the other tasks")

    def review_units(self, units: list[str]):
        """The review stage over the units a batch built (build-loop.js `reviewUnits`); True when it reviewed them
        all: a `review` node, and the review pipeline's steps grown from it."""
        if not units:
            # A review without units would review every stale unit of the repository instead.
            self.log("the batch changed no reviewed unit: nothing to review")
            return True
        step = self.call(f"review:{self.round}", "review-units", kind="review", units=list(units))
        yield step
        self.reviewer.opts["units"] = list(units)
        rev = yield from self.reviewer.run(self.ctx, self._id, step.id)
        self.reviews.append({"units": list(units), **{k: rev.get(k) for k in (
            "aborted", "reason", "clean", "stoppedForQuota", "readOnlyHeld", "reviewed", "marked", "failedUnits", "partialUnits",
            "counts", "recordOk") if k in rev}})
        for line in rev.get("logs") or []:
            self.log(f"review: {line}")
        if rev.get("stoppedForQuota"):
            self.stopped = self.stopped or "usage limit reached during the review"
        ok = run_review.complete(rev)
        if not ok:
            self.log("the review did not complete; the built tasks stay review-pending and are not committed")
        return ok

    def repair_batch(self, batch: list[dict], units: list[str], command: list[str], failed: dict, commit_id: str):
        """One repair of a batch whose full gate failed, then the review of what it changed and the commit
        again. The last commit's result, or None when the review didn't complete."""
        rnd = self.round
        inp = input_file(f"batch-repair:{rnd}", self.ctx.worktree)
        confined = yield self.cmd(f"confine:{rnd}", ["build", "repair", *_ids(batch)], files={inp: {"output": _out(failed)}},
                                  parent=commit_id, grow="batch-repair")
        if not confined.get("ok"):
            return {"ok": False, "output": f"could not confine the repair to the batch: {_out(confined)}"}
        self.repairs += 1
        fixer = self.agent(f"batch-repair:{rnd}", "batch-repairer", [*_ids(batch), "--input", inp], BATCH_BUILT,
                           {"tasks": _ids(batch), "input": inp})
        fix = yield fixer
        if fix is None:
            yield from self.checkpoint(fixer)
        ended = yield self.cmd(f"unconfine:{rnd}", ["build", "repair", "--end"])
        if fix is None or fix.get("finished") is False:
            return {"ok": False, "output": f"the repair did not finish: {'; '.join(fix.get('problems') or []) if fix else 'the step failed'}"}
        items = []
        for x in fix.get("assumptions") or []:
            owner = next((t for t in batch if t["id"] == x.get("task")), batch[0])
            items.append({**x, "proposal": owner.get("proposal"), "task": owner["id"]})
        if items:
            yield from self.list_assumptions(f"assumptions:batch-repair:{rnd}", items, batch[0]["id"])
        touched = built_json(_out(ended))
        reviewed = list(dict.fromkeys([*units, *(touched.get("units") if touched and isinstance(touched.get("units"), list) else [])]))
        if self.do_review and not (yield from self.review_units(reviewed)):
            return None
        return (yield self.cmd(f"commit-again:{rnd}", command, kind="commit"))

    def close_batch(self, why: str, unverified: list[str] | None = None, quota: bool = False, approved_only: bool = False):
        """Close the open batch: the review of its units, then one commit through the full gate when agents
        commit, its delivery and push (as build-loop.js `closeBatch`)."""
        r = self.results
        everything, self.open, self.open_lines = self.open, [], 0
        unverified = unverified or []
        if not everything:
            return
        rnd = self.round
        if len(everything) > 1 or (self.limits.get("tasks") or 1) > 1:
            self.log(f"the batch of {_names(everything)} closes: {why}")
        if quota:
            self.log(f"not reviewed or committed: the usage limit is reached; review and commit {' '.join(_ids(everything))} before building on")
            if self.agents_commit:
                r["uncommitted"] = _ids(everything)
            self.stopped = self.stopped or f"usage limit reached: {_names(everything)} verified, not reviewed or committed"
            return
        units = list(dict.fromkeys(u for t in everything for u in t.get("units") or []))
        reviewed = False if not self.do_review else True if approved_only else (yield from self.review_units(units))
        if self.agents_commit and unverified:
            self.log(f"not committed: {', '.join(unverified)} failed verification with its changes in the tree, and a commit would take them in too")
            r["uncommitted"] = _ids(everything)
            return
        if self.do_review and not reviewed:
            # Its work stays in the tree: the next task's commit would take it in unreviewed, so the run stops.
            if self.agents_commit:
                r["uncommitted"] = _ids(everything)
            self.stopped = self.stopped or f"the review of {_names(everything)} did not complete; nothing committed"
            return
        reviewed_now = self.do_review and not approved_only

        def has_approval(t):
            return isinstance(t.get("approval"), list) and bool(t["approval"])

        self.note_approval([t for t in everything if self.needs_approval(t)])
        recheck = [t for t in everything if reviewed_now and has_approval(t) and not self.needs_approval(t)]
        if self.agents_commit:
            self.recheck_pending += [t["id"] for t in recheck if t["id"] not in self.recheck_pending]
        if recheck:
            self.log(f"{' '.join(_ids(recheck))} approved before {'its' if len(recheck) == 1 else 'their'} review: "
                     "committed in a later round if the approval still holds after it")
        batch = [t for t in everything if not (self.needs_approval(t) or (reviewed_now and has_approval(t)))]
        if not self.agents_commit or not batch:
            return
        command = ["build", "commit", *_ids(batch), *(["--reviewed"] if self.do_review else [])]
        step = self.cmd(f"commit:{rnd}", command, kind="commit")
        c = yield step
        gate_failed = not c.get("ok") and (GATE_FAILS in _out(c) or SMOKE_FAILS in _out(c))
        what = "the smoke command" if smoke_failed(_out(c)) else "the full gate"
        if gate_failed and approved_only:
            r["failures"].append({"id": ",".join(_ids(batch)), "why": f"{what} fails at the commit of approved work, not repaired by an agent: {_out(c)[-400:]}"})
            self.stopped = self.stopped or (f"{what} fails for {_names(batch)}, which a person approved: nothing committed and "
                                            "nothing repaired; a person fixes it (and approves the fix), then commits")
            return
        if gate_failed and self.ctx.bound("batch-repair") >= 1:
            self.log(f"{what} fails for {_names(batch)}: one repair over the batch")
            c = yield from self.repair_batch(batch, units, command, c, step.id)
            if c is None:
                self.stopped = self.stopped or "the review of the batch repair did not complete; nothing committed"
                return
            if not c.get("ok"):
                yield self.cmd(f"reopen:{rnd}", ["build", "reopen", *_ids(batch)])
                what = "the smoke command" if smoke_failed(_out(c)) else "the full gate"
                r["failures"].append({"id": ",".join(_ids(batch)), "why": f"{what} still fails after one repair: {_out(c)[-400:]}"})
                self.stopped = self.stopped or f"{what} fails for {_names(batch)} after one repair: nothing committed, the tasks are building again"
                return
        if c.get("ok"):
            r["committed"] += _ids(batch)
            self.awaiting = [x for x in self.awaiting if x not in _ids(batch)]
            left = next((line for line in _out(c).split("\n") if line.startswith("left out, ")), "")
            if left:
                self.log(left.strip())
                r.setdefault("leftOut", []).append(left.strip())
            if self.via_pr and not self.proposal:
                why = yield from self.request(f"commit:{rnd}")
                if why:
                    self.stopped = self.stopped or why
                return
            why = yield from self.deliver(f"commit:{rnd}")
            if why:
                self.stopped = self.stopped or why
                return
            if self.via_pr:
                if r["delivered"] and r["delivered"][-1]["state"] == "delivered":
                    why = yield from self.request(f"commit:{rnd}")
                    if why:
                        self.stopped = self.stopped or why
                else:
                    self.log(f"not pushed: the delivery of {_names(batch)} to the branch of {self.proposal} waits")
            elif self.agents_push and self.proposal:
                self.log(f"not pushed: {_names(batch)} went to the branch of {self.proposal}, which lands on the target "
                         "when its last task is done")
            elif self.agents_push:
                if r["delivered"] and r["delivered"][-1]["state"] == "delivered":
                    p = yield self.cmd(f"push:{rnd}", ["build", "push"], cwd="@target")
                    if p.get("ok"):
                        r.setdefault("pushed", []).extend(_ids(batch))
                    else:
                        r["failures"].append({"id": ",".join(_ids(batch)), "why": f"committed, not pushed: {_out(p)[-400:]}"})
                        self.stopped = self.stopped or (
                            f"the push failed after committing {_names(batch)}: the commit stays; see failures for why. A person "
                            "decides whether to push it: never with --force, and not to the default branch unless "
                            "commits.pushDefault allows it")
                else:
                    self.log(f"not pushed: the delivery of {_names(batch)} waits")
        else:
            r["failures"].append({"id": ",".join(_ids(batch)), "why": f"not committed: {_out(c)[-400:]}"})
            self.stopped = self.stopped or "commit failed"

    def deliver(self, what: str):
        """The run branch's commits delivered to the target (`worktrees.deliver`): "" when delivered or waiting
        (the run goes on on its branch), else why the run stops."""
        d = yield self.call(f"deliver:{what}", "deliver", kind="deliver", integrate=self.integrate)
        d = d if isinstance(d, dict) else {"state": "stopped", "reason": "the delivery step failed"}
        self.results["delivered"].append(delivered_row(what, d))
        if d.get("state") == "delivered":
            self.log(f"delivered to {d.get('target')} ({d.get('how')}){gates_text(d)}")
            return ""
        if d.get("state") == "waiting":
            self.log(f"the delivery waits: {d.get('reason')}")
            self.results["deliveryWaits"] = d.get("reason", "")
            return ""
        self.results["failures"].append({"id": what, "why": f"not delivered: {d.get('reason')}"})
        return f"the delivery stopped: {d.get('reason')}"

    # ---- the end of a run -----------------------------------------------------------------------------

    def end(self):
        r = self.results
        if self.held_this_round:
            r["reviewHeld"] = _ids(self.held_this_round)
            awaits = "; ".join(f"{t['id']} awaits the review run on {', '.join(t['reviewing'])}" for t in self.held_this_round)
            self.stopped = f"{self.stopped}; {awaits}" if self.stopped else awaits
        if self.awaiting:
            r["awaitingApproval"] = list(self.awaiting)
            one = len(self.awaiting) == 1
            waits = f"{', '.join(self.awaiting)} {'waits' if one else 'wait'} for a person's approval (`discipline build approve <task>`)"
            self.stopped = f"{self.stopped}; {waits}" if self.stopped else waits
        if self.recheck_pending:
            r["approvedUncommitted"] = list(self.recheck_pending)
            one = len(self.recheck_pending) == 1
            held = (f"{', '.join(self.recheck_pending)} {'was' if one else 'were'} approved before {'its' if one else 'their'} review "
                    f"and {'is' if one else 'are'} not committed: if the approval still holds, `discipline build commit <task> --reviewed` "
                    f"or the next run commits {'it' if one else 'them'}")
            self.stopped = f"{self.stopped}; {held}" if self.stopped else held
        if self.reviews:
            r["reviews"] = list(self.reviews)
        info = {"started": self.ctx.started_ms, "tasks": self.tasks_started, "repairs": self.repairs,
                "stopped": self.stopped or ""}
        yield self.call("record", "record", final=True, info=info)
        if self.agents_commit:
            got = yield self.call("record-commit", "record-commit", final=True)
            committed = isinstance(got, dict) and bool(got.get("committed"))
            if self.via_pr and not self.refused:
                yield from self.close_request(committed)
                return
            if committed:
                d = yield self.call("deliver:record", "deliver", kind="deliver", final=True, integrate=self.integrate)
                if isinstance(d, dict):
                    r["delivered"].append(delivered_row("record", d))
            if self.proposal:
                yield from self.land()

    # ---- delivery as a pull or merge request (`delivery.via: pr`) -------------------------------------------

    def request(self, what: str, final: bool = False):
        """The `request` node (`forge.deliver_request`): the run's (or its proposal's) branch pushed and its
        request created or edited from the records; "" when it went, else why the run stops (a failure)."""
        d = yield self.call(f"request:{what}", "request", kind="deliver", final=final, proposal=self.proposal,
                            agentsPush=self.agents_push, autoMerge=self.delivery["autoMerge"] is True,
                            integrate=self.delivery["integrate"], reviews=self.review_counts())
        d = d if isinstance(d, dict) else {"state": "stopped", "reason": "the request step failed"}
        row = {k: d.get(k) for k in ("state", "how", "forge", "number", "url", "branch", "target", "created",
                                     "ready", "autoMerge", "reason") if k in d}
        if isinstance(d.get("request"), dict):
            row["request"] = d["request"]
        self.results["request"] = row
        if d.get("state") == "delivered":
            self.log(f"{'opened' if d.get('created') else 'updated'} {forge.state_text(d.get('request') or d)}")
            return ""
        if d.get("state") == "nothing":
            return ""
        self.results["failures"].append({"id": what, "why": f"no request: {d.get('reason')}"})
        return f"the request stopped: {d.get('reason')}"

    def close_request(self, committed: bool):
        """At the run's end with `via: pr`: the record delivered (with `unit: proposal`, to the proposal's branch by
        merge), then the request updated with the whole run, and read; the run ends "delivered as <request>"."""
        r = self.results
        if committed and self.proposal:
            d = yield self.call("deliver:record", "deliver", kind="deliver", final=True, integrate="merge")
            if isinstance(d, dict):
                r["delivered"].append(delivered_row("record", d))
        # A run's own request carries its tasks: a run that committed none (only its record) opens none.
        if not (r["committed"] or r.get("request") or (self.proposal and committed)):
            return
        why = yield from self.request("record", final=True)
        if why:
            self.stop_at_end(why)
            return
        req = r.get("request") or {}
        if req.get("state") == "delivered" and isinstance(req.get("request"), dict):
            self.stop_at_end(f"delivered as {forge.state_text(req['request'])}")

    def review_counts(self) -> list[dict]:
        """This run's review outcomes in brief (`counts` of each review), for the request's body."""
        return [{"counts": rv.get("counts")} for rv in self.reviews if isinstance(rv, dict) and isinstance(rv.get("counts"), dict)]

    def land(self):
        """The run's proposal landed on the target once its last task is done (`worktrees.land_proposal`): by
        squash, one gated commit with every task's trailers, or by merge; then pushed when agents push."""
        r = self.results
        name = self.proposal
        d = yield self.call(f"land:{name}", "land", kind="deliver", final=True, proposal=name,
                            integrate=self.delivery["integrate"], remote=self.agents_push)
        d = d if isinstance(d, dict) else {}
        state = d.get("state") or "stopped"
        if state == "pending":
            self.log(f"{name} stays on its branch until its last task is done: {'; '.join(d.get('waiting') or [])}")
            return
        r["landed"] = {k: d.get(k) for k in ("state", "how", "commit", "target", "tasks", "pinned", "verified",
                                              "branchDeleted", "reason", "gates", "gateSeconds") if k in d}
        if state == "delivered":
            self.log(f"{name} landed on {d.get('target')} ({d.get('how')}){gates_text(d)}")
            if self.agents_push:
                p = yield self.cmd(f"push:{name}", ["build", "push"], cwd="@target", final=True)
                if p.get("ok"):
                    r.setdefault("pushed", []).extend(d.get("tasks") or [])
                else:
                    r["failures"].append({"id": name, "why": f"landed, not pushed: {_out(p)[-400:]}"})
                    self.stop_at_end(f"the push failed after {name} landed: the commit stays; a person decides "
                                     "whether to push it, never with --force")
            return
        if state == "waiting":
            self.log(f"the landing of {name} waits: {d.get('reason')}")
            r["deliveryWaits"] = d.get("reason", "")
            return
        why = d.get("reason") or _out(d)[-400:] or "the landing step failed"
        r["failures"].append({"id": name, "why": f"not landed: {why}"})
        self.stop_at_end(f"the landing of {name} stopped: {why}")

    def stop_at_end(self, why: str) -> None:
        """A stop found at the run's end: it replaces "nothing left to build" (which it isn't, then), and follows
        any other reason."""
        if not self.stopped or self.results.get("nothingLeft"):
            self.stopped = why
        else:
            self.stopped = f"{self.stopped}; {why}"


# ---- the calls the program makes in this process --------------------------------------------------------


def call_review_units(x: Executor, node) -> tuple[str, dict]:
    """The review stage's own node: the units it reviews; the review pipeline's steps grow from it."""
    return "done", {"units": list(node.inputs.get("units") or [])}


def delivered_row(after: str, d: dict) -> dict:
    """A delivery as the run's result lists it (`delivered`): with a rebase's per-commit gates and their time."""
    row = {"after": after, "state": d.get("state"), "how": d.get("how", ""), "commit": d.get("commit", ""),
           "reason": d.get("reason", "")}
    if d.get("gates"):
        row["gates"] = [{k: g.get(k) for k in ("commit", "subject", "seconds", "verified")} for g in d["gates"]]
        row["gateSeconds"] = d.get("gateSeconds")
    return row


def gates_text(d: dict) -> str:
    """The per-commit gates of a delivery by rebase, for the run's log: ", 3 commits gated in 12.0 s (abc123
    4.0 s, ...)"; "" when none ran (a fast-forward, a merge)."""
    gates = [g for g in d.get("gates") or [] if isinstance(g, dict)]
    if not gates:
        return ""
    each = ", ".join(f"{str(g.get('commit') or '')[:7]} {g.get('seconds')} s"
                     + (" cached" if "cached" in str(g.get("verified") or "") else "") for g in gates)
    return f", {len(gates)} commit{'s' if len(gates) != 1 else ''} gated in {d.get('gateSeconds')} s ({each})"


def call_deliver(x: Executor, node) -> tuple[str, dict]:
    info = x.run.info()
    result = worktrees.deliver(x.worktree, x.run.id, str(info.get("target") or ""),
                               integrate=str(node.inputs.get("integrate") or "merge"))
    return ("done" if result.get("state") in ("delivered", "waiting") else "failed"), result


def call_proposal_branch(x: Executor, node) -> tuple[str, dict]:
    """The run put on its proposal's branch (`worktrees.start_on_proposal`)."""
    info = x.run.info()
    return "done", worktrees.start_on_proposal(x.worktree, x.run.id, str(node.inputs.get("proposal") or ""),
                                               str(info.get("target") or ""))


def call_land(x: Executor, node) -> tuple[str, dict]:
    """The run's proposal landed on its target when done (`worktrees.land_proposal`)."""
    info = x.run.info()
    result = worktrees.land_proposal(x.worktree, x.run.id, str(node.inputs.get("proposal") or ""),
                                     str(info.get("target") or ""), str(node.inputs.get("integrate") or "squash"),
                                     remote=bool(node.inputs.get("remote")))
    return ("done" if result.get("state") in ("delivered", "waiting", "pending") else "failed"), result


def call_record(x: Executor, node) -> tuple[str, dict]:
    """The run's lines in the worktree's runs log, once (`run.run_lines`): the `kind: run` line and a
    `kind: step` line per agent node (docs/SPEC.md §6.1)."""
    info = dict(node.inputs.get("info") or {})
    lines = run_lines(x.run, x.graph, "build", info.get("started"), info.get("tasks") or [], info.get("repairs"),
                      info.get("stopped") or "")
    row, lines = lines[0], lines[1:]
    path = runs_log(x.worktree)
    there = []
    if path.is_file():
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                there.append(json.loads(line))
            except ValueError:
                continue
    if any(isinstance(t, dict) and t.get("dagRun") == x.run.id for t in there):
        return "done", {"logged": False, "run": row["run"]}
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        for item in [row, *lines]:
            fh.write(json.dumps(item, sort_keys=True) + "\n")
    return "done", {"logged": True, "run": row["run"], "steps": len(lines)}


def call_record_commit(x: Executor, node) -> tuple[str, dict]:
    """The run's record committed on its branch on its own (`Verified: none (records only)`), when agents
    commit, the runs log changed and nothing else is uncommitted in the run's worktree: work left uncommitted
    (a review pending, a failed task, the user's commit to make) keeps the record beside it, in the worktree
    the run keeps. Nothing else is taken in."""
    rel = runs_log(x.worktree).relative_to(x.worktree).as_posix()
    env = clean_env()
    # Every untracked file by name: on the 0.9 layout the records' folder holds no tracked file before the first
    # record is committed, and git would name only the folder.
    status = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all"], cwd=x.worktree, capture_output=True,
                            text=True, env=env)
    changed = [line[3:] for line in status.stdout.splitlines() if line.strip()]
    if rel not in changed:
        return "done", {"committed": ""}
    if [c for c in changed if c != rel]:
        return "done", {"committed": "", "kept": "other changes are uncommitted in the run's worktree"}
    subprocess.run(["git", "add", "--", rel], cwd=x.worktree, check=True, capture_output=True, env=env)
    message = f"Record run {x.run.id}\n\nVerified: none (records only)\n"
    c = subprocess.run(["git", "commit", "-q", "-F", "-", "--", rel], cwd=x.worktree, input=message, capture_output=True,
                       text=True, env=env)
    if c.returncode != 0:
        return "failed", {"committed": "", "output": (c.stderr or c.stdout)[-400:]}
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=x.worktree, capture_output=True, text=True, env=env).stdout.strip()
    return "done", {"committed": head}


def call_request(x: Executor, node) -> tuple[str, dict]:
    """The request node (`forge.deliver_request`): the branch the run's work is on pushed and its pull or merge
    request created or edited from the records; noted in run.json as `request`, where `discipline run status`
    reads it. `state: nothing` when the branch holds nothing the target doesn't (no request to make)."""
    info, inputs = x.run.info(), node.inputs
    target = str(info.get("target") or "")
    proposal = str(inputs.get("proposal") or "")
    branch = str(info.get("proposalBranch") or "") if proposal else str(info.get("branch") or worktrees.branch_of(x.run.id))
    waiting: list = []
    if proposal:
        waiting = list(worktrees.proposal_state(x.worktree, proposal, target).get("waiting") or [])
    if not forge.commits(x.worktree, f"refs/heads/{target}", f"refs/heads/{branch}"):
        return "done", {"state": "nothing", "branch": branch, "target": target, "reason": f"{branch} has nothing {target} doesn't"}
    try:
        project = config.load("project", x.worktree, default={}, validate=False)
    except (config.ConfigError, OSError):
        project = {}
    override = config.delivery_forge(project) or None
    record = forge.gather(x.worktree, branch, target, run=x.run.id, proposal=proposal, reviews=inputs.get("reviews") or [],
                          cost=round(x.cost(), 4), seconds=round(x.clock() - x.started, 1), waiting=waiting)
    ready = not waiting
    result = forge.deliver_request(x.worktree, branch, target, record, agents_push=bool(inputs.get("agentsPush")),
                                   override=override, ready=ready, auto=bool(inputs.get("autoMerge")),
                                   integrate=str(inputs.get("integrate") or "merge"))
    result["ready"] = ready
    x.run.update(request={k: result.get(k) for k in ("state", "how", "forge", "number", "url", "branch", "target",
                                                      "ready", "autoMerge", "reason", "request") if k in result}
                 | {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(x.clock()))})
    return ("done" if result.get("state") == "delivered" else "failed"), result


CALLS = {"review-units": call_review_units, "deliver": call_deliver, "record": call_record, "record-commit": call_record_commit,
         "proposal-branch": call_proposal_branch, "land": call_land, "request": call_request, **run_review.CALLS}


# ---- starting and resuming a run --------------------------------------------------------------------


def pipeline_value(root: Path, settings: dict, name: str = PIPELINE) -> tuple[pipelines.Pipeline, dict]:
    """The pipeline `name` (the build's by default) in effect at `root`, checked against the fixed rules."""
    return load_pipeline(name, root, settings)


def bounds_of(stages: dict[str, dict], review_stages: dict[str, dict] | None = None) -> dict[str, int]:
    """The graph's bounds: rounds and steps per round (generous: they keep a broken program finite), the
    one repair, widening and batch repair the pipeline allows, and the review stage's delta reviews."""
    max_tasks = int((stages.get("plan") or {}).get("maxTasks") or 8)
    return {"round": max(64, 8 * max_tasks), "step": 1000,
            "repair": int((stages.get("repair") or {}).get("repairs", 1)), "widen": 1,
            "batch-repair": int((stages.get("batch-repair") or {}).get("repairs", 1)),
            "delta": run_review.bounds_of(review_stages or {})["delta"]}


def concurrency_of(stages: dict[str, dict]) -> dict[str, int]:
    return {"agent": int((stages.get("build") or {}).get("concurrency") or 1), "command": 1, "commit": 1,
            "deliver": 1, "review": 1}


NEXT = (
    ("did not complete; nothing committed", "read the review's logs (`reviews` in the result): the units that failed "
                                            "stay unmarked; review them (`/discipline:review-loop` in the run's worktree), "
                                            "then commit, or start the run again"),
    ("nothing left to build", "nothing: every task that can be built is built"),
    ("task limit reached", "start another run for the rest"),
    ("nothing ready", "see `waiting` (`discipline tasks plan`): what each remaining task waits for"),
    ("usage limit", "wait until the usage falls below the limit, then start the run again"),
    ("budget", "start another run, with a larger budget if the work needs one"),
    ("blocking", "answer the blocking question in docs/assumptions/, then start the run again"),
    ("delivery stopped", "resolve what the delivery names in the run's branch, then deliver it (`discipline run deliver`)"),
    ("landing of", "resolve what it names on the proposal's branch (discipline/proposal/<name>), then start a run for "
                   "the proposal again: its end lands it"),
    ("`delivery.unit` is proposal", "start the run with `--proposal <name>`"),
    ("push failed", "decide whether to push the delivered commit by hand: never with --force"),
    ("delivered as", "a person reviews and merges the request (it merges itself with `delivery.autoMerge: true`); "
                     "`discipline run status <run>` shows its state"),
    ("the request stopped", "resolve what it names (the remote, the forge's login, `delivery.forge`), then start the run "
                            "again: its end pushes the branch and opens the request"),
    ("`delivery.via` is pr", "set `commits.push: agent` in the project settings, or deliver by merge (`delivery.via: merge`)"),
)


def next_step(stopped: str | None) -> str:
    """What a person does next after a run stopped for `stopped`, in a line."""
    text = (stopped or "nothing left to build").lower()
    for key, step in NEXT:
        if key in text:
            return step
    return ("read the reason and the failures: fix what they name (the task stays building, `discipline tasks list`), "
            "then start the run again")


def review_stages_for(options: dict, root: Path, settings: dict) -> dict[str, dict]:
    """The review pipeline's stages the review stage runs ({} with the review off: nothing of it runs)."""
    if (options or {}).get("review", True) is False:
        return {}
    return stages_of(load_pipeline(run_review.PIPELINE, root, settings)[1])


def _execute(run: runs.Run, worktree: Path, options: dict, settings: dict, value: dict,
             make_runner: Callable[[str], runners.Runner], clock: Callable[[], float]) -> dict:
    stages = stages_of(value)
    review_stages = review_stages_for(options, worktree, settings)
    out, x, end = execute_pipeline(run, worktree, Build(options, stages, review_stages), options=options, settings=settings,
                                   stage_maps=[stages, review_stages], bounds=bounds_of(stages, review_stages), calls=CALLS,
                                   concurrency=concurrency_of(stages), make_runner=make_runner, clock=clock)
    out = {**out, "runId": run.id, "steps": agent_steps(x.graph), "worktree": end, "ran": x.ran,
           "next": next_step(out.get("stopped"))}
    run.append({"event": "run-stopped", "at": clock(), "reason": out.get("stopped") or "nothing left to build",
                "next": out["next"], "done": True, "kept": end.get("reason", "")})
    return out


def _executor(make_runner: Callable[[str], runners.Runner] | None, clock: Callable[[], float]):
    return lambda run, worktree, options, settings, value: _execute(run, worktree, options, settings, value,
                                                                     make_runner or runners.get_runner, clock)


def start(cwd: Path | str, options: dict | None = None, make_runner: Callable[[str], runners.Runner] | None = None,
          clock: Callable[[], float] = time.time) -> dict:
    """A new build run of the repository at `cwd` (`run.start_pipeline`): the pipeline and the runners checked
    (Refused, nothing made, when they can't run), the run's folder, worktree and branch made from the target
    (`options["target"]`, else the branch the primary worktree has checked out), then the pipeline run to its
    end. Returns the program's result with the run's id, its agent steps, what became of its worktree and the
    next step."""
    return start_pipeline(PIPELINE, cwd, options, _executor(make_runner, clock), clock, extra_stages=review_stages_for)


def resume(cwd: Path | str, run_id: str, make_runner: Callable[[str], runners.Runner] | None = None,
           clock: Callable[[], float] = time.time) -> dict:
    """Continue the run `run_id` from its events, in its worktree, with its process now this one; a writing node it
    left running (a crash, `run stop`) gets its checkpoint first (`run_review.checkpoint_interrupted`)."""
    return resume_pipeline(PIPELINE, cwd, run_id, run_review.resumer(_executor(make_runner, clock)))
