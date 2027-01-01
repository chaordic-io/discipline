"""Run worktrees, claims and locks in git's common directory, and delivery by merge
(docs/proposals/dag-runner.md §3.6; docs/SPEC.md §6.9 "Run worktrees, claims and delivery").

- **A run's worktree and branch:** `discipline/run/<run>` from the target's head, checked out in
  `.discipline/worktrees/<run>/` of the primary worktree, with the project's `worktreeSetup` command run
  there first (`create`). Task worktrees for parallel builds are made from it as `discipline build prepare
  --worktree` makes them (`task_worktree`). After the last delivery, a run's worktree and branch are
  removed; when not delivered they are kept, with the reason (`finish`).
- **Claims** (`claim`, `held_elsewhere`, `release`): one file per claimed task, unit and owned-path lock in
  `<git common dir>/discipline/claims/`, shared by every worktree, naming its run and process (its pid and
  start time). A claim lapses when its process is gone; a reused pid has another start time, so it
  doesn't keep the claim.
- **Locks** (`lock`): one holder at a time across runs, in `<git common dir>/discipline/locks/`, lapsing
  as claims do; delivery takes `delivery`.
- **The gate cache's place** (`gate_cache_file`): `<git common dir>/discipline/gate.jsonl`, so a pass
  counts in every worktree (`gate.py` reads and writes it).
- **Delivery by merge** (`deliver`), under the delivery lock: a fast-forward when the target hasn't moved,
  else a merge of the target in a temporary worktree at the run's commit, gated by the full gate on
  exactly that tree and committed with a `Verified:` line, then a fast-forward. A target checked out in a
  worktree is fast-forwarded with `git merge --ff-only` there; when git refuses, the delivery waits. A
  conflict, or a failing gate, stops the delivery and never touches the target. Nothing is pushed or forced.

Standard library only; POSIX (claims are guarded by `fcntl.flock`, as the runner's process groups need
POSIX already).
"""
from __future__ import annotations

import contextlib
import datetime as dt
import fcntl
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
from collections.abc import Iterator
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

from . import config

STATE = "discipline"                       # <git common dir>/discipline/
CLAIMS = "claims"
LOCKS = "locks"
GATE_CACHE = "gate.jsonl"
WORKTREES = Path(".discipline") / "worktrees"
BRANCH = "discipline/run/"
KINDS = ("task", "unit", "path")
DELIVERY = "delivery"                      # the lock one delivery at a time holds
RUN_ENV = "DISCIPLINE_RUN"                 # the run a CLI command works for, set by the runner
RUN_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\Z")
LOCK_TIMEOUT = 1800.0                      # seconds a delivery waits for the lock when `build.deliveryWait` is unset
# Environment variables git exports to the hooks it runs; a git command started with them works on that
# repository whatever its directory (E5).
GIT_LEAKS = ("GIT_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_PREFIX")
# What no node of a run inherits, command or agent: these and `CLAUDE_PROJECT_DIR` would point it at another
# checkout (`run.ENV_LEAKS`, `runner_claude.LEAKS`; one definition).
ENV_LEAKS = (*GIT_LEAKS, "CLAUDE_PROJECT_DIR")


class WorktreeError(RuntimeError):
    """A run worktree, claim or delivery that can't be made: not a git repository, a branch that exists, an
    unknown target."""


class SetupFailed(WorktreeError):
    """`worktreeSetup` failed in a new run worktree: the run stops, with its output."""

    def __init__(self, message: str, output: str) -> None:
        super().__init__(message)
        self.output = output


class LockBusy(WorktreeError):
    """A lock another live process holds past the wait: `holder` is its file's content."""

    def __init__(self, message: str, holder: dict) -> None:
        super().__init__(message)
        self.holder = holder


def _env() -> dict:
    return {k: v for k, v in os.environ.items() if k not in GIT_LEAKS}


def _git(cwd: Path | str, *args: str, check: bool = True, data: str | None = None) -> subprocess.CompletedProcess:
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, input=data, env=_env())
    if check and r.returncode != 0:
        raise WorktreeError(f"git {' '.join(args[:3])} failed: {(r.stderr or r.stdout).strip()[:500]}")
    return r


