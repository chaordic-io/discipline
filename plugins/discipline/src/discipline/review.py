#!/usr/bin/env python3
"""Bookkeeping for the incremental review loop: `discipline review <command>`.

State lives in .discipline/review/ (in a repository set up before 0.9, the older place `paths` names,
read there through 0.9.x). The first four are committed and append-only (one JSON object per
line, merged with git's union driver, so branches combine their reviews without conflicts):
  ledger.jsonl   {unit, lens, hash, at}: the (unit, lens) pair was reviewed at that content
                 ({unit, lens, requeue, at}: reviews of the pair before that row no longer count)
  history.jsonl  one line per finding outcome (fixed, rejected, open, question, assumed, answered), with "at",
                 its `type` (defect | question) and its `kind` (a kebab-case slug the reviewer chose, such
                 as missing-test; rows without one read as `unknown`)
  trees.jsonl    {unit, tree, at}: the tree a fully current unit was marked at (the next diff base)
  runs.jsonl     one line per loop run: {run, loop (review | build), started, finished, agents, units or
                 tasks, repairs, flakes}; written by `record` here and by `discipline build record`;
                 and one line per gate run: {kind: "gate", started, seconds, passed, scope (full |
                 affected), tree, tasks, step (verify | commit)}, written by `discipline tasks built`
                 and `discipline build commit` (`runs()` reads the loop runs, `gates()` the gate runs);
                 and one line per agent step of a loop run: {kind: "step", run, role, label, model,
                 promptHash, inputs, result, started, seconds, tokens, cost, billing}, written with its
                 run by `record` and `discipline build record` (`steps()` reads them)
  run.json       per-run snapshot taken by `plan` (unit hashes + git tree) for `diff`/`mark`, with the
                 selected units and the project's settings the agents' prompts are built from
                 (`discipline prompt`); ignored

Commands (all print to stdout; `show`, `diff`, `status` are read-only):
  plan [--max-units N] [--unit ID ...] [--lens L ...] [--stop-at P] [--stop-at-5h P]
                       pick stale (unit, lens) pairs, snapshot the tree, print JSON (`run`: when
                       the run was planned, which names it in the agents' input files)
  show UNIT            files of a unit + previously reported findings in it (every open and
                       rejected one; only the most recent fixed ones)
  context UNIT [--json]
                       why the unit changed since its last review: the tasks built into it (brief,
                       acceptance, proposal, the assumptions their builders listed), the commits that
                       changed files no such task covers (message, the tasks and proposals their
                       trailers name), uncommitted changes; for a never-reviewed unit, the proposals
                       whose tasks own its paths. At most 10 tasks and 10 commits, briefs cut at 60
                       lines; prints nothing when nothing is known. `plan` adds it to each selected
                       unit as `why`
  touched [--unit U ...]
                       files changed since the `plan` snapshot (JSON list), optionally limited
                       to units: proves that read-only reviewers wrote nothing
  diff [--unit U] [--since TREE]
                       unified diff since the `plan` snapshot (or TREE), optionally limited to a unit
  record FILE.json     append finding outcomes [{unit,lens,file,line,title,status,reason,type,kind}],
                       or {"outcomes": [...], "run": {agents, repairs, flakes, units, steps}}; also
                       appends the run planned by `plan` to runs.jsonl (once per run), with a line per
                       step in `steps` (`step_row`; their inputs get the run's tree)
  baseline --reason R [--unit ID ...]
                       accept the current content of every pair not yet current, without
                       reviewing it (adopting discipline on existing code: from now on only
                       changes are reviewed, as diffs); shown as `baseline`, never as `ok`
  mark UNIT:LENS ...   mark pairs reviewed at the current content; also advance
                       pairs that were current at `plan` time (their only changes since
                       are the fixer's, which the delta review covered)
  requeue --lens L ... --reason R [--unit ID ...]
                       make those (unit, lens) pairs due again, in full, although their code did not
                       change (e.g. after the lens's checklist changed); earlier reviews stay in history
  checklist LENS [--unit U]
                       print a lens's checklist (the plugin's, or the project's own for a custom
                       lens in the profile's customLenses), for reviewers; then the project's overlay
                       (.agents/overlays/LENS.md), if any, under "## This project". With --unit, the
                       project's checklist and overlay as the checks of U's change have them
  specifics [--unit U ...]
                       print .agents/review-context.md (this project's specifics per lens), as the
                       checks of each unit's change have it
  evidence [--since D] a Markdown report: coverage per unit and lens with dates, and every finding with
                       its scenario, fix, verifier's reasoning and the snapshot it was reviewed at
  status               coverage matrix (units x lenses): ok / baseline / stale / never; also open questions
                       and handover files over budget (`discipline handover`)
  questions            open questions for the user (numbered): behaviour the spec, decisions and
                       proposals don't settle; the fixer never acts on them
  answer N --reason R  close question N after the user answered it (record the answer in
                       docs/SPEC.md and docs/decisions/ first; R says where)
  open                 findings whose latest outcome is `open`; `plan` carries those with a
                       scenario into the next run (confirmed ones go straight to the fixer,
                       the rest are verified again first)
  cover [FILE ...] [--unit ID] [--dry-run] [--json]
                       add files under the roots that no unit covers (default: every one) to a unit,
                       appending each path to the unit's `include` in units.yaml (or units.json) in
                       place: the unit covering most files in the file's folder, else in the nearest
                       parent folder with any, up to its `roots` entry; `<folder>/**` once for a new
                       folder. One line per file (path, unit, why). Exit 1 when a file is left without a
                       unit (a tie, or nothing covered up to the root), naming the command to run with
                       --unit; exit 2, nothing written, for a file already covered, outside the roots
                       or left out by globalExclude, or an unknown --unit
  quota [--stop-at P] [--stop-at-5h P]
                       weekly/5-hour usage % from the Claude Code status line; ok=false at a
                       limit that is given (no limit by default)

The checks come from before the change (docs/SPEC.md §6.3): a unit's change is reviewed under the
checks of its base (an unfinished task's base, else the tree the unit was last reviewed at, else HEAD):
its lenses and lens context from units.yaml (or the older units.json) there, project checklists,
overlays and the review context from there; `plan` saves them per unit in run.json, and `mark`, `diff`, `touched`, `checklist --unit` and
`specifics --unit` use the same. `plan` adds each unit's `checksBase` and the checks its change edits
(`checksEdited`).

Lens context: a unit may list, per lens, files outside the unit whose changes make that lens stale
for the unit ("context": {"contracts": ["api/openapi.yaml"]}). The (unit, lens) hash then covers the
unit's files plus those, so editing a contract re-queues the contract review of every unit that
implements or consumes it, and nothing else.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import time
from functools import lru_cache
from pathlib import Path

from . import config, paths, worktrees


def find_root() -> Path:
    """The project the scripts act on: the git repository around the current directory (so the scripts
    can live outside it, e.g. in a plugin), else CLAUDE_PROJECT_DIR, else the current directory."""
    try:
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=True).stdout.strip()
        if top:
            return Path(top).resolve()
    except (OSError, subprocess.CalledProcessError):
        pass
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path.cwd()).resolve()


ROOT = find_root()
STATE = paths.get("review", ROOT)  # the review records, in the place in use (`paths`)
# This project's review units (`config.load("units")`) are read on
# first use, not at import, so a broken file is reported by the command that needs it (a ConfigError),
# never as an import traceback. `review.UNITS` (module attribute) and `units_config()` give them.
# Outside a set-up project (no units file yet) the scripts work with nothing configured.
NO_UNITS = {"lenses": {}, "globalExclude": [], "roots": [], "units": []}
_UNITS: list[dict] = []  # the units, once read: one per process, as the import-time read was


def units_config() -> dict:
    """The project's review units (`config.load("units")`), read once per process; NO_UNITS without a
    units file. ConfigError when it is unreadable or breaks its schema. Units set as `review.UNITS` (a
    caller's own, as the tests do) are used instead."""
    given = globals().get("UNITS")
    if given is not None:
        return given
    if not _UNITS:
        _UNITS.append(config.load("units", ROOT, default=None) or {k: (list(v) if isinstance(v, list) else dict(v))
                                                                   for k, v in NO_UNITS.items()})
    return _UNITS[0]


def __getattr__(name: str):
    """`review.UNITS`: the units, read on first use (`units_config`)."""
    if name == "UNITS":
        return units_config()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


# Append-only, one JSON object per line, so git's union merge combines branches without conflicts
# (`discipline init` sets merge=union for them in .gitattributes):
LEDGER = STATE / "ledger.jsonl"    # {"unit", "lens", "hash", "at"}: the pair was reviewed at that content
HISTORY = STATE / "history.jsonl"
RUN = STATE / "run.json"
INDEX = STATE / "snapshot.index"
TREES = STATE / "trees.jsonl"    # {"unit", "tree", "at"}: the tree a fully current unit was marked at
RUNS = STATE / "runs.jsonl"      # one line per loop run (review or build), and one per gate run (`kind: gate`)
GATE_KIND = "gate"               # the `kind` of a runs.jsonl line that records a gate run, not a loop run
STEP_KIND = "step"               # the `kind` of a runs.jsonl line that records one agent step of a loop run
# The gate cache before dag-runner §3.6 ({tree, command, at} per passing gate run): read when the cache in
# git's common directory (`gate.cache_file`) is missing, for one release, and never written.
LEGACY_GATE_CACHE = STATE / "gate.jsonl"


@lru_cache(maxsize=None)
def _rx(pattern: str) -> re.Pattern[str]:
    out, i = "", 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
        elif pattern.startswith("**", i):
            out, i = out + ".*", i + 2
        elif pattern[i] == "*":
            out, i = out + "[^/]*", i + 1
        elif pattern[i] == "?":
            out, i = out + "[^/]", i + 1
        else:
            out, i = out + re.escape(pattern[i]), i + 1
    return re.compile(out + r"\Z")


def matches(path: str, patterns: list[str]) -> bool:
    return any(_rx(p).match(path) for p in patterns)


def repo_files() -> list[str]:
    """Tracked + untracked, non-ignored files (git respects .gitignore)."""
    out = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT, check=True, capture_output=True,
    ).stdout.decode()
    files = sorted({f for f in out.split("\0") if f and (ROOT / f).is_file()})
    return [f for f in files if not matches(f, units_config()["globalExclude"])]


def unit_files(unit: dict, files: list[str]) -> list[str]:
    return [f for f in files if matches(f, unit["include"]) and not matches(f, unit.get("exclude", []))]


def unit_of(path: str) -> str | None:
    """The unit whose patterns cover path (whether or not the file still exists); None for a path
    `globalExclude` leaves out, as the review's file lists and hashes do (`repo_files`, `tree_entries`):
    a change there is no change in any unit, so nothing waits for its review."""
    path = path.split(":")[0].removeprefix("./")
    if matches(path, units_config().get("globalExclude") or []):
        return None
    return next((u["id"] for u in units_config()["units"]
                 if matches(path, u["include"]) and not matches(path, u.get("exclude", []))), None)


def units_touched(paths) -> list[str]:
    """The units a change to `paths` makes stale, in units.yaml order: every unit whose patterns cover a
    path (not only the first, as `unit_of`), and every unit with a lens whose context names one (a
    contract the unit is reviewed against). A path `globalExclude` leaves out touches none. The one rule
    for the units a task, a repair or a commit's `Verified:` line waits for, matching the review's
    hashes (`lens_hashes`), so nothing waits for a review the review loop won't run, and no review it
    would run is skipped."""
    paths = [p.split(":")[0].removeprefix("./") for p in paths]
    paths = [p for p in paths if p and not matches(p, units_config().get("globalExclude") or [])]
    out = []
    for u in units_config()["units"]:
        own = any(matches(p, u["include"]) and not matches(p, u.get("exclude", [])) for p in paths)
        ctx = [pat for lens in u.get("lenses") or [] for pat in lens_context(u, lens)]
        if own or (ctx and any(matches(p, ctx) for p in paths)):
            out.append(u["id"])
    return out


