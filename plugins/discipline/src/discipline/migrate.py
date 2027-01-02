"""`discipline migrate [--dry-run]`: a repository set up before 0.9 moved to the 0.9 layout
(docs/proposals/agents-md-and-discipline-home.md §3.4; docs/SPEC.md §5 "`discipline migrate`").

In order, a line for each thing done (or, with `--dry-run`, that would be done; nothing is written then):
1. **Refuses** (exit 2) while a run is live (another run's claim, a DAG run whose process runs, a review
   run in progress) or while the files it would move or edit have uncommitted changes, so a person's work
   in progress is never moved under them.
2. `discipline config migrate`: the older JSON configs to YAML (`config.migrate`).
3. `git mv` of each location whose new place is free (`paths.LOCATIONS`): the project and units configs to
   `.discipline/`, the review records to `.discipline/review/`; files git doesn't track there (the per-run
   scratch) and the build scratch (its old folder, to `.discipline/build/`) are moved as they are. A new
   place already taken is left for a person.
4. The instruction file: with no `AGENTS.md`, `CLAUDE.md` moved to `AGENTS.md` with `git mv` (its text and
   history kept) and a new `CLAUDE.md` written from the plugin's template, importing it (`@AGENTS.md`).
   With an `AGENTS.md` and a `CLAUDE.md` that doesn't import it, neither is touched: the merge to do by
   hand is printed.
5. `.gitignore` and `.gitattributes`: the lines `discipline init` wrote for the old places (recognised by
   their text) get the new places; any other line naming an old place is listed, not changed.
6. The units' globs that start with an old place (`globalExclude`, a unit's `include`, `exclude` and
   `context`) rewritten in place with `yamlconf.set`'s checked edits; a glob naming an old place
   elsewhere in it is listed.
7. The result read back (every location in its new place, none in both, the configs load), what it
   changed staged, and the commit to make printed. It commits nothing.

Exit 0 when the repository is on the 0.9 layout (with `--dry-run`: would be), 1 when something was left for
a person, 2 for a refusal. A second run finds nothing to do.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from . import config, init, paths, worktrees, yamlconf

COMMIT_MESSAGE = "Move discipline's files to the 0.9 layout (discipline migrate)"
_CONFIGS = ("project", "units")             # the configs that move (the profile's place doesn't change)
_GLOB_LOCATIONS = ("project", "units", "review", "build")  # configs first: their old paths are inside review's


def _env() -> dict:
    """The environment git runs in: without the variables that would point it at another repository."""
    return {k: v for k, v in os.environ.items() if k not in worktrees.GIT_LEAKS}


def _git(root: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    r = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, env=_env())
    if check and r.returncode != 0:
        raise MigrateError(f"`git {' '.join(args)}` failed: {(r.stderr or r.stdout).strip()}")
    return r


class MigrateError(Exception):
    """A step that couldn't be done (a git command that failed); the migration stops there."""


def _tracked(root: Path) -> set[str]:
    out = _git(root, "ls-files", "-z").stdout
    return {p for p in out.split("\0") if p}


# --- 1. refusals ----------------------------------------------------------------------------------------

