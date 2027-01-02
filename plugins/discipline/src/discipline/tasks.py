"""Tasks: the build steps of accepted proposals, one file each, and what can be built next.

    discipline tasks new "<title>" --proposal P --owns PATH ... [--depends-on ID ...] [--exclusive]
                         [--alone] [--spec S ...] [--acceptance A ...] [--draft] [--fixes REF ...]
                                      create docs/tasks/<proposal>/<NN>-<slug>.md
    discipline tasks list [--proposal P] [--json]
                                      every task with its state (done is worked out from the review ledger)
    discipline tasks plan [--max N]   the tasks that can be built now, as JSON (one by default)
    discipline tasks start ID         mark a task building and snapshot the tree it starts from
    discipline tasks built ID [--strict] [--no-tests REASON] [--json] [--no-cache] [--affected]
                                      mark a task built, after checking it: its acceptance tests exist
                                      and changed, code didn't change without a test (unless waived,
                                      with the reason), and the project's gate passes; first, the
                                      files it added that no unit covers go into a unit (`discipline
                                      review cover`; when the rule can't choose one it fails, naming
                                      the command to run); records the
                                      units it changed, which the review loop then reviews (--json:
                                      with the lines of code it changed, for the build loop's batch
                                      limit); every gate
                                      run is timed and logged in .discipline/review/runs.jsonl; a gate
                                      that passed with the same command on the same code (the
                                      records under docs/, .agents/, .discipline/review/ and
                                      .discipline/build/ left out) isn't run again, unless --no-cache
                                      (the gate cache, <git common dir>/discipline/gate.jsonl, local
                                      and shared by every worktree); with --affected, the
                                      affected gate over the files changed since the task's base in
                                      place of the full one (`discipline gate --affected`); with
                                      --strict, then the project's smoke command (`smoke`), if any
    discipline tasks set ID STATUS [--reason R]
                                      draft | ready | blocked (with the reason) | dropped

A task is one of the "Build steps" of a proposal, in a file of its own, so branches and sessions never
conflict over statuses. Its id is `<proposal>/<NN>` (the proposal's file name without `.md`). Accepting
the proposal is the approval: only tasks of proposals that are `accepted` or `building` are planned.

    title:       what this step builds
    proposal:    docs/proposals/<name>.md
    status:      draft | ready | building | built | blocked | dropped
    owns:        the paths this task changes (directories or files); nobody else edits them meanwhile
    depends-on:  task ids that must be done first
    exclusive:   yes when it must run alone (a rename across the code, a dependency upgrade)
    alone:       yes when it is committed in a batch of its own (a migration, a change to shared
                 configuration or to the gate itself); optional, no when absent
    spec, acceptance, tracker
    fixes:       the commits or tasks this task fixes (optional; `tasks new --fixes`): its commit carries
                 them in a `Fixes:` trailer, and `discipline retro` counts the fix (the `escaped` signal)
    started, base, built, built-tree, units, blocked-by, batch: written by the commands (built-tree: the
                 working tree `tasks built` verified, so `build commit` knows which new files are the task's;
                 batch: the other tasks of a batch `build reopen` put back to building, whose paths
                 `tasks built --strict` then allows, as they were built and repaired together)
    approved, approved-by, approved-tree: written by `discipline build approve` for a task that changed a
                 unit that always needs a person (`"human": true` in units.yaml): when, who, and the
                 working tree approved

Done is not a status: a built task is done when every lens of every unit it changed has been reviewed
since it was built (`.discipline/review/ledger.jsonl`). A dependency must be done, not only built, before
the tasks that depend on it start, so the review loop's fixes never land under work built on top. An open
review question in a task's units holds it back (it shows as waiting); assumptions don't: they are built
and listed in docs/assumptions/ for people to confirm or change (`discipline assumptions`).

A unit may always need a person (`human: true` in .discipline/units.yaml: billing, user data,
security, logging in, credentials; docs/proposals/gate-speed.md §3.8). A built task whose recorded units
include one is verified and reviewed as usual, but then waits for a person's approval (state `approval`)
until it is approved for the code as it is (`discipline build approve`) or committed: the tasks that depend
on it wait meanwhile, and so do the tasks whose paths overlap its own, so its uncommitted work stays its own.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING

from . import config, frontmatter, lenses, paths, review, worktrees

if TYPE_CHECKING:
    from .gate import GateRun

DIR = review.ROOT / "docs" / "tasks"
PROPOSALS = review.ROOT / "docs" / "proposals"
NAME = re.compile(r"^(\d{2,})-[a-z0-9-]+\.md$")

STATUSES = ("draft", "ready", "building", "built", "blocked", "dropped")
SETTABLE = ("draft", "ready", "blocked", "dropped")
APPROVED = ("accepted", "building")  # proposal statuses whose tasks may be built
# Paths a task may change besides what it owns: the records every change updates (the review records and
# the configs beside them, in both layouts: `paths.prefixes`).
REVIEW_RECORDS = paths.prefixes("review", "project", "units")
RECORDS = ("docs/", ".agents/", *REVIEW_RECORDS)

COMMENTS = {
    "status": " | ".join(STATUSES),
    "owns": "the paths this task changes; nobody else edits them meanwhile",
    "depends-on": "task ids (<proposal>/<NN>) that must be done first",
    "exclusive": "yes: runs alone (renames across the code, dependency upgrades)",
    "alone": "yes: committed in a batch of its own (migrations, shared configuration, the gate)",
    "spec": "the docs/SPEC.md section(s)",
    "acceptance": "the tests or spec rules that show it works",
    "tracker": "the issue in the team's tracker, if any (e.g. LIN-412)",
    "from": "the answered assumption it builds (docs/assumptions/…#aN): the answer approves it",
    "fixes": "the commits or tasks it fixes: its commit's `Fixes:` trailer",
    "widened": "the paths the build loop added to `owns` (`discipline build widen`): once per task",
}

BODY = """
## Brief

<!-- What to build, precisely enough for an agent that knows nothing else: the proposal's build step,
the spec sections and decisions it rests on, and what done looks like (the acceptance tests). -->

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
"""


class TaskError(ValueError):
    pass


@dataclass
class Task:
    id: str
    path: Path
    title: str = ""
    proposal: str = ""
    status: str = ""
    owns: list[str] = field(default_factory=list)
    depends_on: list[str] = field(default_factory=list)
    exclusive: bool = False
    spec: list[str] = field(default_factory=list)
    acceptance: list[str] = field(default_factory=list)
    tracker: str = ""
    started: str = ""
    base: str = ""
    built: str = ""
    units: list[str] = field(default_factory=list)
    blocked_by: str = ""
    source: str = ""     # `from:` the answered assumption the task builds
    built_tree: str = ""  # the snapshot tree `built` verified: new files in it (and not in `base`) are the task's
    alone: bool = False   # committed in a batch of its own (`build.batch`)
    batch: list[str] = field(default_factory=list)  # the batch-mates `build reopen` recorded
    approved: str = ""       # when a person approved its commit (`build approve`), for a unit that needs one
    approved_by: str = ""    # who approved it
    approved_tree: str = ""  # the working tree approved: once its code changes, it needs approving again
    fixes: list[str] = field(default_factory=list)  # `fixes:` the commits or tasks it fixes (a `Fixes:` trailer)
    widened: list[str] = field(default_factory=list)  # the paths `build widen` added to `owns`: once per task
    error: str = ""
    base_was: str = ""   # the `base` the file records, when it named a commit a rebase rewrote and it is gone

    @property
    def number(self) -> int:
        return int(self.id.rsplit("/", 1)[1])

    def rel(self) -> str:
        return self.path.relative_to(review.ROOT).as_posix() if self.path.is_relative_to(review.ROOT) else str(self.path)


def _one(meta: dict, key: str) -> str:
    value = meta.get(key)
    return value if isinstance(value, str) and not value.startswith("<") else ""


def load(path: Path) -> Task:
    tid = f"{path.parent.name}/{NAME.match(path.name).group(1)}"
    try:
        meta, _ = frontmatter.split(path.read_text(encoding="utf-8"))
    except frontmatter.FrontMatterError as e:
        return Task(tid, path, error=f"unreadable front matter, {e}")
    except UnicodeDecodeError:
        return Task(tid, path, error="unreadable: not UTF-8 text (save it as UTF-8)")
    except OSError as e:
        return Task(tid, path, error=f"unreadable: {e.strerror or e}")
    if meta is None:
        return Task(tid, path, error="no front matter")
    lst = lambda k: [v for v in frontmatter.as_list(meta.get(k)) if v and not v.startswith("<")]  # noqa: E731
    base = _one(meta, "base")
    moved = rewritten_base(base)
    return Task(tid, path, _one(meta, "title"), _one(meta, "proposal"), _one(meta, "status"), lst("owns"),
                lst("depends-on"), _one(meta, "exclusive").lower() in ("yes", "true"), lst("spec"), lst("acceptance"),
                _one(meta, "tracker"), _one(meta, "started"), moved or base, _one(meta, "built"), lst("units"),
                _one(meta, "blocked-by"), _one(meta, "from"), built_tree=_one(meta, "built-tree"),
                alone=_one(meta, "alone").lower() in ("yes", "true"), batch=lst("batch"),
                approved=_one(meta, "approved"), approved_by=_one(meta, "approved-by"),
                approved_tree=_one(meta, "approved-tree"), fixes=lst("fixes"), widened=lst("widened"),
                base_was=base if moved else "")


def rewritten_base(base: str) -> str:
    """What a rebase made of a task's `base` when it names a commit that is gone (docs/SPEC.md §6.9, delivery by
    rebase): its entry in the rewrite map (`worktrees.rewritten`); "" otherwise, the usual case (a base is a
    snapshot tree, which no rebase rewrites). No git command runs unless the map names it."""
    if not base:
        return ""
    name = base.strip().lower()
    if not any(old.startswith(name) for old in worktrees.rewrite_map(review.ROOT)) or review.tree_exists(base):
        return ""
    return worktrees.rewritten(review.ROOT, base)


def all_tasks(directory: Path | None = None) -> list[Task]:
    """Every task, in queue order: by the date of its proposal, then the proposal, then its number."""
    directory = directory or DIR
    found = [load(p) for p in sorted(directory.glob("*/*.md")) if NAME.match(p.name)] if directory.is_dir() else []
    dates = {path.stem: str(meta.get("date") or "") for path, meta in proposals()}
    return sorted(found, key=lambda t: (dates.get(t.id.split("/")[0], ""), t.id.split("/")[0], t.number))


def proposals() -> list[tuple[Path, dict]]:
    from . import decisions  # noqa: PLC0415
    return decisions.proposals(PROPOSALS)


def proposal_status(t: Task) -> str:
    path = review.ROOT / t.proposal if t.proposal else None
    if not path or not path.is_file():
        return ""
    return str(frontmatter.read(path.read_text(encoding="utf-8", errors="replace")).get("status") or "")


def write(t: Task, **changes) -> None:
    """Change front matter fields of a task's file, keeping its body."""
    try:
        frontmatter.update_fields(t.path, COMMENTS, **changes)
    except (ValueError, UnicodeDecodeError) as e:
        raise TaskError(f"{t.rel()}: {e}") from e


