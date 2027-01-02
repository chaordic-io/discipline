"""The build loop's bookkeeping: `discipline build <command>`.

    discipline build plan [--max N] [--stop-at P] [--stop-at-5h P] [--batch ID ...] [--proposal P ...]
                          what can be built now (`tasks plan`), with the settings the build workflow
                          needs and the usage quota, as JSON; each task's `brief` is its task file,
                          then the project's builder overlay (.agents/overlays/builder.md) if any;
                          `batch` gives the batch limits (`build.batch`) and, with --batch (the open
                          batch: built tasks not yet committed), its changed lines and why it closes
                          now ("" while another task may join it: then at most one task is picked);
                          `toSlice` the accepted proposals without tasks the loop writes tasks for
                          ({proposal, file, acceptedBy}) and `skipped` the other accepted proposals
                          without tasks with the first reason ({proposal, why}: "no accepted-by",
                          "acceptance not committed", "incomplete: <sections>", "has commits: <shas>");
                          with --proposal (a build run's scope, `discipline run build --proposal`), only
                          those proposals' tasks are picked, listed and sliced: another proposal's
                          ready task is never picked, and one of theirs that depends on it waits
                          ("ready, outside the plan's proposals"); `proposals` names the scope ([]:
                          all); a name that isn't a proposal is refused
    discipline build prepare ID [--worktree | --resume] [--batch ID ...]
                          start the task and write .discipline/build/task.json, which the builder's guard
                          reads; its JSON carries the same `brief` as `plan`; with --worktree, in a fresh detached worktree of the repository as it
                          is (parallel builds); with --resume, write the task file again for a task
                          already building in the repository (a repair after integrate); with
                          --batch, the task joins the open batch (in place): its built tasks count as
                          done for the task's dependencies
    discipline build prepare --slice PROPOSAL
                          confine one slicing agent (the build loop writing an accepted proposal's
                          tasks, /discipline:tasks) to docs/tasks/PROPOSAL/ and the proposal's file:
                          the task file names them (`owns`) and the proposal (`slice`); refused unless
                          the proposal is in the plan's `toSlice`
    discipline build integrate --slice PROPOSAL [--commit] [--failed]
                          end a slicing: remove its task file and say, as JSON on the last line, what
                          it left in the repository ({proposal, outcome: "tasks" | "returned", tasks,
                          drafts, reasons, questions, committed}); with --commit, commit only the
                          proposal's two paths, on their own: "Tasks for PROPOSAL" or "Return
                          PROPOSAL: N questions", with `Proposal:` and `Verified: none (records only)`.
                          Refused, committing nothing and holding nothing back, when no slicing of it
                          was prepared or its task file or start tree is gone. Refused, nothing
                          committed, when it left neither tasks nor a return, both, task files that
                          don't read, tasks that share a path with no order between them (a
                          `depends-on` orders them), or changes outside its paths, and with --failed (the slicing
                          agent failed); these refusals turn the ready tasks it wrote into drafts, so
                          nothing is built from a half-written set
    discipline build repair ID ... | --end
                          confine one repair builder to a batch whose full gate fails: the task file
                          names every task of the batch and their joint paths; --end removes it, adds
                          the units the repair changed to every task of the batch (so `commit
                          --reviewed` waits for their review) and prints them as JSON ({units, tasks})
    discipline build reopen ID ...
                          put a batch whose gate still fails after its repair back to `building`; each
                          task records its batch-mates (`batch:`), whose paths `tasks built --strict`
                          then allows
    discipline build widen ID PATH ... --why TEXT
                          add PATHs to a building task's `owns` when its builder or repairer couldn't
                          finish inside them (`needsPaths`), once per task (`widened:` records them);
                          the not-started tasks (draft, ready, blocked) of its proposal that own one get
                          it in their `depends-on`, and the widening is listed as an assumption in
                          docs/assumptions/<proposal>.md; refused, nothing written, for the gate's own
                          definition (docs/SPEC.md §6.3), the loop's state (.discipline/review/,
                          .discipline/build/), docs/, a path outside the roots or owned already, one a task
                          building (or built and not yet reviewed) owns, a second widening, and an order
                          that would make a cycle; prints JSON {id, widened, owns, ordered, assumption}
    discipline build integrate ID
                          bring a worktree's changes into the repository as a patch, then remove the
                          worktree; without a worktree, just clear the task file
    discipline build commit ID ... [--message M] [--reviewed] [--no-cache]
                          run the gate (timed and logged in the runs log with the tasks it commits, the
                          batch; not run again when it already passed with the same command on the
                          same code, as after `tasks built` when the review changed no code, unless
                          --no-cache), then the smoke command when the project has one (`smoke`; run
                          every time, a failure refuses the commit as the gate's does), then commit
                          with `Task:` and `Proposal:` trailers, a `Fixes:` trailer for a
                          fix task (its `fixes:`, or the task whose guess its answered
                          assumption changed), and a `Verified:` line (`gate`, or `gate
                          (cached)` when its pass was reused; `review` with --reviewed; `smoke`
                          when it ran; `affected` when the tasks were verified with the
                          affected checks): changes to
                          tracked files, and new files only under the tasks' paths, the records, or
                          seen by the tasks' verification; other new files are left out and named, and
                          a left-out code file refuses the commit (the gate would pass on a tree that
                          isn't committed); refused too while another task's unverified changes are in
                          the tree, with --reviewed while a named task's units await review, and for a
                          task that changed a unit that always needs a person (`human: true` in
                          units.yaml) until a person approves it for the code as it is (`approve`): then
                          with an `Approved-by:` trailer; the work of other tasks waiting for a person
                          is set aside (taken out of the tree, then put back) while the gate runs and
                          the commit is made
    discipline build approve ID [--by NAME]
                          a person's approval of a built task that changed a unit that always needs one:
                          records `approved`, `approved-by` (NAME, else git's user.name) and
                          `approved-tree` in its front matter; any change to the code of the working
                          tree after it (not only the task's; records aside) needs approving again;
                          denied to agents by the plugin's guard (a person's own)
    discipline build stamp [--none REASON]
                          print the `Verified:` line for a person's own commit, running nothing: what
                          the records show ran on the working tree as it is (`gate`, `review`,
                          `smoke`, `affected`), or `none` (`none (REASON)` with --none) when nothing did
    discipline build push
                          push the current branch to its upstream (to the remote branch it tracks,
                          never forced); refused on the default branch unless `commits.pushDefault`
                          is true, on a detached HEAD, and without an upstream (saying how to set
                          one); the build loop runs it after each commit when `commits.push` is `agent`
    discipline build cleanup
                          remove leftover worktrees and task files of builds that died, and prune
                          the runs' checkpoints (refs/discipline/checkpoints/) older than 14 days
    discipline build record FILE.json
                          log the run in .discipline/review/runs.jsonl (once): FILE holds {started (the first
                          plan's `now`), agents, tasks, repairs, flakes, steps (one per agent step: role,
                          label, model, promptHash, inputs, result, started, seconds, tokens, cost,
                          billing; each a line of its own, `kind: step`)}; the workflow calls it at the
                          end of each run

The workflow (`/discipline:build-loop`) runs these; they also work by hand. Settings come from
.discipline/project.yaml (or the older project.json): `gate` (a runnable command), `affectedGate`
(optional: the checks affected by the changed files, which builders run through `discipline gate --affected`), `smoke` (optional: a
command, or {"command": C, "timeout": seconds, 300 by default}, that starts the product and checks it
from outside; `tasks built --strict` and `build commit` run it after the gate), `build` ({"concurrency":
1, "maxTasks": 8, "batch": {"tasks": 1, "lines": M}}) and `commits` ({"by": "user" | "agent",
"push": "user" | "agent", "pushDefault": false, "granularity": "task" | "proposal", "since": "<date>"}).
`commits.by` and `commits.push` say as settings what `.agents/WORKING.md` "Git" says in words, and
`discipline check` fails when they disagree (`policy_problems`).

Batches (`build.batch`, docs/proposals/gate-speed.md §3.4): the loop builds up to `tasks` tasks (and
until `lines` changed lines of code, when set), each verified with `tasks built --strict --affected`,
then reviews the batch once, runs the full gate once and makes one commit with every task's trailers.
A batch closes early at a task that stands alone (`alone: yes`), when nothing more is ready, at the task
limit or the usage limit. Without an `affectedGate` a batch is one task whatever the setting.

Parallel builds need the code committed: only the records (docs/, .agents/, .discipline/review/) may be
uncommitted, and the worktree gets them as they are in the repository (the tree the task started from),
so builders read the current spec, proposals and decisions. A worktree's changes come back as one patch
per task against that tree, applied in order; the decision index is regenerated after each, not patched.
Integrating refuses when the repository changed meanwhile outside the records and the paths of the tasks
being built: a builder in a worktree wrote into the repository itself.
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Callable

from . import assumptions, config, gate as gates, overlays, paths, proposals, review, tasks, trace, work

STATE = paths.get("build", review.ROOT)
WORKTREES = STATE / "worktrees"
TASK_FILE = "task.json"

DEFAULTS = {"build": {"concurrency": 1, "maxTasks": 8, "batch": {"tasks": 1}},
            "commits": {"by": "user", "push": "user", "pushDefault": False, "granularity": "task", "since": ""}}

# The three commit policies of `.agents/WORKING.md` "Git" (bootstrap batch 3 question 1), by the start of
# their bold name, with the `commits.by` and `commits.push` each means.
POLICIES = (("the user commits", "user", "user"),
            ("agents commit as the user", "agent", "user"),
            ("agents commit and push", "agent", "agent"))


class BuildError(ValueError):
    pass


def settings() -> dict:
    project = tasks.project()
    out = {}
    for key, default in DEFAULTS.items():
        value = project.get(key) if isinstance(project.get(key), dict) else {}
        out[key] = {**default, **{k: v for k, v in value.items() if k in default}}
    return out


def git(*args: str, cwd: Path | None = None, check: bool = True, literal: bool = False) -> subprocess.CompletedProcess:
    """git under the repository root; `literal`: every pathspec is taken literally (a file name with `*` or
    `:` is that file)."""
    env = {**os.environ, "GIT_LITERAL_PATHSPECS": "1"} if literal else None
    r = subprocess.run(["git", *args], cwd=cwd or review.ROOT, capture_output=True, text=True, env=env)
    if check and r.returncode != 0:
        raise BuildError(f"git {' '.join(args[:3])} failed: {(r.stderr or r.stdout).strip()[:500]}")
    return r


def worktree_of(tid: str) -> Path:
    return WORKTREES / tid.replace("/", "__")


def uncommitted_code() -> list[str]:
    """Uncommitted changes outside the records: what a worktree of HEAD would not have."""
    out = git("status", "--porcelain", "--untracked-files=all").stdout
    paths = [line[3:].split(" -> ")[-1].strip('"') for line in out.splitlines() if line.strip()]
    return [p for p in paths if not p.startswith(tasks.RECORDS)]


def write_task_file(where: Path, t: tasks.Task) -> None:
    folder = paths.get("build", where)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / TASK_FILE).write_text(json.dumps({"id": t.id, "owns": t.owns, "title": t.title, "file": t.rel()}, indent=1) + "\n")


def brief(task_file: str) -> str:
    """The brief a builder gets: the task file, then the project's `builder` overlay under "## This project"."""
    text = (review.ROOT / task_file).read_text(encoding="utf-8")
    return overlays.apply(text, overlays.BUILDER, "the brief above, for every task")