def common_dir(cwd: Path | str) -> Path:
    """git's common directory for the repository `cwd` is in (`git rev-parse --git-common-dir`): the same
    from every worktree. WorktreeError outside a git repository."""
    r = _git(cwd, "rev-parse", "--git-common-dir", check=False)
    out = r.stdout.strip()
    if r.returncode != 0 or not out:
        raise WorktreeError(f"not in a git repository: {cwd}")
    path = Path(out)
    return (path if path.is_absolute() else Path(cwd) / path).resolve()


def state_dir(cwd: Path | str) -> Path:
    """`<git common dir>/discipline/`: claims, locks and the gate cache, shared by every worktree."""
    return common_dir(cwd) / STATE


@lru_cache(maxsize=32)
def _gate_cache_file(root: str) -> Path | None:
    try:
        return state_dir(root) / GATE_CACHE
    except (WorktreeError, OSError):
        return None


def gate_cache_file(root: Path | str) -> Path | None:
    """The gate cache, `<git common dir>/discipline/gate.jsonl` (None outside a git repository), so a pass
    recorded in one worktree counts in every other. Worked out once per root and process."""
    return _gate_cache_file(str(Path(root).resolve()))


def primary_worktree(cwd: Path | str) -> Path:
    """The repository's primary worktree: the first entry of `git worktree list --porcelain`, the same from
    every linked worktree (git run without the GIT_* variables a hook sets). The one helper for it: run
    records (`runs.runs_dir`) and run worktrees live in the same checkout."""
    r = _git(cwd, "worktree", "list", "--porcelain", check=False)
    if r.returncode != 0:
        raise WorktreeError(f"not in a git repository: {cwd} ({r.stderr.strip()})")
    for line in r.stdout.splitlines():
        if line.startswith("worktree "):
            return Path(line[len("worktree "):])
    raise WorktreeError(f"git listed no worktree for {cwd}")


def current_run() -> str:
    """The run a command works for: `DISCIPLINE_RUN`, which the runner sets for the commands it starts; ""
    for a person's command, which then leaves out every live run's claims."""
    return os.environ.get(RUN_ENV, "").strip()


# --- processes ---------------------------------------------------------------------------------------

def process_start(pid: object) -> str:
    """When process `pid` started, as a string that differs for a reused pid ("" when there is no such
    process, or it is a zombie): the start time in clock ticks from /proc where there is one (Linux), else
    `ps -o lstart=`. The same method every time on one machine, so two readings compare."""
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
        return ""
    if Path("/proc/self/stat").exists():
        try:
            text = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""
        fields = text.rsplit(")", 1)[-1].split()  # the command name, in parentheses, may hold spaces
        if len(fields) < 20 or fields[0] in ("Z", "X"):
            return ""
        return "proc:" + fields[19]  # field 22 of proc(5), starttime; fields[0] is field 3
    r = subprocess.run(["ps", "-o", "stat=,lstart=", "-p", str(pid)], capture_output=True, text=True)
    out = r.stdout.strip()
    if r.returncode != 0 or not out or out.startswith("Z"):
        return ""
    return "ps:" + " ".join(out.split()[1:])


def this_process() -> dict:
    """{pid, start} of this process, as a claim names it."""
    pid = os.getpid()
    return {"pid": pid, "start": process_start(pid)}


def alive(holder: object) -> bool:
    """Whether the process a claim or lock names still runs: the same pid with the same start time."""
    if not isinstance(holder, dict):
        return False
    start = holder.get("start")
    return isinstance(start, str) and bool(start) and process_start(holder.get("pid")) == start


# --- claims and locks --------------------------------------------------------------------------------

@contextlib.contextmanager
def _mutex(folder: Path, shared: bool = False) -> Iterator[None]:
    """Every change to the claims or locks in `folder` happens under this lock (`shared` to read), so
    finding a lapsed claim and taking its place is one step."""
    folder.mkdir(parents=True, exist_ok=True)
    fd = os.open(folder / ".mutex", os.O_RDWR | os.O_CREAT, 0o644)
    try:
        fcntl.flock(fd, fcntl.LOCK_SH if shared else fcntl.LOCK_EX)
        yield
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