def slug(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:50] or "task"


def new(title: str, proposal: str, owns: list[str], depends_on: list[str] = (), exclusive: bool = False,
        spec: list[str] = (), acceptance: list[str] = (), draft: bool = False, directory: Path | None = None,
        source: str = "", brief: str = "", alone: bool = False, fixes: list[str] | tuple[str, ...] = ()) -> Path:
    directory = directory or DIR
    stem = Path(proposal).stem
    prop = PROPOSALS / f"{stem}.md"
    if not prop.is_file():
        raise TaskError(f"no proposal docs/proposals/{stem}.md")
    if not owns and not draft:
        raise TaskError("a task that can be built names what it owns (--owns), or is a --draft")
    folder = directory / stem
    folder.mkdir(parents=True, exist_ok=True)
    taken = [int(m.group(1)) for p in folder.glob("*.md") if (m := NAME.match(p.name))]
    n = max(taken, default=0) + 1
    path = folder / f"{n:02d}-{slug(title)}.md"
    meta = {"title": title, "proposal": prop.relative_to(review.ROOT).as_posix() if prop.is_relative_to(review.ROOT) else str(prop),
            "status": "draft" if draft else "ready", "owns": list(owns), "depends-on": list(depends_on),
            "exclusive": "yes" if exclusive else "no", "spec": list(spec), "acceptance": list(acceptance), "tracker": ""}
    if alone:  # optional: written only when set (after `exclusive`), so task files stay as they were without it
        rest = {k: meta.pop(k) for k in ("spec", "acceptance", "tracker")}
        meta = {**meta, "alone": "yes", **rest}
    if source:
        meta["from"] = source
    if fixes:  # optional: written only when given, so task files stay as they were without it
        meta["fixes"] = list(fixes)
    body = BODY.replace("## Brief\n\n", f"## Brief\n\n{brief}\n\n", 1) if brief else BODY
    path.write_text(frontmatter.dump(meta, COMMENTS) + body, encoding="utf-8")
    return path


def append_brief(tid: str, text: str) -> None:
    """Add a paragraph to the end of a task's brief (an answer it now carries)."""
    t = find(tid)
    content = t.path.read_text(encoding="utf-8")
    m = re.search(r"^## Brief\n(.*?)(?=^## |\Z)", content, re.M | re.S)
    if not m:
        t.path.write_text(content.rstrip("\n") + f"\n\n## Brief\n\n{text}\n", encoding="utf-8")
        return
    section = m.group(1).rstrip("\n") + f"\n\n{text}\n\n"
    t.path.write_text(content[:m.start(1)] + section + content[m.end(1):], encoding="utf-8")


# ---------------------------------------------------------------- state worked out from the repository

def stamp_ms(stamp: str) -> int:
    """A task's ISO stamp ('2026-12-08T16:23:19.694Z') in milliseconds; 0 when empty or unreadable. A stamp
    without a zone is UTC (the review loop's clock), never the machine's local time."""
    try:
        when = dt.datetime.fromisoformat(str(stamp or "").replace("Z", "+00:00"))
    except ValueError:
        return 0
    if when.tzinfo is None:
        when = when.replace(tzinfo=dt.timezone.utc)
    return int(when.timestamp() * 1000)


def now_stamp() -> str:
    """Now, in UTC with milliseconds, after every ledger row (the review loop's clock)."""
    ms = review.next_at(review.LEDGER)
    return dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def ledger_rows() -> list[dict]:
    """The review ledger, read once by a command that asks about many tasks (pass it as `rows`)."""
    return review.read_jsonl(review.LEDGER)


def unreviewed(t: Task, rows: list[dict] | None = None) -> list[str]:
    """The (unit:lens) pairs of the units a built task changed that have not been reviewed since it was
    built. A baseline row doesn't count as a review; a requeue after it makes the pair due again.
    `rows` is the ledger when the caller already read it (`ledger_rows()`)."""
    lenses_of = {u["id"]: list(u.get("lenses") or []) for u in review.UNITS["units"]}
    pending = review_progress(stamp_ms(t.built), t.units, lenses_of, ledger_rows() if rows is None else rows)[0]
    return [p for p in pending if p not in _current_pairs(tuple(sorted({p.split(":")[0] for p in pending})))]


def _current_pairs(units: tuple[str, ...]) -> frozenset[str]:
    """The (unit:lens) pairs of `units` whose content now is content they were reviewed at, not only
    baselined: the review loop counts them current (`review.cmd_plan`) and never selects them again, so
    a built task doesn't wait for them (a unit reviewed at its final content before the task was stamped
    built). Only the units with pending pairs are hashed."""
    if not units:
        return frozenset()
    ledger, base = review.reviewed(), review.baselined()
    out = set()
    for uid, hashes in review.all_hashes(list(_files()), [u for u in review.UNITS["units"] if u["id"] in units]).items():
        for lens, h in hashes.items():
            if h in ledger.get(uid, {}).get(lens, []) and (uid, lens, h) not in base:
                out.add(f"{uid}:{lens}")
    return frozenset(out)


def review_progress(since: int, units: list[str], lenses_of: dict[str, list[str]],
                    rows: list[dict]) -> tuple[list[str], int | None]:
    """The one rule for whether a built task's review is done, shared by `discipline tasks` and
    `discipline retro`: the (unit:lens) pairs of `units` (their lenses in `lenses_of`) not reviewed in a
    ledger row at or after `since`, and when the last of them was reviewed (None while one is pending;
    `since` itself when the units have no pairs at all). A baseline row doesn't count as a review; a
    requeue after it makes the pair due again."""
    pairs = [(u, lens) for u in units if u in lenses_of for lens in lenses_of[u]]
    wanted = set(pairs)
    seen: dict[tuple, bool] = {}
    when = since if not pairs else None
    for r in sorted(rows, key=lambda x: x.get("at") or 0):
        key = (r.get("unit"), r.get("lens"))
        if (r.get("at") or 0) < since or key not in wanted:
            continue
        if r.get("requeue"):
            seen[key] = False
        elif not r.get("baseline"):
            seen[key] = True
        done = all(seen.get(p) for p in pairs)
        when = (when or r.get("at")) if done else None
    return [f"{u}:{lens}" for u, lens in pairs if not seen.get((u, lens))], when


def is_done(t: Task, rows: list[dict] | None = None) -> bool:
    return t.status == "built" and bool(t.built) and not unreviewed(t, rows)


def unfinished(t: Task, rows: list[dict] | None = None) -> bool:
    """Whether the task's work is still under way: building, or built, not yet reviewed (`is_done`) and not
    committed (`committed_build`). A committed build is finished, whatever later edits to its units make of
    its review: its work is in the history (whether it is done is read from its units' content, which
    another task may change)."""
    return t.status == "building" or (t.status == "built" and not is_done(t, rows) and not committed_build(t))


def state(t: Task, rows: list[dict] | None = None) -> str:
    """The status, with `built` split into `built` (review pending), `approval` (reviewed, waiting for a
    person's approval: `approval_of`) and `done`."""
    if is_done(t, rows):
        return "approval" if approval_of(t)[0] == "approval" else "done"
    return t.status


# ---------------------------------------------------------------- units that always need a person

# The front matter `discipline build approve` writes, cleared when the task is built again.
NO_APPROVAL = {"approved": "", "approved-by": "", "approved-tree": ""}
# How many commits back `committed_build` looks for the commit of a task's build.
COMMITS_SEEN = 500


def _marked(config: dict | None) -> set[str]:
    units = (config or {}).get("units")
    return {u["id"] for u in units if isinstance(u, dict) and isinstance(u.get("id"), str) and u.get("human") is True} \
        if isinstance(units, list) else set()


def human_units(base: str = "") -> set[str]:
    """The units that always need a person before an agent commits a change to them (`"human": true` in
    .discipline/units.yaml; docs/proposals/gate-speed.md §3.8): marked now, or in the units as the tree
    `base` has it (the tree a task started from), so a task can't take the mark off its own change (the
    checks come from before the change)."""
    return _marked(review.UNITS) | (_marked(review.value_at(base, "units")) if base else set())


def needs_person(t: Task) -> list[str]:
    """The units among the task's recorded units (`tasks built`) that always need a person."""
    return sorted(set(t.units) & human_units(t.base))


