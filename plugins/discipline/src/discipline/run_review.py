"""The review pipeline of the DAG runner (docs/proposals/dag-runner.md §3.4, the review half; docs/SPEC.md §6.1,
§6.2, §6.3, §6.6, §6.9 "The review pipeline"): what `/discipline:review-loop` does, run by the executor
(`run.py`) in a worktree of the run's own, and the build pipeline's review stage.

Every decision stays in the CLI commands the review loop calls (`review.py`) and in the order and rules of
`workflows/review-loop.js`, which this module follows branch by branch (not line by line): `review plan`
(the plan's units then claimed for the run), one read-only reviewer per unit, one skeptic per unit with
findings (and one for the open findings carried from earlier runs), asked once more for the findings it gave
no verdict on, the second verifier for refuted critical or high findings in the second-opinion lenses
(asked once more too), `review touched` (a change during the read-only phases means nothing is fixed or
marked), the fixer and up to `maxDelta` delta reviews of its diff, then `review record` and `review mark`.
The roles' `--input` files are written by the executor right before the agent that reads them, with the
plan's `run` in them (§6.6), instead of by an extra agent. The read-only agents run each in a detached worktree of
its own at the run's worktree's tree (`pin-nodes` before them, `unpin-nodes` after: an edit there is discarded and
fails the review as `review touched` does); a writing agent that ends other than ok leaves its tree as a checkpoint
(`checkpoint`), and a resume checkpoints the writing nodes the run left running first (node-worktrees-and-delivery
§3.5).

    Review(options, stages)     the program: standalone (`start`), or inside the build pipeline (`Review.run`)
    start(cwd, options)         a new review run: its worktree and branch, the program run to its end
    resume(cwd, run_id)         a review run continued from its events
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Callable

from . import config, paths, runners, runs, worktrees
from .graph import WHOLE_TREE
from .run import (NO_PROMPT, PROMPT_HASH, RECORDED, REVIEW_STAGE, UNSAFE, Context, Executor, Step, Stopped, agent_steps, prompts,
                  execute_pipeline, resume_pipeline, stages_of, start_pipeline)
from .run import Refused  # noqa: F401  (re-exported: callers of start and resume catch it from here)

PIPELINE = "review"
OUTCOMES = "outcomes.tmp.json"   # in the review records (`paths`): what the record step reads
STAGE = REVIEW_STAGE          # the `stage` input of the review's agent nodes: the build's record leaves them to `review record`
SECOND_OPINION = ("security", "supply-chain")
_ID = re.compile(r"^\s*\[?([\w.-]+#\d+)", re.ASCII)

# ---- the agents' answers (the schemas of workflows/review-loop.js) ------------------------------------------

def finding_schema(lenses: list[str]) -> dict:
    return {
        "type": "object",
        "properties": {
            "lens": {"type": "string", "enum": lenses},
            "severity": {"type": "string", "enum": ["critical", "high", "medium", "low"]},
            "file": {"type": "string"},
            "line": {"type": "number"},
            "title": {"type": "string"},
            "type": {"type": "string", "enum": ["defect", "question"],
                     "description": "question: the written intent does not settle the behaviour; the user decides"},
            "kind": {"type": "string", "pattern": "^[a-z0-9]+(-[a-z0-9]+)*$",
                     "description": "what sort of problem it is, as a short kebab-case slug (e.g. missing-test, unvalidated-input): "
                                    "one the checklist suggests or an earlier finding used where one fits, so repeats can be counted"},
            "scenario": {"type": "string", "description": "defect: the failure scenario; question: what is unclear and why it matters"},
            "fix": {"type": "string", "description": "defect: the fix; question: the recommended option"},
            "options": {"type": "array", "items": {"type": "string"},
                        "description": "question only: the options, the current behaviour among them"},
            "blocking": {"type": "boolean",
                         "description": "question only: true only when it meets the blocking bar in the prompt; almost always false"},
        },
        "required": ["lens", "severity", "file", "title", "kind", "scenario", "fix"],
    }


def review_schema(lenses: list[str]) -> dict:
    return {
        "type": "object",
        "properties": {
            "findings": {"type": "array", "items": finding_schema(lenses)},
            "coverage": {"type": "array", "items": {"type": "object", "properties": {
                "lens": {"type": "string", "enum": lenses}, "summary": {"type": "string"}}, "required": ["lens", "summary"]}},
            "skipped": {"type": "array", "items": {"type": "string"},
                        "description": "files you were to read and did not read in full: in a diff review, changed files whose "
                                       "changes you did not all read"},
            "promptHash": PROMPT_HASH,
        },
        "required": ["findings", "coverage", "skipped"],
    }


VERDICTS = {
    "type": "object",
    "properties": {
        "verdicts": {"type": "array", "items": {"type": "object", "properties": {
            "index": {"type": "number"}, "real": {"type": "boolean"}, "reason": {"type": "string"}},
            "required": ["index", "real", "reason"]}},
        "promptHash": PROMPT_HASH,
    },
    "required": ["verdicts"],
}
_QUESTION = {
    "type": "object",
    "properties": {"unclear": {"type": "string"}, "options": {"type": "array", "items": {"type": "string"}},
                   "recommended": {"type": "string"}},
    "required": ["unclear", "options", "recommended"],
}
FIXED = {
    "type": "object",
    "properties": {
        "fixed": {"type": "array", "items": {"type": "string"}},
        "rejected": {"type": "array", "items": {"type": "object", "properties": {
            "id": {"type": "string"}, "justification": {"type": "string"},
            "question": {**_QUESTION, "description": "only when the fix needs a blocking product decision (see the prompt): the question for people"}},
            "required": ["id", "justification"]}},
        "assumed": {"type": "array",
                    "description": "ids built on an assumption: every question you were asked to build, and every finding whose fix "
                                   "needed a product decision you made on the recommended option",
                    "items": {"type": "object", "properties": {
                        "id": {"type": "string"},
                        "question": {**_QUESTION, "description": "for a finding (not one of the questions you were given): the question you settled"}},
                        "required": ["id"]}},
        "gatePassing": {"type": "boolean"},
        "gateFailures": {"type": "array", "items": {"type": "string"}},
        "promptHash": PROMPT_HASH,
    },
    "required": ["fixed", "rejected", "gatePassing", "gateFailures"],
}

# What a finding's description needs (the prompt's `describe`), so the input stays small.
FINDING_KEYS = ("id", "unit", "type", "lens", "severity", "title", "file", "line", "scenario", "fix", "options", "verdict")


def for_prompt(f: dict) -> dict:
    return {k: f[k] for k in FINDING_KEYS if k in f}


def is_question(f: dict) -> bool:
    return f.get("type") == "question"


def no_prompt(r) -> bool:
    """A reviewer that got no prompt reviewed nothing (its skip says so)."""
    return isinstance(r, dict) and isinstance(r.get("skipped"), list) and any(str(s).startswith(NO_PROMPT) for s in r["skipped"])


def id_of(x) -> str:
    """A finding's id from what a fixer reported: fixers sometimes say "id: what I did"; the leading id counts."""
    m = _ID.match(str(x))
    return m.group(1) if m else str(x).strip()