def _name(kind: str, key: str) -> str:
    """A claim's file name: the kind and the key, quoted (a long key by its hash)."""
    quoted = quote(key, safe="")
    if len(quoted) > 200:
        quoted = "sha256-" + hashlib.sha256(key.encode("utf-8")).hexdigest()
    return f"{kind}-{quoted}.json"


def _read(path: Path) -> dict | None:
    """A claim or lock file's content; None when it can't be read or isn't one (a write cut short)."""
    try:
        row = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return None
    if not isinstance(row, dict) or not isinstance(row.get("run"), str) or not isinstance(row.get("key", ""), str):
        return None
    return row


def _create(path: Path, row: dict) -> bool:
    """Write `row` to `path` only if no file is there (`O_CREAT|O_EXCL`); False when one is."""
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    except FileExistsError:
        return False
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(row, sort_keys=True) + "\n")
    return True


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _claim_files(folder: Path) -> list[tuple[Path, dict | None]]:
    if not folder.is_dir():
        return []
    return [(p, _read(p)) for p in sorted(folder.glob("*.json"))]


def _overlap(kind: str, a: str, b: str) -> bool:
    if kind != "path":
        return a == b
    from .tasks import overlaps  # noqa: PLC0415 -- tasks imports this module lazily
    return overlaps([a], [b])


def claim(cwd: Path | str, run: str, items: list[tuple[str, str]], process: dict | None = None) -> list[dict]:
    """Claim every (kind, key) of `items` for `run`, all or none: [] when they are the run's now, else the
    live claims of other runs in the way (a path lock is in the way when the paths overlap: equal, or one
    a folder of the other). A claim of the run's own is kept, and taken over by `process` when the
    process that made it is gone (a resumed run). Lapsed claims are removed on the way."""
    if not RUN_ID.match(run or ""):
        raise WorktreeError(f"a claim names its run: {run!r} is not a run id")
    bad = [kind for kind, _ in items if kind not in KINDS]
    if bad:
        raise WorktreeError(f"a claim is one of {', '.join(KINDS)}, not {bad[0]!r}")
    process = process or this_process()
    folder = state_dir(cwd) / CLAIMS
    with _mutex(folder):
        live = []
        for path, row in _claim_files(folder):
            if row is not None and alive(row):
                live.append((path, row))
            else:
                path.unlink(missing_ok=True)  # its process is gone (or a write was cut short)
        others = [row for _, row in live if row["run"] != run]
        conflicts: list[dict] = []
        for kind, key in items:
            for row in others:
                if row.get("kind") == kind and _overlap(kind, key, str(row.get("key"))) and row not in conflicts:
                    conflicts.append(row)
        if conflicts:
            return conflicts
        mine = {(row.get("kind"), row.get("key")) for _, row in live if row["run"] == run}
        made: list[Path] = []
        for kind, key in dict.fromkeys(items):
            if (kind, key) in mine:
                continue
            path = folder / _name(kind, key)
            row = {"kind": kind, "key": key, "run": run, "pid": process.get("pid"), "start": process.get("start"),
                   "at": _now()}
            if not _create(path, row):
                for p in made:
                    p.unlink(missing_ok=True)
                raise WorktreeError(f"{path} appeared while claiming it: nothing claimed")
            made.append(path)
    return []


def claim_task(cwd: Path | str, run: str, tid: str, owns: list[str], process: dict | None = None) -> list[dict]:
    """Claim a task and locks on its owned paths for `run` (`claim`): [] when they are the run's."""
    return claim(cwd, run, [("task", tid), *(("path", p) for p in owns)], process)


def claim_units(cwd: Path | str, run: str, units: list[str], process: dict | None = None) -> tuple[list[str], list[dict]]:
    """Claim each of `units` for `run` on its own: (the units claimed, the other runs' claims that held
    the rest)."""
    taken: list[str] = []
    held: list[dict] = []
    for uid in units:
        refused = claim(cwd, run, [("unit", uid)], process)
        if refused:
            held += refused
        else:
            taken.append(uid)
    return taken, held


