"""Tasks: the build steps of accepted proposals, one file each, and what can be built next.

    discipline tasks new "<title>" --proposal P --owns PATH ... [--depends-on ID ...] [--exclusive]
                         [--spec S ...] [--acceptance A ...] [--draft]
                                      create docs/tasks/<proposal>/<NN>-<slug>.md
    discipline tasks list [--proposal P] [--json]
                                      every task with its state (done is worked out from the review ledger)
    discipline tasks plan [--max N]   the tasks that can be built now, as JSON (one by default)
    discipline tasks start ID         mark a task building and snapshot the tree it starts from
    discipline tasks built ID [--strict] [--no-tests REASON] [--json] [--no-cache]
                                      mark a task built, after checking it: its acceptance tests exist
                                      and changed, code didn't change without a test (unless waived,
                                      with the reason), and the project's gate passes; records the
                                      units it changed, which the review loop then reviews; every gate
                                      run is timed and logged in .claude/review/runs.jsonl; a gate
                                      that passed with the same command on the same code (the
                                      records under docs/, .agents/, .claude/review/ and
                                      .claude/build/ left out) isn't run again, unless --no-cache
                                      (.claude/review/gate.jsonl, local)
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
    spec, acceptance, tracker
    started, base, built, built-tree, units, blocked-by: written by the commands (built-tree: the
                 working tree `tasks built` verified, so `build commit` knows which new files are the task's)

Done is not a status: a built task is done when every lens of every unit it changed has been reviewed
since it was built (`.claude/review/ledger.jsonl`). A dependency must be done, not only built, before
the tasks that depend on it start, so the review loop's fixes never land under work built on top. An open
review question in a task's units holds it back (it shows as waiting); assumptions don't: they are built
and listed in docs/assumptions/ for people to confirm or change (`discipline assumptions`).
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import subprocess
import sys
import time
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from . import frontmatter, review

DIR = review.ROOT / "docs" / "tasks"
PROPOSALS = review.ROOT / "docs" / "proposals"
NAME = re.compile(r"^(\d{2,})-[a-z0-9-]+\.md$")

STATUSES = ("draft", "ready", "building", "built", "blocked", "dropped")
SETTABLE = ("draft", "ready", "blocked", "dropped")
APPROVED = ("accepted", "building")  # proposal statuses whose tasks may be built
# Paths a task may change besides what it owns: the records every change updates.
RECORDS = ("docs/", ".agents/", ".claude/review/")

COMMENTS = {
    "status": " | ".join(STATUSES),
    "owns": "the paths this task changes; nobody else edits them meanwhile",
    "depends-on": "task ids (<proposal>/<NN>) that must be done first",
    "exclusive": "yes: runs alone (renames across the code, dependency upgrades)",
    "spec": "the docs/SPEC.md section(s)",
    "acceptance": "the tests or spec rules that show it works",
    "tracker": "the issue in the team's tracker, if any (e.g. LIN-412)",
    "from": "the answered assumption it builds (docs/assumptions/…#aN): the answer approves it",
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
    error: str = ""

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
    return Task(tid, path, _one(meta, "title"), _one(meta, "proposal"), _one(meta, "status"), lst("owns"),
                lst("depends-on"), _one(meta, "exclusive").lower() in ("yes", "true"), lst("spec"), lst("acceptance"),
                _one(meta, "tracker"), _one(meta, "started"), _one(meta, "base"), _one(meta, "built"), lst("units"),
                _one(meta, "blocked-by"), _one(meta, "from"), built_tree=_one(meta, "built-tree"))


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
        source: str = "", brief: str = "") -> Path:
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
    if source:
        meta["from"] = source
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
    return review_progress(stamp_ms(t.built), t.units, lenses_of, ledger_rows() if rows is None else rows)[0]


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


def state(t: Task, rows: list[dict] | None = None) -> str:
    """The status, with `built` split into `built` (review pending) and `done`."""
    return "done" if is_done(t, rows) else t.status


def _prefix(path: str) -> str:
    """A path as a prefix: the part before any glob character, directories without the trailing slash."""
    return re.split(r"[*?\[]", path, maxsplit=1)[0].rstrip("/")


def overlaps(a: list[str], b: list[str]) -> bool:
    for x in map(_prefix, a):
        for y in map(_prefix, b):
            if not x or not y or x == y or x.startswith(y + "/") or y.startswith(x + "/"):
                return True
    return False


def owned(path: str, owns: list[str]) -> bool:
    return any(_prefix(o) == "" or path == _prefix(o) or path.startswith(_prefix(o) + "/") for o in owns)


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


def other_branches() -> list[tuple[str, list[str]]]:
    """(branch, owned paths) of the other branches in flight, from their work files."""
    from . import work  # noqa: PLC0415
    here = work.current_branch()
    out = []
    for branch, _ref, header in work.in_flight():
        owns = [o.strip() for o in header.get("Owns", "").split(",") if o.strip() and o.strip() != "?"]
        if branch != here and owns:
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
        dep_done = done[d] if done is not None and d in done else is_done(dep)
        if not dep_done:
            return f"depends on {d} ({dep.status}{', review pending' if dep.status == 'built' else ''})"
    asked = {u: n for u, n in questions.items() if u in units_of(t.owns)}
    if asked:
        return "open review questions in " + ", ".join(f"{u} ({n})" for u, n in asked.items()) + " (`discipline review questions`)"
    return ""


def plan(max_tasks: int = 1, tasks: list[Task] | None = None) -> dict:
    tasks = all_tasks() if tasks is None else tasks
    by_id = {t.id: t for t in tasks}
    statuses = {}
    questions = question_units()
    building = [t for t in tasks if t.status == "building"]
    claimed: list[tuple[str, list[str]]] = [(t.id, t.owns) for t in building] + other_branches()
    alone = any(t.exclusive for t in building)
    reviewing = set(review.active_units())
    selected, waiting = [], []
    blocking = blocking_assumptions()
    rows = ledger_rows()  # once: the ledger only grows, and this runs at every session start
    pending = {t.id: unreviewed(t, rows) for t in tasks if t.status == "built"}
    done = {t.id: t.status == "built" and bool(t.built) and not pending.get(t.id) for t in tasks}
    for t in tasks:
        if t.status != "ready" or t.error:
            continue
        if t.proposal not in statuses:
            statuses[t.proposal] = proposal_status(t)
        reason = why_waiting(t, by_id, questions, approved(t, statuses[t.proposal]), blocking, done)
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
            elif len(selected) >= max_tasks:
                reason = "queued"
        if reason:
            waiting.append({"id": t.id, "title": t.title, "reason": reason})
            continue
        selected.append({"id": t.id, "title": t.title, "file": t.rel(), "proposal": t.proposal, "owns": t.owns,
                         "units": units_of(t.owns), "spec": t.spec, "acceptance": t.acceptance,
                         "dependsOn": t.depends_on, "exclusive": t.exclusive, "tracker": t.tracker})
        claimed.append((t.id, t.owns))
        alone = alone or t.exclusive
    from . import assumptions  # noqa: PLC0415
    return {
        "selected": selected,
        "waiting": waiting,
        "building": [{"id": t.id, "title": t.title, "owns": t.owns} for t in building],
        "reviewPending": [{"id": t.id, "pairs": pending[t.id]} for t in tasks if t.status == "built" and not done[t.id]],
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
    blocked = [f"{t.id} ({t.blocked_by})" for t in tasks if t.status == "blocked" and t.blocked_by]
    if blocked:
        warns.append(f"blocked tasks waiting for a person: {', '.join(blocked)}")
    groups: dict[str, list[Task]] = {}
    rows = ledger_rows()
    for t in tasks:
        if t.proposal and not t.error:
            groups.setdefault(t.proposal, []).append(t)
    for prop, group in groups.items():
        status = proposal_status(group[0])
        active = [t for t in group if t.status != "dropped"]
        if any(t.status in ("building", "built") for t in group) and status in ("proposal", "dropped"):
            warns.append(f"{prop} is `{status}` but tasks of it are being built")
        if active and all(is_done(t, rows) for t in active) and status in APPROVED:
            warns.append(f"{prop}: every task is done; set its status to `built`")
    return errs, warns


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


def start(tid: str) -> Task:
    t = find_valid(tid)
    if t.status != "ready":
        raise TaskError(f"{tid} is {t.status}, not ready")
    tasks = all_tasks()
    by_id = {x.id: x for x in tasks}
    reason = why_waiting(t, by_id, question_units(), approved(t, proposal_status(t)))
    others = [(x.id, x.owns) for x in tasks if x.status == "building"] + other_branches()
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
    write(t, status="building", started=now_stamp(), base=base, built="", **{"built-tree": ""}, units=[], **{"blocked-by": ""})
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


# Which files are tests, unless the project says (`testGlobs` in .claude/review/project.json).
DEFAULT_TEST_GLOBS = ["**/test_*", "**/*_test.*", "**/*.test.*", "**/*.spec.*", "**/tests/**",
                      "**/test/**", "**/__tests__/**", "**/spec/**", "**/specs/**"]


def project() -> dict:
    """The project's settings (.claude/review/project.json), {} when there is none; TaskError when it is
    hand-edited into something unreadable, which commands report rather than crash on."""
    try:
        out = review.load(review.PROJECT_FILE, {})
    except (OSError, ValueError) as e:
        raise TaskError(f"invalid .claude/review/project.json: {e}") from e
    if not isinstance(out, dict):
        raise TaskError("invalid .claude/review/project.json: not a JSON object")
    return out


def test_globs() -> list[str]:
    globs = project().get("testGlobs")
    return [g for g in globs if isinstance(g, str)] if isinstance(globs, list) and globs else DEFAULT_TEST_GLOBS


def gate_command() -> str:
    """The project's gate as a command (`gate` in .claude/review/project.json; backticks around it are
    dropped, as the template's prose sometimes has them)."""
    return str(project().get("gate") or "").strip().strip("`").strip()