def _positive(value) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else None


def batch_limits(setting, affected: bool) -> dict:
    """The batch the build loop may build before it reviews, gates and commits (`build.batch` in
    .discipline/project.yaml): {tasks: N (default 1), lines: M (None: no limit)}. Without an
    affected gate the batch is one task whatever the setting: each task's verification then needs the
    full gate anyway, and batching would save nothing. A value that isn't a positive whole number is the
    default."""
    setting = setting if isinstance(setting, dict) else {}
    return {"tasks": (_positive(setting.get("tasks")) or 1) if affected else 1, "lines": _positive(setting.get("lines"))}


def batch_closes(count: int, lines: int, limits: dict, alone: bool = False, next_alone: bool = False,
                 more_ready: bool = True, usage_ok: bool = True) -> str:
    """Why the open batch (`count` verified tasks, `lines` changed lines of code) closes now, or "" while
    another task may join it: a task in it stands alone, it holds N tasks, it reached M changed lines, the
    next task stands alone, nothing more is ready, or the usage limit is reached. An empty batch never
    closes. The build loop applies the first three itself after each verification (build-loop.js `full`)."""
    if count <= 0:
        return ""
    if alone:
        return "a task in it stands alone"
    if count >= limits.get("tasks", 1):
        return f"it holds {count} task{'s' if count != 1 else ''}, the limit"
    if limits.get("lines") and lines >= limits["lines"]:
        return f"it changed {lines} lines, the limit is {limits['lines']}"
    if next_alone:
        return "the next task stands alone"
    if not more_ready:
        return "nothing more is ready"
    if not usage_ok:
        return "the usage limit is reached"
    return ""


def open_batch(ids: list[str]) -> list[tasks.Task]:
    """The tasks of the build loop's open batch: built (verified), not yet committed."""
    ts = [tasks.find_valid(tid) for tid in ids]
    wrong = [t.id for t in ts if t.status != "built"]
    if wrong:
        raise BuildError(f"an open batch holds only built tasks: {', '.join(wrong)}")
    return ts


# Why a task of the plan's proposals waits on a ready task of another proposal (`plan(only=...)`).
OUTSIDE_SCOPE = "ready, outside the plan's proposals"


def proposal_of(t: tasks.Task) -> str:
    """The name of a task's proposal: its `proposal:` file's stem, else its folder."""
    return Path(t.proposal).stem if t.proposal else t.id.split("/", 1)[0]


def scope_of(names: list[str] | None) -> list[str]:
    """The proposals a plan is scoped to (`--proposal`) as their names, in the order given, once each ([]:
    all). BuildError for a name that isn't a proposal."""
    out: list[str] = []
    for name in names or []:
        try:
            stem = proposals.resolve(name).stem
        except proposals.ProposalError as e:
            raise BuildError(f"--proposal {name}: {e}") from None
        if stem not in out:
            out.append(stem)
    return out


def scoped(loaded: list[tasks.Task], scope: list[str]) -> tuple[list[tasks.Task], set[str]]:
    """The tasks as the plan of `scope` sees them, and the ids it held back: every task stays (another
    proposal's building tasks still claim their paths, its tasks still count for dependencies), but another
    proposal's ready tasks are seen as not ready, so none is picked."""
    if not scope:
        return loaded, set()
    out, held = [], set()
    for t in loaded:
        if t.status == "ready" and proposal_of(t) not in scope:
            held.add(t.id)
            t = dataclasses.replace(t, status="draft")
        out.append(t)
    return out, held


def in_scope(items: list[dict], scope: list[str], key: str = "id") -> list[dict]:
    """The entries of a plan's list that belong to the proposals of `scope` (all of them without one): a
    task's id starts with its proposal's name, a slicing entry names it."""
    if not scope:
        return items
    return [i for i in items if str(i.get(key) or "").split("/", 1)[0] in scope]


def plan(max_tasks: int | None = None, stop_at: float | None = None, stop_at_5h: float | None = None,
         batch: list[str] | None = None, only: list[str] | None = None) -> dict:
    """What can be built now, with the settings, the quota and the batch: `batch` is the loop's open batch
    (verified, uncommitted tasks). While one is open, at most one task is picked, built in place (parallel
    worktrees start from HEAD), and none once the batch must close (`batch.close` says why). `only` scopes
    it to some proposals (a build run's `--proposal`; docs/proposals/dag-runner.md §3.1): only their tasks
    are picked and listed (waiting, blocked, pending review, approval), and only they are sliced."""
    scope = scope_of(only)
    s = settings()
    affected = gates.affected_gate_command()
    limits = batch_limits(s["build"]["batch"], bool(affected))
    held = open_batch(batch or [])
    lines = sum(tasks.task_lines(t) for t in held)
    alone = any(t.alone for t in held)
    full = batch_closes(len(held), lines, limits, alone)
    n = 0 if full else 1 if held else max(1, int(max_tasks or s["build"]["concurrency"] or 1))
    loaded, outside = scoped(tasks.all_tasks(), scope)  # once: `tasks.plan` reads them, and the entries below
    queue = tasks.plan(n, tasks=loaded, batch=[t.id for t in held])
    if scope:
        for key in ("waiting", "reviewPending", "approval", "blocked"):
            queue[key] = in_scope(queue[key], scope)
        for w in queue["waiting"]:  # a dependency held back is ready, not a draft
            for d in outside:
                w["reason"] = w["reason"].replace(f"depends on {d} (draft)", f"depends on {d} ({OUTSIDE_SCOPE})")
    quota = review.quota(stop_at, stop_at_5h)
    next_alone = not queue["selected"] and any(w["reason"] == tasks.ALONE_WAIT for w in queue["waiting"])
    close = full or batch_closes(len(held), lines, limits, alone, next_alone, bool(queue["selected"]), bool(quota.get("ok")))
    project = tasks.project()
    for item in queue["selected"]:
        item["brief"] = brief(item["file"])
    if queue["reviewPending"]:
        # The loop reviews and commits these before building anything new (gate-speed.md §3.7): their
        # recorded units, what a batch repair of their commit needs (the paths, the brief), and
        # `reviewing`, the units of theirs a live review run holds: the loop leaves such a task to that
        # run this round, so two review loops never work on one unit (confirmed: gate-speed.md#a47).
        by_id = {t.id: t for t in loaded}
        # A unit another live run claimed (dag-runner.md §3.6) is held as a live review run's is.
        active = set(review.active_units()) | set(review.claimed_elsewhere())
        for item in queue["reviewPending"]:
            t = by_id[item["id"]]
            mine = set(t.units or tasks.units_of(t.owns)) | {p.split(":", 1)[0] for p in item["pairs"]}
            item.update({"title": t.title, "file": t.rel(), "proposal": t.proposal, "owns": t.owns,
                         "units": t.units, "brief": brief(t.rel()), "reviewing": sorted(active & mine),
                         "approval": tasks.needs_person(t), "approved": tasks.approval_current(t)})
    if queue["approval"]:
        # Reviewed tasks that need a person (gate-speed.md §3.8): the loop commits the approved ones before
        # building anything new, and logs the others and goes on.
        by_id = {t.id: t for t in loaded}
        for item in queue["approval"]:
            t = by_id[item["id"]]
            item.update({"file": t.rel(), "proposal": t.proposal, "owns": t.owns, "brief": brief(t.rel())})
    # Accepted proposals without tasks: the ones the loop writes tasks for, and the others with the reason
    # (docs/proposals/accept-to-build.md §3.2).
    to_slice, skipped = proposals.slicing()
    if scope:
        to_slice, skipped = in_scope(to_slice, scope, "proposal"), in_scope(skipped, scope, "proposal")
    return {**queue, "toSlice": to_slice, "skipped": skipped, "proposals": scope,
            "settings": loop_settings(s, affected, project),
            "batch": {"limits": limits, "open": [t.id for t in held], "lines": lines, "close": close},
            "quota": quota,
            "now": review.now_ms()}  # the first round's is when the run started (`record`)


