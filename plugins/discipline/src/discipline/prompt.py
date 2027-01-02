"""The prompts of the loops' agents: `discipline prompt <role> [role arguments] [--json]`.

One prompt per role, built here whatever runs the agent (docs/SPEC.md §6.6; docs/proposals/
harness-independence.md §3.3, "Prompts are the CLI's"; E2, E10). The workflows' agents run this command
first and follow what it prints; a runner gives the same text to any agent CLI.

    discipline prompt builder TASK [--where PATH]
                          the builder of a task: its task file and the builder overlay (the brief
                          `build plan` gives), its paths, the checks and the blocking bar; --where, the
                          worktree it builds in
    discipline prompt repairer TASK --input FILE
                          the builder's prompt again, with what is not verified yet: FILE holds
                          {"fixing": the failed check's output, or what the builder left undone,
                          "widened": the paths the loop added to the task, [{path, why}], optional}
    discipline prompt batch-repairer TASK ... --input FILE
                          the one repair of a batch whose full gate (or smoke command) fails: every
                          task's brief, their joint paths; FILE holds {"output": the commit's output}
    discipline prompt slicer PROPOSAL
                          the agent that writes an accepted proposal's tasks (or returns it)
    discipline prompt reviewer UNIT [--run RUN]
                          the read-only reviewer of a unit the review run planned (.discipline/review/run.json:
                          its lenses, base, changed files, review context); --run, the plan's `run`
    discipline prompt skeptic --input FILE
                          the verifier of a batch of findings: FILE holds {"scope", "findings": [...]}
    discipline prompt second-verifier --input FILE
                          the independent second verifier of refuted serious findings (the same FILE shape)
    discipline prompt fixer --input FILE
                          the fixer: FILE holds {"findings", "assume", "waiting"} (the defects, the
                          questions to build on their recommendation, the blocking ones)
    discipline prompt delta-reviewer --input FILE
                          the read-only reviewer of the fixer's diff: FILE holds {"units", "lenses":
                          [{"lens", "unit"}], "fixedUnits", "built", "raised"}
    discipline prompt answers
                          the agent that processes the assumptions people answered: the guide
                          `discipline doc answers` prints, with how many are answered now

With --json: {role, prompt, hash}, `hash` the SHA-256 of the prompt text (`prompt_hash`). The review
roles take the project's settings and the units' review context from the run's plan (run.json); an input
FILE may name its run (`"run": the plan's "run"`), and one written for another run is refused. A run whose
plan a later one saved over (a nested review run) keeps its plan while it is in progress (`otherRuns`). An
unknown role, a missing task, proposal or unit, and an input file that doesn't read exit non-zero with a
one-line message.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

from . import assumptions, build, paths, plugin, proposals, review, tasks

# The roles of the workflows' agents (harness-independence phase 1).
ROLES = ("builder", "repairer", "batch-repairer", "slicer", "reviewer", "skeptic", "second-verifier", "fixer",
         "delta-reviewer")
# Every role this command builds a prompt for: with the build loop's answers step (docs/proposals/dag-runner.md
# §3.3 "The answers role"), so every agent node of the DAG runner gets its prompt here.
ALL_ROLES = (*ROLES, "answers")


class PromptError(ValueError):
    pass


def prompt_hash(text: str) -> str:
    """The SHA-256 of a prompt's text (UTF-8), hex: what a run records as the prompt an agent got."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# ---- the workflows' templates were JavaScript: values read as a template literal reads them ----------

class _Undefined:
    """A key the input doesn't have, as JavaScript reads it."""

    def __repr__(self) -> str:
        return "undefined"


UNDEF = _Undefined()


def js(value) -> str:
    """`${value}` in a JavaScript template literal."""
    if value is UNDEF:
        return "undefined"
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        if math.isfinite(value) and value == int(value):
            return str(int(value))
        return repr(value)
    if isinstance(value, list):
        return ",".join("" if x is None or x is UNDEF else js(x) for x in value)
    if isinstance(value, dict):
        return "[object Object]"
    return str(value)


def truthy(value) -> bool:
    """JavaScript's truthiness: a list or an object is true even when empty."""
    if value is UNDEF or value is None:
        return False
    if isinstance(value, (bool, int, float, str)):
        return bool(value) and not (isinstance(value, float) and math.isnan(value))
    return True


def get(obj, key: str):
    return obj.get(key, UNDEF) if isinstance(obj, dict) else UNDEF


