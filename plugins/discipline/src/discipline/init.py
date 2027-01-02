"""Set a repository up with the working method: `discipline init [TARGET] [--dry-run] [--statusline]`.

Copies the bootstrap templates into TARGET (default: the current directory): AGENTS.md (the project's
rules, which every agent tool reads), a CLAUDE.md that imports it (`@AGENTS.md`) with what only Claude Code
needs, .agents/, the configs .discipline/project.yaml and .discipline/units.yaml, the review folder
.discipline/review/ and docs/. A repository set up before 0.9 (its configs or review records in the
review folder under .claude/, `paths`) keeps that layout: init writes there, the rules into CLAUDE.md,
and moves nothing. Existing files are never overwritten: they are listed as "kept", so you can merge by
hand; a kept CLAUDE.md that doesn't import AGENTS.md is named, with the line to add. It also enables the discipline plugin for everyone working in the repository, in
.claude/settings.json (adding keys, never changing ones that are there), adds the review loop's
per-run scratch files, `discipline report`'s default output and each person's own .agents/USER.local.md
to .gitignore, and the DAG runner's run state and run worktrees (.discipline/runs/, .discipline/worktrees/)
under a heading of their own, writes the pipeline files into .discipline/pipelines/ (`discipline pipelines
init`: the defaults filled from the project's settings, an existing file kept; they are committed), marks the append-only files for git's union merge in .gitattributes (so branches never
conflict on them), and stamps the version into a new .agents/profile.yaml (edited in place, its comments
kept). The configs (.agents/profile.yaml, .discipline/project.yaml and units.yaml) are YAML; one already
there, as .yaml or the older .json, is kept (never a second file for it), and an older .json one is left
as it is, neither stamped nor converted: `discipline config migrate` converts it. --statusline also installs the usage
status line into ~/.claude/ (see the usage guard in /discipline:bootstrap). At the end it lists every file that still has ADAPT markers or
<PROJECT> placeholders to fill in.

`--survey` copies nothing: it lists what the repository already has that the method also covers
(agent instructions, specs, decision records, a gate and CI, handover-like files), files that would
be kept, uncommitted changes, and the size of the code. /discipline:bootstrap runs it first and asks
what to do with each before anything is copied.

/discipline:bootstrap runs this as its first step, then walks through the questions.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import stat
import subprocess
from pathlib import Path

from . import __version__, config, paths, pipelines, plugin, yamlconf

# The two layouts init writes (docs/proposals/agents-md-and-discipline-home.md §3.2, §3.3; `paths`): NEW, the
# 0.9 one, in a new repository; OLD, the pre-0.9 one, in a repository already on it, so init never migrates
# as a side effect (configs-in-yaml#a12's rule).
NEW, OLD = "new", "old"

# Template path prefix → target path prefix, on the new layout. Names agent tools treat specially
# (AGENTS.md, CLAUDE.md) are stored under neutral names in the templates, so they don't act as
# instructions inside the plugin. The templates name the new places; on the old layout they are written
# with the old ones (`render`).
MAPPING: list[tuple[str, str]] = [
    ("AGENTS.template.md", paths.LOCATIONS["instructions"].new),
    ("CLAUDE.template.md", "CLAUDE.md"),
    ("agents-folder/", ".agents/"),
    ("discipline-folder/", ".discipline/"),
    ("docs/", "docs/"),
]
# On the old layout: the rules go into CLAUDE.md, followed by the Claude Code section of CLAUDE.template.md
# (`claude_md`), and the configs into the review folder, as before 0.9.
OLD_MAPPING: list[tuple[str, str]] = [
    ("AGENTS.template.md", paths.LOCATIONS["instructions"].old),
    ("agents-folder/", ".agents/"),
    ("discipline-folder/", paths.LOCATIONS["review"].old + "/"),
    ("docs/", "docs/"),
]
FOLDED = "CLAUDE.template.md"  # on the old layout, part of CLAUDE.md, not a file of its own
IMPORT = "@AGENTS.md"          # the line by which CLAUDE.md gives Claude Code the rules in AGENTS.md
HOME_FILES = {"home/statusline-usage.sh": ".claude/statusline-usage.sh"}
# The locations whose new place the templates name, rewritten to the old one on the old layout.
_RENAMED = ("project", "units", "review", "build")
_REVIEW, _BUILD = paths.LOCATIONS["review"].old, paths.LOCATIONS["build"].old  # the pre-0.9 lines below
MARKERS = ("ADAPT", "<PROJECT>")

# Per-run files of the review loop: the ledger, history, trees and runs log are committed (shared review state);
# these are scratch files of a single run and are never committed. Nor is `discipline report`'s default
# output, which is regenerated from the committed records, nor the gate cache (gate.jsonl: a pass on one
# machine says nothing about another's environment). The heading stays as it was in 0.6.0, so
# running init again in an upgraded repository adds only the new line, not a second heading.
# The lines for the old layout, as init wrote them before 0.9; the new layout's are the same lines on the new
# places (`gitignore`, `gitattributes`).
GITIGNORE = [
    "# discipline: per-run review-loop files (ledger, history and trees are committed); personal preferences",
    f"{_REVIEW}/run.json",
    f"{_REVIEW}/snapshot.index",
    f"{_REVIEW}/outcomes.tmp.json",
    f"{_REVIEW}/gate.jsonl",
    f"{_BUILD}/",
    ".agents/USER.local.md",
    ".claude/report.html",
]
# The DAG runner's run state (`.discipline/runs/<run>/`, runs.py) and run worktrees (`.discipline/worktrees/<run>/`,
# worktrees.py) are local to a machine; the pipeline files beside them (`.discipline/pipelines/`) are
# committed (docs/proposals/dag-runner.md §3.6, §3.7). A heading of its own, so the block above stays as
# it was and a second init adds only the missing lines.
GITIGNORE_RUNS = [
    "# discipline: the runner's run state and run worktrees (the pipeline files in .discipline/pipelines/ are committed)",
    ".discipline/runs/",
    ".discipline/worktrees/",
]
# Append-only files that branches add to: git's built-in union merge keeps both sides' lines, so
# merging two branches never conflicts on them. The decision index is regenerated after a merge.
GITATTRIBUTES = [
    "# discipline: append-only files, merged by keeping both sides",
    f"{_REVIEW}/ledger.jsonl merge=union",
    f"{_REVIEW}/history.jsonl merge=union",
    f"{_REVIEW}/trees.jsonl merge=union",
    f"{_REVIEW}/runs.jsonl merge=union",
    ".agents/HISTORY.md merge=union",
    "docs/DECISIONS.md merge=union",
]


def _relocate(line: str) -> str:
    """A pre-0.9 line with the review records and the build scratch at their new places."""
    for name in ("review", "build"):
        loc = paths.LOCATIONS[name]
        line = line.replace(loc.old + "/", loc.new + "/")
    return line


GITIGNORE_NEW = [_relocate(line) for line in GITIGNORE]
GITATTRIBUTES_NEW = [_relocate(line) for line in GITATTRIBUTES]


def gitignore(layout: str) -> list[str]:
    """The review loop's and the build loop's ignore lines for `layout` (the heading first)."""
    return GITIGNORE_NEW if layout == NEW else GITIGNORE


def gitattributes(layout: str) -> list[str]:
    """The union-merge lines for `layout` (the heading first)."""
    return GITATTRIBUTES_NEW if layout == NEW else GITATTRIBUTES


def layout(target: Path) -> str:
    """The layout init writes at `target`: OLD when its configs or its review records are read from their
    pre-0.9 place (`paths`: the review folder under `.claude/`), else NEW. The instruction file doesn't count: a CLAUDE.md alone may
    be a person's own, and gets an AGENTS.md beside it."""
    return OLD if any(paths.rel(name, target) == paths.LOCATIONS[name].old != paths.LOCATIONS[name].new
                      for name in ("project", "units", "review")) else NEW


