#!/usr/bin/env python3
"""Bookkeeping for the incremental review loop: `discipline review <command>`.

State lives in .claude/review/. The first four are committed and append-only (one JSON object per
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
                 and `discipline build commit` (`runs()` reads the loop runs, `gates()` the gate runs)
  run.json       per-run snapshot taken by `plan` (unit hashes + git tree) for `diff`/`mark`; ignored

Commands (all print to stdout; `show`, `diff`, `status` are read-only):
  plan [--max-units N] [--unit ID ...] [--lens L ...] [--stop-at P] [--stop-at-5h P]
                       pick stale (unit, lens) pairs, snapshot the tree, print JSON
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
                       or {"outcomes": [...], "run": {agents, repairs, flakes, units}}; also appends the
                       run planned by `plan` to runs.jsonl (once per run)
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
  checklist LENS       print a lens's checklist (the plugin's, or the project's own for a custom
                       lens in the profile's customLenses), for reviewers; then the project's overlay
                       (.agents/overlays/LENS.md), if any, under "## This project"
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
  quota [--stop-at P] [--stop-at-5h P]
                       weekly/5-hour usage % from the Claude Code status line; ok=false at a
                       limit that is given (no limit by default)

Lens context: a unit may list, per lens, files outside the unit whose changes make that lens stale
for the unit ("context": {"contracts": ["api/openapi.yaml"]}). The (unit, lens) hash then covers the
unit's files plus those, so editing a contract re-queues the contract review of every unit that
implements or consumes it, and nothing else.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from functools import lru_cache
from pathlib import Path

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
STATE = ROOT / ".claude" / "review"
UNITS_FILE = STATE / "units.json"      # this project's review units (configuration, kept with the state)
PROJECT_FILE = STATE / "project.json"  # this project's settings for the review-loop workflow
# Outside a set-up project (no units.json yet) the scripts still import, with nothing configured.
UNITS = json.loads(UNITS_FILE.read_text()) if UNITS_FILE.exists() else {"lenses": {}, "globalExclude": [], "roots": [], "units": []}
# Append-only, one JSON object per line, so git's union merge combines branches without conflicts
# (`discipline init` sets merge=union for them in .gitattributes):
LEDGER = STATE / "ledger.jsonl"    # {"unit", "lens", "hash", "at"}: the pair was reviewed at that content
HISTORY = STATE / "history.jsonl"
RUN = STATE / "run.json"
INDEX = STATE / "snapshot.index"
TREES = STATE / "trees.jsonl"    # {"unit", "tree", "at"}: the tree a fully current unit was marked at
RUNS = STATE / "runs.jsonl"      # one line per loop run (review or build), and one per gate run (`kind: gate`)
GATE_KIND = "gate"               # the `kind` of a runs.jsonl line that records a gate run, not a loop run
GATE_CACHE = STATE / "gate.jsonl"  # local, never committed: {tree, command, at} for each passing gate run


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
    return [f for f in files if not matches(f, UNITS["globalExclude"])]


def unit_files(unit: dict, files: list[str]) -> list[str]:
    return [f for f in files if matches(f, unit["include"]) and not matches(f, unit.get("exclude", []))]


def unit_of(path: str) -> str | None:
    """The unit whose patterns cover path (whether or not the file still exists)."""
    path = path.split(":")[0].removeprefix("./")
    return next((u["id"] for u in UNITS["units"]
                 if matches(path, u["include"]) and not matches(path, u.get("exclude", []))), None)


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


def all_hashes(files: list[str]) -> dict[str, dict[str, str]]:
    """{unit: {lens: hash}}. A lens without context gets the unit's own content hash, so ledgers
    written before lens context existed stay valid."""
    out: dict[str, dict[str, str]] = {}
    for u in UNITS["units"]:
        own = unit_files(u, files)
        base = unit_hash(own)
        out[u["id"]] = {}
        for lens in u["lenses"]:
            ctx = lens_context(u, lens)
            out[u["id"]][lens] = unit_hash(sorted(set(own) | {f for f in files if matches(f, ctx)})) if ctx else base
    return out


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


def read_jsonl(path: Path) -> list[dict]:
    """Rows of an append-only file, oldest first by their "at" stamp (the file order after a union
    merge of two branches is not the time order)."""
    if not path.exists():
        return []
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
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
    roots = [r + "**" if r.endswith("/") else r for r in UNITS["roots"]]
    covered = set()
    for u in UNITS["units"]:
        covered.update(unit_files(u, files))
    return [f for f in files if matches(f, roots) and f not in covered]


def cmd_plan(a) -> None:
    files = repo_files()
    hashes = all_hashes(files)
    ledger = reviewed()
    base = baselined()
    trees = latest_trees()
    pending, lost = [], {}
    for u in UNITS["units"]:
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
                elif not any(lens_context(u, l) for l in lenses):
                    # Base gone, but reviewed hashes to look for (a hash that covers context files
                    # cannot be matched against a commit's unit content; those get a full review).
                    common = set.intersection(*(set(done[l]) for l in lenses))
                    if common:
                        lost[u["id"]] = common
            pending.append(entry)
    # Recorded bases that were pruned: recover them from a commit with the reviewed content.
    recovered = recover_bases(lost)
    for entry in pending:
        if entry["unit"] in recovered:
            entry["since"] = trees[entry["unit"]] = recovered[entry["unit"]]
    if recovered:
        append_jsonl(TREES, [{"unit": uid, "tree": t, "at": now_ms()} for uid, t in recovered.items()])
        pin_trees(recorded_trees())
    # Never-reviewed units first (in units.json priority order), then changed ones.
    pending.sort(key=lambda p: p["reason"] != "never reviewed")
    selected = pending[: a.max_units]
    tree = snapshot_tree()
    # A diff review is complete when every changed file was read: list them, so the workflow
    # counts only those as skips (a reviewer naming an unchanged file is not a partial review).
    units = {u["id"]: u for u in UNITS["units"]}
    for entry in selected:
        if "since" in entry:
            entry["changed"] = changed_files(entry["since"], tree, units[entry["unit"]])
            # The unit's own files only: a changed context file (a contract) makes a lens stale, but it
            # is not a change in this unit for its reviewers to explain.
            entry["ownChanged"] = changed_files(entry["since"], tree, units[entry["unit"]], with_context=False)
    # Why each unit changed, for the reviewers, the skeptics and the delta reviewer.
    whys = why_changed([e["unit"] for e in selected], tree)
    for entry in selected:
        entry["why"] = whys.get(entry["unit"], "")
    usage = quota(a.stop_at, getattr(a, "stop_at_5h", None))
    run = {"tree": tree, "hashes": hashes, "selected": selected, "started": now_ms()}
    open_rows = carried()
    if not usage["ok"] or not UNITS["lenses"] or not (selected or open_rows):
        # The workflow stops right here (usage limit, no lenses, nothing to review) and never reaches
        # `record` or `mark`: the run holds no units, so builders aren't kept off them (`active_units`),
        # and a later `record` doesn't log it (SPEC §6).
        run["finished"] = run["started"]
    save(RUN, run)
    project = load(PROJECT_FILE, {})
    if isinstance(project, dict) and "affectedGate" in project:
        from . import gate  # noqa: PLC0415  (gate imports this module)
        project = {**project, "affectedGate": gate.affected_gate_value(project["affectedGate"])}
    from . import lenses as lens_rules  # noqa: PLC0415
    print(json.dumps({
        "lenses": list(UNITS["lenses"]),
        "secondOpinion": lens_rules.second_opinion(lens_rules.project_profile()),
        "project": {k: v for k, v in project.items() if not k.startswith("_")},
        "quota": usage,
        "open": open_rows,
        "selected": selected,
        "remainingUnits": len(pending) - len(selected),
        "uncovered": uncovered(files)[:30],
    }))


def why_changed(unit_ids: list[str], tree: str = "") -> dict[str, str]:
    """{unit: `discipline review context` as text} for the plan. Unreadable records never stop a review:
    the unit's entry says the context couldn't be read, and why."""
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
            out[uid] = trace.context_markdown(trace.review_context(uid, all_tasks, tree))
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
    """Print a lens's checklist (the plugin agent's instructions), then the project's overlay for the lens,
    for reviewers in the workflow."""
    from . import lenses, overlays, plugin  # noqa: PLC0415
    try:
        path = lenses.checklist_path(a.lens)
    except lenses.ProfileError as e:
        sys.exit(str(e))
    if not path.is_file():
        sys.exit(f"the checklist of lens {a.lens} is missing: {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path}")
    print(overlays.apply(plugin.body(path), a.lens, "the checklist above"))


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
    lenses = list(UNITS["lenses"])
    out = ["# Review evidence", ""]
    out += ["## Coverage", "", "Each cell: the state of the (unit, lens) pair, and when it was last reviewed. "
            "`ok` means this exact content was reviewed; `baseline` means it was accepted without review when "
            "discipline was adopted, and only later changes are reviewed.", "",
            "| Unit | " + " | ".join(lenses) + " |", "|---|" + "---|" * len(lenses)]
    for u in UNITS["units"]:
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
    unit = next((u for u in UNITS["units"] if u["id"] == a.unit), None)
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


def unit_hash_at(unit: dict, ents: dict[str, str]) -> str:
    """unit_hash of `unit` as it is in a git tree, given that tree's {path: blob} entries."""
    paths = sorted(p for p in ents if matches(p, unit["include"]) and not matches(p, unit.get("exclude", [])))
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
        if kind == "blob" and mode != "120000" and not matches(path, UNITS["globalExclude"]):
            ents[path] = sha
    return ents