def clip(t, n: int):
    return str(t)[:n] if t else None


def real_skips(rev, sel: dict) -> list:
    """The skips that make a review partial (review-loop.js `realSkips`): every skip of a full review; in a
    diff review only a skip that names a changed file as a whole path (a skip naming a changed file is never
    dropped; `changed` lists only files that still exist)."""
    skipped = (rev or {}).get("skipped") or []
    if not sel.get("since") or not isinstance(sel.get("changed"), list):
        return list(skipped)

    def names(s: str, p: str) -> bool:
        return re.search(r"(?:^|[^\w.-])" + re.escape(p) + r"(?:$|[^\w./-]|[.](?![\w/-]))", s, re.ASCII) is not None
    return [s for s in skipped if any(names(str(s), str(p)) for p in sel["changed"])]


def last_list(text: str):
    """The last line of `text` that parses as a JSON list (`review touched` prints one), None when none does."""
    for line in reversed((text or "").splitlines()):
        line = line.strip()
        if line.startswith("["):
            try:
                value = json.loads(line)
            except ValueError:
                continue
            if isinstance(value, list):
                return value
    return None


class Review:
    """The review pipeline's program: `workflows/review-loop.js`'s control flow over the CLI's commands, each a
    step. `options`: maxUnits, units, lenses, maxDelta, stopAt, stopAt5h (as the workflow's arguments);
    `stages` the review pipeline's stages by kind (their `maxUnits` and `maxDelta` when the options don't
    give them)."""

    def __init__(self, options: dict | None, stages: dict[str, dict]) -> None:
        self.opts = dict(options or {})
        self.stages = stages
        plan_stage, delta_stage = stages.get("plan") or {}, stages.get("delta") or {}
        self.max_units = int(self.opts.get("maxUnits") or plan_stage.get("maxUnits") or 8)
        md = self.opts.get("maxDelta")
        self.max_delta = int(delta_stage.get("maxDelta", 2) if md is None else md)
        self.stop_at, self.stop_at_5h = self.opts.get("stopAt"), self.opts.get("stopAt5h")
        self.guarded = bool(self.stop_at or self.stop_at_5h)
        self.quota_args = [*(["--stop-at", str(self.stop_at)] if self.stop_at else []),
                           *(["--stop-at-5h", str(self.stop_at_5h)] if self.stop_at_5h else [])]
        self.limits_text = ", ".join([*([f"week {self.stop_at}%"] if self.stop_at else []),
                                      *([f"5h {self.stop_at_5h}%"] if self.stop_at_5h else [])])
        self.planned: list[str] = []
        self.claimed: list[str] = []
        self.logs: list[str] = []

    # ---- standalone ---------------------------------------------------------------------------------------

    def __call__(self, ctx: Context):
        used: set[str] = set()

        def label(name: str) -> str:
            if name not in used:
                used.add(name)
                return name
            n = 2
            while f"{name}#{n}" in used:
                n += 1
            used.add(f"{name}#{n}")
            return f"{name}#{n}"
        try:
            result = yield from self.run(ctx, label, "")
        except Stopped as e:
            # A budget spent mid-review: nothing is recorded or marked, so every unit is reviewed again later.
            result = {"stopped": f"{e}: the review stops; nothing is recorded or marked", "budget": str(e),
                      "failedUnits": list(self.planned), "logs": self.logs}
            if self.claimed:
                yield self.call("release-units", "release-units", final=True, units=list(self.claimed))
        return result

    # ---- steps --------------------------------------------------------------------------------------------

    def cmd(self, name: str, *argvs: list, files: dict | None = None, cleanup=(), parent: str | None = None) -> Step:
        inputs: dict = {"argvs": [[str(a) for a in argv] for argv in argvs]}
        if files:
            inputs["files"] = files
        if cleanup:
            inputs["cleanup"] = list(cleanup)
        return Step(self.label(name), "command", inputs, parent=self.root if parent is None else parent, grow="step")

    def agent(self, name: str, role: str, args: list, schema: dict, refs: dict, files: dict | None = None,
              grow: str = "step", read_only: bool = True) -> Step:
        inputs = {"role": role, "args": [str(a) for a in args], "schema": schema, "refs": refs, "stage": STAGE}
        if files:
            inputs["files"] = files
        step = Step(self.label(name), "agent", inputs, parent=self.root, grow=grow,
                    resources=() if read_only else (WHOLE_TREE,))
        self.agent_ids.append(step.id)
        return step

    def call(self, name: str, fn: str, final: bool = False, **args) -> Step:
        return Step(self.label(name), "command", {"call": fn, **args}, parent=self.root, final=final)

    def pinned(self, steps: list[Step]):
        """Read-only agent steps run each in a detached worktree of its own at the run's worktree's tree
        (node-worktrees-and-delivery §3.5): made before them (`pin-nodes`), checked and removed after them
        (`unpin-nodes`, even when a budget is spent), so an edit never reaches the run's worktree; the nodes that
        edited go in `self.edited` with their files. A step that got no worktree doesn't run (its answer None).
        Their answers, in order."""
        if not steps:
            return []
        pin = yield self.call("pin", "pin-nodes", nodes=[s.id for s in steps])
        made = pin.get("nodes") if isinstance(pin, dict) and isinstance(pin.get("nodes"), dict) else {}
        tree = str(pin.get("tree") or "") if isinstance(pin, dict) else ""
        trees = pin.get("trees") if isinstance(pin, dict) and isinstance(pin.get("trees"), dict) else {}
        failed = pin.get("failed") if isinstance(pin, dict) and isinstance(pin.get("failed"), dict) else {}
        for s in steps:
            if s.id in made:
                s.inputs["where"] = str(made[s.id])
            else:
                why = failed.get(s.id) or (str(pin.get("output") or "") if isinstance(pin, dict) else "") or "the pin step failed"
                self.log(f"{s.id} got no worktree of its own, so it did not run: {str(why)[:300]}")
        runnable = [s for s in steps if s.id in made]
        unpin = {s.id: str(trees.get(s.id) or tree) for s in runnable}
        try:
            got = (yield runnable) if runnable else []
        except Stopped:
            if unpin:
                yield self.call("unpin", "unpin-nodes", final=True, nodes=unpin)
            raise
        if unpin:
            checked = yield self.call("unpin", "unpin-nodes", final=True, nodes=unpin)
            changed = checked.get("changed") if isinstance(checked, dict) and isinstance(checked.get("changed"), dict) else {}
            for nid, files in changed.items():
                self.edited[nid] = [str(f) for f in files or []]
                self.log(f"{nid} edited files in its read-only worktree ({', '.join(self.edited[nid])}): the edit was "
                         "discarded and the node failed")
        answers = dict(zip([s.id for s in runnable], got))
        return [answers.get(s.id) for s in steps]

    def checkpoint(self, step: Step):
        """A writing step that ended other than ok: its worktree's tree kept as its checkpoint (`checkpoint`)."""
        got = yield self.call(f"checkpoint:{step.id}", "checkpoint", node=step.id)
        if isinstance(got, dict) and got.get("state") == "written":
            self.log(f"{step.id} ended before finishing ({got.get('reason')}): its work is kept as {got.get('ref')}")
            return got
        return None

    def input_file(self, label: str) -> str:
        """Where the input of the step `label` goes (review-loop.js `inputFile`): no two steps of a review share
        one, even where their labels do or differ only in characters a file name can't hold."""
        base = f"{prompts(self.ctx.worktree)}/{UNSAFE.sub('-', label)}"
        file, n = f"{base}.json", 2
        while file in self.inputs:
            file, n = f"{base}-{n}.json", n + 1
        self.inputs.add(file)
        return file

    def with_run(self, data: dict) -> dict:
        return {"run": self.run_id, **data}

    def log(self, line: str) -> None:
        self.logs.append(line)

    # ---- the program --------------------------------------------------------------------------------------

    def run(self, ctx: Context, label: Callable[[str], str], parent: str):
        """The review, its first step grown from `parent` ("" for a run's first node): what review-loop.js
        returns, as a dict. `label(name)` gives each step's node id (unique in the run)."""
        self.ctx, self.label, self.root = ctx, label, parent
        self.logs = []
        self.inputs: set[str] = set()
        self.agent_ids: list[str] = []
        self.edited: dict[str, list[str]] = {}
        self.planned, self.claimed = [], []
        argv = ["review", "plan", "--max-units", str(self.max_units)]
        for u in self.opts.get("units") or []:
            argv += ["--unit", str(u)]
        for lens in self.opts.get("lenses") or []:
            argv += ["--lens", str(lens)]
        step = self.cmd("plan", [*argv, *self.quota_args], parent=parent)
        got = yield step
        self.root = step.id
        plan = got.get("json") if isinstance(got, dict) and got.get("ok") else None
        if not isinstance(plan, dict) or not isinstance(plan.get("selected"), list):
            return {"aborted": True, "reason": "the plan step failed: " + str((got or {}).get("output") or "")[-300:], "logs": self.logs}
        self.run_id = plan["run"] if isinstance(plan.get("run"), (int, float)) and not isinstance(plan.get("run"), bool) else None
        second = plan.get("secondOpinion") if isinstance(plan.get("secondOpinion"), list) and plan["secondOpinion"] else SECOND_OPINION
        lenses = plan.get("lenses")
        lenses = list(lenses) if isinstance(lenses, list) else list((lenses or {}).keys()) if isinstance(lenses, dict) else []
        if not lenses:
            return {"aborted": True, "reason": f"no lenses in {config.rel('units', self.ctx.worktree)} (run discipline lenses apply)",
                    "logs": self.logs}
        quota = plan.get("quota") or {}
        if self.guarded:
            self.log(f"usage: {self.usage(quota) if quota.get('known') else 'unknown'} (stop at {self.limits_text})")
        selected = [s for s in plan["selected"] if isinstance(s, dict) and s.get("unit")]
        if self.guarded and not quota.get("ok", True):
            return {"stoppedForQuota": True, "week": quota.get("week"), "fiveHour": quota.get("five_hour"), "stopAt": self.stop_at,
                    "stopAt5h": self.stop_at_5h, "remainingUnits": int(plan.get("remainingUnits") or 0) + len(selected),
                    "logs": self.logs}
        self.planned = [s["unit"] for s in selected]
        open_rows = [{**f, "id": f"open#{i + 1}"} for i, f in enumerate(plan.get("open") or []) if isinstance(f, dict)]
        carried_all = [{**f, "verdict": "confirmed in an earlier run; fix was deferred"} for f in open_rows if f.get("confirmed") is True]
        carried = [f for f in carried_all if not is_question(f)]
        carried_questions = [f for f in carried_all if is_question(f)]
        reverify = [f for f in open_rows if f.get("confirmed") is not True]
        uncovered = plan.get("uncovered") or []
        if open_rows:
            self.log(f"{len(open_rows)} open findings carried over from earlier runs ({len(reverify)} to verify first)")
        if uncovered:
            self.log(f"files not covered by any unit (add them to {config.rel('units', self.ctx.worktree)}): {', '.join(uncovered)}")
        if not selected and not open_rows:
            self.log("every (unit, lens) pair is current — nothing to review")
            return {"clean": True, "remainingUnits": 0, "uncovered": uncovered, "logs": self.logs}
        listing = " ".join(f"{s['unit']}[{','.join(s.get('lenses') or [])}]" for s in selected)
        self.log(f"reviewing {listing}; {plan.get('remainingUnits') or 0} more units pending after this run")

        # The plan's units are the run's until the review ends (docs/proposals/dag-runner.md §3.6); a unit another
        # run claimed meanwhile is not reviewed here, and counts as failed.
        failed_units: list[str] = []
        if selected:
            claim = yield self.call("claim-units", "claim-units", units=[s["unit"] for s in selected])
            self.claimed = list(claim.get("claimed") or []) if isinstance(claim, dict) else []
            held = [s["unit"] for s in selected if s["unit"] not in self.claimed]
            if held:
                self.log(f"claimed by another run meanwhile, not reviewed here: {', '.join(held)}")
                failed_units += held
                selected = [s for s in selected if s["unit"] in self.claimed]
        review = review_schema(lenses)

        # ---- review + verify
        reviewers = [self.agent(f"review:{s['unit']}", "reviewer", [s["unit"], *(["--run", self.run_id] if self.run_id is not None else [])],
                                review, {"unit": s["unit"], "lenses": s.get("lenses") or [], **({"since": s["since"]} if s.get("since") else {})})
                     for s in selected]
        answers = yield from self.pinned(reviewers)
        results = []
        for sel, rev in zip(selected, answers):
            if not isinstance(rev, dict) or no_prompt(rev):
                results.append({"sel": sel, "failed": True, "findings": []})
                continue
            findings = [{**f, "unit": sel["unit"], "id": f"{sel['unit']}#{i + 1}"}
                        for i, f in enumerate(rev.get("findings") or []) if isinstance(f, dict)]
            results.append({"sel": sel, "rev": rev, "findings": findings})
        groups = [(r["sel"]["unit"], r["findings"]) for r in results if r["findings"]]
        if reverify:
            groups.append(("carried", reverify))
        verified = (yield from self.verify(groups, second)) if groups else []
        by_scope = iter(verified)
        for r in results:
            if r["findings"]:
                r["findings"] = next(by_scope)
        reverified = next(by_scope) if reverify else []
        failed_now = [s["unit"] for s in selected if not any(r["sel"]["unit"] == s["unit"] and not r.get("failed") for r in results)]
        failed_units += failed_now
        partial_units = [r["sel"]["unit"] for r in results if r.get("rev") and real_skips(r["rev"], r["sel"])]
        if failed_now:
            self.log(f"review failed for: {', '.join(failed_now)} — they stay unmarked")
        if partial_units:
            self.log(f"partial review (files skipped) for: {', '.join(partial_units)} — they stay unmarked")

        found = [f for r in results for f in r["findings"]] + reverified
        confirmed = [f for f in found if not is_question(f) and f.get("real") in (True, None)]
        questions = [f for f in found if is_question(f) and f.get("real") is True] + carried_questions
        waiting = [f for f in questions if f.get("blocking") is True]
        to_assume = [f for f in questions if f.get("blocking") is not True]
        assumed_outcomes: list[dict] = []
        rejected_by_verifier = [f for f in found if f.get("real") is False]
        unverified = [f for f in found if f.get("real") is None and is_question(f)]
        flaky = [f for f in found if f.get("flaky")]
        disputed = [f for f in found if f.get("disputed")]
        self.log(f"{len(found)} findings: {len(confirmed)} confirmed, {len(rejected_by_verifier)} refuted, {len(unverified)} unverified, "
                 f"{len(questions)} questions ({len(to_assume)} to build on the recommendation, {len(waiting)} waiting for people)")
        if flaky:
            self.log(f"verifiers gave no verdict twice for {', '.join(f['id'] for f in flaky)}: a flake to investigate "
                     "(defects among them go to the fixer as reported)")
        if disputed:
            self.log(f"{len(disputed)} serious findings refuted by one verifier but upheld by a second — sent to the fixer: "
                     f"{', '.join(f['id'] for f in disputed)}")

        # ---- the read-only phases changed nothing
        touched_units = [s["unit"] for s in selected]
        stray: list | None = []
        if touched_units:
            t = yield self.cmd("touched", ["review", "touched", *[a for u in touched_units for a in ("--unit", u)]])
            stray = last_list(t.get("output")) if isinstance(t, dict) and t.get("ok") else None
        edits = sorted({f for files in self.edited.values() for f in files})
        if edits and (isinstance(stray, list) or not touched_units):
            # `review touched` sees the run's worktree; a read-only node's edit in its own worktree counts the same.
            stray = sorted({*(stray or []), *edits})
        read_only_held = isinstance(stray, list) and not stray
        if not read_only_held:
            self.log("could not check that the reviewers wrote nothing — not fixing or marking anything this run" if stray is None
                     else f"files changed during the read-only phases: {', '.join(map(str, stray))} — not fixing or marking anything "
                          "this run; inspect them with git diff")
            failed_units += touched_units

        # ---- fix + delta review
        self.outcomes: list[dict] = []
        record = self.record
        for f in rejected_by_verifier:
            record(f, "rejected", f.get("verdict"))
        for f in waiting:
            record(f, "question", f.get("verdict"))
        for f in unverified:
            record(f, "open", "no verifier gave a verdict (twice): verified again next run")

        def put_off(fs, why):
            for f in fs:
                record({**f, "type": "question", "blocking": False}, "open", why)

        def not_built(fs, why):
            for f in fs:
                record({**f, "blocking": False}, "question", why)

        def built_on(f, q, why):
            a = {**f, "type": "question", "scenario": q.get("unclear"), "options": q.get("options"), "fix": q.get("recommended")} if q else f
            assumed_outcomes.append(a)
            record(a, "assumed", why)

        gate = {"gatePassing": None, "gateFailures": []}
        stopped_for_quota = False
        to_fix = carried + confirmed
        if not read_only_held:
            for f in to_fix:
                record(f, "open", "not fixed: files changed during the read-only phases")
            put_off(to_assume, "not built yet: files changed during the read-only phases")
            to_fix, to_assume = [], []
        fixed_units = list(dict.fromkeys(f["unit"] for f in to_fix + to_assume if f.get("unit")))
        delta_history: list[str] = []
        unreviewed_fix = False
        repairs = 0
        d = 0
        while to_fix or to_assume:
            if not (yield from self.quota_ok("fix" if d == 0 else f"fix:delta{d}")):
                stopped_for_quota = True
                for f in to_fix:
                    record(f, "open", f"deferred: weekly usage guard ({self.stop_at}%)")
                put_off(to_assume, f"not built yet: usage guard ({self.limits_text})")
                break
            if d > 0:
                repairs += 1
            fix_label = "fix" if d == 0 else f"fix:delta{d}"
            fix_input = self.input_file(fix_label)
            data = self.with_run({"findings": [for_prompt(f) for f in to_fix], "assume": [for_prompt(f) for f in to_assume],
                                  "waiting": [{"title": q.get("title"), "file": q.get("file"), "scenario": q.get("scenario")} for q in waiting]})
            fix_step = self.agent(fix_label, "fixer", ["--input", fix_input], FIXED,
                                  {"findings": [f["id"] for f in to_fix], "assume": [f["id"] for f in to_assume], "input": fix_input},
                                  files={fix_input: data}, read_only=False)
            fix = yield fix_step
            if fix is None:
                yield from self.checkpoint(fix_step)
            if not isinstance(fix, dict):
                for f in to_fix:
                    record(f, "open", "fixer failed")
                put_off(to_assume, "not built yet: fixer failed")
                self.log("fixer failed — findings recorded as open")
                break
            gate = fix
            unreviewed_fix = True
            fixed_ids = {id_of(x) for x in fix.get("fixed") or []}
            rejected = [r for r in fix.get("rejected") or [] if isinstance(r, dict)]
            rej = {id_of(r.get("id")): r.get("justification") for r in rejected}
            asked = {id_of(r.get("id")): r for r in rejected if isinstance(r.get("question"), dict)}
            assumed_by_id = {id_of(a.get("id")): a for a in fix.get("assumed") or [] if isinstance(a, dict)}
            for f in to_fix:
                q, a = asked.get(f["id"]), assumed_by_id.get(f["id"])
                if q:
                    question = {**f, "type": "question", "scenario": q["question"].get("unclear"), "options": q["question"].get("options"),
                                "fix": q["question"].get("recommended"), "blocking": True}
                    waiting.append(question)
                    record(question, "question", f"fixer: {q.get('justification')}")
                elif a and isinstance(a.get("question"), dict):
                    built_on(f, a["question"], "fixer built its recommendation")
                elif a:
                    built_on({**f, "type": "question"}, None, "fixer built it on an assumption it did not describe")
                elif f["id"] in rej:
                    record(f, "rejected", f"fixer: {rej[f['id']]}")
                else:
                    record(f, "fixed" if f["id"] in fixed_ids else "open", "" if f["id"] in fixed_ids else "fixer did not report it")
            for f in to_assume:
                q = asked.get(f["id"])
                if q:
                    question = {**f, "type": "question", "scenario": q["question"].get("unclear") or f.get("scenario"),
                                "options": q["question"].get("options") or f.get("options"),
                                "fix": q["question"].get("recommended") or f.get("fix"), "blocking": True}
                    waiting.append(question)
                    record(question, "question", f"fixer: {q.get('justification')}")
                elif f["id"] in assumed_by_id or f["id"] in fixed_ids:
                    built_on(f, None, "built on the recommended option")
                elif f["id"] in rej:
                    not_built([f], f"not built: {rej[f['id']]}")
                else:
                    put_off([f], "not built yet: the fixer did not report it")
            unreported = sum(1 for f in to_fix if f["id"] not in fixed_ids and f["id"] not in rej and f["id"] not in assumed_by_id)
            if unreported:
                self.log(f"fixer did not report {unreported} of {len(to_fix)} findings — recorded as open for the next run")
            if asked:
                self.log(f"fixer handed {len(asked)} finding(s) back as questions for people (blocking)")
            built_now = sum(1 for f in to_assume if f["id"] not in asked and (f["id"] in assumed_by_id or f["id"] in fixed_ids)) \
                + sum(1 for f in to_fix if f["id"] not in asked and f["id"] in assumed_by_id)
            if built_now:
                self.log(f"{built_now} question(s) built on the recommended option — listed in docs/assumptions/ for people")
            to_assume = []

            if not (yield from self.quota_ok(f"delta{d + 1}")):
                stopped_for_quota = True
                self.log("fixer changes not delta-reviewed — reviewed units stay unmarked so they are re-checked later")
                failed_units += [s["unit"] for s in selected]
                break
            delta_lenses = [x for x in lenses if any(f.get("lens") == x for f in to_fix) or any(x in (s.get("lenses") or []) for s in selected)]
            delta_units = [s["unit"] for s in selected if s["unit"] in fixed_units] or [s["unit"] for s in selected]
            built = [f"{f.get('file')}: {f.get('title')} (built: {f.get('fix')})" for f in assumed_outcomes]
            delta_label = f"delta:{d + 1}"
            delta_input = self.input_file(delta_label)
            data = self.with_run({"units": delta_units, "lenses": [self.delta_lens(x, selected, fixed_units) for x in delta_lenses],
                                  "fixedUnits": fixed_units, "built": built, "raised": list(delta_history)})
            delta_step = self.agent(delta_label, "delta-reviewer", ["--input", delta_input], review,
                                    {"units": delta_units, "lenses": delta_lenses, "input": delta_input},
                                    files={delta_input: data}, grow="delta")
            delta = (yield from self.pinned([delta_step]))[0]
            if delta_step.id in self.edited:
                self.log("the delta reviewer edited files — fixer changes are not re-reviewed; units stay unmarked for safety")
                failed_units += [s["unit"] for s in selected]
                break
            if not isinstance(delta, dict) or no_prompt(delta):
                self.log("delta review failed — fixer changes are not re-reviewed; units stay unmarked for safety")
                failed_units += [s["unit"] for s in selected]
                break
            unreviewed_fix = False
            delta_findings = [{**f, "id": f"delta{d + 1}#{i + 1}"} for i, f in enumerate(delta.get("findings") or []) if isinstance(f, dict)]
            for f in delta_findings:
                if is_question(f) and f.get("blocking") is True:
                    waiting.append(f)
                    record(f, "question", "raised by the delta review")
            to_assume = [f for f in delta_findings if is_question(f) and f.get("blocking") is not True]
            to_fix = [f for f in delta_findings if not is_question(f)]
            delta_history += [f"{f.get('file')}: {f.get('title')}" for f in delta_findings]
            self.log(f"delta {d + 1}: {len(to_fix)} findings in the fixer's changes")
            if (to_fix or to_assume) and d + 1 >= self.max_delta:
                for f in to_fix:
                    record(f, "open", "found in delta review after the last fix pass")
                put_off(to_assume, "not built yet: raised by the delta review after the last fix pass")
                self.log(f"delta limit reached — {len(to_fix)} findings and {len(to_assume)} questions recorded as open for the next run")
                break
            d += 1

        # ---- record
        no_advance = unreviewed_fix or not read_only_held
        mark_pairs = [f"{r['sel']['unit']}:{x}" for r in results
                      if not r.get("failed") and r.get("rev") and not real_skips(r["rev"], r["sel"]) and r["sel"]["unit"] not in failed_units
                      for x in r["sel"].get("lenses") or []]
        run_info = {"agents": len(self.agent_ids), "repairs": repairs,
                    "flakes": [{"lens": f.get("lens"), "unit": f.get("unit"), "file": f.get("file"), "title": f.get("title")} for f in flaky]}
        steps = self.ctx.steps(self.agent_ids)
        outcomes = paths.under("review", self.ctx.worktree, OUTCOMES)
        rec = yield self.cmd("record", ["review", "record", outcomes], ["review", "mark", *(["--no-advance"] if no_advance else []), *mark_pairs],
                             ["review", "status"], files={outcomes: {"outcomes": self.outcomes, "run": {**run_info, "steps": steps}}},
                             cleanup=[outcomes])
        out = str((rec or {}).get("output") or "") if isinstance(rec, dict) else ""
        m = RECORDED.search(out)
        recorded = int(m.group(1)) if m else None
        record_ok = bool(isinstance(rec, dict) and rec.get("ok") and recorded == len(self.outcomes))
        if recorded is not None and recorded != len(self.outcomes):
            self.log(f"record step wrote {recorded} rows, expected {len(self.outcomes)} — check "
                     f"{paths.under('review', self.ctx.worktree, 'history.jsonl')}")
        if self.claimed:
            # Final: the review is recorded and marked, so a budget spent by the record step can't turn it into
            # one that recorded nothing.
            yield self.call("release-units", "release-units", final=True, units=list(self.claimed))
            self.claimed = []
        outcomes = self.outcomes
        counted = (("fixed", "fixed"), ("rejected", "rejected"), ("open", "open"), ("questions", "question"), ("assumed", "assumed"))
        return {
            "stoppedForQuota": stopped_for_quota,
            "readOnlyHeld": read_only_held,
            "strayWrites": stray or [],
            "assumed": [{"id": f.get("id"), "unit": f.get("unit"), "file": f.get("file"), "title": f.get("title"), "unclear": f.get("scenario"),
                         "options": f.get("options") or [], "built": f.get("fix")} for f in assumed_outcomes],
            "questions": [{"unit": o["unit"], "file": o["file"], "title": o["title"], "unclear": o.get("scenario"), "options": o.get("options") or [],
                           "recommended": o.get("fix"), "blocking": o.get("blocking") is True} for o in outcomes if o["status"] == "question"],
            "verifierFlakes": [{"id": f["id"], "unit": f.get("unit"), "lens": f.get("lens"), "file": f.get("file"), "title": f.get("title")}
                               for f in flaky],
            "disputed": [{"id": f["id"], "lens": f.get("lens"), "severity": f.get("severity"), "file": f.get("file"), "title": f.get("title"),
                          "verdict": f.get("verdict")} for f in disputed],
            "reviewed": [s["unit"] for s in selected],
            "marked": len(mark_pairs),
            "failedUnits": list(dict.fromkeys(failed_units)),
            "partialUnits": partial_units,
            "remainingUnits": plan.get("remainingUnits") or 0,
            "gate": {"scope": "lint + affected tests", "passing": gate.get("gatePassing"), "failures": gate.get("gateFailures") or [],
                     "next": f"run {(plan.get('project') or {}).get('gate') or 'make check'}"},
            "counts": {"found": len(found), **{k: sum(1 for o in outcomes if o["status"] == s) for k, s in counted}},
            "outcomes": outcomes,
            "run": run_info,
            "steps": steps,
            "recordOk": record_ok,
            "status": out if isinstance(rec, dict) and rec.get("ok") else "record step failed — run discipline review status",
            "logs": self.logs,
        }

    @staticmethod
    def delta_lens(lens: str, selected: list[dict], fixed_units: list[str]) -> dict:
        """A delta lens with the unit whose checks give its checklist (from before the change): the first unit
        reviewed through it that the fixer worked on, else the first reviewed through it."""
        unit = next((s["unit"] for s in selected if lens in (s.get("lenses") or []) and s["unit"] in fixed_units),
                    next((s["unit"] for s in selected if lens in (s.get("lenses") or [])), None))
        return {"lens": lens, **({"unit": unit} if unit is not None else {})}

    # ---- verification ------------------------------------------------------------------------------------

    def ask(self, prefix: str, role: str, groups: list[tuple[str, list[dict]]]):
        """One verifier per group (scope, findings) at once, each with its input file: [{index: verdict}]."""
        steps = []
        for scope, findings in groups:
            label = f"{prefix}:{scope}"
            file = self.input_file(label)
            steps.append(self.agent(label, role, ["--input", file], VERDICTS,
                                    {"scope": scope, "findings": [f["id"] for f in findings], "input": file},
                                    files={file: self.with_run({"scope": scope, "findings": [for_prompt(f) for f in findings]})}))
        answers = yield from self.pinned(steps)
        out = []
        for v in answers:
            items = v.get("verdicts") if isinstance(v, dict) else None
            out.append({x["index"]: x for x in items or [] if isinstance(x, dict) and "index" in x})
        return out

    def verify(self, groups: list[tuple[str, list[dict]]], second):
        """review-loop.js `verify` over every group at once: the skeptic, once more for the findings it left
        without a verdict (still none: flaky), then the second opinion. The verified findings, per group."""
        def judged(findings, verdicts):
            out = []
            for i, f in enumerate(findings):
                x = verdicts.get(i)
                real = x.get("real") if x and isinstance(x.get("real"), bool) else None
                out.append({**f, "real": real, "confirmed": real is True, "verdict": x.get("reason") if x else "not verified"})
            return out
        first = yield from self.ask("verify", "skeptic", groups)
        firsts = [judged(fs, v) for (_, fs), v in zip(groups, first)]
        todo = [(i, (scope, [f for f in fs if f["real"] is None])) for i, ((scope, _), fs) in enumerate(zip(groups, firsts))]
        todo = [(i, g) for i, g in todo if g[1]]
        if todo:
            again = yield from self.ask("verify-again", "skeptic", [g for _, g in todo])
            for (i, (_, missing)), v in zip(todo, again):
                by_id = {f["id"]: f for f in judged(missing, v)}
                firsts[i] = [f if f["real"] is not None else (
                    {**by_id[f["id"]], "flaky": True, "verdict": "no verdict from two verifiers: investigate the verifier"}
                    if by_id[f["id"]]["real"] is None else by_id[f["id"]]) for f in firsts[i]]
        return (yield from self.second_opinion([(scope, fs) for (scope, _), fs in zip(groups, firsts)], second))

    def second_opinion(self, groups: list[tuple[str, list[dict]]], second):
        """A refuted critical or high finding in a second-opinion lens goes to an independent verifier, asked
        once more when it gives no verdict: refuted by both, it stays rejected; upheld, it goes to the fixer
        (disputed); still without a second verdict, it goes to the fixer as flaky."""
        def needs(f):
            return not is_question(f) and f.get("real") is False and f.get("lens") in second and f.get("severity") in ("critical", "high")
        todo = [(k, (scope, [f for f in fs if needs(f)])) for k, (scope, fs) in enumerate(groups)]
        todo = [(k, g) for k, g in todo if g[1]]
        if not todo:
            return [fs for _, fs in groups]
        got: dict[int, dict] = {}
        first = yield from self.ask("verify2", "second-verifier", [g for _, g in todo])
        for (k, (_, fs)), v in zip(todo, first):
            got[k] = {f["id"]: v[i] for i, f in enumerate(fs) if i in v and isinstance(v[i].get("real"), bool)}
        missing = [(k, (scope, [f for f in fs if f["id"] not in got[k]])) for k, (scope, fs) in todo]
        missing = [(k, g) for k, g in missing if g[1]]
        if missing:
            again = yield from self.ask("verify2-again", "second-verifier", [g for _, g in missing])
            for (k, (_, fs)), v in zip(missing, again):
                got[k].update({f["id"]: v[i] for i, f in enumerate(fs) if i in v and isinstance(v[i].get("real"), bool)})
        out = []
        for k, (_, fs) in enumerate(groups):
            row = []
            for f in fs:
                x = got.get(k, {}).get(f["id"]) if needs(f) else None
                if not needs(f):
                    row.append(f)
                elif not x:
                    row.append({**f, "real": None, "confirmed": False, "flaky": True,
                                "verdict": f"first: {f.get('verdict')}; no verdict from two second verifiers: investigate the verifier "
                                           "(sent to the fixer)"})
                elif x["real"]:
                    row.append({**f, "real": True, "confirmed": True, "disputed": True,
                                "verdict": f"verifiers disagree; first: {f.get('verdict')}; second (upheld): {x.get('reason')}"})
                else:
                    row.append(f)
            out.append(row)
        return out

    # ---- the usage guard and the record --------------------------------------------------------------------

    def usage(self, q: dict) -> str:
        week = "?" if q.get("week") is None else f"{q['week']}%"
        five = f", 5h {'?' if q.get('five_hour') is None else str(q['five_hour']) + '%'}" if self.stop_at_5h else ""
        return f"week {week}{five}"

    def quota_ok(self, where: str):
        """The usage guard (opt-in, `stopAt`, `stopAt5h`): `review quota`; unknown usage never blocks."""
        if not self.guarded:
            return True
        got = yield self.cmd(f"quota:{where}", ["review", "quota", *self.quota_args])
        q = got.get("json") if isinstance(got, dict) else None
        if not isinstance(q, dict):
            return True
        if q.get("known") and float(q.get("ageSeconds") or 0) > 1800:
            self.log(f"usage snapshot is {round(float(q['ageSeconds']) / 60)} min old ({self.usage(q)}) — proceeding")
        if not q.get("ok", True):
            self.log(f"usage {self.usage(q)} reached the limit ({self.limits_text}) — stopping gracefully before {where}")
        return bool(q.get("ok", True))

    def record(self, f: dict, status: str, reason) -> None:
        """One outcome, with its evidence (review-loop.js `record`)."""
        q = is_question(f)
        row = {"unit": f.get("unit") or None, "lens": f.get("lens"), "severity": f.get("severity"), "file": f.get("file"),
               "line": f.get("line") or None, "title": f.get("title"), "status": status, "kind": f.get("kind") or None,
               "type": "question" if q else "defect", "reason": str(reason or "")[:300],
               "scenario": clip(f.get("scenario"), 600), "fix": clip(f.get("fix"), 400), "verdict": clip(f.get("verdict"), 400)}
        if status == "open":
            row.update({"scenario": f.get("scenario"), "fix": f.get("fix"), "confirmed": f.get("confirmed") is True})
            if q:
                row.update({"options": f.get("options") or [], "blocking": f.get("blocking") is True})
        if status in ("question", "assumed"):
            row.update({"scenario": f.get("scenario"), "fix": f.get("fix"), "options": f.get("options") or [],
                        "blocking": f.get("blocking") is True if status == "question" else False})
        self.outcomes.append(row)


