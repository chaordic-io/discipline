"""Proposals: what is proposed, accepted and built, and recording a person's acceptance.

    discipline proposals list [--json]
                                      every proposal with its status, who accepted it and when, whether
                                      it was returned, its task count and whether its structure is complete
    discipline proposals accept NAME --by PERSON [--by PERSON ...]
                                      record a person's acceptance: `status: accepted`, `accepted-by`,
                                      `accepted` (today) in the front matter and a line under "Q-a.
                                      Answers"; the rest of the file is kept byte for byte. It doesn't
                                      commit: it prints the commit to make, on its own, with `Proposal:`
                                      and `Accepted-by:` trailers
    discipline proposals return NAME --reason TEXT [--reason TEXT ...] [--question TEXT ...]
                                      [--check substance|structure]
                                      send an accepted proposal back to its author: `status: proposal`,
                                      `returned` (today), `accepted-by` kept, and a "## Returned (<date>)"
                                      section with the check it failed, a bullet per reason ("<section
                                      or build step>: <what is missing>"), then the numbered questions.
                                      It doesn't commit: it prints the commit to make, on its own, with a
                                      `Proposal:` trailer

A proposal is a file `docs/proposals/<name>.md` (TEMPLATE.md is the template, never a proposal); NAME is
`<name>`, `<name>.md` or the path. An agent runs `accept` only when a person says they accept, naming them
(docs/proposals/accept-to-build.md §3.1).

Accepting refuses unless the status is `proposal`, and refuses a proposal whose structure is incomplete:
its Request, Purpose fit, Design (a heading starting "3" or containing "Design") and Build steps sections
must have something besides HTML comments and blank lines, and Build steps at least one table row or
numbered item whose step text is filled (§3.5 "Structure"). A missing section counts as empty.

The answers line reads "Accepted by <people>, <date>.", followed by " Recommendations accepted." when a
question numbered N in "Q." isn't mentioned in "Q-a." as `QN` (or within a range `Qa to Qb`, `Qa-Qb`),
and Q-a doesn't already say "Recommendations accepted": accepting takes the recommended answer to every
question not answered otherwise (§Q 4).

What the build loop may slice (§3.2), read by `discipline build plan` (`toSlice`, `skipped`) and
`discipline check` (warnings, §3.4, §3.5): an accepted proposal without task files is sliceable when
`accepted-by` names someone, its file is committed (`git status --porcelain -- <file>` empty), its
structure is complete, and no commit with a `Proposal: <name>` (or `docs/proposals/<name>.md`) trailer
changed a path outside the records (docs/, .agents/, .claude/): its acceptance, return and task commits
change records only. Otherwise it is skipped with the first reason that holds.

Returning (§3.5, the slicing agent's substance check in /discipline:tasks) refuses unless the status is
`accepted`, and refuses a proposal that has task files already (its failing steps become `--draft` tasks
instead). The section goes before "Built" (or at the end); an earlier return's section is kept. Accepting
again removes `returned` and keeps the sections, as history.
"""
from __future__ import annotations

import argparse
import datetime as dt
import difflib
import json
import os
import re
import shlex
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import frontmatter, paths, review, trace

DIR = review.ROOT / "docs" / "proposals"
TASKS = review.ROOT / "docs" / "tasks"
TEMPLATE = "TEMPLATE.md"
STATUSES = ("proposal", "accepted", "building", "built", "dropped")

REFUSALS = {
    "accepted": "is accepted already{by}: nothing to record",
    "building": "is accepted{by} and being built: nothing to record",
    "built": "is built: a change to it is a new proposal",
    "dropped": "is dropped: dropping and reviving a proposal are a person's decisions; "
               "a person sets `status: proposal` again before it can be accepted",
}

_COMMENT = re.compile(r"<!--.*?(?:-->|\Z)", re.S)
_NUMBERED = re.compile(r"^\s*\d+[.)]\s+\S")
_QUESTION = re.compile(r"^(\d+)[.)]\s+\S")
_RANGE = re.compile(r"\bQ(\d+)\s*(?:to|-|–|—)\s*Q?(\d+)\b")
_ONE = re.compile(r"\bQ(\d+)\b")