def recover_bases(wanted: dict[str, set[str] | str], depth: int = 50) -> dict[str, str]:
    """For units whose recorded base tree is gone, find the most recent commit whose content for the
    unit hashes to a reviewed hash ({unit: hashes}). An equal hash proves the unit was
    reviewed at that content, so a diff against it is as good as the lost snapshot. Returns
    {unit: tree id}; units without a match are left out (they get a full review)."""
    if not wanted:
        return {}
    try:
        revs = _git("rev-list", f"--max-count={depth}", "HEAD").decode().split()
    except subprocess.CalledProcessError:
        return {}  # no commits yet
    units = {u["id"]: u for u in UNITS["units"]}
    found: dict[str, str] = {}
    for rev in revs:
        ents = tree_entries(rev)
        for uid, h in wanted.items():
            if uid not in found and unit_hash_at(units[uid], ents) in ({h} if isinstance(h, str) else h):
                found[uid] = _git("rev-parse", f"{rev}^{{tree}}").decode().strip()
        if len(found) == len(wanted):
            break
    return found


def diff_pathspec(unit: dict | None, with_context: bool = True) -> list[str]:
    """The unit's files and every lens's context files (a diff review must see a changed contract); only
    the unit's own files with `with_context=False`."""
    excl = [f":(exclude,glob){p}" for p in UNITS["globalExclude"]]
    if unit is None:
        return [".", *excl]
    ctx = sorted({p for patterns in (unit.get("context") or {}).values() for p in patterns}) if with_context else []
    return [*(f":(glob){p}" for p in unit["include"] + ctx),
            *(f":(exclude,glob){p}" for p in unit.get("exclude", [])), *excl]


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
        unit = next((u for u in UNITS["units"] if u["id"] == a.unit), None)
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
    units = {u["id"]: u for u in UNITS["units"]}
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