def claims(cwd: Path | str) -> list[dict]:
    """The live claims, each with its kind, key, run, pid, start and when it was made. Nothing is removed:
    a lapsed claim is only skipped. [] outside a git repository."""
    try:
        folder = state_dir(cwd) / CLAIMS
    except WorktreeError:
        return []
    if not folder.is_dir():
        return []
    with _mutex(folder, shared=True):
        return [row for _, row in _claim_files(folder) if row is not None and alive(row)]


def held_elsewhere(cwd: Path | str, run: str = "") -> dict[str, dict[str, str]]:
    """{kind: {key: run}} of the live claims of runs other than `run` (every run's when it is ""): what
    `build plan`, `tasks plan` and `review plan` leave out. Empty when there are none, or the claims can't
    be read: a plan never fails on them."""
    out: dict[str, dict[str, str]] = {kind: {} for kind in KINDS}
    try:
        rows = claims(cwd)
    except OSError:
        return out
    for row in rows:
        if row["run"] != run and row.get("kind") in out:
            out[row["kind"]][str(row.get("key"))] = row["run"]
    return out


def release(cwd: Path | str, run: str, items: list[tuple[str, str]] | None = None) -> int:
    """Remove `run`'s claims (only `items` when given): when the run finishes or stops, or a task's
    sub-graph ends. Returns how many were removed."""
    try:
        folder = state_dir(cwd) / CLAIMS
    except WorktreeError:
        return 0
    if not folder.is_dir():
        return 0
    wanted = set(items) if items is not None else None
    n = 0
    with _mutex(folder):
        for path, row in _claim_files(folder):
            if row is not None and row["run"] == run and (wanted is None or (row.get("kind"), row.get("key")) in wanted):
                path.unlink(missing_ok=True)
                n += 1
    return n


@contextlib.contextmanager
def lock(cwd: Path | str, name: str, run: str, timeout: float = LOCK_TIMEOUT, poll: float = 0.2,
         process: dict | None = None) -> Iterator[dict]:
    """Hold the lock `name` for `run`, one holder at a time across every run and worktree: waits while
    another live process holds it, up to `timeout` seconds (then LockBusy, naming the holder). A lock
    whose process is gone lapses. Not re-entrant: a second hold by the same process waits too."""
    process = process or this_process()
    folder = state_dir(cwd) / LOCKS
    path = folder / f"{name}.json"
    token = secrets.token_hex(8)
    deadline = time.monotonic() + max(0.0, timeout)
    while True:
        with _mutex(folder):
            holder = _read(path)
            if holder is None or not alive(holder):
                path.unlink(missing_ok=True)
                mine = {"kind": "lock", "key": name, "run": run, "pid": process.get("pid"),
                        "start": process.get("start"), "at": _now(), "token": token}
                if not _create(path, mine):
                    raise WorktreeError(f"{path} appeared while taking it")
                holder = None
        if holder is None:
            break
        if time.monotonic() >= deadline:
            raise LockBusy(f"the {name} lock is held by run {holder.get('run')} (pid {holder.get('pid')})", holder)
        time.sleep(poll)
    try:
        yield {"run": run, "token": token}
    finally:
        with _mutex(folder):
            held = _read(path)
            if held is not None and held.get("token") == token:
                path.unlink(missing_ok=True)


# --- run worktrees -----------------------------------------------------------------------------------

def _check_run(run: str) -> None:
    """WorktreeError unless `run` is a run id (RUN_ID): a run's paths and branch are built from it, so an id
    such as `../x` would lead out of `.discipline/worktrees/`."""
    if not RUN_ID.match(run or ""):
        raise WorktreeError(f"{run!r} is not a run id")


def branch_of(run: str) -> str:
    """A run's branch: `discipline/run/<run>`."""
    return BRANCH + run


def worktree_of(cwd: Path | str, run: str) -> Path:
    """A run's worktree: `.discipline/worktrees/<run>/` of the primary worktree."""
    _check_run(run)
    return primary_worktree(cwd) / WORKTREES / run


