"""How and why something was built: `discipline trace <proposal | task | assumption | file> [--json]`.

    discipline trace invoicing            a proposal: the request, its decisions, each task with its
                                          commits and review outcomes, its assumptions and answers
    discipline trace invoicing/02         one task (and its proposal's request)
    discipline trace invoicing#a3         one assumption: the question, the answer, the decision, the task
    discipline trace src/billing/x.py     a file: the commits that changed it, then their tasks

Everything comes from the records and git, nothing is stored for it: proposals, decisions (their
`from:` and the proposal's `decisions:`), tasks, the assumption checklists, the review history, and the
`Task:` / `Proposal:` trailers commits carry. A commit without trailers is listed for a file, but can't
be tied to a task. Each commit shows its `Verified:` line (what ran on the committed tree: `gate`,
`review`, `smoke`, `affected`, or `none (<reason>)`), or that it has none, and what its `Fixes:`
trailer names (commits and task ids; a value that is neither is shown flagged as unresolved).
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from functools import lru_cache
from pathlib import Path

from . import assumptions, decisions, frontmatter, review, tasks, worktrees


class TraceError(ValueError):
    pass


def _trailers(value: str) -> list[str]:
    return [x.strip() for x in value.split(",") if x.strip()]


# ---------------------------------------------------------------- the `Verified:` line

# What a `Verified:` line names (docs/proposals/gate-speed.md §3.8), in the order `discipline build commit`
# writes them: the full gate (`gate (cached)` when its earlier pass on the same code was reused), the
# review loop, the project's `smoke` command, and the affected checks each task of a batch was verified
# with. `none` says nothing ran, with the reason in parentheses when one is given.
VERIFIED_CHECKS = ("gate", "review", "smoke", "affected")
NONE = "none"


def _top_level(value: str) -> list[str]:
    """`value` split at the commas outside parentheses (a reason may hold commas)."""
    items, depth, cur = [], 0, ""
    for ch in value:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        if ch == "," and depth == 0:
            items.append(cur)
            cur = ""
        else:
            cur += ch
    return [*items, cur]


def parse_verified(value: str) -> dict | None:
    """A `Verified:` line's value as {none, reason, checks, cached}: `checks` the names it lists, lower
    case, in its order (an unknown one is kept: a project may name its own), `cached` whether the gate's
    pass was reused (`gate (cached)`), `none` whether it says nothing ran (`none`, or `none (<reason>)`
    with `reason` the text in the parentheses; any name beside it is then ignored). Case and extra spaces
    don't matter (git matches the key itself in any case); several lines (joined by \\x1d, as `log` reads
    them) read as one. None when the value names nothing: the commit then has no readable stamp."""
    none, reason, checks, cached = False, "", [], False
    for item in _top_level(str(value or "").replace("\x1d", ",")):
        m = re.fullmatch(r"\s*([^()]*?)\s*(?:\((.*)\))?\s*", item, re.S)
        if not m:
            continue
        name = " ".join(m.group(1).lower().split())
        paren = " ".join((m.group(2) or "").split())
        if name == NONE:
            none, reason = True, reason or paren
        elif name and name not in checks:
            checks.append(name)
            cached = cached or (name == "gate" and paren.lower() == "cached")
    if not none and not checks:
        return None
    return {"none": none, "reason": reason if none else "", "checks": [] if none else checks,
            "cached": cached and not none}


def verified_text(parsed: dict | None) -> str:
    """A parsed `Verified:` value written the one way: `none (<reason>)` (`none` without a reason), or
    its checks comma separated, `gate (cached)` for a reused pass; "" for None."""
    if not parsed:
        return ""
    if parsed["none"]:
        return f"{NONE} ({parsed['reason']})" if parsed["reason"] else NONE
    return ", ".join(c + (" (cached)" if c == "gate" and parsed["cached"] else "") for c in parsed["checks"])


def verified_value(raw: str) -> str:
    """What git found on a commit's `Verified:` line(s), as `verified_text` writes it; "" when it has none,
    or one naming nothing."""
    return verified_text(parse_verified(raw))


# ---------------------------------------------------------------- the `Fixes:` trailer

# A value of a `Fixes:` trailer that names a commit: an abbreviated or full object name (SHA-1 or SHA-256).
COMMIT_NAME = re.compile(r"[0-9a-fA-F]{4,64}")
# How a `Fixes:` value resolved: a commit of the repository, a task id, or neither (kept, flagged).
FIX_KINDS = ("commit", "task", "unresolved")


def parse_fixes(value: str) -> list[str]:
    """A `Fixes:` trailer's values (docs/proposals/harness-independence.md §3.12): comma separated, one or
    more, several lines (joined by commas or \\x1d) reading as one. Each is stripped and its spaces
    collapsed; a commit name is lower case and a task id in its one spelling (`tasks.norm_id`, lower
    case), so case and spacing don't matter; duplicates are dropped. Anything else is kept as written:
    `resolve_fix` flags it. The key's case is git's to match (`%(trailers:key=Fixes)` ignores it)."""
    out: list[str] = []
    for item in re.split(r"[,\x1d\n]", str(value or "")):
        v = " ".join(item.split())
        if not v:
            continue
        if COMMIT_NAME.fullmatch(v):
            v = v.lower()
        elif tasks.parse_id(v):
            v = tasks.norm_id(v.lower())
        if v not in out:
            out.append(v)
    return out


@lru_cache(maxsize=4096)
def _commit_of(root: str, name: str) -> str:
    # `name` is a COMMIT_NAME (hexadecimal only: `resolve_fix` checks it), so it can't read as an option;
    # no `--end-of-options`, which `git rev-parse` only accepts from git 2.30.
    r = subprocess.run(["git", "rev-parse", "--verify", "--quiet", f"{name}^{{commit}}"],
                       cwd=root, capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def resolve_fix(value: str, root: Path | None = None) -> dict:
    """One `Fixes:` value as {ref, kind, commit}: `commit` when it is a commit name resolving in the
    repository (`commit` its full name), or naming a commit a rebase rewrote that is gone (`commit` what the
    rewrite map leads to, `worktrees.rewritten`, and `rewritten` true), `task` when it is a task id
    (`<proposal>/<NN>`, whether or not its file is there: a task may be dropped or renamed later), else
    `unresolved` (kept, never dropped)."""
    if COMMIT_NAME.fullmatch(value):
        where = str(root or review.ROOT)
        sha = _commit_of(where, value.lower())
        if sha:
            return {"ref": value, "kind": "commit", "commit": sha}
        sha = worktrees.rewritten(where, value)
        if sha:
            return {"ref": value, "kind": "commit", "commit": sha, "rewritten": True}
    if tasks.parse_id(value):
        return {"ref": tasks.norm_id(value), "kind": "task", "commit": ""}
    return {"ref": value, "kind": "unresolved", "commit": ""}


def fixes_text(resolved: list[dict]) -> str:
    """The values of a commit's `Fixes:` trailer as `discipline trace` shows them, unresolved ones flagged."""
    return ", ".join(f["ref"] + (" (unresolved)" if f["kind"] == "unresolved" else
                                 f" (rebased as {f['commit'][:12]})" if f.get("rewritten") else "") for f in resolved)