class ProposalError(ValueError):
    pass


# ---- reading ----------------------------------------------------------------------------------------

def sections(body: str) -> list[tuple[str, str]]:
    """The body's level-2 sections, (heading text, content up to the next level-2 heading), in order.
    A `## ` line inside a fenced code block is not a heading."""
    out: list[tuple[str, list[str]]] = []
    fenced = False
    for line in body.splitlines(keepends=True):
        if frontmatter.FENCE.match(line):
            fenced = not fenced
        if not fenced and line.startswith("## "):
            out.append((line[3:].strip(), []))
        elif out:
            out[-1][1].append(line)
    return [(h, "".join(c)) for h, c in out]


def _visible(text: str) -> str:
    """The text without HTML comments (an unclosed one runs to the end)."""
    return _COMMENT.sub("", text)


def _filled(text: str) -> bool:
    return bool(_visible(text).strip())


def _bare(heading: str) -> str:
    """A heading without its leading number ("6. Build steps" -> "Build steps")."""
    return re.sub(r"^\d+(\.\d+)*\.?\s*", "", heading)


REQUIRED = {
    "Request": lambda h: _bare(h).lower().startswith("request"),
    "Purpose fit": lambda h: "purpose fit" in h.lower(),
    "Design": lambda h: h.startswith("3") or "design" in h.lower(),
    "Build steps": lambda h: "build steps" in h.lower(),
}


def _cells(row: str) -> list[str]:
    row = row.strip()
    return [c.strip() for c in row.strip("|").split("|")] if row.startswith("|") else []


def _has_step(text: str) -> bool:
    """Build steps has a table row whose step is filled (the "Step" column, or else any cell but a
    leading number), or a numbered item with text."""
    lines = _visible(text).splitlines()
    header: list[str] | None = None
    for line in lines:
        cells = _cells(line)
        if not cells:
            header = None  # a table ends at the first line that isn't a row
            if _NUMBERED.match(line):
                return True
            continue
        if header is None:
            header = [c.lower() for c in cells]
            continue
        if all(re.fullmatch(r":?-+:?", c) for c in cells if c):  # the separator row
            continue
        step = next((i for i, h in enumerate(header) if h.startswith("step")), None)
        if step is not None:
            if step < len(cells) and cells[step]:
                return True
        elif any(c for c in cells[1 if cells and re.fullmatch(r"\d*", cells[0]) else 0:]):
            return True
    return False


def structure(text: str) -> list[str]:
    """The required sections that are empty or missing, in order; [] when the structure is complete."""
    found = sections(frontmatter.strip(text))
    missing = []
    for name, matches in REQUIRED.items():
        content = next((c for h, c in found if matches(h)), None)
        if content is None or not _filled(content) or (name == "Build steps" and not _has_step(content)):
            missing.append(name)
    return missing


@dataclass
class Proposal:
    name: str
    file: str
    title: str = ""
    status: str = ""
    accepted_by: list[str] = field(default_factory=list)
    accepted: str = ""
    returned: str = ""
    returned_why: str = ""  # the first reason of its latest "Returned" section
    tasks: int = 0
    missing: list[str] = field(default_factory=list)  # the required sections that are empty
    error: str = ""

    @property
    def complete(self) -> bool:
        return not self.missing and not self.error

    def as_json(self) -> dict:
        d = asdict(self)
        d["acceptedBy"] = d.pop("accepted_by")
        d["returnedWhy"] = d.pop("returned_why")
        d["proposal"] = d.pop("name")
        d["complete"] = self.complete
        return d


def _rel(path: Path) -> str:
    return path.relative_to(review.ROOT).as_posix() if path.is_relative_to(review.ROOT) else str(path)


def task_count(name: str, tasks_dir: Path | None = None) -> int:
    """The task files under docs/tasks/<name>/, counted as `discipline tasks` counts them."""
    from .tasks import NAME  # noqa: PLC0415 -- command modules import each other lazily
    d = (tasks_dir or TASKS) / name
    return sum(1 for p in d.iterdir() if p.is_file() and NAME.match(p.name)) if d.is_dir() else 0