def complete(rev) -> bool:
    """Whether a review reviewed every unit it was given (build-loop.js `reviewUnits`): it ran, didn't abort or
    stop at the usage limit, and no unit failed."""
    return isinstance(rev, dict) and not rev.get("aborted") and not rev.get("stoppedForQuota") and not rev.get("budget") \
        and not rev.get("failedUnits")


# ---- the calls the program makes in this process --------------------------------------------------------


def call_claim_units(x: Executor, node) -> tuple[str, dict]:
    """The units the plan selected, claimed for the run (`worktrees.claim_units`): those another run holds stay its."""
    taken, held = worktrees.claim_units(x.worktree, x.run.id, [str(u) for u in node.inputs.get("units") or []])
    return "done", {"claimed": taken, "held": held}


def call_release_units(x: Executor, node) -> tuple[str, dict]:
    """The review's unit claims released when it ends (the run may go on building)."""
    n = worktrees.release(x.worktree, x.run.id, [("unit", str(u)) for u in node.inputs.get("units") or []])
    return "done", {"released": n}


def call_pin_nodes(x: Executor, node) -> tuple[str, dict]:
    """A worktree of its own for each read-only node named (`worktrees.pin_nodes`), at the run's worktree's tree."""
    try:
        return "done", worktrees.pin_nodes(x.worktree, x.run.id, [str(n) for n in node.inputs.get("nodes") or []])
    except worktrees.WorktreeError as e:
        return "failed", {"ok": False, "output": str(e), "tree": "", "nodes": {}, "failed": {}}