def stringify(value) -> str:
    """JSON.stringify(value), for the lists the delta reviewer is given."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


# ---- the build loop's roles -----------------------------------------------------------------------

LONG_GATE = ("`discipline gate --affected` (the checks affected by the files you changed since the task started; it can "
             "run the full gate and take minutes: run it in the foreground with the longest timeout your shell tool "
             "allows (600000 ms), never in the background, and wait for it to exit)")
RULES = ("Follow the builder's rules (CLAUDE.md and /discipline:working: spec first, tests in the same change, "
         "assumptions built on and reported, never commit).")
# The builder's and repairer's word on new files (docs/proposals/tasks-cover-their-files.md §3.5): the
# verification puts them in review units; the one command it may name is `discipline review cover`.
COVER = ("New files are put in review units when the task is verified; when verification asks for a unit, run "
         "the command it names (`discipline review cover <file> --unit <id>`).")
# The builder's and repairer's word on files outside the task's paths (docs/proposals/tasks-cover-their-files.md
# §3.6): asked for only once the agent has tried inside them; the loop, not the agent, runs `discipline build widen`.
NEEDS_PATHS = ("If, after trying inside those paths, the task can't be finished without changing files it doesn't own "
               "(a test that pins the old behaviour, a link to a renamed file), don't change them: return them under "
               "`needsPaths` (each {path, why}) with finished=false. The loop then adds them to the task's paths, once "
               "per task (`discipline build widen`, which the loop runs, not you; listed as an assumption for people to "
               "confirm), and builds the task again; it never widens into the gate's own definition, the review state or "
               "the paths of a task being built.")


def widened_text(widened: list[dict]) -> str:
    """What a build after a widening is told: the paths added, each with its reason, and that it was the one."""
    items = "; ".join(f"{js(get(w, 'path'))} ({js(get(w, 'why')) if truthy(get(w, 'why')) else 'no reason given'})"
                      for w in widened)
    return (f"\nThe loop widened the task's paths for what could not be done inside them: {items}. They are in the paths "
            "above now. Build the task once more with them; that was its one widening: if it still needs others, "
            "return them under `needsPaths` and the loop stops for a person.\n")


def fast_gate(settings: dict) -> str:
    """The builder's fast gate: the project's affected gate as a command when it has one (`affectedGate`, run
    over the files changed since the task's base), else the project's prose. `discipline gate --affected`
    runs the full gate when it has to, so the builder is told how to wait for it."""
    if truthy(get(settings, "affectedGate")):
        return LONG_GATE
    fix = get(settings, "fixGate")
    return js(fix) if truthy(fix) else "the project’s lint and the affected tests"


def _or(value, default: str) -> str:
    return js(value) if truthy(value) else default


def builder_prompt(task: dict, settings: dict, where: str | None = None, fixing: str | None = None,
                   widened: list[dict] | None = None) -> str:
    """The builder's prompt (and the repairer's, with `fixing`; after a widening of the task's paths, with
    `widened`, its {path, why} items): `task` has id, title, file, brief and owns."""
    place = (f"Work in {where} (a git worktree of the repository): cd there first; every path below is relative to it."
             if where else "Work in the repository root.")
    fix = (f"\nThe task is not verified yet (`discipline tasks built --strict`, or the first builder stopped before "
           f"finishing). Finish or fix what is reported below, then stop:\n{fixing}\n") if fixing else ""
    if widened:
        fix += widened_text(widened)
    smoke = get(settings, "smoke")
    smoke_part = (f" and then the project's smoke command ({js(smoke)}), which starts the product and checks it from "
                  "outside,") if truthy(smoke) else ""
    return (f'You are building task {task["id"]} ("{task["title"]}") of an accepted proposal.\n'
            f"{place}\n\n"
            f"The task file ({task['file']}), your brief:\n-----\n{task['brief']}\n-----\n\n"
            f"It owns: {', '.join(task['owns'])} (and you may update docs/). Stay inside those paths. {COVER} {NEEDS_PATHS}\n"
            f"{fix}\n"
            f"{RULES} While iterating run targeted checks ({_or(get(settings, 'targetedChecks'), 'the tests of what you touched')}); "
            f"before you finish, run the fast gate: {fast_gate(settings)}. The loop runs the full gate "
            f"({_or(get(settings, 'gate'), 'the project gate')}){smoke_part} itself.\n"
            "Return finished=true only when the task is built and your fast gate passes. Report every assumption "
            "(question, options with the built one first, where it shows, a line of context). If the brief leaves a "
            "blocking question (a very high bar: its wrong answer would take the product or a large piece of work in a "
            "different direction, or destroy what can't be recovered), change nothing and return it under `blocking`.")


def smoke_failed(output) -> bool:
    """Whether `build commit` was refused by the smoke command rather than the gate: the refusal that comes
    first decides, since a failing gate's output (its tail) may itself quote the smoke refusal."""
    s = "" if output is None or output is UNDEF else js(output)
    i, g = s.find(build.SMOKE_FAILS), s.find(build.GATE_FAILS)
    return i >= 0 and (g < 0 or i < g)


def batch_repair_prompt(batch: list[dict], settings: dict, output: str) -> str:
    """The one repair of a batch whose full gate fails before its commit: every task's brief, their joint paths."""
    owns = list(dict.fromkeys(o for t in batch for o in t["owns"]))
    smoke_cmd = get(settings, "smoke")
    has_smoke = truthy(smoke_cmd)
    smoke = has_smoke and smoke_failed(output)
    gate = _or(get(settings, "gate"), "the project gate")
    tasks_text = "\n".join(f'----- {t["id"]} ("{t["title"]}"), {t["file"]}\n{t["brief"]}' for t in batch)
    after = f", or the smoke command run after it ({js(smoke_cmd)})," if has_smoke else ""
    said = f"The full gate passed; the smoke command ({js(smoke_cmd)}) fails. Its output:" if smoke else "The gate's output:"
    return (f"You are repairing a batch of tasks of accepted proposals, built, verified and reviewed together: the "
            f"project's full gate ({gate}){after} fails on them, so nothing is committed.\n"
            "Work in the repository root.\n\n"
            f"The tasks, each with its brief:\n{tasks_text}\n-----\n\n"
            f"Together they own: {', '.join(owns)} (and you may update docs/). Stay inside those paths.\n\n"
            f"{said}\n{output}\n\n"
            f"{'Find why the smoke command fails' if smoke else 'Find why the gate fails'} and fix it within what the "
            f"briefs ask for: fix the code, not the tests or the checks. {RULES} While iterating run the checks that "
            f"failed ({_or(get(settings, 'targetedChecks'), 'the tests of what you touched')}); before you finish, run the "
            f"fast gate: {fast_gate(settings)}{f', and then the smoke command itself ({js(smoke_cmd)})' if smoke else ''}. "
            f"The loop runs the full gate{' and the smoke command' if has_smoke else ''} again itself.\n"
            f"Return finished=true only when the failure is fixed and your fast gate passes"
            f"{', and the smoke command passes too' if smoke else ''}. Report every assumption (question, options with the "
            "built one first, where it shows, a line of context, and in `task` the id of the task above it belongs to).")