def runs() -> list[dict]:
    """The loop runs of the runs log, oldest first by start (the file order after a union merge is not
    the time order); the gate runs logged beside them are `gates()`."""
    return sorted((r for r in read_jsonl(RUNS) if r.get("kind") != GATE_KIND), key=lambda r: r.get("started") or 0)


def gates() -> list[dict]:
    """The gate runs of the runs log (`kind: gate`), oldest first by start."""
    return sorted((r for r in read_jsonl(RUNS) if r.get("kind") == GATE_KIND), key=lambda r: r.get("started") or 0)


def append_run(row: dict) -> bool:
    """Append a run to runs.jsonl unless it is there already (recording again is safe). True if appended."""
    if any(r.get("run") == row["run"] for r in read_jsonl(RUNS)):
        return False
    append_jsonl(RUNS, [row])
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
    # The run `plan` started goes into the runs log, once; a run that already ended (stopped at the
    # plan, or marked) is not logged by a later `record` (SPEC §6).
    if planned.get("started") and not planned.get("finished"):
        try:
            run = run_row("review", planned["started"], info, "units",
                          [s["unit"] for s in planned.get("selected", []) if s.get("unit")])
        except ValueError as e:
            sys.exit(f"bad run in {a.file}: {e}")
    # Questions and assumptions go to the checklist people read and answer (docs/assumptions/), before the
    # history is written: if listing fails, nothing is recorded, and running record again is safe (an
    # item already listed is never listed twice).
    from . import assumptions  # noqa: PLC0415
    items = assumptions.from_review(out)
    append_jsonl(HISTORY, out)
    print(f"recorded {len(rows)}")
    if run and append_run(run):
        print(f"logged run {run['run']} in {RUNS.name}")
    if items:
        print(f"listed {len(items)} for people in docs/assumptions/: {', '.join(i.ref for i in items)}")


# A review run that started this long ago and never reached `mark` died; its units are free again.
ACTIVE_FOR_MS = 3 * 60 * 60 * 1000


def active_units() -> list[str]:
    """The units a review run is working on now: planned, not yet marked, started within three hours.
    Builders don't start on them meanwhile (`discipline tasks plan`), so the run's fixer never edits code
    under a builder."""
    run = load(RUN, None)
    if not run or run.get("finished") or not run.get("started") or now_ms() - run["started"] > ACTIVE_FOR_MS:
        return []
    return [s["unit"] for s in run.get("selected", []) if s.get("unit")]