def _hash(items) -> str:
    """The unit content hash over (path, bytes) pairs in path order: one definition for the
    working tree and for git trees, so a recovered base matches the ledger exactly."""
    h = hashlib.sha256()
    for p, data in items:
        h.update(p.encode() + b"\0" + data + b"\0")
    return h.hexdigest()[:16]


def unit_hash(paths: list[str]) -> str:
    return _hash((p, (ROOT / p).read_bytes()) for p in paths)


def lens_context(unit: dict, lens: str) -> list[str]:
    """Patterns of files outside the unit that this lens also depends on (see the module docstring)."""
    return (unit.get("context") or {}).get(lens, [])


def lens_hashes(unit: dict, files: list[str]) -> dict[str, str]:
    """{lens: hash} of one unit. A lens without context gets the unit's own content hash, so ledgers
    written before lens context existed stay valid."""
    own = unit_files(unit, files)
    base = unit_hash(own)
    out = {}
    for lens in unit["lenses"]:
        ctx = lens_context(unit, lens)
        out[lens] = unit_hash(sorted(set(own) | {f for f in files if matches(f, ctx)})) if ctx else base
    return out


def all_hashes(files: list[str], units: list[dict] | None = None) -> dict[str, dict[str, str]]:
    """{unit: {lens: hash}} of `units` (default: units.yaml's, as they are now; the review uses
    `review_units`, whose lenses and context come from before the change)."""
    return {u["id"]: lens_hashes(u, files) for u in (units_config()["units"] if units is None else units)}


def load(path: Path, default):
    return json.loads(path.read_text()) if path.exists() else default


def save(path: Path, data) -> None:
    STATE.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n")


def now_ms() -> int:
    return int(time.time() * 1000)


def next_at(path: Path) -> int:
    """A stamp after every row already in the file: the wall clock, unless rows from this run (or a
    faster machine's clock) are already later."""
    rows = read_jsonl(path)
    return max(now_ms(), (rows[-1].get("at", 0) + 1) if rows else 0)


def read_jsonl(path: Path, tolerant: bool = False) -> list[dict]:
    """Rows of an append-only file, oldest first by their "at" stamp (the file order after a union
    merge of two branches is not the time order). `tolerant`: a line that isn't a JSON object (a torn
    write) is skipped instead of an error."""
    if not path.exists():
        return []
    rows = []
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            if tolerant:
                continue
            raise
        if tolerant and not isinstance(row, dict):
            continue
        rows.append(row)
    return sorted(rows, key=lambda r: r.get("at", 0))


def append_jsonl(path: Path, rows: list[dict]) -> None:
    if not rows:
        return
    STATE.mkdir(parents=True, exist_ok=True)
    with path.open("a") as fh:
        for r in rows:
            fh.write(json.dumps(r, sort_keys=True) + "\n")


def reviewed() -> dict[str, dict[str, list[str]]]:
    """{unit: {lens: [content hashes the pair was reviewed at, oldest first]}}. A pair is current when
    the unit's current hash for that lens is among them, on whichever branch the review happened."""
    out: dict[str, dict[str, list[str]]] = {}
    for r in read_jsonl(LEDGER):
        seen = out.setdefault(r["unit"], {}).setdefault(r["lens"], [])
        if r.get("requeue"):
            seen.clear()  # reviewed before, but due again in full: the pair stays known (stale, not never)
        elif r["hash"] not in seen:
            seen.append(r["hash"])
    return out


def baselined() -> set[tuple[str, str, str]]:
    """(unit, lens, hash) accepted by `baseline` and never actually reviewed at that content."""
    base, real = set(), set()
    for r in read_jsonl(LEDGER):
        if not r.get("requeue"):
            (base if r.get("baseline") else real).add((r["unit"], r["lens"], r["hash"]))
    return base - real


def pair_state(uid: str, lens: str, now: str, ledger: dict, base: set) -> str:
    seen = ledger.get(uid, {}).get(lens, [])
    if now not in seen:
        return "stale" if lens in ledger.get(uid, {}) else "never"
    return "baseline" if (uid, lens, now) in base else "ok"


def latest_trees() -> dict[str, str]:
    """{unit: the most recent tree the unit was fully reviewed at}."""
    return {r["unit"]: r["tree"] for r in read_jsonl(TREES)}


def snapshot_tree() -> str:
    """Record the working tree as a git tree object (no commit, no ref, private index)."""
    env = {**os.environ, "GIT_INDEX_FILE": str(INDEX)}
    # The records' folder may not be there yet: on the 0.9 layout nothing else keeps .discipline/review/ in a
    # fresh worktree before its first record (the pre-0.9 records' folder held the configs), and git can't
    # make the index's lock file in a folder that doesn't exist.
    INDEX.parent.mkdir(parents=True, exist_ok=True)
    try:  # the index's own side files, such as the `.lock` git holds while adding (the ignore line names
        # only the index, and naming an ignored path in a pathspec is an error): a snapshot that holds the
        # lock checks it out into worktrees made from it, and every later snapshot there fails
        side = INDEX.resolve().relative_to(ROOT.resolve()).as_posix() + ".*"
    except ValueError:
        side = None  # the index is outside the working tree
    subprocess.run(["git", "add", "-A", "--", ".", *([f":(exclude,glob){side}"] if side else [])],
                   cwd=ROOT, env=env, check=True, capture_output=True)
    if side:  # and drop one an earlier snapshot recorded
        subprocess.run(["git", "rm", "-q", "--cached", "--ignore-unmatch", "--", f":(glob){side}"], cwd=ROOT,
                       env=env, check=True, capture_output=True)
    return subprocess.run(["git", "write-tree"], cwd=ROOT, env=env, check=True, capture_output=True, text=True).stdout.strip()


def uncovered(files: list[str]) -> list[str]:
    roots = [r + "**" if r.endswith("/") else r for r in units_config()["roots"]]
    covered = set()
    for u in units_config()["units"]:
        covered.update(unit_files(u, files))
    return [f for f in files if matches(f, roots) and f not in covered]


# ---------------------------------------------------------------- covering new files (`review cover`)

# docs/proposals/tasks-cover-their-files.md §3.1-§3.3: a file under the roots that no unit covers goes to
# the unit that covers most of the files in its folder, the nearest folder up to its `roots` entry that has
# any; a tie, or nothing covered up to the root, is left for a person (or `--unit`). The path is appended
# to that unit's `include` in place (`config.append_in_place`).

def root_folder(path: str) -> str | None:
    """The folder of the deepest `roots` entry that holds `path` ("" for the repository's top), None when
    no entry does: `src/` and `src/**` are `src`, a file entry such as `README.md` is its own folder."""
    found = None
    for r in units_config()["roots"]:
        if not matches(path, [r + "**" if r.endswith("/") else r]):
            continue
        literal = re.split(r"[*?]", r, maxsplit=1)[0]
        folder = literal[:-1] if literal.endswith("/") else os.path.dirname(literal)
        if found is None or len(folder) > len(found):
            found = folder
    return found


def _folder_words(folder: str) -> str:
    return f"{folder}/" if folder else "the top folder"


def covered_by_folder(files: list[str]) -> dict[str, dict[str, int]]:
    """{folder: {unit: how many of the folder's own files (not its subfolders') the unit covers}} over
    `files`, each counted under the unit `unit_of` gives it; uncovered files aren't counted."""
    out: dict[str, dict[str, int]] = {}
    for f in files:
        uid = unit_of(f)
        if uid is not None:
            counts = out.setdefault(os.path.dirname(f), {})
            counts[uid] = counts.get(uid, 0) + 1
    return out


def choose_unit(path: str, by_folder: dict[str, dict[str, int]] | None = None) -> dict:
    """The unit for the uncovered file `path` (§3.1): in `path`'s folder, the unit covering most of its
    files; a folder with no covered files defers to its parent, up to the folder of `path`'s `roots`
    entry. {"unit": the id or None, "candidates": the units tied for the most (else []), "reason": why, as
    text}. `by_folder` is `covered_by_folder` of the working tree's files (computed when not given)."""
    by_folder = covered_by_folder(repo_files()) if by_folder is None else by_folder
    stop = root_folder(path)
    if stop is None:
        return {"unit": None, "candidates": [], "reason": "it is outside the roots"}
    folder = os.path.dirname(path)
    while True:
        counts = by_folder.get(folder)
        if counts:
            most = max(counts.values())
            order = [u["id"] for u in units_config()["units"]]
            top = sorted((u for u, n in counts.items() if n == most), key=lambda u: order.index(u) if u in order else len(order))
            if len(top) > 1:
                return {"unit": None, "candidates": top,
                        "reason": f"a tie in {_folder_words(folder)}: {most} of {sum(counts.values())} covered files "
                                  f"each in {', '.join(top[:-1])} and {top[-1]}"}
            return {"unit": top[0], "candidates": [],
                    "reason": f"{most} of {sum(counts.values())} covered files in {_folder_words(folder)} are in {top[0]}"}
        if folder == stop or not folder:
            break
        folder = os.path.dirname(folder)
    return {"unit": None, "candidates": [],
            "reason": f"no file in {_folder_words(os.path.dirname(path))} or its parents up to "
                      f"{_folder_words(stop)} is in a unit"}


def _cover_refusal(path: str, present: set[str]) -> str:
    """Why `discipline review cover` refuses the file `path`, "" when it doesn't."""
    if matches(path, units_config().get("globalExclude") or []):
        return "the global exclude (`globalExclude`) leaves it out"
    if not (ROOT / path).is_file():
        return "no such file"
    if path not in present:
        return "git ignores it"
    if root_folder(path) is None:
        return "it is outside the roots (`roots`)"
    if uid := unit_of(path):
        return f"it is already in unit {uid!r}"
    return ""


def _new_folder(path: str, uid: str, decided: dict[str, str], present: list[str], stop: str) -> str | None:
    """The outermost folder above `path`, up to its root's folder, whose files (in `present`) are all
    among `decided` and all go to `uid`: a folder new with the change, which `<folder>/**` covers without
    matching any file the change didn't add. None when `path`'s own folder holds another file."""
    found, folder = None, os.path.dirname(path)
    while folder and (folder + "/").startswith(stop + "/" if stop else ""):
        inside = [f for f in present if f.startswith(folder + "/")]
        if not all(decided.get(f) == uid for f in inside):
            break
        found = folder
        if folder == stop:
            break
        folder = os.path.dirname(folder)
    return found


