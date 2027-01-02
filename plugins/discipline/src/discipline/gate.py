"""The gate: running the project's full or affected gate, timing and logging each run, and the local
cache of passes.

    discipline gate [--affected [--since REV]] [--no-cache] [--json]
                                      run the full gate (`gate` in .discipline/project.yaml), or with
                                      --affected the checks affected by the changed files (`affectedGate`)

`discipline tasks built` and `discipline build commit` run the gate through `gate_run` and `run_gate`.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import shlex
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import config, paths, review, worktrees
from .tasks import RECORDS, TaskError, all_tasks, changed_since, project


def gate_command() -> str:
    """The project's gate as a command (`gate` in .discipline/project.yaml; backticks around it are
    dropped, as the template's prose sometimes has them)."""
    return str(project().get("gate") or "").strip().strip("`").strip()


GATE_SCOPES = ("full", "affected", "smoke")  # smoke: the smoke command's run (tasks.run_smoke)
RUN_SCOPES = ("full", "affected")  # the scopes gate_run runs
GATE_STEPS = ("verify", "commit")


def gate_row(started: int, seconds: float, passed: bool, scope: str = "full", tree: str = "",
             for_tasks: list[str] | tuple[str, ...] = (), step: str = "") -> dict:
    """One gate run, as the runs log keeps it: {kind: "gate", started (ms), seconds (one decimal), passed,
    scope (full | affected | smoke), tree (the working tree it ran on, "" when unknown), tasks (what it verified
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
CODE_RECORDS = RECORDS + paths.prefixes("build")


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


# The gate cache's place before dag-runner (§3.6), relative to the root: read when the new one is missing,
# for one release, and never written. A repository set up before the cache existed may not ignore it: it
# is never a task's change, nor part of a commit.
LEGACY_GATE_CACHE_FILE = review.LEGACY_GATE_CACHE.relative_to(review.ROOT).as_posix()


def cache_file() -> Path | None:
    """The gate cache: `<git common dir>/discipline/gate.jsonl` (`worktrees.gate_cache_file`), shared by
    every worktree of the repository, so a pass recorded in one counts in all; local to this clone, never
    in a tree. None outside a git repository: nothing is written then."""
    return worktrees.gate_cache_file(review.ROOT)


def legacy_cache_tracked() -> bool:
    """Whether git tracks the old cache file (committed in a repository that didn't ignore it yet). Its rows
    then came from other machines, whose passes say nothing about this one's environment: it is not read."""
    r = subprocess.run(["git", "ls-files", "--error-unmatch", "--", LEGACY_GATE_CACHE_FILE], cwd=review.ROOT,
                       capture_output=True)
    return r.returncode == 0


def _cache_lines() -> list[str]:
    """The cache's lines: the new file's, else (when it is missing) the old file's, unless git tracks it.
    [] when neither can be read."""
    path = cache_file()
    if path is None or not path.exists():
        path = review.LEGACY_GATE_CACHE
        if not path.exists() or legacy_cache_tracked():
            return []
    try:
        return path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return []


def gate_passed_at(command: str | None, code: str, scope: str = "full") -> str:
    """When `command` last passed on the code `code` (`code_tree`) in `scope` (a row without one is the
    full gate's), from the local gate cache (`_cache_lines`); "" when it never did, or the cache is missing or unreadable
    (lines that aren't rows are skipped): a run then. `command` None matches any command: the affected
    gate's command varies with the files it was given, so `discipline build stamp` asks only whether
    some affected run passed on this code."""
    if command == "" or not code:
        return ""
    at = ""
    for line in _cache_lines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if (isinstance(row, dict) and row.get("tree") == code
                and (command is None or row.get("command") == command)
                and (row.get("scope") or "full") == scope):
            at = max(at, str(row.get("at") or "?"))
    return at


def record_pass(command: str, code: str, scope: str = "full") -> None:
    """Remember that `command` passed on `code` in `scope` (full | affected). Only passes are kept; a
    cache that can't be written loses time, never decides the gate. A line left unfinished (a crash
    mid-write) gets its own line, so the new row stays readable. Only the new file is written
    (`cache_file`), never the old one in the review records (`review.LEGACY_GATE_CACHE`)."""
    if not command or not code:
        return
    row = {"tree": code, "command": command, "scope": scope,
           "at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")}
    path = cache_file()
    if path is None:
        return
    try:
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