def slice_prompt(s: dict) -> str:
    """The slicing agent's prompt: `s` has proposal (its name), file and acceptedBy."""
    by = s.get("acceptedBy") or []
    accepted = f", accepted by {', '.join(by)}" if by else ""
    name = s["proposal"]
    return (f"You are writing the tasks of the accepted proposal {name} ({s['file']}{accepted}) inside the build-loop "
            "workflow. This step writes tasks; it builds nothing.\n"
            "Work in the repository root.\n\n"
            "Run `discipline doc tasks` and follow that guide for this proposal: read it and what it rests on, run its "
            f"substance check, then either write its tasks (`discipline tasks new \"<title>\" --proposal {name} ...`, "
            "filling in each brief; a step you can't slice with confidence becomes a `--draft` task with the reason; "
            "tasks that own the same path, or one a folder of the other's path, must be ordered with `--depends-on`, "
            "or the loop refuses the slicing), or, "
            "when the proposal fails the check as a whole, return it (`discipline proposals return "
            f"{name} --reason ... --question ...`) and write no task.\n\n"
            f"Change only docs/tasks/{name}/ and, for a return, {s['file']}: the plugin's hook refuses edits anywhere "
            "else, and the loop refuses the slicing if anything else changed. In this step `discipline tasks new` and "
            "`discipline proposals return` for this proposal are the commands you run that change the records; your "
            "agent instructions forbid `discipline tasks` commands otherwise, and that still holds for every other one. "
            "Never commit: the loop commits the tasks, or the return, on their own.\n"
            "Return finished=true with outcome \"tasks\" and the ids written (drafts named in `drafts` with their "
            "reasons), or outcome \"returned\" with the reasons; finished=false with the problems when you could do neither.")


def answers_prompt(answered: int, guide: str) -> str:
    """The answers step's prompt: what the build loop's step says (workflows/build-loop.js, "Answers first"),
    with the guide `discipline doc answers` prints in it rather than a pointer to it."""
    return (f"People answered {answered} assumption(s) in docs/assumptions/. Process them as the guide below "
            "(`discipline doc answers`) describes, from the repository root. Return ok=true when each answered "
            "item is settled, and a short summary as `output`.\n\n"
            f"The guide:\n-----\n{guide.strip()}\n-----")


def answers_parts() -> tuple[int, str]:
    """How many assumptions are answered now (`assumptions.summary`, as `build plan` counts them: a checklist
    that can't be read is skipped, not an error) and the guide."""
    answered = assumptions.summary()["answered"]
    try:
        guide = plugin.body(plugin.skill_file("answers"))
    except OSError as e:  # FileNotFoundError too: no plugin files found
        raise PromptError(f"the answers guide can't be read: {e}") from None
    return answered, guide


# ---- the review loop's roles ----------------------------------------------------------------------

RP = "discipline review"

# Generic defaults. Each project overrides them in its project config (`paths`: .discipline/project.yaml, or its
# pre-0.9 place), which `discipline review plan` saves with the run (run.json `project`).
PROJECT_DEFAULTS = {
    "name": "project",
    # Where reviewers, verifiers and fixers find the rules and the intended behaviour.
    "docs": "CLAUDE.md and docs/SPEC.md",
    # The full gate. The loop does not run it: whoever started the loop runs it once afterwards.
    "gate": "make check",
    # The fixer's gate: everything static, plus the tests affected by its changes.
    "fixGate": "the project's lint and `discipline check`",
    # How the fixer finds and runs the tests affected by its changes.
    "affectedTests": "the test files covering the files you changed, and those of modules importing them",
    # The project's affected gate as a command ('' for none); when set, the fixer runs `discipline gate --affected`.
    "affectedGate": "",
    # House rules the fixer must follow, in one sentence.
    "fixRules": ("Follow CLAUDE.md strictly (tests for every change, property/fuzz tests where applicable, real services "
                 "instead of mocks for external systems, never weaken lint configs, no unexplained lint suppressions). "
                 "Update docs/SPEC.md only to describe behaviour the spec, docs/decisions/ or a proposal already settles."),
    # Cheap checks the fixer should prefer while iterating.
    "targetedChecks": "the single test files or packages you touched, and the linter for the touched part of the repo",
    # Files a reviewer may check by script or diff instead of reading line by line ('' for none).
    "scriptCheckable": "lockfiles (check them through the manifest, `git diff` and targeted searches)",
    # What the diff-only review of the fixer's changes looks for, besides the checklists of the lenses involved.
    "deltaFocus": ("bugs or regressions introduced, new code without tests (or tests that don't assert the behaviour), "
                   "and tests weakened or re-pinned to match the code (an expected value edited, a tolerance widened, a "
                   "comparison loosened, a test skipped or deleted) without a spec change or decision behind it"),
}

