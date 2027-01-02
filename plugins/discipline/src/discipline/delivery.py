"""discipline delivery detect [--target BRANCH] [--json]: does every commit on the target reach users?

Reads the CI files it knows, GitHub Actions (`.github/workflows/*.yml`, `*.yaml`) first, then GitLab CI
(`.gitlab-ci.yml`), and reports, each with its file and line, one of:

    deploys on every push to <target>   a workflow or job that deploys runs on pushes to the target
    releases on tags                    it runs on tags (or on a GitHub release) and nothing on the target
    can't tell                          neither, no CI file it knows, or a CI file it doesn't read

with the `delivery:` block that follows (docs/SPEC.md §6.9 "Detect, then ask"): every commit ships means
`unit: proposal`, `via: pr` (unfinished work never reaches the target); tags ship means `unit: run`,
`via: merge` (phase 2's behaviour); can't tell gives none, and bootstrap and /discipline:upgrade ask
"Does every commit on <target> reach users?". It writes nothing: the person's answer decides the block.

A workflow or job *deploys* when it has an `environment:`, when its file, name or job names deploy,
release, publish or ship, when its GitLab stage is one of those or it is the `pages` job, or when a step
uses an action or runs a command known to deploy (DEPLOY_ACTIONS, DEPLOY_COMMANDS). One that runs on
pushes but deploys nothing it recognises is listed as `ci` and not counted.

The target is `--target`, else the project settings' `delivery.target`, else the branch checked out in the
primary worktree, else the default branch. Exit 0 whatever it finds; 2 on a bad argument.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

SAYS = {"push": "deploys on every push to {target}", "tags": "releases on tags", "unknown": "can't tell"}
# The `delivery:` block each verdict gives (node-worktrees-and-delivery §3.6); "unknown" gives none: ask.
BLOCKS: dict[str, dict | None] = {"push": {"unit": "proposal", "via": "pr"}, "tags": {"unit": "run", "via": "merge"},
                                  "unknown": None}
QUESTION = "Does every commit on {target} reach users?"
# What the skills write when the person gives no answer: the safe side, with this comment above it.
NO_ANSWER = {"unit": "proposal", "via": "pr"}

# CI systems it doesn't read: their presence makes "releases on tags" a "can't tell" (they may deploy on push).
UNREAD = (".circleci/config.yml", "Jenkinsfile", ".travis.yml", "azure-pipelines.yml", "bitbucket-pipelines.yml",
          ".drone.yml", ".buildkite/pipeline.yml", ".woodpecker.yml", "cloudbuild.yaml", "cloudbuild.yml")

DEPLOY_WORD = re.compile(r"(?<![a-z])(deploy|deployment|release|publish|ship)(?![a-z])", re.IGNORECASE)
DEPLOY_ACTIONS = ("actions/deploy-pages", "peaceiris/actions-gh-pages", "jamesives/github-pages-deploy-action",
                  "softprops/action-gh-release", "docker/build-push-action", "aws-actions/amazon-ecs-deploy",
                  "google-github-actions/deploy-", "azure/webapps-deploy", "azure/functions-action",
                  "amondnet/vercel-action", "nwtgck/actions-netlify", "superfly/flyctl-actions",
                  "pypa/gh-action-pypi-publish", "cloudflare/wrangler-action", "cloudflare/pages-action",
                  "goreleaser/goreleaser-action", "ncipollo/release-action", "appleboy/ssh-action")
DEPLOY_COMMANDS = re.compile(
    r"\b(deploy|gh release create|npm publish|yarn publish|pnpm publish|twine upload|uv publish|poetry publish|"
    r"cargo publish|gem push|docker push|docker buildx build[^\n]*--push|kubectl (apply|rollout|set image)|"
    r"helm (upgrade|install)|terraform apply|goreleaser|mvn deploy|gradlew? publish|dotnet nuget push|"
    r"wrangler (publish|pages)|rsync [^\n]*@|scp [^\n]*@)\b")
GITLAB_RESERVED = {"default", "include", "stages", "variables", "workflow", "image", "services", "cache",
                   "before_script", "after_script", "types"}
GITLAB_DEPLOY_STAGES = {"deploy", "release", "publish", "production", "prod", "ship"}


# --- a tolerant outline of a YAML file -------------------------------------------------------------------
# CI files use YAML that discipline's strict config reader (yamlconf) refuses on purpose (flow mappings,
# anchors, multi-line strings), so detection reads an outline instead: mappings, lists and scalars by
# indentation, each with its line, and whatever it doesn't understand skipped rather than refused. It reads
# enough to find triggers and deploy steps; it is never used for discipline's own files.

@dataclass
class Node:
    line: int
    value: object = None                           # a scalar string, a list of strings (a flow list), or None
    map: dict[str, Node] = field(default_factory=dict)
    items: list[Node] = field(default_factory=list)

    def get(self, key: str) -> Node | None:
        return self.map.get(key)

    def strings(self) -> list[str]:
        """The node's scalars: a scalar, a flow list, or a block list of scalars."""
        if isinstance(self.value, list):
            return list(self.value)
        if isinstance(self.value, str):
            return [self.value]
        return [str(i.value) for i in self.items if isinstance(i.value, str)]

    def text(self) -> str:
        """Every scalar under the node, one per line (the commands of a step, a job's script)."""
        out = self.strings() if self.value is not None else []
        for child in [*self.map.values(), *self.items]:
            out.append(child.text())
        return "\n".join(o for o in out if o)