# The placeholder an `affectedGate` command gets the changed files in, space separated and shell quoted.
# Without it, the command reads them on standard input, one per line.
FILES = "{files}"


def affected_gate_command() -> str:
    """The project's affected gate (`affectedGate` in .discipline/project.yaml): the checks affected by
    the changed files, run while building. "" when unset, not a string, or still a template placeholder
    (`discipline check` reports a value of the wrong type); backticks around it are dropped, as for `gate`."""
    return affected_gate_value(project().get("affectedGate"))


def affected_gate_value(value: object) -> str:
    """An `affectedGate` setting as the command it names: "" when it is not a string, empty, or a template
    placeholder (`<...>`), backticks around it dropped. The one rule for the CLI, the build plan and the
    review plan (`review.plan`), so the builder and the fixer are told the same."""
    if not isinstance(value, str):
        return ""
    value = value.strip().strip("`").strip()
    return "" if value.startswith("<") else value


# The longest `{files}` command the affected gate runs: the shell gets it as one argument, and Linux
# refuses a single argument over 128 KiB (MAX_ARG_STRLEN; E2BIG), so a longer one falls back to the full
# gate rather than crash. Standard input has no such limit.
MAX_COMMAND = 100_000


def affected_command(template: str, files: list[str]) -> tuple[str, str | None]:
    """The affected gate's command for `files`, and what it reads on standard input: with `{files}`, the
    files shell quoted and space separated in its place, and nothing on standard input (None: closed);
    without, the command as it is, given the files one per line."""
    if FILES in template:
        return template.replace(FILES, " ".join(shlex.quote(f) for f in files)), None
    return template, "".join(f + "\n" for f in files)


def default_since() -> str:
    """What the affected gate compares the working tree with when `--since` isn't given: the base of the
    task being built (the builder's .discipline/build/task.json, or else the one task building), or HEAD."""
    tid = ""
    try:
        task_file = paths.get("build", review.ROOT) / "task.json"
        tid = str(json.loads(task_file.read_text(encoding="utf-8")).get("id") or "")
    except (OSError, ValueError, AttributeError):
        tid = ""
    candidates = [t for t in all_tasks() if t.status == "building" and t.base and (not tid or t.id == tid)]
    if len(candidates) == 1 and review.tree_exists(candidates[0].base):
        return candidates[0].base
    return "HEAD"


def task_of_base(base: str) -> str:
    """The task building from `base`, if one is ("" when none or several)."""
    ids = [t.id for t in all_tasks() if t.status == "building" and t.base == base]
    return ids[0] if len(ids) == 1 else ""


def resolve_tree(rev: str) -> str:
    """The tree `rev` (a commit, a branch, a tag or a tree) names; TaskError when git knows none."""
    r = subprocess.run(["git", "rev-parse", "--verify", "--quiet", f"{rev}^{{tree}}"], cwd=review.ROOT,
                       capture_output=True, text=True)
    if r.returncode != 0 or not r.stdout.strip():
        raise TaskError(f"--since {rev}: git knows no commit or tree by that name")
    return r.stdout.strip()


def affected_files(base: str, now: str) -> tuple[list[str], list[str]]:
    """The code files changed between the trees `base` and `now`: (those still there, those deleted). The
    records (`CODE_RECORDS`: docs/, .agents/, .discipline/review/, .discipline/build/) are left out, as from the
    code the gate cache keys a pass by: starting a task changes its task file and proposal, every gate run
    appends to the runs log, and none of that is code for the affected checks; the full gate before the
    commit checks them."""
    changed = [f for f in changed_since(base, now) if not f.startswith(CODE_RECORDS)]
    out = review._git("diff", "--name-only", "-z", "--no-renames", "--diff-filter=D", base, now).decode()
    deleted = {p for p in out.split("\0") if p}
    return [f for f in changed if f not in deleted], [f for f in changed if f in deleted]