def fix_of(t: tasks.Task, views: dict[str, list[dict]] | None = None) -> tuple[bool, list[str]]:
    """Whether a task is a fix task, and what its commit's `Fixes:` trailer names. A fix task names what it
    fixes in its front matter (`fixes:`, those values), or builds an answered assumption or review
    question whose answer changed what was built (`from:`, settled "(changed from what was built)"):
    then it fixes the task that built the guessed option, when the checklist names one (none when it
    doesn't). A task building an answer where nothing was built (a blocking question) fixes nothing.
    `views`: the checklists read so far ({name: `assumption_view`}), when the caller reads many tasks."""
    if t.fixes:
        return True, parse_fixes(",".join(t.fixes))
    parsed = assumptions.parse_ref(t.source) if t.source else None
    if not parsed:
        return False, []
    views = {} if views is None else views
    name, n = parsed
    if name not in views:
        try:
            views[name] = assumption_view(name)
        except (assumptions.AssumptionError, OSError, UnicodeDecodeError):
            views[name] = []
    item = next((i for i in views[name] if i["ref"] == f"{name}#a{n}"), None)
    if not item or item["state"] != "settled" or "(changed from what was built)" not in item.get("settled", ""):
        return False, []
    raised = norm_ref(item.get("task") or "")
    return True, [raised] if raised and raised != norm_ref(t.id) else []


def named(value: str) -> str:
    """The proposal a `Proposal:` trailer value names: `<name>` or `docs/proposals/<name>.md`; "" else."""
    v = value.strip()
    if v.startswith("docs/proposals/") and v.endswith(".md"):
        v = v[len("docs/proposals/"):-3]
    return v if v and "/" not in v else ""