def render(text: str, layout_: str) -> str:
    """A template's text for `layout_`: as it is on the new layout; on the old one, each new place it names
    (`.discipline/project.yaml`, `.discipline/review/`, ...) as the old one."""
    if layout_ == NEW:
        return text
    for name in _RENAMED:
        loc = paths.LOCATIONS[name]
        sep = "/" if loc.kind == paths.DIR else "."
        text = text.replace(loc.new + sep, loc.old + sep)
    return text


def claude_section(text: str) -> str:
    """The Claude Code section of CLAUDE.template.md for the old layout's CLAUDE.md: from its heading on,
    without the import line and the paragraph that says the rules are in AGENTS.md."""
    lines = text.split("## Claude Code\n", 1)[1].splitlines(keepends=True)
    first = next((n for n, line in enumerate(lines) if line.startswith("- ")), len(lines))
    return "## Claude Code\n" + "".join(lines[first:])


def imports_rules(path: Path) -> bool:
    """Whether the CLAUDE.md at `path` imports AGENTS.md (a line `@AGENTS.md`)."""
    try:
        return any(line.strip() == IMPORT for line in path.read_text(encoding="utf-8").splitlines())
    except (OSError, UnicodeDecodeError):
        return False


MARKETPLACE = "chaordic"
MARKETPLACE_SOURCE = {"source": {"source": "github", "repo": "chaordic-io/discipline"}}
PLUGIN_ID = f"discipline@{MARKETPLACE}"