GATE_SCOPES = ("full", "affected")
GATE_STEPS = ("verify", "commit")


def gate_row(started: int, seconds: float, passed: bool, scope: str = "full", tree: str = "",
             for_tasks: list[str] | tuple[str, ...] = (), step: str = "") -> dict:
    """One gate run, as the runs log keeps it: {kind: "gate", started (ms), seconds (one decimal), passed,
    scope (full | affected), tree (the working tree it ran on, "" when unknown), tasks (what it verified
    or committed: one task when verifying, the batch when committing), step (verify | commit | "")}."""
    if scope not in GATE_SCOPES:
        raise ValueError(f"scope must be one of {', '.join(GATE_SCOPES)}, not {scope!r}")
    if step and step not in GATE_STEPS:
        raise ValueError(f"step must be one of {', '.join(GATE_STEPS)}, not {step!r}")
    return {"kind": review.GATE_KIND, "started": int(started), "seconds": round(max(0.0, float(seconds)), 1),
            "passed": bool(passed), "scope": scope, "tree": tree or "", "tasks": list(for_tasks), "step": step}


def record_gate(row: dict) -> None:
    """Append a gate run to the runs log, as its own line: the log stays append-only, and two branches'
    lines merge with git's union driver. Writing it never decides the gate: a log that can't be written
    loses the timing, not the result."""
    try:
        review.append_jsonl(review.RUNS, [row])
    except OSError:
        pass