@dataclass
class GateRun:
    """One gate, run or reused: whether it passed, the last lines of its output, when it passed before
    ("" when it ran), the scope that ran (`full` when `affected` had to fall back), the command as run,
    why the scope or the run differs from what was asked ("" when it doesn't), and the files it was given."""
    passed: bool
    tail: str
    reused: str
    scope: str
    command: str
    note: str = ""
    files: list[str] = field(default_factory=list)

    def as_json(self) -> dict:
        return {"passed": self.passed, "scope": self.scope, "command": self.command, "files": self.files,
                "reused": self.reused, "note": self.note, "tail": self.tail}


def gate_run(scope: str = "full", for_tasks: list[str] | tuple[str, ...] = (), step: str = "", tree: str = "",
             cache: bool = True, since: str = "") -> GateRun:
    """Run the full or the affected gate in the repository (`run_gate` returns the full one's result as a tuple).

    The affected gate (`affectedGate`) is given the code files changed between `since` (default
    `default_since`) and the working tree (`affected_files`: the records and deleted files left out)
    as `{files}` or on standard input. Without an `affectedGate`, or when the only
    changes are deletions, the full gate runs instead and the note says so; with no changed files at
    all nothing runs and it passes, saying so. Each run is timed and logged with its scope (`gate_row`),
    and passes are cached by scope, command and code (`code_tree`); for the affected gate the files
    given are part of the command it is keyed by. A `{files}` command longer than `MAX_COMMAND` (thousands
    of changed files) runs the full gate instead, saying so."""
    if scope not in RUN_SCOPES:
        raise ValueError(f"scope must be one of {', '.join(RUN_SCOPES)}, not {scope!r}")
    if not tree:
        try:
            tree = review.snapshot_tree()
        except (OSError, subprocess.CalledProcessError):
            tree = ""
    note, stdin, files, key = "", None, [], ""
    if scope == "affected":
        template = affected_gate_command()
        if not template:
            scope, note = "full", f"no `affectedGate` in {config.rel('project', review.ROOT)}: the full gate runs instead"
        elif not tree:
            scope, note = "full", "the working tree couldn't be read, so the changed files aren't known: the full gate runs instead"
        else:
            rev = since or default_since()
            files, deleted = affected_files(resolve_tree(rev), tree)
            if not files and not deleted:
                return GateRun(True, "", "", "affected", template, f"no files changed since {rev[:12]}: nothing to check")
            if not files:
                scope, note = "full", (f"only deleted files changed since {rev[:12]} ({', '.join(deleted[:5])}"
                                       f"{' …' if len(deleted) > 5 else ''}): the full gate runs instead")
            else:
                command, stdin = affected_command(template, files)
                key = command if stdin is None else command + "\n" + stdin
                if stdin is None and len(command.encode("utf-8", "surrogateescape")) > MAX_COMMAND:
                    scope, note = "full", (f"too many changed files for {FILES} ({len(files)}; the command would be "
                                           "longer than the system allows): the full gate runs instead (an "
                                           "`affectedGate` without {files} reads them on standard input, which has no limit)")
    if scope == "full":
        files = []
        command = gate_command()
        if not command or command.startswith("<"):
            raise TaskError(f"no gate command: set `gate` in {config.rel('project', review.ROOT)} to the command that runs it")
        key = command
    code = code_tree(tree)
    if cache and (at := gate_passed_at(key, code, scope)):
        return GateRun(True, f"the {'affected ' if scope == 'affected' else ''}gate passed on this code at {at}", at,
                       scope, command, note, files)
    started, clock = review.now_ms(), time.monotonic()
    if scope == "affected":
        r = subprocess.run(command, shell=True, cwd=review.ROOT, capture_output=True, text=True,
                           input=stdin if stdin is not None else None,
                           stdin=subprocess.DEVNULL if stdin is None else None)
    else:
        r = subprocess.run(command, shell=True, cwd=review.ROOT, capture_output=True, text=True)
    record_gate(gate_row(started, time.monotonic() - clock, r.returncode == 0, scope, tree, for_tasks, step))
    if r.returncode == 0:
        record_pass(key, code, scope)
    tail = "\n".join((r.stdout + r.stderr).strip().splitlines()[-25:])
    return GateRun(r.returncode == 0, tail, "", scope, command, note, files)