def cover(files: list[str] | None = None, unit: str | None = None, dry_run: bool = False) -> dict:
    """Add files under the roots that no unit covers to a unit (`discipline review cover`, §3.1-§3.3),
    without printing; for the command and for `discipline tasks built` (the files a task added).

    `files`: repository-relative paths; None for every uncovered file. `unit`: the unit for every file,
    overriding the rule. Each file goes to the unit `choose_unit` gives; its exact path is appended to
    that unit's `include`, or `<folder>/**` once for a new folder whose files are all being covered and all
    go to the same unit (the outermost such folder). The units file (`config.path("units")`) is edited in
    place (`config.append_in_place`), once, unless `dry_run`.

    Returns {"added": [{file, unit, path, reason}], "open": [{file, candidates, reason, command}] (the
    files left without a unit), "refused": [{file, reason}], "written": bool, "units": the units file}.
    Anything refused (a file already covered, outside the roots, left out by the global exclude, missing
    or ignored by git; an unknown `unit`) writes nothing and adds nothing. ConfigError when the units file
    can't be edited in place (nothing written)."""
    cfg = units_config()
    ids = [u["id"] for u in cfg["units"]]
    result: dict = {"added": [], "open": [], "refused": [], "written": False, "units": config.rel("units", ROOT)}
    if unit is not None and unit not in ids:
        result["refused"].append({"file": "", "reason": f"unknown unit {unit!r} (the units: {', '.join(ids) or 'none'})"})
        return result
    present = repo_files()
    if files is None:
        todo = uncovered(present)
    else:
        present_set, todo = set(present), []
        for raw in files:
            f = raw.removeprefix("./")
            if os.path.isabs(raw):
                try:
                    f = Path(raw).resolve().relative_to(ROOT.resolve()).as_posix()
                except ValueError:
                    result["refused"].append({"file": raw, "reason": "it is outside the repository"})
                    continue
            if why := _cover_refusal(f, present_set):
                result["refused"].append({"file": f, "reason": why})
            elif f not in todo:
                todo.append(f)
    if result["refused"]:
        return result
    by_folder = covered_by_folder(present)
    by_id = {u["id"]: u for u in cfg["units"]}
    decided: dict[str, str] = {}
    reasons: dict[str, str] = {}
    for f in todo:
        choice = {"unit": unit, "candidates": [], "reason": "--unit"} if unit else choose_unit(f, by_folder)
        uid = choice["unit"]
        if uid and matches(f, by_id[uid].get("exclude") or []):
            choice = {"unit": None, "candidates": [], "reason": f"unit {uid!r} would take it, but its exclude leaves it out"}
            uid = None
        if uid is None:
            ask = "|".join(choice["candidates"]) or "id"
            result["open"].append({"file": f, "candidates": choice["candidates"], "reason": choice["reason"],
                                   "command": f"discipline review cover {f} --unit <{ask}>"})
            continue
        decided[f], reasons[f] = uid, choice["reason"]
    paths: dict[str, list[str]] = {}
    for f, uid in decided.items():
        folder = _new_folder(f, uid, decided, present, root_folder(f) or "")
        added = f"{folder}/**" if folder else f
        paths.setdefault(uid, [])
        if added not in paths[uid]:
            paths[uid].append(added)
        result["added"].append({"file": f, "unit": uid, "path": added, "reason": reasons[f]})
    if paths:
        file_units = (config.load("units", ROOT, default=None, validate=False) or {}).get("units") or []
        index = {u.get("id"): i for i, u in enumerate(file_units) if isinstance(u, dict)}
        missing = [uid for uid in paths if uid not in index]
        if missing:
            raise config.ConfigError(f"{result['units']}: no unit {missing[0]!r} to add to", result["units"])
        edits = [(("units", index[uid], "include"), ps) for uid, ps in paths.items()]
        result["written"] = config.append_in_place("units", edits, ROOT, dry_run=dry_run) and not dry_run
        if result["written"]:
            _UNITS.clear()  # read the units again: they now cover these files
    return result


def cmd_cover(a) -> int:
    result = cover(a.files or None, a.unit, a.dry_run)
    if a.json:
        print(json.dumps(result, indent=2))
    else:
        for r in result["refused"]:
            print(f"{r['file'] + ': ' if r['file'] else ''}refused: {r['reason']}", file=sys.stderr)
        if result["refused"]:
            print(f"nothing written to {result['units']}", file=sys.stderr)
        verb = "would be added" if a.dry_run else "added"
        for r in result["added"]:
            print(f"{r['file']}: {r['path']} {verb} to {r['unit']} ({r['reason']})")
        for r in result["open"]:
            print(f"{r['file']}: no unit chosen ({r['reason']}); choose one: {r['command']}")
        if not (result["refused"] or result["added"] or result["open"]):
            print("every file under the roots is in a unit")
    return 2 if result["refused"] else 1 if result["open"] else 0


# ---------------------------------------------------------------- the checks come from before the change

# "If a change can modify the check that judges it, the check is broken" (docs/proposals/gate-speed.md
# §3.8; docs/SPEC.md §6.3). A change is judged by discipline's review configuration and gate commands as
# they were before it: the units' lenses and lens context, the profile's lenses, project lens checklists,
# overlays, the review context and the gate commands, read from the change's base tree.
# The configs are read through `config` (units.yaml, profile.yaml and project.yaml, or their older .json):
# `value_at` and `config_at` here.
REVIEW_CONTEXT_REL = ".agents/review-context.md"
OVERLAYS_REL = ".agents/overlays"
# The settings in project.yaml that judge a change (the rest says how agents work, not what passes).
GATE_KEYS = ("gate", "affectedGate", "smoke")
# The profile's settings that decide its lenses (`discipline lenses`).
PROFILE_LENS_KEYS = ("kinds", "interfaces", "languages", "performance", "ai", "customLenses", "overrides")


@lru_cache(maxsize=512)
def _blob_at(tree: str, rel: str) -> bytes | None:
    r = subprocess.run(["git", "cat-file", "blob", f"{tree}:{rel}"], cwd=ROOT, capture_output=True)
    return r.stdout if r.returncode == 0 else None


def read_at(tree: str, rel: str) -> str | None:
    """The text of the file `rel` as the git tree (or commit) `tree` has it, the working tree's when `tree`
    is ""; None when there is no such file."""
    if not tree:
        path = ROOT / rel
        try:
            return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else None
        except OSError:
            return None
    data = _blob_at(tree, rel)
    return None if data is None else data.decode("utf-8", "replace")


def value_at(tree: str, name: str) -> dict | None:
    """Config `name` (`config.CONFIGS`: "units", "profile", "project") as the git tree `tree` has it, the
    working tree's when `tree` is "": its YAML file there, else its JSON file, so a tree from before a
    project migrated compares by value with the working tree. None when it is absent, unreadable or not a
    mapping. Read as it is, without its schema: the checks compare values, and an earlier file the schema
    would refuse still says what the checks were."""
    try:
        data = config.load_at(tree, name, default=None, validate=False, root=ROOT)
    except config.ConfigError:
        return None
    return data if isinstance(data, dict) else None


def files_at(tree: str, folder: str) -> list[str]:
    """The files directly in `folder` (repository-relative, no trailing slash) as `tree` has them, the
    working tree's when `tree` is ""."""
    if not tree:
        d = ROOT / folder
        return sorted(f"{folder}/{p.name}" for p in d.iterdir() if p.is_file()) if d.is_dir() else []
    r = subprocess.run(["git", "ls-tree", "-z", tree, "--", f"{folder}/"], cwd=ROOT, capture_output=True)
    if r.returncode != 0:
        return []
    out = []
    for e in r.stdout.decode("utf-8", "surrogateescape").split("\0"):
        meta, _, path = e.partition("\t")
        if path and meta.split(" ")[1:2] == ["blob"]:
            out.append(path)
    return sorted(out)


def config_at(tree: str, name: str) -> dict:
    """Config `name` ("units", "profile", "project") as the checks of `tree` have it (`value_at`): the
    working tree's when `tree` is "" or has no readable one (there was nothing earlier to judge by); {}
    when neither has."""
    return (value_at(tree, name) if tree else None) or value_at("", name) or {}


def unit_at(unit: dict, tree: str) -> dict:
    """`unit` (as units.yaml has it now) as the checks of `tree` review it: its paths as they are now (a
    unit's new paths still count for coverage), its lenses and lens context from units.yaml in `tree`. A
    unit `tree` doesn't have keeps those of its lenses that units.yaml there lists. Unchanged when `tree`
    is "" or has no readable units.yaml."""
    then = value_at(tree, "units") if tree else None
    if then is None:
        return unit
    known = [u for u in then.get("units") or [] if isinstance(u, dict) and u.get("id") == unit["id"]]
    if known:
        lenses = [x for x in known[0].get("lenses") or [] if isinstance(x, str)]
        context = known[0].get("context") if isinstance(known[0].get("context"), dict) else {}
    else:
        listed = set(then.get("lenses") or [])
        lenses = [x for x in unit["lenses"] if x in listed]
        context = {x: p for x, p in (unit.get("context") or {}).items() if x in lenses}
    out = {k: v for k, v in unit.items() if k not in ("lenses", "context")}
    out["lenses"] = lenses
    if context:
        out["context"] = context
    return out


def task_bases(all_tasks: list | None = None) -> dict[str, str]:
    """{unit: base} for the units of tasks still judged by their base (`tasks.judged_from_base`): the base
    the task that started first among those covering the unit started from (`tasks.checks_tasks`)."""
    from . import tasks  # noqa: PLC0415 -- tasks imports this module
    try:
        unfinished = tasks.checks_tasks(None, all_tasks)
    except (OSError, ValueError):
        return {}
    out: dict[str, str] = {}
    for t in unfinished:
        for uid in [*t.units, *tasks.units_of(t.owns)]:
            out.setdefault(uid, t.base)
    return out