def _one(meta: dict, key: str) -> str:
    v = meta.get(key)
    return v.strip() if isinstance(v, str) and not v.startswith("<") else ""


def load(path: Path, tasks_dir: Path | None = None) -> Proposal:
    p = Proposal(path.stem, _rel(path), tasks=task_count(path.stem, tasks_dir))
    try:
        text = path.read_text(encoding="utf-8")
        meta, _ = frontmatter.split(text)
    except frontmatter.FrontMatterError as e:
        p.error = f"unreadable front matter, {e}"
        return p
    except UnicodeDecodeError:
        p.error = "unreadable: not UTF-8 text"
        return p
    except OSError as e:
        p.error = f"unreadable: {e.strerror or e}"
        return p
    if meta is None:
        p.error = "no front matter"
    meta = meta or {}
    p.title, p.status = _one(meta, "title"), _one(meta, "status")
    p.accepted_by = [v for v in frontmatter.as_list(meta.get("accepted-by")) if v and not v.startswith("<")]
    p.accepted, p.returned = _one(meta, "accepted"), _one(meta, "returned")
    p.missing = structure(text)
    if p.returned:
        p.returned_why = returned_reason(text)
    return p


def all_proposals(directory: Path | None = None, tasks_dir: Path | None = None) -> list[Proposal]:
    """Every proposal, by file name (TEMPLATE.md left out). The one reading `build plan` and `check` reuse."""
    directory = directory or DIR
    if not directory.is_dir():
        return []
    return [load(p, tasks_dir) for p in sorted(directory.glob("*.md")) if p.name != TEMPLATE]


def stem_of(name: str) -> str:
    """A proposal's name from `<name>`, `<name>.md` or its path, without looking for its file: the one rule
    `resolve` and a build run's `--proposal` (run.py, on the target branch) share. ProposalError for an empty
    name or the template."""
    base = Path(name).name
    stem = base[:-3] if base.endswith(".md") else base
    if not stem:
        raise ProposalError("name a proposal: its file name under docs/proposals/, without .md")
    if f"{stem}.md" == TEMPLATE:
        raise ProposalError("docs/proposals/TEMPLATE.md is the template, not a proposal")
    return stem


def resolve(name: str, directory: Path | None = None) -> Path:
    """A proposal's file from `<name>`, `<name>.md` or its path."""
    directory = directory or DIR
    stem = stem_of(name)
    path = directory / f"{stem}.md"
    if not path.is_file():
        raise ProposalError(f"no proposal docs/proposals/{stem}.md")
    return path


# ---- editing the front matter, keeping every other byte --------------------------------------------

_KEY = re.compile(r"^([A-Za-z][A-Za-z0-9_-]*):")
_ITEM = re.compile(r"^[ \t]+-|^-[ \t]")


def _comment_at(key: str, rest: str) -> int | None:
    """Where the trailing ` # comment` of `key: rest` starts in `rest`, or None. Found by reading the
    line back through the front matter parser, so quoting follows it exactly."""
    want = frontmatter.read(f"---\n{key}:{rest}\n---\n").get(key)
    for i, ch in enumerate(rest):
        if ch == "#" and i and rest[i - 1] in " \t":
            if frontmatter.read(f"---\n{key}:{rest[:i].rstrip()}\n---\n").get(key) == want:
                return i
    return None


def _render(key: str, value: frontmatter.Value) -> str:
    """`key: value` as frontmatter.dump writes it (lists as flow lists, quoted where needed)."""
    return frontmatter.dump({key: value}).splitlines()[1]


