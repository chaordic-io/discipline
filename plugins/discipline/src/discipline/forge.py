"""Delivery as a pull request (GitHub, `gh`) or a merge request (GitLab, `glab`): `delivery.via: pr`
(docs/proposals/node-worktrees-and-delivery.md §3.4, §Q-a 2, 3, 7, 8; docs/SPEC.md §6.9 "Delivery as a
pull or merge request").

- **Which forge:** from the host of the remote the run pushes to (`branch.<target>.remote`, else `origin`,
  else the only remote): `github.com` is GitHub, `gitlab.com` GitLab; any other host takes the project's
  `delivery.forge` (`github` or `gitlab`), else the request is refused, saying so (`forge_for`).
- **The push:** the run's or proposal's branch, `git push <remote> refs/heads/B:refs/heads/B`, never forced,
  only a `discipline/` branch and never the target or the remote's default branch, and only when agents
  push (`commits.push: agent`, §Q-a 3, 8): `push_refusal`.
- **The request:** created the first time (`gh pr create`, `glab mr create`), edited after (`gh pr edit`,
  `glab mr update`); its title and body written from the records by `title` and `body`, never by an agent.
  A proposal's request is a draft until the proposal's last task is done, then marked ready; with
  `delivery.autoMerge: true` a ready request is set to merge itself once its checks pass, with
  `delivery.integrate`'s method (`gh pr merge --auto`, `glab mr merge --auto-merge`).
- **Merge queues** (`delivery.queue: merge-queue`, §3.4, §Q-a 6, 7): entered through auto-merge, nothing of
  discipline's own. On GitHub `gh pr merge --auto` with no method flag: when the target's protection requires
  the merge queue, it adds the pull request to the queue once its required checks pass (or at once), the queue
  setting the merge method (gh 2.108's `pr merge` help). On GitLab `glab mr merge --auto-merge` as without a
  queue: with merge trains on, auto-merge (or a merge) adds the merge request to the train (GitLab's merge
  trains docs; `glab` has no train flag of its own). Without `autoMerge` a person enqueues it.
- **Its state** (`view`): open, merged or closed, a draft or not, its checks (passing, failing, pending,
  none) and whether it merges itself; read when the run closes and by `discipline run status`. Nothing
  here waits for CI.

    deliver_request(cwd, ...)  push, create or edit, ready, auto-merge, view: the run's `request` node
    view(cwd, forge, number)   a request's state now (read-only)
    gather(cwd, ...)           the records a request's title and body are written from
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from . import config

FORGES = ("github", "gitlab")
HOSTS = {"github.com": "github", "www.github.com": "github", "gitlab.com": "gitlab", "www.gitlab.com": "gitlab"}
TOOLS = {"github": "gh", "gitlab": "glab"}
NOUNS = {"github": "pull request", "gitlab": "merge request"}
SIGILS = {"github": "#", "gitlab": "!"}
BRANCHES = "discipline/"            # only the runner's own branches are pushed for a request
TIMEOUT = 120                       # seconds one forge or push command may take
# `delivery.integrate` to each forge's merge method flags.
METHODS = {"github": {"merge": ["--merge"], "squash": ["--squash"], "rebase": ["--rebase"]},
           "gitlab": {"merge": [], "squash": ["--squash"], "rebase": ["--rebase"]}}
# The environment the forge tools run with: never a prompt, never colour.
QUIET = {"GH_PROMPT_DISABLED": "1", "NO_COLOR": "1", "NO_PROMPT": "1", "GIT_TERMINAL_PROMPT": "0"}
GIT_LEAKS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY", "GIT_COMMON_DIR")


class ForgeError(RuntimeError):
    """A request that can't be made: the reason, in a line."""


# ---- the remote and its forge ----------------------------------------------------------------------------

_SCP = re.compile(r"^(?:[^@/\s]+@)?(\[[^\]]+\]|[^:/\s]+):(?!//)(.*)$")


