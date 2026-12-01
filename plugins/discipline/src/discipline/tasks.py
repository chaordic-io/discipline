"""Tasks: the build steps of accepted proposals, one file each, and what can be built next.

    discipline tasks new "<title>" --proposal P --owns PATH ... [--depends-on ID ...] [--exclusive]
                         [--spec S ...] [--acceptance A ...] [--draft]
                                      create docs/tasks/<proposal>/<NN>-<slug>.md
    discipline tasks list [--proposal P] [--json]
                                      every task with its state (done is worked out from the review ledger)
    discipline tasks plan [--max N]   the tasks that can be built now, as JSON (one by default)
    discipline tasks start ID         mark a task building and snapshot the tree it starts from
    discipline tasks built ID         mark a task built: the gate passed; records the units it changed,
                                      which the review loop then reviews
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
    started, base, built, units, blocked-by: written by the commands

Done is not a status: a built task is done when every lens of every unit it changed has been reviewed
since it was built (`.claude/review/ledger.jsonl`). A dependency must be done, not only built, before
the tasks that depend on it start, so the review loop's fixes never land under work built on top. An open
review question in a task's units holds it back (it shows as waiting); assumptions don't: they are built
and listed in docs/assumptions/ for people to confirm or change (`discipline assumptions`).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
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
                _one(meta, "blocked-by"), _one(meta, "from"))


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

def _ms(stamp: str) -> int:
    try:
        return int(dt.datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp() * 1000)
    except ValueError:
        return 0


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
    since = _ms(t.built)
    units = {u["id"]: u for u in review.UNITS["units"]}
    seen: dict[tuple[str, str], bool] = {}
    for r in ledger_rows() if rows is None else rows:
        if r.get("at", 0) < since or r.get("unit") not in t.units:
            continue
        key = (r["unit"], r["lens"])
        if r.get("requeue"):
            seen[key] = False
        elif not r.get("baseline"):
            seen[key] = True
    return [f"{uid}:{lens}" for uid in t.units if uid in units for lens in units[uid]["lenses"] if not seen.get((uid, lens))]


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
    if reason:
        raise TaskError(f"{tid} can't start: {reason}")
    base = review.snapshot_tree()
    review.pin_trees({base})
    write(t, status="building", started=now_stamp(), base=base, built="", units=[], **{"blocked-by": ""})
    # The proposal is being built now: change only its status line, keeping its comments.
    prop = review.ROOT / t.proposal
    text = prop.read_text(encoding="utf-8")
    end = text.find("\n---", 3)
    if text.startswith("---") and end > 0:
        head = re.sub(r"^status:([ \t]+)(?:accepted|built)\b", r"status:\1building", text[:end], count=1, flags=re.M)
        prop.write_text(head + text[end:], encoding="utf-8")
    return find(tid)


def changed_since(base: str) -> list[str]:
    now = review.snapshot_tree()
    out = review._git("diff", "--name-only", "-z", "--no-renames", base, now).decode()
    return sorted(p for p in out.split("\0") if p)


def built(tid: str) -> tuple[Task, list[str]]:
    """Mark a task built. Returns the task and the files it changed outside what it owns (the
    records under docs/, .agents/ and .claude/review/ aside)."""
    t = find_valid(tid)
    if t.status != "building":
        raise TaskError(f"{tid} is {t.status}, not building (`discipline tasks start` it first)")
    if t.base and review.tree_exists(t.base):
        changed = changed_since(t.base)
        units = sorted({u for f in changed if (u := review.unit_of(f))})
        outside = [f for f in changed if not owned(f, t.owns) and not f.startswith(RECORDS)]
    else:
        units, outside = units_of(t.owns), []
    write(t, status="built", built=now_stamp(), units=units)
    return find(tid), outside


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
    sub.add_parser("built").add_argument("id")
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
            t, outside = built(a.id)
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
