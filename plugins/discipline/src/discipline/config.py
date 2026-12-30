"""The config files people edit, read in one place (docs/proposals/configs-in-yaml.md §3.3, §3.5, §3.6).

    profile   .agents/profile.yaml          what kind of product this is (`discipline lenses`)
    project   .claude/review/project.yaml   the gate, the affected gate, the build and commit policy
    units     .claude/review/units.yaml     the review units, their globs, lenses and context

Each is YAML (`yamlconf`, the strict subset of YAML 1.2). Until 1.0 the older `.json` file is still read
when the YAML file is missing, and `discipline check` warns about it (`old_format`); both present is an
error (two sources of truth, E2). `load(name)` reads the file and checks it against its schema;
`load_at(tree, name)` reads it as a git tree has it, YAML there else JSON there, so a tree from before a
project migrated compares by value with the working tree ("the checks come from before the change",
docs/SPEC.md §6.3). `path(name)` is the file in use, so messages name the file the person has.

The schemas (`SCHEMAS`) say each file's keys, their types, the required keys and the allowed values. An
issue is one of three levels:
- ERROR: a value the code can't use; `load` raises ConfigError naming the file, the line (from YAML),
  the key, what was expected and, for YAML, what to write. Values are never coerced.
- PROBLEM: a setting whose reader falls back on a malformed value and that `discipline check` has always
  failed on (`affectedGate`, `smoke`, `commits.by`, `commits.push`, `commits.pushDefault`, a unit's
  `human` and `lenses`); the readers keep falling back, the check fails.
- WARNING: a setting whose reader falls back on a malformed value (the `build` and `retro` numbers,
  `testGlobs`, ...), and keys the schema doesn't know (keys starting with `_` are comments in the older
  JSON files, and are allowed); `discipline check` warns.
The profile's lens settings are checked by `lenses.validate` with the lens catalogue (their types from
here, `type_problems`), so `discipline check` reports them once, under "profile".
"""
from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import yamlconf

# The configs by name, repository-relative and without the extension: `<path>.yaml`, else `<path>.json`.
# project-owned-lenses adds `.agents/lenses` here, and harness-independence phase 2 its pipelines.
CONFIGS: dict[str, str] = {
    "profile": ".agents/profile",
    "project": ".claude/review/project",
    "units": ".claude/review/units",
}

MISSING = object()

ERROR, PROBLEM, WARNING = "error", "problem", "warning"


class ConfigError(ValueError):
    """A config that can't be used: unreadable, outside the YAML subset, two files for one config, or a
    value of the wrong type. `file` is the repository-relative file, `line` the 1-based line (YAML only),
    `reason` one of "parse", "both", "missing", "schema"."""

    def __init__(self, message: str, file: str = "", line: int | None = None, reason: str = "schema"):
        super().__init__(message)
        self.file, self.line, self.reason = file, line, reason

    @property
    def format(self) -> str:
        return "JSON" if self.file.endswith(".json") else "YAML"


def _root(root: Path | str | None) -> Path:
    if root:
        return Path(root)
    from . import review  # noqa: PLC0415  (review imports this module)
    return review.ROOT


def names(name: str) -> tuple[str, str]:
    """(the YAML file, the older JSON file) of config `name`, repository-relative."""
    base = CONFIGS[name]
    return f"{base}.yaml", f"{base}.json"


def of(rel_path: str) -> str | None:
    """The config whose file (either name) `rel_path` is, None when it is none."""
    return next((n for n in CONFIGS if rel_path in names(n)), None)


def alike(rel_path: str) -> tuple[str, ...]:
    """`rel_path` and, for a config file, its other name: a task that owns `units.json` owns `units.yaml`."""
    name = of(rel_path)
    return names(name) if name else (rel_path,)


def path(name: str, root: Path | str | None = None) -> Path:
    """The file of config `name` in use: the YAML file, else the JSON file, else the YAML file a new one
    would be."""
    base = _root(root)
    yaml_rel, json_rel = names(name)
    if not (base / yaml_rel).is_file() and (base / json_rel).is_file():
        return base / json_rel
    return base / yaml_rel


def rel(name: str, root: Path | str | None = None) -> str:
    """`path(name)`, repository-relative."""
    return path(name, root).relative_to(_root(root)).as_posix()


def exists(name: str, root: Path | str | None = None) -> bool:
    """Whether config `name` has a file (YAML or JSON): a file test, nothing parsed."""
    base = _root(root)
    return any((base / r).is_file() for r in names(name))


