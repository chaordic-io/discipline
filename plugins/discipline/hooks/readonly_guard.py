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
denied (`discipline review cover`, which adds a new file's path to a unit, is not: §3.5 of
docs/proposals/tasks-cover-their-files.md). Other shell commands, redirections included, are not checked
for builders. Without that file
the builder is not restricted (it is being used by hand). A task file with `slice` (`discipline build
prepare --slice`) confines a slicing agent, which writes an accepted proposal's tasks: file edits only
inside its `owns` (the proposal's task folder and its file, not the rest of docs/), and of the commands
that change the records or the loop's state only `discipline tasks new` and `discipline proposals
return`, for that proposal; `discipline build integrate --slice` then refuses changes anywhere else.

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
import shlex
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
    (r"\bdiscipline\s+(review\s+(plan|record|mark|baseline|answer|requeue|cover(?![^|;&\n#`$]*--dry-run))|lenses\s+(apply|new)|init|decisions\s+(new|confirm|index|migrate)|tasks\s+(new|start|built|set)|assumptions\s+(add|settle)|config\s+migrate(?![^|;&\n#`$]*--dry-run)|migrate\b(?![^|;&\n#`$]*--(dry-run|help)\b)|pipelines\s+init\b|run\s+(build|review|stop|resume|deliver|doctor)\b|work(?!\s+--list))\b",
     "writes the review loop's state or the project's records"),
]


BUILDERS = {"discipline:builder"}
# `discipline run build|review|stop|resume|deliver|doctor` is refused to every guarded role (the reader, a
# builder, a slicer): it makes worktrees and branches, starts agents, signals processes, merges and pushes,
# all of which the guard refuses through raw git (review finding cli#1, run 1798700190675). `doctor` too:
# it makes a throwaway worktree. `discipline run --help` stays allowed.
# `discipline review cover` is left out of the builder's review commands on purpose: a builder or repairer
# runs it when `tasks built` can't choose a unit for a file the task added and names the command
# (docs/proposals/tasks-cover-their-files.md §3.5); `tasks built --strict` then accepts the units change only
# when it adds paths covering files the task added. Its edit tools stay confined to `owns` (the units files
# included); a slicer may not run it (SLICER_BASH).
BUILDER_BASH = [
    (r"\bgit\s+(commit|push|reset|checkout|switch|stash|rebase|merge|cherry-pick|am|tag|branch\s+-[dDmM]|worktree|update-ref|clean)\b",
     "changes the repository's history, branch or worktrees"),
    (r"\bdiscipline\s+(tasks\s+(new|start|built|set)|review\s+(plan|record|mark|baseline|answer|requeue)|assumptions\s+(add|settle)|config\s+migrate(?![^|;&\n#`$]*--dry-run)|migrate\b(?![^|;&\n#`$]*--(dry-run|help)\b)|pipelines\s+init\b|run\s+(build|review|stop|resume|deliver|doctor)\b|build\b|init\b)",
     "changes the build or review loop's state, which the workflow does"),
]
BUILD_ALLOWED = ("docs/",)
# A slicing agent (the build loop writing an accepted proposal's tasks: `discipline build prepare --slice`,
# the task file's `slice`) edits only its `owns`, the proposal's task folder and its file, not the rest of
# docs/; it runs `discipline tasks new` and `discipline proposals return` for that proposal, and nothing
# else that changes the records, the loop's state or the history.
SLICER_BASH = [
    BUILDER_BASH[0],
    (r"\bdiscipline\s+(tasks\s+(start|built|set)|review\s+(plan|record|mark|baseline|answer|requeue|cover(?![^|;&\n#`$]*--dry-run))"
     r"|assumptions\s+(add|settle)"
     r"|decisions\s+(new|confirm|index|migrate)|proposals\s+accept|lenses\s+(apply|new)|config\s+migrate(?![^|;&\n#`$]*--dry-run)|migrate\b(?![^|;&\n#`$]*--(dry-run|help)\b)|pipelines\s+init\b|run\s+(build|review|stop|resume|deliver|doctor)\b|build\b|init\b|work(?!\s+--list))",
     "changes the build or review loop's state or records outside the proposal's tasks, which the workflow does"),
]
# The commands a slicing agent may run that write records, and must write them for its own proposal only.
SLICE_COMMANDS = {("tasks", "new"), ("proposals", "return")}
SLICE_MENTION = re.compile(r"\bdiscipline\b.*\b(tasks\s+new|proposals\s+return)\b", re.S)
# One invocation each, as the raw text spells it: more of these than tokenised invocations means one is
# run in a way that can't be read (inside `bash -c` or `eval`), even beside a readable one.
SLICE_INVOCATION = re.compile(r"\bdiscipline\b\S*\s+(?:tasks\s+new|proposals\s+return)\b")
SHELL_SEPARATORS = {";", "&", "&&", "|", "||", "|&", "(", ")", ";;"}
# The flags of `proposals return` that take a value (argparse also accepts any unambiguous prefix of them).
RETURN_VALUE_FLAGS = ("--reason", "--question", "--check")