@lru_cache(maxsize=1)
def _task_commits() -> tuple[tuple[str, tuple[str, ...]], ...]:
    """(commit, the task ids of its `Task:` trailers) for the newest `COMMITS_SEEN` commits; () before the
    first commit."""
    r = subprocess.run(["git", "log", f"-{COMMITS_SEEN}", "--format=%H%x1f%(trailers:key=Task,valueonly,separator=%x2C)%x1e"],
                       cwd=review.ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        return ()
    out = []
    for rec in r.stdout.split("\x1e"):
        sha, _, ids = rec.strip().partition("\x1f")
        if sha:
            out.append((sha, tuple(norm_id(x) for x in ids.split(",") if x.strip())))
    return tuple(out)


def build_commit(t: Task) -> str:
    """The commit of this build of the task, "" when it isn't committed: the newest commit that names it in
    a `Task:` trailer and holds its task file with the same `built` stamp (an earlier build's commit, or a
    commit that only took the task file along with another task's work, doesn't count)."""
    if not t.built:
        return ""
    for sha, ids in _task_commits():
        if t.id in ids:
            text = review.read_at(sha, t.rel())
            if text is not None and str(frontmatter.read(text).get("built") or "") == t.built:
                return sha
    return ""


def committed_build(t: Task) -> bool:
    """Whether this build of the task is committed (`build_commit`)."""
    return bool(build_commit(t))


def committed_reviewed(t: Task) -> bool:
    """Whether this build of the task is committed with its review done: in the commit of the build
    (`build_commit`), every lens of each unit the task changed (its recorded units) has content the ledger
    records a review at (a baseline is not one; a requeue drops the reviews before it). A later task's edit
    to the units doesn't undo it; a build committed before any review (a person's commit, the build loop
    with the review off) is not reviewed, so its own edits to the checks don't judge it (docs/SPEC.md §6.3)."""
    sha = build_commit(t)
    if not sha:
        return False
    ents = review.tree_entries(sha)
    ledger, base = review.reviewed(), review.baselined()
    for u in review.UNITS["units"]:
        if u["id"] not in t.units:
            continue
        for lens in u.get("lenses") or []:
            h = review.unit_hash_at(u, ents, review.lens_context(u, lens))
            if review.pair_state(u["id"], lens, h, ledger, base) != "ok":
                return False
    return True


@lru_cache(maxsize=1)
def code_now() -> str:
    """The code of the working tree as one hash (`gate.code_tree`: the records left out), once a command."""
    from .gate import code_tree  # noqa: PLC0415 -- gate imports this module
    return code_tree(review.snapshot_tree())


def approval_current(t: Task) -> bool:
    """Whether a person approved the task for the code as it is now: the code of the tree they approved
    (`approved-tree`) is the code of the working tree. Records (docs/, .agents/, .discipline/review/) may change."""
    from .gate import code_tree  # noqa: PLC0415 -- gate imports this module
    return bool(t.approved and t.approved_tree and review.tree_exists(t.approved_tree)
                and code_tree(t.approved_tree) == code_now())


def approval_of(t: Task) -> tuple[str, list[str]]:
    """Whether a built task waits for a person before an agent may commit it, and for which units:
    ("", []) when it doesn't (not built, no unit that needs a person, or this build is committed);
    ("approval", units) until a person approves it for the code as it is (`discipline build approve`);
    ("approved", units) once they have, until it is committed."""
    if t.status != "built" or not t.built:
        return "", []
    units = needs_person(t)
    if not units or committed_build(t):
        return "", []
    return ("approved" if approval_current(t) else "approval"), units


def approval_note(t: Task, units: list[str]) -> str:
    """Why a task waits for a person, for `tasks list`, the plan and the dependent tasks' reasons."""
    again = " again: its code changed since it was approved" if t.approved else ""
    return (f"waits for a person's approval of {', '.join(units)}{again} (`discipline build approve {t.id}`, "
            f"then `discipline build commit {t.id}`)")


def _prefix(path: str) -> str:
    """A path as a prefix: the part before any glob character, directories without the trailing slash."""
    return re.split(r"[*?\[]", path, maxsplit=1)[0].rstrip("/")


def shared_path(a: list[str], b: list[str]) -> str:
    """The first path two lists of owned paths share, as written in the list that owns the narrower one
    (`src/billing/invoice.py` when the other owns `src/`), "" when they share none; a config file's two
    names (`config.alike`) are one path, as in `owned`."""
    for o in a:
        for p in b:
            for x in [_prefix(n) for n in config.alike(o)]:
                for y in [_prefix(n) for n in config.alike(p)]:
                    if x == y or not x or (y and y.startswith(x + "/")):
                        return p
                    if not y or x.startswith(y + "/"):
                        return o
    return ""


def overlaps(a: list[str], b: list[str]) -> bool:
    """Whether two lists of owned paths share any path; a config file's two names (`config.alike`) are one
    path, as in `owned`."""
    return bool(shared_path(a, b))


def _before(by_id: dict[str, Task]) -> dict[str, set[str]]:
    """Each task's dependencies, direct or through other tasks (a cycle ends where it closes)."""
    memo: dict[str, set[str]] = {}

    def deps(tid: str) -> set[str]:
        if tid in memo:
            return memo[tid]
        memo[tid] = set()  # a cycle (reported by `problems` on its own) stops here
        found: set[str] = set()
        for d in by_id[tid].depends_on if tid in by_id else []:
            found.add(d)
            found |= deps(d)
        memo[tid] = found
        return found

    for tid in by_id:
        deps(tid)
    return memo


def unordered_overlaps(tasks: list[Task], rows: list[dict] | None = None) -> list[tuple[Task, Task, str]]:
    """The pairs of open tasks (neither done, `is_done`, nor dropped, nor built with the build committed,
    `committed_build`) of one proposal whose `owns`
    overlap (a path equal to or under the other's: `shared_path`), where neither depends on the other,
    directly or through other tasks (docs/proposals/tasks-cover-their-files.md §3.7): (a, b, the shared
    path), a before b in the order given. Built side by side, two such tasks would edit the same file with
    no order between them. Tasks of different proposals are left to the plan, which keeps overlapping tasks
    apart."""
    rows = ledger_rows() if rows is None else rows
    valid = [t for t in tasks if not t.error]
    before = _before({t.id: t for t in valid})
    open_ = [t for t in valid if t.status != "dropped" and not is_done(t, rows)
             and not (t.status == "built" and committed_build(t))]
    pairs = []
    for i, a in enumerate(open_):
        for b in open_[i + 1:]:
            if a.proposal != b.proposal or a.id in before.get(b.id, ()) or b.id in before.get(a.id, ()):
                continue
            path = shared_path(a.owns, b.owns)
            if path:
                pairs.append((a, b, path))
    return pairs


def overlap_problem(a: Task, b: Task, path: str) -> str:
    """How `discipline check` and the slicing name an unordered pair: both tasks, the path, the fix."""
    return (f"tasks {a.id} and {b.id} of one proposal both own {path} with no order between them: "
            f"add `depends-on: [{a.id}]` to {b.rel()} (or the other way round)")


def owned(path: str, owns: list[str]) -> bool:
    """Whether `path` is under the paths `owns`; a config file's two names (units.yaml and the older
    units.json, `config.alike`) are owned alike."""
    return any(_prefix(o) == "" or p == _prefix(o) or p.startswith(_prefix(o) + "/") for o in owns for p in config.alike(path))


@lru_cache(maxsize=1)
def _files() -> tuple[str, ...]:
    """The repository's files, listed once per command (each command is its own process)."""
    return tuple(review.repo_files())


def units_of(owns: list[str]) -> list[str]:
    """The review units with files under the owned paths (or whose patterns cover them)."""
    files = list(_files())
    out = []
    for u in review.UNITS["units"]:
        if any(owned(f, owns) for f in review.unit_files(u, files)) or any(review.unit_of(_prefix(o) + "/x") == u["id"] for o in owns if _prefix(o)):
            out.append(u["id"])
    return out


def question_units() -> dict[str, int]:
    """{unit: number of open review questions in it recorded before 0.6, which waited for people. Newer
    questions are in docs/assumptions/, where only the blocking ones hold work back."""
    out: dict[str, int] = {}
    for q in review.open_questions():
        if q.get("unit") and "blocking" not in q and "hardToUndo" not in q:
            out[q["unit"]] = out.get(q["unit"], 0) + 1
    return out


def claimed_elsewhere() -> dict[str, dict[str, str]]:
    """{kind: {key: run}} of the tasks, units and owned paths that live runs other than the one this command
    works for claimed (`worktrees.held_elsewhere`); empty kinds when there are none or they can't be read."""
    try:
        return worktrees.held_elsewhere(review.ROOT, worktrees.current_run())
    except (worktrees.WorktreeError, OSError):
        return {kind: {} for kind in worktrees.KINDS}


def run_target() -> str:
    """The branch the run this command works for delivers to (`worktrees.current_run`, its run.json's
    `target`), "" outside a run or when it can't be read."""
    run_id = worktrees.current_run()
    if not run_id:
        return ""
    from . import runs  # noqa: PLC0415
    try:
        target = runs.Run.open(review.ROOT, run_id).info().get("target")
    except (runs.RunError, OSError):
        return ""
    return target if isinstance(target, str) else ""


def other_branches() -> list[tuple[str, list[str]]]:
    """(branch, owned paths) of the other branches in flight, from their work files. In a run, the branch it
    delivers to is not another one: the run's work is that branch's work (its worktree is on a branch of its
    own, docs/proposals/dag-runner.md §3.6), so the target's work file holds nothing back from it."""
    from . import work  # noqa: PLC0415
    mine = {work.current_branch(), run_target()} - {""}
    out = []
    for branch, _ref, header in work.in_flight():
        owns = [o.strip() for o in header.get("Owns", "").split(",") if o.strip() and o.strip() != "?"]
        if branch not in mine and owns:
            out.append((branch, owns))
    return out


def blocking_assumptions() -> list:
    """Open blocking items in docs/assumptions/: each holds back the task it names and the tasks whose
    paths cover its review unit."""
    from . import assumptions  # noqa: PLC0415
    return [i for i in assumptions.all_items() if i.blocking and i.state() != "confirmed" and i.state() != "changed"]


def held_by(t: Task, items: list) -> list[str]:
    units = None
    out = []
    for i in items:
        unit = (i.review or {}).get("unit")
        if i.task == t.id:
            out.append(i.ref)
        elif unit:
            units = units_of(t.owns) if units is None else units
            if unit in units:
                out.append(i.ref)
    return out


def approved(t: Task, status: str) -> bool:
    """A task may be built when its proposal is accepted (or being built), or when it builds a person's
    answer to an assumption: the answer is the approval."""
    return status in APPROVED or (bool(t.source) and status != "dropped")


def why_waiting(t: Task, by_id: dict[str, Task], questions: dict[str, int], approved: bool,
                blocking: list | None = None, done: dict[str, bool] | None = None) -> str:
    """Why a ready task can't start yet, or "" when it can (ownership conflicts aside)."""
    held = held_by(t, blocking if blocking is not None else blocking_assumptions())
    if held:
        return f"waits on blocking assumptions {', '.join(held)} (docs/assumptions/)"
    if not approved:
        return f"its proposal is not accepted ({t.proposal or 'no proposal'})"
    for d in t.depends_on:
        dep = by_id.get(d)
        if dep is None:
            return f"depends on {d}, which doesn't exist"
        if dep.status == "dropped":
            return f"depends on {d}, which was dropped"
        waits, units = approval_of(dep) if dep.status == "built" else ("", [])
        dep_done = done[d] if done is not None and d in done else is_done(dep) and waits != "approval"
        if not dep_done:
            if waits == "approval" and is_done(dep):
                return f"depends on {d}, which {approval_note(dep, units)}"
            return f"depends on {d} ({dep.status}{', review pending' if dep.status == 'built' else ''})"
    asked = {u: n for u, n in questions.items() if u in units_of(t.owns)}
    if asked:
        return "open review questions in " + ", ".join(f"{u} ({n})" for u, n in asked.items()) + " (`discipline review questions`)"
    return ""


# Why a ready task that stands alone waits while a batch is open or another task is picked beside it.
ALONE_WAIT = "stands alone: waits until the open batch is committed"


def plan(max_tasks: int = 1, tasks: list[Task] | None = None, batch: list[str] | tuple[str, ...] = ()) -> dict:
    """The tasks that can start now, up to `max_tasks`. `batch` is the build loop's open batch: tasks
    built and verified but not yet reviewed and committed. A task depending on one of them may start
    (dependent tasks share a batch once the earlier one verified), and a task that stands alone
    (`alone: yes`) waits until the batch is committed; it is never picked beside another task either."""
    tasks = all_tasks() if tasks is None else tasks
    by_id = {t.id: t for t in tasks}
    statuses = {}
    questions = question_units()
    building = [t for t in tasks if t.status == "building"]
    claimed: list[tuple[str, list[str]]] = [(t.id, t.owns) for t in building] + other_branches()
    alone = any(t.exclusive for t in building)
    reviewing = set(review.active_units())
    # What other live runs claimed (docs/proposals/dag-runner.md §3.6): their tasks, the units they review
    # and their owned-path locks, from git's common directory. Nothing changes when there are none.
    elsewhere = claimed_elsewhere()
    claimed += [(f"run {run}", [path]) for path, run in elsewhere["path"].items()]
    selected, waiting = [], []
    blocking = blocking_assumptions()
    rows = ledger_rows()  # once: the ledger only grows, and this runs at every session start
    pending = {t.id: unreviewed(t, rows) for t in tasks if t.status == "built"}
    reviewed = {t.id: t.status == "built" and bool(t.built) and not pending.get(t.id) for t in tasks}
    # Built tasks that wait for a person (`approval_of`): not done for the tasks depending on them until
    # approved, and their paths stay claimed until they are committed, so nobody builds over their work.
    approvals = {t.id: a for t in tasks if t.status == "built" and (a := approval_of(t))[0]}
    claimed += [(tid, by_id[tid].owns) for tid in approvals]
    done = {tid: ok and approvals.get(tid, ("",))[0] != "approval" for tid, ok in reviewed.items()}
    # For dependencies the open batch's tasks count as done, except one that needs a person: its work may
    # never be committed as it is, so nothing is built on it before it is approved.
    in_batch = {tid: True for tid in batch if tid in by_id and by_id[tid].status == "built" and not needs_person(by_id[tid])}
    after = {**done, **in_batch}
    for t in tasks:
        if t.status != "ready" or t.error:
            continue
        if t.proposal not in statuses:
            statuses[t.proposal] = proposal_status(t)
        reason = why_waiting(t, by_id, questions, approved(t, statuses[t.proposal]), blocking, after)
        if not reason and t.id in elsewhere["task"]:
            reason = f"run {elsewhere['task'][t.id]} is building it"
        if not reason and elsewhere["unit"]:
            busy = sorted(set(elsewhere["unit"]) & set(units_of(t.owns)))
            if busy:
                reason = f"run {elsewhere['unit'][busy[0]]} is reviewing {', '.join(busy)}"
        if not reason and reviewing:
            busy = sorted(reviewing & set(units_of(t.owns)))
            if busy:
                reason = f"the review loop is working on {', '.join(busy)}"
        if not reason:
            clash = next((who for who, owns in claimed if overlaps(t.owns, owns)), None)
            if alone or (t.exclusive and claimed):
                reason = "an exclusive task runs alone" if alone else "exclusive: waits until nothing else is building"
            elif clash:
                reason = f"its paths overlap those of {clash}"
            elif len(selected) >= max_tasks or any(s["alone"] for s in selected):
                reason = "queued"
            elif t.alone and (in_batch or selected):
                reason = ALONE_WAIT
        if reason:
            waiting.append({"id": t.id, "title": t.title, "reason": reason})
            continue
        selected.append({"id": t.id, "title": t.title, "file": t.rel(), "proposal": t.proposal, "owns": t.owns,
                         "units": units_of(t.owns), "spec": t.spec, "acceptance": t.acceptance,
                         "dependsOn": t.depends_on, "exclusive": t.exclusive, "alone": t.alone, "tracker": t.tracker})
        claimed.append((t.id, t.owns))
        alone = alone or t.exclusive
    from . import assumptions  # noqa: PLC0415
    return {
        "selected": selected,
        "waiting": waiting,
        "building": [{"id": t.id, "title": t.title, "owns": t.owns} for t in building],
        "reviewPending": [{"id": t.id, "pairs": pending[t.id]} for t in tasks if t.status == "built" and not reviewed[t.id]],
        # Reviewed, uncommitted, and needing a person: waiting for their approval, or approved and ready to commit.
        "approval": [{"id": tid, "title": by_id[tid].title, "units": by_id[tid].units, "approval": units,
                      "approved": st == "approved",
                      "approvedBy": by_id[tid].approved_by if st == "approved" else "",
                      **({} if st == "approved" else {"reason": approval_note(by_id[tid], units)})}
                     for tid, (st, units) in approvals.items() if reviewed[tid]],
        "blocked": [{"id": t.id, "title": t.title, "reason": t.blocked_by} for t in tasks if t.status == "blocked"],
        "done": sum(done.values()),
        "assumptions": assumptions.summary(),
    }


# ---------------------------------------------------------------- the gate

def problems(tasks: list[Task] | None = None) -> tuple[list[str], list[str]]:
    tasks = all_tasks() if tasks is None else tasks
    errs, warns = [], []
    if DIR.is_dir():
        bad = [p.relative_to(DIR).as_posix() for p in DIR.glob("*/*.md") if not NAME.match(p.name)]
        if bad:
            errs.append(f"task files not named <NN>-<slug>.md: {', '.join(sorted(bad))}")
        loose = [p.name for p in DIR.glob("*.md") if p.name != "README.md"]
        if loose:
            errs.append(f"task files must be in a folder named after their proposal: {', '.join(sorted(loose))}")
    by_id = {t.id: t for t in tasks}
    for t in tasks:
        if t.error:
            errs.append(f"{t.rel()}: {t.error}")
            continue
        if not t.title:
            errs.append(f"{t.rel()}: no title")
        if t.status not in STATUSES:
            errs.append(f"{t.rel()}: status must be one of {' | '.join(STATUSES)}")
        if not t.proposal or not (review.ROOT / t.proposal).is_file():
            errs.append(f"{t.rel()}: proposal {t.proposal or '(none)'} doesn't exist")
        elif Path(t.proposal).stem != t.id.split("/")[0]:
            errs.append(f"{t.rel()}: is in folder {t.id.split('/')[0]}/ but names proposal {t.proposal}")
        if t.status in ("ready", "building") and not t.owns:
            errs.append(f"{t.rel()}: a {t.status} task names what it owns (owns:)")
        if t.status == "blocked" and not t.blocked_by:
            errs.append(f"{t.rel()}: blocked without a reason (blocked-by:)")
        if t.status == "built" and not t.built:
            errs.append(f"{t.rel()}: built without the time it was built (use `discipline tasks built`)")
        missing = [d for d in t.depends_on if d not in by_id]
        if missing:
            errs.append(f"{t.rel()}: depends on tasks that don't exist: {', '.join(missing)}")
    cycle = _cycle(by_id)
    if cycle:
        errs.append(f"tasks depend on each other in a cycle: {' → '.join(cycle)}")
    building = [t for t in tasks if t.status == "building"]
    for i, a in enumerate(building):
        for b in building[i + 1:]:
            if overlaps(a.owns, b.owns):
                errs.append(f"tasks {a.id} and {b.id} are both building and own overlapping paths")
    rows = ledger_rows()
    errs.extend(overlap_problem(a, b, path) for a, b, path in unordered_overlaps(tasks, rows))
    blocked = [f"{t.id} ({t.blocked_by})" for t in tasks if t.status == "blocked" and t.blocked_by]
    if blocked:
        warns.append(f"blocked tasks waiting for a person: {', '.join(blocked)}")
    waiting = [f"{t.id} ({', '.join(units)})" for t in tasks if not t.error and t.status == "built" and is_done(t, rows)
               and (a := approval_of(t))[0] == "approval" and (units := a[1])]
    if waiting:
        warns.append(f"built tasks waiting for a person's approval before they are committed: {', '.join(waiting)} "
                     "(`discipline build approve <task>`)")
    groups: dict[str, list[Task]] = {}
    for t in tasks:
        if t.proposal and not t.error:
            groups.setdefault(t.proposal, []).append(t)
    for prop, group in groups.items():
        status = proposal_status(group[0])
        active = [t for t in group if t.status != "dropped"]
        if any(t.status in ("building", "built") for t in group) and status in ("proposal", "dropped"):
            warns.append(f"{prop} is `{status}` but tasks of it are being built")
        if active and all(state(t, rows) == "done" for t in active) and status in APPROVED:
            warns.append(f"{prop}: every task is done; set its status to `built`")
    return errs, warns


def cycle(by_id: dict[str, Task]) -> list[str]:
    """A dependency cycle among the tasks `by_id` (their ids, the first repeated at the end), [] when there is
    none: the check `discipline check` runs, for a caller trying an order before writing it (`build widen`)."""
    return _cycle(by_id)


def _cycle(by_id: dict[str, Task]) -> list[str]:
    seen: dict[str, int] = {}  # 1 = on the path, 2 = finished

    def visit(tid: str, path: list[str]) -> list[str]:
        seen[tid] = 1
        for d in by_id[tid].depends_on:
            if d not in by_id:
                continue
            if seen.get(d) == 1:
                return path[path.index(d):] + [d] if d in path else [tid, d]
            if not seen.get(d):
                found = visit(d, path + [d])
                if found:
                    return found
        seen[tid] = 2
        return []

    for tid in by_id:
        if not seen.get(tid):
            found = visit(tid, [tid])
            if found:
                return found
    return []


# ---------------------------------------------------------------- commands

TASK_ID = re.compile(r"^([\w.-]+)/(\d+)$")


def parse_id(ref: str) -> tuple[str, int] | None:
    """A task id `<proposal>/<NN>` as (proposal, number), or None when `ref` isn't one."""
    m = TASK_ID.match((ref or "").strip())
    return (m.group(1), int(m.group(2))) if m else None


def norm_id(ref: str) -> str:
    """A task id in its one spelling, `<proposal>/<NN>` (`invoicing/1` and `invoicing/001` are both
    `invoicing/01`), or `ref` stripped when it isn't a task id. Task ids are compared in this form."""
    parsed = parse_id(ref)
    return f"{parsed[0]}/{parsed[1]:02d}" if parsed else (ref or "").strip()


def find(tid: str) -> Task:
    tasks = {t.id: t for t in all_tasks()}
    if tid not in tasks:
        raise TaskError(f"no task {tid} (see `discipline tasks list`)")
    return tasks[tid]


def find_valid(tid: str) -> Task:
    """A task that can be changed: one whose file can be read (`discipline check` names the problem)."""
    t = find(tid)
    if t.error:
        raise TaskError(f"{t.rel()}: {t.error}; fix the file first (`discipline check`)")
    return t


def start(tid: str, batch: list[str] | tuple[str, ...] = ()) -> Task:
    """Mark a ready task building. `batch` is the build loop's open batch (`plan`): built tasks in it
    count as done for this task's dependencies."""
    t = find_valid(tid)
    if t.status != "ready":
        raise TaskError(f"{tid} is {t.status}, not ready")
    tasks = all_tasks()
    by_id = {x.id: x for x in tasks}
    in_batch = {d: True for d in batch if d in by_id and by_id[d].status == "built" and not needs_person(by_id[d])}
    reason = why_waiting(t, by_id, question_units(), approved(t, proposal_status(t)), done=in_batch or None)
    others = ([(x.id, x.owns) for x in tasks if x.status == "building" or (x.status == "built" and approval_of(x)[0])]
              + other_branches())
    clash = next((who for who, owns in others if overlaps(t.owns, owns)), None)
    if clash and not reason:
        reason = f"its paths overlap those of {clash}"
    busy = sorted(set(review.active_units()) & set(units_of(t.owns)))
    if busy and not reason:
        reason = f"the review loop is working on {', '.join(busy)}"
    if reason:
        raise TaskError(f"{tid} can't start: {reason}")
    base = review.snapshot_tree()
    review.pin_trees({base})
    write(t, status="building", started=now_stamp(), base=base, built="", **{"built-tree": ""}, units=[], **{"blocked-by": ""},
          **({"batch": []} if t.batch else {}), **(NO_APPROVAL if t.approved or t.approved_tree else {}))
    # The proposal is being built now: change only its status line, keeping its comments.
    prop = review.ROOT / t.proposal
    text = prop.read_text(encoding="utf-8")
    end = text.find("\n---", 3)
    if text.startswith("---") and end > 0:
        head = re.sub(r"^status:([ \t]+)(?:accepted|built)\b", r"status:\1building", text[:end], count=1, flags=re.M)
        prop.write_text(head + text[end:], encoding="utf-8")
    return find(tid)


def changed_since(base: str, now: str = "") -> list[str]:
    """The files that differ between `base` and `now` (default: the working tree as it is)."""
    now = now or review.snapshot_tree()
    out = review._git("diff", "--name-only", "-z", "--no-renames", base, now).decode()
    return sorted(p for p in out.split("\0") if p)


def changed_lines(base: str, now: str) -> int:
    """The lines of code that differ between the trees `base` and `now` (added plus deleted), the records
    under docs/, .agents/, .discipline/review/ and .discipline/build/ left out, as from the gate's code tree; a
    binary file counts nothing. 0 when either tree is missing: the build loop's batch limit (`build.batch`
    `lines`) then counts tasks only."""
    from .gate import CODE_RECORDS  # noqa: PLC0415 -- gate imports this module
    if not (base and now and review.tree_exists(base) and review.tree_exists(now)):
        return 0
    out = review._git("diff", "--numstat", "-z", "--no-renames", base, now).decode("utf-8", "surrogateescape")
    total = 0
    for entry in out.split("\0"):
        parts = entry.split("\t", 2)
        if len(parts) == 3 and not parts[2].startswith(CODE_RECORDS):
            total += sum(int(x) for x in parts[:2] if x.isdigit())
    return total


def task_lines(t: Task) -> int:
    """The lines of code a built task changed (`changed_lines` from its base to the tree it was verified at)."""
    return changed_lines(t.base, t.built_tree)


# Which files are tests, unless the project says (`testGlobs` in .discipline/project.yaml).
DEFAULT_TEST_GLOBS = ["**/test_*", "**/*_test.*", "**/*.test.*", "**/*.spec.*", "**/tests/**",
                      "**/test/**", "**/__tests__/**", "**/spec/**", "**/specs/**"]


# The tree whose gate commands judge the change being verified or committed now (`checks_from`); "" for
# the working tree's. A stack, so a nested use restores the outer one.
_GATE_FROM: list[str] = []


@contextmanager
def checks_from(tree: str) -> Iterator[None]:
    """While inside, `project()` gives `gate`, `affectedGate` and `smoke` as project.yaml in the git tree
    `tree` has them (`review.gate_settings_from`): the gate that judges a change comes from before it
    (docs/SPEC.md §6.3). `tree` "" (or one git doesn't have) changes nothing."""
    _GATE_FROM.append(tree if tree and review.tree_exists(tree) else "")
    try:
        yield
    finally:
        _GATE_FROM.pop()


def project() -> dict:
    """The project's settings (.discipline/project.yaml, or the older project.json: `config.load`), {}
    when there is none; TaskError when it is hand-edited into something unreadable or of the wrong shape
    (naming the file, and for YAML the line), which commands report rather than crash on. Inside
    `checks_from`, the gate commands come from that tree."""
    try:
        out = config.load("project", review.ROOT, default={})
    except config.ConfigError as e:
        raise TaskError(f"invalid {e}") from e
    if _GATE_FROM and _GATE_FROM[-1]:
        out = review.gate_settings_from(out, _GATE_FROM[-1])
    return out


def judged_from_base(t: Task, rows: list[dict] | None = None) -> bool:
    """Whether the checks of the task's review still come from its base: building, or built and neither
    reviewed (`is_done`) nor committed with its review done (`committed_reviewed`). Stricter than
    `unfinished`: a build committed before its review still awaits it, and is judged by the checks it
    started from, not by the ones it wrote."""
    return t.status == "building" or (t.status == "built" and not is_done(t, rows) and not committed_reviewed(t))


def checks_tasks(units: list[str] | None = None, all_tasks_: list[Task] | None = None) -> list[Task]:
    """The tasks whose review is judged by their base (`judged_from_base`: building, or built and neither
    reviewed nor committed reviewed) with a base git still has, first started first; with `units`, only
    those covering one of them (their recorded units, or those their paths cover). The first one's base is
    where the checks of their review come from."""
    found = all_tasks() if all_tasks_ is None else all_tasks_
    rows = ledger_rows()
    out = [t for t in found if not t.error and t.base and judged_from_base(t, rows)
           and review.tree_exists(t.base) and (units is None or set(units) & {*t.units, *units_of(t.owns)})]
    return sorted(out, key=lambda t: stamp_ms(t.started))


# The smoke command (docs/proposals/gate-speed.md §3.8, build step 12): `smoke` in project.yaml, optional,
# a command that starts the product and checks it from outside. How long it may run, unless it says.
SMOKE_TIMEOUT = 300.0


def smoke_settings(value: object) -> tuple[str, float]:
    """A `smoke` setting as (the command, its timeout in seconds): a string is the command with the default
    timeout (`SMOKE_TIMEOUT`); an object gives `command` and `timeout` (a positive number of seconds).
    The command is "" (no smoke) when unset, not a string, empty or a template placeholder (`<...>`), and
    backticks around it are dropped, as for `gate`; a timeout that isn't a positive number is the default.
    `discipline check` reports the values of the wrong type (the project schema's `smoke` check, `config`)."""
    command, timeout = value, None
    if isinstance(value, dict):
        command, timeout = value.get("command"), value.get("timeout")
    command = command.strip().strip("`").strip() if isinstance(command, str) else ""
    if command.startswith("<"):
        command = ""
    ok = isinstance(timeout, (int, float)) and not isinstance(timeout, bool) and timeout > 0
    return command, float(timeout) if ok else SMOKE_TIMEOUT


def smoke_command() -> str:
    """The project's smoke command ("" when it has none), from the tree `checks_from` names, if any."""
    return smoke_settings(project().get("smoke"))[0]


@dataclass
class SmokeRun:
    """One run of the smoke command: whether it passed, the last lines of its output, the command, its
    timeout and whether it hit it, and how long it took."""
    passed: bool
    tail: str
    command: str
    timeout: float
    timed_out: bool = False
    seconds: float = 0.0

    def failure(self) -> str:
        """Why it failed, for the refusal of `tasks built` and `build commit`, the tail of its output after it."""
        why = f"didn't finish within {self.timeout:g} s" if self.timed_out else "fails"
        return f"the smoke command (`{self.command}`) {why}:\n{self.tail}"

    def as_json(self) -> dict:
        return {"passed": self.passed, "command": self.command, "seconds": self.seconds,
                "timeout": self.timeout, "timedOut": self.timed_out}


def _stop_group(proc, sig) -> None:
    """Send `sig` to what is left of the smoke command's process group (it runs in a session of its own);
    nothing when the group is gone or the system has no process groups."""
    if not hasattr(os, "killpg"):
        if proc.poll() is None:
            proc.kill()
        return
    try:
        os.killpg(proc.pid, sig)
    except (ProcessLookupError, PermissionError):
        pass


def run_smoke(for_tasks: list[str] | tuple[str, ...] = (), step: str = "", tree: str = "") -> SmokeRun | None:
    """Run the project's smoke command (`smoke` in project.yaml, from the tree `checks_from` names) in the
    repository, None when it has none. It runs in a process group of its own, its standard input closed
    and its output in a temporary file (a server it starts may keep pipes open); past its timeout the
    whole group is killed and it fails, and what is left of the group is killed when it ends, so a
    product it started doesn't outlive the check (what it starts outside its group, such as containers
    or detached daemons, the command stops itself). Each run is timed and logged in the runs log as a gate
    run with scope `smoke` (`tree` is the working tree it ran on, snapshotted here when not given), and a
    pass is remembered in the local gate cache (scope `smoke`, so `discipline build stamp` can name it);
    a pass is never reused: the product is started and checked every time."""
    from .gate import code_tree, gate_row, record_gate, record_pass  # noqa: PLC0415 -- gate imports this module
    command, timeout = smoke_settings(project().get("smoke"))
    if not command:
        return None
    if not tree:
        try:
            tree = review.snapshot_tree()
        except (OSError, subprocess.CalledProcessError):
            tree = ""
    started, clock, timed_out = review.now_ms(), time.monotonic(), False
    with tempfile.TemporaryFile() as out:
        proc = subprocess.Popen(command, shell=True, cwd=review.ROOT, stdin=subprocess.DEVNULL, stdout=out,
                                stderr=subprocess.STDOUT, start_new_session=hasattr(os, "killpg"))
        try:
            code = proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            _stop_group(proc, signal.SIGKILL)
            code = proc.wait()
        _stop_group(proc, getattr(signal, "SIGKILL", signal.SIGTERM))  # what it left running
        out.seek(0)
        text = out.read().decode("utf-8", "replace")
    seconds = round(time.monotonic() - clock, 1)
    passed = code == 0 and not timed_out
    record_gate(gate_row(started, seconds, passed, "smoke", tree, for_tasks, step))
    if passed:
        record_pass(command, code_tree(tree), "smoke")
    tail = "\n".join(text.strip().splitlines()[-25:])
    return SmokeRun(passed, tail, command, timeout, timed_out, seconds)


def test_globs() -> list[str]:
    globs = project().get("testGlobs")
    return [g for g in globs if isinstance(g, str)] if isinstance(globs, list) and globs else DEFAULT_TEST_GLOBS


def is_test(path: str) -> bool:
    return review.matches(path, test_globs())


def is_code(path: str) -> bool:
    """A changed file that needs a test with it: not a test, not a record, not Markdown."""
    return not path.startswith(RECORDS) and not is_test(path) and not path.endswith((".md", ".markdown"))


def acceptance_path(entry: str) -> str | None:
    """The file or directory an acceptance entry names, or None when it names none: a spec rule, a
    description, a dotted test name (`tests.test_tasks.BuiltTest`, `tests.e2e.login`), left to the review; a
    file outside a folder is `name.ext`, with a single dot. A test inside a
    file (`path::Class::test`, `path:12`) and an anchor (`docs/SPEC.md#tasks`) name their file."""
    entry = entry.strip()
    if not entry or " " in entry:
        return None
    path = entry.split("#", 1)[0].split("::", 1)[0].split(":", 1)[0]
    if "/" in path or (path.count(".") == 1 and re.search(r"\.[a-z0-9]{1,5}$", path)):
        return path  # a dotted test name (`tests.e2e.login`) has more than one dot: not a file
    return None


def check_built(t: Task, changed: list[str], strict: bool, no_tests: str, base: str = "",
                may_own: list[str] | None = None) -> list[str]:
    """Why the task can't be marked built yet ([] when it can, before the gate). `may_own`: the paths it
    may change (default: what it owns; `may_own_of`)."""
    problems = []
    units_files = config.names("units")
    for entry in t.acceptance:
        path = acceptance_path(entry)
        if path is None:
            continue  # a spec rule or a description, checked by the review
        if not (review.ROOT / path).exists():
            problems.append(f"acceptance test {path} doesn't exist")
        elif path.endswith((".md", ".markdown")):
            continue  # a spec section: the task need not have changed it
        elif changed and not any(c == path or c.startswith(path.rstrip("/") + "/") for c in changed):
            problems.append(f"acceptance test {path} didn't change with the task")
    code = [f for f in changed if is_code(f)]
    if code and not any(is_test(f) for f in changed) and not no_tests.strip():
        problems.append(f"code changed without a test ({', '.join(code[:5])}{' …' if len(code) > 5 else ''}): add "
                        "the tests, or waive it with the reason (`--no-tests \"<reason>\"`)")
    if strict:
        outside = not_allowed(t, base, changed, t.owns if may_own is None else may_own, new_units=True)
        if outside:
            problems.append(f"changed files outside what it owns: {', '.join(outside[:10])}")
        if units_out := [f for f in outside if f in units_files]:
            # The file the units are in now: after a migration both names changed, the JSON one deleted.
            now = config.rel("units", review.ROOT)
            problems.append(f"{now if now in units_out else units_out[0]}: {units_change_refusal(base, changed)}; a task that doesn't own it may "
                            "only add paths covering files it added (to an existing unit, or as a new unit)")
    return problems


# What a build may change besides the paths it owns: the records it updates (docs/), and the branch work
# files people's sessions keep current while it runs. Everything else under .agents/ (the handover files
# every session reads) and under the review records (the review loop's state, `paths`) is outside any task.
BUILD_RECORDS = ("docs/", ".agents/work/")
# What `discipline build commit` stages besides the tasks' paths and the new files their verification saw
# (`built-tree`): new files under these records. Narrower than RECORDS and BUILD_RECORDS on docs/: a new
# file elsewhere under docs/ that no task's verification saw is someone else's (a person's notes, another
# tool's templates) and stays out of the task's commit.
COMMIT_RECORDS = ("docs/tasks/", "docs/assumptions/", "docs/decisions/", "docs/proposals/", "docs/DECISIONS.md",
                  "docs/SPEC.md", *REVIEW_RECORDS, ".agents/")
# Review state other runs append to: the history freely; the ledger and the diff bases only for units
# the task doesn't touch (a row for one of its own units would decide its own review).
# (in either layout's records folder).
REVIEW_APPENDED = {f"{folder}{name}": key for folder in paths.prefixes("review")
                   for name, key in (("history.jsonl", None), ("ledger.jsonl", "unit"), ("trees.jsonl", "unit"),
                                     ("runs.jsonl", None))}


def _lines_at(tree: str, path: str) -> set[str]:
    r = subprocess.run(["git", "cat-file", "-p", f"{tree}:{path}"], cwd=review.ROOT, capture_output=True, text=True)
    return set(r.stdout.splitlines()) if r.returncode == 0 else set()


def _review_rows_allowed(path: str, base: str, units: set[str]) -> bool:
    if path not in REVIEW_APPENDED:
        return False
    key = REVIEW_APPENDED[path]
    if key is None:
        return True
    if not base:
        return False
    try:
        now = (review.ROOT / path).read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return False
    before = _lines_at(base, path)
    for line in now:
        if line in before or not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError:
            return False
        if not isinstance(row, dict) or row.get(key) in units or not row.get(key):
            return False
    return True


# What a unit added to the units (units.yaml, or the older units.json) by a task that doesn't own it may
# hold: its paths and its lenses.
NEW_UNIT_KEYS = {"id", "include", "lenses"}


def _units_list(data: dict) -> list[dict] | None:
    units = data.get("units")
    if not isinstance(units, list) or not all(isinstance(u, dict) and isinstance(u.get("id"), str)
                                              and isinstance(u.get("include"), list) for u in units):
        return None
    return units


def units_change_refusal(base: str, changed: list[str]) -> str:
    """Why the change to the units (.discipline/units.yaml, or the older units.json; compared by value,
    whichever file each side has: `config.load_at`) since the tree `base` needs the task to own it, "" when
    it doesn't: it only adds paths covering files the task added (files in `changed` absent from `base`),
    each a path or glob in an existing unit's `include` or in a new unit of only `id`, `include` and
    `lenses`, matching at least one of those files and no other file of the repository. A new unit's
    lenses are every lens units.yaml lists, and no added file moves from the unit that covered it at
    `base` to another. Anything else (a unit removed, renamed or reordered, a path removed, lenses,
    exclude or context changed, any other setting changed, a path matching a file the task didn't add)
    is refused with the reason. Keys starting with `_` are comments, as the units schema has them, and
    aren't compared: `discipline config migrate` turns the older JSON's `_comment` into a YAML comment."""
    if not base:
        return "nothing to compare it with"
    try:
        before = config.load_at(base, "units", default=None, validate=False, root=review.ROOT)
        if before is None:
            return "it is new"
        now = config.load("units", review.ROOT, default=None, validate=False)
    except config.ConfigError as e:
        return f"it isn't valid {e.format}" if e.reason == "parse" else str(e)
    if now is None:
        return "it is deleted"
    if not isinstance(before, dict) or not isinstance(now, dict):
        return f"it isn't a {'JSON object' if config.rel('units', review.ROOT).endswith('.json') else 'YAML mapping'}"
    for key in sorted(_settings(before) | _settings(now)):
        if key != "units" and before.get(key) != now.get(key):
            return f"it changes {key!r}"
    old, new = _units_list(before), _units_list(now)
    if old is None or new is None:
        return "its units aren't a list of units with an id and include paths"
    new_ids = [u["id"] for u in new]
    if len(set(new_ids)) != len(new_ids):
        return "two units have the same id"
    by_id = {u["id"]: u for u in new}
    added: list[str] = []
    for u in old:
        n = by_id.get(u["id"])
        if n is None:
            return f"it removes or renames unit {u['id']!r}"
        for key in sorted((_settings(u) | _settings(n)) - {"include"}):
            if u.get(key) != n.get(key):
                return f"it changes {key!r} of unit {u['id']!r}"
        if missing := [p for p in u["include"] if p not in n["include"]]:
            return f"it removes {missing[0]!r} from unit {u['id']!r}"
        added += [p for p in n["include"] if p not in u["include"]]
    old_ids = {u["id"] for u in old}
    if [i for i in new_ids if i in old_ids] != [u["id"] for u in old]:
        return "it reorders units"
    for n in new:
        if n["id"] in old_ids:
            continue
        if extra := sorted(_settings(n) - NEW_UNIT_KEYS):
            return f"new unit {n['id']!r} sets {', '.join(extra)}"
        if why := _new_unit_lenses_refusal(n, lenses.names(now)):
            return why
        added += n["include"]
    if not added:
        return "it adds no paths"
    if not all(isinstance(p, str) and p for p in added):
        return "it adds a path that isn't a string"
    base_files = set(review._git("ls-tree", "-r", "-z", "--name-only", "--full-tree", base).decode().split("\0"))
    new_files = {f for f in changed if f not in base_files and (review.ROOT / f).is_file()}
    files = review.repo_files()
    for p in dict.fromkeys(added):
        hits = [f for f in files if review.matches(f, [p])]
        if not any(f in new_files for f in hits):
            return f"{p!r} covers no file the task added"
        if other := next((f for f in hits if f not in new_files), None):
            return f"{p!r} also covers {other}, which the task didn't add"
    for f in sorted(new_files):
        was, now_in = _unit_in(f, old), _unit_in(f, new)
        if was is not None and now_in != was:
            return f"{now_in!r} takes {f} from unit {was!r}"
    return ""


def _settings(mapping: dict) -> set:
    """The keys of a units mapping that are settings: those not starting with `_` (comments)."""
    return {k for k in mapping if not str(k).startswith("_")}


def _new_unit_lenses_refusal(unit: dict, all_lenses: list[str]) -> str:
    """Why a new unit's `lenses` needs the task to own units.yaml, "" when it doesn't: a task that doesn't
    own it may add a unit only with every lens units.yaml lists, so its own code can't choose fewer."""
    have = unit.get("lenses")
    if not isinstance(have, list) or not all(isinstance(lens, str) for lens in have):
        return f"new unit {unit['id']!r} has no lenses list"
    if missing := [lens for lens in all_lenses if lens not in have]:
        return f"new unit {unit['id']!r} leaves out lenses {', '.join(missing)}"
    if unknown := [lens for lens in have if lens not in all_lenses]:
        return f"new unit {unit['id']!r} has lenses {config.path('units', review.ROOT).name} doesn't list: {', '.join(unknown)}"
    return ""


def _unit_in(path: str, units: list[dict]) -> str | None:
    """The unit of `units` whose patterns cover `path`, the first that does (as `review.unit_of`)."""
    return next((u["id"] for u in units
                 if review.matches(path, u["include"]) and not review.matches(path, u.get("exclude") or [])), None)


def not_allowed(t: Task, base: str, changed: list[str], may_own: list[str], new_units: bool = False) -> list[str]:
    """The files changed since `base` that a build of `t` may not change: outside `may_own` and the
    records a build updates (`BUILD_RECORDS`); under the review records, anything but the history and
    the ledger and tree rows of units the task doesn't touch, and, with `new_units` (verifying a task),
    a units.yaml change that only adds paths covering files the task added (`units_change_refusal`)."""
    from .gate import LEGACY_GATE_CACHE_FILE  # noqa: PLC0415 -- gate imports this module
    units = set(review.units_touched(changed)) | set(units_of(t.owns))
    out = []
    for f in changed:
        if owned(f, may_own) or f.startswith(BUILD_RECORDS) or f == LEGACY_GATE_CACHE_FILE:
            continue
        if f.startswith(paths.prefixes("review")) and _review_rows_allowed(f, base, units):
            continue
        if new_units and f in config.names("units") and not units_change_refusal(base, changed):
            continue
        out.append(f)
    return out


def may_own_of(t: Task) -> list[str]:
    """The paths a build of `t` may change: what it owns and, for a task of a batch `build reopen` put back
    to building, what its batch-mates own. Its base predates their work and the batch's joint repair, so
    verifying it again sees their files changed too."""
    if not t.batch:
        return t.owns
    by_id = {x.id: x for x in all_tasks()}
    return list(dict.fromkeys(t.owns + [o for tid in t.batch if tid in by_id for o in by_id[tid].owns]))


def with_built(content: str, lines: list[str]) -> str:
    """`content` (a task file) with `lines` as bullets at the end of its "## Built" section, found outside code
    blocks; the section is made at the end when there is none. The file's line endings are kept."""
    nl = "\r\n" if "\r\n" in content else "\n"
    bullets = [f"- {line}{nl}" for line in lines]
    rows = content.splitlines(keepends=True)
    fenced, start, end = False, None, len(rows)
    for i, row in enumerate(rows):
        if frontmatter.FENCE.match(row):
            fenced = not fenced
            continue
        if fenced or not row.startswith("## "):
            continue
        if start is None and row.rstrip("\r\n").rstrip() == "## Built":
            start = i
        elif start is not None:
            end = i
            break
    if start is None:
        head = content.rstrip("\r\n")
        return (head + nl + nl if head else "") + f"## Built{nl}{nl}" + "".join(bullets)
    body = rows[start + 1:end]
    while body and not body[0].strip():
        body.pop(0)
    while body and not body[-1].strip():
        body.pop()
    if body and not body[-1].endswith("\n"):
        body[-1] += nl
    section = [rows[start] if rows[start].endswith("\n") else rows[start] + nl]
    section += ([nl] + body if body else []) + [nl] + bullets + ([nl] if end < len(rows) else [])
    return "".join(rows[:start] + section + rows[end:])


def append_built(tid: str, lines: list[str]) -> None:
    """Add bullets to the end of a task's Built section (made at the end when the file has none)."""
    t = find(tid)
    content = t.path.read_bytes().decode("utf-8")
    t.path.write_bytes(with_built(content, lines).encode("utf-8"))


def cover_new_files(t: Task, changed: list[str]) -> list[dict]:
    """Put the files task `t` added (in `changed`, absent from its base) that no unit covers into a unit
    (`review.cover`, docs/proposals/tasks-cover-their-files.md §3.4), so the gate's coverage check passes
    and the units change is one `units_change_refusal` accepts (it only adds paths for the task's new
    files). Returns [{path: the file, unit, why: what decided it, include: the path added}], [] when
    nothing was uncovered or the project has no units file; each is also noted in the task's Built
    section. TaskError, the task left building, when the rule can't choose a unit for a file (naming the
    candidates and `discipline review cover <file> --unit <id>`), or the units file can't be edited."""
    if not changed or not config.exists("units", review.ROOT):
        return []
    base_files = set(review._git("ls-tree", "-r", "-z", "--name-only", "--full-tree", t.base).decode().split("\0"))
    present = set(review.repo_files())
    todo = review.uncovered([f for f in changed if f not in base_files and f in present])
    if not todo:
        return []
    try:
        result = review.cover(todo)
    except config.ConfigError as e:
        raise TaskError(f"{t.id} isn't built yet: the files it added are in no review unit ({', '.join(todo[:10])}), "
                        f"and they can't be added: {e}") from e
    covered = [{"path": r["file"], "unit": r["unit"], "why": r["reason"], "include": r["path"]} for r in result["added"]]
    if result["written"] and covered:
        append_built(t.id, [f"`{c['path']}` added to review unit {c['unit']} as `{c['include']}` ({c['why']}; "
                            "by `discipline tasks built`)" for c in covered])
    if result["refused"]:
        raise TaskError(f"{t.id} isn't built yet: the files it added can't be put in a review unit:\n- "
                        + "\n- ".join(f"{r['file'] or 'units'}: {r['reason']}" for r in result["refused"]))
    if result["open"]:
        lines = [f"{o['file']}: {o['reason']}" + (f" (candidates: {', '.join(o['candidates'])})" if o["candidates"] else "")
                 + f"; run `{o['command']}`" for o in result["open"]]
        done = f"\n(added meanwhile: {', '.join(c['path'] + ' to ' + c['unit'] for c in covered)})" if covered else ""
        raise TaskError(f"{t.id} isn't built yet: no review unit could be chosen for files it added; choose one for "
                        "each:\n- " + "\n- ".join(lines) + done)
    return covered


def built(tid: str, strict: bool = False, no_tests: str = "", gate: bool = True,
          cache: bool = True, affected: bool = False
          ) -> tuple[Task, list[str], GateRun | None, SmokeRun | None, list[dict]]:
    """Mark a task built, once it is verified: its acceptance tests exist and changed, code didn't
    change without a test (unless `no_tests` gives the reason), with `strict` nothing changed outside
    what it owns (`not_allowed`: docs/ and the branch work files aside, and no review state for its own
    units; for a task of a reopened batch, what its batch-mates own too: `may_own_of`), and the project's gate passes (not run again when it already passed on this code, unless
    `cache` is off: `gate.gate_run`); with `affected`, the affected gate over the files changed since the
    task's base, in place of the full one (the full gate when the project has none). Before all that, with
    or without `strict`, the files the task added that no unit covers go into a unit (`cover_new_files`),
    and the tree is taken again, so the units change is part of what is checked; with `strict` and
    `gate`, then the project's smoke command when it has one (`run_smoke`, never reused). The gate
    commands are those of the task's base (`checks_from`): a task that edits them is judged by the old
    ones. Returns the task, the files it changed outside what it owns (the records under docs/, .agents/
    and .discipline/review/ aside), the gate's run (None without `gate`), the smoke command's (None when
    none ran) and the files put into a unit (`cover_new_files`). On a failed check the task stays
    building; TaskError says why."""
    t = find_valid(tid)
    if t.status != "building":
        raise TaskError(f"{tid} is {t.status}, not building (`discipline tasks start` it first)")
    now, run, smoke, covered = "", None, None, []
    may_own = may_own_of(t)
    if t.base and review.tree_exists(t.base):
        now = review.snapshot_tree()
        changed = changed_since(t.base, now)
        if covered := cover_new_files(t, changed):
            now = review.snapshot_tree()  # the units change is part of what is verified
            changed = changed_since(t.base, now)
        units = sorted(review.units_touched(changed))
        outside = [f for f in changed if not owned(f, may_own) and not f.startswith(RECORDS)]
    else:
        changed, units, outside = [], units_of(t.owns), []
    problems = check_built(t, changed, strict, no_tests, t.base if changed else "", may_own)
    if problems:
        raise TaskError(f"{tid} isn't built yet:\n- " + "\n- ".join(problems))
    if gate:
        from .gate import gate_run  # noqa: PLC0415 -- gate imports this module
        since = t.base if affected and t.base and review.tree_exists(t.base) else ""
        # The gate commands that judge the task are those of its base: a change can't edit its own judge.
        with checks_from(t.base):
            run = gate_run("affected" if affected else "full", [t.id], "verify", now, cache, since)
        if not run.passed:
            what = "the affected gate" if run.scope == "affected" else "the gate"
            raise TaskError(f"{tid} isn't built yet: {what} (`{run.command}`) fails:\n{run.tail}")
        if strict:
            # After the gate passed, the product started and checked from outside (gate-speed.md §3.8).
            with checks_from(t.base):
                smoke = run_smoke([t.id], "verify", now)
            if smoke and not smoke.passed:
                raise TaskError(f"{tid} isn't built yet: {smoke.failure()}")
    fields = {"status": "built", "built": now_stamp(), "built-tree": now, "units": units,
              **(NO_APPROVAL if t.approved or t.approved_tree else {})}  # a new build needs approving anew
    if now:
        review.pin_trees({now})
    if no_tests.strip():
        fields["tests-waived"] = no_tests.strip()
    write(t, **fields)
    return find(tid), outside, run, smoke, covered


def set_status(tid: str, status: str, reason: str = "") -> Task:
    t = find_valid(tid)
    if status not in SETTABLE:
        raise TaskError(f"use one of {', '.join(SETTABLE)} (building and built are set by `start` and `built`)")
    if status == "blocked" and not reason.strip():
        raise TaskError("say why it is blocked (--reason), e.g. the question it waits on")
    if status == "ready" and not t.owns:
        raise TaskError(f"{tid} names nothing it owns yet: fill in owns: first")
    write(t, status=status, **{"blocked-by": reason.strip() if status == "blocked" else ""})
    return find(tid)


def as_json(t: Task, rows: list[dict] | None = None) -> dict:
    rows = ledger_rows() if rows is None else rows
    approval = approval_of(t)
    return {"id": t.id, "title": t.title, "file": t.rel(), "proposal": t.proposal, "status": t.status, "state": state(t, rows),
            "owns": t.owns, "dependsOn": t.depends_on, "exclusive": t.exclusive, "alone": t.alone, "spec": t.spec,
            "acceptance": t.acceptance, "tracker": t.tracker, "started": t.started, "built": t.built,
            "units": t.units, "blockedBy": t.blocked_by, "reviewPending": unreviewed(t, rows) if t.status == "built" else [],
            # The units that need a person before an agent commits it ([] when none, or once committed),
            # and who approved it for the code as it is ("" while it waits).
            "approval": approval[1], "approvedBy": t.approved_by if approval[0] == "approved" else ""}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="discipline tasks", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("new")
    n.add_argument("title")
    n.add_argument("--proposal", required=True, help="the proposal's name or path")
    n.add_argument("--owns", nargs="+", default=[])
    n.add_argument("--depends-on", nargs="+", default=[])
    n.add_argument("--exclusive", action="store_true")
    n.add_argument("--alone", action="store_true",
                   help="committed in a batch of its own (a migration, shared configuration, the gate itself)")
    n.add_argument("--spec", nargs="+", default=[])
    n.add_argument("--acceptance", nargs="+", default=[])
    n.add_argument("--draft", action="store_true", help="not ready to build yet")
    n.add_argument("--fixes", nargs="+", default=[], metavar="REF",
                   help="the commits or task ids this task fixes (its commit's `Fixes:` trailer)")
    ls = sub.add_parser("list")
    ls.add_argument("--proposal")
    ls.add_argument("--json", action="store_true")
    pl = sub.add_parser("plan")
    pl.add_argument("--max", type=int, default=1, help="how many tasks to start at once (default 1)")
    sub.add_parser("start").add_argument("id")
    bt = sub.add_parser("built")
    bt.add_argument("id")
    bt.add_argument("--strict", action="store_true",
                    help="refuse files changed outside what the task owns; then run the smoke command (`smoke`) after the gate")
    bt.add_argument("--no-tests", default="", metavar="REASON", help="code changed without a test, and why that is right")
    bt.add_argument("--json", action="store_true", help="print the built task as JSON (one line), with the units it changed")
    bt.add_argument("--no-cache", action="store_true", help="run the gate even when it already passed on this code")
    bt.add_argument("--affected", action="store_true",
                    help="run the affected gate (`affectedGate`) on the files changed since the task's base, in place of the full gate")
    st = sub.add_parser("set")
    st.add_argument("id")
    st.add_argument("status", choices=SETTABLE)
    st.add_argument("--reason", default="")
    a = p.parse_args(argv)
    try:
        if a.cmd == "new":
            path = new(a.title, a.proposal, a.owns, a.depends_on, a.exclusive, a.spec, a.acceptance, a.draft, alone=a.alone,
                       fixes=a.fixes)
            print(path.relative_to(review.ROOT))
        elif a.cmd == "list":
            tasks = [t for t in all_tasks() if not a.proposal or Path(t.proposal).stem == Path(a.proposal).stem]
            if a.json:
                rows = ledger_rows()
                print(json.dumps([as_json(t, rows) for t in tasks], indent=1))
                return 0
            rows = ledger_rows()
            states = {t.id: state(t, rows) for t in tasks}
            for t in tasks:
                waits, units = approval_of(t) if t.status == "built" else ("", [])
                note = (f"  blocked: {t.blocked_by}" if t.status == "blocked" else
                        f"  review pending: {len(unreviewed(t, rows))} pairs" if t.status == "built" and not is_done(t, rows) else "")
                if waits == "approval":
                    note += f"  {approval_note(t, units)}"
                elif waits == "approved":
                    note += f"  approved by {t.approved_by or 'a person'}, not committed yet"
                print(f"{t.id:<28} {states[t.id]:<9} {t.title}  [{', '.join(t.owns) or 'owns nothing yet'}]{note}")
            print(f"{len(tasks)} tasks, {sum(1 for s in states.values() if s == 'done')} done")
        elif a.cmd == "plan":
            print(json.dumps(plan(max(1, a.max))))
        elif a.cmd == "start":
            t = start(a.id)
            print(f"building {t.id}: {t.title} (owns {', '.join(t.owns)})")
        elif a.cmd == "built":
            t, outside, run, smoke, covered = built(a.id, a.strict, a.no_tests, cache=not a.no_cache, affected=a.affected)
            reused = run.reused if run else ""
            if a.json:
                print(json.dumps({**as_json(t), "outside": outside, "gateReused": reused, "lines": task_lines(t),
                                  "covered": covered,
                                  "gateScope": run.scope if run else "", "gateNote": run.note if run else "",
                                  "smoke": smoke.as_json() if smoke else None}))
                return 0
            for c in covered:
                print(f"{c['path']}: added to review unit {c['unit']} as {c['include']} ({c['why']})")
            if run and run.note:
                print(run.note)
            if reused:
                print(f"the {'affected ' if run.scope == 'affected' else ''}gate passed on this code at {reused}; "
                      "not run again (`--no-cache` runs it)")
            if smoke:
                print(f"the smoke command passed (`{smoke.command}`, {smoke.seconds:g} s)")
            print(f"built {t.id}; the review loop reviews units {', '.join(t.units) or '(none changed)'} next")
            if outside:
                print(f"warning: changed files outside what it owns: {', '.join(outside[:20])}")
        elif a.cmd == "set":
            t = set_status(a.id, a.status, a.reason)
            print(f"{t.id} is {t.status}")
    except (TaskError, config.ConfigError) as e:
        print(str(e), file=sys.stderr)
        return 2
    return 0