def call_unpin_nodes(x: Executor, node) -> tuple[str, dict]:
    """The read-only nodes' worktrees checked and removed (`worktrees.unpin_nodes`): failed when one of them
    edited a file, naming each node and its files."""
    nodes = node.inputs.get("nodes") if isinstance(node.inputs.get("nodes"), dict) else {}
    out = worktrees.unpin_nodes(x.worktree, x.run.id, {str(k): str(v or "") for k, v in nodes.items()})
    return ("failed" if out["changed"] else "done"), out


def call_checkpoint(x: Executor, node) -> tuple[str, dict]:
    """The tree a writing node left, when it ended other than ok, kept as its checkpoint (`worktrees.checkpoint`),
    and named in the run's run.json (`checkpoints`: {node: ref}); {state: none} for a node that ended ok."""
    target = str(node.inputs.get("node") or "")
    n = x.graph.nodes.get(target)
    if n is None or n.state != "failed":
        return "done", {"state": "none", "node": target}
    where = x.cwd_of(n)
    if not where.is_dir():
        return "done", {"state": "none", "node": target, "reason": f"its worktree {where} is gone"}
    try:
        row = worktrees.checkpoint(where, x.run.id, target, n.reason or "it ended other than ok")
    except worktrees.WorktreeError as e:
        return "failed", {"state": "failed", "node": target, "ok": False, "output": str(e)}
    note_checkpoints(x.run, [row])
    return "done", {"state": "written", **row}