# What an existing repository may already have that the method also covers: (kind, what bootstrap asks).
SURVEY_KINDS = {
    "instructions": "agent instructions: keep and add the method's rules as their own section, merge, or import them",
    "spec": "specs or requirements: link from docs/SPEC.md, or move into it",
    "decisions": "decision records: keep where they are (decisionsElsewhere), or migrate to docs/decisions/",
    "architecture": "architecture notes: link from docs/SPEC.md's architecture section",
    "handover": "status, roadmap or history notes: fold into .agents/STATUS.md and HISTORY.md, or link",
    "gate": "an existing gate or CI: add `discipline check` to it rather than a second gate",
    "agent-config": "existing Claude Code or agent configuration: kept; check it doesn't conflict",
}
_INSTRUCTIONS = ["CLAUDE.md", ".claude/CLAUDE.md", "CLAUDE.local.md", "AGENTS.md", "GEMINI.md", ".cursorrules",
                 ".cursor/rules", ".windsurfrules", ".clinerules", ".github/copilot-instructions.md", "CONVENTIONS.md"]
_GATE = ["Makefile", "justfile", "Justfile", "Taskfile.yml", "package.json", ".github/workflows", ".gitlab-ci.yml",
         ".circleci", "Jenkinsfile", "azure-pipelines.yml", "bitbucket-pipelines.yml", ".travis.yml", ".buildkite", ".pre-commit-config.yaml",
         "mise.toml", ".tool-versions"]
_HANDOVER = ["STATUS.md", "TODO.md", "ROADMAP.md", "HISTORY.md", "CHANGELOG.md", "NOTES.md", ".agents"]
_AGENT_CONFIG = [".claude/settings.json", ".claude/agents", ".claude/commands", ".claude/skills", ".claude/workflows", ".mcp.json"]
_DOC_DIRS = ["docs", "doc", "documentation", "adr", "adrs", "decisions", "architecture"]
_SPEC_NAME = re.compile(r"(spec|requirement|prd|product|functional)", re.I)
_ARCH_NAME = re.compile(r"architecture|design", re.I)
_DECISION_DIR = re.compile(r"^(adrs?|decisions?|decision-records?|architecture-decisions?)$", re.I)


def _git_lines(target: Path, *args: str) -> list[str] | None:
    r = subprocess.run(["git", *args], cwd=target, capture_output=True, text=True)
    return r.stdout.splitlines() if r.returncode == 0 else None


def survey(target: Path) -> dict:
    """What the repository already has: {"found": [(kind, path, note)], "dirty": [...], "files": n, "lines": n}."""
    found: list[tuple[str, str, str]] = []

    def add(kind: str, rel: str, note: str = "") -> None:
        if not any(p == rel for _, p, _ in found):
            found.append((kind, rel, note))

    for rel in _INSTRUCTIONS:
        if (target / rel).exists():
            add("instructions", rel)
    for rel in ("SPEC.md", "REQUIREMENTS.md", "PRD.md", "docs/SPEC.md"):
        if (target / rel).exists():
            add("spec", rel)
    for rel in ("ARCHITECTURE.md",):
        if (target / rel).exists():
            add("architecture", rel)
    for top in _DOC_DIRS:
        base = target / top
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*")):
            rel = path.relative_to(target).as_posix()
            if len(path.relative_to(target).parts) > 4 or "node_modules" in path.parts:
                continue
            if path.is_dir() and _DECISION_DIR.match(path.name):
                n = len(list(path.glob("*.md")))
                if rel == "docs/decisions":
                    from . import decisions  # noqa: PLC0415
                    odd = [p.name for p in path.glob("*.md") if p.name != "README.md" and not decisions.NAME.match(p.name)]
                    if odd:
                        add("decisions", rel, f"{len(odd)} files not named <YYYY-MM-DD>-<slug>.md: the gate would fail; "
                                              "rename them or move them to their own folder")
                else:
                    add("decisions", rel, f"{n} files")
            elif path.is_file() and path.suffix == ".md" and not any(_DECISION_DIR.match(part) for part in path.parts[:-1]):
                if _SPEC_NAME.search(path.stem):
                    add("spec", rel)
                elif _ARCH_NAME.search(path.stem):
                    add("architecture", rel)
        if _DECISION_DIR.match(top) and base.is_dir():
            add("decisions", top, f"{len(list(base.glob('*.md')))} files")
    if (target / "DECISIONS.md").exists():
        add("decisions", "DECISIONS.md")
    for rel in _HANDOVER:
        if (target / rel).exists():
            add("handover", rel)
    for rel in _GATE:
        if (target / rel).exists():
            add("gate", rel)
    for rel in _AGENT_CONFIG:
        if (target / rel).exists():
            add("agent-config", rel)
    tracked = _git_lines(target, "ls-files") or []
    dirty = _git_lines(target, "status", "--porcelain") or []
    lines = 0
    for rel in tracked:
        try:
            with open(target / rel, "rb") as fh:
                lines += sum(1 for _ in fh)
        except OSError:
            pass
    return {"found": found, "dirty": dirty, "files": len(tracked), "lines": lines}