def old_format(root: Path | str | None = None) -> list[str]:
    """The configs still read from their JSON file (no YAML file next to it), repository-relative."""
    base = _root(root)
    return [names(n)[1] for n in CONFIGS if (base / names(n)[1]).is_file() and not (base / names(n)[0]).is_file()]


def old_format_warnings(root: Path | str | None = None) -> list[str]:
    return [f"`{r}` is the old format: run `discipline config migrate`" for r in old_format(root)]


def _both(yaml_rel: str, json_rel: str) -> ConfigError:
    return ConfigError(f"two sources of truth: `{yaml_rel}` and `{json_rel}`; keep one (`discipline config migrate` "
                       "keeps the YAML)", yaml_rel, reason="both")


def parse(text: str, source: str) -> tuple[object, dict]:
    """(the value, {key path: line}) of a config's text; the lines only for YAML (`source` not ending in .json)."""
    if source.endswith(".json"):
        try:
            return json.loads(text), {}
        except ValueError as e:
            raise ConfigError(f"{source}: not valid JSON: {e}", source, reason="parse") from e
    try:
        return yamlconf.loads_with_lines(text, source)
    except yamlconf.YamlError as e:
        raise ConfigError(str(e), source, e.line, reason="parse") from e


def _read(name: str, root: Path) -> tuple[str, str] | None:
    """(text, repository-relative file) of config `name` in the working tree at `root`; None without one."""
    yaml_rel, json_rel = names(name)
    found = [r for r in (yaml_rel, json_rel) if (root / r).is_file()]
    if len(found) == 2:
        raise _both(yaml_rel, json_rel)
    if not found:
        return None
    try:
        return (root / found[0]).read_text(encoding="utf-8"), found[0]
    except (OSError, UnicodeDecodeError) as e:
        raise ConfigError(f"{found[0]}: unreadable: {e}", found[0], reason="parse") from e


def _finish(name: str, text: str, source: str, validate: bool):
    value, lines = parse(text, source)
    if validate:
        errors = [i for i in issues(name, value, source, lines, text) if i.level == ERROR]
        if errors:
            raise ConfigError("; ".join(i.message for i in errors), source, errors[0].line)
    return value


def load(name: str, root: Path | str | None = None, default=MISSING, validate: bool = True):
    """Config `name`: its YAML file, else its JSON file, checked against its schema (`validate`: issues of
    level ERROR raise). Neither file: `default` when given, else ConfigError."""
    found = _read(name, _root(root))
    if found is None:
        if default is MISSING:
            raise ConfigError(f"{names(name)[0]} is missing", names(name)[0], reason="missing")
        return default
    return _finish(name, found[0], found[1], validate)


def load_file(name: str, file: Path, validate: bool = True):
    """Config `name` from the file `file` (YAML, or JSON by its `.json` suffix), e.g. a path given on the
    command line; ConfigError when it is missing, unreadable or breaks its schema."""
    try:
        text = Path(file).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise ConfigError(f"{file}: unreadable: {e}", str(file), reason="missing" if isinstance(e, FileNotFoundError)
                          else "parse") from e
    return _finish(name, text, _source(file), validate)


def _source(file: Path | str) -> str:
    """`file` as messages name it: repository-relative when it is in the repository."""
    try:
        return Path(file).resolve().relative_to(_root(None).resolve()).as_posix()
    except ValueError:
        return str(file)


def where(name: str, root: Path | str | None = None, file: Path | str | None = None) -> dict:
    """Where config `name`'s value came from, as `issues` (and `type_problems`, `lenses.validate`) take it:
    {"source", "lines", "text"} of the file `file` (a path given on the command line), else of the file in
    use at `root`; {} when there is none or it can't be read or parsed (the reader that loaded it says so)."""
    try:
        if file is not None:
            source, text = _source(file), Path(file).read_text(encoding="utf-8")
        else:
            found = _read(name, _root(root))
            if found is None:
                return {}
            text, source = found
        _, lines = parse(text, source)
    except (ConfigError, OSError, UnicodeDecodeError):
        return {}
    return {"source": source, "lines": lines, "text": text}


def _blob(tree: str, rel_path: str, root: Path) -> bytes | None:
    r = subprocess.run(["git", "cat-file", "blob", f"{tree}:{rel_path}"], cwd=root, capture_output=True)
    return r.stdout if r.returncode == 0 else None