def loop_settings(s: dict | None = None, affected: str | None = None, project: dict | None = None) -> dict:
    """The settings the build loop works by, as `plan` gives them: `build` and `commits` (`settings`), the
    gate, the affected gate, the smoke command, and the fixer's gate and targeted checks in words. The
    builders' prompts (`discipline prompt builder`, ...) read the same."""
    s = settings() if s is None else s
    project = tasks.project() if project is None else project
    return {**s, "gate": gates.gate_command(),
            "affectedGate": gates.affected_gate_command() if affected is None else affected,
            "smoke": tasks.smoke_command(),
            "fixGate": project.get("fixGate") or "",
            "targetedChecks": project.get("targetedChecks") or ""}


def prepare(tid: str, worktree: bool = False, resume: bool = False, batch: list[str] | None = None) -> dict:
    """Start a task for a builder. `batch`: the loop's open batch, whose built tasks count as done for the
    task's dependencies; its work is uncommitted, so the task is built in place, never in a worktree."""
    t = tasks.find_valid(tid)
    path = review.ROOT
    if batch:
        if worktree:
            raise BuildError("a task joining an open batch is built in place: the batch's work isn't committed, "
                             "so a worktree of HEAD wouldn't have it")
        open_batch(batch)
        if t.alone and not resume:
            # As `tasks.plan` holds it back (ALONE_WAIT): its batch holds only it.
            raise BuildError(f"{tid} stands alone: commit the open batch ({', '.join(batch)}) first")
    if resume:
        if worktree:
            raise BuildError("--resume works in the repository itself, not in a worktree")
        if t.status != "building":
            raise BuildError(f"{tid} is {t.status}, not building: only a task being built is resumed")
        write_task_file(path, t)
        return {"id": t.id, "path": str(path), "worktree": False, "owns": t.owns, "brief": brief(t.rel())}
    if worktree:
        dirty = uncommitted_code()
        if dirty:
            raise BuildError("parallel builds start from HEAD: commit the code first (uncommitted: "
                             + ", ".join(dirty[:10]) + ")")
        path = worktree_of(tid)
        if path.exists():
            raise BuildError(f"{tid} has a worktree already ({path.relative_to(review.ROOT)}); `discipline build cleanup` first")
    t = tasks.start(tid, batch or ())
    if worktree:
        WORKTREES.mkdir(parents=True, exist_ok=True)
        git("worktree", "add", "--detach", str(path), "HEAD")
        if t.base and review.tree_exists(t.base):
            # The records as they are in the repository, uncommitted ones included.
            git("read-tree", "-u", "--reset", t.base, cwd=path)
    write_task_file(path, t)
    return {"id": t.id, "path": str(path), "worktree": worktree, "owns": t.owns, "brief": brief(t.rel())}


def integrate(tid: str) -> dict:
    """Apply a worktree's changes to the repository (or, built in place, nothing to apply). The task's
    base is moved to the tree just before the patch, so `tasks built` sees this task's changes only."""
    t = tasks.find_valid(tid)
    path = worktree_of(tid)
    applied: list[str] = []
    if path.exists():
        started = t.base if t.base and review.tree_exists(t.base) else ""
        base = review.snapshot_tree()
        if started:
            stray = strays(t, started, base)
            if stray:
                keep = path.relative_to(review.ROOT)
                raise BuildError(f"the repository changed outside the records and the other tasks' paths while {tid} was "
                                 f"built in its worktree: {', '.join(stray[:10])}. Nothing integrated; look at those "
                                 f"changes first (its worktree is kept at {keep})")
        since = started or "HEAD"
        git("add", "-A", cwd=path)
        scratch = [f":(exclude){p.rstrip('/')}" for p in paths.prefixes("build")]
        patch = git("diff", "--cached", "--binary", since, "--", ".", ":(exclude)docs/DECISIONS.md", *scratch,
                    cwd=path).stdout
        applied = [p for p in git("diff", "--cached", "--name-only", since, "--", ".", ":(exclude)docs/DECISIONS.md",
                                  *scratch, cwd=path).stdout.splitlines() if p]
        if patch.strip():
            r = subprocess.run(["git", "apply", "--whitespace=nowarn", "-"], cwd=review.ROOT, input=patch,
                               capture_output=True, text=True)
            if r.returncode != 0:
                keep = path.relative_to(review.ROOT)
                raise BuildError(f"{tid}'s changes don't apply to the repository as it is now ({r.stderr.strip()[:400]}); "
                                 f"its worktree is kept at {keep} to rebuild from")
        # Only once the patch is in: a failed integrate keeps the base the worktree started from, so a retry
        # takes the same patch rather than one that reverts what the repository gained meanwhile.
        review.pin_trees({base})
        tasks.write(t, base=base)
        if any(p.startswith("docs/decisions/") for p in applied):
            from . import decisions  # noqa: PLC0415
            decisions.INDEX.write_text(decisions.render(decisions.entries(), decisions.elsewhere()))
        git("worktree", "remove", "--force", str(path))
    (paths.get("build", review.ROOT) / TASK_FILE).unlink(missing_ok=True)
    return {"id": tid, "applied": applied}


def strays(t: tasks.Task, started: str, now: str) -> list[str]:
    """Files the repository changed in between `started` (the tree a worktree task started from) and
    `now` that nobody building may have changed: outside the records a build updates, the task's own
    paths (a change there either conflicts with its patch or is reviewed with its unit) and those of the
    other tasks being built or built since (their integrated work)."""
    out = review._git("diff", "--name-only", "-z", "--no-renames", started, now).decode()
    changed = sorted(p for p in out.split("\0") if p)
    others = [o for x in tasks.all_tasks() if x.id != t.id and (x.status == "building" or (x.status == "built" and x.built >= t.started))
              for o in x.owns]
    return tasks.not_allowed(t, started, changed, t.owns + others)


def message(ts: list[tasks.Task], text: str = "", verified: str = "", approved_by: list[str] | tuple[str, ...] = ()) -> str:
    """The commit message: one task's title, or for a batch a subject naming its tasks and a body listing
    each with its title; then every task's `Task:` and every proposal's `Proposal:` trailer, a `Fixes:`
    trailer for each fix task naming what it fixes (`trace.fix_of`: its `fixes:`, or the task that built
    what its answered assumption changed), an `Approved-by:` trailer for each person who approved a task
    of it that needed one, and the `Verified:` line (`verified_value`) when given."""
    names = sorted({Path(t.proposal).stem for t in ts if t.proposal})
    subject = text.strip() or (ts[0].title if len(ts) == 1 else f"{len(ts)} tasks: {', '.join(t.id for t in ts)}")
    lines = [subject, ""]
    if len(ts) > 1:
        lines += [f"- {t.id}: {t.title}" for t in ts] + [""]
    lines += [f"Task: {t.id}" for t in ts] + [f"Proposal: {p}" for p in names]
    views: dict[str, list[dict]] = {}
    fixed = [", ".join(refs) for t in ts if (refs := trace.fix_of(t, views)[1])]
    lines += [f"Fixes: {f}" for f in dict.fromkeys(fixed)]
    lines += [f"Approved-by: {' '.join(who.split())}" for who in dict.fromkeys(approved_by) if who.strip()]
    if verified:
        lines.append(f"Verified: {verified}")
    return "\n".join(lines) + "\n"


def approver() -> str:
    """Who approves by default: git's user.name."""
    return git("config", "user.name", check=False).stdout.strip()


def approve(tid: str, by: str = "") -> tasks.Task:
    """Record a person's approval of a built task that changed a unit that always needs one (`"human":
    true` in units.yaml; docs/proposals/gate-speed.md §3.8): `approved` (when), `approved-by` (`by`, else
    git's user.name) and `approved-tree` (the working tree approved, pinned), so `build commit` may commit it
    with an `Approved-by:` trailer. A change to the code after it needs approving again."""
    t = tasks.find_valid(tid)
    who = " ".join((by or approver()).split())
    if not who:
        raise BuildError("say who approves it (--by <name>): git has no user.name here")
    if t.status != "built":
        raise BuildError(f"{tid} is {t.status}: only a built task is approved")
    units = tasks.needs_person(t)
    if not units:
        raise BuildError(f"{tid} changed no unit that needs a person (`\"human\": true` in "
                         f"{config.rel('units', review.ROOT)}); it needs no approval")
    if tasks.committed_build(t):
        raise BuildError(f"{tid} is committed already")
    tree = review.snapshot_tree()
    review.pin_trees({tree})
    tasks.write(t, approved=tasks.now_stamp(), **{"approved-by": who, "approved-tree": tree})
    return tasks.find(tid)


def built_along(tids: list[str]) -> list[tasks.Task]:
    """The built tasks, other than `tids`, whose changes a commit made here would take along: built in
    this tree (not in a worktree), not waiting for a person (their work is set aside: `waiting_aside`),
    and whose build is not committed: HEAD's copy of the task file has another `built` stamp, or none.
    Without them, their work went in under another task's `Task:` trailer (build loop, 2026-12-30: two
    tasks reviewed by a run that couldn't commit were committed by the next under a third task's id)."""
    from . import frontmatter  # noqa: PLC0415 -- only a commit needs it
    out = []
    for t in tasks.all_tasks():
        if t.error or t.id in tids or t.status != "built" or not t.built or worktree_of(t.id).exists():
            continue
        if tasks.approval_of(t)[0]:
            continue
        text = review.read_at("HEAD", t.rel()) if review.head_tree() else None
        try:
            then = str(frontmatter.read(text).get("built") or "") if text is not None else ""
        except frontmatter.FrontMatterError:
            then = ""
        if then != t.built:
            out.append(t)
    return out