def head_tree() -> str:
    """The tree of HEAD, "" before the first commit."""
    r = subprocess.run(["git", "rev-parse", "--verify", "--quiet", "HEAD^{tree}"], cwd=ROOT, capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def checks_bases(only: set[str] | None = None) -> dict[str, str]:
    """{unit: the tree whose checks judge the unit's change}: the base of an unfinished task that covers
    it (`task_bases`); else the tree the unit was last reviewed at (`trees.jsonl`); else (never reviewed,
    or that tree is gone) HEAD; "" (the working tree) before the first commit."""
    tasked = task_bases()
    trees = latest_trees()
    head: str | None = None
    out = {}
    for u in units_config()["units"]:
        uid = u["id"]
        if only is not None and uid not in only:
            continue
        if uid in tasked:
            out[uid] = tasked[uid]
        elif trees.get(uid) and tree_exists(trees[uid]):
            out[uid] = trees[uid]
        else:
            head = head_tree() if head is None else head
            out[uid] = head
    return out


def review_units(files: list[str] | None = None, ledger: dict | None = None,
                 only: set[str] | None = None) -> tuple[list[dict], dict[str, str], dict[str, dict[str, str]]]:
    """(units, {unit: checks base}, {unit: {lens: hash}}): each unit as its review applies it now, with
    the tree its checks come from ("" for the working tree) and its lens hashes. While the unit has a
    pair not yet reviewed under the checks of its base (`checks_bases`), its lenses and lens context come
    from that tree's units.yaml (`unit_at`), and its lens checklists, overlays and review context from
    that tree too. Once all of those are reviewed, the working tree's: a change to the checks applies from
    the next review (a lens it adds is then due), and the unit never waits on checks nothing judges by."""
    files = repo_files() if files is None else files
    ledger = reviewed() if ledger is None else ledger
    bases = checks_bases(only)
    units, used, hashes = [], {}, {}
    for u in units_config()["units"]:
        uid = u["id"]
        if only is not None and uid not in only:
            continue
        base = bases.get(uid, "")
        if base:
            at = unit_at(u, base)
            h = all_hashes(files, [at]).get(uid, {})
            seen = ledger.get(uid, {})
            if any(v not in seen.get(lens, []) for lens, v in h.items()):
                units.append(at)
                used[uid], hashes[uid] = base, h
                continue
        units.append(u)
        used[uid] = ""
        hashes[uid] = all_hashes(files, [u]).get(uid, {})
    return units, used, hashes


def run_checks(units: list[dict], bases: dict[str, str]) -> dict[str, dict]:
    """What `plan` saves in run.json for each unit: its checks base and the lenses and lens context it is
    reviewed under, so `mark`, `diff`, `touched`, `checklist` and `specifics` use the same."""
    return {u["id"]: {"base": bases.get(u["id"], ""), "lenses": list(u["lenses"]), "context": u.get("context") or {}}
            for u in units}


def run_units(run: dict | None) -> list[dict]:
    """units.yaml's units with the lenses and lens context the run's plan reviewed them under (`run_checks`);
    as they are now for a unit the run doesn't know (or a run planned before checks were saved)."""
    checks = (run or {}).get("checks") or {}
    out = []
    for u in units_config()["units"]:
        c = checks.get(u["id"])
        if not isinstance(c, dict):
            out.append(u)
            continue
        v = {k: x for k, x in u.items() if k not in ("lenses", "context")}
        v["lenses"] = [x for x in c.get("lenses") or [] if isinstance(x, str)]
        if c.get("context"):
            v["context"] = c["context"]
        out.append(v)
    return out


def _active_run() -> dict | None:
    """run.json while a review run is in progress (planned, not finished, started within ACTIVE_FOR_MS),
    else None."""
    run = load(RUN, None)
    if not isinstance(run, dict) or run.get("finished") or not run.get("started") or now_ms() - run["started"] > ACTIVE_FOR_MS:
        return None
    return run


def plans_in_progress(run) -> list[dict]:
    """The plans (`started`, `selected`, `project`) of the review runs a saved run.json holds that are still in
    progress (not finished, started within ACTIVE_FOR_MS): its own and those it carried (`otherRuns`). A new
    plan carries them, so a run whose plan was saved over still gets its agents' prompts."""
    if not isinstance(run, dict):
        return []
    now = now_ms()
    out: list[dict] = []
    others = run.get("otherRuns") if isinstance(run.get("otherRuns"), list) else []
    for r in [run, *others]:
        started = r.get("started") if isinstance(r, dict) else None
        if (isinstance(started, bool) or not isinstance(started, int) or r.get("finished")
                or now - started > ACTIVE_FOR_MS or any(o["started"] == started for o in out)):
            continue
        out.append({k: r[k] for k in ("started", "selected", "project") if k in r})
    return out


def unit_checks_base(uid: str) -> str:
    """The tree whose checks judge unit `uid` now ("" for the working tree): what the review run in
    progress planned it under, else `review_units`. KeyError for an unknown unit."""
    if not any(u["id"] == uid for u in units_config()["units"]):
        raise KeyError(uid)
    run = _active_run()
    saved = ((run or {}).get("checks") or {}).get(uid)
    if isinstance(saved, dict):
        return str(saved.get("base") or "")
    return review_units(only={uid})[1].get(uid, "")


def _profile_lenses(profile: dict | None) -> dict | None:
    return None if profile is None else {k: profile.get(k) for k in PROFILE_LENS_KEYS}


def _unit_checks(units: dict | None, uid: str) -> dict | None:
    """What units.yaml says about how unit `uid` is reviewed ({uid: (lenses, lens context)}, empty when
    it has no such unit), None without a units.yaml."""
    if units is None:
        return None
    return {u.get("id"): (u.get("lenses"), u.get("context")) for u in units.get("units") or []
            if isinstance(u, dict) and u.get("id") == uid}


def _checklists(profile: dict | None, lenses: set[str]) -> set[str]:
    own = (profile or {}).get("customLenses")
    return {e["checklist"] for name, e in own.items() if isinstance(e, dict) and isinstance(e.get("checklist"), str)
            and name in lenses} if isinstance(own, dict) else set()


def checks_edited(base: str, uid: str) -> list[str]:
    """The checks that differ between the tree `base` and the working tree ([] when `base` is ""): the
    lenses or lens context units.yaml gives (paths only added, for coverage, are no check), the settings
    of the profile that decide its lenses, project lens checklists, lens overlays, the review context,
    and `gate`, `affectedGate`, `smoke` in project.yaml; of those, only the checks that review unit
    `uid`: its own entry in units.yaml (a unit the base doesn't have is not one), and the checklists and
    overlays of its lenses at either side. A file absent on one side and present on the other counts."""
    if not base:
        return []
    out = []
    then_units, now_units = value_at(base, "units"), value_at("", "units")
    t, n = _unit_checks(then_units, uid), _unit_checks(now_units, uid)
    if (t is None) != (n is None) or (t is not None and n is not None and any(k in n and n[k] != v for k, v in t.items())):
        out.append(config.rel("units", ROOT))
    then_profile, now_profile = value_at(base, "profile"), value_at("", "profile")
    if _profile_lenses(then_profile) != _profile_lenses(now_profile):
        out.append(config.rel("profile", ROOT))
    then_project, now_project = value_at(base, "project"), value_at("", "project")
    if any((then_project or {}).get(k) != (now_project or {}).get(k) for k in GATE_KEYS):
        out.append(config.rel("project", ROOT))
    lenses = {x for side in (t, n) for entry in [(side or {}).get(uid)] if entry for x in entry[0] or []
              if isinstance(x, str)}
    overlays = {f for f in set(files_at(base, OVERLAYS_REL)) | set(files_at("", OVERLAYS_REL))
                if f.endswith(".md") and f[len(OVERLAYS_REL) + 1:-3] in lenses}
    texts = [*sorted(_checklists(then_profile, lenses) | _checklists(now_profile, lenses)), REVIEW_CONTEXT_REL, *sorted(overlays)]
    out += [rel for rel in dict.fromkeys(texts) if read_at(base, rel) != read_at("", rel)]
    return out


def cmd_specifics(a) -> None:
    """Print .agents/review-context.md (this project's specifics for each lens) as the checks of the
    given units have it; nothing when there is none."""
    seen: dict[str, list[str]] = {}
    for uid in a.unit or [""]:
        try:
            base = unit_checks_base(uid) if uid else ""
        except KeyError:
            sys.exit(f"unknown unit {uid}")
        seen.setdefault(base, []).append(uid)
    texts = [(units, read_at(base, REVIEW_CONTEXT_REL) or "") for base, units in seen.items()]
    distinct = {text for _, text in texts}
    if len(distinct) <= 1:
        print(next(iter(distinct), ""), end="")
        return
    for units, text in texts:
        print(f"# For units {', '.join(units)}\n\n{text.rstrip()}\n")


def cmd_plan(a) -> None:
    files = repo_files()
    ledger = reviewed()
    # Each unit under the checks from before its change (lenses, lens context), and where they come from.
    review_set, bases, hashes = review_units(files, ledger)
    base = baselined()
    trees = latest_trees()
    pending, lost = [], {}
    for u in review_set:
        if a.unit and u["id"] not in a.unit:
            continue
        done = ledger.get(u["id"], {})
        # A unit named on purpose also gets its baselined pairs reviewed, in full.
        unbased = [l for l in u["lenses"] if a.unit and (u["id"], l, hashes[u["id"]][l]) in base]
        lenses = [l for l in u["lenses"] if (not a.lens or l in a.lens)
                  and (hashes[u["id"]][l] not in done.get(l, []) or l in unbased)]
        if lenses:
            seen = any(l in done for l in u["lenses"])
            entry = {"unit": u["id"], "lenses": lenses,
                     "reason": "baseline, reviewed in full on request" if unbased else ("changed" if seen else "never reviewed"),
                     "files": len(unit_files(u, files))}
            # Every pending lens reviewed before at a recorded tree: review only the diff since then.
            if not unbased and all(done.get(l) for l in lenses):
                since = trees.get(u["id"])
                if since and tree_exists(since):
                    entry["since"] = since
                elif any(lens_context(u, l) for l in lenses):
                    # Base gone (made in another clone: the pins are local): look for a commit where every
                    # pending lens's hash, its context files included, is one it was reviewed at.
                    lost[u["id"]] = {l: set(done[l]) for l in lenses}
                else:
                    # Base gone, but reviewed hashes to look for.
                    common = set.intersection(*(set(done[l]) for l in lenses))
                    if common:
                        lost[u["id"]] = common
            pending.append(entry)
    # Recorded bases that were pruned: recover them from a commit with the reviewed content.
    recovered = recover_bases(lost, units=review_set)
    for entry in pending:
        if entry["unit"] in recovered:
            entry["since"] = trees[entry["unit"]] = recovered[entry["unit"]]
    if recovered:
        append_jsonl(TREES, [{"unit": uid, "tree": t, "at": now_ms()} for uid, t in recovered.items()])
        pin_trees(recorded_trees())
    # Units another live run claimed are its to review (docs/proposals/dag-runner.md §3.6): left out here.
    claimed = claimed_elsewhere()
    held = [{"unit": p["unit"], "run": claimed[p["unit"]]} for p in pending if p["unit"] in claimed]
    held_open: dict[str, int] = {}
    pending = [p for p in pending if p["unit"] not in claimed]
    # Never-reviewed units first (in units.yaml priority order), then changed ones.
    pending.sort(key=lambda p: p["reason"] != "never reviewed")
    selected = pending[: a.max_units]
    tree = snapshot_tree()
    # A diff review is complete when every changed file was read: list them, so the workflow
    # counts only those as skips (a reviewer naming an unchanged file is not a partial review).
    units = {u["id"]: u for u in review_set}
    for entry in selected:
        if "since" in entry:
            # Files the unit took in since its base are read in full: the diff is against the base without them.
            added = newly_covered(units[entry["unit"]], entry["since"])
            if added:
                # Those also edited since the base are a change too, for reviewers to explain (§6.2).
                edited = differing(entry["since"], tree, added)
                entry["since"] = tree_without(entry["since"], added)
                entry["newlyCovered"] = added
                if edited:
                    entry["newlyCoveredChanged"] = edited
                pin_trees({entry["since"]})
            entry["changed"] = changed_files(entry["since"], tree, units[entry["unit"]])
            # The unit's own files only: a changed context file (a contract) makes a lens stale, but it
            # is not a change in this unit for its reviewers to explain.
            entry["ownChanged"] = changed_files(entry["since"], tree, units[entry["unit"]], with_context=False)
    # The checks each unit is judged by, and those its change edits (the reviewers are told).
    for entry in selected:
        entry["checksBase"] = bases.get(entry["unit"], "")
        entry["checksEdited"] = checks_edited(entry["checksBase"], entry["unit"])
    # Why each unit changed, for the reviewers, the skeptics and the delta reviewer.
    whys = why_changed([e["unit"] for e in selected], tree, {e["unit"]: e["checksEdited"] for e in selected})
    for entry in selected:
        entry["why"] = whys.get(entry["unit"], "")
    usage = quota(a.stop_at, getattr(a, "stop_at_5h", None))
    # The project's settings as this run's agents get them: saved with the run, so `discipline prompt` gives
    # every agent of the run the plan's, whatever a fixer changes meanwhile.
    project = plan_project([e["unit"] for e in selected])
    run = {"tree": tree, "hashes": hashes, "selected": selected, "started": now_ms(), "checks": run_checks(review_set, bases),
           "project": project}
    # Open findings carried in a claimed unit are that run's to fix too: held back with the unit.
    open_rows = []
    for row in carried():
        if row.get("unit") in claimed:
            held_open[row["unit"]] = held_open.get(row["unit"], 0) + 1
        else:
            open_rows.append(row)
    held += [{"unit": uid, "run": claimed[uid]} for uid in held_open if uid not in {h["unit"] for h in held}]
    for h in held:
        if held_open.get(h["unit"]):
            h["open"] = held_open[h["unit"]]
    # Every lens a unit is reviewed under, the lenses its base's checks give included: a lens the change
    # drops from units.yaml still judges it, so the workflow's review schema must accept its findings.
    all_lenses = list(dict.fromkeys([*units_config()["lenses"], *(l for u in review_set for l in u["lenses"])]))
    if not usage["ok"] or not all_lenses or not (selected or open_rows):
        # The workflow stops right here (usage limit, no lenses, nothing to review) and never reaches
        # `record` or `mark`: the run holds no units, so builders aren't kept off them (`active_units`),
        # and a later `record` doesn't log it (SPEC §6).
        run["finished"] = run["started"]
    # A review run still in progress (the build loop's own review of a batch can start while one holds other
    # units, SPEC §6) keeps its plan: its later agents get their prompts from it (`discipline prompt`, §6.6).
    live = plans_in_progress(load(RUN, None))
    if live:
        run["otherRuns"] = live
    save(RUN, run)
    from . import lenses as lens_rules  # noqa: PLC0415
    # A lens's second verifier as the checks of any selected unit ask for it, or as the profile does now.
    second = lens_rules.second_opinion(lens_rules.project_profile())
    for b in dict.fromkeys(bases.get(e["unit"], "") for e in selected):
        second += [x for x in lens_rules.second_opinion(config_at(b, "profile")) if x not in second]
    print(json.dumps({
        "run": run["started"],
        "lenses": all_lenses,
        "secondOpinion": second,
        "project": project,
        "quota": usage,
        "open": open_rows,
        "selected": selected,
        "remainingUnits": len(pending) - len(selected),
        "uncovered": uncovered(files)[:30],
        **({"claimed": held} if held else {}),
    }))


def claimed_elsewhere() -> dict[str, str]:
    """{unit: run} of the units another live run claimed (`worktrees.held_elsewhere`, every live run's when
    this command works for none): `review plan` leaves them out. Empty when there are no claims, or they
    can't be read."""
    try:
        return worktrees.held_elsewhere(ROOT, worktrees.current_run())["unit"]
    except (worktrees.WorktreeError, OSError):
        return {}


def plan_project(unit_ids: list[str]) -> dict:
    """project.yaml's settings as a review of `unit_ids` uses them (`plan` prints them as `project` and saves
    them in run.json): the gate commands from the base of the task that started first among them (§6.3),
    `affectedGate` normalised, keys starting with `_` (comments) left out. {} when project.yaml isn't an
    object."""
    project = config.load("project", ROOT, default={})
    if not isinstance(project, dict):
        return {}
    project = gate_settings_from(project, plan_gate_base(unit_ids))
    if "affectedGate" in project:
        from . import gate  # noqa: PLC0415  (gate imports this module)
        project = {**project, "affectedGate": gate.affected_gate_value(project["affectedGate"])}
    return {k: v for k, v in project.items() if not k.startswith("_")}


def plan_gate_base(unit_ids: list[str]) -> str:
    """The tree the gate commands of a review of `unit_ids` come from: the base of the unfinished task
    that started first among those covering them ("" when none does: the working tree's)."""
    from . import tasks  # noqa: PLC0415 -- tasks imports this module
    try:
        unfinished = tasks.checks_tasks(unit_ids)
    except (OSError, ValueError):
        return ""
    return unfinished[0].base if unfinished else ""


def gate_settings_from(project: dict, tree: str) -> dict:
    """`project` (project.yaml's settings) with `gate`, `affectedGate` and `smoke` as project.yaml in
    `tree` has them: a key absent there is absent; but the full `gate` stays the working tree's when
    `tree` has none (or only the template's placeholder), as there was nothing earlier to judge by.
    Unchanged when `tree` is "" or has no readable project.yaml."""
    then = value_at(tree, "project") if tree else None
    if then is None:
        return project
    out = {k: v for k, v in project.items() if k not in GATE_KEYS}
    for k in GATE_KEYS:
        if k in then:
            out[k] = then[k]
    earlier = str(then.get("gate") or "").strip().strip("`").strip()
    if (not earlier or earlier.startswith("<")) and "gate" in project:
        out["gate"] = project["gate"]
    return out


def why_changed(unit_ids: list[str], tree: str = "", edited: dict[str, list[str]] | None = None) -> dict[str, str]:
    """{unit: `discipline review context` as text} for the plan, with the checks each unit's change edits
    (`edited`, else worked out). Unreadable records never stop a review: the unit's entry says the
    context couldn't be read, and why."""
    if not unit_ids:
        return {}
    from . import tasks, trace  # noqa: PLC0415
    out = {}
    try:
        all_tasks = tasks.all_tasks()
    except (OSError, ValueError) as e:
        return {uid: f"(the review context could not be read: {e})\n" for uid in unit_ids}
    for uid in unit_ids:
        try:
            out[uid] = trace.context_markdown(trace.review_context(uid, all_tasks, tree, (edited or {}).get(uid)))
        except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as e:
            out[uid] = f"(the review context could not be read: {e})\n"
    return out


def cmd_context(a) -> None:
    from . import trace  # noqa: PLC0415
    try:
        ctx = trace.review_context(a.unit)
    except KeyError:
        sys.exit(f"unknown unit {a.unit}")
    if a.json:
        print(json.dumps(ctx, indent=1))
    else:
        print(trace.context_markdown(ctx), end="")


def history() -> list[dict]:
    """Finding outcomes, oldest first (by their "at" stamp; append-only, merged with union)."""
    return read_jsonl(HISTORY)


def latest_outcomes() -> dict[tuple, dict]:
    """The most recent ledger row per finding. This is the ledger's dedup rule: a finding is
    identified by its unit, file and title."""
    latest: dict[tuple, dict] = {}
    for h in history():
        key = (h.get("unit"), h.get("file"), h.get("title"))
        latest.pop(key, None)  # re-insert, so the dict is ordered by each finding's latest outcome
        latest[key] = h
    return latest


def latest_open() -> list[dict]:
    """Findings whose most recent outcome is `open`."""
    return [h for h in latest_outcomes().values() if h["status"] == "open"]


CARRY_KEYS = ("unit", "lens", "severity", "file", "line", "title", "scenario", "fix", "confirmed")


QUESTION_KEYS = ("options", "blocking")

# A finding's kind: a short kebab-case slug the reviewer chose (missing-test, unvalidated-input), so
# repeats can be counted. Whether it is a defect or a question is its `type`
# (docs/decisions/2026-12-08-a-finding-s-kind-is-a-slug-defect-or-question-moves-to-type.md).
KIND_MAX = 40
UNKNOWN_KIND = "unknown"


def slug(value) -> str | None:
    """A reviewer's kind as a kebab-case slug of at most KIND_MAX characters, or None when nothing is left."""
    if not isinstance(value, str):
        return None
    out = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")[:KIND_MAX].rstrip("-")
    return out or None


def _legacy_question(row: dict) -> bool:
    """A row from before `type` existed, when `kind: "question"` marked an open question."""
    return row.get("type") is None and row.get("kind") == "question"


def is_question(row: dict) -> bool:
    return row.get("type") == "question" or _legacy_question(row)


def finding_kind(row: dict) -> str:
    """The kind of a history row; `unknown` for rows recorded without one (old history stays valid)."""
    if _legacy_question(row):
        return UNKNOWN_KIND
    return slug(row.get("kind")) or UNKNOWN_KIND


def carried() -> list[dict]:
    """Open findings detailed enough to act on. `confirmed` is true only for findings a verifier
    confirmed whose fix was deferred; the workflow re-verifies the others before fixing them. An open
    question (its build put off for a passing reason, or no verifier judged it) keeps its type, options
    and blocking flag, so the next run builds it on its recommendation like any question. Each keeps its
    kind, when it has one."""
    out = []
    for h in latest_open():
        if not h.get("scenario"):
            continue
        row = {**{k: h.get(k) for k in CARRY_KEYS}, "confirmed": h.get("confirmed") is True}
        if finding_kind(h) != UNKNOWN_KIND:
            row["kind"] = finding_kind(h)
        if is_question(h):
            row.update({"type": "question", **{k: h.get(k) for k in QUESTION_KEYS}})
        out.append(row)
    return out


STATUSES = {"fixed", "rejected", "open", "question", "answered", "assumed"}
TYPES = {"defect", "question"}
ROW_KEYS = ("unit", "lens", "severity", "file", "line", "title", "status", "reason", "scenario", "fix",
            "verdict", "options", "confirmed", "blocking", "run", "type", "kind")


def open_questions() -> list[dict]:
    """Findings whose latest outcome is `question`, in the order they were raised or re-raised."""
    return [h for h in latest_outcomes().values() if h["status"] == "question"]


def cmd_questions(_a) -> None:
    qs = open_questions()
    if not qs:
        print("no open questions")
        return
    for n, q in enumerate(qs, 1):
        print(f"{n}. [{q.get('unit')}] {q['title']} ({q.get('file')}{':' + str(q['line']) if q.get('line') else ''})")
        print(f"   unclear: {q.get('scenario')}")
        for o in q.get("options") or []:
            print(f"   - option: {o}")
        print(f"   recommended: {q.get('fix')}")


def cmd_answer(a) -> None:
    qs = open_questions()
    if not 1 <= a.n <= len(qs):
        sys.exit(f"no open question {a.n} (there are {len(qs)}; see `review.py questions`)")
    if not a.reason.strip():
        sys.exit("give the answer and where it is recorded (--reason)")
    q = qs[a.n - 1]
    append_jsonl(HISTORY, [{**{k: q.get(k) for k in ROW_KEYS}, "status": "answered", "reason": a.reason, "at": next_at(HISTORY)}])
    print(f"answered: {q['title']}")


def cmd_checklist(a) -> None:
    """Print a lens's checklist (the plugin agent's instructions, or the project's own), then the project's
    overlay for the lens, for reviewers in the workflow; with --unit, the project's ones as the checks of
    that unit's base have them (`unit_checks_base`)."""
    from . import lenses, overlays  # noqa: PLC0415
    try:
        base = unit_checks_base(a.unit) if a.unit else ""
    except KeyError:
        sys.exit(f"unknown unit {a.unit}")
    try:
        text = lenses.checklist_text(a.lens, base)
    except lenses.ProfileError as e:
        sys.exit(str(e))
    print(overlays.apply(text, a.lens, "the checklist above", tree=base))


def _date(at) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(at / 1000)) if at else "?"