def load_at(tree: str, name: str, default=MISSING, validate: bool = True, root: Path | str | None = None):
    """Config `name` as the git tree (or commit) `tree` has it: its YAML file there, else its JSON file
    there (the working tree's, `load`, when `tree` is ""). Neither: `default` when given, else ConfigError."""
    if not tree:
        return load(name, root, default, validate)
    base = _root(root)
    yaml_rel, json_rel = names(name)
    texts = {r: _blob(tree, r, base) for r in (yaml_rel, json_rel)}
    found = [r for r, data in texts.items() if data is not None]
    if len(found) == 2:
        raise _both(yaml_rel, json_rel)
    if not found:
        if default is MISSING:
            raise ConfigError(f"{yaml_rel} is missing in {tree[:12]}", yaml_rel, reason="missing")
        return default
    return _finish(name, texts[found[0]].decode("utf-8", "replace"), found[0], validate)


# ---------------------------------------------------------------- schemas

@dataclass(frozen=True)
class Field:
    """The schema of one value. `kinds`: the types it may have ("str", "int", "bool", "null", "list",
    "map", "any"); `items`: a list's entries; `keys`: a mapping's known keys (`required` of them must be
    there, others are reported at `unknown`'s level, keys starting with `_` allowed); `values`: the
    schema of every value of a mapping with free keys; `allowed`: the values it may take; `least`: an
    int's minimum. `level` and `section` (where `discipline check` reports it) are inherited when None.
    `check`: a custom check, (value, where, key path, the mapping holding it) -> messages, in place of the
    type checks; `expect`: what the value must be, in words, for its message."""
    kinds: tuple[str, ...]
    items: Field | None = None
    keys: dict[str, Field] | None = None
    values: Field | None = None
    required: tuple[str, ...] = ()
    allowed: tuple | None = None
    least: int | None = None
    level: str | None = None
    unknown: str = WARNING
    section: str | None = None
    check: Callable[[object, str, tuple, dict], list[str]] | None = None
    expect: str = ""  # what it must be, in words, when its kinds don't say enough


@dataclass
class Issue:
    level: str
    section: str
    message: str
    line: int | None = None
    key: str = ""


def _s(level: str | None = None, allowed: tuple | None = None, null: bool = False) -> Field:
    return Field(("str", "null") if null else ("str",), allowed=allowed, level=level)


def _strings(level: str | None = None) -> Field:
    return Field(("list",), items=Field(("str",)), level=level)


def _type_name(value) -> str:
    return type(value).__name__


def _affected_gate(value, where: str, path_: tuple, parent: dict) -> list[str]:  # noqa: ARG001  (a custom check's signature)
    """`affectedGate`: absent, null or "" is unset; anything else must be a string (docs/proposals/gate-speed.md §3.3)."""
    if value is None or isinstance(value, str):
        return []
    return [f"`affectedGate` in {where} must be a command (a string), not {_type_name(value)}: "
            "the checks affected by the changed files, given as {files} or on standard input"]


SMOKE_KEYS = ("command", "timeout")


def _smoke(value, where: str, path_: tuple, parent: dict) -> list[str]:  # noqa: ARG001  (a custom check's signature)
    """`smoke`: absent, null, "" or {} is unset; a string is the command; a mapping holds only `command` (a
    string) and `timeout` (a positive number of seconds), and one with other keys but no `command` is
    reported (it would turn smoke off silently)."""
    where = f"in {where}"
    if value is None or isinstance(value, str):
        return []
    if not isinstance(value, dict):
        return [f"`smoke` {where} must be a command (a string) or {{\"command\": ..., \"timeout\": seconds}}, not "
                f"{_type_name(value)}: the command that starts the product and checks it from outside"]
    out = [f"`smoke` {where} has keys it doesn't know: {', '.join(sorted(k for k in value if k not in SMOKE_KEYS))} "
           "(only `command` and `timeout`)"] if any(k not in SMOKE_KEYS for k in value) else []
    command, timeout = value.get("command"), value.get("timeout")
    if command is not None and not isinstance(command, str):
        out.append(f"`smoke.command` {where} must be a command (a string), not {_type_name(command)}")
    elif command is None and value and not out:
        # Settings with no command would turn the smoke run off without a word: `{"command": ""}` says so.
        # (A misspelt key is reported as unknown above, which already names the problem.)
        # An explicit null `command` is named as such, not listed among the keys it has (review open#1).
        others = sorted(k for k in value if k != "command")
        null = "`smoke.command` is null" if "command" in value else ""
        what = (f"`smoke` {where} has {', '.join(f'`{k}`' for k in others)} but no `command`{f' ({null})' if null else ''}"
                if others else f"`smoke.command` {where} is null")
        out.append(f"{what}, so no smoke command runs; give the command, or `{{\"command\": \"\"}}` (or no `smoke`) for none")
    if timeout is not None and (isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout <= 0):
        out.append(f"`smoke.timeout` {where} must be a positive number of seconds, not {json.dumps(timeout)}")
    return out