def live_runs(root: Path) -> list[str]:
    """What is live in the repository at `root`, a line each: another run's claims, a DAG run whose process
    runs, a review run in progress. The run this command works for (`DISCIPLINE_RUN`) doesn't count."""
    me = os.environ.get(worktrees.RUN_ENV, "")
    out: list[str] = []
    held: dict[str, list[str]] = {}
    for row in worktrees.claims(root):
        if row.get("run") != me:
            held.setdefault(str(row.get("run")), []).append(f"{row.get('kind')} {row.get('key')}")
    for run, keys in held.items():
        tasks = [k for k in keys if k.startswith("task ")]
        out.append(f"run {run} holds {len(keys)} claim{'s' if len(keys) != 1 else ''}"
                   + (f" ({', '.join(tasks)})" if tasks else ""))
    from . import run as runmod, runs  # noqa: PLC0415  (only this check needs the runner)
    try:
        every = runs.list_runs(root)
    except (runs.RunError, OSError):
        every = []
    for r in every:
        if r["id"] != me and r["id"] not in held and runmod.running(r["run"]) and not _done(r["last"]):
            out.append(f"run {r['id']} is running")
    from . import review  # noqa: PLC0415  (review imports config, which needs nothing of this module)
    scratch = paths.get("review", root) / "run.json"
    try:
        saved = json.loads(scratch.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        saved = None
    if review.plans_in_progress(saved):
        out.append(f"a review run is in progress ({scratch.relative_to(root).as_posix()})")
    return out


def _done(last: dict | None) -> bool:
    return isinstance(last, dict) and last.get("event") == "run-stopped" and last.get("done") is True


def uncommitted(root: Path, rels: list[str]) -> list[str]:
    """The files under `rels` (repository-relative) with changes git hasn't committed: modified, staged,
    deleted, or new and not ignored."""
    if not rels:
        return []
    out = _git(root, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--", *rels).stdout
    entries, skip = [], False
    for item in out.split("\0"):
        if skip:
            skip = False
            continue
        if not item:
            continue
        entries.append(item[3:])
        skip = item[0] in "RC"  # a rename's or copy's source follows as its own entry
    return sorted(set(entries))


# --- the plan -------------------------------------------------------------------------------------------

@dataclass
class Plan:
    """What a run would do: the moves (src, dst, how: "git mv" or "moved"), the folders emptied by them, the
    instruction file's step, the ignore and attribute lines and the globs to rewrite, and what is left for
    a person."""
    moves: list[tuple[str, str, str]] = field(default_factory=list)
    emptied: list[str] = field(default_factory=list)
    instructions: str = ""          # "move", "merge" or ""
    lines: dict[str, list[tuple[int, str, str | None]]] = field(default_factory=dict)  # file: (index, old, new|None=drop)
    globs: list[tuple[tuple, list, list]] = field(default_factory=list)  # (key path, old list, new list)
    left: list[str] = field(default_factory=list)
    units_file: str = ""            # the units config the globs are in, as it is now

    def touched(self) -> list[str]:
        """The files and folders it moves or edits, as they are now (what must have no uncommitted changes)."""
        out = [src for src, _dst, _how in self.moves]
        if self.instructions == "move":
            out.append(paths.LOCATIONS["instructions"].old)
        out += list(self.lines)
        if self.globs:
            out.append(self.units_file)
        return sorted(set(out))


def _free(root: Path, rel: str, kind: str) -> bool:
    """Whether the new place `rel` is free: nothing there, or an empty folder."""
    target = root / rel
    if kind == paths.DIR:
        return not target.exists() or (target.is_dir() and not any(target.iterdir()))
    return not paths.exists_at(rel, kind, root)


def _config_files(root: Path, place: str) -> list[str]:
    return [place + ext for ext in paths.CONFIG_EXTENSIONS if (root / (place + ext)).is_file()]


def _plan_moves(root: Path, plan: Plan, tracked: set[str]) -> None:
    def how(rel: str) -> str:
        return "git mv" if rel in tracked else "moved"

    nested: set[str] = set()
    for name in _CONFIGS:
        loc = paths.LOCATIONS[name]
        files = _config_files(root, loc.old)
        nested.update(loc.old + ext for ext in paths.CONFIG_EXTENSIONS)
        if not files:
            continue
        if not _free(root, loc.new, loc.kind):
            plan.left.append(f"{name}: `{paths.shown(name, loc.new)}` is already here beside "
                             f"`{paths.shown(name, loc.old)}`: keep one by hand (the new one is read)")
            continue
        plan.moves += [(f, loc.new + f[len(loc.old):], how(f)) for f in files]
    for name in ("review", "build"):
        loc = paths.LOCATIONS[name]
        folder = root / loc.old
        if not folder.is_dir():
            continue
        files = sorted(p.relative_to(root).as_posix() for p in folder.rglob("*")
                       if p.is_file() and p.relative_to(root).as_posix() not in nested)
        if not files:
            plan.emptied.append(loc.old)
            continue
        if not _free(root, loc.new, loc.kind):
            plan.left.append(f"{name}: `{loc.new}/` is already here beside `{loc.old}/`: move what is left "
                             f"in `{loc.old}/` by hand" + (" (it is scratch: deleting it is safe)" if name == "build" else ""))
            continue
        plan.moves += [(f, loc.new + f[len(loc.old):], how(f)) for f in files]
        plan.emptied.append(loc.old)


def _plan_instructions(root: Path, plan: Plan) -> None:
    loc = paths.LOCATIONS["instructions"]
    new, old = root / loc.new, root / loc.old
    if not old.is_file():
        return
    if not new.exists():
        plan.instructions = "move"
    elif not init.imports_rules(old):
        plan.instructions = "merge"
        plan.left.append(f"`{loc.new}` and `{loc.old}` are both here, and `{loc.old}` doesn't import `{loc.new}`: "
                         f"neither was touched. Merge by hand: move the rules in `{loc.old}` that `{loc.new}` "
                         f"lacks into `{loc.new}`, then make `{loc.old}` a line `{init.IMPORT}` followed by what "
                         f"only Claude Code needs (the plugin's template: `{_claude_template().as_posix()}`)")


def _claude_template() -> Path:
    return init.templates() / init.FOLDED


def _line_moves(lines_old: list[str], lines_new: list[str]) -> dict[str, str]:
    return {o: n for o, n in zip(lines_old, lines_new) if o != n}


_OLD_PLACES = tuple(paths.LOCATIONS[n].old for n in ("review", "build"))
# An old place as a whole path component: the place itself, not a longer name that starts with it
# (a `reviewers` folder beside it, a `review-notes.md` file): followed by `/`, a glob character or the end.
_OLD_PLACE = re.compile(r"(?<![\w.-])(?:" + "|".join(re.escape(p) for p in _OLD_PLACES) + r")(?=[/*?\[{]|$|\s)")


def names_old_place(text: str) -> bool:
    """Whether `text` (a glob, or an ignore or attributes line) names an old place (`_OLD_PLACES`) as a
    path component, wherever it appears."""
    return _OLD_PLACE.search(text) is not None


def _plan_lines(root: Path, plan: Plan) -> None:
    for rel, moves in ((".gitignore", _line_moves(init.GITIGNORE, init.GITIGNORE_NEW)),
                       (".gitattributes", _line_moves(init.GITATTRIBUTES, init.GITATTRIBUTES_NEW))):
        file = root / rel
        if not file.is_file():
            continue
        lines = yamlconf.read_file(file).splitlines()
        present = {line.strip() for line in lines}
        edits: list[tuple[int, str, str | None]] = []
        for n, line in enumerate(lines):
            body = line.strip()
            if body in moves:
                edits.append((n, body, None if moves[body] in present else moves[body]))
            elif names_old_place(body) and not body.startswith("#"):
                plan.left.append(f"{rel}:{n + 1}: `{body}` names an old place and isn't a line `discipline init` "
                                 "wrote: left as it is, change it by hand")
        if edits:
            plan.lines[rel] = edits


def moved_glob(glob: str) -> str | None:
    """`glob` with the old place it starts with replaced by the new one (a config's path before the review
    folder's, which holds it), None when it starts with none."""
    for name in _GLOB_LOCATIONS:
        loc = paths.LOCATIONS[name]
        if loc.kind == paths.CONFIG and glob.startswith(loc.old + "."):
            return loc.new + glob[len(loc.old):]
        if loc.kind == paths.DIR and (glob == loc.old or glob.startswith(loc.old + "/")):
            return loc.new + glob[len(loc.old):]
    return None


def _glob_lists(units) -> list[tuple[tuple, list]]:
    """Every list of globs in the units config `units`, with its key path."""
    out: list[tuple[tuple, list]] = []
    if not isinstance(units, dict):
        return out
    if isinstance(units.get("globalExclude"), list):
        out.append((("globalExclude",), units["globalExclude"]))
    for i, unit in enumerate(units.get("units") or []):
        if not isinstance(unit, dict):
            continue
        for key in ("include", "exclude"):
            if isinstance(unit.get(key), list):
                out.append((("units", i, key), unit[key]))
        if isinstance(unit.get("context"), dict):
            out += [(("units", i, "context", lens), v) for lens, v in unit["context"].items() if isinstance(v, list)]
    return out


def _plan_globs(root: Path, plan: Plan) -> None:
    try:
        units = config.load("units", root, default=None, validate=False)
    except config.ConfigError as e:
        plan.left.append(f"the units' globs: {e}; nothing rewritten")
        return
    where = plan.units_file = config.rel("units", root)
    for key_path, globs in _glob_lists(units):
        new = []
        for g in globs:
            moved = moved_glob(g) if isinstance(g, str) else None
            if moved is None and isinstance(g, str) and names_old_place(g):
                plan.left.append(f"{where}: `{'.'.join(map(str, key_path))}` has `{g}`, which names an old place "
                                 "inside it: left as it is, change it by hand")
            new.append(moved or g)
        if new != globs:
            plan.globs.append((key_path, list(globs), new))


def _plan(root: Path) -> Plan:
    plan = Plan()
    _plan_moves(root, plan, _tracked(root))
    _plan_instructions(root, plan)
    _plan_lines(root, plan)
    _plan_globs(root, plan)
    return plan


# --- the steps ------------------------------------------------------------------------------------------

def _move(root: Path, src: str, dst: str, how: str) -> None:
    (root / dst).parent.mkdir(parents=True, exist_ok=True)
    if how == "git mv":
        _git(root, "mv", "--", src, dst)
    else:
        (root / src).rename(root / dst)


def _remove_emptied(root: Path, folders: list[str]) -> None:
    """The old folders the moves emptied, removed with any empty folders inside (never one with a file)."""
    for rel in folders:
        folder = root / rel
        if not folder.is_dir():
            continue
        for sub in sorted((p for p in folder.rglob("*") if p.is_dir()), key=lambda p: len(p.parts), reverse=True):
            if not any(sub.iterdir()):
                sub.rmdir()
        if not any(folder.iterdir()):
            folder.rmdir()


def _rewrite_lines(root: Path, rel: str, edits: list[tuple[int, str, str | None]]) -> None:
    file = root / rel
    lines = yamlconf.read_file(file).splitlines(keepends=True)
    for n, old, new in sorted(edits, reverse=True):
        if new is None:
            del lines[n]
        else:
            end = lines[n][len(lines[n].rstrip("\r\n")):]
            lines[n] = lines[n].replace(old, new, 1) if old in lines[n] else new + end
    yamlconf.write_file(file, "".join(lines))


def _rewrite_globs(root: Path, globs: list[tuple[tuple, list, list]], dry_run: bool, show,
                   converts: bool = False) -> list[str]:
    """The globs rewritten in the units file (in memory only with `dry_run`); the lines left for a person.
    `converts`: with `dry_run`, the units file is JSON that `config migrate` would convert first."""
    rel = config.rel("units", root)
    file = root / rel
    if not globs:
        return []
    if dry_run and converts and rel.endswith(".json"):
        for key_path, old, new in globs:
            changed = ", ".join(f"`{o}` → `{n}`" for o, n in zip(old, new) if o != n)
            show(f"would rewrite the units' `{'.'.join(map(str, key_path))}` (once YAML): {changed}")
        return []
    if not rel.endswith(".yaml"):
        return [f"{rel}: its globs naming old places are in the older JSON format, which `discipline config "
                "migrate` didn't convert: rewrite them by hand (" +
                ", ".join(f"`{'.'.join(map(str, k))}`" for k, _o, _n in globs) + ")"]
    text = yamlconf.read_file(file)
    left = []
    for key_path, old, new in globs:
        shown = ".".join(map(str, key_path))
        try:
            text = yamlconf.set(text, key_path, new, rel)
        except yamlconf.YamlError as e:
            left.append(f"{rel}: `{shown}` not rewritten: {e}")
            continue
        changed = ", ".join(f"`{o}` → `{n}`" for o, n in zip(old, new) if o != n)
        show(f"{'would rewrite' if dry_run else 'rewrote'} {rel} `{shown}`: {changed}")
    if not dry_run:
        yamlconf.write_file(file, text)
    return left


def _read_back(root: Path, skip_instructions: bool) -> list[str]:
    """The problems with the result: a location still read from its old place, one in both places, a
    config that doesn't load."""
    out = [f"{name}: still read from `{paths.shown(name, paths.LOCATIONS[name].old)}`" for name in paths.pre09(root)
           if not (skip_instructions and name == "instructions")]
    out += paths.both_places(root)
    for name in config.CONFIGS:
        try:
            config.load(name, root, default=None)
        except config.ConfigError as e:
            out.append(str(e))
    return out


def migrate(root: Path | str | None = None, dry_run: bool = False, show=print) -> int:
    """`discipline migrate`: the steps of the module's docstring, a line each through `show`. 0 when the
    repository is (or, with `dry_run`, would be) on the 0.9 layout, 1 when something was left for a
    person, 2 for a refusal (or a step git refused)."""
    base = Path(root) if root else _toplevel()
    if base is None:
        show("refused: not inside a git repository")
        return 2
    would = "would " if dry_run else ""
    try:
        return _migrate(base, dry_run, would, show)
    except MigrateError as e:
        show(f"stopped: {e}; what was done so far is in the working tree, nothing was committed")
        return 2


def _toplevel() -> Path | None:
    r = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, env=_env())
    return Path(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip() else None


def _json_only(root: Path) -> list[str]:
    """The configs' JSON files that `config migrate` would convert (no YAML file beside them)."""
    out = []
    for name in config.CONFIGS:
        yaml_rel, json_rel = config.names(name, root)
        if (root / json_rel).is_file() and not (root / yaml_rel).is_file():
            out.append(json_rel)
    return out


def _migrate(base: Path, dry_run: bool, would: str, show) -> int:
    # 1. refusals
    live = live_runs(base)
    if live:
        show("refused: a run is live, so nothing was moved (run `discipline migrate` once it has finished):")
        for line in live:
            show(f"  {line}")
        return 2
    plan = _plan(base)
    converted = _json_only(base)
    dirty = uncommitted(base, sorted(set(plan.touched()) | set(converted)))
    if dirty:
        show("refused: these files it would move or edit have uncommitted changes (commit or stash them, then "
             "run it again); nothing was changed:")
        for rel in dirty:
            show(f"  {rel}")
        return 2
    if not (plan.moves or plan.emptied or plan.instructions or plan.lines or plan.globs or converted or plan.left):
        show("already on the 0.9 layout: nothing to do")
        return 0

    # 2. config migrate
    config_rc = 0
    if converted:
        config_rc = config.migrate(base, dry_run, show=lambda line: show(f"config migrate: {line}"))
        if not dry_run:
            plan = _plan(base)  # its YAML files are the ones that move now
    tracked_before = _tracked(base)

    # 3. the moves
    for src, dst, how in plan.moves:
        if dry_run and src in converted and config_rc == 0:
            src, dst = (p[: -len(".json")] + ".yaml" for p in (src, dst))
            how = "moved"
        if not dry_run:
            _move(base, src, dst, how)
        show(f"{would}move {src} → {dst} ({how})")
    if not dry_run:
        _remove_emptied(base, plan.emptied)

    # 4. the instruction file
    loc = paths.LOCATIONS["instructions"]
    if plan.instructions == "move":
        how = "git mv" if loc.old in tracked_before else "moved"
        if not dry_run:
            _move(base, loc.old, loc.new, how)
            (base / loc.old).write_text(_claude_template().read_text(encoding="utf-8"), encoding="utf-8")
        show(f"{would}move {loc.old} → {loc.new} ({how}) and {would}write a new {loc.old} that imports it "
             f"(`{init.IMPORT}` and the Claude Code section)")

    # 5. .gitignore and .gitattributes
    for rel, edits in plan.lines.items():
        if not dry_run:
            _rewrite_lines(base, rel, edits)
        for _n, old, new in edits:
            show(f"{would}change {rel}: `{old}` → `{new}`" if new else
                 f"{would}drop {rel}: `{old}` (its new line is there already)")

    # 6. the units' globs
    left = list(plan.left) + _rewrite_globs(base, plan.globs, dry_run, show,
                                            converts=config_rc == 0 and plan.units_file in converted)
    if config_rc and not dry_run:
        left.append("`discipline config migrate` kept a JSON config (above): convert it by hand, then run "
                    "`discipline migrate` again")

    for line in left:
        show(f"left for a person: {line}")
    if dry_run:
        show("dry run: nothing was changed" + ("" if left else "; run it without --dry-run to move"))
        return 1 if left or config_rc else 0

    # 7. read back, stage, and the commit to make
    problems = _read_back(base, skip_instructions=plan.instructions == "merge")
    for line in problems:
        show(f"not on the 0.9 layout: {line}")
    staged = _stage(base, plan, converted, tracked_before)
    if staged:
        show(f"staged what it changed; the commit to make: git commit -m \"{COMMIT_MESSAGE}\"")
        others = sorted(set(_git(base, "diff", "--cached", "--name-only").stdout.split()) - set(staged))
        if others:
            show("  (the index also has changes staged before: " + ", ".join(others) +
                 "; commit only the migration with `git commit -m ... -- <its paths>`)")
    return 1 if left or problems else 0


def _stage(root: Path, plan: Plan, converted: list[str], tracked_before: set[str]) -> list[str]:
    """Stage what the migration changed that git tracks or should: the moves of tracked files (`git mv`
    staged them), the configs `config migrate` converted, the new CLAUDE.md and the edited files. The paths
    staged, old and new."""
    loc = paths.LOCATIONS["instructions"]
    moved = [p for src, dst, how in plan.moves if how == "git mv" for p in (src, dst)]  # staged by `git mv`
    add: list[str] = [dst for _src, dst, how in plan.moves if how != "git mv" and config.of(dst)]
    for rel in converted:  # the JSON file deleted, its YAML file beside it (those that moved are above)
        add += [rel] if rel in tracked_before else []
        add.append(rel[: -len(".json")] + ".yaml")
    if plan.instructions == "move":
        add += [loc.old, loc.new]
    add += list(plan.lines)
    if plan.globs:
        add.append(config.rel("units", root))
    known = _tracked(root)  # a deleted file git still has in the index: `add -A` stages the deletion
    add = sorted({p for p in add if (root / p).exists() or p in known})
    if add:
        _git(root, "add", "-A", "--", *add)
    return sorted(set(add) | set(moved))


HELP = """Move a repository set up before 0.9 to the 0.9 layout: AGENTS.md, and .discipline/ for the configs and
the review records (docs/SPEC.md §5 "Where discipline's files are").

    discipline migrate [--dry-run]

In order, a line for each step: it refuses while a run is live or the files it would move have uncommitted
changes; runs `discipline config migrate`; moves the project and units configs to .discipline/ and the
review records to .discipline/review/ with `git mv` (history follows: `git log --follow`), and the build
scratch as it is; moves CLAUDE.md to AGENTS.md with `git mv` and writes a CLAUDE.md that imports it (when
there is an AGENTS.md already, neither is touched and the merge to do is printed); gives the lines
`discipline init` wrote in .gitignore and .gitattributes the new places; rewrites the units' globs that
start with an old place, in place. Then it reads the result back, stages what it changed and prints the
commit to make: it commits nothing. A new place already taken, or a line or glob it didn't write, is
left for a person and listed; it never overwrites or deletes what a person wrote. --dry-run prints the
same lines and changes nothing. Exit 0 on the 0.9 layout, 1 when something was left for a person, 2 for
a refusal."""


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="discipline migrate", description=HELP,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dry-run", action="store_true", help="print what it would do; change nothing")
    a = p.parse_args(argv)
    return migrate(dry_run=a.dry_run)