# What the gate cache leaves out of the tree it keys a pass by: the records people and the loops write
# between a task's verification and its commit (task files, review state, handover files, the build's
# scratch files). A change only there is not a change to the code the gate judged.
# RECORDS plus the build's scratch folder (worktrees, prompts), so a record added to RECORDS counts here too.
CODE_RECORDS = RECORDS + (".claude/build/",)


def code_tree(tree: str) -> str:
    """The code in a snapshot (`review.snapshot_tree`) as one hash: every entry outside `CODE_RECORDS`
    (mode, object and path, so a renamed or re-moded file counts too). "" when git can't read it."""
    if not tree:
        return ""
    r = subprocess.run(["git", "ls-tree", "-r", "-z", "--full-tree", tree], cwd=review.ROOT, capture_output=True)
    if r.returncode != 0:
        return ""
    h = hashlib.sha256()
    for entry in r.stdout.split(b"\0"):
        path = entry.split(b"\t", 1)[1].decode("utf-8", "surrogateescape") if b"\t" in entry else ""
        if path and not path.startswith(CODE_RECORDS):
            h.update(entry + b"\0")
    return h.hexdigest()


# The local gate cache (`review.GATE_CACHE`), relative to the root: a repository set up before it existed
# may not ignore it yet; it is never a task's change, nor part of a commit.
GATE_CACHE_FILE = review.GATE_CACHE.relative_to(review.ROOT).as_posix()