def parse_remote(url: str) -> tuple[str, str]:
    """A git remote URL's (host, path): the host lowercased, without user, password or port; the path without
    a leading `/` or a trailing `.git`. `https://`, `http://`, `ssh://`, `git://` and `git+ssh://` URLs and
    scp-like `user@host:owner/repo` are read; a local path (`/srv/repo.git`, `../repo`, `file://...`) has no
    host: ("", path)."""
    url = (url or "").strip()
    if not url:
        return "", ""
    if "://" in url:
        parts = urlsplit(url)
        if parts.scheme.lower() == "file":
            return "", parts.path
        host = (parts.hostname or "").lower()
        return host, _repo_path(parts.path)
    m = _SCP.match(url)
    if m and not url.startswith(("/", ".", "~")) and not re.match(r"^[A-Za-z]:[\\/]", url):
        return m.group(1).strip("[]").lower(), _repo_path(m.group(2))
    return "", url


def _repo_path(path: str) -> str:
    path = path.strip().lstrip("/").rstrip("/")
    return path[:-4] if path.endswith(".git") else path


def forge_for(host: str, override: object = None) -> str:
    """The forge of a remote's host: github.com is GitHub, gitlab.com GitLab; any other host (GitHub
    Enterprise, a GitLab of one's own) the `delivery.forge` override when it is `github` or `gitlab`; else ""."""
    known = HOSTS.get((host or "").lower(), "")
    if known:
        return known
    return override if isinstance(override, str) and override in FORGES else ""


def _env() -> dict:
    return {**{k: v for k, v in os.environ.items() if k not in GIT_LEAKS}, **QUIET}


def _git(cwd: Path | str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, env=_env(), timeout=TIMEOUT)


def remote_of(cwd: Path | str, target: str) -> str:
    """The remote a request's branch is pushed to: the target's (`branch.<target>.remote`), else `origin`, else
    the repository's only remote; "" when there is none to choose."""
    name = _git(cwd, "config", "--get", f"branch.{target}.remote").stdout.strip()
    remotes = _git(cwd, "remote").stdout.split()
    if name and name in remotes:
        return name
    if "origin" in remotes:
        return "origin"
    return remotes[0] if len(remotes) == 1 else ""


def default_branch(cwd: Path | str, remote: str) -> str:
    """The remote's default branch as the repository last saw it (`refs/remotes/<remote>/HEAD`), "" if unknown."""
    ref = _git(cwd, "symbolic-ref", "-q", f"refs/remotes/{remote}/HEAD").stdout.strip()
    prefix = f"refs/remotes/{remote}/"
    return ref[len(prefix):] if ref.startswith(prefix) else ""


def push_refusal(branch: str, target: str, default: str, agents_push: bool) -> str:
    """Why `branch` may not be pushed for a request ("" when it may): agents push only with `commits.push:
    agent`; only the runner's own `discipline/` branches; never the target or the remote's default branch."""
    if not agents_push:
        return ("`delivery.via` is pr, which pushes a branch: it needs `commits.push: agent` (a person pushes "
                "otherwise, and then delivers by merge)")
    if not branch.startswith(BRANCHES) or branch in (target, default) or not branch[len(BRANCHES):]:
        return f"{branch!r} is not a branch a request pushes (only discipline/ branches, never the target or the default branch)"
    return ""


def push(cwd: Path | str, remote: str, branch: str) -> str:
    """`branch` pushed to `remote` under the same name, never forced: "" when pushed, else git's reason."""
    r = _git(cwd, "push", "--porcelain", remote, f"refs/heads/{branch}:refs/heads/{branch}")
    return "" if r.returncode == 0 else ((r.stderr or r.stdout).strip()[-400:] or f"git push exited {r.returncode}")


# ---- the forge tools -------------------------------------------------------------------------------------


def _tool(cwd: Path | str, argv: list[str]) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(argv, cwd=cwd, capture_output=True, text=True, env=_env(), timeout=TIMEOUT)
    except FileNotFoundError:
        raise ForgeError(f"`{argv[0]}` is not installed (it makes the {'merge' if argv[0] == 'glab' else 'pull'} request)") from None
    except subprocess.TimeoutExpired:
        raise ForgeError(f"`{' '.join(argv[:3])}` took longer than {TIMEOUT} s") from None