def proposal_stem(value: str) -> str:
    """`invoicing`, `invoicing.md` or `docs/proposals/invoicing.md` -> `invoicing`."""
    base = value.rstrip("/").rsplit("/", 1)[-1]
    return base[:-3] if base.endswith(".md") else base


def _flag_of(token: str, flags: tuple[str, ...]) -> str | None:
    """The flag `token` spells, as argparse reads it: in full or by a prefix of at least `--x`, `=value`
    aside. None when it spells none of `flags`."""
    head = token.split("=", 1)[0]
    if len(head) < 3 or not head.startswith("--"):
        return None
    found = [f for f in flags if f.startswith(head)]
    return found[0] if found else None


def _words(command: str) -> list[str] | None:
    """A shell command's words, as the shell splits them (quotes removed, separators as words of their own).
    None when it doesn't tokenise (an unclosed quote). `#` is read as a word, not a comment, so that a
    comment can't hide the lines after it from the scan (a commented invocation is read, and refused, as if
    run)."""
    text = command.replace("\\\n", " ").replace("\n", " ; ")
    try:
        lexer = shlex.shlex(text, posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        lexer.commenters = ""
        return list(lexer)
    except ValueError:
        return None


def _is_discipline(word: str) -> bool:
    return word == "discipline" or word.endswith("/discipline")


def _hides_invocation(word: str, depth: int = 0) -> bool:
    """Whether one shell word spells a slice invocation: the argument of `bash -c`, `eval` or the like, which
    runs it in a way that can't be read, or text that mentions it (refused too, the restrictive choice).
    Read as the shell reads it once more, so quotes inside the word can't hide it (review delta1#1)."""
    if SLICE_MENTION.search(word):
        return True
    if depth >= 4 or not any(c.isspace() for c in word):
        return False
    inner = _words(word)
    if inner is None:
        return "discipline" in word
    for i in range(len(inner) - 2):
        if _is_discipline(inner[i]) and (inner[i + 1], inner[i + 2]) in SLICE_COMMANDS:
            return True
    return any(_hides_invocation(w, depth + 1) for w in inner)


def _slice_invocations(command: str) -> tuple[list[tuple[str, list[str]]], bool] | None:
    """Every `discipline tasks new` and `discipline proposals return` in a shell command, with the words
    after it up to the next command separator: [("tasks new" or "proposals return", args)], and whether any
    single word spells one (run through a wrapper such as `bash -c` or `eval`, or quoted as text). None when
    the command doesn't tokenise (an unclosed quote)."""
    words = _words(command)
    if words is None:
        return None
    found = []
    for i in range(len(words) - 2):
        if _is_discipline(words[i]) and (words[i + 1], words[i + 2]) in SLICE_COMMANDS:
            args = []
            for w in words[i + 3:]:
                if w in SHELL_SEPARATORS:
                    break
                args.append(w)
            found.append((f"{words[i + 1]} {words[i + 2]}", args))
    return found, any(_hides_invocation(w) for w in words)


def _named_proposals(which: str, args: list[str]) -> list[str]:
    """The proposals an invocation writes for, every spelling argparse accepts: each value of `--proposal`
    (or a prefix of it, `=` or the next word) for `tasks new`; each positional for `proposals return`."""
    named: list[str] = []
    i = 0
    rest = False
    while i < len(args):
        word = args[i]
        i += 1
        if which == "tasks new":
            if _flag_of(word, ("--proposal",)):
                if "=" in word:
                    named.append(word.split("=", 1)[1])
                elif i < len(args):
                    named.append(args[i])
                    i += 1
                else:
                    named.append("")
            continue
        if rest or not word.startswith("-") or word == "-":
            named.append(word)
        elif word == "--":
            rest = True
        elif "=" not in word and _flag_of(word, RETURN_VALUE_FLAGS):
            i += 1  # the flag's value
    return named


def slicer_command_reason(command: str, name: str) -> str | None:
    for pattern, what in SLICER_BASH:
        if re.search(pattern, command):
            return f"this command {what}"
    read = _slice_invocations(command)
    if read is None:
        return ("this command can't be read to tell which proposal it writes for, and this slicing is of "
                f"{name} only" if SLICE_MENTION.search(command) else None)
    found, wrapped = read
    if wrapped or (not found and SLICE_MENTION.search(command)) or len(SLICE_INVOCATION.findall(command)) > len(found):
        # run through a wrapper (`bash -c`, `eval`), alone or beside a readable invocation: not readable. The
        # wrapper is found from the words (review delta1#1); the count of raw spellings is a second check
        return f"this command runs discipline in a way that can't be read to tell which proposal it writes for; this slicing is of {name} only"
    for which, args in found:
        for value in _named_proposals(which, args):
            if proposal_stem(value) != name:
                return f"this command writes for proposal {proposal_stem(value) or '(none)'}, and this slicing is of {name} only"
    return None
# An approval of a task that needs a person (`discipline build approve`) is only ever a person's: denied to
# every subagent, whatever its type, even where its command only mentions it (confirmed: review-loop#3,
# docs/assumptions/gate-speed.md#a84). The main session (no agent_type) is where a person runs it.
APPROVE = r"\bdiscipline\s+build\s+approve\b"

# The configs that have two names, `<base>.yaml` and the older `<base>.json`: discipline/config.py `CONFIGS`
# (a test keeps the two equal; the hook imports nothing of the CLI, to stay fast). A task that owns one name
# owns the other, as `discipline tasks built` judges it (`tasks.owned`).
CONFIG_BASES = (".agents/profile", ".claude/review/project", ".claude/review/units")


def config_alike(rel: str) -> tuple[str, ...]:
    """`rel` and, for a config file, its other name."""
    for base in CONFIG_BASES:
        if rel in (f"{base}.yaml", f"{base}.json"):
            return f"{base}.yaml", f"{base}.json"
    return (rel,)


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
        cwd = event.get("cwd")
        found = task_file(Path(cwd).resolve()) if cwd else None
        try:  # an unreadable task file leaves the builder's rules, which hold without one too
            data = json.loads(found.read_text()) if found else None
        except (OSError, ValueError):
            data = None
        name = data.get("slice") if isinstance(data, dict) else None
        if isinstance(name, str) and name:
            return slicer_command_reason(command, name)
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
    if task.get("slice"):
        # A slicing: its two paths only, never "" or "." (nothing outside the proposal's records).
        if any(o not in ("", ".") and (rel == o or rel.startswith(o + "/")) for o in owns):
            return None
        return f"{rel} is outside what the slicing of {task.get('slice')} may change ({', '.join(owns) or 'nothing'})"
    if rel.startswith(BUILD_ALLOWED) or any(p == o or p.startswith(o + "/") or o in ("", ".")
                                            for o in owns for p in config_alike(rel)):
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