def log(*args: str, pathspec: tuple[str, ...] | list[str] = (), raw: bool = False) -> list[dict]:
    """Commits from `git log <args> [-- pathspec]`, newest first, with their parents, commit time, full
    message, `Task:` and `Proposal:` trailers, `verified`, its `Verified:` line as `verified_value`
    writes it ("" without one), and `fixes`, its `Fixes:` values (`parse_fixes`; [] without one): the
    one reading of trailers (`discipline trace`, the gate's untraced and unstamped commits warnings and
    `discipline review context` all use it). With `raw`, each also
    carries `files`, {path: the blob it left there ("0"*40 when deleted)}, for the paths in `pathspec` (a
    merge lists none); its `parents` are then rewritten to the commits listed (`--parents`)."""
    fmt = ("%x1e%H%x1f%h%x1f%an%x1f%ad%x1f%P%x1f%ct%x1f%s%x1f%(trailers:key=Task,valueonly,separator=%x2C)"
           "%x1f%(trailers:key=Proposal,valueonly,separator=%x2C)%x1f%(trailers:key=Verified,valueonly,separator=%x1d)"
           "%x1f%(trailers:key=Fixes,valueonly,separator=%x2C)%x1f%B%x1f")
    extra = ["--parents", "--raw", "--no-abbrev", "--no-renames", "-z"] if raw else []
    r = subprocess.run(["git", "log", *args, *extra, f"--format={fmt}", "--date=short",
                        *(["--", *pathspec] if pathspec else [])], cwd=review.ROOT, capture_output=True, text=True)
    out = []
    for rec in r.stdout.split("\x1e"):
        parts = rec.split("\x1f")
        if len(parts) < 13:
            continue
        files: dict[str, str] = {}
        tokens = parts[12].split("\0")
        for i, tok in enumerate(tokens[:-1]):
            meta = tok.strip("\n").split()
            if tok.strip("\n").startswith(":") and len(meta) >= 4:
                files[tokens[i + 1]] = meta[3]
        out.append({"sha": parts[0], "short": parts[1], "author": parts[2], "date": parts[3], "parents": parts[4].split(),
                    "time": int(parts[5] or 0), "subject": parts[6], "tasks": _trailers(parts[7]),
                    "proposals": _trailers(parts[8]), "verified": verified_value(parts[9]),
                    "fixes": parse_fixes(parts[10]), "body": parts[11],
                    **({"files": files} if raw else {})})
    return out


@lru_cache(maxsize=2)
def commits(limit: int = 0) -> tuple[dict, ...]:
    """The commits reachable from HEAD (the newest `limit`, or all), newest first, as `log` reads them."""
    return tuple(log(*([f"-{limit}"] if limit else [])))