def _run(cwd: Path | str, argv: list[str]) -> str:
    r = _tool(cwd, argv)
    if r.returncode != 0:
        raise ForgeError(f"`{' '.join(argv[:3])}` failed: {(r.stderr or r.stdout).strip()[-400:]}")
    return r.stdout


def _json(text: str):
    try:
        return json.loads(text)
    except ValueError:
        raise ForgeError(f"the forge answered something that isn't JSON: {text.strip()[:200]!r}") from None


def _number(text: str) -> int | None:
    """A request's number from a URL the tool printed (`.../pull/12`, `.../-/merge_requests/7`)."""
    m = re.search(r"/(?:pull|merge_requests)/(\d+)\b", text or "")
    return int(m.group(1)) if m else None


def find(cwd: Path | str, forge: str, branch: str, target: str) -> dict | None:
    """The open request from `branch` into `target`, if any: {number, url, draft}."""
    if forge == "github":
        rows = _json(_run(cwd, ["gh", "pr", "list", "--head", branch, "--base", target, "--state", "open",
                                "--json", "number,url,isDraft"]) or "[]")
        row = rows[0] if isinstance(rows, list) and rows and isinstance(rows[0], dict) else None
        return None if row is None else {"number": row.get("number"), "url": row.get("url", ""), "draft": bool(row.get("isDraft"))}
    rows = _json(_run(cwd, ["glab", "mr", "list", "--source-branch", branch, "--target-branch", target,
                            "--output", "json"]) or "[]")
    rows = [r for r in rows if isinstance(r, dict) and r.get("state", "opened") == "opened"] if isinstance(rows, list) else []
    if not rows:
        return None
    row = rows[0]
    return {"number": row.get("iid"), "url": row.get("web_url", ""), "draft": bool(row.get("draft"))}


def create(cwd: Path | str, forge: str, branch: str, target: str, title_: str, body_file: Path, body_: str,
           draft: bool) -> dict:
    """A new request from `branch` into `target`: {number, url}."""
    if forge == "github":
        out = _run(cwd, ["gh", "pr", "create", "--base", target, "--head", branch, "--title", title_,
                         "--body-file", str(body_file), *(["--draft"] if draft else [])])
    else:
        out = _run(cwd, ["glab", "mr", "create", "--source-branch", branch, "--target-branch", target, "--title",
                         title_, "--description", body_, "--yes", *(["--draft"] if draft else [])])
    url = next((w for w in out.split() if w.startswith("http")), "")
    number = _number(url or out)
    if number is None:
        found = find(cwd, forge, branch, target)
        if not found:
            raise ForgeError(f"the {NOUNS[forge]} was created but can't be found: {out.strip()[-200:]}")
        return found
    return {"number": number, "url": url}


def edit(cwd: Path | str, forge: str, number: int, title_: str, body_file: Path, body_: str) -> None:
    if forge == "github":
        _run(cwd, ["gh", "pr", "edit", str(number), "--title", title_, "--body-file", str(body_file)])
    else:
        _run(cwd, ["glab", "mr", "update", str(number), "--title", title_, "--description", body_])


def mark_ready(cwd: Path | str, forge: str, number: int) -> None:
    if forge == "github":
        _run(cwd, ["gh", "pr", "ready", str(number)])
    else:
        _run(cwd, ["glab", "mr", "update", str(number), "--ready"])


def auto_merge(cwd: Path | str, forge: str, number: int, integrate: str, queue: str = "local") -> None:
    """The request set to merge itself once its required checks pass, by `integrate`'s method; with `queue:
    merge-queue` that enters the target's merge queue (GitHub: no method flag, the queue sets it) or merge train
    (GitLab: the same command, the train takes auto-merged requests)."""
    method = METHODS[forge].get(integrate, METHODS[forge]["merge"])
    if forge == "github" and queue == "merge-queue":
        method = []
    if forge == "github":
        _run(cwd, ["gh", "pr", "merge", str(number), "--auto", *method])
    else:
        _run(cwd, ["glab", "mr", "merge", str(number), "--auto-merge", "--yes", *method])