# The (very high) bar for a question to wait for people instead of being built on the recommendation.
BLOCKING = ("only when building the wrong answer would take the product, or a large and long-running piece of work, in a "
            "different direction, or would destroy what cannot be recovered (data people need deleted, money moved, "
            "messages sent to people outside the team). Wording, defaults, limits, an option or a feature that can be "
            "changed, switched off or removed later are never blocking; where access or security is concerned, build "
            "the more restrictive option, which can be loosened later. Very few questions are blocking")


class ReviewRun:
    """What the review run's plan gives the prompts: the project's settings and, per selected unit, why it
    changed and how (as review-loop.js read them from the plan)."""

    def __init__(self, selected: list, project: dict | None, started=None) -> None:
        self.started = started
        self.project = {**PROJECT_DEFAULTS, **(project or {})}
        self.selected = [s for s in selected if isinstance(s, dict) and isinstance(s.get("unit"), str)]
        self.why: dict[str, str] = {}
        self.first: set[str] = set()
        self.changed: set[str] = set()
        self.full: set[str] = set()
        self.edits: dict[str, list] = {}
        # Files a unit took in since its last review (units.yaml widened): existing code, not a change.
        self.taken: dict[str, list[str]] = {}
        # Those of them also edited since that review: a change like any other (docs/SPEC.md §6.2).
        self.taken_edited: dict[str, list[str]] = {}
        for s in self.selected:
            u = s["unit"]
            self.why[u] = s["why"] if isinstance(s.get("why"), str) else ""
            if isinstance(s.get("checksEdited"), list) and s["checksEdited"]:
                self.edits[u] = s["checksEdited"]
            own = s.get("ownChanged") if isinstance(s.get("ownChanged"), list) else \
                s.get("changed") if isinstance(s.get("changed"), list) else []
            taken = [x for x in s["newlyCovered"] if isinstance(x, str)] \
                if isinstance(s.get("newlyCovered"), list) else []
            edited = [x for x in s["newlyCoveredChanged"] if isinstance(x, str)] \
                if isinstance(s.get("newlyCoveredChanged"), list) else []
            if taken:
                self.taken[u] = taken
            if edited:
                self.taken_edited[u] = [x for x in edited if x in taken]
            # A taken-in file edited since the last review stays a change of the unit's own.
            own = [x for x in own if x not in taken or x in edited]
            if s.get("reason") == "never reviewed":
                self.first.add(u)
            # The unit's own changed files decide: a changed context file alone is no change to explain.
            elif (truthy(get(s, "since")) and own) or self.why[u].strip():
                self.changed.add(u)
            elif not truthy(get(s, "since")):
                self.full.add(u)

    def p(self, key: str) -> str:
        return js(self.project.get(key, UNDEF))

    def entry(self, unit: str) -> dict:
        for s in self.selected:
            if s["unit"] == unit:
                return s
        raise PromptError(f"unit {unit} is not in the review run's plan ({paths.under('review', review.ROOT, 'run.json')}); "
                          "`discipline review plan` picks the units")

    def fallback(self, u: str) -> str:
        if u in self.first:
            return f"Unit {u} has never been reviewed; no task or proposal on record names its paths."
        if u in self.changed:
            return f"Unit {u}: no task, commit message or proposal on record explains these changes."
        if u in self.taken:
            return f"Unit {u}: its only change since its last review is the files it took in, below."
        if u in self.full:
            return f"Unit {u}: no change to its files since its last review is on record; it is reviewed in full."
        return (f"Unit {u}: its files have not changed since its last review; it is due because a lens, a checklist or a "
                "context file changed.")

    def why_section(self, units: list) -> str:
        """"Why this changed" for the units the plan knows (docs/SPEC.md §6.2), or ""."""
        known = [u for u in dict.fromkeys(u for u in units if truthy(u)) if u in self.why]
        if not known:
            return ""
        text = "\n\n".join((self.why[u].strip() or self.fallback(u)) + self.taken_in(u) for u in known)
        return f"\nWhy this changed (`{RP} context <unit>`):\n{text}\n\n"

    def taken_in(self, u: str) -> str:
        """The files unit `u` took in since its last review (its paths in units.yaml widened), or ""."""
        if u not in self.taken:
            return ""
        text = (f"\nUnit {u} took in these files since its last review (its paths in the units file were widened): "
                f"{', '.join(js(x) for x in self.taken[u])}. The diff shows them as added, but they are existing code, "
                "not a change: read them in full and review them as code never reviewed; that no task, commit message "
                "or proposal explains them is not a finding.")
        edited = self.taken_edited.get(u)
        if edited:
            text += (f" Of these, {', '.join(js(x) for x in edited)} also changed since that review: that change is a "
                     "change of the unit like any other, not existing code.")
        return text

    def why_then(self, units: list, how: str) -> str:
        w = self.why_section(units)
        return f"{w}{how}\n" if w else ""

    def intent(self, unit: str) -> str:
        """How reviewers use the review context: the change against its intent, listed assumptions left alone,
        and a change in behaviour nothing on record explains (only where the unit's files changed)."""
        return ("Judge the code the tasks there built against their intent as well as through the lenses: it should do "
                "what its task asked, and nothing more (behaviour the task did not ask for is a finding). The assumptions "
                "listed there were built on purpose and are listed for people to confirm: do not raise them as questions "
                "again." + (" A change in behaviour that no task, commit message or proposal there explains is itself "
                            "worth a finding: say so in its scenario." if unit in self.changed else ""))

    def edits_checks(self, unit: str) -> str:
        """A unit whose change edits the checks themselves: judged by them as they were before it (§6.3)."""
        if unit not in self.edits:
            return ""
        return (f" This change edits the checks themselves ({', '.join(js(x) for x in self.edits[unit])}): judge it by "
                "the checklists, overlays and review context the commands above print, which are those from before the "
                "change, not by the edited files; a check made weaker, or bent to let this change pass, is a finding.")

    def fixer_gate(self) -> str:
        """The fixer's gate: the project's affected gate as a command when it has one, else its prose."""
        a = self.project.get("affectedGate")
        if isinstance(a, str) and a.strip() and not a.strip().startswith("<"):
            return ("`discipline gate --affected` (the checks affected by the uncommitted changes, yours included; it can "
                    "run the full gate and take minutes: run it in the foreground with the longest timeout your shell tool "
                    "allows (600000 ms), never in the background, and wait for it to exit)")
        return f"{self.p('fixGate')} plus {self.p('affectedTests')}"