def evidence(since: str | None = None) -> str:
    """A Markdown report of what the review loop did: coverage, outcomes, and the evidence for each."""
    files = repo_files()
    hashes = all_hashes(files)
    rows = read_jsonl(LEDGER)
    last: dict[tuple, int] = {}
    for r in rows:
        if not r.get("requeue"):
            last[(r["unit"], r["lens"])] = r.get("at", 0)
    ledger = reviewed()
    base = baselined()
    lenses = list(units_config()["lenses"])
    out = ["# Review evidence", ""]
    out += ["## Coverage", "", "Each cell: the state of the (unit, lens) pair, and when it was last reviewed. "
            "`ok` means this exact content was reviewed; `baseline` means it was accepted without review when "
            "discipline was adopted, and only later changes are reviewed.", "",
            "| Unit | " + " | ".join(lenses) + " |", "|---|" + "---|" * len(lenses)]
    for u in units_config()["units"]:
        cells = []
        for l in lenses:
            if l not in u["lenses"]:
                cells.append("–")
                continue
            seen = ledger.get(u["id"], {}).get(l, [])
            state = pair_state(u["id"], l, hashes[u["id"]][l], ledger, base)
            cells.append(f"{state} {_date(last.get((u['id'], l)))}" if seen else state)
        out.append(f"| {u['id']} | " + " | ".join(cells) + " |")
    reasons = sorted({(_date(r.get("at")), r["baseline"]) for r in read_jsonl(LEDGER) if r.get("baseline")})
    if reasons:
        out += ["", "Baselines (accepted without review):", ""] + [f"- {d}: {why}" for d, why in reasons]
    latest = [h for h in latest_outcomes().values() if not since or _date(h.get("at")) >= since]
    counts: dict[str, dict[str, int]] = {}
    for h in latest:
        counts.setdefault(h["status"], {}).setdefault(h.get("severity") or "-", 0)
        counts[h["status"]][h.get("severity") or "-"] += 1
    out += ["", "## Findings" + (f" since {since}" if since else ""), ""]
    if not latest:
        out.append("None recorded.")
    for status, title in (("fixed", "Fixed"), ("assumed", "Built on an assumption (to be confirmed in docs/assumptions/)"),
                          ("rejected", "Rejected (with the reason)"), ("open", "Open"),
                          ("question", "Questions for the user"), ("answered", "Answered questions")):
        items = [h for h in latest if h["status"] == status]
        if not items:
            continue
        by_sev = ", ".join(f"{n} {s}" for s, n in sorted(counts[status].items()))
        out += [f"### {title}: {len(items)} ({by_sev})", ""]
        for h in items:
            loc = f"{h.get('file')}{':' + str(h['line']) if h.get('line') else ''}"
            out.append(f"- **{h['title']}** ({h.get('lens')}, {h.get('severity') or '-'}; `{loc}`; {_date(h.get('at'))}"
                       + (f"; reviewed snapshot `{h['run'][:10]}`" if h.get("run") else "") + ")")
            for label, key in (("Scenario", "scenario"), ("Fix", "fix"), ("Verifier", "verdict"), ("Reason", "reason")):
                if h.get(key):
                    out.append(f"  - {label}: {str(h[key]).strip()}")
    return "\n".join(out) + "\n"