GH_FIELDS = "number,url,state,isDraft,mergeStateStatus,statusCheckRollup,autoMergeRequest"


def view(cwd: Path | str, forge: str, number: int) -> dict:
    """A request's state now: {forge, number, url, state: open|merged|closed, draft, checks:
    passing|failing|pending|none, autoMerge, mergeable}. Read-only."""
    if forge == "github":
        d = _json(_run(cwd, ["gh", "pr", "view", str(number), "--json", GH_FIELDS]))
        d = d if isinstance(d, dict) else {}
        return {"forge": forge, "number": d.get("number", number), "url": d.get("url", ""),
                "state": str(d.get("state") or "").lower() or "unknown", "draft": bool(d.get("isDraft")),
                "checks": gh_checks(d.get("statusCheckRollup")), "autoMerge": bool(d.get("autoMergeRequest")),
                "mergeable": str(d.get("mergeStateStatus") or "").lower()}
    d = _json(_run(cwd, ["glab", "mr", "view", str(number), "--output", "json"]))
    d = d if isinstance(d, dict) else {}
    state = {"opened": "open", "locked": "open"}.get(str(d.get("state") or ""), str(d.get("state") or "") or "unknown")
    pipeline = d.get("head_pipeline") or d.get("pipeline") or {}
    return {"forge": forge, "number": d.get("iid", number), "url": d.get("web_url", ""), "state": state,
            "draft": bool(d.get("draft") or d.get("work_in_progress")),
            "checks": gl_checks(pipeline.get("status") if isinstance(pipeline, dict) else None),
            "autoMerge": bool(d.get("merge_when_pipeline_succeeds") or d.get("auto_merge_enabled")),
            "mergeable": str(d.get("detailed_merge_status") or d.get("merge_status") or "").lower()}


def gh_checks(rollup: object) -> str:
    """GitHub's `statusCheckRollup` in a word: failing if any check failed, pending if any hasn't finished,
    passing when all passed (or were skipped or neutral), none when there are none."""
    if not isinstance(rollup, list) or not rollup:
        return "none"
    states = []
    for c in rollup:
        if not isinstance(c, dict):
            continue
        if c.get("__typename") == "StatusContext" or ("state" in c and "conclusion" not in c):
            states.append({"SUCCESS": "ok", "PENDING": "wait", "EXPECTED": "wait"}.get(str(c.get("state") or "").upper(), "bad"))
        elif str(c.get("status") or "").upper() != "COMPLETED":
            states.append("wait")
        else:
            states.append("ok" if str(c.get("conclusion") or "").upper() in ("SUCCESS", "SKIPPED", "NEUTRAL") else "bad")
    if not states:
        return "none"
    return "failing" if "bad" in states else "pending" if "wait" in states else "passing"


def gl_checks(status: object) -> str:
    """A GitLab pipeline's status in a word, as `gh_checks`."""
    s = str(status or "").lower()
    if not s:
        return "none"
    if s in ("success", "skipped", "manual"):
        return "passing"
    if s in ("failed", "canceled", "canceling"):
        return "failing"
    return "pending"


def state_text(req: dict) -> str:
    """A request's state in a line: "pull request #12 (open, checks passing, merges itself)"."""
    forge = str(req.get("forge") or "github")
    head = f"{NOUNS.get(forge, 'request')} {SIGILS.get(forge, '#')}{req.get('number')}"
    bits = [str(req.get("state") or "unknown")]
    if req.get("draft"):
        bits.append("draft")
    if req.get("state") == "open":
        bits.append(f"checks {req.get('checks') or 'none'}")
        if req.get("autoMerge"):
            bits.append("merges itself")
    return f"{head} ({', '.join(bits)})" + (f" {req['url']}" if req.get("url") else "")


# ---- the records a request is written from ---------------------------------------------------------------

_ITEM = re.compile(r"^- \[[ xX]\] \*\*A(\d+)\. (.+?)\*\*.*?\(task ([^\s·)]+)")