def finish_run(run: dict) -> None:
    run["finished"] = now_ms()
    save(RUN, run)


def cmd_mark(a) -> None:
    run = load(RUN, None)
    if not run:
        sys.exit("no snapshot: run `plan` first")
    hashes = all_hashes(repo_files())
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
    valid = {u["id"]: set(u["lenses"]) for u in UNITS["units"]}
    for pair in a.pairs:
        uid, _, lens = pair.partition(":")
        if lens not in valid.get(uid, set()):
            sys.exit(f"bad pair {pair}")
        rows.append({"unit": uid, "lens": lens, "hash": hashes[uid][lens], "at": at})
    append_jsonl(LEDGER, rows)
    record_trees(hashes, at)
    print(f"marked {len(a.pairs)} pairs, advanced {advanced} pairs touched only by reviewed fixes")
    finish_run(run)


def record_trees(hashes: dict, at: int) -> None:
    """Remember the tree each fully current unit was reviewed at, so a later change is reviewed as a diff."""
    ledger = reviewed()
    tree = snapshot_tree()
    current = [u["id"] for u in UNITS["units"] if u["lenses"] and all(
        hashes.get(u["id"], {}).get(l) in ledger.get(u["id"], {}).get(l, []) for l in u["lenses"])]
    known = latest_trees()
    append_jsonl(TREES, [{"unit": uid, "tree": tree, "at": at} for uid in current if known.get(uid) != tree])
    pin_trees(recorded_trees())


def cmd_baseline(a) -> None:
    if not a.reason.strip():
        sys.exit("give the reason (--reason), e.g. \"adopted discipline on existing code; the user chose to review changes only\"")
    known = {u["id"] for u in UNITS["units"]}
    bad = [u for u in (a.unit or []) if u not in known]
    if bad:
        sys.exit(f"unknown units: {', '.join(bad)}")
    STATE.mkdir(parents=True, exist_ok=True)
    hashes = all_hashes(repo_files())
    ledger = reviewed()
    at = next_at(LEDGER)
    rows = [{"unit": u["id"], "lens": l, "hash": hashes[u["id"]][l], "at": at, "baseline": a.reason.strip()}
            for u in UNITS["units"] if not a.unit or u["id"] in a.unit
            for l in u["lenses"] if hashes[u["id"]][l] not in ledger.get(u["id"], {}).get(l, [])]
    append_jsonl(LEDGER, rows)
    record_trees(hashes, at)
    print(f"baselined {len(rows)} pairs: accepted as they are, not reviewed; from now on their changes are reviewed")


def cmd_requeue(a) -> None:
    if not a.reason.strip():
        sys.exit("give the reason (--reason), e.g. \"the gdpr checklist now covers retention\"")
    units = {u["id"]: u for u in UNITS["units"]}
    bad = [u for u in (a.unit or []) if u not in units]
    if bad:
        sys.exit(f"unknown units: {', '.join(bad)}")
    known = set(UNITS["lenses"])
    bad = [l for l in a.lens if l not in known]
    if bad:
        sys.exit(f"lenses not configured in units.json: {', '.join(bad)}")
    ledger = reviewed()
    at = next_at(LEDGER)
    # Only pairs with a review to undo: a never-reviewed pair is due already.
    rows = [{"unit": uid, "lens": l, "requeue": a.reason.strip(), "at": at}
            for uid, u in units.items() if not a.unit or uid in a.unit
            for l in u["lenses"] if l in a.lens and ledger.get(uid, {}).get(l)]
    append_jsonl(LEDGER, rows)
    print(f"requeued {len(rows)} pairs: the next runs review them in full")


def cmd_status(_a) -> None:
    hashes = all_hashes(repo_files())
    ledger = reviewed()
    base = baselined()
    lenses = list(UNITS["lenses"])
    total = ok = based = 0
    w = max([7, *(len(l) + 2 for l in lenses)])
    print(f"{'unit':26}" + "".join(f"{l:>{w}}" for l in lenses))
    for u in UNITS["units"]:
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
    over = handover.over_budget_lines(ROOT, UNITS)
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
    sub.add_parser("checklist").add_argument("lens")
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
    a = p.parse_args(argv)
    {"plan": cmd_plan, "show": cmd_show, "context": cmd_context, "diff": cmd_diff, "record": cmd_record, "mark": cmd_mark, "baseline": cmd_baseline,
     "status": cmd_status, "open": cmd_open, "quota": cmd_quota, "touched": cmd_touched,
     "questions": cmd_questions, "answer": cmd_answer, "checklist": cmd_checklist, "evidence": cmd_evidence,
     "requeue": cmd_requeue}[a.cmd](a)
    return 0