def setup_command(root: Path | str) -> str:
    """The project's `worktreeSetup` (project settings at `root`): the command run in a new run worktree
    first. "" when unset, not a string, a template placeholder (`<...>`), or the settings can't be read;
    backticks around it are dropped, as for `gate`."""
    try:
        project = config.load("project", Path(root), default={})
    except (config.ConfigError, OSError):
        return ""
    value = project.get("worktreeSetup") if isinstance(project, dict) else None
    if not isinstance(value, str):
        return ""
    value = value.strip().strip("`").strip()
    return "" if value.startswith("<") else value


def _rev(cwd: Path | str, ref: str) -> str:
    r = _git(cwd, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}", check=False)
    return r.stdout.strip() if r.returncode == 0 else ""


def _ignore_worktrees(primary: Path) -> None:
    """Keep `.discipline/worktrees/` out of `git status` in the person's checkout, whatever its .gitignore
    says: a .gitignore of `*` inside it ignores the folder's content, itself included."""
    folder = primary / WORKTREES
    folder.mkdir(parents=True, exist_ok=True)
    ignore = folder / ".gitignore"
    if not ignore.exists():
        ignore.write_text("# discipline: run worktrees (docs/SPEC.md §6.9), never committed\n*\n", encoding="utf-8")


def _remove_worktree(primary: Path, path: Path) -> None:
    """Remove the worktree at `path`; what git leaves of it is deleted only inside `.discipline/worktrees/`."""
    _git(primary, "worktree", "remove", "--force", str(path), check=False)
    folder, where = (primary / WORKTREES).resolve(), path.resolve()
    if path.exists() and where != folder and where.is_relative_to(folder):
        shutil.rmtree(path, ignore_errors=True)
    _git(primary, "worktree", "prune", check=False)


def create(cwd: Path | str, run: str, target: str = "") -> dict:
    """Make run `run`'s branch from the target's head and check it out in its worktree, then run
    `worktreeSetup` there (the settings as the target has them). `target` is a branch, by default the one
    the primary worktree has checked out. A failing setup removes the worktree and branch again (nothing
    was built there) and raises SetupFailed with its output. Returns {run, branch, path, target, base,
    setup, output}."""
    _check_run(run)
    primary = primary_worktree(cwd)
    if not target:
        r = _git(primary, "symbolic-ref", "--short", "-q", "HEAD", check=False)
        target = r.stdout.strip()
        if not target:
            raise WorktreeError("the primary worktree has no branch checked out: name the target branch")
    base = _rev(primary, f"refs/heads/{target}")
    if not base:
        raise WorktreeError(f"no branch {target!r} to start the run from")
    branch, path = branch_of(run), primary / WORKTREES / run
    if path.exists():
        raise WorktreeError(f"run {run} has a worktree already ({path})")
    if _rev(primary, f"refs/heads/{branch}"):
        raise WorktreeError(f"the branch {branch} exists already")
    _ignore_worktrees(primary)
    _git(primary, "worktree", "add", "-q", "-b", branch, str(path), base)
    command, output = setup_command(path), ""
    if command:
        r = subprocess.run(command, shell=True, cwd=path, capture_output=True, text=True, stdin=subprocess.DEVNULL,
                           env=_env())
        output = "\n".join((r.stdout + r.stderr).strip().splitlines()[-40:])
        if r.returncode != 0:
            _remove_worktree(primary, path)
            _git(primary, "update-ref", "-d", f"refs/heads/{branch}", base, check=False)
            raise SetupFailed(f"`worktreeSetup` (`{command}`) failed in the run's worktree (exit {r.returncode}); "
                              f"the run stops:\n{output}", output)
    return {"run": run, "branch": branch, "path": str(path), "target": target, "base": base, "setup": command,
            "output": output}