_KEY = re.compile(r"""^("(?:[^"\\]|\\.)*"|'(?:[^']|'')*'|[^\s'"\-\[{#][^:]*?|-[^\s:][^:]*?)\s*:(?:\s+(.*)|$)""")


def _strip_comment(s: str) -> str:
    quote = ""
    for i, ch in enumerate(s):
        if quote:
            if ch == quote:
                quote = ""
        elif ch in "'\"" and (i == 0 or s[i - 1] in " \t[{,:"):
            quote = ch
        elif ch == "#" and (i == 0 or s[i - 1] in " \t"):
            return s[:i].rstrip()
    return s.rstrip()


def _unquote(s: str) -> str:
    s = s.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "'\"":
        return s[1:-1].replace("''", "'") if s[0] == "'" else s[1:-1].replace('\\"', '"')
    return s


def _scalar(s: str) -> object:
    s = s.strip()
    if s.startswith("[") and s.endswith("]"):
        inner = s[1:-1].strip()
        return [_unquote(p) for p in inner.split(",") if p.strip()] if inner else []
    return _unquote(s)


def _lines(text: str) -> list[tuple[int, str, int]]:
    """(indent, content, line number) of each line that has content; a block scalar's lines (after `|` or
    `>`) are kept whole, as text of the key above them, and a flow list spread over lines joined."""
    out: list[tuple[int, str, int]] = []
    raw = text.splitlines()
    i = 0
    while i < len(raw):
        line = raw[i].replace("\t", "  ")
        content = _strip_comment(line.lstrip(" "))
        indent = len(line) - len(line.lstrip(" "))
        i += 1
        no = i
        if not content or content in ("---", "..."):
            continue
        if re.search(r"(:|^-)\s*[|>][-+0-9]*$", content):          # a block scalar: gather its lines
            block: list[str] = []
            while i < len(raw) and (not raw[i].strip() or len(raw[i]) - len(raw[i].lstrip(" ")) > indent):
                block.append(raw[i].strip())
                i += 1
            content = re.sub(r"[|>][-+0-9]*$", "", content) + "\x00" + "\n".join(b for b in block if b)
        elif content.count("[") > content.count("]"):              # a flow list over several lines
            while i < len(raw) and content.count("[") > content.count("]"):
                content += " " + _strip_comment(raw[i].strip())
                i += 1
        out.append((indent, content, no))
    return out


def _value(rest: str) -> object:
    if "\x00" in rest:
        return rest.split("\x00", 1)[1]
    return _scalar(rest)