def call_restore_checkpoint(x: Executor, node) -> tuple[str, dict]:
    """A node's checkpoint restored into the run's worktree (`worktrees.restore_checkpoint`): a repair starts there."""
    target = str(node.inputs.get("node") or "")
    tree = worktrees.restore_checkpoint(x.worktree, x.run.id, target, x.worktree)
    return "done", {"state": "restored" if tree else "none", "node": target, "tree": tree}


def note_checkpoints(run: runs.Run, rows: list[dict]) -> None:
    if rows:
        kept = run.info().get("checkpoints")
        run.update(checkpoints={**(kept if isinstance(kept, dict) else {}), **{r["node"]: r["ref"] for r in rows}})


READ_ONLY_ROLES = ("reviewer", "skeptic", "second-verifier", "delta-reviewer")


def checkpoint_interrupted(run: runs.Run, worktree: Path) -> list[dict]:
    """Before a resume: the writing agent nodes the run left running (a crash, `run stop`) get their checkpoint
    from the files they left, as the resume resets their directory to where they started."""
    events = run.events()
    last: dict[str, str] = {}
    for e in events:
        if e.get("event") in ("started", "finished", "node-stopped") and isinstance(e.get("node"), str):
            last[e["node"]] = e["event"]
    left = [n for n, ev in last.items() if ev != "finished"]
    if not left:
        return []
    graph = runs.replay(events)
    rows = []
    for nid in left:
        n = graph.nodes.get(nid)
        if n is None or n.kind != "agent" or not isinstance(n.inputs, dict) or n.inputs.get("role") in READ_ONLY_ROLES:
            continue
        where = str(n.inputs.get("where") or "")
        path = Path(where) if where and Path(where).is_absolute() else worktree / where
        if not path.is_dir():
            continue
        try:
            rows.append(worktrees.checkpoint(path, run.id, nid, "the run ended while it ran (a crash or `run stop`)"))
        except worktrees.WorktreeError:
            continue
    note_checkpoints(run, rows)
    return rows