def _human(value, where: str, path_: tuple, parent: dict) -> list[str]:  # noqa: ARG001  (a custom check's signature)
    """A unit's `human`: true or false (anything else would leave the unit to agents without a word,
    docs/proposals/gate-speed.md §3.8). The message names the unit; `_Walk` adds the file and line for YAML."""
    if isinstance(value, bool):
        return []
    return [f"unit {parent.get('id')}: `human` must be true (a person approves every commit "
            f"that changes it) or false, not {json.dumps(value)}"]


PROFILE = Field(("map",), section="profile", keys={
    "discipline": _s(ERROR),
    "product": _s(ERROR),
    "data": _s(ERROR),
    # The lens settings: their values are lenses.validate's (with the lens catalogue); their types are here.
    "kinds": _strings(PROBLEM),
    "interfaces": _strings(PROBLEM),
    "languages": _strings(PROBLEM),
    "performance": _s(PROBLEM),
    "ai": _strings(PROBLEM),
    "aiEvals": Field(("map", "null"), level=PROBLEM, values=Field(("any",))),
    "specRules": Field(("map", "null"), level=PROBLEM, values=Field(("any",))),
    "decisionsElsewhere": _strings(PROBLEM),
    "customLenses": Field(("map",), level=PROBLEM, expect="a mapping of lens names to {checklist, why}",
                          values=Field(("map",), unknown=PROBLEM, expect="a mapping {checklist, why, secondOpinion?, when?}",
                                       keys={"checklist": Field(("str",)), "why": Field(("str",)),
                                             "secondOpinion": Field(("bool",)), "when": Field(("any",))})),
    "overrides": Field(("map",), level=PROBLEM, expect="a mapping {add, remove, rules?}", keys={
        "add": Field(("map",), values=Field(("str",)), expect="a mapping of lenses to the reason for the override"),
        "remove": Field(("map",), values=Field(("str",)), expect="a mapping of lenses to the reason for the override"),
        "rules": Field(("map",), expect="a mapping of built-in lenses to {when, why}",
                       values=Field(("map",), unknown=PROBLEM, expect="a mapping {when, why}",
                                    keys={"when": Field(("any",)), "why": Field(("str",))}))}),
})

_POSITIVE = Field(("int",), least=1)

PROJECT = Field(("map",), section="project settings", keys={
    # Words the loops' prompts carry (`discipline prompt`, prompt.PROJECT_DEFAULTS).
    **{k: _s(ERROR) for k in ("name", "docs", "fixGate", "affectedTests", "fixRules", "targetedChecks",
                              "scriptCheckable", "deltaFocus")},
    "gate": _s(ERROR, null=True),
    "affectedGate": Field(("any",), level=PROBLEM, check=_affected_gate),
    "smoke": Field(("any",), level=PROBLEM, check=_smoke),
    "testGlobs": _strings(WARNING),
    "build": Field(("map",), level=WARNING, keys={
        "concurrency": _POSITIVE, "maxTasks": _POSITIVE,
        "batch": Field(("map",), keys={"tasks": _POSITIVE, "lines": _POSITIVE})}),
    "commits": Field(("map",), level=WARNING, section="commits", keys={
        "by": _s(PROBLEM, allowed=("user", "agent")),
        "push": _s(PROBLEM, allowed=("user", "agent")),
        "pushDefault": Field(("bool",), level=PROBLEM),
        "granularity": _s(allowed=("task", "proposal")),
        "since": _s()}),
    "retro": Field(("map",), level=WARNING, keys={"reworkDays": _POSITIVE, "escapedDays": _POSITIVE}),
})