def _parse(lines: list[tuple[int, str, int]], i: int, indent: int) -> tuple[Node, int]:
    line = lines[i][2] if i < len(lines) else 0
    node = Node(line)
    is_item = lambda c: c == "-" or c.startswith("- ") or c.startswith("-\x00")  # noqa: E731
    seq = i < len(lines) and is_item(lines[i][1])
    while i < len(lines):
        ind, content, no = lines[i]
        if ind < indent or (ind == indent and is_item(content) != seq):
            break
        if ind > indent:                                            # not understood: skipped
            i += 1
            continue
        if seq:
            rest = content[1:].lstrip(" ")
            if not rest:
                if i + 1 < len(lines) and lines[i + 1][0] > indent:
                    child, i = _parse(lines, i + 1, lines[i + 1][0])
                    child.line = no
                else:
                    child, i = Node(no), i + 1
                node.items.append(child)
                continue
            if rest.startswith("\x00"):
                node.items.append(Node(no, rest[1:]))
                i += 1
                continue
            m = _KEY.match(rest)
            if m:                                                   # `- key: value`: a mapping in the item
                off = ind + (len(content) - len(rest))
                lines[i] = (off, rest, no)
                child, i = _parse(lines, i, off)
                child.line = no
                node.items.append(child)
            else:
                node.items.append(Node(no, _value(rest)))
                i += 1
            continue
        m = _KEY.match(content.split("\x00", 1)[0]) if "\x00" in content else _KEY.match(content)
        if not m:
            i += 1
            continue
        key = _unquote(m.group(1))
        rest = (m.group(2) or "").strip()
        if "\x00" in content:
            node.map[key] = Node(no, content.split("\x00", 1)[1])
            i += 1
            continue
        if rest:
            node.map[key] = Node(no, _value(rest))
            i += 1
            continue
        nxt = lines[i + 1] if i + 1 < len(lines) else None
        if nxt and (nxt[0] > indent or (nxt[0] == indent and is_item(nxt[1]))):
            child, i = _parse(lines, i + 1, nxt[0])
            child.line = no
            node.map[key] = child
        else:
            node.map[key] = Node(no)
            i += 1
    return node, i


def outline(text: str) -> Node:
    """The outline of a YAML document: a Node whose `map`, `items` and `value` follow its indentation."""
    lines = _lines(text)
    if not lines:
        return Node(1)
    node, _ = _parse(lines, 0, lines[0][0])
    return node


# --- what the CI files say --------------------------------------------------------------------------------

@dataclass
class Finding:
    kind: str                                      # push | tags | ci
    file: str
    line: int
    what: str

    def as_dict(self) -> dict:
        return {"kind": self.kind, "file": self.file, "line": self.line, "what": self.what}


def _gh_match(patterns: list[str], name: str) -> bool:
    """GitHub's branch filter: the last pattern that matches decides, `!` negating; `*` stops at `/`, `**`
    doesn't (fnmatch's `*` is close enough for a branch name: a wrongly matched branch means "push")."""
    hit = False
    for p in patterns:
        neg = p.startswith("!")
        pat = p[1:] if neg else p
        if fnmatch.fnmatchcase(name, pat.replace("**", "*")):
            hit = not neg
    return hit