def request_of(path: Path) -> str:
    """The proposal's request: the text under its "## Request" heading (with or without "(verbatim)")."""
    text = frontmatter.strip(path.read_text(encoding="utf-8", errors="replace"))
    m = re.search(r"^## Request[^\n]*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    return re.sub(r"<!--.*?-->", "", m.group(1), flags=re.S).strip() if m else ""


def settled_lines(name: str) -> dict[int, str]:
    path = assumptions.path_of(name)
    out: dict[int, str] = {}
    if not path.is_file():
        return out
    section = ""
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("## "):
            section = line[3:].strip().lower()
        m = re.match(r"^- A(\d+)\. (.*)$", line)
        if section == "settled" and m:
            out[int(m.group(1))] = m.group(2).strip()
    return out


def assumption_view(name: str) -> list[dict]:
    """Every item of a proposal's checklist: open ones with their state, settled ones with their line."""
    items = []
    path = assumptions.path_of(name)
    if path.is_file():
        for i in assumptions.parse(path)[0]:
            items.append({"ref": f"{name}#a{i.n}", "question": i.question, "state": i.state(), "task": i.task,
                          "built": next((o.text for o in i.options if o.built), ""), "answer": i.answer() if i.ticked else ""})
    for n, line in sorted(settled_lines(name).items()):
        task = re.search(r"\(task ([\w.-]+/\d+)\)", line)
        answer = re.search(r"\(answer task ([\w.-]+/\d+)\)", line)
        items.append({"ref": f"{name}#a{n}", "state": "settled", "settled": line,
                      "decision": (re.search(r"docs/decisions/\S+\.md", line) or [""])[0],
                      "task": task.group(1) if task else "", "answerTask": answer.group(1) if answer else ""})
    return sorted(items, key=lambda x: int(x["ref"].rsplit("#a", 1)[1]))


def norm_ref(ref: str) -> str:
    """A reference in one spelling: `docs/assumptions/x.md#a3` and `x#a3` are both `x#a3`, and a task id
    is `<proposal>/<NN>` (`x/1` is `x/01`), the same spellings `decisions.source_exists` accepts."""
    parsed = assumptions.parse_ref(ref)
    return f"{parsed[0]}#a{parsed[1]}" if parsed else tasks.norm_id(ref)


REVIEW_OUTCOMES = ("fixed", "rejected", "open", "question", "assumed")
# What a trace shows of each commit: `verified` is its `Verified:` line ("" without one), `fixes` its
# `Fixes:` values, each resolved ({ref, kind, commit}; [] without one).
COMMIT_KEYS = ("short", "date", "author", "subject", "verified", "fixes")


def commit_view(c: dict, keys: tuple[str, ...] = COMMIT_KEYS) -> dict:
    """A commit as a trace shows it: `keys` of what `log` read, its `Fixes:` values resolved."""
    return {k: [resolve_fix(f) for f in c["fixes"]] if k == "fixes" else c[k] for k in keys}


def review_of(t: tasks.Task) -> list[dict]:
    """Review outcomes recorded for the task's units since it was built."""
    since = tasks.stamp_ms(t.built) if t.built else None
    if since is None:
        return []
    return [{"status": h["status"], "lens": h.get("lens"), "severity": h.get("severity"), "file": h.get("file"),
             "title": h.get("title")}
            for h in review.history() if h.get("unit") in t.units and h.get("at", 0) >= since and h["status"] in REVIEW_OUTCOMES]


def task_view(t: tasks.Task, rows: list[dict]) -> dict:
    """A task as a trace shows it. `base` is what it started from (a snapshot tree; a commit a rebase rewrote and
    that is gone reads as the commit the rewrite map leads to, with `baseWas` the recorded one)."""
    return {"id": t.id, "title": t.title, "state": tasks.state(t, rows), "owns": t.owns, "units": t.units,
            "built": t.built, "from": t.source, "base": t.base, **({"baseWas": t.base_was} if t.base_was else {}),
            "commits": [commit_view(c) for c in commits() if t.id in c["tasks"]],
            "review": review_of(t)}


def proposal_view(name: str, only: str | None = None) -> dict:
    path = review.ROOT / "docs" / "proposals" / f"{name}.md"
    if not path.is_file():
        raise TraceError(f"no proposal docs/proposals/{name}.md")
    meta = frontmatter.read(path.read_text(encoding="utf-8", errors="replace"))
    all_ts = [t for t in tasks.all_tasks() if t.id.split("/")[0] == name]
    only = norm_ref(only) if only else only
    ts = [t for t in all_ts if not only or norm_ref(t.id) == only]
    rows = review.read_jsonl(review.LEDGER)
    items = assumption_view(name)
    # A task that builds an answer from another checklist (general.md) shows that item too.
    source = norm_ref(next((t.source for t in all_ts if norm_ref(t.id) == only), "")) if only else ""
    other = assumptions.parse_ref(source)
    if other and other[0] != name:
        items += [i for i in assumption_view(other[0]) if i["ref"] == source]
    refs = {path.relative_to(review.ROOT).as_posix()} | {norm_ref(t.id) for t in all_ts} | {i["ref"] for i in items}
    listed = {Path(d).name for d in frontmatter.as_list(meta.get("decisions"))}
    decided = [e for e in decisions.entries() if norm_ref(e.source) in refs or e.file in listed
               or any(e.file in (i.get("decision") or "") for i in items)]
    if only:
        # The task's own items: those it raised, the answer it builds (`from:`, and the settled line's
        # "answer task"), and the decisions on them.

        def mine(i: dict) -> bool:
            return only in (norm_ref(i.get("task") or ""), norm_ref(i.get("answerTask") or "")) \
                or bool(source and i["ref"] == source)
        decided = [e for e in decided if norm_ref(e.source) == only or any(norm_ref(e.source) == i["ref"] and mine(i) for i in items)]
        items = [i for i in items if mine(i)]
    return {"proposal": {"name": name, "title": str(meta.get("title") or name), "status": str(meta.get("status") or ""),
                         "file": path.relative_to(review.ROOT).as_posix(), "request": request_of(path)},
            "decisions": [{"file": f"docs/decisions/{e.file}", "title": e.title, "kind": e.kind, "by": e.who(),
                           "from": e.source, "superseded": e.superseded} for e in decided],
            "tasks": [task_view(t, rows) for t in ts],
            "assumptions": items,
            "otherCommits": [commit_view(c) for c in commits()
                             if name in {named(v) for v in c["proposals"]} and not c["tasks"]] if not only else []}


def trace(ref: str) -> dict:
    ref = ref.strip()
    item = assumptions.parse_ref(ref)
    if item:
        return assumption_trace(*item)
    task = tasks.parse_id(ref)
    if task and (review.ROOT / "docs" / "tasks" / task[0]).is_dir():
        view = proposal_view(task[0], only=ref)
        if not view["tasks"]:
            raise TraceError(f"no task {ref}")
        view["kind"] = "task"
        return view
    name = Path(ref).stem if ref.startswith("docs/proposals/") else ref
    if (review.ROOT / "docs" / "proposals" / f"{name}.md").is_file() and "/" not in name:
        view = proposal_view(name)
        view["kind"] = "proposal"
        return view
    return file_view(ref)


def assumption_trace(name: str, n: int) -> dict:
    """One assumption, wherever its decision and its task are (a question in general.md has its task
    under whichever proposal the answer was built in)."""
    ref = f"{name}#a{n}"
    item = next((i for i in assumption_view(name) if i["ref"] == ref), None)
    if item is None:
        raise TraceError(f"no assumption {ref}")
    decided = [e for e in decisions.entries() if norm_ref(e.source) == ref or f"docs/decisions/{e.file}" == item.get("decision")]
    rows = review.read_jsonl(review.LEDGER)
    its = {norm_ref(item.get("task") or ""), norm_ref(item.get("answerTask") or "")} - {""}
    made = [t for t in tasks.all_tasks() if norm_ref(t.source) == ref or norm_ref(t.id) in its]
    prop = review.ROOT / "docs" / "proposals" / f"{name}.md"
    proposal = None
    if name != assumptions.GENERAL and prop.is_file():
        meta = frontmatter.read(prop.read_text(encoding="utf-8", errors="replace"))
        proposal = {"name": name, "title": str(meta.get("title") or name), "status": str(meta.get("status") or ""),
                    "file": prop.relative_to(review.ROOT).as_posix(), "request": request_of(prop)}
    return {"kind": "assumption", "proposal": proposal, "assumptions": [item],
            "decisions": [{"file": f"docs/decisions/{e.file}", "title": e.title, "kind": e.kind, "by": e.who(),
                           "from": e.source, "superseded": e.superseded} for e in decided],
            "tasks": [task_view(t, rows) for t in made], "otherCommits": []}


def file_view(path: str) -> dict:
    rel = path.removeprefix("./")
    r = subprocess.run(["git", "log", "--format=%H", "--follow", "--", rel], cwd=review.ROOT, capture_output=True, text=True)
    shas = [s for s in r.stdout.split() if s]
    if not shas and not (review.ROOT / rel).exists():
        raise TraceError(ref_kind_hint(path))
    by_sha = {c["sha"]: c for c in commits()}
    touched = [by_sha[s] for s in shas if s in by_sha]
    task_ids = []
    for c in touched:
        task_ids += [t for t in c["tasks"] if t not in task_ids]
    traced = []
    for tid in task_ids:
        try:
            traced.append(proposal_view(tid.split("/")[0], only=tid))
        except TraceError:
            continue
    return {"kind": "file", "file": rel,
            "commits": [commit_view(c, (*COMMIT_KEYS, "tasks")) for c in touched],
            "untraced": [c["short"] for c in touched if not c["tasks"]],
            "traces": traced}


# ---------------------------------------------------------------- why a review unit changed

# The bounds of `discipline review context` (docs/proposals/gate-speed.md §3.5), so a long-unreviewed unit
# doesn't flood the reviewers' prompts: the most recent tasks and commits, and briefs and messages cut.
CONTEXT_MAX = 10
BRIEF_LINES = 60
COMMITS_SCANNED = 200  # commits since the last review looked at for ones that explain a change


def last_review(unit: str) -> tuple[int, str]:
    """(when the unit was last reviewed in ms, the tree it was marked at or ""): its latest row in
    trees.jsonl, else its latest review in the ledger (a requeue isn't one); (0, "") when never."""
    trees = [r for r in review.read_jsonl(review.TREES) if r.get("unit") == unit and r.get("tree")]
    if trees:
        return int(trees[-1].get("at") or 0), trees[-1]["tree"]
    rows = [r for r in review.read_jsonl(review.LEDGER) if r.get("unit") == unit and not r.get("requeue")]
    return (int(rows[-1].get("at") or 0), "") if rows else (0, "")


def _cut(text: str, limit: int = BRIEF_LINES) -> str:
    lines = text.strip("\n").splitlines()
    if len(lines) <= limit:
        return "\n".join(lines)
    return "\n".join(lines[:limit] + [f"… ({len(lines) - limit} more lines)"])


def task_brief(t: tasks.Task) -> str:
    """The text under a task's "## Brief" heading, its HTML comments left out, cut at BRIEF_LINES lines."""
    try:
        text = frontmatter.strip(t.path.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return ""
    m = re.search(r"^## Brief[^\n]*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    return _cut(re.sub(r"<!--.*?-->", "", m.group(1), flags=re.S).strip()) if m else ""


def _proposal_ref(ref: str) -> dict:
    """A proposal named by a path or a name, as {path, title} (the title "" when the file is missing)."""
    name = Path(ref.strip()).stem
    path = review.ROOT / "docs" / "proposals" / f"{name}.md"
    title = ""
    if path.is_file():
        title = str(frontmatter.read(path.read_text(encoding="utf-8", errors="replace")).get("title") or name)
    return {"path": f"docs/proposals/{name}.md", "title": title}


def _task_assumptions(tid: str, views: dict[str, list[dict]]) -> list[dict]:
    """The items of every checklist raised in task `tid` (open and settled)."""
    out = []
    for name in [p.stem for p in assumptions.checklists()]:
        if name not in views:
            try:
                views[name] = assumption_view(name)
            except assumptions.AssumptionError:
                views[name] = []
        out += [{k: i.get(k, "") for k in ("ref", "state", "question", "built", "answer", "settled")}
                for i in views[name] if norm_ref(i.get("task") or "") == norm_ref(tid)]
    return out


def _git_lines(*args: str) -> str:
    r = subprocess.run(["git", *args], cwd=review.ROOT, capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else ""


def _paths(out: str) -> list[str]:
    return sorted({p for p in out.split("\0") if p})


@lru_cache(maxsize=1024)
def _tree_diff(a: str, b: str) -> frozenset[str]:
    """The paths that differ between two trees (both exist; trees never change, so this is cached)."""
    return frozenset(_paths(_git_lines("diff", "--name-only", "-z", "--no-renames", a, b)))


def _has_trees(t: tasks.Task) -> bool:
    """Whether the trees a task started and was verified at are both recorded and still exist."""
    return bool(t.base and t.built_tree and review.tree_exists(t.base) and review.tree_exists(t.built_tree))


def _blobs(tree: str, paths: set[str]) -> dict[str, str]:
    """{path: its blob in `tree`} for `paths`, "0"*40 for a path the tree doesn't have."""
    out = dict.fromkeys(paths, "0" * 40)
    if paths:
        for entry in _git_lines("ls-tree", "-r", "-z", "--full-tree", tree, "--", *sorted(paths)).split("\0"):
            meta, _, path = entry.partition("\t")
            if path in out and len(meta.split()) >= 3:
                out[path] = meta.split()[2]
    return out


def _since_review(commits_in: list[dict], changed: set[str], reviewed: dict[str, str], since: int) -> dict[str, set[str]]:
    """{path: the shas of the commits that changed it after the review}, for each path of `changed`. A
    commit that left a path as it was reviewed, and every commit before it (its ancestors among those
    listed), came before the review, whatever its date: a branch merged since keeps its earlier dates.
    When no listed commit left the path as reviewed (the review saw an edit never committed as such, or
    a conflict resolved in a merge, which lists no files), the review's time `since` (ms) decides."""
    parents = {c["sha"]: c["parents"] for c in commits_in}
    out: dict[str, set[str]] = {}
    for p in changed:
        touching = [c for c in commits_in if p in c["files"]]
        before: set[str] = set()
        stack = [c["sha"] for c in touching if c["files"][p] == reviewed[p]]
        if not stack:
            out[p] = {c["sha"] for c in touching if c["time"] * 1000 >= since - 999}
            continue
        while stack:
            sha = stack.pop()
            if sha not in before:
                before.add(sha)
                stack += [x for x in parents.get(sha, []) if x in parents]
        out[p] = {c["sha"] for c in touching if c["sha"] not in before and c["files"][p] != reviewed[p]}
    return out


def review_context(unit_id: str, all_tasks: list[tasks.Task] | None = None, now: str = "",
                   checks_edited: list[str] | None = None) -> dict:
    """Why the unit changed since its last review (docs/proposals/gate-speed.md §3.5): the tasks built into
    it since then, the commits that changed its files where no such task did, its uncommitted changes, and
    for a never-reviewed unit the proposals whose tasks own its paths. Read-only but for the snapshot tree
    (`now`, taken when not given). Raises KeyError for an unknown unit.

    When the tree the unit was reviewed at still exists, what changed is what differs from it, whatever
    the dates (work merged from a branch keeps its earlier ones): a task is listed when the current
    content of a changed file is what the task built, and a commit when it changed a file after the
    review. A file is explained by a task only while it still holds what the task built (a later hand
    edit is listed); a task with no recorded trees falls back to its owned paths. When that tree is gone,
    the commits and tasks dated after the review are used.

    `checksEdited` lists the checks the unit's change edits (`review.checks_edited` against the tree its
    checks come from: `checks_edited` when the caller worked it out), which judge it as they were before."""
    unit = next((u for u in review.UNITS["units"] if u["id"] == unit_id), None)
    if unit is None:
        raise KeyError(unit_id)
    since, tree = last_review(unit_id)
    all_tasks = tasks.all_tasks() if all_tasks is None else all_tasks
    by_id = {t.id: t for t in all_tasks}
    # The unit's own files: a lens's context files (a contract) changed for reasons of their own.
    spec = review.diff_pathspec(unit, with_context=False)
    commits_out: list[dict] = []
    uncommitted: list[str] = []
    more_commits = 0
    built: list[tasks.Task] = []
    if since:
        now = now or review.snapshot_tree()
        tree_ok = bool(tree) and review.tree_exists(tree)
        changed = set(_paths(_git_lines("diff", "--name-only", "-z", "--no-renames", tree, now, "--", *spec))) if tree_ok else None
        candidates = [t for t in all_tasks if not t.error and t.status == "built"
                      and (unit_id in t.units or unit_id in tasks.units_of(t.owns))]
        # The files each task changed, from the trees it started and was verified at (None without them),
        # and those it explains: the ones that still hold what it built (its owned paths without trees).
        made = {t.id: set(_tree_diff(t.base, t.built_tree)) if _has_trees(t) else None for t in candidates}
        explains = {t.id: None if made[t.id] is None else made[t.id] - _tree_diff(t.built_tree, now) for t in candidates}

        def by_task(t: tasks.Task, path: str) -> bool:
            e = explains[t.id]
            return path in e if e is not None else tasks.owned(path, t.owns)

        after = {t.id for t in candidates if tasks.stamp_ms(t.built) > since}
        if changed is not None:
            # Explaining a file changed since the review, or built after it into a file changed since.
            built = [t for t in candidates if any(by_task(t, p) for p in changed)
                     or (t.id in after and (made[t.id] is None or made[t.id] & changed))]
        else:
            built = [t for t in candidates if t.id in after]

        def covered(path: str) -> bool:
            return any(by_task(t, path) for t in built)

        if changed is not None:
            scanned = log(f"--max-count={COMMITS_SCANNED}", "--topo-order", pathspec=spec, raw=True)
            open_paths = {p for p in changed if not covered(p)}
            later = _since_review(scanned, open_paths, _blobs(tree, open_paths), since)
            kept = [(c, sorted(p for p in c["files"] if c["sha"] in later.get(p, ()))) for c in scanned]
        else:
            scanned = log(f"--max-count={COMMITS_SCANNED}", "--topo-order", f"--since=@{since // 1000}", pathspec=spec, raw=True)
            kept = [(c, sorted(p for p in c["files"] if not covered(p))) for c in scanned if c["time"] * 1000 >= since - 999]
        kept = [(c, files) for c, files in kept if files]
        more_commits = max(0, len(kept) - CONTEXT_MAX)
        named_ids: list[str] = []
        for c, files in kept[:CONTEXT_MAX]:
            named = [tasks.norm_id(x) for x in c["tasks"]]
            named_ids += named
            commits_out.append({
                "short": c["short"], "date": c["date"], "files": files, "message": _cut(c["body"]),
                "tasks": [{"id": x, "title": by_id[x].title if x in by_id else "",
                           "proposal": _proposal_ref(by_id[x].proposal) if x in by_id and by_id[x].proposal else None}
                          for x in named],
                "proposals": [_proposal_ref(x) for x in c["proposals"]]})
        # A built task a listed commit names is part of why, too.
        listed = {t.id for t in built}
        built += [t for t in candidates if t.id in named_ids and t.id not in listed]
        status = _git_lines("status", "--porcelain=v1", "-z", "--untracked-files=all", "--no-renames", "--", *spec)
        uncommitted = sorted({e[3:] for e in status.split("\0") if len(e) > 3
                              and (changed is None or e[3:] in changed) and not covered(e[3:])})
    built.sort(key=lambda t: tasks.stamp_ms(t.built), reverse=True)
    shown = built[:CONTEXT_MAX]
    views: dict[str, list[dict]] = {}
    task_rows = [{"id": t.id, "title": t.title, "built": t.built, "brief": task_brief(t), "acceptance": t.acceptance,
                  "proposal": _proposal_ref(t.proposal) if t.proposal else None,
                  "assumptions": _task_assumptions(t.id, views)} for t in shown]
    proposals_out: list[dict] = []
    if not since:
        seen: list[str] = []
        for t in all_tasks:
            if t.error or t.status == "dropped" or not t.proposal or t.proposal in seen:
                continue
            if unit_id in t.units or unit_id in tasks.units_of(t.owns):
                seen.append(t.proposal)
        proposals_out = [_proposal_ref(p) for p in seen[:CONTEXT_MAX]]
    if checks_edited is None:
        checks_edited = review.checks_edited(review.unit_checks_base(unit_id), unit_id)
    return {"unit": unit_id, "reviewed": bool(since), "since": since, "tasks": task_rows,
            "moreTasks": len(built) - len(shown), "commits": commits_out, "moreCommits": more_commits,
            "uncommitted": uncommitted, "proposals": proposals_out, "checksEdited": list(checks_edited)}


def _when(ms: int) -> str:
    return time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(ms / 1000))


def _indent(text: str) -> list[str]:
    return ["    " + line if line else "" for line in text.splitlines()]


def context_markdown(ctx: dict) -> str:
    """The context as the reviewers read it under "Why this changed"; "" when nothing is known."""
    edited = ctx.get("checksEdited") or []
    if not (ctx["tasks"] or ctx["commits"] or ctx["uncommitted"] or ctx["proposals"] or edited):
        return ""
    out = [f"Changes to unit {ctx['unit']} since its last review ({_when(ctx['since'])}):" if ctx["reviewed"]
           else f"Unit {ctx['unit']} has never been reviewed."]
    for t in ctx["tasks"]:
        out += ["", f"Task {t['id']}: {t['title']} (built {t['built']})"]
        if t["proposal"]:
            out.append(f"  Proposal: {t['proposal']['title'] or '(missing)'} ({t['proposal']['path']})")
        out.append(f"  Acceptance: {', '.join(t['acceptance']) or '(none named)'}")
        out += ["  Brief:", *(_indent(t["brief"]) or ["    (empty)"])]
        if t["assumptions"]:
            out.append("  Assumptions its builder listed (built on purpose, for people to confirm; don't raise them again):")
            for a in t["assumptions"]:
                what = a["settled"] if a["state"] == "settled" else f"{a['question']} Built: {a['built'] or 'nothing'}" + (
                    f"; answered: {a['answer']}" if a.get("answer") else "")
                out.append(f"  - {a['ref']} ({a['state']}): {what}")
    if ctx["moreTasks"]:
        out += ["", f"({ctx['moreTasks']} older tasks not listed)"]
    if ctx["commits"]:
        out += ["", "Commits that changed files no task above covers:"]
    for c in ctx["commits"]:
        names = [f"task {x['id']}" + (f" ({x['title']})" if x["title"] else "") for x in c["tasks"]]
        names += [f"proposal {p['title'] or '(missing)'} ({p['path']})" for p in c["proposals"]]
        out += ["", f"Commit {c['short']} ({c['date']}), files {', '.join(c['files'])}",
                "  " + ("Names " + "; ".join(names) if names else "No `Task:` or `Proposal:` trailer."),
                "  Message:", *_indent(c["message"])]
    if ctx["moreCommits"]:
        out += ["", f"({ctx['moreCommits']} older commits not listed)"]
    if ctx["uncommitted"]:
        out += ["", "Uncommitted changes, no reason recorded: " + ", ".join(ctx["uncommitted"])]
    if ctx["proposals"]:
        out += ["", "Proposals whose tasks own its paths:"] + [f"- {p['title'] or '(missing)'} ({p['path']})" for p in ctx["proposals"]]
    if edited:
        out += ["", f"This change edits the checks themselves: {', '.join(edited)}. It is judged by them as they "
                "were before it (`discipline review checklist <lens> --unit <unit>` and `discipline review specifics "
                "--unit <unit>` print those); the edited ones apply from the next change. A check made weaker, or "
                "bent to let this change pass, is worth a finding."]
    return "\n".join(out) + "\n"


def ref_kind_hint(ref: str) -> str:
    return (f"{ref}: not a proposal (docs/proposals/<name>.md), a task (<proposal>/<NN>), an assumption "
            "(<proposal>#aN) or a file in the repository's history")


# ---------------------------------------------------------------- Markdown

def _stamp(c: dict) -> str:
    """How a commit says it was verified: its `Verified:` line, or that it has none; then what it fixes,
    when it has a `Fixes:` trailer."""
    stamp = f"Verified: {c['verified']}" if c.get("verified") else "no `Verified:` line"
    return stamp + (f"; Fixes: {fixes_text(c['fixes'])}" if c.get("fixes") else "")


def _task_md(t: dict) -> list[str]:
    out = [f"### Task {t['id']}: {t['title']} ({t['state']})", ""]
    if t["from"]:
        out.append(f"- Builds the answer to {t['from']}")
    out.append(f"- Owns: {', '.join(t['owns']) or '(nothing)'}; units: {', '.join(t['units']) or '(none yet)'}")
    if t.get("baseWas"):
        out.append(f"- Base: `{t['base'][:12]}`, rebased from `{t['baseWas'][:12]}` (the rewrite map)")
    out.append("- Commits: " + ("; ".join(f"`{c['short']}` {c['date']} {c['subject']} ({c['author']}; {_stamp(c)})"
                                          for c in t["commits"]) or "none with its `Task:` trailer"))
    if t["review"]:
        out.append("- Review since it was built:")
        out += [f"  - {r['status']}: ({r['lens']}{'/' + r['severity'] if r['severity'] else ''}) {r['title']} ({r['file']})" for r in t["review"]]
    else:
        out.append("- Review since it was built: nothing recorded" if t["built"] else "- Not built yet")
    return out + [""]


def markdown(view: dict) -> str:
    if view["kind"] == "file":
        out = [f"# Trace: {view['file']}", ""]
        out.append("Commits that changed it: " + (", ".join(f"`{c['short']}` ({', '.join(c['tasks']) or 'no task'}; {_stamp(c)})"
                                                         for c in view["commits"]) or "none"))
        if view["untraced"]:
            out.append(f"Commits without a `Task:` trailer (not traceable to a task): {', '.join(view['untraced'])}")
        out.append("")
        for sub in view["traces"]:
            out += markdown({**sub, "kind": "task"}).splitlines()[1:]
        return "\n".join(out).rstrip() + "\n"
    p = view.get("proposal")
    if view["kind"] == "task":
        head = f"Task {view['tasks'][0]['id']}"
    elif view["kind"] == "assumption":
        head = f"Assumption {view['assumptions'][0]['ref']}"
    else:
        head = f"Proposal {p['name']}: {p['title']}"
    out = [f"# Trace: {head}", ""]
    if p:
        out += [f"## Request ({p['file']}, {p['status']})", "", p["request"] or "(no quoted request)", ""]
    if view["assumptions"]:
        out += ["## Assumptions", ""]
        for i in view["assumptions"]:
            if i["state"] == "settled":
                out.append(f"- {i['ref']}: {i['settled']}")
            else:
                out.append(f"- {i['ref']} ({i['state']}): {i['question']} Built: {i['built'] or 'nothing'}"
                           + (f"; answered: {i['answer']}" if i.get("answer") else ""))
        out.append("")
    if view["decisions"]:
        out += ["## Decisions", ""]
        out += [f"- [{d['title']}]({d['file']}) ({d['kind']}, {d['by']}{', from ' + d['from'] if d['from'] else ''})"
                + (" (superseded)" if d["superseded"] else "") for d in view["decisions"]]
        out.append("")
    if view["tasks"]:
        out += ["## Tasks", ""]
        for t in view["tasks"]:
            out += _task_md(t)
    if view.get("otherCommits"):
        out += ["## Other commits naming the proposal", ""]
        out += [f"- `{c['short']}` {c['date']} {c['subject']} ({_stamp(c)})" for c in view["otherCommits"]] + [""]
    return "\n".join(out).rstrip() + "\n"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="discipline trace", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("ref", help="a proposal, a task (<proposal>/<NN>), an assumption (<proposal>#aN) or a file")
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    try:
        view = trace(a.ref)
    except TraceError as e:
        print(str(e), file=sys.stderr)
        return 2
    print(json.dumps(view, indent=1) if a.json else markdown(view), end="" if not a.json else "\n")
    return 0