def edit_front_matter(text: str, changes: dict[str, frontmatter.Value | None],
                      after: tuple[str, ...] = ()) -> str:
    """`text` with front matter fields changed (None removes one), every other byte kept: other fields,
    their comments, the body. A changed line keeps its trailing comment at the same column; a new field
    goes after the last present key of `after`, else at the end of the block. ValueError without
    readable front matter."""
    meta, body = frontmatter.split(text)
    if meta is None:
        raise ProposalError("no front matter")
    head = text[:len(text) - len(body)]
    lines = head.splitlines(keepends=True)
    end = max(i for i, l in enumerate(lines) if l.strip() == "---")  # the closing ---
    block, out = lines[1:end], []
    i, seen = 0, set()
    while i < len(block):
        line = block[i]
        m = _KEY.match(line)
        key = m.group(1) if m else None
        if key in changes:
            seen.add(key)
            j = i + 1
            while j < len(block) and _ITEM.match(block[j]):  # its block-list items go with it
                j += 1
            if changes[key] is not None:
                nl = line[len(line.rstrip("\r\n")):] or "\n"
                rest = line[m.end():].rstrip("\r\n")
                at = _comment_at(key, rest)
                new = _render(key, changes[key])
                if at is not None:
                    col = m.end() + len(rest[:at].rstrip())  # where the old value ended
                    pad = len(rest[:at]) - len(rest[:at].rstrip())
                    target = col + pad
                    new = (new.ljust(target) if len(new) < target else new + " ") + rest[at:]
                out.append(new + nl)
            i = j
            continue
        out.append(line)
        i += 1
    for key, value in changes.items():
        if key in seen or value is None:
            continue
        keys = [(_KEY.match(l).group(1) if _KEY.match(l) else None) for l in out]
        anchor = next((a for a in reversed(after) if a in keys), None)
        at = len(out)
        if anchor:
            at = keys.index(anchor) + 1
            while at < len(out) and _ITEM.match(out[at]):
                at += 1
        out.insert(at, _render(key, value) + "\n")
        after = (*after, key)
    return lines[0] + "".join(out) + "".join(lines[end:]) + body


# ---- accepting ----------------------------------------------------------------------------------------

def people_text(people: list[str]) -> str:
    return people[0] if len(people) == 1 else ", ".join(people[:-1]) + " and " + people[-1]


def _answered(answers: str) -> set[int]:
    seen = {int(n) for n in _ONE.findall(answers)}
    for a, b in _RANGE.findall(answers):
        seen |= set(range(int(a), int(b) + 1))
    return seen


def open_questions(text: str) -> list[int]:
    """The numbers of the questions in "Q." that "Q-a." doesn't mention ([] when Q-a says
    "Recommendations accepted")."""
    found = sections(frontmatter.strip(text))
    questions = next((_visible(c) for h, c in found if re.match(r"Q\.", h)), "")
    answers = next((_visible(c) for h, c in found if h.startswith("Q-a")), "")
    if "recommendations accepted" in answers.lower():
        return []
    asked = [int(m.group(1)) for l in questions.splitlines() if (m := _QUESTION.match(l))]
    done = _answered(answers)
    return [n for n in asked if n not in done]


def _add_answer(text: str, line: str) -> str:
    """`text` with `line` as a bullet at the end of "Q-a.", which is added before "Built" (or at the
    end) when the proposal has none."""
    lines = text.splitlines(keepends=True)
    fenced, heads = False, []
    for i, l in enumerate(lines):
        if frontmatter.FENCE.match(l):
            fenced = not fenced
        if not fenced and l.startswith("## "):
            heads.append((i, l[3:].strip()))
    start = next((i for i, h in heads if h.startswith("Q-a")), None)
    if start is None:
        return _insert_section(text, f"## Q-a. Answers\n\n- {line}\n")
    end = next((i for i, _ in heads if i > start), len(lines))
    last = end - 1
    while last > start and not lines[last].strip():
        last -= 1
    if not lines[last].endswith("\n"):
        lines[last] += "\n"
    new = [f"- {line}\n"]
    if last == start:  # an empty section: a blank line after the heading
        new.insert(0, "\n")
    if end < len(lines) and last + 1 == end:
        new.append("\n")
    return "".join(lines[:last + 1] + new + lines[last + 1:])