UNITS = Field(("map",), section="units", level=ERROR, keys={
    # Older files had a {lens: checklist} map; `discipline lenses apply` writes a list.
    "lenses": Field(("list", "map"), items=Field(("str",)), values=Field(("any",))),
    "globalExclude": _strings(),
    "roots": _strings(),
    "handoverBudgets": Field(("map",), values=Field(("map",), values=_POSITIVE)),
    # `lenses` is required (at its level, PROBLEM): every reader of a unit indexes it.
    "units": Field(("list",), items=Field(("map",), required=("id", "include", "lenses"), keys={
        "id": _s(),
        "include": _strings(),
        "exclude": _strings(),
        "lenses": _strings(PROBLEM),
        "context": Field(("map",), values=_strings()),
        "human": Field(("any",), level=PROBLEM, check=_human)})),
})

SCHEMAS: dict[str, Field] = {"profile": PROFILE, "project": PROJECT, "units": UNITS}

_KIND_WORDS = {"str": "a string", "int": "a whole number", "bool": "true or false", "null": "null",
               "list": "a list", "map": "a mapping", "any": "anything"}
_FIX = {"map": "write a mapping (`key: value` lines indented under it, `{}` for none)",
        "list": "write a list (`- item` lines indented under it, or `[a, b]`, `[]` for none)",
        "bool": "write true or false", "int": "write a whole number, unquoted"}


def _kind(value) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "bool"
    for kind, t in (("int", int), ("str", str), ("list", list), ("map", dict)):
        if isinstance(value, t):
            return kind
    return "float"


def _key(path_: tuple) -> str:
    out = ""
    for p in path_:
        out += f"[{p}]" if isinstance(p, int) else (f".{p}" if out else str(p))
    return out


def _shown(value) -> str:
    if isinstance(value, list):
        return "a list"
    if isinstance(value, dict):
        return "a mapping"
    try:
        return json.dumps(value)
    except ValueError:  # nan and inf are no JSON
        return repr(value)


_RAW = re.compile(r"(?:-\s+)?(?:'[^']*'|\"(?:[^\"\\]|\\.)*\"|[^\s:#'\"][^:#]*?)\s*:(?:\s+(.*))?$")


def _raw(text: str, line: int | None) -> str:
    """The scalar as written on `line` of a YAML text (after its `key:`, or `- `), its comment dropped."""
    lines = text.splitlines()
    if not line or line > len(lines):
        return ""
    s = lines[line - 1].strip()
    m = _RAW.match(s)
    raw = (m.group(1) or "") if m else s.removeprefix("- ")
    cut = re.search(r"\s#", raw)
    return (raw[:cut.start()] if cut else raw).strip()


class _Walk:
    def __init__(self, source: str, lines: dict, text: str):
        self.source, self.lines, self.text = source, lines, text
        self.out: list[Issue] = []

    def line(self, path_: tuple) -> int | None:
        p = tuple(path_)
        while p not in self.lines:
            if not p:
                return None
            p = p[:-1]
        return self.lines[p]

    def where(self, path_: tuple) -> str:
        n = self.line(path_)
        return f"{self.source}:{n}" if n else self.source

    def add(self, level: str, section: str, path_: tuple, message: str) -> None:
        self.out.append(Issue(level, section, message, self.line(path_), _key(path_)))

    def wrong(self, f: Field, value, path_: tuple, level: str, section: str, expected: str) -> None:
        msg = f"`{_key(path_)}` in {self.where(path_)} must be {expected}, not {_shown(value)}"
        if self.lines:  # from YAML: what to write
            want = [k for k in f.kinds if k not in ("null", "any")]
            if f.allowed is not None:
                msg += f": write {' or '.join(str(a) for a in f.allowed)}"
            elif want and want[0] == "str" and not isinstance(value, (list, dict)):
                raw = _raw(self.text, self.line(path_))
                if not raw or (path_ and isinstance(path_[-1], int) and raw.startswith("[")):
                    # An item of a flow list shares the list's line: quote the item, not the whole list.
                    raw = _shown(value).strip('"')
                msg += f": quote it, write `'{raw}'`"
            elif want and want[0] in _FIX:
                msg += f": {_FIX[want[0]]}"
        self.add(level, section, path_, msg)

    def walk(self, f: Field, value, path_: tuple, level: str, section: str, parent: dict | None = None) -> None:
        level, section = f.level or level, f.section or section
        if f.check is not None:
            for m in f.check(value, self.where(path_), path_, parent or {}):
                self.add(level, section, path_, m if not self.lines or self.where(path_) in m else f"{self.where(path_)}: {m}")
            return
        kind = _kind(value)
        if f.allowed is not None:
            if kind not in f.kinds or value not in f.allowed:
                self.wrong(f, value, path_, level, section, " or ".join(json.dumps(a) for a in f.allowed))
            return
        if "any" not in f.kinds and kind not in f.kinds:
            self.wrong(f, value, path_, level, section, f.expect or " or ".join(_KIND_WORDS[k] for k in f.kinds))
            return
        if kind == "int" and f.least is not None and value < f.least:
            self.add(level, section, path_, f"`{_key(path_)}` in {self.where(path_)} must be at least {f.least}, not {value}")
        if kind == "list" and f.items is not None:
            for i, v in enumerate(value):
                self.walk(f.items, v, (*path_, i), level, section)
        if kind == "map":
            self.mapping(f, value, path_, level, section)

    def mapping(self, f: Field, value: dict, path_: tuple, level: str, section: str) -> None:
        for k in f.required:
            if k not in value:
                # At the key's own level when it has one: a unit's missing `lenses` is a check problem, as
                # its wrong type is (a10), so `tasks built` still reaches the units-change rule.
                own = (f.keys or {}).get(k)
                self.add((own.level if own is not None and own.level else level), section, path_, f"`{_key((*path_, k))}` is missing in {self.where(path_)}: every "
                         f"entry has its `{k}`")
        unknown = []
        for k, v in value.items():
            sub = (f.keys or {}).get(k)
            if sub is not None:
                self.walk(sub, v, (*path_, k), level, section, value)
            elif f.values is not None:
                self.walk(f.values, v, (*path_, k), level, section, value)
            elif f.keys is not None and not str(k).startswith("_"):
                unknown.append(k)
        if unknown:
            first = (*path_, unknown[0])
            self.add(f.unknown, section, first,
                     f"{'`' + _key(path_) + '`' if path_ else 'the file'} in {self.where(first)} has unknown fields "
                     f"{', '.join(map(str, unknown))}: not settings discipline reads (misspelt? a key starting "
                     "with `_` is a comment)")


