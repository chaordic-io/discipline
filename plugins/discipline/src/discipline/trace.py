"""How and why something was built: `discipline trace <proposal | task | assumption | file> [--json]`.

    discipline trace invoicing            a proposal: the request, its decisions, each task with its
                                          commits and review outcomes, its assumptions and answers
    discipline trace invoicing/02         one task (and its proposal's request)
    discipline trace invoicing#a3         one assumption: the question, the answer, the decision, the task
    discipline trace src/billing/x.py     a file: the commits that changed it, then their tasks

Everything comes from the records and git, nothing is stored for it: proposals, decisions (their
`from:` and the proposal's `decisions:`), tasks, the assumption checklists, the review history, and the
`Task:` / `Proposal:` trailers commits carry. A commit without trailers is listed for a file, but can't
be tied to a task.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

from . import assumptions, decisions, frontmatter, review, tasks


class TraceError(ValueError):
    pass


@lru_cache(maxsize=2)
def commits(limit: int = 0) -> tuple[dict, ...]:
    """The commits reachable from HEAD (the newest `limit`, or all) with their parents and their `Task:`
    and `Proposal:` trailers, newest first: the one reading of trailers (`discipline trace` and the gate's
    untraced-commits warning both use it)."""
    fmt = ("%H%x1f%h%x1f%an%x1f%ad%x1f%P%x1f%s%x1f%(trailers:key=Task,valueonly,separator=%x2C)"
           "%x1f%(trailers:key=Proposal,valueonly,separator=%x2C)%x1e")
    r = subprocess.run(["git", "log", *([f"-{limit}"] if limit else []), f"--format={fmt}", "--date=short"],
                       cwd=review.ROOT, capture_output=True, text=True)
    out = []
    for rec in r.stdout.split("\x1e"):
        parts = rec.strip("\n").split("\x1f")
        if len(parts) < 8:
            continue
        split = lambda v: [x.strip() for x in v.split(",") if x.strip()]  # noqa: E731
        out.append({"sha": parts[0], "short": parts[1], "author": parts[2], "date": parts[3], "parents": parts[4].split(),
                    "subject": parts[5], "tasks": split(parts[6]), "proposals": split(parts[7])})
    return tuple(out)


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


def review_of(t: tasks.Task) -> list[dict]:
    """Review outcomes recorded for the task's units since it was built."""
    since = tasks.stamp_ms(t.built) if t.built else None
    if since is None:
        return []
    return [{"status": h["status"], "lens": h.get("lens"), "severity": h.get("severity"), "file": h.get("file"),
             "title": h.get("title")}
            for h in review.history() if h.get("unit") in t.units and h.get("at", 0) >= since and h["status"] in REVIEW_OUTCOMES]


def task_view(t: tasks.Task, rows: list[dict]) -> dict:
    return {"id": t.id, "title": t.title, "state": tasks.state(t, rows), "owns": t.owns, "units": t.units,
            "built": t.built, "from": t.source,
            "commits": [{k: c[k] for k in ("short", "date", "author", "subject")} for c in commits() if t.id in c["tasks"]],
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
            "otherCommits": [{k: c[k] for k in ("short", "date", "author", "subject")} for c in commits()
                             if name in c["proposals"] and not c["tasks"]] if not only else []}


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
            "commits": [{k: c[k] for k in ("short", "date", "author", "subject", "tasks")} for c in touched],
            "untraced": [c["short"] for c in touched if not c["tasks"]],
            "traces": traced}


def ref_kind_hint(ref: str) -> str:
    return (f"{ref}: not a proposal (docs/proposals/<name>.md), a task (<proposal>/<NN>), an assumption "
            "(<proposal>#aN) or a file in the repository's history")


# ---------------------------------------------------------------- Markdown

def _task_md(t: dict) -> list[str]:
    out = [f"### Task {t['id']}: {t['title']} ({t['state']})", ""]
    if t["from"]:
        out.append(f"- Builds the answer to {t['from']}")
    out.append(f"- Owns: {', '.join(t['owns']) or '(nothing)'}; units: {', '.join(t['units']) or '(none yet)'}")
    out.append("- Commits: " + ("; ".join(f"`{c['short']}` {c['date']} {c['subject']} ({c['author']})" for c in t["commits"])
                                or "none with its `Task:` trailer"))
    if t["review"]:
        out.append("- Review since it was built:")
        out += [f"  - {r['status']}: ({r['lens']}{'/' + r['severity'] if r['severity'] else ''}) {r['title']} ({r['file']})" for r in t["review"]]
    else:
        out.append("- Review since it was built: nothing recorded" if t["built"] else "- Not built yet")
    return out + [""]


def markdown(view: dict) -> str:
    if view["kind"] == "file":
        out = [f"# Trace: {view['file']}", ""]
        out.append("Commits that changed it: " + (", ".join(f"`{c['short']}` ({', '.join(c['tasks']) or 'no task'})"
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
        out += [f"- `{c['short']}` {c['date']} {c['subject']}" for c in view["otherCommits"]] + [""]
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