def approval_refusal(ts: list[tasks.Task]) -> str:
    """Why `build commit` refuses the tasks for want of a person's approval, "" when none needs one or each
    is approved for the code as it is now."""
    out = []
    for t in ts:
        units = tasks.needs_person(t)
        if not units or tasks.approval_current(t):
            continue
        why = f"changed since {t.approved_by or 'a person'} approved it" if t.approved else "not approved"
        out.append(f"{t.id} changes {', '.join(units)}, which needs a person's approval before an agent commits it ({why}; "
                   f"`discipline build approve {t.id}` once a person has looked at it)")
    return "; ".join(out)


# Where `build commit` notes the work of tasks waiting for a person while it sets it aside, so an
# interrupted commit puts it back (`restore_aside`): {tree: the working tree before, files: the paths,
# head: HEAD's tree when they were set aside, what each file was left as}.
ASIDE_FILE = "aside.json"


def waiting_aside(tids: list[str], before: str) -> list[str]:
    """The files of the built tasks that wait for a person (`tasks.approval_of`), other than `tids`, that
    a commit of `tids` must leave out: those under their paths that changed since they started, up to the
    working tree `before`. Their records under docs/ go in with the commit (they are not code)."""
    out: list[str] = []
    for t in tasks.all_tasks():
        if t.error or t.id in tids or t.status != "built" or not tasks.approval_of(t)[0]:
            continue
        if not (t.base and review.tree_exists(t.base)):
            raise BuildError(f"nothing committed: {t.id} waits for a person, and the tree it started from is gone, so "
                             "its work can't be told apart from what this commit holds; approve and commit it first")
        out += [f for f in tasks.changed_since(t.base, before) if tasks.owned(f, t.owns) and f not in out]
    return out


def _in_tree(tree: str, files: list[str]) -> set[str]:
    return set(_blobs(tree, files))


def _blobs(tree: str, files: list[str]) -> dict[str, str]:
    """The blob of each of `files` that `tree` has: {path: blob}."""
    if not files:
        return {}
    out = git("ls-tree", "-r", "--full-tree", tree, "--", *files, literal=True).stdout
    return {line.split("\t", 1)[1]: line.split("\t", 1)[0].split()[2] for line in out.splitlines() if "\t" in line}


def set_aside(files: list[str], before: str) -> None:
    """Take `files` out of the working tree and the index, as HEAD has them (removed where HEAD has none),
    noting them first in .discipline/build/aside.json so `restore_aside` brings them back from `before` (a
    pinned snapshot), even after an interrupted commit."""
    review.pin_trees({before})
    head = review.head_tree()
    STATE.mkdir(parents=True, exist_ok=True)
    (STATE / ASIDE_FILE).write_text(json.dumps({"tree": before, "files": files, "head": head or ""}, indent=1) + "\n")
    known = _in_tree(head, files) if head else set()
    if known:
        git("restore", "--source=HEAD", "--staged", "--worktree", "--", *sorted(known), literal=True)
    for f in files:
        if f not in known:
            git("rm", "-q", "--cached", "--ignore-unmatch", "--", f, literal=True)
            (review.ROOT / f).unlink(missing_ok=True)


def _changed_since_aside(files: list[str], head: str) -> list[str]:
    """Those of `files` that are no longer as `set_aside` left them (HEAD's version in `head`, or absent):
    someone changed them after an interrupted commit."""
    left = _blobs(head, files) if head else {}
    links = [f for f in files if (review.ROOT / f).is_symlink()]
    present = [f for f in files if f not in links and (review.ROOT / f).is_file()]
    now = dict(zip(present, git("hash-object", "--", *present, literal=True).stdout.split())) if present else {}
    now.update({f: _link_blob(review.ROOT / f) for f in links})  # git stores a link as its text, not its target's
    return [f for f in files if now.get(f) != left.get(f) or ((review.ROOT / f).exists() and f not in now)]


def _link_blob(path: Path) -> str:
    """The blob git would store for the symbolic link at `path`: its link text, not the target's content."""
    r = subprocess.run(["git", "hash-object", "--stdin"], cwd=review.ROOT, input=os.fsencode(os.readlink(path)),
                       capture_output=True, check=False)
    return r.stdout.decode().strip()


def restore_aside() -> list[str]:
    """Put back the files a commit set aside (`set_aside`), as they were in the working tree, leaving the
    index alone; nothing without .discipline/build/aside.json. A file changed since it was set aside (after an
    interrupted commit, by a person) is kept as it is and named, with the command that would bring the
    set-aside version back (confirmed: records#2, docs/assumptions/gate-speed.md#a85). Returns the files put back."""
    path = STATE / ASIDE_FILE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    tree, files = str(data.get("tree") or ""), [f for f in data.get("files") or [] if isinstance(f, str) and f]
    if not (tree and files and review.tree_exists(tree)):
        path.unlink(missing_ok=True)
        return []
    head = str(data.get("head") or "")
    kept = _changed_since_aside(files, head) if "head" in data and (not head or review.tree_exists(head)) else []
    files = [f for f in files if f not in kept]
    had = _in_tree(tree, files)
    if had:
        git("restore", f"--source={tree}", "--worktree", "--", *sorted(had), literal=True)
    for f in files:
        if f not in had:  # the task deleted it
            (review.ROOT / f).unlink(missing_ok=True)
    path.unlink(missing_ok=True)
    if kept:
        print(f"not put back, changed since a commit set them aside: {', '.join(kept)} (kept as they are; "
              f"`git restore --source={tree} -- <file>` brings back the set-aside version)", file=sys.stderr)
    return files


def verified_value(gate: bool = False, cached: bool = False, reviewed: bool = False, smoke: bool = False,
                   affected: bool = False, reason: str = "") -> str:
    """The value of a `Verified:` line (docs/proposals/gate-speed.md §3.8): what ran on the committed
    tree, in the order `trace.VERIFIED_CHECKS` gives: `gate` (`gate (cached)` when its pass on the same
    code was reused), `review`, `smoke`, `affected` (the checks each task of the batch was verified with);
    `none`, with `reason` in parentheses when given, when nothing ran. The reason is kept to one line, its
    parentheses made brackets, so the line reads back as it was written (`trace.parse_verified`)."""
    ran = [name for name, on in (("gate (cached)" if cached else "gate", gate), ("review", reviewed),
                                  ("smoke", smoke), ("affected", affected)) if on]
    if ran:
        return ", ".join(ran)
    why = " ".join(str(reason or "").replace("(", "[").replace(")", "]").split())
    return f"{trace.NONE} ({why})" if why else trace.NONE


def affected_verified(ts: list[tasks.Task]) -> bool:
    """Whether the latest passing verification (`tasks built`) of any of the tasks, since it started, ran
    the affected checks rather than the full gate, as the gate runs in the runs log record them (a
    batch's per-task checks, gate-speed.md §3.4)."""
    ids = {t.id: tasks.stamp_ms(t.started) for t in ts}
    latest: dict[str, str] = {}
    for g in review.gates():
        named = g.get("tasks") if isinstance(g.get("tasks"), list) else []
        if g.get("step") != "verify" or g.get("passed") is not True or g.get("scope") == "smoke":
            continue  # the smoke command runs after the gate: it says nothing about which gate verified
        for tid in named:
            if tid in ids and (g.get("started") or 0) >= ids[tid]:
                latest[tid] = str(g.get("scope") or "full")
    return "affected" in latest.values()


def verified_new(t: tasks.Task) -> set[str]:
    """The files the task's verification (`tasks built`) saw changed since it started that a build may
    change: its paths and the records under docs/ (`tasks.BUILD_RECORDS`). Empty for a task built before
    `built-tree` was recorded, or whose trees are gone."""
    if not (t.base and t.built_tree and review.tree_exists(t.base) and review.tree_exists(t.built_tree)):
        return set()
    return {f for f in tasks.changed_since(t.base, t.built_tree) if tasks.owned(f, t.owns) or f.startswith(tasks.BUILD_RECORDS)}


def new_files_for(ts: list[tasks.Task]) -> tuple[list[str], list[str]]:
    """The untracked files, split into those the tasks' commit holds (under their paths, under the
    records `tasks.COMMIT_RECORDS`, or new files their verification saw) and those it leaves out: someone
    else's (a person's notes, another tool's files)."""
    owns = [o for t in ts for o in t.owns]
    seen = set().union(*(verified_new(t) for t in ts)) if ts else set()
    # The old gate cache file is nobody's work, even in a repository that doesn't ignore it yet.
    new = [f for f in git("ls-files", "--others", "--exclude-standard", "-z").stdout.split("\0") if f and f != gates.LEGACY_GATE_CACHE_FILE]
    keep = [f for f in new if tasks.owned(f, owns) or f.startswith(tasks.COMMIT_RECORDS) or f in seen]
    return keep, [f for f in new if f not in keep]