def gate_cache_tracked() -> bool:
    """Whether git tracks the gate cache (committed in a repository that didn't ignore it yet). Its rows
    then came from other machines, whose passes say nothing about this one's environment: the cache is
    treated as absent, neither read nor written (`run_gate`)."""
    r = subprocess.run(["git", "ls-files", "--error-unmatch", "--", GATE_CACHE_FILE], cwd=review.ROOT,
                       capture_output=True)
    return r.returncode == 0


def gate_passed_at(command: str, code: str) -> str:
    """When `command` last passed on the code `code` (`code_tree`), from the local gate cache; "" when it
    never did, or the cache is missing or unreadable (lines that aren't rows are skipped): a run then."""
    if not command or not code:
        return ""
    try:
        lines = review.GATE_CACHE.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return ""
    at = ""
    for line in lines:
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and row.get("tree") == code and row.get("command") == command:
            at = max(at, str(row.get("at") or "?"))
    return at


def record_pass(command: str, code: str) -> None:
    """Remember that `command` passed on `code`. Only passes are kept; a cache that can't be written
    loses time, never decides the gate. A line left unfinished (a crash mid-write) gets its own line,
    so the new row stays readable."""
    if not command or not code:
        return
    row = {"tree": code, "command": command, "at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")}
    try:
        path = review.GATE_CACHE
        path.parent.mkdir(parents=True, exist_ok=True)
        lead = ""
        if path.exists() and path.stat().st_size:
            with path.open("rb") as fh:
                fh.seek(-1, 2)
                lead = "" if fh.read(1) == b"\n" else "\n"
        with path.open("a", encoding="utf-8") as fh:
            fh.write(lead + json.dumps(row, sort_keys=True) + "\n")
    except OSError:
        pass


def run_gate(scope: str = "full", for_tasks: list[str] | tuple[str, ...] = (), step: str = "",
             tree: str = "", cache: bool = True) -> tuple[bool, str, str]:
    """Run the gate in the repository: (passed, the last lines of its output, when it passed before).
    Each run is timed and logged in the runs log (`gate_row`); `tree` is the working tree it runs on,
    snapshotted here before the run when the caller hasn't (what the gate itself writes is not what it
    judged). With `cache`, a gate that already passed with the same command on the same code
    (`code_tree`: the records left out) isn't run again: (True, "the gate passed on this code at <at>",
    <at>), and nothing is logged, as nothing ran. Every pass is remembered in the local gate cache."""
    command = gate_command()
    if not command or command.startswith("<"):
        raise TaskError("no gate command: set `gate` in .claude/review/project.json to the command that runs it")
    if not tree:
        try:
            tree = review.snapshot_tree()
        except (OSError, subprocess.CalledProcessError):
            tree = ""
    code = code_tree(tree) if not gate_cache_tracked() else ""  # a committed cache isn't this machine's
    if cache and (at := gate_passed_at(command, code)):
        return True, f"the gate passed on this code at {at}", at
    started, clock = review.now_ms(), time.monotonic()
    r = subprocess.run(command, shell=True, cwd=review.ROOT, capture_output=True, text=True)
    record_gate(gate_row(started, time.monotonic() - clock, r.returncode == 0, scope, tree, for_tasks, step))
    if r.returncode == 0:
        record_pass(command, code)
    tail = "\n".join((r.stdout + r.stderr).strip().splitlines()[-25:])
    return r.returncode == 0, tail, ""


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