def cmd_evidence(a) -> None:
    print(evidence(a.since), end="")


def cmd_open(_a) -> None:
    print(json.dumps(latest_open()))


USAGE = Path.home() / ".claude" / "usage" / "statusline.json"


def _pct(value) -> float | None:
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def quota(stop_at: float | None = None, stop_at_5h: float | None = None) -> dict:
    """Usage from the status line snapshot. Unknown or stale data never blocks, but is flagged.
    Each limit is checked only when it is given; with neither, nothing blocks."""
    if not USAGE.exists():
        return {"ok": True, "known": False, "note": "no status line snapshot (~/.claude/usage)"}
    try:
        d = json.loads(USAGE.read_text())
        age = int(time.time()) - int(d.get("captured_at") or 0)
        pct = {k: v.get("used_percentage") for k, v in (d.get("rate_limits") or {}).items() if isinstance(v, dict)}
    except (OSError, ValueError, TypeError, AttributeError) as e:
        return {"ok": True, "known": False, "note": f"unreadable status line snapshot: {e}"}
    week, five = _pct(pct.get("seven_day")), _pct(pct.get("five_hour"))
    ok = (stop_at is None or week is None or week < stop_at) and (stop_at_5h is None or five is None or five < stop_at_5h)
    known = week is not None or (stop_at_5h is not None and five is not None)
    return {"ok": ok, "known": known, "week": week, "five_hour": five, "stopAt": stop_at,
            "stopAt5h": stop_at_5h, "ageSeconds": age}


def cmd_quota(a) -> None:
    print(json.dumps(quota(a.stop_at, a.stop_at_5h)))


FIXED_SHOWN = 20


def cmd_show(a) -> None:
    unit = next((u for u in units_config()["units"] if u["id"] == a.unit), None)
    if unit is None:
        sys.exit(f"unknown unit {a.unit}")
    files = unit_files(unit, repo_files())
    print(f"# Unit {unit['id']} — {len(files)} files")
    for f in files:
        print(f"{f}  ({(ROOT / f).stat().st_size} bytes)")
    names = set(files)
    prior = [h for h in latest_outcomes().values() if h.get("unit") == unit["id"] or h.get("file") in names]
    # Open and rejected findings are what a reviewer must not raise again; fixed ones matter less with
    # age, so only the most recent are listed and the history stays a bounded read.
    fixed = [h for h in prior if h["status"] == "fixed"]
    dropped = max(0, len(fixed) - FIXED_SHOWN)
    shown = [h for h in prior if h["status"] != "fixed"] + fixed[dropped:]
    print(f"\n# Previously reported findings in this unit ({len(prior)}) — do not re-report these")
    if dropped:
        print(f"({dropped} older fixed findings not listed)")
    for h in shown:
        reason = (h.get("reason") or "").replace("\n", " ")[:200]
        kind = finding_kind(h)
        lens = f"{h.get('lens')}/{kind}" if kind != UNKNOWN_KIND else h.get("lens")
        print(f"- [{h['status']}] ({lens}) {h.get('file')}:{h.get('line', '')} {h['title']}" + (f" — {reason}" if reason else ""))


def tree_exists(tree: str) -> bool:
    """Snapshot trees are pinned by `pin_trees`; unpinned ones (older state) may have been pruned."""
    return subprocess.run(["git", "cat-file", "-e", f"{tree}^{{tree}}"], cwd=ROOT, capture_output=True).returncode == 0


TREE_REFS = "refs/review/trees/"
_SNAPSHOT_ID = {"GIT_AUTHOR_NAME": "review-loop", "GIT_AUTHOR_EMAIL": "review-loop@localhost",
                "GIT_COMMITTER_NAME": "review-loop", "GIT_COMMITTER_EMAIL": "review-loop@localhost"}


def _git(*args: str, env: dict | None = None, data: bytes | None = None) -> bytes:
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True, input=data,
                          env={**os.environ, **(env or {})}).stdout


def pin_trees(trees: set[str]) -> None:
    """Keep recorded review bases alive: snapshot trees are otherwise unreferenced objects that
    `git gc` prunes (which silently turned every diff review into a full one). Each tree is wrapped in
    a parentless commit under refs/review/trees/<tree> (local only; never pushed by default).

    Pinning only adds. The refs are shared by every branch and worktree of the clone, and each branch
    knows only its own trees, so a branch never drops another's pins. (A tree costs one small commit
    object; its blobs are shared with the repository.)"""
    have = {r.removeprefix(TREE_REFS) for r in _git("for-each-ref", "--format=%(refname)", TREE_REFS).decode().split()}
    for tree in sorted(trees - have):
        if tree_exists(tree):
            commit = _git("commit-tree", "--no-gpg-sign", tree, "-m", "review-loop snapshot", env=_SNAPSHOT_ID).decode().strip()
            _git("update-ref", TREE_REFS + tree, commit)


def recorded_trees() -> set[str]:
    """Every tree this branch's history recorded, not only the latest per unit: after a merge, the
    other side's bases are recorded too."""
    return {r["tree"] for r in read_jsonl(TREES)}


def unit_hash_at(unit: dict, ents: dict[str, str], context: list[str] | None = None) -> str:
    """unit_hash of `unit` as it is in a git tree, given that tree's {path: blob} entries; with `context`
    (a lens's context patterns), the hash that lens has (`lens_hashes`: the unit's files and the context's)."""
    paths = sorted(p for p in ents if (matches(p, unit["include"]) and not matches(p, unit.get("exclude", [])))
                   or (context and matches(p, context)))
    if not paths:
        return _hash([])
    out = _git("cat-file", "--batch", data="".join(ents[p] + "\n" for p in paths).encode())
    blobs, i = [], 0
    for _ in paths:
        header_end = out.index(b"\n", i)
        size = int(out[i:header_end].split()[2])
        blobs.append(out[header_end + 1: header_end + 1 + size])
        i = header_end + 1 + size + 1
    return _hash(zip(paths, blobs))


def tree_entries(rev: str) -> dict[str, str]:
    """{path: blob id} of the regular files in a commit's or tree's snapshot, globally excluded paths left out."""
    ents = {}
    for e in _git("ls-tree", "-r", "-z", "--full-tree", rev).decode().split("\0"):
        if not e:
            continue
        meta, path = e.split("\t", 1)
        mode, kind, sha = meta.split()
        if kind == "blob" and mode != "120000" and not matches(path, units_config()["globalExclude"]):
            ents[path] = sha
    return ents


def recover_bases(wanted: dict[str, set[str] | str | dict[str, set[str]]], depth: int = 50,
                  units: list[dict] | None = None) -> dict[str, str]:
    """For units whose recorded base tree is gone, find the most recent commit whose content for the
    unit hashes to a reviewed hash ({unit: hashes}, or {unit: {lens: hashes}} for a unit whose lenses
    have context files: every lens's hash, context included, must match at the same commit). An equal
    hash proves the unit was reviewed at that content, so a diff against it is as good as the lost
    snapshot. `units` are the definitions the hashes were taken under (default: units.yaml's). Returns
    {unit: tree id}; units without a match are left out (they get a full review)."""
    if not wanted:
        return {}
    try:
        revs = _git("rev-list", f"--max-count={depth}", "HEAD").decode().split()
    except subprocess.CalledProcessError:
        return {}  # no commits yet
    defs = {u["id"]: u for u in (units_config()["units"] if units is None else units)}

    def reviewed_at(u: dict, h, ents: dict[str, str]) -> bool:
        if isinstance(h, dict):
            return bool(h) and all(unit_hash_at(u, ents, lens_context(u, lens)) in hs for lens, hs in h.items())
        return unit_hash_at(u, ents) in ({h} if isinstance(h, str) else h)

    found: dict[str, str] = {}
    for rev in revs:
        ents = tree_entries(rev)
        for uid, h in wanted.items():
            if uid not in found and reviewed_at(defs[uid], h, ents):
                found[uid] = _git("rev-parse", f"{rev}^{{tree}}").decode().strip()
        if len(found) == len(wanted):
            break
    return found


def diff_pathspec(unit: dict | None, with_context: bool = True) -> list[str]:
    """The unit's files and every lens's context files (a diff review must see a changed contract); only
    the unit's own files with `with_context=False`."""
    excl = [f":(exclude,glob){p}" for p in units_config()["globalExclude"]]
    if unit is None:
        return [".", *excl]
    ctx = sorted({p for patterns in (unit.get("context") or {}).values() for p in patterns}) if with_context else []
    return [*(f":(glob){p}" for p in unit["include"] + ctx),
            *(f":(exclude,glob){p}" for p in unit.get("exclude", [])), *excl]


def _covers(unit: dict, path: str) -> bool:
    """Whether `unit` (a units.yaml entry, possibly from an older tree) covers `path`: its own files or a
    lens's context. Patterns that aren't strings cover nothing."""
    def strs(v) -> list[str]:
        return [x for x in v if isinstance(x, str)] if isinstance(v, list) else []
    ctx = [x for pats in (unit.get("context") or {}).values() for x in strs(pats)] \
        if isinstance(unit.get("context"), dict) else []
    return (matches(path, strs(unit.get("include"))) and not matches(path, strs(unit.get("exclude")))) \
        or bool(ctx and matches(path, ctx))


def newly_covered(unit: dict, since: str) -> list[str]:
    """The files of `since` that `unit` covers now and didn't under units.yaml in `since`: a path added
    to the unit after its last review. Such a file can be unchanged since that tree, so a diff against it
    would show nothing and the review would mark a file nobody read (build loop, 2026-12-30: a new module
    was added to a unit after a snapshot that already held it). Nothing when `since` has no units.yaml."""
    then = value_at(since, "units")
    if then is None:
        return []
    known = [u for u in then.get("units") or [] if isinstance(u, dict) and u.get("id") == unit["id"]]
    old = known[0] if known else {}
    return sorted(p for p in tree_entries(since) if _covers(unit, p) and not _covers(old, p))


def differing(a: str, b: str, paths: list[str]) -> list[str]:
    """The `paths` whose content differs between trees `a` and `b` (added, removed or edited), sorted."""
    ea, eb = tree_entries(a), tree_entries(b)
    return sorted(p for p in set(paths) if ea.get(p) != eb.get(p))


def tree_without(tree: str, paths: list[str]) -> str:
    """`tree` with `paths` taken out (a private index; no commit, no ref)."""
    import tempfile  # noqa: PLC0415 -- only a plan that needs it
    with tempfile.TemporaryDirectory() as d:
        env = {"GIT_INDEX_FILE": str(Path(d) / "index")}
        _git("read-tree", tree, env=env)
        _git("update-index", "--force-remove", "-z", "--stdin", env=env, data="".join(p + "\0" for p in paths).encode())
        return _git("write-tree", env=env).decode().strip()