CALLS = {"claim-units": call_claim_units, "release-units": call_release_units, "pin-nodes": call_pin_nodes,
         "unpin-nodes": call_unpin_nodes, "checkpoint": call_checkpoint, "restore-checkpoint": call_restore_checkpoint}


# ---- starting and resuming a review run ---------------------------------------------------------------


def bounds_of(stages: dict[str, dict], options: dict | None = None) -> dict[str, int]:
    """The graph's bounds for a review: steps (generous: they keep a broken program finite) and the delta
    reviews, `maxDelta` (the run's option, else the pipeline's), at least the one review of the first fix the
    workflow always runs."""
    return {"step": 1000, "delta": max(1, Review(options, stages).max_delta)}


def concurrency_of(stages: dict[str, dict]) -> dict[str, int]:
    """Read-only agents hold no path lock, so as many as the review stage allows run at once; the fixer holds
    the whole tree."""
    return {"agent": int((stages.get("review") or {}).get("concurrency") or 1), "command": 1}


def next_step(out: dict) -> str:
    """What a person does next after a review run, in a line."""
    if out.get("aborted"):
        return f"fix what stopped it ({out.get('reason')}), then start the review again"
    if out.get("stoppedForQuota"):
        return "wait until the usage falls below the limit, then start the review again"
    if out.get("budget"):
        return "start the review again, with a larger budget if it needs one"
    if out.get("clean"):
        return "nothing: every (unit, lens) pair is current"
    if out.get("failedUnits"):
        return ("read the logs: the units that failed stay unmarked and are reviewed again by the next run; commit the "
                "review's records from the run's worktree")
    return "run the full gate in the run's worktree, then commit the review's records and the fixer's changes from it"


