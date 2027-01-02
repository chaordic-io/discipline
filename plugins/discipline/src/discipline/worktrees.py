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
- **Delivery by rebase** (`deliver(..., integrate="rebase")`; node-worktrees-and-delivery §3.3): when the target
  moved, the run's commits rebased onto it in a temporary worktree, each gated oldest first (the gate cache
  skips a tree that passed), and the target moved to the last only when all pass; a conflict or a failing
  commit leaves the target and the run's branch as they were. The old-to-new map goes to
  `<git common dir>/discipline/rewrites.jsonl` and the run's run.json; `rewritten` looks a gone commit up there.
- **Proposal branches** (`delivery.unit: proposal`; docs/proposals/node-worktrees-and-delivery.md §3.2):
  `start_on_proposal` puts a run on `discipline/proposal/<name>` (made from the target when missing), and its
  deliveries go there; `land_proposal` lands the branch once the proposal's last task is done: by squash
  (each task's committed tree pinned under `refs/discipline/tasks/<proposal>/<NN>`, one gated commit with
  every task's trailers) or by merge, the target moved as a delivery moves it; then the branch is deleted.
- **Node worktrees and checkpoints** (node-worktrees-and-delivery §3.5): a read-only node gets a detached worktree
  at the tree it reviews (`pin_nodes`), checked and removed after it (`unpin_nodes`: the files it changed); a
  writing node that ended other than ok has its tree kept as `refs/discipline/checkpoints/<run>/<node>`
  (`checkpoint`, a tree, never a commit), which a repair starts from (`restore_checkpoint`); checkpoints older
  than 14 days are pruned (`prune_checkpoints`) by `discipline build cleanup` and a run's removal (`finish`).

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
import tempfile
import time
from collections.abc import Iterator
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

from . import config, paths

STATE = "discipline"                       # <git common dir>/discipline/
CLAIMS = "claims"
LOCKS = "locks"
GATE_CACHE = "gate.jsonl"
WORKTREES = Path(".discipline") / "worktrees"
BRANCH = "discipline/run/"
PROPOSAL_BRANCH = "discipline/proposal/"   # a proposal's branch, with `delivery.unit: proposal`
TASK_REFS = "refs/discipline/tasks/"       # each task's committed tree, pinned before its proposal is squashed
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
    command, code, output = run_setup(path)
    if code != 0:
        _remove_worktree(primary, path)
        _git(primary, "update-ref", "-d", f"refs/heads/{branch}", base, check=False)
        raise SetupFailed(f"`worktreeSetup` (`{command}`) failed in the run's worktree (exit {code}); "
                          f"the run stops:\n{output}", output)
    return {"run": run, "branch": branch, "path": str(path), "target": target, "base": base, "setup": command,
            "output": output}


def run_setup(path: Path | str) -> tuple[str, int, str]:
    """The project's `worktreeSetup` (`setup_command`, read at `path`) run in the new worktree at `path`, as a run's
    worktree and a read-only node's both get it: through the shell, no standard input, the environment without the
    GIT_* variables a hook exports. Returns (the command, its exit code, the last 40 lines of its output); ("", 0,
    "") when none is set. The caller removes the worktree when the code isn't 0."""
    command = setup_command(path)
    if not command:
        return "", 0, ""
    r = subprocess.run(command, shell=True, cwd=path, capture_output=True, text=True, stdin=subprocess.DEVNULL,
                       env=_env())
    return command, r.returncode, "\n".join((r.stdout + r.stderr).strip().splitlines()[-40:])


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
    delivered (in the target; with `delivery.unit: proposal`, in its proposal branch, or in the proposal
    branch's tip that landed: `_on_proposal`) and the worktree holds nothing uncommitted, else kept, with the reason
    (`reason`, or why it wasn't delivered), which goes into the run's run.json as `kept`. Returns
    {run, branch, path, removed, reason}."""
    _check_run(run)
    primary = primary_worktree(cwd)
    release(primary, run)
    branch, path = branch_of(run), primary / WORKTREES / run
    tip, into = _rev(primary, f"refs/heads/{branch}"), _rev(primary, f"refs/heads/{target}")
    why = reason
    if not why and tip and not (into and _is_ancestor(primary, tip, into)) and not _on_proposal(primary, run, tip):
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
    _remove_node_worktrees(primary, run)
    if tip:
        _git(primary, "update-ref", "-d", f"refs/heads/{branch}", tip, check=False)
    out["removed"] = True
    pruned = prune_checkpoints(primary)
    if pruned:
        out["prunedCheckpoints"] = pruned
    return out


def _on_proposal(primary: Path, run: str, tip: str) -> bool:
    """Whether a run's work (`tip`) is delivered to its proposal's branch (run.json `proposalBranch`), or was in
    that branch's tip when it landed on the target (run.json `squashed`)."""
    info = _run_info(primary, run)
    pb = info.get("proposalBranch")
    held = [_rev(primary, f"refs/heads/{pb}") if isinstance(pb, str) and pb.startswith(PROPOSAL_BRANCH) else "",
            str(info.get("squashed") or "")]
    return any(c and _is_ancestor(primary, tip, c) for c in held)


# --- node worktrees and checkpoints (node-worktrees-and-delivery §3.5) -------------------------------

NODES = ".nodes"                               # .discipline/worktrees/.nodes/<run>/<node>: read-only nodes' worktrees
CHECKPOINTS = "refs/discipline/checkpoints/"   # a writing node's tree when it ended other than ok
CHECKPOINT_DAYS = 14                           # checkpoints older than this are pruned
REVIEW_STATE = ("run.json",)    # in the review records (`paths`): the review plan (ignored), which a reader's commands read
_REF_UNSAFE = re.compile(r"[^A-Za-z0-9_-]+")


def node_key(node: str) -> str:
    """A node id as one ref or folder name component: letters, digits, `_` and `-`, the rest as `-`; an id that
    needed changing gets the start of its hash after it, so two ids never share a name."""
    safe = _REF_UNSAFE.sub("-", node or "").strip("-") or "node"
    return safe if safe == node else f"{safe}-{hashlib.sha256((node or '').encode()).hexdigest()[:8]}"


def tree_of(path: Path | str) -> str:
    """The tree of the files in the worktree at `path` as they are (tracked and untracked, ignored ones aside),
    written through a temporary index, so the worktree's own index is left alone; "" when git can't."""
    with tempfile.TemporaryDirectory() as tmp:
        env = {**_env(), "GIT_INDEX_FILE": str(Path(tmp) / "index")}
        for args in (("read-tree", "HEAD"), ("add", "-A")):
            if subprocess.run(["git", *args], cwd=path, capture_output=True, text=True, env=env).returncode != 0:
                return ""
        r = subprocess.run(["git", "write-tree"], cwd=path, capture_output=True, text=True, env=env)
        return r.stdout.strip() if r.returncode == 0 else ""


def reset_files(path: Path | str, tree: str) -> None:
    """The files of the worktree at `path` set to `tree`: its files written, the others (ignored ones aside)
    removed; the worktree's index is left alone, so `git status` and `git diff` there show what differs from
    its HEAD. WorktreeError when git fails. One implementation for a checkpoint's restore, a pinned node's files
    and `run.restore` (a node's snapshot)."""
    with tempfile.TemporaryDirectory() as tmp:
        env = {**_env(), "GIT_INDEX_FILE": str(Path(tmp) / "index")}

        def git(*args: str) -> str:
            r = subprocess.run(["git", *args], cwd=path, capture_output=True, text=True, env=env)
            if r.returncode != 0:
                raise WorktreeError(f"git {args[0]} failed in {path}: {(r.stderr or r.stdout).strip()[:300]}")
            return r.stdout
        git("read-tree", tree)
        git("checkout-index", "-a", "-f")
        for rel in filter(None, git("ls-files", "-z", "--others", "--exclude-standard").split("\0")):
            (Path(path) / rel).unlink(missing_ok=True)


def node_worktree(cwd: Path | str, run: str, node: str) -> Path:
    """Where a read-only node of run `run` gets its worktree: `.discipline/worktrees/.nodes/<run>/<node>`
    (`.nodes` can't be a run id, which starts with a letter or a digit)."""
    _check_run(run)
    return primary_worktree(cwd) / WORKTREES / NODES / run / node_key(node)


def pin_nodes(run_path: Path | str, run: str, nodes: list[str]) -> dict:
    """A detached worktree for each read-only node in `nodes`, at the tree they review: made from the run's
    worktree (`run_path`) at its HEAD, its files then set to the run's worktree's as they are (uncommitted
    changes and new files too; its index left at HEAD, so `git diff` there shows them as in the run's), the
    review plan copied in, and `worktreeSetup` run there. Returns {tree, nodes: {node: path}, trees: {node: its
    tree once set up, which `unpin_nodes` compares with, so what the setup made is not the node's}, failed:
    {node: why}} (a failed setup removes that worktree); WorktreeError when the run's worktree has no tree."""
    run_path = Path(run_path)
    primary = primary_worktree(run_path)
    tree, head = tree_of(run_path), _rev(run_path, "HEAD")
    if not tree or not head:
        raise WorktreeError(f"the run's worktree {run_path} has no tree to pin")
    _ignore_worktrees(primary)
    made: dict[str, str] = {}
    trees: dict[str, str] = {}
    failed: dict[str, str] = {}
    for node in nodes:
        path = node_worktree(primary, run, node)
        if path.exists():
            _remove_worktree(primary, path)  # left by a crash: made again at the tree as it is now
        path.parent.mkdir(parents=True, exist_ok=True)
        r = _git(run_path, "worktree", "add", "-q", "--detach", str(path), head, check=False)
        if r.returncode != 0:
            failed[node] = f"git worktree add failed: {(r.stderr or r.stdout).strip()[:300]}"
            continue
        try:
            reset_files(path, tree)
            for rel in (paths.under("review", run_path, name) for name in REVIEW_STATE):
                if (run_path / rel).is_file():
                    (path / rel).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(run_path / rel, path / rel)
        except (OSError, WorktreeError) as e:
            _remove_worktree(primary, path)
            failed[node] = str(e)[:300]
            continue
        command, code, output = run_setup(path)
        if code != 0:
            _remove_worktree(primary, path)
            failed[node] = f"`worktreeSetup` (`{command}`) failed in the node's worktree (exit {code}):\n{output}"
            continue
        made[node] = str(path)
        trees[node] = tree_of(path) if command else tree
    if not made:  # no unpin follows: the run's folder of node worktrees, empty, goes now
        with contextlib.suppress(OSError):
            (primary / WORKTREES / NODES / run).rmdir()
    return {"tree": tree, "nodes": made, "trees": trees, "failed": failed}


def unpin_nodes(cwd: Path | str, run: str, nodes: dict[str, str]) -> dict:
    """The worktrees of the read-only nodes `nodes` ({node: its tree once pinned and set up}) checked, then removed:
    the files each changed against that tree (ignored ones aside) are in `changed` ({node: [paths]}, only the
    nodes that changed any). Its edits never reach the run's worktree or branch."""
    primary = primary_worktree(cwd)
    changed: dict[str, list[str]] = {}
    for node, tree in nodes.items():
        path = node_worktree(primary, run, node)
        if not path.exists():
            continue
        now = tree_of(path)
        if not now:
            changed[node] = ["(its worktree could not be read)"]
        elif tree and now != tree:
            out = _git(path, "diff", "--name-only", "-z", "--no-renames", tree, now, check=False).stdout
            files = sorted(p for p in out.split("\0") if p)
            if files:
                changed[node] = files
        _remove_worktree(primary, path)
    with contextlib.suppress(OSError):
        (primary / WORKTREES / NODES / run).rmdir()
    return {"changed": changed}


def _remove_node_worktrees(primary: Path, run: str) -> None:
    """What a run's read-only nodes left of their worktrees (a crash between a node and its removal)."""
    folder = primary / WORKTREES / NODES / run
    if folder.is_dir():
        for path in sorted(folder.iterdir()):
            _remove_worktree(primary, path)
        with contextlib.suppress(OSError):
            folder.rmdir()


def checkpoint_ref(run: str, node: str) -> str:
    """The ref a writing node's checkpoint is kept under: `refs/discipline/checkpoints/<run>/<node>`."""
    _check_run(run)
    return f"{CHECKPOINTS}{run}/{node_key(node)}"


def _checkpoint_meta(primary: Path, run: str, key: str) -> Path:
    return state_dir(primary) / "checkpoints" / run / f"{key}.json"


def checkpoint(path: Path | str, run: str, node: str, reason: str = "", now: float | None = None) -> dict:
    """The tree of the files in the worktree at `path` (a writing node's, which ended other than ok) stored as
    `refs/discipline/checkpoints/<run>/<node>`: a tree object written by `git write-tree` on a temporary index,
    never a commit, so no branch moves and the worktree's index is left alone. When it was written, and why,
    go beside it in `<git common dir>/discipline/checkpoints/<run>/<node>.json`, which pruning reads. Returns
    {ref, tree, node, run, at, reason, path}; WorktreeError when no tree can be written."""
    ref = checkpoint_ref(run, node)
    tree = tree_of(path)
    if not tree:
        raise WorktreeError(f"no tree to checkpoint in {path}")
    _git(path, "update-ref", ref, tree)
    row = {"ref": ref, "tree": tree, "node": node, "run": run, "at": round(time.time() if now is None else now, 3),
           "reason": str(reason or "")[:300], "path": str(path)}
    meta = _checkpoint_meta(primary_worktree(path), run, node_key(node))
    meta.parent.mkdir(parents=True, exist_ok=True)
    meta.write_text(json.dumps(row) + "\n", encoding="utf-8")
    return row


def checkpoint_tree(cwd: Path | str, run: str, node: str) -> str:
    """The tree of a node's checkpoint, "" when it has none."""
    r = _git(cwd, "rev-parse", "--verify", "--quiet", f"{checkpoint_ref(run, node)}^{{tree}}", check=False)
    return r.stdout.strip() if r.returncode == 0 else ""


def restore_checkpoint(cwd: Path | str, run: str, node: str, into: Path | str) -> str:
    """The files of the worktree `into` set to a node's checkpoint (its files written, the files it didn't have
    removed, ignored ones aside; the index left alone), so a repair or a resume starts from the work the node
    left. Only inside `.discipline/worktrees/` or the build scratch's `worktrees/` (a run's, a node's or a task's
    worktree), never a person's checkout. Returns the tree, "" when nothing was restored."""
    tree = checkpoint_tree(cwd, run, node)
    into = Path(into)
    if not tree or not into.is_dir():
        return ""
    primary = primary_worktree(into)
    allowed = [(primary / WORKTREES).resolve(), *((primary / p / "worktrees").resolve() for p in paths.prefixes("build"))]
    where = into.resolve()
    if not any(where != a and where.is_relative_to(a) for a in allowed):
        return ""
    reset_files(into, tree)
    return tree


def checkpoints(cwd: Path | str) -> list[dict]:
    """Every checkpoint ({ref, tree, run, node, at, reason}; `at` None when its record is gone), by ref."""
    primary = primary_worktree(cwd)
    out = _git(primary, "for-each-ref", "--format=%(refname) %(objectname)", CHECKPOINTS.rstrip("/"), check=False).stdout
    rows = []
    for line in out.splitlines():
        ref, _, tree = line.partition(" ")
        run, _, key = ref[len(CHECKPOINTS):].partition("/")
        try:
            meta = json.loads(_checkpoint_meta(primary, run, key).read_text(encoding="utf-8"))
        except (OSError, ValueError, UnicodeDecodeError):
            meta = {}
        meta = meta if isinstance(meta, dict) else {}
        at = meta.get("at")
        at = at if isinstance(at, (int, float)) and not isinstance(at, bool) else None
        rows.append({"ref": ref, "tree": tree, "run": run, "key": key, "node": str(meta.get("node") or key), "at": at,
                     "reason": str(meta.get("reason") or "")})
    return rows


def prune_checkpoints(cwd: Path | str, now: float | None = None, days: float = CHECKPOINT_DAYS) -> list[str]:
    """Delete the checkpoints written more than `days` ago (their refs and records); a newer one, and one whose
    record is gone (its age unknown), are kept. Returns the refs deleted."""
    primary = primary_worktree(cwd)
    cutoff = (time.time() if now is None else now) - days * 86400
    gone = []
    for row in checkpoints(primary):
        if row["at"] is None or row["at"] > cutoff:
            continue
        if _git(primary, "update-ref", "-d", row["ref"], row["tree"], check=False).returncode == 0:
            gone.append(row["ref"])
            meta = _checkpoint_meta(primary, row["run"], row["key"])
            meta.unlink(missing_ok=True)
            with contextlib.suppress(OSError):
                meta.parent.rmdir()
    return gone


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
            process: dict | None = None, poll: float = 0.2, integrate: str | None = None) -> dict:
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
    primary worktree's project settings (delivery_wait). A run put on its proposal's branch
    (`start_on_proposal`) delivers there instead of its target, by merge.
    `integrate: rebase` (`delivery.integrate`; docs/proposals/node-worktrees-and-delivery.md §3.3): when the
    target moved, the run's commits are rebased onto it in a temporary worktree and each is gated, oldest
    first, before the target moves to the last (`_rebase`); `how` is then `rebase`, with `gates` (each
    commit's gate and its seconds), `gateSeconds` and `rewrites` (old to new, also in the rewrite map,
    `rewrites.jsonl`, and the run's run.json). Anything else delivers by merge. None: the mode the run's
    run.json names (`integrate`, noted by the last delivery given one, so `discipline run deliver` retries
    the same way), else merge. Never pushes, never forces."""
    _check_run(run)
    primary = primary_worktree(cwd)
    branch = branch_of(run)
    info = _run_info(primary, run)
    if integrate is None:
        integrate = str(info.get("integrate") or "merge")
    else:
        _note(primary, run, integrate=integrate)
    pb = info.get("proposalBranch")
    if isinstance(pb, str) and pb.startswith(PROPOSAL_BRANCH) and target == info.get("target"):
        target = pb  # `delivery.unit: proposal`: the run's work goes to its proposal's branch (`start_on_proposal`)
        integrate = "merge"  # its batches land there as phase 2's do; the proposal lands by `integrate` (`land_proposal`)
    if branch == target:
        raise WorktreeError("a run delivers to another branch than its own")
    if lock_timeout is None:
        lock_timeout = delivery_wait(primary)
    try:
        with lock(primary, DELIVERY, run, lock_timeout, poll=poll, process=process):
            result = _deliver(primary, run, branch, target, rebase=integrate == "rebase")
    except LockBusy as e:
        result = {"state": "waiting", "how": "", "commit": "", "target": target,
                  "reason": f"another delivery (run {e.holder.get('run')}) held the lock past {lock_timeout:g} s"}
    _note(primary, run, delivery={**result, "at": _now()})
    return result


def _deliver(primary: Path, run: str, branch: str, target: str, rebase: bool = False) -> dict:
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
    elif rebase:
        return _rebase_deliver(primary, run, branch, tip, target, old)
    else:
        merged = _merge(primary, run, tip, target, old)
        if merged["state"] != "merged":
            return merged
        new, how = merged["commit"], "merge"
        extra = {"verified": merged["verified"]}
        _advance(primary, branch, tip, new)
    return {**_fast_forward(primary, target, old, new), "how": how, **extra}


def _gate(tmp: Path) -> tuple[dict, str | None]:
    """The full gate (`discipline gate --json`) run in the temporary worktree `tmp`: (its answer, None) when it
    passed, else (its answer, the end of its output)."""
    g = _cli(tmp, "gate", "--json")
    try:
        gate = json.loads(g.stdout.strip().splitlines()[-1]) if g.stdout.strip() else {}
    except ValueError:
        gate = {}
    if not isinstance(gate, dict):
        gate = {}
    if g.returncode != 0 or gate.get("passed") is not True:
        return gate, str(gate.get("tail") or (g.stderr or g.stdout).strip())[-2000:]
    return gate, None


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
        gate, tail = _gate(tmp)
        if tail is not None:
            return {"state": "stopped", "how": "merge", "commit": "", "target": target, "tail": tail,
                    "reason": f"the gate fails on {target} merged into the run's work; delivery stops for this run, "
                              f"and the target is untouched:\n{tail}"}
        # The gate's own line in the runs log goes in with the merge, as `build commit` takes it with a batch.
        runs_log = paths.under("review", tmp, "runs.jsonl")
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


# --- delivery by rebase, gated per commit, and the rewrite map (phase 5) -----------------------------------

REWRITES = "rewrites.jsonl"                # <git common dir>/discipline/rewrites.jsonl: old commit -> new, per rebase
HEX = re.compile(r"[0-9a-fA-F]{4,64}")     # a full or abbreviated commit ID


def _rebase_deliver(primary: Path, run: str, branch: str, tip: str, target: str, old: str) -> dict:
    """`integrate: rebase` when the target moved: `_rebase` makes and gates the rebased commits; only when every
    one passed does the target move to the last (as `_fast_forward` moves it). Once it moved, the rewrite map
    is written (`record_rewrites`) and the branch (`branch`, at `tip`) follows to the rebased commits
    (`_follow`). A conflict or a failing gate stops the delivery; a target that moved meanwhile makes it wait:
    either way the target and the branch are as they were."""
    made = _rebase(primary, run, tip, target, old)
    if made["state"] != "rebased":
        return made
    new = made["commit"]
    keep = {k: made[k] for k in ("gates", "gateSeconds", "rewrites", "dropped")}
    if new == old:  # every commit's change was in the target already: nothing to move it by
        done = {"state": "delivered", "commit": old, "target": target, "reason": ""}
    else:
        done = _fast_forward(primary, target, old, new)
    out = {**done, "how": "rebase", **keep}
    if done["state"] == "delivered":
        record_rewrites(primary, run, target, made["rewrites"])
        kept = _follow(primary, branch, tip, new)
        if kept:
            out["branchKept"] = kept
    return out


def _rebase(primary: Path, run: str, tip: str, target: str, old: str) -> dict:
    """In a temporary worktree at `tip`: `git rebase` onto the target (`old`), then each rebased commit, oldest
    first, checked out and gated by the full gate on exactly its tree (the gate cache skips a tree that passed).
    {state: rebased, commit, gates: [{commit, was, subject, seconds, verified}], gateSeconds, rewrites: [{old,
    new}], dropped: [old]}, or {state: stopped, reason, conflicts | tail, gates so far}; the temporary worktree
    is removed either way, so the run's branch is never touched."""
    from .build import verified_value  # noqa: PLC0415 -- build imports modules that import this one
    _ignore_worktrees(primary)
    tmp = primary / WORKTREES / f"{run}.rebase-{secrets.token_hex(3)}"
    _git(primary, "worktree", "add", "-q", "--detach", str(tmp), tip)
    stop = {"state": "stopped", "how": "rebase", "commit": "", "target": target}
    untouched = "delivery stops for this run, the target is untouched and the run's branch is as it was"
    try:
        # `rebase.updateRefs` would move other branches at the rebased commits; `-c` works on every git.
        r = _git(tmp, "-c", "rebase.updateRefs=false", "-c", "rebase.autoStash=false", "rebase", "-q", old,
                 check=False)
        if r.returncode != 0:
            conflicts = [f for f in _git(tmp, "diff", "--name-only", "--diff-filter=U", check=False).stdout.splitlines() if f]
            at = _git(tmp, "log", "-1", "--format=%h %s", "REBASE_HEAD", check=False).stdout.strip()
            _git(tmp, "rebase", "--abort", check=False)
            what = (f"conflicts in {', '.join(conflicts[:10])}{' …' if len(conflicts) > 10 else ''}" if conflicts
                    else (r.stderr or r.stdout).strip()[:400])
            return {**stop, "conflicts": conflicts,
                    "reason": f"rebasing the run's work onto {target}{f' (at {at})' if at else ''}: {what}; {untouched}"}
        new = _rev(tmp, "HEAD")
        rewrites, dropped = rewrite_pairs(tmp, old, tip, new)
        listed = _git(tmp, "log", "--reverse", "--format=%H%x1f%s", f"{old}..{new}", check=False).stdout.splitlines()
        was = {p["new"]: p["old"] for p in rewrites}
        gates: list[dict] = []
        for n, line in enumerate(listed, 1):
            commit, _, subject = line.partition("\x1f")
            _git(tmp, "checkout", "-q", "-f", "--detach", commit)
            _git(tmp, "clean", "-q", "-f", "-d", check=False)
            began = time.monotonic()
            gate, tail = _gate(tmp)
            row = {"commit": commit, "was": was.get(commit, ""), "subject": subject,
                   "seconds": round(time.monotonic() - began, 1)}
            if tail is not None:
                gates.append({**row, "verified": "failed"})
                return {**stop, "tail": tail, "gates": gates, "gateSeconds": _total(gates),
                        "reason": f"the gate fails on {commit[:12]} ({subject}), commit {n} of {len(listed)} rebased onto "
                                  f"{target}; {untouched}:\n{tail}"}
            gates.append({**row, "verified": verified_value(gate=True, cached=bool(gate.get("reused")))})
        return {"state": "rebased", "commit": new, "gates": gates, "gateSeconds": _total(gates),
                "rewrites": rewrites, "dropped": dropped}
    finally:
        _remove_worktree(primary, tmp)


def _total(gates: list[dict]) -> float:
    return round(sum(float(g.get("seconds") or 0) for g in gates), 1)


def rewrite_pairs(cwd: Path | str, onto: str, tip: str, new: str) -> tuple[list[dict], list[str]]:
    """The old-to-new pairs of a rebase of `tip` onto `onto` that made `new`, read from `git log` (no hook
    needed): the commits it replayed (`onto..tip`, merges left out, oldest first) and those it made
    (`onto..new`), paired in order by what a rebase keeps (the author, their date and the message). A commit
    the rebase dropped (its change in `onto` already) pairs with none: ([{old, new}], [dropped old])."""
    fmt = "--format=%H%x1f%an%x1f%ae%x1f%ad%x1f%B%x1e"

    def listed(spec: str) -> list[tuple[str, str]]:
        out = _git(cwd, "log", "--reverse", "--no-merges", "--date=raw", fmt, spec, check=False).stdout
        rows = []
        for chunk in out.split("\x1e"):
            sha, _, key = chunk.strip("\n").partition("\x1f")
            if sha:
                rows.append((sha, key.strip()))
        return rows

    olds, news = listed(f"{onto}..{tip}"), listed(f"{onto}..{new}")
    pairs: list[dict] = []
    dropped: list[str] = []
    i = 0
    for sha, key in news:
        j = next((k for k in range(i, len(olds)) if olds[k][1] == key), None)
        if j is None:
            continue
        dropped += [o for o, _ in olds[i:j]]
        pairs.append({"old": olds[j][0], "new": sha})
        i = j + 1
    dropped += [o for o, _ in olds[i:]]
    return pairs, dropped


def _follow(primary: Path, branch: str, tip: str, new: str) -> str:
    """Move `branch` from `tip` to `new` (its rebased commits, now in the target): in the worktree that has it
    checked out by `git reset --keep` (which keeps uncommitted changes, and refuses when they would be lost),
    else by moving the ref only if it is still at `tip`. "" when it moved, else why not (the branch keeps its
    old commits, whose changes the target has)."""
    where = checked_out_in(primary, branch)
    if where is not None:
        r = _git(where, "reset", "-q", "--keep", new, check=False)
    else:
        r = _git(primary, "update-ref", f"refs/heads/{branch}", new, tip, check=False)
    if r.returncode == 0:
        return ""
    return f"{branch} stays at its commits before the rebase: {(r.stderr or r.stdout).strip()[:300] or 'it moved'}"


def rewrites_file(cwd: Path | str) -> Path:
    """The rewrite map: `<git common dir>/discipline/rewrites.jsonl`, one line per rewritten commit."""
    return state_dir(cwd) / REWRITES


def record_rewrites(cwd: Path | str, run: str, target: str, pairs: list[dict]) -> None:
    """Append a rebase's old-to-new pairs to the rewrite map (`rewrites.jsonl`, each line {old, new, run,
    target, at}), and to the run's run.json (`rewrites`: every pair of the run's deliveries)."""
    if not pairs:
        return
    path = rewrites_file(cwd)
    path.parent.mkdir(parents=True, exist_ok=True)
    at = _now()
    with path.open("a", encoding="utf-8") as f:
        for p in pairs:
            f.write(json.dumps({"old": p["old"], "new": p["new"], "run": run, "target": target, "at": at},
                               sort_keys=True) + "\n")
    primary = primary_worktree(cwd)
    had = _run_info(primary, run).get("rewrites")
    _note(primary, run, rewrites=[*(had if isinstance(had, list) else []),
                                  *({"old": p["old"], "new": p["new"]} for p in pairs)])


@lru_cache(maxsize=32)
def _rewrites_path(root: str) -> Path | None:
    try:
        return rewrites_file(root)
    except (WorktreeError, OSError):
        return None


_MAPS: dict[str, tuple[tuple[int, int], dict[str, str]]] = {}  # the map read per file, with its (mtime, size)


def rewrite_map(cwd: Path | str) -> dict[str, str]:
    """{old commit: new commit} from the rewrite map, lower case ({} when there is none, outside a repository
    too); a line that can't be read is skipped. Read again only when the file changed."""
    path = _rewrites_path(str(Path(cwd).resolve()))
    if path is None:
        return {}
    try:
        st = path.stat()
        key = (st.st_mtime_ns, st.st_size)
        cached = _MAPS.get(str(path))
        if cached and cached[0] == key:
            return cached[1]
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return {}
    out: dict[str, str] = {}
    for line in lines:
        try:
            row = json.loads(line)
        except ValueError:
            continue
        old, new = (row.get("old"), row.get("new")) if isinstance(row, dict) else (None, None)
        if isinstance(old, str) and isinstance(new, str) and HEX.fullmatch(old) and HEX.fullmatch(new):
            out[old.lower()] = new.lower()
    _MAPS[str(path)] = (key, out)
    return out


def _exists(cwd: Path | str, sha: str) -> bool:
    return _git(cwd, "cat-file", "-e", f"{sha}^{{commit}}", check=False).returncode == 0


def rewritten(cwd: Path | str, name: str) -> str:
    """What a rebase made of the commit `name` (a full or abbreviated ID, at least 4 hexadecimal digits): the
    rewrite map followed from it, through later rewrites, to a commit the repository has; "" when the map
    doesn't name it (or an abbreviation names several), or nothing it leads to is there. The readers of commit
    IDs (a task's `base`, `Fixes:`, `discipline trace`) ask only when `name` itself is gone."""
    name = str(name or "").strip().lower()
    if not HEX.fullmatch(name):
        return ""
    found = rewrite_map(cwd)
    olds = [o for o in found if o.startswith(name)]
    if len(olds) != 1:
        return ""
    cur, seen = olds[0], set()
    while cur in found and cur not in seen:
        seen.add(cur)
        cur = found[cur]
        if _exists(cwd, cur):
            return cur
    return ""


# --- proposal branches and their landing (phase 5) ---------------------------------------------------------

def proposal_branch(name: str) -> str:
    """A proposal's branch: `discipline/proposal/<name>` (WorktreeError unless `name` is a proposal's name,
    which a branch and a ref are built from)."""
    if not RUN_ID.match(name or ""):
        raise WorktreeError(f"{name!r} is not a proposal's name")
    return PROPOSAL_BRANCH + name


def _run_info(primary: Path, run: str) -> dict:
    """The run's run.json ({} when it has none)."""
    folder = primary / ".discipline" / "runs" / run
    if not (folder / "run.json").is_file():
        return {}
    from .runs import Run  # noqa: PLC0415 -- runs imports modules that import this one
    return Run(folder).info()


def start_on_proposal(cwd: Path | str, run: str, proposal: str, target: str) -> dict:
    """Put run `run` on its proposal's branch (`delivery.unit: proposal`): the branch made from the target's
    head when it doesn't exist; the run's branch, while it has nothing of its own (its tip is in the target),
    moved to the proposal branch's tip, so the run builds on the proposal's earlier tasks (a fast-forward, or
    `git reset --keep` when the target moved past the proposal branch's start: the target's newer work comes
    in when the proposal lands). The proposal branch is written into the run's run.json (`proposalBranch`),
    where `deliver` and `finish` read it. Returns {proposal, branch, made, commit, moved}."""
    _check_run(run)
    primary = primary_worktree(cwd)
    pb = proposal_branch(proposal)
    head = _rev(primary, f"refs/heads/{target}")
    if not head:
        raise WorktreeError(f"no branch {target!r} to make {pb} from")
    ptip, made = _rev(primary, f"refs/heads/{pb}"), False
    if not ptip:
        _git(primary, "update-ref", f"refs/heads/{pb}", head, "0" * 40)  # only if it still doesn't exist
        ptip, made = head, True
    _note(primary, run, proposal=proposal, proposalBranch=pb)
    branch = branch_of(run)
    tip, moved = _rev(primary, f"refs/heads/{branch}"), ""
    if tip and tip != ptip and not _is_ancestor(primary, ptip, tip) and _is_ancestor(primary, tip, head):
        path = checked_out_in(primary, branch)
        how = "fast-forward" if _is_ancestor(primary, tip, ptip) else "reset"
        if path is not None:
            r = (_git(path, "merge", "--ff-only", "-q", ptip, check=False) if how == "fast-forward"
                 else _git(path, "reset", "-q", "--keep", ptip, check=False))
        else:
            r = _git(primary, "update-ref", f"refs/heads/{branch}", ptip, tip, check=False)
        if r.returncode != 0:
            raise WorktreeError(f"could not move {branch} to {pb}: {(r.stderr or r.stdout).strip()[:300]}")
        moved = how
    return {"proposal": proposal, "branch": pb, "made": made, "commit": ptip, "moved": moved}


def _show(primary: Path, ref: str, path: str) -> str | None:
    r = _git(primary, "show", f"{ref}:{path}", check=False)
    return r.stdout if r.returncode == 0 else None


def _meta(text: str | None) -> dict:
    from . import frontmatter  # noqa: PLC0415 -- only a proposal's landing reads front matter
    if text is None:
        return {}
    try:
        meta, _ = frontmatter.split(text)
    except frontmatter.FrontMatterError:
        return {}
    return meta if isinstance(meta, dict) else {}


def _trailers(primary: Path, spec: str) -> list[dict]:
    """The commits of `spec` (a revision range), newest first, each {commit, tree, trailers: [(key, value)]}."""
    out = _git(primary, "log", "--format=%H%n%T%n%(trailers:only,unfold)%x1e", spec, check=False).stdout
    rows = []
    for chunk in out.split("\x1e"):
        lines = [line for line in chunk.strip("\n").split("\n") if line.strip()]
        if len(lines) < 2:
            continue
        pairs = [(k.strip(), v.strip()) for k, sep, v in (line.partition(":") for line in lines[2:]) if sep]
        rows.append({"commit": lines[0].strip(), "tree": lines[1].strip(), "trailers": pairs})
    return rows


def proposal_state(cwd: Path | str, proposal: str, target: str) -> dict:
    """Whether the proposal's branch is ready to land on `target`: every task of the proposal (its files on the
    proposal branch) built and committed there with its `Task:` trailer, or dropped, or built and on the target
    already. {branch, tip, title, proposalFile, tasks: [{id, number, path, title, commit, tree}], approvedBy,
    fixes, waiting: [why]}, `waiting` empty when it is ready; the tasks are those whose commits the branch
    holds, in their order, each with the tree of its latest commit."""
    from .tasks import NAME  # noqa: PLC0415 -- tasks imports this module lazily
    primary = primary_worktree(cwd)
    pb = proposal_branch(proposal)
    ptip = _rev(primary, f"refs/heads/{pb}")
    out: dict = {"branch": pb, "tip": ptip, "title": proposal, "proposalFile": f"docs/proposals/{proposal}.md",
                 "tasks": [], "approvedBy": [], "fixes": [], "waiting": []}
    if not ptip:
        out["waiting"].append(f"no branch {pb}")
        return out
    folder = f"docs/tasks/{proposal}"
    listed = _git(primary, "ls-tree", "--name-only", "-z", f"{ptip}:{folder}", check=False).stdout.split("\0")
    files = sorted(n for n in listed if n and NAME.match(n))
    if not files:
        out["waiting"].append(f"{pb} holds no tasks of {proposal}")
        return out
    commits = _trailers(primary, f"refs/heads/{target}..{ptip}")
    for name in files:
        rel = f"{folder}/{name}"
        number = NAME.match(name).group(1)
        tid = f"{proposal}/{number}"
        meta = _meta(_show(primary, ptip, rel))
        status = str(meta.get("status") or "")
        if isinstance(meta.get("proposal"), str) and meta["proposal"].strip():
            out["proposalFile"] = meta["proposal"].strip()
        if status == "dropped":
            continue
        mine = next((c for c in commits if ("Task", tid) in c["trailers"]), None)
        if status == "built" and mine:
            out["tasks"].append({"id": tid, "number": number, "path": rel, "title": str(meta.get("title") or tid),
                                 "commit": mine["commit"], "tree": mine["tree"]})
        elif status == "built" and str(_meta(_show(primary, f"refs/heads/{target}", rel)).get("status") or "") == "built":
            continue  # landed on the target before
        elif status == "built":
            out["waiting"].append(f"{tid} is built but not committed on {pb}")
        else:
            out["waiting"].append(f"{tid} is {status or 'without a status'}")
    title = _meta(_show(primary, ptip, out["proposalFile"])).get("title")
    if isinstance(title, str) and title.strip():
        out["title"] = " ".join(title.split())
    ids = {t["id"] for t in out["tasks"]}
    for c in reversed(commits):
        if not any(k == "Task" and v in ids for k, v in c["trailers"]):
            continue
        out["approvedBy"] += [v for k, v in c["trailers"] if k == "Approved-by" and v not in out["approvedBy"]]
        out["fixes"] += [v for k, v in c["trailers"] if k == "Fixes" and v not in out["fixes"]]
    return out


def task_ref(tid: str) -> str:
    """Where a task's committed tree is pinned before its proposal is squashed:
    `refs/discipline/tasks/<proposal>/<NN>`."""
    return TASK_REFS + tid


def squash_message(state: dict, proposal: str, verified: str) -> str:
    """The squash commit's message: the proposal's title, the tasks it holds, then every task's `Task:`, the
    `Proposal:`, each `Fixes:` and `Approved-by:` its tasks' commits carried, and the `Verified:` line."""
    ts = state["tasks"]
    lines = [state["title"], ""]
    lines += [f"- {t['id']}: {t['title']}" for t in ts] + [""]
    lines += [f"Task: {t['id']}" for t in ts] + [f"Proposal: {proposal}"]
    lines += [f"Fixes: {f}" for f in state["fixes"]]
    lines += [f"Approved-by: {who}" for who in state["approvedBy"]]
    lines.append(f"Verified: {verified}")
    return "\n".join(lines) + "\n"


def land_proposal(cwd: Path | str, run: str, proposal: str, target: str, integrate: str = "squash",
                  remote: bool = False, lock_timeout: float | None = None, process: dict | None = None,
                  poll: float = 0.2) -> dict:
    """Land a proposal's branch on `target` once its last task is done (`proposal_state`), under the delivery
    lock. `integrate: squash`: each task's committed tree pinned under `task_ref`, then in a temporary worktree
    at the target `git merge --squash` of the branch, each task's `built-tree` set to its pinned tree, the full
    gate on exactly that tree, and one commit (`squash_message`); `merge`: the branch delivered as a run's is
    (a fast-forward, or a gated merge); `rebase`: as a run's is by rebase (a fast-forward, or each rebased
    commit gated, the rewrite map written; `squashed` is then the branch's tip before the rebase). The target then moves as a run's delivery moves it (fast-forward or
    compare-and-swap, never forced). Returns {state, how, commit, target, reason, ...}:
    - `pending`: a task of the proposal isn't done yet (`waiting` says which); nothing changed;
    - `delivered`: the target holds the proposal; its branch is deleted locally (`branchDeleted`, or
      `branchKept` with why), and on the target's remote too when `remote` (commits.push: agent) and it is there;
    - `waiting`: the target moved or git refused to fast-forward it; `stopped`: a conflict or a failing gate.
      Either way the target and the proposal branch are untouched.
    Every outcome but `pending` goes into the run's run.json as `delivery`."""
    _check_run(run)
    if integrate not in ("squash", "merge", "rebase"):
        raise WorktreeError(f"a proposal branch lands by squash, merge or rebase, not {integrate!r}")
    primary = primary_worktree(cwd)
    pb = proposal_branch(proposal)
    if lock_timeout is None:
        lock_timeout = delivery_wait(primary)
    try:
        with lock(primary, DELIVERY, run, lock_timeout, poll=poll, process=process):
            result = _land(primary, run, proposal, pb, target, integrate, remote)
    except LockBusy as e:
        result = {"state": "waiting", "how": integrate, "commit": "", "target": target,
                  "reason": f"another delivery (run {e.holder.get('run')}) held the lock past {lock_timeout:g} s"}
    if result["state"] != "pending":
        _note(primary, run, delivery={**result, "at": _now()})
    return result


def _land(primary: Path, run: str, proposal: str, pb: str, target: str, integrate: str, remote: bool) -> dict:
    old = _rev(primary, f"refs/heads/{target}")
    if not old:
        raise WorktreeError(f"no branch {target!r} to deliver to")
    state = proposal_state(primary, proposal, target)
    ptip = state["tip"]
    base = {"how": integrate, "target": target, "proposal": proposal, "branch": pb}
    if state["waiting"]:
        return {**base, "state": "pending", "commit": "", "waiting": state["waiting"],
                "reason": f"{proposal} isn't done: {'; '.join(state['waiting'])}"}
    if _is_ancestor(primary, ptip, old):
        _note(primary, run, squashed=ptip)
        return {**base, "state": "delivered", "how": "up to date", "commit": old, "reason": "", "squashed": ptip,
                **_drop_branch(primary, pb, ptip, target, remote)}
    if integrate in ("merge", "rebase"):
        done = _deliver(primary, run, pb, target, rebase=integrate == "rebase")
        if done["state"] == "delivered":
            tip = _rev(primary, f"refs/heads/{pb}")
            # What landed, as the run's work is held in it: the branch's tip before a rebase rewrote it.
            held = ptip if integrate == "rebase" else tip
            _note(primary, run, squashed=held)
            done = {**done, "squashed": held, **_drop_branch(primary, pb, tip, target, remote)}
        return {**base, **done}
    pinned = {}
    for t in state["tasks"]:
        _git(primary, "update-ref", task_ref(t["id"]), t["tree"])
        pinned[t["id"]] = t["tree"]
    made = _squash(primary, run, state, proposal, target, old)
    if made["state"] != "squashed":
        return {**base, **made, "pinned": pinned}
    done = _fast_forward(primary, target, old, made["commit"])
    out = {**base, **done, "how": "squash", "verified": made["verified"], "pinned": pinned,
           "tasks": [t["id"] for t in state["tasks"]], "squashed": ptip}
    if done["state"] == "delivered":
        _note(primary, run, squashed=ptip)
        out.update(_drop_branch(primary, pb, ptip, target, remote))
    return out


def _squash(primary: Path, run: str, state: dict, proposal: str, target: str, old: str) -> dict:
    """The squash commit made in a temporary worktree at the target (`old`), gated by the full gate on exactly
    its tree: {state: squashed, commit, verified}, or {state: stopped, reason, conflicts | tail}; the
    temporary worktree is removed either way."""
    from .build import verified_value  # noqa: PLC0415 -- build imports modules that import this one
    from .frontmatter import update_fields  # noqa: PLC0415
    from .tasks import COMMENTS  # noqa: PLC0415 -- tasks imports this module lazily
    _ignore_worktrees(primary)
    tmp = primary / WORKTREES / f"{run}.squash-{secrets.token_hex(3)}"
    _git(primary, "worktree", "add", "-q", "--detach", str(tmp), old)
    stop = {"how": "squash", "commit": "", "target": target}
    try:
        r = _git(tmp, "merge", "--squash", "-q", state["tip"], check=False)
        if r.returncode != 0:
            conflicts = [f for f in _git(tmp, "diff", "--name-only", "--diff-filter=U", check=False).stdout.splitlines() if f]
            what = (f"conflicts in {', '.join(conflicts[:10])}{' …' if len(conflicts) > 10 else ''}" if conflicts
                    else (r.stderr or r.stdout).strip()[:400])
            return {**stop, "state": "stopped", "conflicts": conflicts,
                    "reason": f"squashing {state['branch']} onto {target}: {what}; the proposal branch keeps the work, "
                              "and the target is untouched"}
        for t in state["tasks"]:
            path = tmp / t["path"]
            if path.is_file():
                try:
                    update_fields(path, COMMENTS, **{"built-tree": t["tree"]})
                except (ValueError, UnicodeDecodeError, OSError):
                    continue
                _git(tmp, "add", "--", t["path"])
        gate, tail = _gate(tmp)
        if tail is not None:
            return {**stop, "state": "stopped", "tail": tail,
                    "reason": f"the gate fails on {state['branch']} squashed onto {target}; the proposal branch keeps "
                              f"the work, and the target is untouched:\n{tail}"}
        runs_log = paths.under("review", tmp, "runs.jsonl")
        if _git(tmp, "status", "--porcelain", "--", runs_log, check=False).stdout.strip():
            _git(tmp, "add", "--", runs_log)
        verified = verified_value(gate=True, cached=bool(gate.get("reused")))
        c = _git(tmp, "commit", "-q", "-F", "-", check=False, data=squash_message(state, proposal, verified))
        if c.returncode != 0:
            return {**stop, "state": "stopped",
                    "reason": f"git commit of the squash failed: {(c.stderr or c.stdout).strip()[:400]}"}
        return {"state": "squashed", "commit": _rev(tmp, "HEAD"), "verified": verified}
    finally:
        _remove_worktree(primary, tmp)


def _drop_branch(primary: Path, pb: str, tip: str, target: str, remote: bool) -> dict:
    """The landed proposal branch deleted locally (not while a worktree has it checked out, nor once it moved
    past `tip`), and on the target's remote when `remote` and the remote has it. Never forced: the remote
    branch goes by `git push --delete`."""
    out: dict = {"branchDeleted": False}
    where = checked_out_in(primary, pb)
    if where is not None:
        out["branchKept"] = f"{pb} is checked out in {where}"
    elif _git(primary, "update-ref", "-d", f"refs/heads/{pb}", tip, check=False).returncode == 0:
        out["branchDeleted"] = True
    else:
        out["branchKept"] = f"{pb} moved during the delivery"
    if remote:
        name = _git(primary, "config", "--get", f"branch.{target}.remote", check=False).stdout.strip()
        if not name and "origin" in _git(primary, "remote", check=False).stdout.split():
            name = "origin"
        if name and _git(primary, "ls-remote", "--exit-code", "--heads", name, pb, check=False).returncode == 0:
            r = _git(primary, "push", "-q", name, "--delete", pb, check=False)
            out["remoteDeleted"] = r.returncode == 0
            if r.returncode != 0:
                out["remoteKept"] = (r.stderr or r.stdout).strip()[:300]
    return out