def accept_text(text: str, name: str, people: list[str], date: str) -> str:
    """The proposal accepted by `people` on `date`; ProposalError naming why it can't be."""
    people = [p.strip() for p in people if p.strip()]
    if not people:
        raise ProposalError("name who accepted it: --by <person>")
    try:
        meta, _ = frontmatter.split(text)
    except frontmatter.FrontMatterError as e:
        raise ProposalError(f"{name}: unreadable front matter, {e}") from e
    if meta is None:
        raise ProposalError(f"{name} has no front matter")
    status = _one(meta, "status")
    if status != "proposal":
        by = frontmatter.as_list(meta.get("accepted-by"))
        when = _one(meta, "accepted")
        by_text = f" (by {people_text(by)}{', ' + when if when else ''})" if by else ""
        why = REFUSALS.get(status, f"has status {status!r}" if status else "has no status")
        raise ProposalError(f"{name} {why.format(by=by_text)}; only a proposal with `status: proposal` "
                            "can be accepted")
    missing = structure(text)
    if missing:
        raise ProposalError(f"{name} can't be accepted: its {', '.join(missing)} "
                            f"{'section is' if len(missing) == 1 else 'sections are'} empty (only the template's "
                            "comments, or a Build steps table without a filled row); fill "
                            f"{'it' if len(missing) == 1 else 'them'} in first")
    line = f"Accepted by {people_text(people)}, {date}."
    if open_questions(text):
        line += " Recommendations accepted."
    changes: dict[str, frontmatter.Value | None] = {"status": "accepted", "accepted-by": people,
                                                    "accepted": date, "returned": None}
    return _add_answer(edit_front_matter(text, changes, after=("status", "date")), line)


def commit_command(path: Path, name: str, people: list[str]) -> str:
    """The commit to make, quoted for a shell: the acceptance on its own, with its trailers."""
    rel = shlex.quote(_rel(path))
    trailers = [f"Proposal: {name}"] + [f"Accepted-by: {p}" for p in people]
    args = ["git", "commit", "-m", f"Accept {name}"] + [a for t in trailers for a in ("--trailer", t)]
    return f"git add {rel} && {shlex.join(args)} -- {rel}"  # the path alone, whatever else is staged


def keep_line_endings(raw: str, new: str) -> str:
    """`new` (an edit of `raw` with its CRLF endings read as LF) with `raw`'s line endings back: an
    unchanged line keeps its own, a new or changed one takes the file's usual ending."""
    if "\r\n" not in raw:
        return new
    old = raw.split("\n")
    lines = new.split("\n")
    crlf = 2 * raw.count("\r\n") >= raw.count("\n")
    out: list[str] = []
    match = difflib.SequenceMatcher(None, [l.removesuffix("\r") for l in old], lines, autojunk=False)
    for op, i1, i2, j1, j2 in match.get_opcodes():
        if op == "equal":
            out += old[i1:i2]
            if i2 == len(old) and j2 < len(lines) and crlf:  # the old last line, no ending, now has one
                out[-1] += "\r"
        else:  # the last piece follows the last newline: it has no ending of its own
            out += [l + "\r" if crlf and j < len(lines) - 1 else l for j, l in enumerate(lines[j1:j2], j1)]
    return "\n".join(out)


def accept(name: str, people: list[str], today: str | None = None, directory: Path | None = None) -> Path:
    """Accept the proposal in its file, keeping every byte the acceptance doesn't change (CRLF line
    endings too)."""
    path = resolve(name, directory)
    raw = path.read_bytes().decode("utf-8")
    new = accept_text(raw.replace("\r\n", "\n"), path.stem, people, today or dt.date.today().isoformat())
    path.write_bytes(keep_line_endings(raw, new).encode("utf-8"))
    return path


# ---- returning ----------------------------------------------------------------------------------------

CHECKS = ("substance", "structure")


def _clean(items: list[str]) -> list[str]:
    """The items, each on one line (a newline would break the list it goes in), blanks left out."""
    return [" ".join(i.split()) for i in items if i and i.strip()]


def returned_section(date: str, check: str, reasons: list[str], questions: list[str]) -> str:
    """The "## Returned (<date>)" section: the check that failed, a bullet per reason, then the questions."""
    out = [f"## Returned ({date})", "", f"The {check} check failed:", ""]
    out += [f"- {r}" for r in reasons]
    if questions:
        out += ["", "Questions (answer them here, then accept the proposal again):", ""]
        out += [f"{n}. {q}" for n, q in enumerate(questions, 1)]
    return "\n".join(out) + "\n"