def print_survey(target: Path) -> None:
    s = survey(target)
    print(f"Code: {s['files']} tracked files, about {s['lines']} lines.")
    if s["dirty"]:
        print(f"Uncommitted changes: {len(s['dirty'])} paths (commit or stash them first, so bootstrap's files "
              "don't mix with work in progress).")
    if not s["found"]:
        print("Nothing found that the method also covers: a fresh setup.")
        return
    print("\nFound (bootstrap asks what to do with each before copying anything):")
    for kind in SURVEY_KINDS:
        items = [(p, n) for k, p, n in s["found"] if k == kind]
        if items:
            print(f"  {kind}: {SURVEY_KINDS[kind]}")
            for p, n in items:
                print(f"    {p}" + (f"  ({n})" if n else ""))
    lay = layout(target)
    kept = [k for k in (kept_as(target, target_of(rel, lay)) for rel in template_files() if target_of(rel, lay)) if k]
    if kept:
        print("\nTemplates that would be kept, not copied (same name exists): " + ", ".join(kept))


def kept_as(target: Path, dst_rel: str) -> str | None:
    """What `install` keeps in place of the template going to `dst_rel`: a config that exists under either
    of its names (`config.of`; the YAML one, maybe, for a JSON template), else `dst_rel` when it exists;
    None when the template would be copied. The one rule for `install` and the survey."""
    name = config.of(dst_rel)
    if name:
        return config.rel(name, target) if config.exists(name, target) else None
    return dst_rel if (target / dst_rel).exists() else None


def templates() -> Path:
    return plugin.root() / "skills" / "bootstrap" / "templates"


def mapping(layout_: str = NEW) -> list[tuple[str, str]]:
    """The template prefixes and where they go on `layout_`."""
    return MAPPING if layout_ == NEW else OLD_MAPPING


def target_of(rel: str, layout_: str = NEW) -> str | None:
    """Where a template goes on `layout_`, relative to the target repository; None for home files and, on
    the old layout, for CLAUDE.template.md (its section is part of CLAUDE.md there)."""
    if rel in HOME_FILES or (layout_ == OLD and rel == FOLDED):
        return None
    for src, dst in mapping(layout_):
        if rel == src or (src.endswith("/") and rel.startswith(src)):
            return dst + rel[len(src):]
    raise ValueError(f"template without a destination: {rel}")


def template_files() -> list[str]:
    base = templates()
    return [p.relative_to(base).as_posix() for p in sorted(base.rglob("*"))
            if p.is_file() and "__pycache__" not in p.parts]


def template_text(rel: str, layout_: str) -> str:
    """The text template `rel` is written with on `layout_` (`render`); on the old layout, the rules go
    into CLAUDE.md with the Claude Code section after them."""
    base = templates()
    text = render((base / rel).read_text(encoding="utf-8"), layout_)
    if layout_ == OLD and rel == MAPPING[0][0]:
        text += "\n" + claude_section((base / FOLDED).read_text(encoding="utf-8"))
    return text