def _show(cwd: Path | str, rev: str, path: str) -> str | None:
    r = _git(cwd, "show", f"{rev}:{path}")
    return r.stdout if r.returncode == 0 else None


def _front(text: str | None) -> tuple[dict, str]:
    from . import frontmatter  # noqa: PLC0415 -- only the records' task files are read with it
    if not text:
        return {}, ""
    try:
        meta, rest = frontmatter.split(text)
    except frontmatter.FrontMatterError:
        return {}, text
    return (meta if isinstance(meta, dict) else {}), rest


def brief_line(text: str) -> str:
    """A task's brief in a line: the first line of prose under `## Brief` (HTML comments left out), else ""."""
    inside, comment = False, False
    for line in (text or "").splitlines():
        s = line.strip()
        if s.startswith("## "):
            if inside:
                return ""
            inside = s[3:].strip().lower() == "brief"
            continue
        if not inside:
            continue
        if comment:
            comment = "-->" not in s
            continue
        if s.startswith("<!--"):
            comment = "-->" not in s
            continue
        if s:
            return s
    return ""


def commits(cwd: Path | str, target: str, tip: str) -> list[dict]:
    """The commits of `target..tip`, oldest first: {commit, subject, trailers: [(key, value)]}."""
    out = _git(cwd, "log", "--reverse", "--format=%H%x1f%s%x1f%(trailers:only,unfold)%x1e", f"{target}..{tip}").stdout
    rows = []
    for chunk in out.split("\x1e"):
        parts = chunk.strip("\n").split("\x1f")
        if len(parts) < 3:
            continue
        pairs = [(k.strip(), v.strip()) for k, sep, v in (line.partition(":") for line in parts[2].splitlines()) if sep]
        rows.append({"commit": parts[0].strip(), "subject": parts[1].strip(), "trailers": pairs})
    return rows


def gather(cwd: Path | str, branch: str, target: str, run: str = "", proposal: str = "", reviews: list | None = None,
           cost: float | None = None, seconds: float | None = None, waiting: list | None = None) -> dict:
    """The records a request's title and body are written from, read at `branch`'s tip against `target`: its
    tasks (each task commit's `Task:` trailer, with the task file's title and the first line of its brief),
    the gates (`Verified:` of each commit), the assumptions built for those tasks (their proposals'
    `docs/assumptions/` items naming the task), this run's review outcome (`reviews`: the review stage's
    counts), its cost and time, and for a proposal what it still waits for."""
    tip = f"refs/heads/{branch}"
    rows = commits(cwd, f"refs/heads/{target}", tip)
    tasks: list[dict] = []
    gates: list[dict] = []
    for c in rows:
        for k, v in c["trailers"]:
            if k == "Task" and v not in [t["id"] for t in tasks]:
                tasks.append({"id": v})
        verified = [v for k, v in c["trailers"] if k == "Verified"]
        if verified:
            gates.append({"commit": c["commit"][:12], "subject": c["subject"], "verified": verified[-1]})
    for t in tasks:
        meta, rest = _front(_show(cwd, tip, f"docs/tasks/{t['id']}.md") or _task_file(cwd, tip, t["id"]))
        t["title"] = " ".join(str(meta.get("title") or "").split())
        t["brief"] = brief_line(rest)
    assumed: list[dict] = []
    for name in dict.fromkeys(t["id"].split("/")[0] for t in tasks if "/" in t["id"]):
        text = _show(cwd, tip, f"docs/assumptions/{name}.md") or ""
        for line in text.splitlines():
            m = _ITEM.match(line)
            if m and m.group(3) in [t["id"] for t in tasks]:
                assumed.append({"id": f"{name}#a{m.group(1)}", "question": m.group(2).strip(), "task": m.group(3)})
    counts: dict[str, int] = {}
    for rv in reviews or []:
        for k, v in ((rv or {}).get("counts") or {}).items() if isinstance(rv, dict) else ():
            if isinstance(v, int) and not isinstance(v, bool):
                counts[k] = counts.get(k, 0) + v
    title_ = proposal
    if proposal:
        meta, _ = _front(_show(cwd, tip, f"docs/proposals/{proposal}.md"))
        title_ = " ".join(str(meta.get("title") or "").split()) or proposal
    return {"run": run, "branch": branch, "target": target, "proposal": proposal, "proposalTitle": title_,
            "tasks": tasks, "gates": gates, "assumptions": assumed,
            "review": {"runs": len(reviews or []), "counts": counts}, "cost": cost, "seconds": seconds,
            "waiting": list(waiting or [])}