def check_built(t: Task, changed: list[str], strict: bool, no_tests: str, base: str = "") -> list[str]:
    """Why the task can't be marked built yet ([] when it can, before the gate)."""
    problems = []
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
        outside = not_allowed(t, base, changed, t.owns)
        if outside:
            problems.append(f"changed files outside what it owns: {', '.join(outside[:10])}")
    return problems


# What a build may change besides the paths it owns: the records it updates (docs/), and the branch work
# files people's sessions keep current while it runs. Everything else under .agents/ (the handover files
# every session reads) and under .claude/review/ (the review loop's state) is outside any task.
BUILD_RECORDS = ("docs/", ".agents/work/")
# What `discipline build commit` stages besides the tasks' paths and the new files their verification saw
# (`built-tree`): new files under these records. Narrower than RECORDS and BUILD_RECORDS on docs/: a new
# file elsewhere under docs/ that no task's verification saw is someone else's (a person's notes, another
# tool's templates) and stays out of the task's commit.
COMMIT_RECORDS = ("docs/tasks/", "docs/assumptions/", "docs/decisions/", "docs/proposals/", "docs/DECISIONS.md",
                  "docs/SPEC.md", ".claude/review/", ".agents/")
# Review state other runs append to: the history freely; the ledger and the diff bases only for units
# the task doesn't touch (a row for one of its own units would decide its own review).
REVIEW_APPENDED = {".claude/review/history.jsonl": None, ".claude/review/ledger.jsonl": "unit",
                   ".claude/review/trees.jsonl": "unit", ".claude/review/runs.jsonl": None}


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


def not_allowed(t: Task, base: str, changed: list[str], may_own: list[str]) -> list[str]:
    """The files changed since `base` that a build of `t` may not change: outside `may_own` and the
    records a build updates (`BUILD_RECORDS`); under .claude/review/, anything but the history and
    the ledger and tree rows of units the task doesn't touch."""
    units = {u for f in changed if (u := review.unit_of(f))} | set(units_of(t.owns))
    out = []
    for f in changed:
        if owned(f, may_own) or f.startswith(BUILD_RECORDS) or f == GATE_CACHE_FILE:
            continue
        if f.startswith(".claude/review/") and _review_rows_allowed(f, base, units):
            continue
        out.append(f)
    return out


