"""Where discipline's files are: one table of named locations, each with its new place and its old one
(docs/proposals/agents-md-and-discipline-home.md §3.1; docs/SPEC.md §5 "Where discipline's files are").

    name          new                   old
    instructions  AGENTS.md             CLAUDE.md
    project       .discipline/project   .claude/review/project   (a config: `.yaml`, else `.json`)
    units         .discipline/units     .claude/review/units     (a config)
    review        .discipline/review    .claude/review           (the review records)
    build         .discipline/build     .claude/build            (the build loop's scratch)
    profile       .agents/profile       .agents/profile          (a config; unchanged)

`get(name, root)` is the place in use: the new one if it exists, else the old one if it exists, else the
new one (where a new file goes); the build scratch, which is git-ignored and made on use, in neither place
goes where the review records are (`follows`), so a fresh worktree of a pre-0.9 repository keeps its
scratch beside the layout its hooks read. A config "exists" when its `.yaml` or its `.json` file does; which of the
two is read is `config.path`'s rule, inside the folder chosen here. Through 0.9.x every reader falls back to
the old place; a location present in both places is a `discipline check` problem (`both_places`), as two
files for one config are. This module reads the file system only: nothing is created, moved or parsed.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

FILE, DIR, CONFIG = "file", "dir", "config"


@dataclass(frozen=True)
class Location:
    """One location: its new and old repository-relative paths (a config's without its extension), its
    kind (FILE, DIR or CONFIG) and, for one made on use, the location whose layout it takes when it is in
    neither place (`follows`)."""
    new: str
    old: str
    kind: str
    follows: str = ""


LOCATIONS: dict[str, Location] = {
    "instructions": Location("AGENTS.md", "CLAUDE.md", FILE),
    "project": Location(".discipline/project", ".claude/review/project", CONFIG),
    "units": Location(".discipline/units", ".claude/review/units", CONFIG),
    "review": Location(".discipline/review", ".claude/review", DIR),
    "build": Location(".discipline/build", ".claude/build", DIR, follows="review"),
    "profile": Location(".agents/profile", ".agents/profile", CONFIG),
}

CONFIG_EXTENSIONS = (".yaml", ".json")

# The locations that may be in both places without a problem: `CLAUDE.md` stays beside `AGENTS.md` as
# the file that imports it (§3.2), and the build scratch is git-ignored and recreated by the next run.
BOTH_ALLOWED = frozenset({"instructions", "build"})


def exists_at(rel: str, kind: str, root: Path | str) -> bool:
    """Whether the location of `kind` at repository-relative `rel` exists under `root`."""
    base = Path(root) / rel
    if kind == CONFIG:
        return any(base.with_name(base.name + ext).is_file() for ext in CONFIG_EXTENSIONS)
    if kind == DIR:
        return base.is_dir()
    return base.is_file()


def rel(name: str, root: Path | str) -> str:
    """The repository-relative path of location `name` in use at `root`: the new one if it exists, else
    the old one if it exists, else the new one. KeyError for a name the table doesn't have."""
    loc = LOCATIONS[name]
    if exists_at(loc.new, loc.kind, root):
        return loc.new
    if loc.old != loc.new and exists_at(loc.old, loc.kind, root):
        return loc.old
    if loc.follows and rel(loc.follows, root) == LOCATIONS[loc.follows].old != LOCATIONS[loc.follows].new:
        return loc.old
    return loc.new


def get(name: str, root: Path | str) -> Path:
    """`rel(name, root)` under `root`."""
    return Path(root) / rel(name, root)


def under(name: str, root: Path | str, *parts: str) -> str:
    """The repository-relative path of `parts` inside folder location `name` in use at `root` (a record's
    path as git names it: `under("review", root, "runs.jsonl")`)."""
    return "/".join((rel(name, root), *parts))


def prefixes(*names: str) -> tuple[str, ...]:
    """Locations `names` in both their places, new first, as the repository-relative prefixes the lists of
    records are matched with (`str.startswith`): a folder with its `/`, a config's two files, a file
    itself. Both places, so a list means the same in either layout and in one half migrated."""
    out: list[str] = []
    for name in names:
        loc = LOCATIONS[name]
        for place in dict.fromkeys((loc.new, loc.old)):
            if loc.kind == DIR:
                out.append(place + "/")
            elif loc.kind == CONFIG:
                out += [place + ext for ext in CONFIG_EXTENSIONS]
            else:
                out.append(place)
    return tuple(out)


# The records every change updates besides its own paths (docs/, the handover files, the review records and
# the configs beside them, in both layouts): `tasks.RECORDS` and `signals.RECORDS`, one list for both.
REVIEW_RECORDS = prefixes("review", "project", "units")
RECORDS = ("docs/", ".agents/", *REVIEW_RECORDS)


def _nested(name: str) -> tuple[str, ...]:
    """The other locations' old paths inside location `name`'s old folder (the configs in
    `.claude/review/`), which don't make that folder present in the old place."""
    old = LOCATIONS[name].old
    return tuple(loc.old for n, loc in LOCATIONS.items() if n != name and loc.old.startswith(old + "/"))


def _old_holds_more(name: str, root: Path) -> bool:
    """Whether location `name`'s old folder holds anything besides other locations' old files."""
    folder = root / LOCATIONS[name].old
    nested = {f"{p}{ext}" for p in _nested(name) for ext in CONFIG_EXTENSIONS}
    try:
        return any(Path(LOCATIONS[name].old, p.name).as_posix() not in nested for p in folder.iterdir())
    except OSError:
        return False


def in_both(name: str, root: Path | str) -> bool:
    """Whether location `name` exists in its new place and its old one (never for one whose two places
    are one). An old folder that holds only other locations' old files (`.claude/review/` with only the
    configs) doesn't count."""
    loc, base = LOCATIONS[name], Path(root)
    if loc.old == loc.new or not (exists_at(loc.new, loc.kind, base) and exists_at(loc.old, loc.kind, base)):
        return False
    return loc.kind != DIR or _old_holds_more(name, base)


def shown(name: str, place: str) -> str:
    """A location's place as messages name it: a folder with its `/`, a config as `<path>.yaml|json`."""
    kind = LOCATIONS[name].kind
    return place + "/" if kind == DIR else f"{place}.yaml|json" if kind == CONFIG else place


def both_places(root: Path | str) -> list[str]:
    """The `discipline check` problems: one line per location present in both places, naming both (the
    new one is the one read); the instruction file and the build scratch aside (`BOTH_ALLOWED`)."""
    out = []
    for name, loc in LOCATIONS.items():
        if name not in BOTH_ALLOWED and in_both(name, root):
            out.append(f"{name}: both `{shown(name, loc.new)}` and `{shown(name, loc.old)}` are here (the new one is "
                       "read, the old one ignored); move the rest with `discipline migrate`")
    return out


IMPORT = "@AGENTS.md"   # the line by which CLAUDE.md gives Claude Code the rules in AGENTS.md


def imports_rules(path: Path | str) -> bool:
    """Whether the CLAUDE.md at `path` imports AGENTS.md (a line `@AGENTS.md`)."""
    try:
        return any(line.strip() == IMPORT for line in Path(path).read_text(encoding="utf-8").splitlines())
    except (OSError, UnicodeDecodeError):
        return False


# The locations `discipline migrate` moves; the build scratch is recreated by the next run, so it is left out.
MOVED = ("instructions", "project", "units", "review")
PRE09_WARNING = "this repository uses the pre-0.9 layout: run `discipline migrate`"


def pre09(root: Path | str) -> list[str]:
    """The locations (`MOVED`) read from their old place at `root`: a repository on the pre-0.9 layout, or
    half moved. `discipline check` warns once when there is any (`PRE09_WARNING`); through 0.9.x they are
    read there (docs/proposals/agents-md-and-discipline-home.md §3.5)."""
    return [name for name in MOVED
            if LOCATIONS[name].old != LOCATIONS[name].new and rel(name, root) == LOCATIONS[name].old]