def _cli(cwd: Path | str, *args: str, extra: dict | None = None) -> subprocess.CompletedProcess:
    """This CLI (`python -m discipline`, from this package's folder) in `cwd`."""
    src = str(Path(__file__).resolve().parents[1])
    env = _env()
    env["PYTHONPATH"] = src + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    env.update(extra or {})
    return subprocess.run([sys.executable, "-m", "discipline", *args], cwd=cwd, capture_output=True, text=True,
                          env=env, stdin=subprocess.DEVNULL)


def task_worktree(run_path: Path | str, tid: str, run: str = "") -> dict:
    """A task worktree made from a run's worktree, for `build.concurrency` > 1: what `discipline build
    prepare <task> --worktree` makes, run in the run's worktree (so it starts from the run's commit).
    Returns that command's answer; WorktreeError with its message when it refuses."""
    r = _cli(run_path, "build", "prepare", tid, "--worktree", extra={RUN_ENV: run} if run else None)
    if r.returncode != 0:
        raise WorktreeError(f"`discipline build prepare {tid} --worktree` refused: {(r.stderr or r.stdout).strip()[:500]}")
    return json.loads(r.stdout.strip().splitlines()[-1])


def _is_ancestor(cwd: Path | str, a: str, b: str) -> bool:
    return _git(cwd, "merge-base", "--is-ancestor", a, b, check=False).returncode == 0


def _note(primary: Path, run: str, **fields) -> None:
    """Write `fields` into the run's run.json, when the run has one (`.discipline/runs/<run>/`)."""
    folder = primary / ".discipline" / "runs" / run
    if not (folder / "run.json").is_file():
        return
    from .runs import Run  # noqa: PLC0415 -- runs imports modules that import this one
    try:
        Run(folder).update(**fields)
    except (OSError, ValueError):
        pass


def uncommitted(path: Path | str) -> list[str]:
    """The paths in the worktree at `path` with uncommitted changes (staged, unstaged or untracked), each
    whole and unquoted, in `git status` order; a rename or copy names its new path. Read from `git status
    --porcelain -z`, whose entries are `XY <path>` separated by NULs (a rename's origin path is the entry
    after it), never stripped: a leading space is the status column."""
    out = _git(path, "status", "--porcelain", "-z", check=False).stdout
    entries, paths = out.split("\0"), []
    i = 0
    while i < len(entries):
        entry = entries[i]
        i += 1
        if len(entry) < 4:
            continue
        paths.append(entry[3:])
        if entry[0] in "RC":
            i += 1  # the origin path of a rename or copy
    return paths


def finish(cwd: Path | str, run: str, target: str, reason: str = "") -> dict:
    """The end of a run: its claims released; its worktree and branch removed when its branch is
    delivered (in the target) and the worktree holds nothing uncommitted, else kept, with the reason
    (`reason`, or why it wasn't delivered), which goes into the run's run.json as `kept`. Returns
    {run, branch, path, removed, reason}."""
    _check_run(run)
    primary = primary_worktree(cwd)
    release(primary, run)
    branch, path = branch_of(run), primary / WORKTREES / run
    tip, into = _rev(primary, f"refs/heads/{branch}"), _rev(primary, f"refs/heads/{target}")
    why = reason
    if not why and tip and not (into and _is_ancestor(primary, tip, into)):
        why = f"not delivered: {branch} has commits {target} doesn't"
    if not why and path.exists():
        dirty = uncommitted(path)
        if dirty:
            why = f"its worktree has uncommitted changes: {', '.join(dirty[:5])}"
    out = {"run": run, "branch": branch, "path": str(path), "removed": False, "reason": why}
    if why:
        _note(primary, run, kept=why)
        return out
    if path.exists():
        _remove_worktree(primary, path)
    if tip:
        _git(primary, "update-ref", "-d", f"refs/heads/{branch}", tip, check=False)
    out["removed"] = True
    return out


# --- delivery ----------------------------------------------------------------------------------------

def checked_out_in(cwd: Path | str, branch: str) -> Path | None:
    """The worktree that has `branch` checked out, if one does."""
    r = _git(cwd, "worktree", "list", "--porcelain", check=False)
    path = None
    for line in r.stdout.splitlines():
        if line.startswith("worktree "):
            path = Path(line[len("worktree "):])
        elif line == f"branch refs/heads/{branch}" and path is not None:
            return path
    return None