def commit(tids: list[str], text: str = "", gate: bool = True, reviewed: bool = False,
           cache: bool = True) -> tuple[str, list[str], str, list[str]]:
    """Commit built tasks through the gate: (the short commit, the new files left out, when the gate passed
    on this code before ("" when it ran), and the tasks that came along: `built_along`, committed under
    their own trailers though not named). The gate isn't run again on code it already passed on
    (`gate.run_gate`), as after `tasks built` when the review changed no code, unless `cache` is off."""
    restore_aside()  # what an interrupted commit set aside comes back first
    ts = [tasks.find_valid(tid) for tid in tids]
    unfinished = [t.id for t in ts if t.status != "built"]
    if unfinished:
        raise BuildError(f"only built tasks are committed: {', '.join(unfinished)}")
    # A task building in the repository itself (not in a worktree) has its changes in the tree, unverified:
    # everything is staged below, so they would go in under the other tasks' trailers.
    beside = [x.id for x in tasks.all_tasks() if x.status == "building" and x.id not in tids and not worktree_of(x.id).exists()]
    if beside:
        raise BuildError(f"nothing committed: {', '.join(beside)} {'is' if len(beside) == 1 else 'are'} building in this "
                         "tree, so its unverified changes would go in too; finish it (`discipline tasks built`) or "
                         "take its changes out first")
    # A task built in this tree whose build isn't committed (an earlier run reviewed it but couldn't commit)
    # has its changes in the tree too: they go in with this commit, so its trailer goes in with them.
    along = built_along(list(tids))
    if along:
        ts = ts + along
        tids = [*tids, *(t.id for t in along)]
    if reviewed:
        rows = tasks.ledger_rows()
        pending = [f"{t.id} ({', '.join(p[:4])}{' …' if len(p) > 4 else ''})" for t in ts if (p := tasks.unreviewed(t, rows))]
        if pending:
            raise BuildError(f"nothing committed: not reviewed since they were built: {'; '.join(pending)} "
                             "(run the review loop over their units first)")
    refused = approval_refusal(ts)
    if refused:
        raise BuildError(f"nothing committed: waiting for a person: {refused}")
    # The work of other tasks waiting for a person stays in the tree, uncommitted: it is set aside while the
    # gate runs and the commit is made, so the gate judges exactly what is committed, then put back.
    before = review.snapshot_tree()
    aside = waiting_aside(list(tids), before)
    if aside:
        set_aside(aside, before)
    try:
        return (*_commit(ts, text, gate, reviewed, cache), [t.id for t in along])
    finally:
        if aside:
            restore_aside()