def _deploys_github(rel: str, root: Node) -> str:
    """Why a GitHub workflow deploys ("" when it shows nothing it knows), with the line: an environment, an
    action or a command first, then a job's, the workflow's or the file's name."""
    jobs = root.get("jobs")
    for job_id, job in (jobs.map.items() if jobs else ()):
        env = job.get("environment")
        if env:
            what = env.value if isinstance(env.value, str) else (env.get("name").value if env.get("name") else "")
            return f"job {job_id} has environment {what or '(set)'} (line {env.line})"
        steps = job.get("steps")
        for step in (steps.items if steps else ()):
            uses = step.get("uses")
            if uses and isinstance(uses.value, str) and any(uses.value.lower().startswith(a) for a in DEPLOY_ACTIONS):
                return f"job {job_id} uses {uses.value.split('@')[0]} (line {uses.line})"
            run = step.get("run")
            if run and isinstance(run.value, str):
                m = DEPLOY_COMMANDS.search(run.value)
                if m:
                    return f"job {job_id} runs `{m.group(0)}` (line {run.line})"
    for job_id, job in (jobs.map.items() if jobs else ()):
        jname = job.get("name")
        if DEPLOY_WORD.search(job_id) or (jname and isinstance(jname.value, str) and DEPLOY_WORD.search(jname.value)):
            return f"job {job_id} deploys by its name (line {job.line})"
    name = root.get("name")
    if name and isinstance(name.value, str) and DEPLOY_WORD.search(name.value):
        return f"it is named {name.value!r} (line {name.line})"
    if DEPLOY_WORD.search(Path(rel).stem):
        return f"its file is named {Path(rel).name}"
    return ""


def _github(rel: str, text: str, target: str) -> list[Finding]:
    root = outline(text)
    on = root.get("on") or root.get("true")
    if on is None:
        return []
    events: dict[str, Node] = {}
    if on.value is not None:
        events = {e: Node(on.line) for e in on.strings()}
    elif on.items:
        events = {str(i.value): i for i in on.items if isinstance(i.value, str)}
    else:
        events = dict(on.map)
    why = _deploys_github(rel, root)
    found: list[Finding] = []
    push = events.get("push")
    if push is not None:
        keys = set(push.map)
        branch_filter = keys & {"branches", "branches-ignore"}
        tag_filter = keys & {"tags", "tags-ignore"}
        paths = push.get("paths") or push.get("paths-ignore")
        on_target = tag_only = False
        if not branch_filter and not tag_filter:
            on_target, where = True, "every push"
        elif branch_filter:
            if push.get("branches"):
                on_target = _gh_match(push.get("branches").strings(), target)
            else:
                on_target = not _gh_match(push.get("branches-ignore").strings(), target)
            where = f"pushes to {target}"
        else:
            tag_only = True
        line = push.line
        if on_target:
            what = f"runs on {where}" + (f" (when files under {', '.join(paths.strings())} change)" if paths else "")
            found.append(Finding("push", rel, line, f"{what}, and deploys: {why}") if why
                         else Finding("ci", rel, line, f"{what}, deploys nothing it recognises (not counted)"))
        if (tag_filter or (not branch_filter)) and why:
            tags = push.get("tags")
            pats = ", ".join(tags.strings()) if tags else "any"
            if tag_only or tag_filter:
                found.append(Finding("tags", rel, (tags or push).line, f"runs on pushed tags ({pats}), and deploys: {why}"))
    release = events.get("release")
    if release is not None:
        found.append(Finding("tags", rel, release.line, f"runs on a GitHub release, and deploys: {why}") if why
                     else Finding("ci", rel, release.line, "runs on a GitHub release, deploys nothing it recognises (not counted)"))
    wr = events.get("workflow_run")
    if wr is not None and why and wr.get("branches") and _gh_match(wr.get("branches").strings(), target):
        flows = ", ".join(wr.get("workflows").strings()) if wr.get("workflows") else "another workflow"
        found.append(Finding("push", rel, wr.line, f"runs after {flows} on {target}, and deploys: {why}"))
    return found


_COND = re.compile(r"""\$(\w+)\s*(==|!=|=~|!~)\s*("[^"]*"|'[^']*'|\$\w+|/(?:[^/\\]|\\.)*/|null)""")
_BRANCH_VARS = {"CI_COMMIT_BRANCH", "CI_COMMIT_REF_NAME", "CI_COMMIT_REF_SLUG"}