def _copy(src: Path, dst: Path, dry_run: bool, text: str | None = None) -> str:
    """`src` copied to `dst`, or `text` written there when given; "kept" when `dst` exists."""
    if dst.exists():
        return "kept"
    if not dry_run:
        dst.parent.mkdir(parents=True, exist_ok=True)
        if text is None:
            shutil.copy2(src, dst)
        else:
            dst.write_text(text, encoding="utf-8")
        if dst.suffix in {".py", ".sh"}:
            dst.chmod(dst.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return "new"


def needs_adapting(path: Path) -> bool:
    try:
        text = path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, FileNotFoundError):
        return False
    return any(m in text for m in MARKERS)


def enable_plugin(target: Path, dry_run: bool) -> list[str]:
    """Add the marketplace and enable the plugin in the project's .claude/settings.json. Returns what was
    added; existing keys (even a disabled plugin) are left as they are."""
    path = target / ".claude" / "settings.json"
    settings = json.loads(path.read_text()) if path.exists() else {}
    added = []
    markets = settings.setdefault("extraKnownMarketplaces", {})
    if MARKETPLACE not in markets:
        markets[MARKETPLACE] = MARKETPLACE_SOURCE
        added.append(f"extraKnownMarketplaces.{MARKETPLACE}")
    enabled = settings.setdefault("enabledPlugins", {})
    if PLUGIN_ID not in enabled:
        enabled[PLUGIN_ID] = True
        added.append(f"enabledPlugins.{PLUGIN_ID}")
    if added and not dry_run:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(settings, indent=2) + "\n")
    return added


def add_lines(path: Path, lines: list[str], dry_run: bool) -> list[str]:
    """Add the lines that are missing (the first is a comment heading the block). Returns those added."""
    text = path.read_text() if path.exists() else ""
    have = {line.strip() for line in text.splitlines()}
    missing = [line for line in lines[1:] if line not in have]
    if missing and not dry_run:
        block = ([lines[0]] if lines[0].splitlines()[0] not in have else []) + missing
        prefix = "" if not text or text.endswith("\n") else "\n"
        path.write_text(text + prefix + ("\n" if text else "") + "\n".join(block) + "\n")
    return missing


def ignore_run_files(target: Path, dry_run: bool, layout_: str = NEW) -> list[str]:
    path = target / ".gitignore"
    return add_lines(path, gitignore(layout_), dry_run) + add_lines(path, GITIGNORE_RUNS, dry_run)


def write_pipelines(target: Path, dry_run: bool) -> tuple[list[str], list[str]]:
    """What `discipline pipelines init` does, for init: each default pipeline written into
    `.discipline/pipelines/`, filled from the project settings (read after the templates are copied, so a
    new project.yaml counts); a file that exists is kept, never overwritten. Returns (written, kept), as
    paths relative to the target; in a dry run nothing is written."""
    written: list[str] = []
    kept: list[str] = []
    settings = pipelines.settings(target)
    for name in pipelines.NAMES:
        path = pipelines.project_file(name, target)
        rel = path.relative_to(target).as_posix()
        if path.exists():
            kept.append(rel)
            continue
        if not dry_run:
            path.parent.mkdir(parents=True, exist_ok=True)
            yamlconf.write_file(path, pipelines.default_text(name, settings))
        written.append(rel)
    return written, kept


def stamp_profile(target: Path) -> None:
    """Stamp the plugin's version into the new .agents/profile.yaml `install` just copied, in place: the
    `discipline:` value replaced, every other byte, the template's comments included, kept (added at the
    end when the file has none). An older .agents/profile.json is never stamped: init leaves it as it is."""
    path = target / config.names("profile")[0]
    yamlconf.set_in_file(path, ("discipline",), __version__, config.names("profile")[0])