def issues(name: str, value, source: str | None = None, lines: dict | None = None, text: str = "") -> list[Issue]:
    """What config `name`'s value breaks of its schema; `source` the file it came from (default: the file
    in use), `lines` its lines by key path (from YAML), `text` its text (for what to write)."""
    if source is None:
        try:
            source = rel(name)
        except ValueError:
            source = names(name)[0]
    w = _Walk(source, lines or {}, text)
    schema = SCHEMAS[name]
    if not isinstance(value, dict):
        w.add(ERROR, schema.section or "", (), f"{source}: must be a mapping of settings, not {_shown(value)}")
        return w.out
    w.walk(schema, value, (), ERROR, schema.section or "")
    return w.out


def messages(name: str, value, only: tuple[str, ...] = (), source: str | None = None) -> list[str]:
    """The messages of `issues` (only of the top-level keys `only`, when given), for a reader's own check."""
    keys = set(only)
    return [i.message for i in issues(name, value, source) if not keys or re.split(r"[.\[]", i.key)[0] in keys]


def type_problems(name: str, value, source: str | None = None, lines: dict | None = None, text: str = "") -> list[str]:
    """The messages of `issues` above WARNING: for a reader that refuses what the schema refuses
    (`lenses.validate`); `source`, `lines` and `text` as `issues` takes them (`where` gives them)."""
    return [i.message for i in issues(name, value, source, lines, text) if i.level != WARNING]


@dataclass
class Report:
    """`discipline check`'s view of the configs: `errors` (configs that can't be used, so nothing else is
    checked), `issues` (the PROBLEM and WARNING ones, with their sections) and `old` (old-format warnings)."""
    errors: list[str] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)
    old: list[str] = field(default_factory=list)


def report(root: Path | str | None = None) -> Report:
    """Every config checked against its schema, for `discipline check`. The profile's PROBLEM issues are
    left to `lenses.validate`, which reports them with its value checks."""
    base = _root(root)
    out = Report(old=old_format_warnings(base))
    for name in CONFIGS:
        try:
            found = _read(name, base)
            if found is None:
                continue
            value, lines = parse(found[0], found[1])
        except ConfigError as e:
            out.errors.append(f"invalid {e}")
            continue
        found_issues = issues(name, value, found[1], lines, found[0])
        errors = [i for i in found_issues if i.level == ERROR]
        if errors:
            out.errors.append("invalid " + "; ".join(i.message for i in errors))
            continue
        out.issues += [i for i in found_issues if not (name == "profile" and i.level == PROBLEM)]
    return out