def run_gate(scope: str = "full", for_tasks: list[str] | tuple[str, ...] = (), step: str = "",
             tree: str = "", cache: bool = True) -> tuple[bool, str, str]:
    """Run the gate in the repository: (passed, the last lines of its output, when it passed before).
    Each run is timed and logged in the runs log (`gate_row`); `tree` is the working tree it runs on,
    snapshotted here before the run when the caller hasn't (what the gate itself writes is not what it
    judged). With `cache`, a gate that already passed with the same command on the same code
    (`code_tree`: the records left out) isn't run again: (True, "the gate passed on this code at <at>",
    <at>), and nothing is logged, as nothing ran. Every pass is remembered in the local gate cache.
    `scope` "affected" runs the affected gate (`gate_run`)."""
    run = gate_run(scope, for_tasks, step, tree, cache)
    return run.passed, run.tail, run.reused


GATE_HELP = """Run the project's gate: `discipline gate [--affected [--since REV]] [--no-cache] [--json]`.

Without --affected, the full gate (`gate` in .discipline/project.yaml). With --affected, the affected
gate (`affectedGate`): the checks affected by the code files changed between REV and the working tree
(the records under docs/, .agents/, .discipline/review/ and .discipline/build/ left out), run while building;
the full gate still runs before every commit. The command gets the changed files in
place of `{files}` (space separated, shell quoted), or, without `{files}`, on standard input, one per
line. REV defaults to the base of the task being built (or the one task building), else HEAD. Deleted
files aren't given (nothing is left to check in them): when the only changes are deletions, the full
gate runs. No changed files: nothing runs, and it passes. No `affectedGate`: the full gate runs, and
says so.

Each run is timed and logged in .discipline/review/runs.jsonl with its scope (full | affected); a pass is
remembered in the gate cache, <git common dir>/discipline/gate.jsonl (local, shared by every worktree), by scope, command, files and code (the records under
docs/, .agents/, .discipline/review/ and .discipline/build/ left out), and not run again on the same code
unless --no-cache. Exit status: 0 passed, 1 failed, 2 not run (no gate command, an unknown REV, --since without --affected).
"""


def main(argv: list[str] | None = None) -> int:
    """`discipline gate`: run the full or the affected gate (`gate_run`)."""
    p = argparse.ArgumentParser(prog="discipline gate", description=GATE_HELP,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--affected", action="store_true",
                   help="run only the checks affected by the changed files (`affectedGate`)")
    p.add_argument("--since", default="", metavar="REV",
                   help="with --affected, compare with this commit or tree (default: the base of the task being built, else HEAD)")
    p.add_argument("--no-cache", action="store_true", help="run the gate even when it already passed on this code")
    p.add_argument("--json", action="store_true", help="print the result as JSON (one line)")
    a = p.parse_args(argv)
    if a.since and not a.affected:
        p.error("--since compares the changed files for the affected gate: use it with --affected")
    try:
        since = a.since or (default_since() if a.affected else "")
        task = task_of_base(since) if since and since != "HEAD" else ""
        run = gate_run("affected" if a.affected else "full", [task] if task else [], "", "", not a.no_cache, since)
    except (TaskError, config.ConfigError) as e:
        print(str(e), file=sys.stderr)
        return 2
    if a.json:
        print(json.dumps(run.as_json()))
        return 0 if run.passed else 1
    if run.note:
        print(run.note)
    what = "the affected gate" if run.scope == "affected" else "the gate"
    if run.reused:
        print(f"{what} passed on this code at {run.reused}; not run again (`--no-cache` runs it)")
    elif run.passed and (run.files or run.scope == "full"):
        print(f"{what} passed (`{run.command}`" + (f", {len(run.files)} changed files" if run.files else "") + ")")
    elif not run.passed:
        print(f"{what} (`{run.command}`) fails:\n{run.tail}", file=sys.stderr)
    return 0 if run.passed else 1