def _insert_section(text: str, section: str) -> str:
    """`text` with `section` before its "## Built" heading (outside code blocks), else at the end."""
    lines = text.splitlines(keepends=True)
    fenced, at = False, len(lines)
    for i, l in enumerate(lines):
        if frontmatter.FENCE.match(l):
            fenced = not fenced
        if not fenced and l.startswith("## ") and l[3:].strip().lower().startswith("built"):
            at = i
            break
    if at == len(lines):
        head = "".join(lines)
        if head and not head.endswith("\n"):
            head += "\n"
        return head + ("\n" if head.strip() and not head.endswith("\n\n") else "") + section
    before = "".join(lines[:at])
    if before and not before.endswith("\n\n"):
        before += "\n" if before.endswith("\n") else "\n\n"
    return before + section + "\n" + "".join(lines[at:])


def return_text(text: str, name: str, reasons: list[str], questions: list[str], date: str,
                check: str = "substance", tasks: int = 0) -> str:
    """The proposal returned on `date`; ProposalError naming why it can't be."""
    reasons, questions = _clean(reasons), _clean(questions)
    if not reasons:
        raise ProposalError("say why it is back: --reason \"<section or build step>: <what is missing>\"")
    if check not in CHECKS:
        raise ProposalError(f"--check is one of {', '.join(CHECKS)}")
    try:
        meta, _ = frontmatter.split(text)
    except frontmatter.FrontMatterError as e:
        raise ProposalError(f"{name}: unreadable front matter, {e}") from e
    if meta is None:
        raise ProposalError(f"{name} has no front matter")
    status = _one(meta, "status")
    if status != "accepted":
        why = {"proposal": "is not accepted: there is nothing to return"}.get(
            status, f"has status {status!r}" if status else "has no status")
        raise ProposalError(f"{name} {why}; only a proposal with `status: accepted` can be returned")
    if tasks:
        raise ProposalError(f"{name} has {tasks} task file{'' if tasks == 1 else 's'} under docs/tasks/{name}/: a "
                            "proposal is returned before any task is written; for steps that can't be sliced "
                            "with confidence, write `--draft` tasks with the reason instead")
    new = edit_front_matter(text, {"status": "proposal", "returned": date},
                            after=("status", "date", "accepted-by", "accepted"))
    return _insert_section(new, returned_section(date, check, reasons, questions))


def return_subject(name: str, questions: int) -> str:
    """The subject of a return's commit, made by hand or by the build loop: "Return <name>: <n> questions"."""
    return f"Return {name}: {questions} question{'' if questions == 1 else 's'}"


def return_commit_command(path: Path, name: str, questions: int) -> str:
    """The commit to make, quoted for a shell: the return on its own, with its trailer."""
    rel = shlex.quote(_rel(path))
    args = ["git", "commit", "-m", return_subject(name, questions), "--trailer", f"Proposal: {name}"]
    return f"git add {rel} && {shlex.join(args)} -- {rel}"


def return_(name: str, reasons: list[str], questions: list[str], check: str = "substance",
            today: str | None = None, directory: Path | None = None, tasks_dir: Path | None = None) -> Path:
    """Return the proposal in its file, keeping every byte the return doesn't change (CRLF too)."""
    path = resolve(name, directory)
    raw = path.read_bytes().decode("utf-8")
    new = return_text(raw.replace("\r\n", "\n"), path.stem, reasons, questions,
                      today or dt.date.today().isoformat(), check, task_count(path.stem, tasks_dir))
    path.write_bytes(keep_line_endings(raw, new).encode("utf-8"))
    return path


# ---- what the build loop may slice --------------------------------------------------------------------

# The records: a commit that changed only these did no work on the proposal (§3.2).
RECORDS = ("docs/", ".agents/", ".claude/", *paths.prefixes("review", "project", "units", "build"))
named = trace.named  # a `Proposal:` trailer value's proposal, read the same way `discipline trace` reads it
NO_ACCEPTED_BY = "no accepted-by"
UNCOMMITTED = "acceptance not committed"
INCOMPLETE = "incomplete"
HAS_COMMITS = "has commits"