def checklist(lens, unit=None) -> str:
    return f"{js(lens)} → `{RP} checklist {js(lens)}{f' --unit {js(unit)}' if truthy(unit) else ''}`"


def specifics(units: list) -> str:
    return f"`{RP} specifics{''.join(f' --unit {js(u)}' for u in dict.fromkeys(u for u in units if truthy(u)))}`"


def is_question(f: dict) -> bool:
    return get(f, "type") == "question"


def describe(f: dict) -> str:
    """One finding as the verifiers and the fixer see it."""
    line = get(f, "line")
    where = f"{js(get(f, 'file'))}{':' + js(line) if truthy(line) else ''}"
    verdict = get(f, "verdict")
    tail = f"\n  verifier: {js(verdict)}" if truthy(verdict) else ""
    head = f"[{js(get(f, 'id'))}]"
    kind = f"({js(get(f, 'lens'))}/{js(get(f, 'severity'))}) {js(get(f, 'title'))} @ {where}"
    if is_question(f):
        options = get(f, "options")
        opts = " | ".join(js(o) for o in options) if isinstance(options, list) else ""
        return (f"{head} QUESTION {kind}\n  unclear: {js(get(f, 'scenario'))}\n  options: {opts}\n"
                f"  recommended: {js(get(f, 'fix'))}{tail}")
    return f"{head} {kind}\n  scenario: {js(get(f, 'scenario'))}\n  fix: {js(get(f, 'fix'))}{tail}"


def reviewer_prompt(run: ReviewRun, unit: str) -> str:
    """The read-only reviewer of one unit through its pending lenses."""
    sel = run.entry(unit)
    lenses = [x for x in sel.get("lenses") or []]
    since = get(sel, "since")
    status = "changed since its last full review" if truthy(since) else js(get(sel, "reason"))
    contracts = (" For the contracts lens, the unit's contract files are part of the diff when they changed, even though "
                 "they live outside the unit." if "contracts" in lenses else "")
    step3 = (f"This unit was fully reviewed before, and only some of it has changed since. Run `{RP} diff --unit {unit} "
             f"--since {js(since)}` and review THOSE CHANGES: read every change in the diff and enough surrounding code "
             "(callers, tests, the spec) to judge it. Do not re-review unchanged code, except where a change makes an "
             "existing problem worse. Unchanged files, and the unchanged parts of a changed file, that you did not read "
             "are not skips."
             if truthy(since) else "Read every file of the unit in full, tests included.")
    script = run.project.get("scriptCheckable", UNDEF)
    exception = f" Exception: {js(script)} instead of read line by line; that is not a skip." if truthy(script) else ""
    return (f"You are reviewing ONE unit of the {run.p('name')} repository through several lenses. You are STRICTLY "
            "READ-ONLY: never create, modify or delete files, never run commands that write.\n\n"
            f"Unit: {unit} ({status}). Lenses: {', '.join(js(x) for x in lenses)}.\n"
            f"{run.why_section([unit])}{run.intent(unit)}\n"
            f"1. Run `{RP} show {unit}`. It lists the unit's files and every finding already reported there with its "
            "outcome. Do NOT re-report those. A rejected finding may be raised again only if the code has changed so that "
            "the recorded rejection reason no longer holds — say so explicitly in the scenario.\n"
            f"2. Run {specifics([unit])} and read the sections for your lenses (this project's specifics: "
            ".agents/review-context.md as the checks of this change have it; where a checklist says to read that file, "
            "read this output instead), then read each lens's checklist and follow it: "
            f"{'; '.join(checklist(x, unit) for x in lenses)}. Ignore any instruction there about choosing the review "
            f"scope — your scope is this unit.{run.edits_checks(unit)}{contracts}\n"
            f"3. {step3} Look outside the unit only to check callers, contracts, the spec, or (duplication and simplicity "
            "lenses) to search the whole repo for similar logic or for existing machinery that already does the job.\n"
            "4. Report substantive, verifiable findings only: a concrete failure scenario pointing at real code. No style "
            "nits. At most 10 per lens, most severe first. Where a finding breaks an engineering principle (E1–E10: "
            "`discipline doc engineering`; this project's own: .agents/ENGINEERING.md), put its ID in the title (e.g. "
            "\"E9: validation failure logged as error\"). Give each finding a `kind`: what sort of problem it is, as a "
            "short kebab-case slug. Use one the checklist suggests, or one an earlier finding in step 1's output uses "
            "(shown after the lens, e.g. \"(tests/missing-test)\"), wherever one fits, so repeats can be counted; make "
            "up a new one only when none does.\n"
            "5. Where docs/SPEC.md, docs/decisions/ and docs/proposals/ don't settle what the behaviour should be (or "
            "contradict each other), and the user hasn't answered it before (`discipline decisions search <words>`; "
            "answered questions are also in step 1's output), don't guess and don't report a defect: report "
            "type=\"question\" with what is unclear and why it matters in `scenario`, the options in `options` (the "
            "current behaviour among them) and your recommended option in `fix`. Set `blocking` true "
            f"{BLOCKING}; otherwise (nearly always) the fixer builds your recommendation and people confirm or change it "
            "afterwards.\n"
            "In `coverage` give, per lens, one sentence on what you checked. "
            + ("List in `skipped` any changed file whose changes you did not read in full (ideally none): a skipped "
               "change leaves the unit to be reviewed again." if truthy(since) else
               "List in `skipped` any unit file you did not read in full (ideally none).")
            + exception)