def changed_files(since: str, tree: str, unit: dict, with_context: bool = True) -> list[str]:
    """Paths of the unit that were added or changed between two trees: what a diff review must read
    (its lenses' context files included, unless `with_context=False`).

    Deleted files are left out: there is nothing to read, so naming one is never a partial review."""
    out = _git("diff", "--name-only", "-z", "--diff-filter=d", since, tree, "--", *diff_pathspec(unit, with_context)).decode()
    return sorted(p for p in out.split("\0") if p)


def cmd_diff(a) -> None:
    since = a.since
    if not since:
        run = load(RUN, None)
        if not run:
            sys.exit("no snapshot: run `plan` first")
        since = run["tree"]
    unit = None
    if a.unit:
        unit = next((u for u in run_units(load(RUN, None)) if u["id"] == a.unit), None)
        if unit is None:
            sys.exit(f"unknown unit {a.unit}")
    now = snapshot_tree()
    out = subprocess.run(["git", "diff", "--stat", "-p", "--find-renames", since, now, "--", *diff_pathspec(unit)],
                         cwd=ROOT, check=True, capture_output=True, text=True).stdout
    print(out or "(no changes)")


def cmd_touched(a) -> None:
    """Files changed since the plan snapshot, within the given units (or anywhere). The workflow runs
    this after the read-only phases: anything listed was written by a reviewer or a verifier."""
    run = load(RUN, None)
    if not run:
        sys.exit("no snapshot: run `plan` first")
    units = {u["id"]: u for u in run_units(run)}
    for uid in a.unit or []:
        if uid not in units:
            sys.exit(f"unknown unit {uid}")
    specs = [diff_pathspec(units[uid]) for uid in a.unit] if a.unit else [diff_pathspec(None)]
    now = snapshot_tree()
    files: set[str] = set()
    for spec in specs:
        out = _git("diff", "--name-only", "-z", "--no-renames", run["tree"], now, "--", *spec).decode()
        files.update(p for p in out.split("\0") if p)
    print(json.dumps(sorted(files)))


def outcome_row(r: dict) -> dict:
    """A finding outcome as the history keeps it: its `type` (an open question keeps it, so the next run
    builds it) and its `kind` as a slug. A row from before `type` existed (`kind: "question"`) is kept
    as a question of unknown kind."""
    if r.get("status") not in STATUSES:
        sys.exit(f"bad status in {r}")
    legacy = _legacy_question(r)
    typ = "question" if legacy else (r.get("type") or ("question" if r["status"] == "question" else "defect"))
    if typ not in TYPES:
        sys.exit(f"bad type in {r} (defect or question)")
    if not r.get("unit"):
        r["unit"] = unit_of(r.get("file") or "")
    return {**{k: r.get(k) for k in ROW_KEYS}, "type": typ, "kind": None if legacy else slug(r.get("kind"))}


def run_id(loop: str, started: int) -> str:
    """A run's id: its loop and its start, to the millisecond (UTC)."""
    return f"{loop}-{time.strftime('%Y-%m-%dT%H:%M:%S', time.gmtime(started // 1000))}.{started % 1000:03d}Z"


def _count(value, what: str) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{what} must be a whole number of at least 0, not {value!r}")
    return value


def _names(value, what: str) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ValueError(f"{what} must be a list of names, not {value!r}")
    return value


def _flakes(value) -> list[dict]:
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(v, (dict, str)) for v in value):
        raise ValueError(f"flakes must be a list, not {value!r}")
    return [v if isinstance(v, dict) else {"step": v} for v in value]


def run_row(loop: str, started, info: dict, items_key: str, items: list[str] | None = None) -> dict:
    """One line of runs.jsonl: `run` (the loop and its start), `started` and `finished` (ms), `agents`
    (spawned by the loop itself, not by a loop it called) and `repairs` (null when not counted),
    `units` or `tasks` (what it worked on: `items` unless `info` names them) and `flakes` (what flaked:
    verifiers without a verdict, steps without a result). Raises ValueError on a malformed `info`."""
    finished = now_ms()
    if isinstance(started, bool) or not isinstance(started, int) or not 0 < started <= finished:
        started = finished
    named = info.get(items_key)
    return {"run": run_id(loop, started), "loop": loop, "started": started, "finished": finished,
            "agents": _count(info.get("agents"), "agents"),
            items_key: _names(named, items_key) if named is not None else list(items or []),
            "repairs": _count(info.get("repairs"), "repairs"), "flakes": _flakes(info.get("flakes"))}


# One agent step of a loop run (docs/SPEC.md §6.1, "What the loops record"): what it was given, what ran it,
# what it returned and how long it took. Tokens and cost only where the runtime reports them, never estimated.
BILLING = ("api", "subscription", "unknown")
_SLUG = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
_HASH = re.compile(r"^[0-9a-f]{64}$")


def _number(value, what: str, whole: bool = False) -> float | int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int if whole else (int, float)) or value < 0:
        raise ValueError(f"{what} must be {'a whole number' if whole else 'a number'} of at least 0 or null, not {value!r}")
    return value


def _ref(value) -> bool:
    """An input reference: a name or a number (a task id, a unit, a tree, a finding's index), or a list of them."""
    def one(v) -> bool:
        return isinstance(v, str) or (isinstance(v, int) and not isinstance(v, bool))
    return one(value) or (isinstance(value, list) and all(one(v) for v in value))


def step_row(run: str, step, tree: str | None = None, run_started: int | None = None) -> dict:
    """One step line of runs.jsonl for the run `run` from what a loop recorded: `role` (a `discipline prompt`
    role, or `command` for a bookkeeping step), `label` (the workflow's step label), `model` (the model asked
    for, `default` when none), `promptHash` (the prompt's SHA-256, null when it had none), `inputs`
    (references, not contents; `tree`, when given, is added unless the step names one), `result` (a slug:
    `ok`, `failed` for no result, or the step's own outcome), `started` (ms; the run's start, `run_started`,
    when the step has none) and `seconds` (null when unknown: Claude Code's workflow runtime gives a script
    no clock), `tokens` and `cost` (null unless the runtime reported them) and `billing` (api | subscription | unknown). Raises
    ValueError on a malformed step."""
    if not isinstance(step, dict):
        raise ValueError(f"a step must be an object, not {step!r}")
    role, label, result = step.get("role"), step.get("label"), step.get("result")
    if not isinstance(role, str) or not _SLUG.match(role):
        raise ValueError(f"a step's role must be a kebab-case name, not {role!r}")
    if not isinstance(label, str) or not label.strip():
        raise ValueError(f"a step's label must be a non-empty string, not {label!r}")
    if not isinstance(result, str) or not _SLUG.match(result) or len(result) > 40:
        raise ValueError(f"step {label}: result must be a kebab-case word of at most 40 characters, not {result!r}")
    model = step.get("model", "default")
    if not isinstance(model, str) or not model.strip():
        raise ValueError(f"step {label}: model must be a non-empty string, not {model!r}")
    digest = step.get("promptHash")
    if digest is not None and (not isinstance(digest, str) or not _HASH.match(digest)):
        raise ValueError(f"step {label}: promptHash must be a SHA-256 (64 hexadecimal characters) or null, not {digest!r}")
    inputs = step.get("inputs", {})
    if not isinstance(inputs, dict) or not all(isinstance(k, str) and _ref(v) for k, v in inputs.items()):
        raise ValueError(f"step {label}: inputs must map names to references (names, numbers or lists of them), not {inputs!r}")
    started = step.get("started")
    if started is None:
        started = run_started
    if isinstance(started, bool) or not isinstance(started, int) or started <= 0:
        raise ValueError(f"step {label}: started must be a time in milliseconds, not {started!r}")
    seconds = _number(step.get("seconds"), f"step {label}: seconds")
    billing = step.get("billing", "unknown")
    if billing not in BILLING:
        raise ValueError(f"step {label}: billing must be one of {', '.join(BILLING)}, not {billing!r}")
    if tree and "tree" not in inputs:
        inputs = {**inputs, "tree": tree}
    return {"kind": STEP_KIND, "run": run, "role": role, "label": label, "model": model, "promptHash": digest,
            "inputs": inputs, "result": result, "started": started,
            "seconds": None if seconds is None else round(float(seconds), 1),
            "tokens": _number(step.get("tokens"), f"step {label}: tokens", whole=True),
            "cost": _number(step.get("cost"), f"step {label}: cost"), "billing": billing}


def step_rows(run: str, steps, tree: str | None = None, run_started: int | None = None) -> list[dict]:
    """The step lines of a run from its `steps` (none when absent). Raises ValueError on a malformed one."""
    if steps is None:
        return []
    if not isinstance(steps, list):
        raise ValueError(f"steps must be a list, not {steps!r}")
    return [step_row(run, s, tree, run_started) for s in steps]


def _loop_run(r: dict) -> bool:
    return r.get("kind") not in (GATE_KIND, STEP_KIND)


def runs() -> list[dict]:
    """The loop runs of the runs log, oldest first by start (the file order after a union merge is not
    the time order); the gate runs logged beside them are `gates()`, their agent steps `steps()`."""
    return sorted((r for r in read_jsonl(RUNS) if _loop_run(r)), key=lambda r: r.get("started") or 0)


def steps(path: Path | str | None = None) -> list[dict]:
    """The agent steps of a runs log (`kind: step`; default `RUNS`), oldest first by start; a line that
    doesn't parse (a torn write) is skipped."""
    rows = read_jsonl(RUNS if path is None else Path(path), tolerant=True)
    return sorted((r for r in rows if r.get("kind") == STEP_KIND), key=lambda r: r.get("started") or 0)


# The timed steps of a role, and their 90th percentile: the one selection the `steps` signal and the
# runner's ceilings (`runners.ceiling`) both read, so the report and the limit come from the same steps.
TIMED_STEPS_MINIMUM = 5  # fewer timed steps of a role, and it has no median or p90 (nor a ceiling of its own)


def measure(value, whole: bool = False) -> float | None:
    """`value` if it is a non-negative number (a whole one when `whole`, never a bool), else None."""
    ok = isinstance(value, int if whole else (int, float)) and not isinstance(value, bool) and value >= 0
    return value if ok else None


def step_seconds(row: dict) -> float | None:
    """The seconds a step (or gate) line took, when it has a duration (`measure`), else None."""
    s = measure(row.get("seconds"))
    return None if s is None else float(s)


def timed_seconds(rows, role: str | None = None) -> list[float]:
    """The durations of the lines in `rows` (step lines: the caller picks them) that have one, of the role
    `role` when given."""
    out = []
    for row in rows:
        if not isinstance(row, dict) or (role is not None and row.get("role") != role):
            continue
        s = step_seconds(row)
        if s is not None:
            out.append(s)
    return out


def p90(values) -> float | None:
    """The 90th percentile by nearest rank: the smallest value at least 90% of the values are at or
    under; None for no values."""
    ordered = sorted(values)
    if not ordered:
        return None
    return ordered[max(0, math.ceil(0.9 * len(ordered)) - 1)]


def gates() -> list[dict]:
    """The gate runs of the runs log (`kind: gate`), oldest first by start."""
    return sorted((r for r in read_jsonl(RUNS) if r.get("kind") == GATE_KIND), key=lambda r: r.get("started") or 0)


def append_run(row: dict, step_lines: list[dict] | None = None) -> bool:
    """Append a run to runs.jsonl, with its step lines, unless it is there already (recording again is safe:
    neither is written twice). True if appended."""
    if any(_loop_run(r) and r.get("run") == row["run"] for r in read_jsonl(RUNS)):
        return False
    append_jsonl(RUNS, [row, *(step_lines or [])])
    return True


