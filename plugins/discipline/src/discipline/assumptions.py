"""Assumptions: questions the spec didn't settle, built on the recommended option and kept for people
to confirm or change. `discipline assumptions <command>`.

    discipline assumptions [list] [--proposal P] [--json]
                          open assumptions, answered ones waiting to be processed, unclear answers,
                          and spec markers that point nowhere
    discipline assumptions add "<question>" --option O ... [--built N | --blocking | --open]
                          [--proposal P | --unit U] [--task ID] [--where FILE] [--context TEXT]
                          record one (the recommended option first); prints its reference
    discipline assumptions settle <file>#aN --decision FILE [--people NAME ...]
                          [--owns PATH ... [--proposal P] | --via-proposal NAME]
                          after processing an answer: move it to "Settled", naming the decision;
                          a changed answer becomes a task (--owns), or, with --via-proposal, is
                          built by that proposal once it is accepted (no task is made)

One Markdown checklist per proposal, `docs/assumptions/<proposal>.md` (questions no proposal owns go in
`general.md`), so people can read them at any time and answer by ticking:

    - [ ] **A3. Do credit notes keep the invoice's number?** — built (task invoicing/02 · src/billing/credit.py)
      Spec 4.2 says every document is numbered, not whether a credit note is one of its own.
      - [x] Keep the invoice's number _(recommended, built)_
      - [ ] Their own sequence; credit notes issued so far need a migration
      - [ ] Other:

The option that was built is ticked by the agent. Ticking the question is the person's answer: with the
built option still ticked it confirms what was built; with another option ticked instead it asks for a
change. "Other:" takes a few words, a link to a longer description (a path or a URL), or "discuss in
chat": then the next session raises it with the person instead of processing it. Nothing waits for the answer, except items marked **blocking**, and
the bar for those is very high: building the wrong answer would take the product, or a large and long-running
piece of work, in a different direction, or destroy what can't be recovered. Wording, defaults, and features
that can be changed, switched off or removed later are never blocking. A blocking item has nothing ticked and
holds back its task.

An agent processes each answer: it records the decision in docs/decisions/ (who answered comes from
git), updates the spec, then runs `settle`. An answer that asks for work becomes a task, the same way for
questions from a build and from the review loop: the task a blocking question held back carries the
answer itself; otherwise `settle --owns <paths>` creates one in the proposal, approved by the answer.
An open blocking item holds back the task it names and the tasks whose paths cover its review unit. The
spec marks text that rests on an open assumption with a marker naming the item:

    Credit notes keep the invoice's number (assumed 2026-12-01, not confirmed; docs/assumptions/invoicing.md#a3).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

from . import review

DIR = review.ROOT / "docs" / "assumptions"
GENERAL = "general"
MARKER = re.compile(r"\((?:assumed|Assumed) (\d{4}-\d{2}-\d{2})[^)]*\)")
LINK = re.compile(r"docs/assumptions/([\w.-]+)\.md#a(\d+)", re.I)

# The question runs to the last "**" that ends the line or comes before the note (" — built …"), so a
# question may itself contain "**".
_ITEM = re.compile(r"^- \[([ xX])\] \*\*A(\d+)\. (.+)\*\*((?:\s+[—–-].*)?)$")
_OPTION = re.compile(r"^[ \t]{2,}- \[([ xX])\] (.*)$")
_TAGS = re.compile(r"\s*_\(([^)]*)\)_\s*$")
_REF = re.compile(r"^[ \t]*<!-- review: (\{.*\}) -->\s*$")
_SETTLED = re.compile(r"^- A(\d+)\. ")
_BLOCKING = re.compile(r"^[—–-]*\s*\*\*blocking\*\*", re.I)
# "Other:" words asking to talk it over rather than answering: the documented "discuss in chat".
_DISCUSS = re.compile(r"\bdiscuss(?:ion)?\b", re.I)

INTRO = """# Assumptions: {title}

{link}
<!-- Questions the spec didn't settle while {what} was built. Each was built on the recommended option
(ticked), unless it is marked blocking. To answer, tick the question: with the ticked option unchanged it
confirms what was built; tick another option instead (and untick the built one), or "Other:" with a few
words, to have it changed. Agents process answered questions into decisions and move them to Settled.
Reference: /discipline:working, "Deciding, assuming, asking". -->

## Open