def install(target: Path, dry_run: bool = False, statusline: bool = False, home: Path | None = None,
            layout_: str | None = None) -> dict[str, list[str]]:
    """Set `target` up on `layout_` (default: `layout(target)`, the one it is on). The lists: the files
    copied ("new"), kept ("kept"; "old" those in the older JSON format), still to adapt ("adapt"), a kept
    CLAUDE.md that doesn't import AGENTS.md ("no-import"), the settings keys, ignore and attributes lines
    added, and the pipeline files written or kept."""
    lay = layout_ or layout(target)
    result: dict[str, list[str]] = {"new": [], "kept": [], "old": [], "adapt": [], "no-import": [], "settings": [],
                                    "gitignore": [], "gitattributes": [], "pipelines": [], "pipelines-kept": []}
    base = templates()
    for rel in template_files():
        dst_rel = target_of(rel, lay)
        if dst_rel is None:
            continue
        kept = kept_as(target, dst_rel)  # a config there as YAML is kept too: never a second file
        if kept:
            result["kept"].append(kept)
            if kept != dst_rel and config.of(kept) and kept.endswith(".json"):
                result["old"].append(kept)  # the older JSON format: `discipline config migrate` converts it
            continue
        text = template_text(rel, lay) if lay == OLD and rel.endswith((".md", ".yaml")) else None
        outcome = _copy(base / rel, target / dst_rel, dry_run, text)
        result[outcome].append(dst_rel)
    if lay == NEW and "CLAUDE.md" in result["kept"] and not imports_rules(target / "CLAUDE.md"):
        result["no-import"].append("CLAUDE.md")
    if not dry_run:
        (target / (paths.LOCATIONS["review"].new if lay == NEW else _REVIEW)).mkdir(parents=True, exist_ok=True)
        if config.names("profile")[0] in result["new"]:
            stamp_profile(target)
    result["settings"] = enable_plugin(target, dry_run)
    result["pipelines"], result["pipelines-kept"] = write_pipelines(target, dry_run)
    result["gitignore"] = ignore_run_files(target, dry_run, lay)
    result["gitattributes"] = add_lines(target / ".gitattributes", gitattributes(lay), dry_run)
    if statusline:
        home = home or Path(os.path.expanduser("~"))
        for rel, dst_rel in HOME_FILES.items():
            outcome = _copy(base / rel, home / dst_rel, dry_run)
            result[outcome].append(f"~/{dst_rel}")
    for dst_rel in result["new"] + result["kept"]:
        if dst_rel.startswith("~"):
            continue
        kept_config = bool(config.of(dst_rel)) and (target / dst_rel).is_file()
        source = target / dst_rel if not dry_run or kept_config else base / source_of(dst_rel, lay)
        if needs_adapting(source):
            result["adapt"].append(dst_rel)
    return result


def source_of(dst_rel: str, layout_: str = NEW) -> str:
    """The template `dst_rel` is written from on `layout_` (the rules' template, for the old CLAUDE.md)."""
    for src, dst in mapping(layout_):
        if dst_rel == dst or (dst.endswith("/") and dst_rel.startswith(dst)):
            return src + dst_rel[len(dst):]
    raise ValueError(dst_rel)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="discipline init", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("target", nargs="?", default=".")
    p.add_argument("--dry-run", action="store_true", help="show what would be copied, copy nothing")
    p.add_argument("--statusline", action="store_true", help="also install ~/.claude/statusline-usage.sh")
    p.add_argument("--survey", action="store_true", help="list what the repository already has; copy nothing")
    a = p.parse_args(argv)
    target = Path(a.target).resolve()
    if not target.is_dir():
        print(f"not a directory: {target}")
        return 2
    if a.survey:
        print_survey(target)
        return 0
    lay = layout(target)
    result = install(target, dry_run=a.dry_run, statusline=a.statusline, layout_=lay)
    verb = "would copy" if a.dry_run else "copied"
    if lay == OLD:
        print(f"The pre-0.9 layout (configs and review records in {paths.shown('review', _REVIEW)}, the rules in CLAUDE.md): "
              "init writes there and moves nothing.")
    for f in result["new"]:
        print(f"{verb}: {f}")
    for f in result["kept"]:
        if f in result["old"]:
            print(f"kept (the older JSON format; `discipline config migrate` converts it): {f}")
        else:
            print(f"kept (exists, merge by hand): {f}")
    for f in result["no-import"]:
        print(f"{f} doesn't import the rules: add a line `{IMPORT}` to it, so Claude Code reads AGENTS.md")
    for f in result["pipelines"]:
        print(f"{'would write' if a.dry_run else 'wrote'}: {f} (the default pipeline, from the project's settings; commit it)")
    for f in result["pipelines-kept"]:
        print(f"kept (exists; `discipline pipelines diff --default {Path(f).stem}` shows how it differs): {f}")
    for key in result["settings"]:
        print(f"{'would add' if a.dry_run else 'added'} to .claude/settings.json: {key}")
    for line in result["gitignore"]:
        print(f"{'would add' if a.dry_run else 'added'} to .gitignore: {line}")
    for line in result["gitattributes"]:
        print(f"{'would add' if a.dry_run else 'added'} to .gitattributes: {line}")
    if result["adapt"]:
        print("\nStill to adapt (ADAPT markers or <PROJECT> placeholders):")
        for f in result["adapt"]:
            print(f"  {f}")
    print("\nNext: the questions in /discipline:bootstrap.")
    return 0