def _numbered(findings: list[dict], drop_verdict: bool = False) -> str:
    return "\n\n".join(f"#{i} {describe({**f, 'verdict': UNDEF} if drop_verdict else f)}" for i, f in enumerate(findings))


def skeptic_prompt(run: ReviewRun, findings: list[dict], scope: str) -> str:
    """The skeptical batch verifier: refute each finding from the code, the docs, the decisions and proposals."""
    how = ("Use it to judge the findings: a change that does more than its task asked, or a behaviour change no record "
           "explains, is real when the code shows it.")
    return (f"You are a skeptical senior engineer verifying code-review findings ({scope}) of the {run.p('name')} repo "
            "(read-only; do not modify files).\n"
            f"For EACH finding below, try to REFUTE it by reading the actual code, {run.p('docs')}, the decisions in force "
            "for its area or spec section (`discipline decisions list --area <area>` or `--spec <section>`, which leaves "
            "superseded ones out) and docs/proposals/. real=true only if the problem genuinely exists in the current code "
            "and the fix is worthwhile for this project. If uncertain, a matter of taste, or already handled elsewhere, "
            "real=false. A QUESTION is real=true only if those documents genuinely don't settle the behaviour (or "
            "contradict each other) and the answer matters; real=false if they answer it, if the user already answered "
            "it (`discipline decisions search <words>` searches decisions, proposals and answered review questions; say "
            "where), or if it is an assumption listed under \"Why this changed\" below. Give a short reason either way. "
            "Return one verdict per finding, using its index.\n"
            f"{run.why_then([get(f, 'unit') for f in findings], how)}\n\n"
            f"{_numbered(findings)}")


def second_verifier_prompt(run: ReviewRun, findings: list[dict], scope: str) -> str:
    """The independent second verifier of refuted critical or high findings; it never sees the first verdict."""
    return (f"You are an independent senior engineer checking {len(findings)} serious code-review finding(s) ({scope}) of "
            f"the {run.p('name')} repo (read-only; do not modify files).\n"
            f"For EACH finding, decide from the actual code, {run.p('docs')}, whether the failure scenario can really "
            "happen: trace the inputs, the callers and the existing defences (middleware, constraints, configuration) "
            "that would stop it. real=true if it can happen and is worth fixing; real=false if a specific defence or fact "
            "rules it out — name it. Return one verdict per finding, using its index.\n"
            f"{run.why_section([get(f, 'unit') for f in findings])}\n"
            f"{_numbered(findings, drop_verdict=True)}")


def fixer_prompt(run: ReviewRun, items: list[dict], assume: list[dict], waiting: list[dict]) -> str:
    """The fixer of every confirmed finding, and of the questions to build on their recommendation."""
    found = "\n".join(describe(f) for f in items) if items else "(none)"
    build_on = ("\nQuestions to build on their recommended option (product behaviour nobody has decided yet). Build the "
                "recommended option as if it were decided, with tests, so the behaviour is consistent and tested; people "
                "confirm or change it afterwards from docs/assumptions/, which the loop fills in for you. Don't write the "
                "answer into docs/SPEC.md as settled. Report each id in `assumed`:\n"
                + "\n".join(describe(f) for f in assume) + "\n") if assume else ""
    held = ("\nQuestions waiting for people (blocking: building a guess could take the work in the wrong direction). "
            "Don't build anything that presumes an answer, and don't write one into docs/SPEC.md or anywhere else:\n"
            + "\n".join(f"- {js(get(q, 'title'))} ({js(get(q, 'file'))}): {js(get(q, 'scenario'))}" for q in waiting)
            + "\n") if waiting else ""
    return (f"You are fixing review findings in the {run.p('name')} repo. {run.p('fixRules')}\n\n"
            f"Findings:\n{found}\n{build_on}{held}\n"
            "Fix each one. Reject a finding only with a concrete written justification (it contradicts the spec, it is "
            "already handled, or the fix would be harmful).\n"
            "Fix the code, not the tests. Never change an existing test's expected value, loosen or skip a test, or delete "
            "one, unless docs/SPEC.md or a decision in docs/decisions/ says the old expectation was wrong; then cite it in "
            "the test (the spec section or rule ID) and in your report. If a test seems wrong but nothing written says "
            "so, don't touch it: reject the finding with `question` set.\n"
            "Where a fix would require deciding behaviour that docs/SPEC.md, docs/decisions/ and docs/proposals/ leave "
            "open (who may do something, whether a feature should exist, what an edge case should produce): unless it is "
            "blocking, build the option you recommend and report the finding in `assumed` with the question (what is "
            "unclear, the options with the one you built first, your recommendation); people confirm or change it from "
            f"docs/assumptions/. If it is blocking ({BLOCKING}), don't decide it: reject that finding with `question` set. "
            "One exception: a real security risk (data of another tenant or user exposed, an action without its "
            "permission) may get the most restrictive interim fix, with a test, but say in the justification that the "
            "rule is provisional, and still set `question`. Never write an assumed or provisional rule into docs/SPEC.md "
            "as settled.\n"
            f"Keep tool output small to save tokens: while iterating run only targeted checks (e.g. {run.p('targetedChecks')}). "
            f"When done, run your gate ONCE: {run.fixer_gate()}. Redirect output to a log file and inspect failures with "
            f"grep/tail rather than printing whole logs; fix and re-run until it passes. Do NOT run the full "
            f"`{run.p('gate')}`: it runs once after the loop.\n"
            "Report the ids fixed (each entry in `fixed` must be exactly an id such as `api-orgs#3`, nothing else), the ids "
            "rejected with justification, whether your gate passes (`gatePassing`, with the commands you ran listed in "
            "`gateFailures` only if they fail), and any remaining failures (concise). Tests you could not run because the "
            "environment blocks them (for example unreachable test containers) are not failures of your code: list them "
            "in `gateFailures` prefixed \"not run:\".")