def _gitlab_if(expr: str, target: str, default: str) -> str:
    """What a rule's `if:` gives: "push" (the target's pushes), "tags", "other" (it reads it and it isn't
    either: merge requests, another branch), or "" (it can't read it)."""
    if re.search(r"\$CI_COMMIT_TAG\b(?!\s*==\s*null)", expr) and not re.search(r"\$CI_COMMIT_TAG\s*==", expr):
        return "tags"
    for var, op, val in _COND.findall(expr):
        if var not in _BRANCH_VARS or op.startswith("!"):
            continue
        if val == "$CI_DEFAULT_BRANCH":
            if target == default:
                return "push"
            continue
        if val.startswith("/"):
            try:
                if re.search(val[1:-1], target):
                    return "push"
            except re.error:
                return ""
            continue
        if _unquote(val) == target:
            return "push"
    if re.fullmatch(r"\s*\$CI_COMMIT_BRANCH\s*", expr):
        return "push"
    return "other" if _COND.search(expr) or "$CI_PIPELINE_SOURCE" in expr or "$CI_MERGE_REQUEST" in expr else ""


def _gitlab_refs(node: Node | None) -> list[str]:
    if node is None:
        return []
    return node.get("refs").strings() if node.get("refs") else node.strings()


def _gitlab_ref_hits(refs: list[str], target: str) -> set[str]:
    hits = set()
    for r in refs:
        if r == "tags":
            hits.add("tags")
        elif r in ("branches", "pushes") or r == target:
            hits.add("push")
        elif r.startswith("/") and r.endswith("/") and len(r) > 1:
            try:
                if re.search(r[1:-1], target):
                    hits.add("push")
            except re.error:
                pass
    return hits


def _gitlab(rel: str, text: str, target: str, default: str) -> list[Finding]:
    root = outline(text)
    found: list[Finding] = []
    for job_id, job in root.map.items():
        if job_id in GITLAB_RESERVED or job_id.startswith(".") or not job.map:
            continue
        stage = job.get("stage")
        env = job.get("environment")
        script = "\n".join(n.text() for n in (job.get("script"), job.get("before_script")) if n)
        m = DEPLOY_COMMANDS.search(script)
        why = (f"it has environment {env.value if isinstance(env.value, str) else '(set)'} (line {env.line})" if env
               else f"its stage is {stage.value} (line {stage.line})"
               if stage and isinstance(stage.value, str) and stage.value.lower() in GITLAB_DEPLOY_STAGES
               else "it is the pages job" if job_id == "pages"
               else "its name says so" if DEPLOY_WORD.search(job_id)
               else f"its script runs `{m.group(0)}`" if m else "")
        when = job.get("when")
        if when and when.value == "manual":
            continue
        rules, only, except_ = job.get("rules"), job.get("only"), job.get("except")
        hits: dict[str, int] = {}
        if rules is not None:
            for rule in rules.items:
                rw = rule.get("when")
                if rw and rw.value in ("never", "manual"):
                    continue
                cond = rule.get("if")
                if cond is None:
                    hits.setdefault("push", rule.line)              # a rule with no `if`: every pipeline
                    continue
                got = _gitlab_if(str(cond.value or ""), target, default)
                if got in ("push", "tags"):
                    hits.setdefault(got, cond.line)
        elif only is not None:
            for h in _gitlab_ref_hits(_gitlab_refs(only), target):
                hits.setdefault(h, only.line)
        else:
            hits = {"push": job.line, "tags": job.line}             # no rules, no only: every pipeline
        if except_ is not None:
            for h in _gitlab_ref_hits(_gitlab_refs(except_), target):
                hits.pop(h, None)
        for kind in ("push", "tags"):
            if kind not in hits:
                continue
            on = f"pushes to {target}" if kind == "push" else "tags"
            found.append(Finding(kind, rel, hits[kind], f"job {job_id} runs on {on}, and deploys: {why}") if why
                         else Finding("ci", rel, hits[kind], f"job {job_id} runs on {on}, deploys nothing it recognises (not counted)"))
    return found