def _commit(ts: list[tasks.Task], text: str, gate: bool, reviewed: bool, cache: bool) -> tuple[str, list[str], str]:
    """`commit` once the tasks may be committed and the work of tasks waiting for a person is set aside."""
    keep, left = new_files_for(ts)
    # The gate runs on the working tree, left-out files included: a left-out code file could make it pass
    # on a tree that isn't the one committed. Notes and other Markdown can't, so they just stay out.
    code = [f for f in left if tasks.is_code(f)]
    if code:
        raise BuildError(f"nothing committed: new code outside the tasks' paths would be left out, so the gate would "
                         f"not run on what is committed: {', '.join(code)} (add it to a task's owns, commit it "
                         "separately, or move it out of the tree)")
    reused = ""
    if gate:
        passed, tail, reused = gates.run_gate("full", [t.id for t in ts], "commit", cache=cache)
        if not passed:
            raise BuildError(f"nothing committed: the gate (`{gates.gate_command()}`) fails:\n{tail}")
    # After the gate, the product started and checked from outside, when the project has a smoke command
    # (gate-speed.md §3.8): run every time, never reused, and a failure refuses the commit like the gate's.
    smoke = tasks.run_smoke([t.id for t in ts], "commit") if gate else None
    if smoke and not smoke.passed:
        raise BuildError(f"nothing committed: {smoke.failure()}")
    runs_log = review.RUNS.relative_to(review.ROOT).as_posix()
    # The gate's run, logged in the runs log, may have started that file: it goes in, and nothing else the
    # gate wrote does (generated files, snapshots, reports are not part of the tree it judged).
    if gate and runs_log not in keep and git("ls-files", "--others", "--exclude-standard", "--", runs_log).stdout.strip():
        keep.append(runs_log)
    git("add", "-u")
    if gates.legacy_cache_tracked():  # committed before it was ignored: its local rows stay out all the same
        git("reset", "-q", "--", gates.LEGACY_GATE_CACHE_FILE, check=False)
    if keep:
        git("add", "--", *keep)
    if not set(git("diff", "--cached", "--name-only").stdout.splitlines()) - {runs_log, ""}:
        raise BuildError("nothing to commit")  # the gate's own line in the runs log is not the tasks' work
    # What ran on the tree committed: the gate (run, or its pass reused), the review when `reviewed` checked
    # it, the smoke command when the project has one.
    verified = verified_value(gate=gate, cached=bool(reused), reviewed=reviewed, smoke=smoke is not None,
                              affected=affected_verified(ts))
    approvers = [t.approved_by for t in ts if t.approved_by and tasks.needs_person(t)]
    r = subprocess.run(["git", "commit", "-q", "-F", "-"], cwd=review.ROOT, input=message(ts, text, verified, approvers),
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise BuildError(f"git commit failed (is a git identity configured?): {(r.stderr or r.stdout).strip()[:400]}")
    return git("rev-parse", "--short", "HEAD").stdout.strip(), left, reused


# The first line `build commit` prints when the gate fails, and when the smoke command does after it: the
# build loop's batch repair starts on either.
GATE_FAILS = "nothing committed: the gate"
SMOKE_FAILS = "nothing committed: the smoke command"


def repair(tids: list[str]) -> dict:
    """Confine one repair builder to a batch whose full gate fails before its commit: the task file the
    builder's guard reads (.discipline/build/task.json) names every task of the batch and their joint paths,
    and the tree before the repair (`before`), so `discipline build repair --end` (`end_repair`) knows what
    it changed."""
    ts = open_batch(tids)
    owns = list(dict.fromkeys(o for t in ts for o in t.owns))
    folder = paths.get("build", review.ROOT)
    folder.mkdir(parents=True, exist_ok=True)
    before = review.snapshot_tree()
    review.pin_trees({before})
    # Not a task id: `discipline gate --affected` then compares with HEAD, which is the whole batch's work.
    ident = "batch " + ", ".join(t.id for t in ts)
    (folder / TASK_FILE).write_text(json.dumps({"id": ident, "owns": owns, "title": f"repair of {ident}",
                                                "file": ts[0].rel(), "tasks": [t.id for t in ts],
                                                "before": before}, indent=1) + "\n")
    return {"ids": [t.id for t in ts], "owns": owns, "path": str(review.ROOT)}


# Loop state, not a repair's or a slicing's work: the gate's runs log and cache, the review loop's state and
# its configs, the task file; in both layouts (`paths.prefixes`).
LOOP_STATE = paths.prefixes("review", "project", "units", "build")


def loop_state_shown() -> str:
    """The loop's state as messages name it: the review records' and the build scratch's folders in use."""
    return f"{paths.rel('review', review.ROOT)}/, {paths.rel('build', review.ROOT)}/"


def _work_changed_since(before: str) -> list[str]:
    """The files changed from the tree `before` to the tree now, the loop's state and the old gate cache aside:
    what a repair or a slicing changed."""
    return [f for f in tasks.changed_since(before) if not f.startswith(LOOP_STATE) and f != gates.LEGACY_GATE_CACHE_FILE]


def end_repair() -> dict:
    """End a batch repair: remove its task file, and add the units of the files the repair changed (from
    the tree before it to the tree now, loop state aside) to every task of the batch, so `build commit
    --reviewed` waits until they are reviewed, even in a unit no task had changed. Returns {units: the
    units the repair changed, tasks: the batch}; both empty without a repair's task file."""
    path = paths.get("build", review.ROOT) / TASK_FILE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    path.unlink(missing_ok=True)
    data = data if isinstance(data, dict) else {}
    before, tids = str(data.get("before") or ""), data.get("tasks")
    if not (before and isinstance(tids, list) and review.tree_exists(before)):
        return {"units": [], "tasks": []}
    changed = _work_changed_since(before)
    units = sorted(review.units_touched(changed))
    by_id = {t.id: t for t in tasks.all_tasks() if not t.error}
    ts = [by_id[tid] for tid in tids if isinstance(tid, str) and tid in by_id]
    if units:
        for t in ts:
            tasks.write(t, units=sorted(set(t.units) | set(units)))
    return {"units": units, "tasks": [t.id for t in ts]}


def reopen(tids: list[str]) -> list[str]:
    """Put a batch whose full gate still fails after its repair back to `building`: nothing was committed,
    and a built task would count as done once reviewed, letting the tasks that depend on it start on code
    that fails the gate. Its base is kept, and it records its batch-mates (`batch:`): its base predates
    their work and the repair, so `discipline tasks built --strict` verifies it again with their paths
    allowed too (`tasks.may_own_of`)."""
    ts = open_batch(tids)
    for t in ts:
        mates = [x.id for x in ts if x.id != t.id]
        tasks.write(t, status="building", built="", **{"built-tree": ""}, **({"batch": mates} if mates else {}))
    return [t.id for t in ts]


# ---- widening a task's paths (docs/proposals/tasks-cover-their-files.md §3.6) ----------------------------

# The options of the assumption each widening is listed as: the one built first; `assumptions.render` adds
# "Other:".
WIDEN_OPTIONS = ("Confirmed: the task needed these paths, and the widening stands",
                 "It should have been a task of its own")
# Statuses of the tasks of the task's proposal that a widening orders after it (`depends-on`): not started.
NOT_STARTED = ("draft", "ready", "blocked")


def _widen_path(raw: str) -> str:
    """A path as `owns` holds it: repository-relative, without a leading `./`; "" when it can't be one (empty,
    absolute, an option, or climbing out with `..`)."""
    p = str(raw or "").strip().replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    if not p or p.startswith(("/", "-")) or ".." in p.split("/") or "\n" in p:
        return ""
    return p


def gate_definition() -> list[str]:
    """The files whose earlier version judges a change (docs/SPEC.md §6.3, `tasks.checks_from`): the units
    file, the profile, the project settings (each under both its names, in both its places: a file in the place
    not in use yet becomes the one in use once written), the lens overlays, the review context and the project's
    own lens checklists the profile names."""
    out = [n for name in ("units", "profile", "project") for n in config.all_names(name)]
    out += [review.OVERLAYS_REL + "/", review.REVIEW_CONTEXT_REL]
    profile = review.value_at("", "profile") or {}
    own = profile.get("customLenses") if isinstance(profile, dict) else None
    if isinstance(own, dict):
        out += sorted({e["checklist"] for e in own.values() if isinstance(e, dict) and isinstance(e.get("checklist"), str)})
    return out


def _in_roots(path: str) -> bool:
    prefix = re.split(r"[*?\[]", path, maxsplit=1)[0].rstrip("/")
    return bool(prefix) and (review.root_folder(prefix) is not None or review.root_folder(prefix + "/") is not None)


def widen_refusals(t: tasks.Task, paths: list[str], by_id: dict[str, tasks.Task]) -> list[str]:
    """Why each of `paths` may not be added to task `t`'s `owns` ([] when all may): the gate's own definition,
    the loop's state (the review state, .discipline/review/, and the build's, .discipline/build/), docs/ (open to every
    builder already), a path outside the repository's roots, one the task owns already, and one a task that is
    building, or built and not yet reviewed, owns. A built task whose build is committed holds no paths: its work is in
    the history, whatever later edits to its units make of its review."""
    gate_files = gate_definition()
    rows = tasks.ledger_rows()
    others = [o for o in by_id.values() if o.id != t.id and not o.error and tasks.unfinished(o, rows)]
    out = []
    for p in paths:
        gate_file = tasks.shared_path([p], gate_files)
        if gate_file:
            out.append(f"{p}: the gate's own definition ({gate_file}) judges a change from before it (docs/SPEC.md §6.3)")
        elif tasks.shared_path([p], list(LOOP_STATE)):
            out.append(f"{p}: the loop's state ({loop_state_shown()}); new files get their unit through `tasks built`")
        elif tasks.shared_path([p], ["docs/"]):
            out.append(f"{p}: docs/ is open to every builder already")
        elif not _in_roots(p):
            out.append(f"{p}: outside the repository's roots (`roots` in {config.rel('units', review.ROOT)})")
        elif tasks.owned(p, t.owns):
            out.append(f"{p}: {t.id} owns it already")
        else:
            held = next((o for o in others if tasks.shared_path([p], o.owns)), None)
            if held:
                what = "is building" if held.status == "building" else "is built and not yet reviewed"
                out.append(f"{p}: {held.id}, which {what}, owns {tasks.shared_path([p], held.owns)}")
    return out


def widen(tid: str, raw_paths: list[str], why: str) -> dict:
    """Add `paths` to a building task's `owns`, once per task (`widened:` records them), when its builder or
    repairer couldn't finish inside them (docs/proposals/tasks-cover-their-files.md §3.6). The tasks of its
    proposal not started yet (draft, ready, blocked) that own one of them get it in their `depends-on`; the
    widening is listed as an assumption in docs/assumptions/<proposal>.md and noted in the task's Built
    section. Refused (BuildError, nothing written) for a task not building, one widened before, no reason,
    a path `widen_refusals` refuses, and an order that would make a cycle. Returns {id, widened, owns,
    ordered, assumption}."""
    t = tasks.find_valid(tid)
    if t.status != "building":
        raise BuildError(f"{t.id} is {t.status or 'without a status'}, not building: only a task being built is widened")
    if t.widened:
        raise BuildError(f"{t.id} was widened once already ({', '.join(t.widened)}): a second widening is a person's "
                         "call (a task of its own, or its paths changed by hand)")
    why = " ".join(str(why or "").split())
    if not why:
        raise BuildError("say why the task needs the paths (--why)")
    cleaned = [_widen_path(p) for p in raw_paths]
    bad = [p for p, c in zip(raw_paths, cleaned) if not c]
    if bad:
        raise BuildError(f"not a repository path: {', '.join(repr(p) for p in bad)}")
    paths = list(dict.fromkeys(cleaned))
    if not paths:
        raise BuildError("name the paths to add")
    by_id = {x.id: x for x in tasks.all_tasks()}
    refused = widen_refusals(t, paths, by_id)
    if refused:
        raise BuildError(f"{t.id}'s paths are not widened: " + "; ".join(refused))
    later = [o for o in by_id.values() if o.id != t.id and not o.error and o.proposal == t.proposal
             and o.status in NOT_STARTED and tasks.shared_path(paths, o.owns) and t.id not in o.depends_on]
    trial = {k: v for k, v in by_id.items() if not v.error}
    for o in later:
        trial[o.id] = tasks.Task(o.id, o.path, depends_on=[*o.depends_on, t.id])
    loop = tasks.cycle(trial)  # the order this would make, before anything is written
    if loop:
        raise BuildError(f"{t.id}'s paths are not widened: ordering {', '.join(o.id for o in later)} after it would make "
                         f"a cycle ({' -> '.join(loop)})")
    shown = ", ".join(paths)
    ordered = [o.id for o in later]
    context = f"Why: {why}" + (f" Ordered after it: {', '.join(ordered)} (their `depends-on`)." if ordered else "")
    try:
        item = assumptions.add(f"Task {t.id} could not be finished inside its paths: the build loop widened them by "
                               f"{shown}. Does the widening stand?", list(WIDEN_OPTIONS), proposal=t.proposal,
                               task=t.id, where=shown, context=context)
    except assumptions.AssumptionError as e:
        raise BuildError(f"{t.id}'s paths are not widened: the assumption can't be listed: {e}") from e
    tasks.write(t, owns=[*t.owns, *paths], widened=paths)
    for o in later:
        tasks.write(o, **{"depends-on": [*o.depends_on, t.id]})
    tasks.append_built(t.id, [f"Paths widened by the build loop: {shown} ({why}); listed as {item.ref}"
                              + (f"; {', '.join(ordered)} ordered after it" if ordered else "") + "."])
    return {"id": t.id, "widened": paths, "owns": [*t.owns, *paths], "ordered": ordered, "assumption": item.ref}


# ---- writing an accepted proposal's tasks (docs/proposals/accept-to-build.md §3.3, §3.5) ----------------

# What the commit of a slicing says ran on it: nothing, it changes records only.
RECORDS_ONLY = "records only"
TASKS_WRITTEN, RETURNED = "tasks", "returned"


def slice_paths(name: str) -> list[str]:
    """The paths a slicing agent may change: the proposal's task folder and, for a return, its own file."""
    return [f"docs/tasks/{name}/", f"docs/proposals/{name}.md"]


def prepare_slice(name: str) -> dict:
    """Confine one slicing agent to an accepted proposal the loop may slice (`toSlice`): the task file the
    builder's guard reads names the proposal (`slice`) and its two paths (`owns`), and the tree before the
    slicing (`before`), so `sliced` (`build integrate --slice`) can tell what it changed."""
    name = proposals.resolve(name).stem
    to_slice, skipped = proposals.slicing()
    if name not in {s["proposal"] for s in to_slice}:
        why = next((s["why"] for s in skipped if s["proposal"] == name), "it is not an accepted proposal without tasks")
        raise BuildError(f"the build loop doesn't write the tasks of {name}: {why}")
    STATE.mkdir(parents=True, exist_ok=True)
    before = review.snapshot_tree()
    review.pin_trees({before})
    owns = slice_paths(name)
    (STATE / TASK_FILE).write_text(json.dumps({"id": f"slice {name}", "slice": name, "owns": owns,
                                               "title": f"the tasks of {name}", "file": owns[1],
                                               "before": before}, indent=1) + "\n")
    return {"proposal": name, "file": owns[1], "owns": owns, "path": str(review.ROOT)}


def _slice_tasks(name: str) -> list[tasks.Task]:
    return [t for t in tasks.all_tasks() if Path(t.proposal).stem == name or t.id.startswith(f"{name}/")]


def _hold_back(ts: list[tasks.Task]) -> list[str]:
    """Turn the ready tasks a failed slicing wrote into drafts, so no run builds from a half-written set;
    nothing is deleted. Returns their ids."""
    held = [t for t in ts if not t.error and t.status == "ready"]
    for t in held:
        tasks.write(t, status="draft")
    return [t.id for t in held]


def sliced(name: str, commit: bool = False, failed: bool = False) -> dict:
    """End the slicing of an accepted proposal: remove its task file, then say what it left, from the
    repository (not the agent's word): {proposal, outcome ("tasks" or "returned"), tasks, drafts, reasons,
    questions, committed}. With `commit` (agents commit), commit it on its own: "Tasks for <name>", or
    "Return <name>: <n> questions", with a `Proposal:` trailer and `Verified: none (records only)`, only
    the proposal's two paths (whatever else is staged stays out). Refused (BuildError, nothing committed,
    nothing held back) when no slicing of it was prepared, or its task file or start tree is gone. Refused
    (BuildError, nothing committed) when the slicing left neither tasks nor a return, both, task files that
    don't read, tasks of it that share a path with no order between them (`tasks.unordered_overlaps`), or
    changes outside its paths; and with `failed` (the slicing agent failed). On one of these
    refusals the ready tasks it wrote become drafts, so nothing is built from a half-written set."""
    path = proposals.resolve(name)
    name = path.stem
    task_file = STATE / TASK_FILE
    try:
        data = json.loads(task_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    data = data if isinstance(data, dict) else {}
    prepared = data.get("slice") == name
    if prepared:
        task_file.unlink(missing_ok=True)  # a builder's task file, or another slicing's, is left alone
    before = str(data.get("before") or "") if prepared else ""
    if not (before and review.tree_exists(before)):
        # Without its start, what the slicing changed can't be told, nor which tasks it wrote: refused, and
        # nothing held back (records#1), so committed tasks never turn into drafts.
        raise BuildError(f"no slicing of {name} was prepared (`discipline build prepare --slice {name}`), or its "
                         "task file or the tree before it is gone, so what it changed can't be told; nothing committed")
    owns = slice_paths(name)
    written = _slice_tasks(name)

    def refuse(why: str) -> BuildError:
        held = _hold_back(written)
        return BuildError(f"the tasks of {name} are not written: {why}; nothing committed"
                          + (f" (held back as drafts: {', '.join(held)})" if held else ""))

    if failed:
        raise refuse("the slicing agent failed")
    stray = [f for f in _work_changed_since(before) if not tasks.owned(f, owns)]
    if stray:
        raise refuse(f"the slicing changed files outside {owns[0]} and {owns[1]}: {', '.join(stray[:10])}")
    p = proposals.load(path)
    bad = [f"{t.rel()} ({t.error})" for t in written if t.error]
    if bad:
        raise refuse(f"task files that don't read: {'; '.join(bad)}")
    returned = p.status == "proposal" and bool(p.returned)
    if returned and written:
        raise refuse("it both returned the proposal and wrote tasks")
    if not returned and not written:
        raise refuse(f"it left neither tasks under {owns[0]} nor a return (the proposal is {p.status or 'without a status'})")
    unordered = tasks.unordered_overlaps(written)
    if unordered:
        raise refuse("tasks that share a path must be ordered: "
                     + "; ".join(tasks.overlap_problem(a, b, path) for a, b, path in unordered))
    out = {"proposal": name, "outcome": RETURNED if returned else TASKS_WRITTEN,
           "tasks": [t.id for t in written], "drafts": [t.id for t in written if t.status == "draft"],
           "reasons": [], "questions": 0, "committed": ""}
    if returned:
        reasons, questions = proposals.returned_details(path.read_text(encoding="utf-8"))
        out.update(reasons=reasons, questions=len(questions))
    if commit:
        out["committed"] = commit_records(name, out)
    return out


def commit_records(name: str, done: dict) -> str:
    """Commit a slicing's records on their own: the proposal's two paths only. Returns the short commit."""
    entries = git("status", "--porcelain", "-z", "--untracked-files=all", "--", *slice_paths(name), literal=True).stdout.split("\0")
    changed: list[str] = []
    sources: list[str] = []  # staged already, and gone from the tree: `git add` would not find them
    i = 0
    while i < len(entries):
        entry = entries[i]
        i += 1
        if len(entry) > 3:
            changed.append(entry[3:])
            if entry[0] in "RC" and i < len(entries):  # a staged rename's or copy's source follows: both go in
                sources.append(entries[i])
                i += 1
    if not changed:
        raise BuildError(f"nothing to commit for {name}: its {'return' if done['outcome'] == RETURNED else 'tasks'} "
                         "are committed already")
    subject = proposals.return_subject(name, done["questions"]) if done["outcome"] == RETURNED else f"Tasks for {name}"
    text = f"{subject}\n\nProposal: {name}\nVerified: {verified_value(reason=RECORDS_ONLY)}\n"
    git("add", "-A", "--", *changed, literal=True)
    r = subprocess.run(["git", "commit", "-q", "-F", "-", "--", *changed, *sources], cwd=review.ROOT, input=text,
                       capture_output=True, text=True, env={**os.environ, "GIT_LITERAL_PATHSPECS": "1"})
    if r.returncode != 0:
        raise BuildError(f"git commit failed (is a git identity configured?): {(r.stderr or r.stdout).strip()[:400]}")
    return git("rev-parse", "--short", "HEAD").stdout.strip()


def _commits_since(keep: Callable[[dict], bool], limit: int = 200) -> list[str]:
    """The short SHAs of the commits since `commits.since` (merges aside) for which `keep(commit)` holds,
    among the last `limit` commits (`trace.commits`). Empty when no date is set. The one filter behind
    every commit check of `discipline check`."""
    since = str(settings()["commits"].get("since") or "")
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", since):
        return []
    return [c["short"] for c in trace.commits(limit)
            if c["date"] >= since and len(c["parents"]) <= 1 and keep(c)]


def untraced_commits() -> list[str]:
    """Commits since `commits.since` that name no task or proposal in their trailers (merges aside), so
    `discipline trace` can't tie them to anything. Empty when no date is set."""
    return _commits_since(lambda c: not c["tasks"] and not c["proposals"])


def unstamped_commits() -> list[str]:
    """Commits since `commits.since` without a readable `Verified:` line (merges aside), so nobody can tell
    how they were checked (gate-speed.md §3.8; `Verified: none (<reason>)` is a stamp). Empty when no
    date is set."""
    return _commits_since(lambda c: not c["verified"])


def stamp(reason: str = "") -> tuple[str, list[str]]:
    """The `Verified:` line for a person's own commit, from what the records show ran on the working tree
    as it is now, running nothing: `gate` when the full gate passed on this code (the local gate cache),
    `review` when every unit the tree changes since HEAD is reviewed at its current content (each of its
    lenses current in the ledger; a baseline is not a review), `smoke` when the project's smoke command
    passed on this code, `affected` when the affected checks passed on this code; `none` (`none (<reason>)` with `reason`) when none of them did. Returns the line and
    notes for the person: what the records don't show, and a reason given though checks ran (the records
    win: the line says what ran)."""
    tree = review.snapshot_tree()
    code = gates.code_tree(tree)
    gate_ok = bool(gates.gate_passed_at(gates.gate_command(), code, "full"))
    affected_ok = bool(gates.gate_passed_at(None, code, "affected"))
    smoke_command = tasks.smoke_command()
    smoke_ok = bool(smoke_command and gates.gate_passed_at(smoke_command, code, "smoke"))
    head = review.head_tree()
    changed = tasks.changed_since(head, tree) if head else review.repo_files()
    units = sorted(review.units_touched(changed))
    reviewed_ok = False
    if units:
        ledger = review.reviewed()
        review_set, _, hashes = review.review_units(review.repo_files(), ledger, set(units))
        base = review.baselined()
        reviewed_ok = all(review.pair_state(u["id"], lens, hashes[u["id"]][lens], ledger, base) == "ok"
                          for u in review_set for lens in u["lenses"])
    notes = []
    if not gate_ok:
        notes.append("the full gate has not passed on this code (`discipline gate` runs it)")
    if units and not reviewed_ok:
        notes.append(f"not every lens of {', '.join(units)} is reviewed at its current content")
    value = verified_value(gate=gate_ok, reviewed=reviewed_ok, smoke=smoke_ok, affected=affected_ok, reason=reason)
    if reason.strip() and not value.startswith(trace.NONE):
        notes.append("the records show checks ran on this tree, so the line names them rather than the reason")
    return f"Verified: {value}", notes


def working_policy(text: str) -> tuple[str, str, str] | None:
    """The commit policy `.agents/WORKING.md` states in its "Git" section: (name, by, push), from the bold
    name of a bullet, outside HTML comments. None when it states none, or more than one (the template
    before bootstrap keeps all three): then there is nothing to compare with."""
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    m = re.search(r"^##[ \t]+Git[ \t]*\n(.*?)(?=^##?[ \t]|\Z)", text, flags=re.M | re.S)
    if not m:
        return None
    found = set()
    for line in m.group(1).splitlines():
        bold = re.match(r"\s*[-*]\s+\*\*(.+?)\*\*", line)
        name = bold.group(1).strip().lower() if bold else ""
        found.update(p for p in POLICIES if name.startswith(p[0]))
    return found.pop() if len(found) == 1 else None


def policy_problems() -> tuple[list[str], list[str]]:
    """(problems, warnings): problems where `commits.by` and `commits.push` in project.yaml disagree with
    the policy `.agents/WORKING.md` "Git" states, or aren't one of their values. Nothing to compare
    without a stated policy. Without a `commits` setting the tools read user and user: a warning when the
    stated policy lets agents commit (confirmed by the maintainer 2026-12-14; docs/assumptions/gate-speed.md,
    review finding gate#1). Raises TaskError on an unreadable project.yaml."""
    project = tasks.project()
    try:
        policy = working_policy((review.ROOT / ".agents" / "WORKING.md").read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        policy = None
    if not isinstance(project.get("commits"), dict):
        if policy is None or (policy[1], policy[2]) == ("user", "user"):
            return [], []
        name = policy[0]
        return [], [f".agents/WORKING.md \"Git\" says \"{name[0].upper() + name[1:]}\", but {config.rel('project', review.ROOT)} "
                    "has no `commits` setting, so the tools read `commits.by` and `commits.push` as \"user\" and the "
                    "build loop never commits; add `commits` "
                    f"(by \"{policy[1]}\", push \"{policy[2]}\") so they agree"]
    s = settings()["commits"]
    out: list[str] = []  # the values themselves (one of "user" and "agent", pushDefault true or false) are the schema's: `config`
    if policy is None:
        return out, []
    name, by, push_by = policy
    for key, want in (("by", by), ("push", push_by)):
        if s[key] in ("user", "agent") and s[key] != want:
            absent = " (absent means user)" if key not in project["commits"] else ""
            out.append(f".agents/WORKING.md \"Git\" says \"{name[0].upper() + name[1:]}\", so `commits.{key}` in "
                       f"{config.rel('project', review.ROOT)} should be \"{want}\", but it is \"{s[key]}\"{absent}: change "
                       "one of them so they agree")
    return out, []


def push() -> dict:
    """Push the current branch to the remote branch it tracks, never forced. Refused on a detached HEAD,
    without an upstream on a remote, and on the default branch (the branch, or the one it tracks, is the
    default) unless `commits.pushDefault` is true."""
    s = settings()["commits"]
    branch = git("symbolic-ref", "--short", "-q", "HEAD", check=False).stdout.strip()
    if not branch:
        raise BuildError("not pushed: HEAD is detached; check out the branch to push")
    remote = git("config", f"branch.{branch}.remote", check=False).stdout.strip()
    merge = git("config", f"branch.{branch}.merge", check=False).stdout.strip()
    if not remote or not merge or remote == ".":
        raise BuildError(f"not pushed: {branch} has no upstream on a remote; set one by pushing it once with "
                         f"`git push --set-upstream <remote> {branch}` (usually `git push --set-upstream origin {branch}`)")
    target = merge.removeprefix("refs/heads/")
    defaults = {work.default_branch()}
    head = git("symbolic-ref", "--short", "-q", f"refs/remotes/{remote}/HEAD", check=False).stdout.strip()
    if head.startswith(f"{remote}/"):
        defaults.add(head[len(remote) + 1:])
    if s["pushDefault"] is not True and (branch in defaults or target in defaults):
        raise BuildError(f"not pushed: {branch if branch in defaults else target} is the default branch, and "
                         f"`commits.pushDefault` in {config.rel('project', review.ROOT)} is not true")
    sha = git("rev-parse", "HEAD").stdout.strip()
    # No terminal prompt: an unattended loop fails at once rather than wait for credentials. No --force.
    r = subprocess.run(["git", "push", remote, f"refs/heads/{branch}:{merge}"], cwd=review.ROOT,
                       capture_output=True, text=True, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    if r.returncode != 0:
        raise BuildError(f"not pushed ({branch} to {remote}/{target}): {(r.stderr or r.stdout).strip()[:500]}")
    return {"branch": branch, "remote": remote, "upstream": target, "commit": sha}


def record(data) -> dict:
    """Log a build-loop run in runs.jsonl, once: {started, agents, tasks, repairs, flakes} as the workflow
    counted them (agents of the build loop itself; the review loop it calls logs its own run), and a line
    per agent step in `steps` (`review.step_row`), written with the run and only with it."""
    if not isinstance(data, dict):
        raise BuildError("record takes a JSON object: {started, agents, tasks, repairs, flakes, steps}")
    try:
        row = review.run_row("build", data.get("started"), data, "tasks")
    except ValueError as e:
        raise BuildError(f"bad run: {e}") from e
    try:
        lines = review.step_rows(row["run"], data.get("steps"), run_started=row["started"])
    except ValueError as e:
        raise BuildError(f"bad step: {e}") from e
    logged = review.append_run(row, lines)
    return {**row, "logged": logged, "stepsLogged": len(lines) if logged else 0}


def cleanup() -> list[str]:
    removed = []
    if WORKTREES.is_dir():
        for path in sorted(WORKTREES.iterdir()):
            git("worktree", "remove", "--force", str(path), check=False)
            shutil.rmtree(path, ignore_errors=True)
            removed.append(path.name.replace("__", "/"))
    git("worktree", "prune", check=False)
    (STATE / TASK_FILE).unlink(missing_ok=True)
    restore_aside()  # the work an interrupted commit set aside
    return removed


def prune_checkpoints() -> list[str]:
    """The runs' checkpoints older than 14 days deleted (`worktrees.prune_checkpoints`, docs/SPEC.md §6.9 "Node
    worktrees and checkpoints"): the refs deleted; none outside a git repository."""
    from . import worktrees  # noqa: PLC0415  (only cleanup needs it)
    try:
        return worktrees.prune_checkpoints(review.ROOT)
    except worktrees.WorktreeError:
        return []


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="discipline build", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    pl = sub.add_parser("plan")
    pl.add_argument("--max", type=int, help="how many tasks at once (default: build.concurrency)")
    pl.add_argument("--stop-at", type=float)
    pl.add_argument("--stop-at-5h", type=float)
    pl.add_argument("--batch", nargs="+", default=[], metavar="ID", help="the open batch: built tasks not yet committed")
    pl.add_argument("--proposal", action="extend", nargs="+", default=[], metavar="P",
                    help="plan and slice only these proposals' tasks (a build run's scope)")
    pr = sub.add_parser("prepare")
    pr.add_argument("id", nargs="?", default="")
    pr.add_argument("--slice", default="", metavar="PROPOSAL",
                    help="confine a slicing agent to an accepted proposal's task folder and its file, instead of a task")
    pr.add_argument("--worktree", action="store_true")
    pr.add_argument("--resume", action="store_true", help="write the task file again for a task already building here")
    pr.add_argument("--batch", nargs="+", default=[], metavar="ID",
                    help="the open batch the task joins: its built tasks count as done for the task's dependencies")
    rp = sub.add_parser("repair")
    rp.add_argument("ids", nargs="*")
    rp.add_argument("--end", action="store_true", help="remove the repair's task file")
    sub.add_parser("reopen").add_argument("ids", nargs="+")
    wd = sub.add_parser("widen")
    wd.add_argument("id")
    wd.add_argument("paths", nargs="+", metavar="PATH")
    wd.add_argument("--why", required=True, metavar="TEXT", help="why the task needs them (each path's reason)")
    ig = sub.add_parser("integrate")
    ig.add_argument("id", nargs="?", default="")
    ig.add_argument("--slice", default="", metavar="PROPOSAL",
                    help="end the slicing of an accepted proposal instead: say what it left, and release its guard")
    ig.add_argument("--commit", action="store_true", help="with --slice: commit the tasks, or the return, on their own")
    ig.add_argument("--failed", action="store_true",
                    help="with --slice: the slicing agent failed; hold back the tasks it wrote as drafts")
    co = sub.add_parser("commit")
    co.add_argument("ids", nargs="+")
    co.add_argument("--message", default="", help="the subject line (default: the task's title)")
    co.add_argument("--reviewed", action="store_true", help="refuse tasks whose units await review since they were built")
    co.add_argument("--no-cache", action="store_true", help="run the gate even when it already passed on this code")
    ap = sub.add_parser("approve")
    ap.add_argument("id")
    ap.add_argument("--by", default="", metavar="NAME", help="who approves it (default: git's user.name)")
    st = sub.add_parser("stamp")
    st.add_argument("--none", default="", metavar="REASON",
                    help="why nothing ran: `Verified: none (REASON)` when the records show no check ran on this tree")
    sub.add_parser("push")
    sub.add_parser("cleanup")
    sub.add_parser("record").add_argument("file", help="JSON: {started, agents, tasks, repairs, flakes, steps}")
    a = p.parse_args(argv)
    try:
        if a.cmd == "plan":
            print(json.dumps(plan(a.max, a.stop_at, a.stop_at_5h, a.batch, a.proposal)))
        elif a.cmd == "prepare":
            if bool(a.id) == bool(a.slice):
                raise BuildError("name a task, or --slice PROPOSAL alone")
            if a.slice:
                if a.worktree or a.resume or a.batch:
                    raise BuildError("--slice works in the repository itself, alone")
                print(json.dumps(prepare_slice(a.slice)))
            else:
                print(json.dumps(prepare(a.id, a.worktree, a.resume, a.batch)))
        elif a.cmd == "integrate" and (a.slice or a.commit or a.failed):
            if not a.slice or a.id:
                raise BuildError("--commit and --failed end a slicing: --slice PROPOSAL, without a task")
            done = sliced(a.slice, a.commit, a.failed)
            what = (f"returned to its author: {len(done['reasons'])} reasons, {done['questions']} questions"
                    if done["outcome"] == RETURNED else f"{len(done['tasks'])} tasks written ({len(done['drafts'])} drafts)")
            print(f"{done['proposal']}: {what}" + (f"; committed {done['committed']}" if done["committed"] else ""))
            print(json.dumps(done))  # the build loop reads this line
        elif a.cmd == "integrate" and not a.id:
            raise BuildError("name a task, or --slice PROPOSAL")
        elif a.cmd == "repair":
            if a.end == bool(a.ids):
                raise BuildError("name the batch's tasks, or --end alone")
            if a.end:
                ended = end_repair()
                print("the repair's task file is removed")
                print(json.dumps(ended))  # the build loop reviews these units before the commit
            else:
                print(json.dumps(repair(a.ids)))
        elif a.cmd == "widen":
            done = widen(a.id, a.paths, a.why)
            ordered = f"; ordered after it: {', '.join(done['ordered'])}" if done["ordered"] else ""
            print(f"{done['id']} widened by {', '.join(done['widened'])}{ordered}; listed as {done['assumption']}")
            print(json.dumps(done))
        elif a.cmd == "reopen":
            print(f"building again, nothing committed: {', '.join(reopen(a.ids))}")
        elif a.cmd == "integrate":
            print(json.dumps(integrate(a.id)))
        elif a.cmd == "commit":
            sha, left, reused, along = commit(a.ids, a.message, reviewed=a.reviewed, cache=not a.no_cache)
            if reused:
                print(f"the gate passed on this code at {reused}; not run again (`--no-cache` runs it)")
            came = (f" ({', '.join(along)} came along: {'its' if len(along) == 1 else 'their'} built work "
                    "was in the tree)") if along else ""
            print(f"committed {sha}: {', '.join([*a.ids, *along])}{came}")
            if left:
                print(f"left out, new files outside the tasks' paths and the records: {', '.join(left)}")  # the build loop logs this line
        elif a.cmd == "approve":
            t = approve(a.id, a.by)
            print(f"approved {t.id} for {', '.join(tasks.needs_person(t))}, by {t.approved_by}; "
                  f"`discipline build commit {t.id}` commits it with an `Approved-by:` trailer")
        elif a.cmd == "stamp":
            line, notes = stamp(a.none)
            for note in notes:
                print(f"note: {note}", file=sys.stderr)
            print(line)
        elif a.cmd == "push":
            done = push()
            print(f"pushed {done['branch']} to {done['remote']}/{done['upstream']} ({done['commit'][:12]})")
        elif a.cmd == "cleanup":
            removed = cleanup()
            print(f"removed {len(removed)} worktrees" + (f": {', '.join(removed)}" if removed else ""))
            pruned = prune_checkpoints()
            if pruned:
                print(f"pruned {len(pruned)} checkpoints older than 14 days: {', '.join(pruned)}")
        elif a.cmd == "record":
            try:
                data = json.loads(Path(a.file).read_text(encoding="utf-8"))
            except (OSError, ValueError) as e:
                raise BuildError(f"can't read {a.file}: {e}") from e
            print(json.dumps(record(data)))
    except (BuildError, tasks.TaskError, proposals.ProposalError, config.ConfigError) as e:
        print(str(e), file=sys.stderr)
        return 2
    return 0