## Settled
"""


class AssumptionError(ValueError):
    pass


@dataclass
class Option:
    text: str
    ticked: bool
    recommended: bool = False
    built: bool = False

    @property
    def other(self) -> bool:
        return self.text.lower().startswith("other:")

    @property
    def words(self) -> str:
        """What the person wrote after "Other:"."""
        return self.text[6:].strip() if self.other else self.text

    @property
    def link(self) -> str:
        """A link in the text (a Markdown link's target, a URL or a repository path), or ""."""
        m = re.search(r"\]\(([^)\s]+)\)|(https?://\S+)|((?:\.{0,2}/)?(?:[\w.-]+/)+[\w.-]+\.\w+)", self.text)
        return next((g for g in m.groups() if g), "") if m else ""


@dataclass
class Item:
    file: str            # the checklist's name without .md (the proposal's, or "general")
    n: int
    question: str
    ticked: bool
    note: str = ""       # the rest of the question line: — built / — blocking … (task · where)
    context: list[str] = field(default_factory=list)
    options: list[Option] = field(default_factory=list)
    review: dict | None = None
    line: int = 0

    @property
    def ref(self) -> str:
        return f"docs/assumptions/{self.file}.md#a{self.n}"

    @property
    def blocking(self) -> bool:
        """Marked blocking where `render` puts the marker: first in the note, not anywhere in it (a path
        or a task id in the note may contain the word)."""
        return bool(_BLOCKING.match(self.note))

    @property
    def task(self) -> str:
        """The task the question came up in, from the question line's "(task <id> · …)"."""
        m = re.search(r"\btask ([\w.-]+/\d+)", self.note)
        return m.group(1) if m else ""

    @property
    def built(self) -> bool:
        return any(o.built for o in self.options)

    @property
    def chosen(self) -> list[Option]:
        """The options the person picked. The agent ticked the built one; when another is ticked too, the
        person chose that one and simply didn't untick the built one, so the built tick doesn't count."""
        ticked = [o for o in self.options if o.ticked]
        others = [o for o in ticked if not o.built]
        return others if others else ticked

    def state(self) -> str:
        """open | confirmed | changed | discuss | unclear: the person's answer, read from the ticks."""
        if not self.ticked:
            return "open"
        picked = self.chosen
        if len(picked) != 1 or (picked[0].other and not picked[0].words):
            return "unclear"
        if picked[0].other and _DISCUSS.search(picked[0].words):
            return "discuss"
        return "confirmed" if picked[0].built else "changed"

    def answer(self) -> str:
        picked = self.chosen
        return picked[0].text if len(picked) == 1 else ""


def path_of(name: str) -> Path:
    return DIR / f"{name}.md"


def _read(path: Path) -> str:
    """A checklist's text; AssumptionError when it can't be read as UTF-8 (an editor saved it in another
    encoding), so the gate reports it instead of stopping."""
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        rel = path.relative_to(review.ROOT) if path.is_relative_to(review.ROOT) else path
        raise AssumptionError(f"{rel}: unreadable ({'not UTF-8 text' if isinstance(e, UnicodeDecodeError) else e}); "
                              "save it as UTF-8") from e


def parse(path: Path) -> tuple[list[Item], set[int]]:
    """(the open items, the numbers already settled) of one checklist."""
    items: list[Item] = []
    settled: set[int] = set()
    section = ""
    cur: Item | None = None
    for n, raw in enumerate(_read(path).splitlines(), 1):
        if raw.startswith("## "):
            section, cur = raw[3:].strip().lower(), None
            continue
        if section == "settled":
            m = _SETTLED.match(raw)
            if m:
                settled.add(int(m.group(1)))
            continue
        m = _ITEM.match(raw)
        if m:
            cur = Item(path.stem, int(m.group(2)), m.group(3).strip(), m.group(1) != " ", m.group(4).strip(), line=n)
            items.append(cur)
            continue
        if cur is None:
            continue
        o = _OPTION.match(raw)
        if o:
            text, tags = o.group(2).strip(), ""
            t = _TAGS.search(text)
            if t:
                text, tags = text[:t.start()].strip(), t.group(1).lower()
            cur.options.append(Option(text, o.group(1) != " ", "recommended" in tags, "built" in tags))
            continue
        r = _REF.match(raw)
        if r:
            try:
                cur.review = json.loads(r.group(1))
            except ValueError:
                pass
            continue
        if raw.startswith((" ", "\t")) and raw.strip():
            cur.context.append(raw.strip())
        elif raw.strip():
            cur = None
    return items, settled


def checklists() -> list[Path]:
    return sorted(p for p in DIR.glob("*.md") if p.name != "README.md") if DIR.is_dir() else []


def all_items() -> list[Item]:
    """The open items of every readable checklist (`unreadable()` names the others)."""
    out = []
    for p in checklists():
        try:
            out += parse(p)[0]
        except AssumptionError:
            continue
    return out


def unreadable() -> list[str]:
    """Why each checklist that can't be read can't be."""
    out = []
    for p in checklists():
        try:
            _read(p)
        except AssumptionError as e:
            out.append(str(e))
    return out


def numbers(path: Path) -> set[int]:
    items, settled = parse(path)
    return {i.n for i in items} | settled


# ---------------------------------------------------------------- spec markers

def find(root: Path | None = None) -> list[tuple[str, int, str, str]]:
    """(file, line, date, the line's text) for every `(assumed <date> …)` marker in docs/**/*.md, the
    decision log and the assumption checklists left out (they quote markers; they aren't spec text)."""
    root = root or review.ROOT
    docs = root / "docs"
    out = []
    for path in sorted(docs.rglob("*.md")) if docs.is_dir() else []:
        rel = path.relative_to(root).as_posix()
        if rel.startswith(("docs/decisions/", "docs/assumptions/")) or rel == "docs/DECISIONS.md":
            continue
        for n, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            for m in MARKER.finditer(line):
                out.append((rel, n, m.group(1), line.strip()))
    return out


def stray_markers(items: list[Item] | None = None) -> tuple[list[str], list[str]]:
    """(markers naming no item: unknown or already settled, markers naming none at all)."""
    items = all_items() if items is None else items
    live = {(i.file, i.n) for i in items}
    dangling, unlinked = [], []
    for rel, n, _date, text in find():
        links = LINK.findall(text)
        if not links:
            unlinked.append(f"{rel}:{n}")
        elif any((name, int(num)) not in live for name, num in links):
            dangling.append(f"{rel}:{n}")
    return dangling, unlinked


# ---------------------------------------------------------------- recording

def proposal_for_unit(unit: str | None) -> str:
    """The proposal whose task last changed a review unit, or "general"."""
    from . import tasks  # noqa: PLC0415
    best, stamp = GENERAL, ""
    for t in tasks.all_tasks():
        when = t.built or t.started
        if when and unit and unit in (t.units or tasks.units_of(t.owns)) and t.proposal and when >= stamp:
            best, stamp = Path(t.proposal).stem, when
    return best


def _title_of(name: str) -> tuple[str, str]:
    prop = review.ROOT / "docs" / "proposals" / f"{name}.md"
    if name != GENERAL and prop.is_file():
        from . import frontmatter  # noqa: PLC0415
        title = str(frontmatter.read(prop.read_text(encoding="utf-8")).get("title") or name)
        return title, f"the proposal"
    return ("questions no proposal owns" if name == GENERAL else name), "the code they concern"


def _link(name: str) -> str:
    """The visible link from a checklist to its proposal (the shared file name is the link both ways)."""
    if name == GENERAL:
        return "Questions about code no proposal's task changed (found by the review loop).\n"
    return f"Proposal: [docs/proposals/{name}.md](../proposals/{name}.md) · its tasks: `discipline tasks list --proposal {name}`\n"


def render(item_no: int, question: str, options: list[str], kind: str, built: int, task: str = "", where: str = "",
           context: str = "", review_ref: dict | None = None) -> str:
    if len(options) < 2:
        raise AssumptionError("give at least two options (--option), the recommended one first")
    if kind == "built" and not 1 <= built <= len(options):
        raise AssumptionError(f"--built names option 1 to {len(options)}")
    place = " · ".join(x for x in (f"task {task}" if task else "", where) if x)
    note = {"built": "built", "blocking": "**blocking**: nothing built", "open": "nothing built"}[kind]
    lines = [f"- [ ] **A{item_no}. {question.strip()}** — {note}" + (f" ({place})" if place else "")]
    lines += [f"  {line.strip()}" for line in context.strip().splitlines() if line.strip()]
    for k, text in enumerate(options, 1):
        tags = [t for t, on in (("recommended", k == 1), ("built", kind == "built" and k == built)) if on]
        lines.append(f"  - [{'x' if tags and 'built' in tags else ' '}] {text.strip()}" + (f" _({', '.join(tags)})_" if tags else ""))
    if not any(o.strip().lower().startswith("other:") for o in options):
        lines.append("  - [ ] Other:")
    if review_ref:
        lines.append(f"  <!-- review: {json.dumps(review_ref, sort_keys=True)} -->")
    return "\n".join(lines) + "\n"


def add(question: str, options: list[str], kind: str = "built", built: int = 1, proposal: str = "",
        unit: str | None = None, task: str = "", where: str = "", context: str = "",
        review_ref: dict | None = None) -> Item:
    """Append an item to the proposal's checklist (created if missing) and return it."""
    name = Path(proposal).stem if proposal else proposal_for_unit(unit)
    if name != GENERAL and not (review.ROOT / "docs" / "proposals" / f"{name}.md").is_file():
        raise AssumptionError(f"no proposal docs/proposals/{name}.md (leave out --proposal for {GENERAL}.md)")
    path = path_of(name)
    if not path.exists():
        DIR.mkdir(parents=True, exist_ok=True)
        title, what = _title_of(name)
        path.write_text(INTRO.format(title=title, what=what, link=_link(name)), encoding="utf-8")
    n = max(numbers(path), default=0) + 1
    block = render(n, question, options, kind, built, task, where, context, review_ref)
    text = _read(path)
    m = re.search(r"^## Settled", text, re.M)
    if m is None:
        text = text.rstrip("\n") + "\n\n" + block
    else:
        head = text[:m.start()].rstrip("\n")
        text = head + "\n\n" + block + "\n" + text[m.start():]
    path.write_text(text, encoding="utf-8")
    return next(i for i in parse(path)[0] if i.n == n)


def recorded_reviews() -> set[tuple]:
    """(unit, file, title) of the review questions already in a checklist, open or settled."""
    out = set()
    for path in checklists():
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            r = _REF.match(line)
            if r:
                try:
                    ref = json.loads(r.group(1))
                    out.add((ref.get("unit"), ref.get("file"), ref.get("title")))
                except ValueError:
                    pass
    return out


def add_many(items: list[dict]) -> list[str]:
    """Add several items, as `add` would one by one; all are checked before any is written."""
    if not isinstance(items, list):
        raise AssumptionError("--json takes a list of items")
    for i, it in enumerate(items, 1):
        if not isinstance(it, dict) or not it.get("question") or not isinstance(it.get("options"), list) or len(it["options"]) < 2:
            raise AssumptionError(f"item {i}: needs a question and at least two options")
        if not isinstance(it["question"], str) or not all(isinstance(o, str) and o.strip() for o in it["options"]):
            raise AssumptionError(f"item {i}: the question and every option are non-empty text")
        built = 1 if it.get("built") is None else it["built"]
        if not isinstance(built, int) or isinstance(built, bool) or not 1 <= built <= len(it["options"]):
            raise AssumptionError(f"item {i}: `built` is the number of the option built, 1 to {len(it['options'])} (got {built!r})")
        for key in ("proposal", "unit", "task", "where", "context"):
            if it.get(key) is not None and not isinstance(it.get(key), str):
                raise AssumptionError(f"item {i}: `{key}` is text")
        if it.get("blocking") and not it.get("task"):
            raise AssumptionError(f"item {i}: a blocking question names the task it holds back")
        name = Path(it.get("proposal") or "").stem
        if name and name != GENERAL and not (review.ROOT / "docs" / "proposals" / f"{name}.md").is_file():
            raise AssumptionError(f"item {i}: no proposal docs/proposals/{name}.md")
    refs = []
    for it in items:
        kind = "blocking" if it.get("blocking") else "built"
        refs.append(add(it["question"], it["options"], kind, 1 if it.get("built") is None else it["built"], it.get("proposal") or "",
                        it.get("unit"), it.get("task") or "", it.get("where") or "", it.get("context") or "").ref)
    return refs


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def _same_option(option: str, recommended: str) -> bool:
    """Whether an option is the recommended one again: reviewers often repeat it with a sentence of
    reasons added, so one starting with the other counts as the same."""
    a, b = _norm(option), _norm(recommended)
    return bool(a and b) and (a == b or a.startswith(b) or b.startswith(a))


def from_review(rows: list[dict]) -> list[Item]:
    """Checklist items for review-loop outcomes: `assumed` (the recommendation was built) and
    `question` (nothing built; blocking when the review said so, a very high bar). A question already listed is skipped."""
    seen = recorded_reviews()
    out = []
    for r in rows:
        if r.get("status") not in ("assumed", "question"):
            continue
        key = (r.get("unit"), r.get("file"), r.get("title"))
        if key in seen:
            continue
        recommended = (r.get("fix") or "").strip()
        rest = [o for o in (r.get("options") or []) if o and not _same_option(o, recommended)]
        options = [recommended or "the current behaviour"] + (rest or ["something else (say what under Other)"])
        kind = "built" if r["status"] == "assumed" else ("blocking" if r.get("blocking") else "open")
        where = f"{r.get('file')}{':' + str(r['line']) if r.get('line') else ''}" if r.get("file") else ""
        fields = dict(where=where, context=f"Review ({r.get('lens')}): {r.get('scenario') or ''}",
                      review_ref={"unit": r.get("unit"), "file": r.get("file"), "title": r.get("title"), "lens": r.get("lens")})
        try:
            item = add(r.get("title") or "?", options, kind, 1, unit=r.get("unit"), **fields)
        except AssumptionError:
            # The proposal that last built the unit is gone (renamed or removed): the item still gets
            # listed, in general.md, rather than lost.
            item = add(r.get("title") or "?", options, kind, 1, proposal=GENERAL, **fields)
        out.append(item)
        seen.add(key)
    return out


# ---------------------------------------------------------------- settling an answer

def who_answered(item: Item) -> list[str]:
    """The author of the commit that last changed the question's line, or [] when it isn't committed."""
    path = path_of(item.file)
    r = subprocess.run(["git", "blame", "--porcelain", "-L", f"{item.line},{item.line}", "--", str(path)],
                       cwd=review.ROOT, capture_output=True, text=True)
    if r.returncode != 0 or r.stdout.startswith("0" * 40):
        return []
    name = next((l[7:] for l in r.stdout.splitlines() if l.startswith("author ")), "")
    return [name] if name and name != "Not Committed Yet" else []


REF = re.compile(r"^(?:docs/assumptions/)?([\w.-]+?)(?:\.md)?#a(\d+)$", re.I)


def parse_ref(ref: str) -> tuple[str, int] | None:
    """An item reference as (checklist name, number): `invoicing#a3`, `invoicing.md#a3` and
    `docs/assumptions/invoicing.md#A3` are all ("invoicing", 3). None when `ref` isn't one. The one
    reading of references, for `settle`, `decisions new --from` and `trace`."""
    m = REF.match((ref or "").strip())
    return (m.group(1), int(m.group(2))) if m else None


def resolve(ref: str) -> Item:
    parsed = parse_ref(ref)
    if not parsed:
        raise AssumptionError(f"name an item as <file>#aN, e.g. invoicing#a3 (got {ref!r})")
    name, n = parsed
    path = path_of(name)
    if not path.exists():
        raise AssumptionError(f"no checklist {path.relative_to(review.ROOT)}")
    item = next((i for i in parse(path)[0] if i.n == n), None)
    if item is None:
        raise AssumptionError(f"no open item A{n} in {path.relative_to(review.ROOT)}")
    return item


def needs_work(item: Item) -> bool:
    """Whether the answer asks for something to be built: a change from what was built, or the answer to a
    question nothing was built for."""
    return item.state() == "changed"


def carrier(item: Item) -> str:
    """The task that carries an answer itself: the not-yet-built task a blocking question held back."""
    from . import tasks  # noqa: PLC0415
    if not (item.blocking and item.task):
        return ""
    t = next((x for x in tasks.all_tasks() if x.id == item.task), None)
    return t.id if t and t.status in ("draft", "ready", "blocked") else ""


def held_back(item: Item) -> str:
    """The task a blocking question holds back that would be built once the item is settled: its carrier
    while it is `draft` or `ready` (not one set aside as `blocked` or `dropped`), else ""."""
    from . import tasks  # noqa: PLC0415
    tid = carrier(item)
    t = next((x for x in tasks.all_tasks() if x.id == tid), None) if tid else None
    return tid if t and t.status in ("draft", "ready") else ""


def settle(ref: str, decision: str, people: list[str] | None = None, today: str | None = None,
           owns: list[str] | None = None, proposal: str = "", via_proposal: str = "") -> tuple[Item, list[str], str]:
    """Move an answered item to "Settled". When the answer asks for work, the work becomes a task the
    same way whether the question came from a build or a review: the task the question held back carries
    it, or a new task is created (`owns` names its paths). With `via_proposal` a changed answer is built by
    that proposal once it is accepted instead: no task is made or appended to, and the Settled entry names
    the proposal; refused while a blocking item holds back a task that isn't set aside (`held_back`). Returns the item, who answered and the task."""
    from . import tasks  # noqa: PLC0415
    item = resolve(ref)
    state = item.state()
    if state == "open":
        raise AssumptionError(f"{item.ref} isn't answered yet (its question isn't ticked)")
    if state == "unclear":
        raise AssumptionError(f"{item.ref}: the answer is unclear (tick exactly one option; \"Other:\" needs words)")
    if state == "discuss":
        raise AssumptionError(f"{item.ref}: they asked to discuss it: do that in chat first, then tick the option agreed")
    via = Path(via_proposal).stem if via_proposal else ""
    if via:
        if state != "changed":
            raise AssumptionError(f"{item.ref} confirms what was built: there is nothing for a proposal to change "
                                  "(settle it without --via-proposal)")
        if owns:
            raise AssumptionError("--via-proposal makes no task: leave out --owns (or settle with --owns alone "
                                  "to make a task)")
        if not (review.ROOT / "docs" / "proposals" / f"{via}.md").is_file():
            raise AssumptionError(f"no proposal docs/proposals/{via}.md: write it first (from "
                                  "docs/proposals/TEMPLATE.md, status: proposal), then settle via it")
        held = held_back(item)
        if held:
            # Settled, the item no longer holds the task back, and its brief has no answer: set it aside first
            # (assumed 2026-12-30, docs/assumptions/settle-via-proposal.md#a3).
            raise AssumptionError(
                f"{item.ref} holds back task {held}, which would then be built from a brief without this answer: "
                f"set it aside first (`discipline tasks set {held} blocked --reason \"superseded by "
                f"docs/proposals/{via}.md ({item.ref})\"`, or `dropped`), or settle without --via-proposal to "
                "append the answer to its brief")
    dec = review.ROOT / "docs" / "decisions" / Path(decision).name
    if not dec.is_file():
        raise AssumptionError(f"record the decision first: no docs/decisions/{Path(decision).name}")
    from . import decisions  # noqa: PLC0415
    recorded = decisions.entry(dec)
    who = people or who_answered(item)
    if not who:
        raise AssumptionError("the answer isn't committed yet, so git can't say who gave it: name them (--people)")
    today = today or dt.date.today().isoformat()
    task_id = ""
    target = Path(proposal).stem if proposal else item.file
    if needs_work(item) and not via:
        task_id = carrier(item)
        if not task_id:
            if not owns:
                raise AssumptionError(f"the answer asks for a change: name the paths the task to build it owns (--owns)")
            if target == GENERAL:
                raise AssumptionError("this question belongs to no proposal: name the one its task goes under (--proposal)")
            if not (review.ROOT / "docs" / "proposals" / f"{target}.md").is_file():
                raise AssumptionError(f"no proposal docs/proposals/{target}.md for the task that builds the answer (--proposal)")
    answer_text = (f"{item.question} Answer: {item.answer()} ({', '.join(who)}, {today}; docs/decisions/{dec.name}; "
                   f"was {item.ref}).")
    # The work first, the checklist last: if the task can't be made, the item stays open, unchanged.
    if needs_work(item) and not via:
        try:
            if task_id:
                tasks.append_brief(task_id, answer_text)
            else:
                what = "Change" if item.built else "Build"
                made = tasks.new(f"{what}: {item.question.rstrip('?')} → {item.answer()}"[:120], target, owns or [],
                                 source=item.ref, brief=answer_text + (f" Where: {item.note}." if item.note else "")
                                 + ("".join(f" {c}" for c in item.context)))
                task_id = tasks.load(made).id
        except tasks.TaskError as e:
            raise AssumptionError(f"{item.ref} not settled: {e}") from e
    path = path_of(item.file)
    lines = _read(path).splitlines()
    start = item.line - 1
    end = start + 1
    while end < len(lines) and (lines[end].startswith((" ", "\t")) and lines[end].strip()):
        end += 1
    del lines[start:end]
    while start < len(lines) and start > 0 and not lines[start].strip() and not lines[start - 1].strip():
        del lines[start]
    change = "" if state == "confirmed" else " (changed from what was built)"
    entry = (f"- A{item.n}. {item.question} → {item.answer()}{change} ({', '.join(who)}, {today}) "
             f"→ docs/decisions/{dec.name}" + (f" (task {item.task})" if item.task else "")
             + (f" (answer task {task_id})" if task_id and task_id != item.task else "")
             + (f" (via docs/proposals/{via}.md)" if via else ""))
    text = "\n".join(lines).rstrip("\n") + "\n"
    settled_at = re.search(r"^## Settled[ \t]*\n", text, re.M)
    if settled_at:
        # At the end of the Settled section, which need not be the last one in the file.
        nxt = re.search(r"^## ", text[settled_at.end():], re.M)
        end = settled_at.end() + nxt.start() if nxt else len(text)
        head, tail = text[:end].rstrip("\n"), text[end:]
        text = head + ("\n\n" if head.endswith("## Settled") else "\n") + entry + "\n" + ("\n" + tail if tail else "")
    else:
        text += "\n## Settled\n\n" + entry + "\n"
    path.write_text(text, encoding="utf-8")
    if item.review:
        review.append_jsonl(review.HISTORY, [{**{k: item.review.get(k) for k in ("unit", "file", "title", "lens")},
                                              "status": "answered", "reason": f"{item.answer()} ({', '.join(who)}): docs/decisions/{dec.name}",
                                              "at": review.next_at(review.HISTORY)}])
    if recorded and not recorded.legacy and not recorded.error and not recorded.source:
        decisions.set_fields(dec, **{"from": f"{item.file}#a{item.n}"})  # the decision says where it came from
    return item, who, task_id


# ---------------------------------------------------------------- summary and the gate

def summary(items: list[Item] | None = None) -> dict[str, int]:
    items = all_items() if items is None else items
    states = [i.state() for i in items]
    return {"open": states.count("open"), "blocking": sum(1 for i in items if i.blocking and i.state() == "open"),
            "answered": states.count("confirmed") + states.count("changed"), "discuss": states.count("discuss"),
            "unclear": states.count("unclear")}


def warnings() -> list[str]:
    items = all_items()
    s = summary(items)
    out = list(unreadable())
    if s["open"]:
        out.append(f"{s['open']} assumptions open for a person to confirm or change"
                   + (f", {s['blocking']} of them blocking" if s["blocking"] else "") + " (`discipline assumptions`)")
    if s["answered"]:
        out.append(f"{s['answered']} answered assumptions to process into decisions (`discipline assumptions`)")
    if s["discuss"]:
        out.append(f"{s['discuss']} assumptions a person asked to discuss in chat: "
                   + ", ".join(i.ref for i in items if i.state() == "discuss"))
    if s["unclear"]:
        out.append(f"{s['unclear']} assumptions ticked without exactly one option: "
                   + ", ".join(i.ref for i in items if i.state() == "unclear"))
    for path in checklists():
        try:
            items_here, settled = parse(path)
        except AssumptionError:
            continue
        nums = [i.n for i in items_here] + sorted(settled)
        dup = sorted({n for n in nums if nums.count(n) > 1})
        if dup:
            out.append(f"{path.relative_to(review.ROOT)}: item numbers used twice: {', '.join(f'A{n}' for n in dup)}")
        few = [f"A{i.n}" for i in items_here if len([o for o in i.options if not o.other]) < 2]
        if few:
            out.append(f"{path.relative_to(review.ROOT)}: items with fewer than two options: {', '.join(few)}")
    dangling, unlinked = stray_markers(items)
    if dangling:
        out.append(f"spec markers naming assumptions that are settled or missing (update the text, remove the marker): {', '.join(dangling)}")
    if unlinked:
        out.append(f"{len(unlinked)} spec markers naming no item in docs/assumptions/ (add one with "
                   f"`discipline assumptions add`): {', '.join(unlinked[:10])}" + (" …" if len(unlinked) > 10 else ""))
    return out


def as_json(i: Item) -> dict:
    return {"ref": i.ref, "question": i.question, "state": i.state(), "blocking": i.blocking, "note": i.note,
            "answer": i.answer() if i.state() in ("confirmed", "changed", "discuss") else "",
            "link": i.chosen[0].link if i.state() in ("confirmed", "changed") else "",
            "options": [{"text": o.text, "ticked": o.ticked, "recommended": o.recommended, "built": o.built} for o in i.options],
            "context": i.context, "review": i.review}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="discipline assumptions", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd")
    ls = sub.add_parser("list")
    for q in (p, ls):
        q.add_argument("--proposal")
        q.add_argument("--json", action="store_true")
    ad = sub.add_parser("add")
    ad.add_argument("question", nargs="?")
    ad.add_argument("--option", action="append", default=[], help="repeat; the recommended one first")
    ad.add_argument("--json", metavar="FILE", help="add a list of items: [{question, options, built?, blocking?, "
                    "proposal?, unit?, task?, where?, context?}] (the build loop lists its builders' assumptions this way)")
    kind = ad.add_mutually_exclusive_group()
    kind.add_argument("--built", type=int, default=1, help="the option that was built (default 1, the recommended one)")
    kind.add_argument("--blocking", action="store_true", help="a very high bar: building the wrong answer would change the direction of the product or of a large piece of work, or destroy what can't be recovered; nothing built, the task waits")
    kind.add_argument("--open", action="store_true", help="nothing built, nothing waits")
    where = ad.add_mutually_exclusive_group()
    where.add_argument("--proposal")
    where.add_argument("--unit", help="file it under the proposal whose task last changed this review unit")
    ad.add_argument("--task", default="")
    ad.add_argument("--where", default="", help="the file (and line) it concerns")
    ad.add_argument("--context", default="", help="a line or two on what the spec leaves open")
    st = sub.add_parser("settle")
    st.add_argument("ref", help="<file>#aN, e.g. invoicing#a3")
    st.add_argument("--decision", required=True, help="the decision in docs/decisions/ that records the answer")
    st.add_argument("--people", nargs="+", help="who answered (default: from git)")
    work = st.add_mutually_exclusive_group()
    work.add_argument("--owns", nargs="+", help="when the answer asks for a change: the paths the task that builds it owns")
    work.add_argument("--via-proposal", metavar="NAME", default="",
                      help="when a changed answer asks for a whole proposal: docs/proposals/NAME.md (written first, "
                      "status proposal) builds the change once it is accepted; no task is made")
    st.add_argument("--proposal", help="the proposal that task goes under (default: the checklist's)")
    a = p.parse_args(argv)
    try:
        if a.cmd == "add" and a.json:
            try:
                listed = json.loads(Path(a.json).read_text(encoding="utf-8"))
            except (OSError, ValueError) as e:
                raise AssumptionError(f"can't read the items in {a.json}: {e}") from e
            for ref in add_many(listed):
                print(ref)
            return 0
        if a.cmd == "add":
            if not a.question or len(a.option) < 2:
                raise AssumptionError("give the question and at least two --option (or --json FILE)")
            if a.blocking and not a.task:
                raise AssumptionError("a blocking question holds back the task it names: give it (--task <proposal>/<NN>)")
            item = add(a.question, a.option, "blocking" if a.blocking else "open" if a.open else "built", a.built,
                       a.proposal or "", a.unit, a.task, a.where, a.context)
            print(item.ref)
            if not a.blocking and not a.open:
                print(f"mark the spec text that rests on it: (assumed {dt.date.today().isoformat()}, not confirmed; {item.ref})")
            return 0
        if a.cmd == "settle":
            item, who, task_id = settle(a.ref, a.decision, a.people, owns=a.owns, proposal=a.proposal or "",
                                        via_proposal=a.via_proposal)
            print(f"settled {item.ref}: {item.answer()} ({', '.join(who)})")
            if a.via_proposal:
                print(f"via docs/proposals/{Path(a.via_proposal).stem}.md: it builds the change once it is "
                      "accepted (no task made)")
            elif task_id:
                print(f"task {task_id} builds the answer")
            markers = [f"{rel}:{n}" for rel, n, _d, text in find() if item.ref.lower() in text.lower()]
            if markers:
                print(f"update the spec text and remove its marker: {', '.join(markers)}")
            return 0
    except AssumptionError as e:
        print(str(e), file=sys.stderr)
        return 2
    items = [i for i in all_items() if not a.proposal or i.file == Path(a.proposal).stem]
    if a.json:
        print(json.dumps([as_json(i) for i in items], indent=1))
        return 0
    order = {"discuss": 0, "changed": 1, "confirmed": 2, "unclear": 3, "open": 4}
    for i in sorted(items, key=lambda i: (order[i.state()], i.file, i.n)):
        label = {"discuss": "DISCUSS in chat", "changed": "ANSWERED: change it", "confirmed": "ANSWERED: confirmed",
                 "unclear": "UNCLEAR", "open": "blocking" if i.blocking else "open"}[i.state()]
        extra = f" → {i.answer()}" if i.state() in ("changed", "confirmed", "discuss") else ""
        link = i.chosen[0].link if i.state() in ("changed", "confirmed") else ""
        print(f"{i.ref:<40} {label:<20} {i.question}{extra}" + (f"  (read {link})" if link else ""))
    s = summary(items)
    print(f"{s['open']} open ({s['blocking']} blocking), {s['answered']} answered to process, "
          f"{s['discuss']} to discuss, {s['unclear']} unclear")
    dangling, unlinked = stray_markers()
    if dangling:
        print(f"warning: spec markers naming settled or missing items: {', '.join(dangling)}")
    if unlinked:
        print(f"warning: spec markers naming no item: {', '.join(unlinked[:10])}")
    return 0