def built(tid: str, strict: bool = False, no_tests: str = "", gate: bool = True,
          cache: bool = True) -> tuple[Task, list[str], str]:
    """Mark a task built, once it is verified: its acceptance tests exist and changed, code didn't
    change without a test (unless `no_tests` gives the reason), with `strict` nothing changed outside
    what it owns (`not_allowed`: docs/ and the branch work files aside, and no review state for its own
    units), and the project's gate passes (not run again when it already passed on this code, unless
    `cache` is off: `run_gate`). Returns the task, the files it changed outside what it owns (the
    records under docs/, .agents/ and .claude/review/ aside) and when the gate passed before ("" when it
    ran). On a failed check the task stays building; TaskError says why."""
    t = find_valid(tid)
    if t.status != "building":
        raise TaskError(f"{tid} is {t.status}, not building (`discipline tasks start` it first)")
    now, reused = "", ""
    if t.base and review.tree_exists(t.base):
        now = review.snapshot_tree()
        changed = changed_since(t.base, now)
        units = sorted({u for f in changed if (u := review.unit_of(f))})
        outside = [f for f in changed if not owned(f, t.owns) and not f.startswith(RECORDS)]
    else:
        changed, units, outside = [], units_of(t.owns), []
    problems = check_built(t, changed, strict, no_tests, t.base if changed else "")
    if problems:
        raise TaskError(f"{tid} isn't built yet:\n- " + "\n- ".join(problems))
    if gate:
        passed, tail, reused = run_gate("full", [t.id], "verify", now, cache)
        if not passed:
            raise TaskError(f"{tid} isn't built yet: the gate (`{gate_command()}`) fails:\n{tail}")
    fields = {"status": "built", "built": now_stamp(), "built-tree": now, "units": units}
    if now:
        review.pin_trees({now})
    if no_tests.strip():
        fields["tests-waived"] = no_tests.strip()
    write(t, **fields)
    return find(tid), outside, reused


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
    return {"id": t.id, "title": t.title, "file": t.rel(), "proposal": t.proposal, "status": t.status, "state": state(t, rows),
            "owns": t.owns, "dependsOn": t.depends_on, "exclusive": t.exclusive, "spec": t.spec,
            "acceptance": t.acceptance, "tracker": t.tracker, "started": t.started, "built": t.built,
            "units": t.units, "blockedBy": t.blocked_by, "reviewPending": unreviewed(t, rows) if t.status == "built" else []}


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
    n.add_argument("--spec", nargs="+", default=[])
    n.add_argument("--acceptance", nargs="+", default=[])
    n.add_argument("--draft", action="store_true", help="not ready to build yet")
    ls = sub.add_parser("list")
    ls.add_argument("--proposal")
    ls.add_argument("--json", action="store_true")
    pl = sub.add_parser("plan")
    pl.add_argument("--max", type=int, default=1, help="how many tasks to start at once (default 1)")
    sub.add_parser("start").add_argument("id")
    bt = sub.add_parser("built")
    bt.add_argument("id")
    bt.add_argument("--strict", action="store_true", help="refuse files changed outside what the task owns")
    bt.add_argument("--no-tests", default="", metavar="REASON", help="code changed without a test, and why that is right")
    bt.add_argument("--json", action="store_true", help="print the built task as JSON (one line), with the units it changed")
    bt.add_argument("--no-cache", action="store_true", help="run the gate even when it already passed on this code")
    st = sub.add_parser("set")
    st.add_argument("id")
    st.add_argument("status", choices=SETTABLE)
    st.add_argument("--reason", default="")
    a = p.parse_args(argv)
    try:
        if a.cmd == "new":
            path = new(a.title, a.proposal, a.owns, a.depends_on, a.exclusive, a.spec, a.acceptance, a.draft)
            print(path.relative_to(review.ROOT))
        elif a.cmd == "list":
            tasks = [t for t in all_tasks() if not a.proposal or Path(t.proposal).stem == Path(a.proposal).stem]
            if a.json:
                rows = ledger_rows()
                print(json.dumps([as_json(t, rows) for t in tasks], indent=1))
                return 0
            rows = ledger_rows()
            for t in tasks:
                note = (f"  blocked: {t.blocked_by}" if t.status == "blocked" else
                        f"  review pending: {len(unreviewed(t, rows))} pairs" if t.status == "built" and not is_done(t, rows) else "")
                print(f"{t.id:<28} {state(t, rows):<9} {t.title}  [{', '.join(t.owns) or 'owns nothing yet'}]{note}")
            print(f"{len(tasks)} tasks, {sum(1 for t in tasks if is_done(t, rows))} done")
        elif a.cmd == "plan":
            print(json.dumps(plan(max(1, a.max))))
        elif a.cmd == "start":
            t = start(a.id)
            print(f"building {t.id}: {t.title} (owns {', '.join(t.owns)})")
        elif a.cmd == "built":
            t, outside, reused = built(a.id, a.strict, a.no_tests, cache=not a.no_cache)
            if a.json:
                print(json.dumps({**as_json(t), "outside": outside, "gateReused": reused}))
                return 0
            if reused:
                print(f"the gate passed on this code at {reused}; not run again (`--no-cache` runs it)")
            print(f"built {t.id}; the review loop reviews units {', '.join(t.units) or '(none changed)'} next")
            if outside:
                print(f"warning: changed files outside what it owns: {', '.join(outside[:20])}")
        elif a.cmd == "set":
            t = set_status(a.id, a.status, a.reason)
            print(f"{t.id} is {t.status}")
    except TaskError as e:
        print(str(e), file=sys.stderr)
        return 2
    return 0