def delivery_wait(root: Path | str) -> float:
    """Seconds a delivery waits for the delivery lock: the project's `build.deliveryWait` (project settings
    at `root`), in minutes, a positive number (docs/SPEC.md §6.9; decided 2027-01-01, was
    docs/assumptions/dag-runner.md#a46); LOCK_TIMEOUT (30 minutes) when unset, not a positive number, or
    the settings can't be read (`discipline check` warns about a malformed value)."""
    try:
        project = config.load("project", Path(root), default={})
    except (config.ConfigError, OSError):
        return LOCK_TIMEOUT
    build = project.get("build") if isinstance(project, dict) else None
    value = build.get("deliveryWait") if isinstance(build, dict) else None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 < value < float("inf"):
        return LOCK_TIMEOUT
    return float(value) * 60


def deliver(cwd: Path | str, run: str, target: str, lock_timeout: float | None = None,
            process: dict | None = None, poll: float = 0.2) -> dict:
    """Deliver run `run`'s branch to the branch `target`, under the delivery lock (one delivery at a time
    across runs). Returns {state, how, commit, target, reason, ...}, also written into the run's run.json
    as `delivery`, for a later retry (dag-runner task 09):
    - `delivered`: the target was fast-forwarded (`how`: `fast-forward`, or `merge` when the target had
      moved and a gated merge commit was made first), or held the run's work already (`up to date`);
    - `waiting`: git refused to fast-forward a target checked out in a worktree (its uncommitted changes
      would be overwritten), the target moved meanwhile, or another delivery held the lock too long; the
      run's work (and any merge commit) stays on its branch;
    - `stopped`: merging the target conflicts (`conflicts` names the files), or the gate fails on the
      merged tree (`tail`); the target is untouched.
    The lock is waited for up to `lock_timeout` seconds; None reads `build.deliveryWait` from the
    primary worktree's project settings (delivery_wait). Never pushes, never forces."""
    _check_run(run)
    primary = primary_worktree(cwd)
    branch = branch_of(run)
    if branch == target:
        raise WorktreeError("a run delivers to another branch than its own")
    if lock_timeout is None:
        lock_timeout = delivery_wait(primary)
    try:
        with lock(primary, DELIVERY, run, lock_timeout, poll=poll, process=process):
            result = _deliver(primary, run, branch, target)
    except LockBusy as e:
        result = {"state": "waiting", "how": "", "commit": "", "target": target,
                  "reason": f"another delivery (run {e.holder.get('run')}) held the lock past {lock_timeout:g} s"}
    _note(primary, run, delivery={**result, "at": _now()})
    return result


def _deliver(primary: Path, run: str, branch: str, target: str) -> dict:
    tip = _rev(primary, f"refs/heads/{branch}")
    old = _rev(primary, f"refs/heads/{target}")
    if not tip:
        raise WorktreeError(f"run {run} has no branch {branch}")
    if not old:
        raise WorktreeError(f"no branch {target!r} to deliver to")
    if _is_ancestor(primary, tip, old):
        return {"state": "delivered", "how": "up to date", "commit": old, "target": target, "reason": ""}
    extra: dict = {}
    if _is_ancestor(primary, old, tip):
        new, how = tip, "fast-forward"
    else:
        merged = _merge(primary, run, tip, target, old)
        if merged["state"] != "merged":
            return merged
        new, how = merged["commit"], "merge"
        extra = {"verified": merged["verified"]}
        _advance(primary, branch, tip, new)
    return {**_fast_forward(primary, target, old, new), "how": how, **extra}