def cmd_record(a) -> None:
    data = json.loads(Path(a.file).read_text())
    rows, info = (data.get("outcomes"), data.get("run") or {}) if isinstance(data, dict) else (data, {})
    if not isinstance(rows, list) or not isinstance(info, dict):
        sys.exit('record takes a list of outcomes, or {"outcomes": [...], "run": {...}}')
    STATE.mkdir(parents=True, exist_ok=True)
    at = next_at(HISTORY)
    planned = load(RUN, None) or {}
    snapshot = planned.get("tree")  # the code this run reviewed (git tree id)
    out = []
    for i, r in enumerate(rows):
        r.setdefault("run", snapshot)
        out.append({**outcome_row(r), "at": at + i})  # keeps the run's order
    run = None
    # The steps are checked whether or not the run is logged: a malformed one is refused before anything is written.
    try:
        step_lines = step_rows("", info.get("steps"), snapshot, planned.get("started"))
    except ValueError as e:
        sys.exit(f"bad step in {a.file}: {e}")
    # The run `plan` started goes into the runs log, once; a run that already ended (stopped at the
    # plan, or marked) is not logged by a later `record` (SPEC §6).
    if planned.get("started") and not planned.get("finished"):
        try:
            run = run_row("review", planned["started"], info, "units",
                          [s["unit"] for s in planned.get("selected", []) if s.get("unit")])
        except ValueError as e:
            sys.exit(f"bad run in {a.file}: {e}")
        step_lines = [{**s, "run": run["run"]} for s in step_lines]
    # Questions and assumptions go to the checklist people read and answer (docs/assumptions/), before the
    # history is written: if listing fails, nothing is recorded, and running record again is safe (an
    # item already listed is never listed twice).
    from . import assumptions  # noqa: PLC0415
    items = assumptions.from_review(out)
    append_jsonl(HISTORY, out)
    # The trees findings were raised on stay readable, as the bases do: the escaped-defects signal places a
    # finding on its `run` tree (`signals.escaped_findings`), which `git gc` would otherwise prune.
    raised = {r["run"] for r in out if isinstance(r.get("run"), str) and re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", r["run"])}
    if raised:
        pin_trees(raised)
    print(f"recorded {len(rows)}")
    if run and append_run(run, step_lines):
        print(f"logged run {run['run']} in {RUNS.name}" + (f" with {len(step_lines)} steps" if step_lines else ""))
    if items:
        print(f"listed {len(items)} for people in docs/assumptions/: {', '.join(i.ref for i in items)}")


# A review run that started this long ago and never reached `mark` died; its units are free again.
ACTIVE_FOR_MS = 3 * 60 * 60 * 1000


def active_units() -> list[str]:
    """The units a review run is working on now: planned, not yet marked, started within three hours.
    Builders don't start on them meanwhile (`discipline tasks plan`), so the run's fixer never edits code
    under a builder."""
    run = _active_run()
    if run is None:
        return []
    return [s["unit"] for s in run.get("selected", []) if s.get("unit")]


def finish_run(run: dict) -> None:
    run["finished"] = now_ms()
    save(RUN, run)


def cmd_mark(a) -> None:
    run = load(RUN, None)
    if not run:
        sys.exit("no snapshot: run `plan` first")
    units = run_units(run)  # under the checks the plan reviewed them by
    hashes = all_hashes(repo_files(), units)
    ledger = reviewed()
    at = next_at(LEDGER)
    rows: list[dict] = []
    # Pairs that were current at plan time and changed since only through the fixer's reviewed changes.
    for uid, lenses in ([] if a.no_advance else ledger.items()):
        for lens, seen in lenses.items():
            now = hashes.get(uid, {}).get(lens)
            if now is not None and run["hashes"].get(uid, {}).get(lens) in seen and now not in seen:
                rows.append({"unit": uid, "lens": lens, "hash": now, "at": at})
    advanced = len(rows)
    valid = {u["id"]: set(u["lenses"]) for u in units}
    for pair in a.pairs:
        uid, _, lens = pair.partition(":")
        if lens not in valid.get(uid, set()):
            sys.exit(f"bad pair {pair}")
        rows.append({"unit": uid, "lens": lens, "hash": hashes[uid][lens], "at": at})
    append_jsonl(LEDGER, rows)
    record_trees(hashes, at, units)
    print(f"marked {len(a.pairs)} pairs, advanced {advanced} pairs touched only by reviewed fixes")
    finish_run(run)


def record_trees(hashes: dict, at: int, units: list[dict] | None = None) -> None:
    """Remember the tree each fully current unit was reviewed at, so a later change is reviewed as a diff
    (`units`: under the lenses `hashes` were taken for; units.yaml's by default)."""
    ledger = reviewed()
    tree = snapshot_tree()
    current = [u["id"] for u in (units_config()["units"] if units is None else units) if u["lenses"] and all(
        hashes.get(u["id"], {}).get(l) in ledger.get(u["id"], {}).get(l, []) for l in u["lenses"])]
    known = latest_trees()
    append_jsonl(TREES, [{"unit": uid, "tree": tree, "at": at} for uid in current if known.get(uid) != tree])
    pin_trees(recorded_trees())


def cmd_baseline(a) -> None:
    if not a.reason.strip():
        sys.exit("give the reason (--reason), e.g. \"adopted discipline on existing code; the user chose to review changes only\"")
    known = {u["id"] for u in units_config()["units"]}
    bad = [u for u in (a.unit or []) if u not in known]
    if bad:
        sys.exit(f"unknown units: {', '.join(bad)}")
    STATE.mkdir(parents=True, exist_ok=True)
    hashes = all_hashes(repo_files())
    ledger = reviewed()
    at = next_at(LEDGER)
    rows = [{"unit": u["id"], "lens": l, "hash": hashes[u["id"]][l], "at": at, "baseline": a.reason.strip()}
            for u in units_config()["units"] if not a.unit or u["id"] in a.unit
            for l in u["lenses"] if hashes[u["id"]][l] not in ledger.get(u["id"], {}).get(l, [])]
    append_jsonl(LEDGER, rows)
    record_trees(hashes, at)
    print(f"baselined {len(rows)} pairs: accepted as they are, not reviewed; from now on their changes are reviewed")


def cmd_requeue(a) -> None:
    if not a.reason.strip():
        sys.exit("give the reason (--reason), e.g. \"the gdpr checklist now covers retention\"")
    units = {u["id"]: u for u in units_config()["units"]}
    bad = [u for u in (a.unit or []) if u not in units]
    if bad:
        sys.exit(f"unknown units: {', '.join(bad)}")
    known = set(units_config()["lenses"])
    bad = [l for l in a.lens if l not in known]
    if bad:
        sys.exit(f"lenses not configured in {config.rel('units', ROOT)}: {', '.join(bad)}")
    ledger = reviewed()
    at = next_at(LEDGER)
    # Only pairs with a review to undo: a never-reviewed pair is due already.
    rows = [{"unit": uid, "lens": l, "requeue": a.reason.strip(), "at": at}
            for uid, u in units.items() if not a.unit or uid in a.unit
            for l in u["lenses"] if l in a.lens and ledger.get(uid, {}).get(l)]
    append_jsonl(LEDGER, rows)
    print(f"requeued {len(rows)} pairs: the next runs review them in full")


def cmd_status(_a) -> None:
    ledger = reviewed()
    review_set, _, hashes = review_units(repo_files(), ledger)
    base = baselined()
    lenses = list(dict.fromkeys([*units_config()["lenses"], *(l for u in review_set for l in u["lenses"])]))
    total = ok = based = 0
    w = max([7, *(len(l) + 2 for l in lenses)])
    print(f"{'unit':26}" + "".join(f"{l:>{w}}" for l in lenses))
    for u in review_set:
        row = ""
        for l in lenses:
            if l not in u["lenses"]:
                row += f"{'-':>{w}}"
                continue
            total += 1
            state = pair_state(u["id"], l, hashes[u["id"]][l], ledger, base)
            ok += state == "ok"
            based += state == "baseline"
            row += f"{state:>{w}}"
        print(f"{u['id']:26}{row}")
    latest = latest_outcomes()
    counts = {s: sum(h["status"] == s for h in latest.values()) for s in ("fixed", "rejected", "open", "question", "answered")}
    assumed = sum(h["status"] == "assumed" for h in latest.values())
    print(f"\ncoverage {ok + based}/{total} pairs current" + (f" ({based} baseline: accepted when discipline was adopted, not reviewed)" if based else "")
          + f"; findings so far: {counts}" + (f"; built on an assumption: {assumed} (`discipline assumptions`)" if assumed else ""))
    if counts["question"]:
        print(f"{counts['question']} open questions for the user: `discipline review questions`")
    from . import handover  # noqa: PLC0415
    over = handover.over_budget_lines(ROOT, units_config())
    if over:
        print("handover files over budget (trim them: /discipline:working, \"Keeping the handover files small\"): " + "; ".join(over))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="discipline review", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    pl = sub.add_parser("plan")
    pl.add_argument("--max-units", type=int, default=8)
    pl.add_argument("--unit", action="append")
    pl.add_argument("--lens", action="append")
    pl.add_argument("--stop-at", type=float, default=None)
    pl.add_argument("--stop-at-5h", type=float, default=None)
    sub.add_parser("show").add_argument("unit")
    cx = sub.add_parser("context")
    cx.add_argument("unit")
    cx.add_argument("--json", action="store_true")
    df = sub.add_parser("diff")
    df.add_argument("--unit")
    df.add_argument("--since")
    sub.add_parser("record").add_argument("file")
    bl = sub.add_parser("baseline")
    bl.add_argument("--reason", required=True)
    bl.add_argument("--unit", action="append")
    mk = sub.add_parser("mark")
    mk.add_argument("pairs", nargs="*")
    mk.add_argument("--no-advance", action="store_true", help="fixer changes were not delta-reviewed")
    sub.add_parser("status")
    sub.add_parser("open")
    sub.add_parser("questions")
    ck = sub.add_parser("checklist")
    ck.add_argument("lens")
    ck.add_argument("--unit", help="the project's checklist and overlay as the checks of this unit's change have them")
    sp = sub.add_parser("specifics")
    sp.add_argument("--unit", action="append", help="as the checks of this unit's change have it (repeatable)")
    sub.add_parser("evidence").add_argument("--since", help="only findings recorded on or after YYYY-MM-DD")
    an = sub.add_parser("answer")
    an.add_argument("n", type=int)
    an.add_argument("--reason", required=True)
    qu = sub.add_parser("quota")
    qu.add_argument("--stop-at", type=float, default=None)
    qu.add_argument("--stop-at-5h", type=float, default=None)
    rq = sub.add_parser("requeue")
    rq.add_argument("--lens", action="append", required=True)
    rq.add_argument("--unit", action="append")
    rq.add_argument("--reason", required=True)
    tc = sub.add_parser("touched")
    tc.add_argument("--unit", action="append")
    cv = sub.add_parser("cover", help="add files under the roots that no unit covers to a unit")
    cv.add_argument("files", nargs="*", help="repository-relative files (default: every uncovered file)")
    cv.add_argument("--unit", help="the unit for every file, overriding the rule")
    cv.add_argument("--dry-run", action="store_true", help="say what would be added, write nothing")
    cv.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    commands = {"plan": cmd_plan, "show": cmd_show, "context": cmd_context, "diff": cmd_diff, "record": cmd_record,
                "mark": cmd_mark, "baseline": cmd_baseline, "status": cmd_status, "open": cmd_open, "quota": cmd_quota,
                "touched": cmd_touched, "questions": cmd_questions, "answer": cmd_answer, "checklist": cmd_checklist,
                "specifics": cmd_specifics, "evidence": cmd_evidence, "requeue": cmd_requeue, "cover": cmd_cover}
    try:
        rc = commands[a.cmd](a)
    except config.ConfigError as e:
        print(f"discipline review: {e}", file=sys.stderr)
        return 2
    return rc if isinstance(rc, int) else 0