def reason_of(out: dict) -> str:
    """Why a review run ended, for its last event (`run-stopped`)."""
    if out.get("stopped") or out.get("reason"):
        return str(out.get("stopped") or out.get("reason"))
    if out.get("stoppedForQuota"):
        return "usage limit reached: the review stops; " + (
            f"{', '.join(out['failedUnits'])} unmarked" if out.get("failedUnits") else "the units it did not finish stay unmarked")
    if out.get("failedUnits"):
        return f"review incomplete: {', '.join(out['failedUnits'])} unmarked"
    return "nothing to review" if out.get("clean") else "review complete"


def _execute(run: runs.Run, worktree: Path, options: dict, settings: dict, value: dict,
             make_runner: Callable[[str], runners.Runner], clock: Callable[[], float]) -> dict:
    stages = stages_of(value)
    out, x, end = execute_pipeline(run, worktree, Review(options, stages), options=options, settings=settings, stage_maps=[stages],
                                   bounds=bounds_of(stages, options), calls=CALLS, concurrency=concurrency_of(stages),
                                   make_runner=make_runner, clock=clock)
    reason = reason_of(out)
    # `steps` is the review's own (review-loop.js's result, what `review record` logs); the graph's are `agentSteps`.
    out = {**out, "runId": run.id, "agentSteps": agent_steps(x.graph), "worktree": end, "ran": x.ran, "next": next_step(out)}
    run.append({"event": "run-stopped", "at": clock(), "reason": reason, "next": out["next"], "done": True, "kept": end.get("reason", "")})
    return out