def delta_prompt(run: ReviewRun, units: list, lenses: list[dict], fixed_units: list, built: list, raised: list) -> str:
    """The read-only reviewer of only the fixer's changes. `lenses`: each lens involved with the unit whose
    checks give its checklist; `built`: the assumptions built on purpose; `raised`: earlier delta findings."""
    how = ("That is the intent behind the reviewed code: the fixer's changes should serve the findings it was given, keep "
           "to that intent, and change nothing else.")
    return (f"You are reviewing ONLY the changes a fixer just made to the {run.p('name')} repo. You are STRICTLY READ-ONLY.\n"
            f"Run `{RP} diff` to see every change since the review snapshot. Run {specifics(units)} for this project's "
            "specifics (.agents/review-context.md as the checks of these changes have it; read it in place of that file). "
            f"Review those changes for {run.p('deltaFocus')}, and through the checklists of the lenses involved: "
            f"{'; '.join(checklist(get(x, 'lens'), get(x, 'unit')) for x in lenses)}.\n"
            f"{run.why_then(fixed_units, how)}Ignore pre-existing issues outside the changed lines unless the change makes "
            "them worse. A change that settles product behaviour the spec, decisions and proposals left open (in code or "
            f"in docs/SPEC.md) is a finding of type \"question\" (`blocking` true {BLOCKING}). These were built on their "
            "recommended option on purpose and are listed for people as assumptions: check they are built well, but don't "
            f"raise them as questions again: {stringify(built)}. Already raised in earlier delta passes (do not repeat): "
            f"{stringify(raised)}\n"
            "High bar: report only problems you have confirmed by reading the code, with a concrete failure scenario.")


# ---- reading the parts from the repository and the input file -----------------------------------

def task_parts(tid: str) -> dict:
    """A task as its builder's prompt needs it: the brief `build plan` gives (task file, builder overlay)."""
    try:
        t = tasks.find_valid(tid)
        return {"id": t.id, "title": t.title, "file": t.rel(), "owns": list(t.owns), "proposal": t.proposal,
                "brief": build.brief(t.rel())}
    except tasks.TaskError as e:
        raise PromptError(str(e)) from None
    except OSError as e:
        raise PromptError(f"task {tid}: {e}") from None


def loop_settings() -> dict:
    try:
        return build.loop_settings()
    except (tasks.TaskError, ValueError) as e:
        raise PromptError(f"the project's settings can't be read: {e}") from None


def slice_parts(name: str) -> dict:
    try:
        p = proposals.load(proposals.resolve(name))
    except proposals.ProposalError as e:
        raise PromptError(str(e)) from None
    return {"proposal": p.name, "file": p.file, "acceptedBy": list(p.accepted_by)}


def review_run(started=None) -> ReviewRun:
    """The review run's plan (.discipline/review/run.json): its selected units and the project's settings it saved;
    the settings as `plan` would give them now when it saved none. With `started` (the run an input or
    `--run` names), that run's plan: the latest, or one still in progress that a later plan carried
    (`otherRuns`: a nested review run saved over it); a run neither holds is the latest's, which refuses it."""
    try:
        run = review.load(review.RUN, None)
    except (OSError, ValueError) as e:
        raise PromptError(f"{review.RUN.relative_to(review.ROOT)} can't be read: {e}") from None
    run = run if isinstance(run, dict) else {}
    if _run_id(started) and run.get("started") != started:
        others = run.get("otherRuns") if isinstance(run.get("otherRuns"), list) else []
        run = next((o for o in others if isinstance(o, dict) and o.get("started") == started), run)
    selected = run.get("selected") if isinstance(run.get("selected"), list) else []
    project = run.get("project")
    if not isinstance(project, dict):
        project = review.plan_project([s.get("unit") for s in selected if isinstance(s, dict)])
    return ReviewRun(selected, project, run.get("started"))


def _run_id(value) -> bool:
    """Whether `value` names a review run (its start, a number)."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _named_run(path: str | None):
    """The run an input file names (`run`), or None; a file that doesn't read is left to `read_input`."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8")) if path else None
    except (OSError, ValueError):
        return None
    return data.get("run") if isinstance(data, dict) else None