def detect(root: Path | str, target: str, default: str | None = None) -> dict:
    """What the CI files under `root` say about `target` (the JSON `discipline delivery detect --json` prints)."""
    root = Path(root)
    default = default or target
    findings: list[Finding] = []
    read: list[str] = []
    wf = root / ".github" / "workflows"
    files = sorted([*wf.glob("*.yml"), *wf.glob("*.yaml")]) if wf.is_dir() else []
    for f in files:
        rel = f.relative_to(root).as_posix()
        read.append(rel)
        findings += _github(rel, f.read_text(encoding="utf-8", errors="replace"), target)
    gl = root / ".gitlab-ci.yml"
    if gl.is_file():
        read.append(".gitlab-ci.yml")
        findings += _gitlab(".gitlab-ci.yml", gl.read_text(encoding="utf-8", errors="replace"), target, default)
    unread = [u for u in UNREAD if (root / u).exists()]
    kinds = {f.kind for f in findings}
    verdict = "push" if "push" in kinds else "tags" if "tags" in kinds else "unknown"
    reason = ""
    if verdict == "tags" and unread:
        verdict, reason = "unknown", f"it doesn't read {', '.join(unread)}, which may deploy on push"
    elif verdict == "unknown":
        reason = ("no CI file it knows" if not read and not unread
                  else f"it doesn't read {', '.join(unread)}" if not read
                  else "no workflow or job it read deploys on pushes to the target or on tags")
    return {"target": target, "verdict": verdict, "says": SAYS[verdict].format(target=target), "reason": reason,
            "findings": [f.as_dict() for f in findings], "read": read, "unread": unread,
            "delivery": BLOCKS[verdict], "question": QUESTION.format(target=target) if verdict == "unknown" else ""}


def _git(cwd: Path, *args: str) -> str:
    try:
        r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=False)
    except OSError:
        return ""
    return r.stdout.strip() if r.returncode == 0 else ""


def default_branch(cwd: Path) -> str:
    """The remote's default branch (`refs/remotes/origin/HEAD`), else main or master if one exists, else ""."""
    ref = _git(cwd, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    if "/" in ref:
        return ref.split("/", 1)[1]
    for name in ("main", "master"):
        if _git(cwd, "rev-parse", "--verify", "--quiet", f"refs/heads/{name}"):
            return name
    return ""


def resolve_target(cwd: Path) -> str:
    """`delivery.target` from the project settings, else the primary worktree's branch, else the default branch."""
    from . import config, pipelines, worktrees  # noqa: PLC0415  (only when no --target is given)
    try:
        primary = worktrees.primary_worktree(cwd)
    except worktrees.WorktreeError:
        primary = cwd
    try:
        target = config.delivery_settings(pipelines.settings(primary))["target"] or ""
    except Exception:  # noqa: BLE001  (a broken settings file is `discipline check`'s to report; fall back)
        target = ""
    if not target:
        target = _git(primary, "symbolic-ref", "--quiet", "--short", "HEAD")   # "" when detached; a new branch's name
    return target or default_branch(cwd) or "main"


def render(r: dict) -> str:
    out = [f"target: {r['target']}", r["says"] + (f" ({r['reason']})" if r["reason"] else "")]
    for f in r["findings"]:
        out.append(f"  {f['file']}:{f['line']}: {f['kind']}: {f['what']}")
    out.append(f"read: {', '.join(r['read']) or 'no CI file it knows'}")
    if r["unread"]:
        out.append(f"not read: {', '.join(r['unread'])}")
    if r["delivery"]:
        out.append("delivery: " + ", ".join(f"{k}: {v}" for k, v in r["delivery"].items()))
    else:
        out.append(f"ask: {r['question']}")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="discipline delivery", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("detect", help="what the CI files say: deploys on every push to the target, releases on tags, or can't tell")
    d.add_argument("--target", default="", metavar="BRANCH",
                   help="the branch to ask about (default: `delivery.target`, else the primary worktree's branch)")
    d.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    cwd = Path.cwd()
    top = _git(cwd, "rev-parse", "--show-toplevel")
    root = Path(top) if top else cwd
    target = a.target or resolve_target(root)
    r = detect(root, target, default_branch(root) or target)
    print(json.dumps(r, indent=2) if a.json else render(r))
    return 0
