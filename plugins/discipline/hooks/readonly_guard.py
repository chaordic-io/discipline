#!/usr/bin/env python3
"""PreToolUse hook: the review loop's reviewers and verifiers cannot write, and the build loop's builders
write only inside the task they build.

Acts mainly for the plugin's read-only agent (agent_type `discipline:review-reader`). For every subagent
(any agent_type) it also denies `discipline build approve`: approving a task that needs a person is a
person's act, never an agent's. The main session passes through untouched. It denies the file-editing tools outright, and Bash
commands that would change the repository: redirections into files, file-changing commands, git
commands that change the working tree, history or refs, package installs, formatters and linters in
fix mode, snapshot updates, and the review-loop commands that write its state.

For the builder (agent_type `discipline:builder`) it reads `.claude/build/task.json`, which the build
loop writes into the tree the builder works in (`discipline build prepare`, and `--resume` before a
repair): file edits are allowed inside the task's `owns` and under `docs/`, and denied elsewhere,
including `.agents/` and `.claude/`; commands that commit, move the branch or change the loop's state are
denied. Other shell commands, redirections included, are not checked for builders. Without that file
the builder is not restricted (it is being used by hand).

This is the first line of defence. The second: for reviewers, the workflow's `discipline review touched`
check after the read-only phases; for builders, `discipline tasks built --strict` (changes outside the
task's paths, docs/ and the branch work files, and review state for the task's own units, are refused)
and `discipline build integrate` (a worktree task is refused when the repository itself changed outside
the records and the other tasks' paths meanwhile). Shell writes into docs/ or a work file are left to
the review.
The hook must never break other sessions: on any error it allows the call.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

READ_ONLY_AGENTS = {"discipline:review-reader"}
EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}

WRITING_BASH = [
    (r"(^|[^<>&0-9])>{1,2}\s*(?!&|/dev/null\b|/dev/stderr\b|/dev/stdout\b)\S", "redirects output into a file"),
    (r"\btee\b", "writes files with tee"),
    (r"(^|[;&|(]\s*|\bsudo\s+|\bxargs\s+)(rm|rmdir|mv|cp|touch|mkdir|chmod|chown|ln|truncate|dd|install|patch|unzip|tar\s+-?x)\b",
     "changes files"),
    (r"\bsed\b[^|;&]*\s-i\b|\bsed\s+-i|\bperl\b[^|;&]*\s-[a-z]*i", "edits files in place"),
    (r"\bgit\s+(add|commit|checkout|switch|restore|reset|stash|clean|rm|mv|apply|am|cherry-pick|rebase|merge|pull|push|fetch|tag|branch\s+-[dDmM]|update-ref|gc|prune|worktree|submodule|config)\b",
     "changes the repository with git"),
    (r"\b(npm|pnpm|yarn|bun)\s+(i|install|add|remove|uninstall|update|upgrade|ci|link)\b|\bpip3?\s+install\b|\buv\s+(add|remove|sync|pip\s+install|lock)\b|\bgo\s+(get|mod\s+(tidy|download|vendor))\b|\bcargo\s+(add|remove|update|install)\b|\bbundle\s+(install|update)\b",
     "installs or changes packages"),
    (r"(--fix\b|--write\b|\s-w\b(?=.*\b(gofmt|goimports|prettier)\b)|\bgofmt\b[^|;&]*\s-w\b|\bruff\s+format\b|\bblack\b(?![^|;&]*--check)|\bprettier\b[^|;&]*--write)",
     "formats or fixes files"),
    (r"(\s-u\b|--update-?snapshots?\b|--updateSnapshot\b|--update-goldens?\b|\s-update\b|--snapshot-update\b)", "updates snapshots or golden files"),
    (r"\bdiscipline\s+(review\s+(plan|record|mark|baseline|answer|requeue)|lenses\s+(apply|new)|init|decisions\s+(new|confirm|index|migrate)|tasks\s+(new|start|built|set)|assumptions\s+(add|settle)|work(?!\s+--list))\b",
     "writes the review loop's state or the project's records"),
]


BUILDERS = {"discipline:builder"}
BUILDER_BASH = [
    (r"\bgit\s+(commit|push|reset|checkout|switch|stash|rebase|merge|cherry-pick|am|tag|branch\s+-[dDmM]|worktree|update-ref|clean)\b",
     "changes the repository's history, branch or worktrees"),
    (r"\bdiscipline\s+(tasks\s+(new|start|built|set)|review\s+(plan|record|mark|baseline|answer|requeue)|assumptions\s+(add|settle)|build\b|init\b)",
     "changes the build or review loop's state, which the workflow does"),
]
BUILD_ALLOWED = ("docs/",)
# An approval of a task that needs a person (`discipline build approve`) is only ever a person's: denied to
# every subagent, whatever its type, even where its command only mentions it (confirmed: review-loop#3,
# docs/assumptions/gate-speed.md#a84). The main session (no agent_type) is where a person runs it.
APPROVE = r"\bdiscipline\s+build\s+approve\b"


def task_file(start: Path) -> Path | None:
    """The nearest `.claude/build/task.json` at or above `start`."""
    for d in [start, *start.parents]:
        f = d / ".claude" / "build" / "task.json"
        if f.is_file():
            return f
    return None


def builder_reason(event: dict) -> str | None:
    tool = event.get("tool_name")
    if tool == "Bash":
        command = (event.get("tool_input") or {}).get("command") or ""
        for pattern, what in BUILDER_BASH:
            if re.search(pattern, command):
                return f"this command {what}"
        return None
    if tool not in EDIT_TOOLS:
        return None
    raw = (event.get("tool_input") or {}).get("file_path") or (event.get("tool_input") or {}).get("notebook_path")
    if not raw:
        return None
    cwd = Path(event.get("cwd") or ".")
    path = (cwd / raw).resolve() if not Path(raw).is_absolute() else Path(raw).resolve()
    found = task_file(path.parent) or task_file(cwd.resolve())
    if found is None:
        return None
    root = found.parents[2]
    task = json.loads(found.read_text())
    try:
        rel = path.relative_to(root.resolve()).as_posix()
    except ValueError:
        return f"{raw} is outside the repository the task is built in"
    owns = [o.rstrip("/") for o in task.get("owns") or []]
    if rel.startswith(BUILD_ALLOWED) or any(rel == o or rel.startswith(o + "/") or o in ("", ".") for o in owns):
        return None
    return f"{rel} is outside what task {task.get('id', '?')} owns ({', '.join(owns) or 'nothing'})"


def decide(event: dict) -> dict | None:
    """The hook output for an event, or None to allow."""
    if event.get("agent_type") and event.get("tool_name") == "Bash" \
            and re.search(APPROVE, (event.get("tool_input") or {}).get("command") or ""):
        return {"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": "an approval of a task that needs a person is a person's own, never an "
                                        "agent's (discipline build approve). Leave the task waiting and report it.",
        }}
    if event.get("agent_type") in BUILDERS:
        reason = builder_reason(event)
        if reason is None:
            return None
        return {"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": f"{reason} (discipline build loop). Stay inside the task; if it can't be "
                                        "done there, stop and report what else would have to change.",
        }}
    if event.get("agent_type") not in READ_ONLY_AGENTS:
        return None
    tool = event.get("tool_name")
    reason = None
    if tool in EDIT_TOOLS:
        reason = f"{tool} is not available to read-only reviewers"
    elif tool == "Bash":
        command = (event.get("tool_input") or {}).get("command") or ""
        for pattern, what in WRITING_BASH:
            if re.search(pattern, command):
                reason = f"this command {what}; read-only reviewers may only inspect"
                break
    if reason is None:
        return None
    return {"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": f"{reason} (discipline review loop). Report what you would change as a finding instead.",
    }}


def main() -> int:
    try:
        out = decide(json.load(sys.stdin))
    except Exception:  # noqa: BLE001  (never break a session because of this hook)
        return 0
    if out:
        print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