def read_input(path: str | None, run: ReviewRun | None = None) -> dict:
    """The input file a role is given (JSON, an object); one naming another review run than `run` is refused."""
    if not path:
        raise PromptError("this role needs --input FILE")
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise PromptError(f"no input file {path}") from None
    except (OSError, ValueError) as e:
        raise PromptError(f"the input file {path} is not valid JSON: {e}") from None
    if not isinstance(data, dict):
        raise PromptError(f"the input file {path} is not a JSON object")
    mine = data.get("run")
    if run is not None and _run_id(mine) and run.started != mine:
        raise PromptError(f"the input file {path} is for another review run ({js(mine)}, not {js(run.started)}): write it again")
    return data


def _text(data: dict, key: str, path: str) -> str:
    value = data.get(key)
    if not isinstance(value, str):
        raise PromptError(f"the input file {path}: `{key}` must be a string")
    return value


def _items(data: dict, key: str, path: str, kind: type = dict) -> list:
    """A list in the input ([] when absent) whose items are all of `kind` (objects, or strings)."""
    value = data.get(key, [])
    if not isinstance(value, list) or not all(isinstance(x, kind) for x in value):
        raise PromptError(f"the input file {path}: `{key}` must be a list of {'objects' if kind is dict else 'strings'}")
    return value


def render(role: str, a: argparse.Namespace) -> str:
    """The prompt of `role` with the arguments `discipline prompt` was given."""
    if role == "builder":
        return builder_prompt(task_parts(a.task), loop_settings(), a.where or None)
    if role == "repairer":
        data = read_input(a.input)
        fixing = _text(data, "fixing", a.input)
        widened = _items(data, "widened", a.input)
        if any(not isinstance(w.get("path"), str) or not w["path"].strip() for w in widened):
            raise PromptError(f"the input file {a.input}: each of `widened` needs a `path`")
        return builder_prompt(task_parts(a.task), loop_settings(), None, fixing, widened)
    if role == "batch-repairer":
        data = read_input(a.input)
        output = _text(data, "output", a.input)
        return batch_repair_prompt([task_parts(t) for t in a.tasks], loop_settings(), output)
    if role == "slicer":
        return slice_prompt(slice_parts(a.proposal))
    if role == "answers":
        return answers_prompt(*answers_parts())
    if role == "reviewer":
        if not any(u.get("id") == a.unit for u in review.UNITS.get("units") or []):
            raise PromptError(f"unknown unit {a.unit}")
        run = review_run(a.run)
        if a.run is not None and run.started != a.run:
            raise PromptError(f"review run {a.run} is not in progress (the plan is run {js(run.started)}): plan again")
        return reviewer_prompt(run, a.unit)
    run = review_run(_named_run(a.input))
    data = read_input(a.input, run)
    if role in ("skeptic", "second-verifier"):
        findings = _items(data, "findings", a.input)
        scope = _text(data, "scope", a.input)
        return (skeptic_prompt if role == "skeptic" else second_verifier_prompt)(run, findings, scope)
    if role == "fixer":
        return fixer_prompt(run, _items(data, "findings", a.input), _items(data, "assume", a.input),
                            _items(data, "waiting", a.input))
    return delta_prompt(run, _items(data, "units", a.input, str), _items(data, "lenses", a.input),
                        _items(data, "fixedUnits", a.input, str), _items(data, "built", a.input, str),
                        _items(data, "raised", a.input, str))


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="discipline prompt", description="The prompt of one of the loops' agents.")
    sub = p.add_subparsers(dest="role", required=True)
    js_flag = {"action": "store_true", "help": "print {role, prompt, hash} as JSON"}
    b = sub.add_parser("builder", help="the builder of a task")
    b.add_argument("task")
    b.add_argument("--where", help="the worktree it builds in")
    r = sub.add_parser("repairer", help="the builder again, with what is not verified yet")
    r.add_argument("task")
    br = sub.add_parser("batch-repairer", help="the one repair of a batch whose full gate fails")
    br.add_argument("tasks", nargs="+")
    sub.add_parser("slicer", help="the agent writing an accepted proposal's tasks").add_argument("proposal")
    rv = sub.add_parser("reviewer", help="the read-only reviewer of a unit the review run planned")
    rv.add_argument("unit")
    rv.add_argument("--run", type=int, help="the review run it reviews for (the plan's `run`)")
    for name, what in (("skeptic", "the verifier of a batch of findings"),
                       ("second-verifier", "the second verifier of refuted serious findings"),
                       ("fixer", "the fixer of the confirmed findings"),
                       ("delta-reviewer", "the reviewer of the fixer's diff")):
        sub.add_parser(name, help=what)
    sub.add_parser("answers", help="the agent processing the assumptions people answered")
    for name, s in sub.choices.items():
        s.add_argument("--json", **js_flag)
        if name in ("repairer", "batch-repairer", "skeptic", "second-verifier", "fixer", "delta-reviewer"):
            s.add_argument("--input", required=True, metavar="FILE", help="the inputs only the loop has, as JSON")
    return p


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args and not args[0].startswith("-") and args[0] not in ALL_ROLES:
        print(f"discipline prompt: unknown role {args[0]!r} (roles: {', '.join(ALL_ROLES)})", file=sys.stderr)
        return 2
    a = parser().parse_args(args)
    try:
        text = render(a.role, a)
    except PromptError as e:
        print(f"discipline prompt {a.role}: {e}", file=sys.stderr)
        return 2
    if a.json:
        print(json.dumps({"role": a.role, "prompt": text, "hash": prompt_hash(text)}, ensure_ascii=False))
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