def _task_file(cwd: Path | str, tip: str, tid: str) -> str | None:
    """A task's file at `tip` when its name isn't `<id>.md` (`docs/tasks/<proposal>/<NN>-<slug>.md`)."""
    if "/" not in tid:
        return None
    folder, number = tid.rsplit("/", 1)
    names = _git(cwd, "ls-tree", "--name-only", f"{tip}:docs/tasks/{folder}").stdout.split("\n")
    name = next((n for n in names if n.startswith(f"{number}-") and n.endswith(".md")), "")
    return _show(cwd, tip, f"docs/tasks/{folder}/{name}") if name else None


def title(record: dict) -> str:
    """A request's title from its records: the proposal's title; a run's one task as "<id>: <title>"; else
    "Run <run>: <ids>"."""
    if record.get("proposal"):
        return str(record.get("proposalTitle") or record["proposal"])[:200]
    ts = record.get("tasks") or []
    if len(ts) == 1:
        return f"{ts[0]['id']}: {ts[0].get('title') or ''}".rstrip(": ")[:200]
    ids = ", ".join(t["id"] for t in ts) or "no tasks yet"
    return f"Run {record.get('run') or ''}: {ids}"[:200]


def _duration(seconds: float) -> str:
    s = int(round(seconds))
    h, rest = divmod(s, 3600)
    m, s = divmod(rest, 60)
    return f"{h} h {m} min" if h else f"{m} min {s} s" if m else f"{s} s"


def body(record: dict) -> str:
    """A request's body from its records (a template; no agent writes any of it)."""
    out = []
    if record.get("proposal"):
        out.append(f"Proposal `{record['proposal']}`, from `{record.get('branch')}` into `{record.get('target')}`.")
    else:
        out.append(f"Run `{record.get('run')}`, from `{record.get('branch')}` into `{record.get('target')}`.")
    if record.get("waiting"):
        out += ["", "**Not ready yet:** the proposal's last task isn't done:"]
        out += [f"- {w}" for w in record["waiting"]]
    out += ["", "## Tasks", ""]
    ts = record.get("tasks") or []
    out += [f"- **{t['id']}** {t.get('title') or ''}".rstrip() + (f": {t['brief']}" if t.get("brief") else "") for t in ts]
    if not ts:
        out.append("- none committed yet")
    rv = record.get("review") or {}
    c = rv.get("counts") or {}
    out += ["", "## Review", ""]
    if not rv.get("runs"):
        out.append("- no review ran in this run")
    else:
        out.append(f"- {c.get('found', 0)} findings: {c.get('fixed', 0)} fixed, {c.get('rejected', 0)} rejected, "
                   f"{c.get('open', 0)} open; {c.get('questions', 0)} questions, {c.get('assumed', 0)} built on an assumption")
    out += ["", "## Assumptions built", ""]
    out += [f"- {a['id']} ({a['task']}): {a['question']}" for a in record.get("assumptions") or []]
    if not record.get("assumptions"):
        out.append("- none")
    out += ["", "## Gate", ""]
    out += [f"- `{g['commit']}` {g['subject']}: Verified: {g['verified']}" for g in record.get("gates") or []]
    if not record.get("gates"):
        out.append("- no commit carries a `Verified:` line")
    out += ["", "## Cost and time", ""]
    cost, secs = record.get("cost"), record.get("seconds")
    out.append(f"- cost {'unknown' if cost is None else f'${cost:.2f}'}, time {'unknown' if secs is None else _duration(secs)}"
               + (f" (run `{record['run']}`)" if record.get("run") else ""))
    if record.get("queue") == "merge-queue":
        out += ["", "Written by discipline from the run's records; it goes through the target's merge queue (a merge "
                "train on GitLab): " + ("set to auto-merge, it enters the queue once its checks pass."
                                        if record.get("autoMerge") else "a person adds it (`delivery.autoMerge` is off).")]
    else:
        out += ["", "Written by discipline from the run's records; a person merges it unless `delivery.autoMerge` is true."]
    return "\n".join(out) + "\n"