def _merge(primary: Path, run: str, tip: str, target: str, old: str) -> dict:
    """Merge the target (`old`) into a temporary worktree at the run's commit (`tip`), run the full gate on
    exactly that tree, and commit the merge with its `Verified:` line. {state: merged, commit, verified},
    or {state: stopped, reason, conflicts | tail}; the temporary worktree is removed either way."""
    from .build import verified_value  # noqa: PLC0415 -- build imports modules that import this one
    _ignore_worktrees(primary)
    tmp = primary / WORKTREES / f"{run}.merge-{secrets.token_hex(3)}"
    _git(primary, "worktree", "add", "-q", "--detach", str(tmp), tip)
    try:
        r = _git(tmp, "merge", "--no-ff", "--no-commit", "-q", old, check=False)
        if r.returncode != 0:
            conflicts = [f for f in _git(tmp, "diff", "--name-only", "--diff-filter=U", check=False).stdout.splitlines() if f]
            what = (f"conflicts in {', '.join(conflicts[:10])}{' …' if len(conflicts) > 10 else ''}" if conflicts
                    else (r.stderr or r.stdout).strip()[:400])
            return {"state": "stopped", "how": "merge", "commit": "", "target": target, "conflicts": conflicts,
                    "reason": f"merging {target} into the run's work: {what}; delivery stops for this run, its "
                              "branch keeps the work, and the target is untouched"}
        g = _cli(tmp, "gate", "--json")
        try:
            gate = json.loads(g.stdout.strip().splitlines()[-1]) if g.stdout.strip() else {}
        except ValueError:
            gate = {}
        if g.returncode != 0 or not isinstance(gate, dict) or gate.get("passed") is not True:
            tail = str((gate.get("tail") if isinstance(gate, dict) else "") or (g.stderr or g.stdout).strip())[-2000:]
            return {"state": "stopped", "how": "merge", "commit": "", "target": target, "tail": tail,
                    "reason": f"the gate fails on {target} merged into the run's work; delivery stops for this run, "
                              f"and the target is untouched:\n{tail}"}
        # The gate's own line in the runs log goes in with the merge, as `build commit` takes it with a batch.
        runs_log = ".claude/review/runs.jsonl"
        if _git(tmp, "status", "--porcelain", "--", runs_log, check=False).stdout.strip():
            _git(tmp, "add", "--", runs_log)
        verified = verified_value(gate=True, cached=bool(gate.get("reused")))
        message = f"Deliver run {run}: merge {target} into its work\n\nVerified: {verified}\n"
        c = _git(tmp, "commit", "-q", "-F", "-", check=False, data=message)
        if c.returncode != 0:
            return {"state": "stopped", "how": "merge", "commit": "", "target": target,
                    "reason": f"git commit of the merge failed (is a git identity configured?): {(c.stderr or c.stdout).strip()[:400]}"}
        return {"state": "merged", "commit": _rev(tmp, "HEAD"), "verified": verified}
    finally:
        _remove_worktree(primary, tmp)


def _advance(primary: Path, branch: str, tip: str, new: str) -> None:
    """Move the run's branch to its delivery's merge commit, so its next batch builds on it: in its
    worktree by fast-forward (its files follow), else by moving the ref from `tip` only."""
    path = checked_out_in(primary, branch)
    if path is not None:
        _git(path, "merge", "--ff-only", "-q", new, check=False)
    else:
        _git(primary, "update-ref", f"refs/heads/{branch}", new, tip, check=False)


def _fast_forward(primary: Path, target: str, old: str, new: str) -> dict:
    """Fast-forward `target` from `old` to `new`: with `git merge --ff-only` in the worktree that has it
    checked out (which keeps uncommitted changes that don't conflict, and refuses when they would be
    overwritten), else by moving the ref only if it is still at `old`."""
    where = checked_out_in(primary, target)
    if where is not None:
        r = _git(where, "merge", "--ff-only", "-q", new, check=False)
        if r.returncode != 0:
            return {"state": "waiting", "commit": new, "target": target, "worktree": str(where),
                    "reason": f"git refused to fast-forward {target} in {where} ({(r.stderr or r.stdout).strip()[:300]}): "
                              "the delivery waits, and the run's branch keeps the work"}
    else:
        r = _git(primary, "update-ref", f"refs/heads/{target}", new, old, check=False)
        if r.returncode != 0:
            return {"state": "waiting", "commit": new, "target": target,
                    "reason": f"{target} moved during the delivery: the delivery waits, and the run's branch keeps the work"}
    return {"state": "delivered", "commit": new, "target": target, "reason": ""}