def _git(*args: str) -> subprocess.CompletedProcess:
    """git under the repository root, every pathspec taken literally."""
    return subprocess.run(["git", *args], cwd=review.ROOT, capture_output=True, text=True,
                          env={**os.environ, "GIT_LITERAL_PATHSPECS": "1"})


def committed(file: str) -> bool:
    """Whether the file is committed as it is: tracked, unchanged, not ignored (False outside git)."""
    r = _git("status", "--porcelain", "--ignored", "--untracked-files=all", "--", file)
    return r.returncode == 0 and not r.stdout.strip()


def work_commits(names: set[str]) -> dict[str, list[str]]:
    """For each of `names`, the short SHAs (newest first) of the commits reachable from HEAD whose
    `Proposal:` trailer names it (`trace.named`, read by `trace.commits`, the one reading of trailers) and
    that changed a path outside the records: work committed for it. A merge commit changes nothing of its
    own here (`diff-tree` without `-m`), so it never counts."""
    if not names:
        return {}
    out: dict[str, list[str]] = {}
    for c in trace.commits():
        mine = {trace.named(v) for v in c["proposals"]} & names
        if not mine:
            continue
        files = _git("diff-tree", "--no-commit-id", "--name-only", "-r", "-z", "--root", c["short"]).stdout.split("\0")
        if any(f and not f.startswith(RECORDS) for f in files):
            for n in sorted(mine):
                out.setdefault(n, []).append(c["short"])
    return out


def why_not(p: Proposal, is_committed: bool, work: list[str]) -> str:
    """The first reason an accepted proposal without tasks can't be sliced, "" when it can."""
    if not p.accepted_by:
        return NO_ACCEPTED_BY
    if not is_committed:
        return UNCOMMITTED
    if not p.complete:
        return f"{INCOMPLETE}: {', '.join(p.missing) or p.error}"
    if work:
        return f"{HAS_COMMITS}: {', '.join(work)}"
    return ""


def slicing(found: list[Proposal] | None = None) -> tuple[list[dict], list[dict]]:
    """(toSlice, skipped) for `discipline build plan`: the accepted proposals without task files the build
    loop may slice, as {proposal, file, acceptedBy}, and the others as {proposal, why}."""
    found = all_proposals() if found is None else found
    candidates = [p for p in found if p.status == "accepted" and not p.tasks]
    work = work_commits({p.name for p in candidates if p.accepted_by and p.complete})
    to_slice, skipped = [], []
    for p in candidates:
        why = why_not(p, bool(p.accepted_by) and committed(p.file), work.get(p.name, []))
        if why:
            skipped.append({"proposal": p.name, "why": why})
        else:
            to_slice.append({"proposal": p.name, "file": p.file, "acceptedBy": p.accepted_by})
    return to_slice, skipped


def _latest_returned(text: str) -> list[str]:
    """The visible, stripped, non-empty lines of a proposal's latest "Returned" section (comments aside);
    empty without one."""
    found = [c for h, c in sections(frontmatter.strip(text)) if h.lower().startswith("returned")]
    return [l.strip() for l in _visible(found[-1] if found else "").splitlines() if l.strip()]


def returned_details(text: str) -> tuple[list[str], list[str]]:
    """The reasons (its bullets) and the questions (its numbered items, `1.` or `1)`) of a proposal's
    latest "Returned" section, as `return` writes it; comments aside."""
    lines = _latest_returned(text)
    reasons = [l[2:].strip() for l in lines if l.startswith(("- ", "* "))]
    questions = [m.group(1).strip() for l in lines if (m := re.match(r"^\d+[.)]\s+(.*)$", l))]
    return reasons, questions


def returned_reason(text: str) -> str:
    """Why a proposal was returned, "" without a "## Returned" section: the first visible line of its
    latest one (comments aside), followed by the first bullet when that line ends with ":", as `return`
    writes it ("The substance check failed:" and a bullet per reason)."""
    lines = _latest_returned(text)
    if not lines:
        return ""
    first = lines[0]
    if first.endswith(":"):
        bullet = next((l[2:].strip() for l in lines[1:] if l.startswith(("- ", "* "))), "")
        if bullet:
            return f"{first} {bullet}"
    return first