# ---- the request node ------------------------------------------------------------------------------------


def deliver_request(cwd: Path | str, branch: str, target: str, record: dict, *, agents_push: bool,
                    override: object = None, ready: bool = True, auto: bool = False, integrate: str = "merge",
                    queue: str | None = None) -> dict:
    """The request node: `branch` pushed, its request into `target` created or edited from `record`, marked
    ready when `ready` (a draft otherwise, on creation), set to merge itself when `auto` and ready (entering the
    merge queue or train with `queue: merge-queue`; `queue` None reads `delivery.queue` from the project settings
    at `cwd`), then read. Returns {state: delivered|stopped, how, forge, number, url, branch, target, remote,
    created, queue, request: view, reason}; `stopped` says why, and nothing is pushed after a refusal."""
    if queue is None:
        queue = project_queue(cwd)
    out: dict = {"state": "stopped", "how": "", "forge": "", "number": None, "url": "", "branch": branch,
                 "target": target, "remote": "", "created": False, "queue": queue, "reason": ""}
    record = {**record, "queue": queue, "autoMerge": bool(auto)}
    try:
        remote = remote_of(cwd, target)
        if not remote:
            raise ForgeError("no git remote to push the request's branch to")
        out["remote"] = remote
        # The URL as configured: `git remote get-url` applies `url.<base>.insteadOf`, which may hide the forge's host.
        url = _git(cwd, "config", "--get", f"remote.{remote}.url").stdout.strip()
        forge = forge_for(parse_remote(url)[0], override)
        if not forge:
            raise ForgeError(f"the remote {remote} ({parse_remote(url)[0] or url}) is neither github.com nor gitlab.com: "
                             "set `delivery.forge` to github or gitlab")
        out.update(forge=forge, how=NOUNS[forge])
        why = push_refusal(branch, target, default_branch(cwd, remote), agents_push)
        if why:
            raise ForgeError(why)
        failed = push(cwd, remote, branch)
        if failed:
            raise ForgeError(f"could not push {branch}: {failed}")
        title_, body_ = title(record), body(record)
        with tempfile.TemporaryDirectory(prefix="discipline-request-") as tmp:
            body_file = Path(tmp) / "body.md"
            body_file.write_text(body_, encoding="utf-8")
            found = find(cwd, forge, branch, target)
            if found:
                edit(cwd, forge, int(found["number"]), title_, body_file, body_)
            else:
                found = {**create(cwd, forge, branch, target, title_, body_file, body_, draft=not ready), "draft": not ready}
                out["created"] = True
        number = int(found["number"])
        out.update(number=number, url=found.get("url") or "")
        if ready and found.get("draft"):
            mark_ready(cwd, forge, number)
        if auto and ready:
            auto_merge(cwd, forge, number, integrate, queue)
            out["autoMerge"] = integrate
        out["request"] = view(cwd, forge, number)
        out["url"] = out["request"].get("url") or out["url"]
        out["state"] = "delivered"
    except (ForgeError, OSError, subprocess.SubprocessError, ValueError) as e:
        out["reason"] = str(e)
    return out


def project_queue(cwd: Path | str) -> str:
    """`delivery.queue` of the project settings at `cwd` (`local` or `merge-queue`), `local` when absent or
    unreadable (`discipline check` reports a malformed one)."""
    try:
        settings = config.load("project", Path(cwd), default={}, validate=False)
    except (config.ConfigError, OSError):
        settings = {}
    return config.delivery_settings(settings)["queue"]