def _executor(make_runner: Callable[[str], runners.Runner] | None, clock: Callable[[], float]):
    return lambda run, worktree, options, settings, value: _execute(run, worktree, options, settings, value,
                                                                     make_runner or runners.get_runner, clock)


def start(cwd: Path | str, options: dict | None = None, make_runner: Callable[[str], runners.Runner] | None = None,
          clock: Callable[[], float] = time.time) -> dict:
    """A new review run of the repository at `cwd` (`run.start_pipeline`): the review pipeline and the runners
    checked (Refused, nothing made, when they can't run), the run's folder, worktree and branch made from the
    target, then the pipeline run to its end. Its records and the fixer's changes stay uncommitted in the
    run's worktree, which is kept, as the review loop leaves them in the checkout for a person to commit."""
    return start_pipeline(PIPELINE, cwd, options, _executor(make_runner, clock), clock)


def resume(cwd: Path | str, run_id: str, make_runner: Callable[[str], runners.Runner] | None = None,
           clock: Callable[[], float] = time.time) -> dict:
    """Continue the review run `run_id` from its events, in its worktree, with its process now this one; a writing
    node it left running gets its checkpoint first (`checkpoint_interrupted`)."""
    return resume_pipeline(PIPELINE, cwd, run_id, resumer(_executor(make_runner, clock)))


def resumer(execute: Callable) -> Callable:
    """`execute` after the checkpoints of the writing nodes the run left running; the result names them
    (`checkpoints`)."""
    def go(run: runs.Run, worktree: Path, *rest) -> dict:
        rows = checkpoint_interrupted(run, worktree)
        out = execute(run, worktree, *rest)
        if rows and isinstance(out, dict):
            out = {**out, "checkpoints": [{k: r[k] for k in ("node", "ref", "tree")} for r in rows]}
        return out
    return go