def warnings(found: list[Proposal], to_slice: list[dict]) -> list[str]:
    """`discipline check`'s warnings (never problems, §3.4, §3.5): an accepted proposal without tasks that
    names no one in `accepted-by`, one waiting for its tasks (in `to_slice`), and a returned one with the
    first line of its reasons. Proposals accepted before, with tasks, get none."""
    waiting = {s["proposal"] for s in to_slice}
    out = []
    for p in found:
        if p.status == "accepted" and not p.tasks and not p.accepted_by:
            out.append(f"{p.file} is accepted but names no one in `accepted-by`, so the build loop won't write its "
                       "tasks: record who accepted it (`accepted-by`, and `accepted`, the date), or set "
                       "`status: built` if it was built without tasks")
        elif p.name in waiting:
            by = people_text(p.accepted_by) + (f", {p.accepted}" if p.accepted else "")
            out.append(f"{p.file} is accepted (by {by}) and waits for its tasks: the build loop writes them on its "
                       "next run")
        if p.returned:
            out.append(f"{p.file} was returned {p.returned}" + (f": {p.returned_why}" if p.returned_why else "")
                       + " (answer the questions of its \"Returned\" section, then accept it again)")
    return out


# ---- the command --------------------------------------------------------------------------------------

def line(p: Proposal) -> str:
    acc = f" accepted by {people_text(p.accepted_by)}" + (f" {p.accepted}" if p.accepted else "") if p.accepted_by else ""
    ret = f" returned {p.returned}" + (f" ({p.returned_why})" if p.returned_why else "") if p.returned else ""
    shape = "structure complete" if not p.missing else f"empty: {', '.join(p.missing)}"
    if p.error:
        shape = p.error
    tasks = f"{p.tasks} task" + ("" if p.tasks == 1 else "s")
    return f"{p.name:<28} {p.status or '?':<9} {tasks:<9} {shape}{acc}{ret}"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="discipline proposals", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list").add_argument("--json", action="store_true")
    ac = sub.add_parser("accept")
    ac.add_argument("name", help="the proposal: its file name under docs/proposals/ (with or without .md) or its path")
    ac.add_argument("--by", action="append", required=True, metavar="PERSON",
                    help="who accepted it (a name or a role); repeat for several people")
    rt = sub.add_parser("return", help="send an accepted proposal back with the reasons and questions")
    rt.add_argument("name", help="the proposal: its file name under docs/proposals/ (with or without .md) or its path")
    rt.add_argument("--reason", action="append", required=True, metavar="TEXT",
                    help="a gap: \"<section or build step>: <what is missing>\"; repeat for each")
    rt.add_argument("--question", action="append", default=[], metavar="TEXT",
                    help="a question for the person, with options and a recommendation; repeat for each")
    rt.add_argument("--check", choices=CHECKS, default="substance",
                    help="the check it failed (default: substance)")
    a = ap.parse_args(argv)
    if a.cmd == "return":
        try:
            path = return_(a.name, a.reason, a.question, a.check)
        except (ProposalError, OSError, UnicodeDecodeError) as e:
            print(f"discipline proposals return: {e}", file=sys.stderr)
            return 1
        n, r = len(_clean(a.question)), len(_clean(a.reason))
        print(f"{_rel(path)}: returned ({r} reason{'' if r == 1 else 's'}, {n} question{'' if n == 1 else 's'}). "
              "Commit the return on its own:")
        print(f"  {return_commit_command(path, path.stem, n)}")
        return 0
    if a.cmd == "list":
        found = all_proposals()
        if a.json:
            print(json.dumps([p.as_json() for p in found], indent=2))
            return 0
        for p in found:
            print(line(p))
        print(f"{len(found)} proposals")
        return 0
    try:
        path = accept(a.name, a.by)
    except (ProposalError, OSError, UnicodeDecodeError) as e:
        print(f"discipline proposals accept: {e}", file=sys.stderr)
        return 1
    people = [p.strip() for p in a.by if p.strip()]
    print(f"{_rel(path)}: accepted by {people_text(people)}. Commit the acceptance on its own:")
    print(f"  {commit_command(path, path.stem, people)}")
    return 0
