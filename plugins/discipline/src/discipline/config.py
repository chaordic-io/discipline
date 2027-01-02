"""The config files people edit, read in one place (docs/proposals/configs-in-yaml.md §3.3, §3.5, §3.6).

    profile   .agents/profile.yaml          what kind of product this is (`discipline lenses`)
    project   .discipline/project.yaml      the gate, the affected gate, the build, commit and delivery policy
    units     .discipline/units.yaml        the review units, their globs, lenses and context

Where each one is comes from `paths` (one table of locations): the new place if the config is there, else
its pre-0.9 place (`.claude/review/project`, `.claude/review/units`) if it is there, else the new place; the
`.yaml`/`.json` rule below applies inside the folder chosen.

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
  `human` and `lenses`, the DAG runner's `runners`, `run` and `worktreeSetup`, `delivery`); the readers
  keep falling back, the check fails.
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

from . import paths, yamlconf

# The configs by name, built from `paths.LOCATIONS`: each one's places (new, old), repository-relative and
# without the extension (`<path>.yaml`, else `<path>.json`); the place in use is `paths.rel`'s.
# project-owned-lenses adds `.agents/lenses` here, and harness-independence phase 2 its pipelines.
PLACES: dict[str, tuple[str, str]] = {n: (paths.LOCATIONS[n].new, paths.LOCATIONS[n].old)
                                      for n in ("profile", "project", "units")}
# Each config's pre-0.9 base, the one the hooks' copy (`readonly_guard.CONFIG_BASES`) still names until
# the hooks read both places (docs/proposals/agents-md-and-discipline-home.md §6 step 5).
CONFIGS: dict[str, str] = {n: old for n, (_new, old) in PLACES.items()}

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


def _pair(base: str) -> tuple[str, str]:
    return f"{base}.yaml", f"{base}.json"


def names(name: str, root: Path | str | None = None) -> tuple[str, str]:
    """(the YAML file, the older JSON file) of config `name`, repository-relative, in the place in use at
    `root` (`paths.rel`: the new place, else the old one if the config is there)."""
    return _pair(paths.rel(name, _root(root)))


def all_names(name: str) -> tuple[str, ...]:
    """Every file config `name` may be, repository-relative: both names in both places, the new place first.
    A file in the place not in use yet is the config as soon as it is written (`paths.rel` prefers it)."""
    return tuple(dict.fromkeys(n for place in PLACES[name] for n in _pair(place)))  # a config in one place: once


def of(rel_path: str) -> str | None:
    """The config whose file (either name, in either place) `rel_path` is, None when it is none."""
    return next((n for n, places in PLACES.items() for b in places if rel_path in _pair(b)), None)


def alike(rel_path: str) -> tuple[str, ...]:
    """`rel_path` and, for a config file, its other name in the same place: a task that owns `units.json`
    owns `units.yaml`."""
    return next((_pair(b) for places in PLACES.values() for b in places if rel_path in _pair(b)), (rel_path,))


def path(name: str, root: Path | str | None = None) -> Path:
    """The file of config `name` in use: the YAML file, else the JSON file, else the YAML file a new one
    would be."""
    base = _root(root)
    yaml_rel, json_rel = names(name, base)
    if not (base / yaml_rel).is_file() and (base / json_rel).is_file():
        return base / json_rel
    return base / yaml_rel


def rel(name: str, root: Path | str | None = None) -> str:
    """`path(name)`, repository-relative."""
    return path(name, root).relative_to(_root(root)).as_posix()


def exists(name: str, root: Path | str | None = None) -> bool:
    """Whether config `name` has a file (YAML or JSON): a file test, nothing parsed."""
    base = _root(root)
    return any((base / r).is_file() for r in names(name, base))


def old_format(root: Path | str | None = None) -> list[str]:
    """The configs still read from their JSON file (no YAML file next to it), repository-relative."""
    base = _root(root)
    return [json_rel for yaml_rel, json_rel in (names(n, base) for n in CONFIGS)
            if (base / json_rel).is_file() and not (base / yaml_rel).is_file()]


def old_format_warnings(root: Path | str | None = None) -> list[str]:
    return [f"`{r}` is the old format: run `discipline config migrate`" for r in old_format(root)]


def _both(yaml_rel: str, json_rel: str) -> ConfigError:
    return ConfigError(f"two sources of truth: `{yaml_rel}` and `{json_rel}`; keep one: delete the file you "
                       "don't want (git keeps a committed one)", yaml_rel, reason="both")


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
    yaml_rel, json_rel = names(name, root)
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
            yaml_rel = names(name, root)[0]
            raise ConfigError(f"{yaml_rel} is missing", yaml_rel, reason="missing")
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
    for place in PLACES[name]:  # the new place in that tree, else the old one (a tree from before 0.9)
        yaml_rel, json_rel = _pair(place)
        texts = {r: _blob(tree, r, base) for r in (yaml_rel, json_rel)}
        found = [r for r, data in texts.items() if data is not None]
        if found:
            break
    else:
        yaml_rel = _pair(PLACES[name][0])[0]
    if len(found) == 2:
        raise _both(yaml_rel, json_rel)
    if not found:
        if default is MISSING:
            raise ConfigError(f"{yaml_rel} is missing in {tree[:12]}", yaml_rel, reason="missing")
        return default
    return _finish(name, texts[found[0]].decode("utf-8", "replace"), found[0], validate)


# ---------------------------------------------------------------- edits in place

# A command that adds to a config a person edits (`discipline review cover`: paths appended to a unit's
# `include`) changes only what it adds: every other byte of the file is kept, comments and layout included
# (docs/proposals/configs-in-yaml.md §3.4), and the result is read back and compared with the value the
# edit means before anything is written (docs/decisions/2026-12-30-config-edits-in-place-are-checked-by-
# reading-the-result-back.md).

def _expected(value, path: tuple, items: list):
    """`value` (a parsed config, copied) with `items` appended to the list at key path `path`."""
    out = json.loads(json.dumps(value))
    node = out
    for k in path:
        node = node[k]
    node.extend(items)
    return out


def _at(value, path: tuple):
    node = value
    for k in path:
        if isinstance(node, dict) and isinstance(k, str) and k in node:
            node = node[k]
        elif isinstance(node, list) and isinstance(k, int) and 0 <= k < len(node):
            node = node[k]
        else:
            return MISSING
    return node


def _yaml_scalar(item, source: str) -> str:
    """`item` written as a one-line YAML scalar, as `yamlconf.dumps` writes it (quoted where it must be)."""
    text = yamlconf.dumps({"k": item})
    if not isinstance(item, str) or text.count("\n") != 1:
        raise ConfigError(f"{source}: {item!r} can't be written as one line of YAML", source)
    return text[len("k: "):-1]


def _yaml_append(text: str, path: tuple, items: list, source: str) -> str:
    """`text` (YAML) with `items` appended to the block list at `path`: a line per item after the list's
    last line, at its items' indentation, every other byte kept. A list in another form (a flow list, an
    empty one) is rewritten by `yamlconf.set`, which changes that value's lines only."""
    try:
        parser = yamlconf._Parser(text.removeprefix("\ufeff"), source)  # noqa: SLF001  (yamlconf has no public reader of positions, and is outside this edit's module)
        old = parser.document()
        first = parser.keys.get(path + (0,))
        if first is None or path not in parser.keys or first[0] <= parser.keys[path][0]:
            return yamlconf.set(text, path, [*_at(old, path), *items], source)
        nl = "\r\n" if "\r\n" in text else "\n"
        lines = text.split(nl)
        end = parser.ends[path] + 1
        added = [" " * first[1] + "- " + _yaml_scalar(item, source) for item in items]
        return nl.join(lines[:end] + added + lines[end:])
    except yamlconf.YamlError as e:
        raise ConfigError(str(e), source, e.line, reason="parse") from e


def _json_spans(text: str) -> dict[tuple, tuple[int, int]]:
    """{key path: (start, end)} of every value in `text`, a valid JSON document."""
    spans: dict[tuple, tuple[int, int]] = {}
    decoder = json.JSONDecoder()

    def ws(i: int) -> int:
        while i < len(text) and text[i] in " \t\n\r":
            i += 1
        return i

    def value(i: int, path: tuple) -> int:
        i = start = ws(i)
        if text[i] in "{[":
            close, n = ("}" if text[i] == "{" else "]"), 0
            i = ws(i + 1)
            while text[i] != close:
                if close == "}":
                    key, i = decoder.raw_decode(text, i)
                    i = value(ws(i) + 1, path + (key,))  # past the `:`
                else:
                    i = value(i, path + (n,))
                    n += 1
                i = ws(i)
                if text[i] == ",":
                    i = ws(i + 1)
            i += 1
        else:
            _, i = decoder.raw_decode(text, i)
        spans[path] = (start, i)
        return i

    value(0, ())
    return spans


def _json_append(text: str, path: tuple, items: list, source: str) -> str:
    """`text` (JSON) with `items` appended to the array at `path`, each after the array's last element
    with the whitespace its elements are separated by, every other byte kept."""
    try:
        old = json.loads(text)
    except ValueError as e:
        raise ConfigError(f"{source}: not valid JSON: {e}", source, reason="parse") from e
    spans = _json_spans(text)
    if path not in spans or not isinstance(_at(old, path), list):
        raise ConfigError(f"{source}: `{_key(path)}` is not a list, so nothing can be appended to it: change "
                          "it by hand", source)
    start, end = spans[path]
    n = len(_at(old, path))
    shown = [json.dumps(item, ensure_ascii=False) for item in items]
    if not n:
        return text[:start] + "[" + ", ".join(shown) + "]" + text[end:]
    last = spans[path + (n - 1,)][1]
    before = text[(spans[path + (n - 2,)][1] if n > 1 else start):spans[path + (n - 1,)][0]]
    # What follows the last `,`; with one element, the line break after the `[`, else a space.
    gap = before.split(",", 1)[1] if n > 1 else (before[1:] if "\n" in before else " ")
    return text[:last] + "".join("," + gap + s for s in shown) + text[last:]


def append_in_place(name: str, edits: list[tuple[tuple, list]], root: Path | str | None = None,
                    dry_run: bool = False) -> bool:
    """Append to lists in config `name`'s file in use (`path`), in place: `edits` is a list of (key path,
    items), e.g. (("units", 2, "include"), ["src/new.py"]). Items the list already holds are skipped. The
    items go after the list's last item, nothing removed or reordered, every other byte of the file kept
    (YAML or JSON, its line endings too). The result is read back and must be the old value with exactly
    those items appended, else ConfigError and nothing is written. True when the file changes (and was
    written, unless `dry_run`)."""
    base = _root(root)
    found = _read(name, base)
    if found is None:
        raise ConfigError(f"{names(name, base)[0]} is missing", names(name, base)[0], reason="missing")
    source = found[1]
    text = yamlconf.read_file(base / source)
    value = parse(text, source)[0]
    new, expected = text, value
    for path, items in edits:
        path = tuple(path)
        have = _at(expected, path)
        if not isinstance(have, list):
            raise ConfigError(f"{source}: `{_key(path)}` is not a list, so nothing can be appended to it", source)
        todo: list = []
        for i in items:  # by equality, not hashing: an item may be any value (an unhashable one is refused below)
            if i not in have and i not in todo:
                todo.append(i)
        if not todo:
            continue
        new = (_json_append if source.endswith(".json") else _yaml_append)(new, path, todo, source)
        expected = _expected(expected, path, todo)
    if new == text:
        return False
    try:
        back = parse(new, source)[0]
    except ConfigError as e:
        raise ConfigError(f"{source}: the edit would not read back ({e}): make the change by hand", source) from e
    if back != expected:
        raise ConfigError(f"{source}: the edit would change more than the lists it appends to: make the change "
                          "by hand", source)
    if not dry_run:
        yamlconf.write_file(base / source, new)
    return True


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


def _positive_number(value, where: str, path_: tuple, parent: dict) -> list[str]:  # noqa: ARG001  (a custom check's signature)
    """A positive, finite number (a whole one or not): the `run:` limits (docs/proposals/dag-runner.md §3.3
    "Liveness")."""
    if (not isinstance(value, bool) and isinstance(value, (int, float)) and value > 0
            and value != float("inf")):
        return []
    return [f"`{_key(path_)}` in {where} must be a positive number, not {_shown(value)}"]


# The billing a runner reports (review.BILLING, the step lines' values; a test pins them equal).
BILLING = ("api", "subscription", "unknown")
_POSITIVE_NUMBER = Field(("any",), check=_positive_number)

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


def _branch(value, where: str, path_: tuple, parent: dict) -> list[str]:  # noqa: ARG001  (a custom check's signature)
    """`delivery.target`: a branch name, a string that isn't empty (absent means the branch the primary
    worktree has checked out)."""
    if isinstance(value, str) and value.strip():
        return []
    return [f"`{_key(path_)}` in {where} must be a branch name (a string that isn't empty), not {_shown(value)}: "
            "leave it out for the branch the primary worktree has checked out"]


# How a run's work reaches its target (docs/proposals/node-worktrees-and-delivery.md §3.1): each key's values,
# the first of each phase 2's behaviour, which is what an absent key means (`delivery_settings`).
DELIVERY_VALUES: dict[str, tuple] = {
    "unit": ("run", "proposal"),
    "via": ("merge", "pr"),
    "integrate": ("merge", "rebase", "squash"),
    "queue": ("local", "merge-queue"),
}
DELIVERY_DEFAULTS: dict[str, object] = {"target": None, **{k: v[0] for k, v in DELIVERY_VALUES.items()},
                                        "autoMerge": False}
# `delivery.forge`: which forge a remote on a host that is neither github.com nor gitlab.com is (GitHub
# Enterprise, a GitLab of one's own; forge.forge_for). No default: without it such a remote's request is refused.
# Kept out of DELIVERY_DEFAULTS, which are phase 2's behaviour (and the deliver stage's keys); read by `delivery_forge`.
DELIVERY_FORGES = ("github", "gitlab")
# `delivery.unit` against `commits.granularity`: the granularity each unit delivers at (`delivery.unit` decides).
UNIT_GRANULARITY = {"run": "task", "proposal": "proposal"}

PROJECT = Field(("map",), section="project settings", keys={
    # Words the loops' prompts carry (`discipline prompt`, prompt.PROJECT_DEFAULTS).
    **{k: _s(ERROR) for k in ("name", "docs", "fixGate", "affectedTests", "fixRules", "targetedChecks",
                              "scriptCheckable", "deltaFocus")},
    "gate": _s(ERROR, null=True),
    "affectedGate": Field(("any",), level=PROBLEM, check=_affected_gate),
    "smoke": Field(("any",), level=PROBLEM, check=_smoke),
    # The command a new run worktree runs first (docs/proposals/dag-runner.md §3.6): optional, a string.
    "worktreeSetup": _s(PROBLEM, null=True),
    "testGlobs": _strings(WARNING),
    "build": Field(("map",), level=WARNING, keys={
        "concurrency": _POSITIVE, "maxTasks": _POSITIVE,
        # Minutes a delivery waits for the delivery lock (docs/SPEC.md §6.9; worktrees.delivery_wait).
        "deliveryWait": _POSITIVE_NUMBER,
        "batch": Field(("map",), keys={"tasks": _POSITIVE, "lines": _POSITIVE})}),
    "commits": Field(("map",), level=WARNING, section="commits", keys={
        "by": _s(PROBLEM, allowed=("user", "agent")),
        "push": _s(PROBLEM, allowed=("user", "agent")),
        "pushDefault": Field(("bool",), level=PROBLEM),
        "granularity": _s(allowed=("task", "proposal")),
        "since": _s()}),
    "retro": Field(("map",), level=WARNING, keys={"reworkDays": _POSITIVE, "escapedDays": _POSITIVE}),
    # How a run's work reaches its target (docs/SPEC.md §6.9; node-worktrees-and-delivery §3.1): every key
    # optional, absent meaning phase 2's behaviour; the combinations that can't work are `delivery_issues`'.
    "delivery": Field(("map",), level=PROBLEM, section="delivery", unknown=PROBLEM,
                      expect="a mapping {target?, unit?, via?, integrate?, queue?, autoMerge?, forge?}", keys={
                          "target": Field(("any",), check=_branch),
                          **{k: _s(allowed=v) for k, v in DELIVERY_VALUES.items()},
                          "autoMerge": Field(("bool",)),
                          "forge": _s(allowed=DELIVERY_FORGES)}),
    # The DAG runner's roles to runners (docs/proposals/dag-runner.md §3.3 "Mapping"): the types here; which
    # runners and roles exist, and whether a runner meets its roles, are `runners.problems`'.
    "runners": Field(("map",), level=PROBLEM, section="runners", expect="a mapping {default, roles, <runner>}", keys={
        "default": Field(("map",), required=("runner",), expect="a mapping {runner, model?, billing?}",
                         keys={"runner": _s(), "model": _s(), "billing": _s(allowed=BILLING)}),
        "roles": Field(("map",), expect="a mapping of roles to {runner, model?, effort?}",
                       values=Field(("map",), required=("runner",), expect="a mapping {runner, model?, effort?}",
                                    keys={"runner": _s(), "model": _s(), "effort": _s()}))},
        values=Field(("map",), expect="a mapping {billing}", keys={"billing": _s(allowed=BILLING)})),
    "run": Field(("map",), level=PROBLEM, section="runners", expect="a mapping {idle, ceilingFactor, ceilingFallback}",
                 keys={"idle": _POSITIVE_NUMBER, "ceilingFactor": _POSITIVE_NUMBER, "ceilingFallback": _POSITIVE_NUMBER}),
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


def delivery_settings(settings) -> dict:
    """The delivery in effect from the project settings: each key of `delivery:` that is valid, else phase 2's
    behaviour (`DELIVERY_DEFAULTS`; `target` None meaning the branch the primary worktree has checked out).
    A malformed value falls back, as the other settings' readers do (`discipline check` fails on it)."""
    out = dict(DELIVERY_DEFAULTS)
    d = settings.get("delivery") if isinstance(settings, dict) else None
    if not isinstance(d, dict):
        return out
    if not _branch(d.get("target"), "", ("delivery", "target"), d):
        out["target"] = d["target"]
    for key, allowed in DELIVERY_VALUES.items():
        if isinstance(d.get(key), str) and d[key] in allowed:
            out[key] = d[key]
    if isinstance(d.get("autoMerge"), bool):
        out["autoMerge"] = d["autoMerge"]
    return out


def delivery_forge(settings) -> str:
    """`delivery.forge` from the project settings: `github` or `gitlab`, else "" (absent or malformed; `discipline
    check` fails on a malformed one), the forge of a remote whose host is neither github.com nor gitlab.com."""
    d = settings.get("delivery") if isinstance(settings, dict) else None
    value = d.get("forge") if isinstance(d, dict) else None
    return value if isinstance(value, str) and value in DELIVERY_FORGES else ""


def _remotes(root: Path) -> list[str]:
    """The git remotes of the repository at `root`; [] when there are none, or it isn't one."""
    try:
        done = subprocess.run(["git", "remote"], cwd=root, capture_output=True, text=True, check=False)
    except OSError:
        return []
    return done.stdout.split() if done.returncode == 0 else []


def delivery_issues(value, source: str, lines: dict | None = None, root: Path | str | None = None) -> list[Issue]:
    """What `discipline check` says of the project settings' `delivery:` past its schema: a PROBLEM, one line
    each, for a combination that can't work (`queue: merge-queue` without `via: pr`; `integrate: squash`
    without `unit: proposal`, assumed 2027-01-01, docs/assumptions/node-worktrees-and-delivery.md; `via: pr`
    with no git remote), and a WARNING when `delivery.unit` and `commits.granularity` disagree, naming both
    (`delivery.unit` decides), and when `queue: merge-queue` with `via: pr` has `autoMerge` off (docs/SPEC.md §6.9
    "Merge queues": the request enters the queue only through auto-merge, so a person enqueues it). Nothing without a `delivery:` block; a value the schema refuses is left to it."""
    d = value.get("delivery") if isinstance(value, dict) else None
    if not isinstance(d, dict):
        return []
    w = _Walk(source, lines or {}, "")
    eff = delivery_settings(value)
    via_refused = "via" in d and d["via"] != eff["via"]  # the schema reports it; no second line about it
    if d.get("queue") == "merge-queue" and eff["via"] != "pr" and not via_refused:
        w.add(PROBLEM, "delivery", ("delivery", "queue"),
              f"`delivery.queue` in {w.where(('delivery', 'queue'))} is merge-queue but `delivery.via` is "
              f"{eff['via']}: a merge queue takes pull requests, so it needs `via: pr`")
    unit_refused = "unit" in d and d["unit"] != eff["unit"]  # likewise
    if d.get("integrate") == "squash" and eff["unit"] != "proposal" and not unit_refused:
        w.add(PROBLEM, "delivery", ("delivery", "integrate"),
              f"`delivery.integrate` in {w.where(('delivery', 'integrate'))} is squash but `delivery.unit` is "
              f"{eff['unit']}: squash lands a proposal's branch, so it needs `unit: proposal` (or use `integrate: "
              "merge` or `rebase`)")
    auto_refused = "autoMerge" in d and d["autoMerge"] != eff["autoMerge"]  # likewise
    if d.get("queue") == "merge-queue" and eff["via"] == "pr" and not eff["autoMerge"] and not auto_refused:
        # Named by the file alone, as docs/SPEC.md §6.9 "Merge queues" words the warning.
        w.add(WARNING, "delivery", ("delivery", "queue"),
              f"`delivery.queue` in {w.source} is merge-queue but `delivery.autoMerge` is off: a run's pull or merge "
              "request then waits for a person to add it to the merge queue (GitLab: the merge train); set "
              "`delivery.autoMerge: true` to let it enter once its checks pass")
    if d.get("via") == "pr" and not _remotes(_root(root)):
        w.add(PROBLEM, "delivery", ("delivery", "via"),
              f"`delivery.via` in {w.where(('delivery', 'via'))} is pr but the repository has no git remote: a pull "
              "request needs one to push to (add it with `git remote add`, or use `via: merge`)")
    c = value.get("commits")
    granularity = c.get("granularity") if isinstance(c, dict) else None
    unit = d.get("unit")
    if unit in UNIT_GRANULARITY and granularity in UNIT_GRANULARITY.values() and UNIT_GRANULARITY[unit] != granularity:
        w.add(WARNING, "delivery", ("delivery", "unit"),
              f"`delivery.unit` in {w.where(('delivery', 'unit'))} is {unit} but `commits.granularity` is "
              f"{granularity}: `delivery.unit` decides how work is delivered (granularity {UNIT_GRANULARITY[unit]}); "
              f"set `commits.granularity: {UNIT_GRANULARITY[unit]}` to match, or change `delivery.unit`")
    return w.out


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
    out.issues += [Issue(PROBLEM, "layout", m) for m in paths.both_places(base)]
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
        if name == "project":
            out.issues += delivery_issues(value, found[1], lines, base)
    return out


# ---------------------------------------------------------------- migration

COMMENT = "_comment"  # the older JSON files' comments: a string, or a list of strings one line each
_WRAP = 100  # columns a migrated comment is wrapped to


def _comment_text(value, indent: int) -> str:
    """A `_comment` value as the lines of a YAML comment: each string (each item of a list) wrapped to
    `_WRAP` columns at `indent`; anything else as its JSON."""
    import textwrap  # noqa: PLC0415  (only the migration needs it)
    items = value if isinstance(value, list) else [value]
    width = max(40, _WRAP - indent - 2)
    out: list[str] = []
    for item in items:
        text = item if isinstance(item, str) else json.dumps(item)
        out += textwrap.wrap(text, width, break_long_words=False, break_on_hyphens=False) or [""]
    return "\n".join(out)


def _uncommented(value, path_: tuple, comments: dict):
    """`value` without its `_comment` keys (at every depth), each one's text put in `comments` under the
    path of the mapping that held it."""
    if isinstance(value, dict):
        if COMMENT in value:
            comments[path_] = _comment_text(value[COMMENT], 2 * len(path_))
        return {k: _uncommented(v, (*path_, k), comments) for k, v in value.items() if k != COMMENT}
    if isinstance(value, list):
        return [_uncommented(v, (*path_, n), comments) for n, v in enumerate(value)]
    return value


def template_file(name: str) -> Path | None:
    """The plugin's bootstrap template of config `name` (its YAML file), None when the plugin has none."""
    from . import init  # noqa: PLC0415  (init imports this module)
    for yaml_rel in (_pair(b)[0] for b in PLACES[name]):  # wherever init writes it
        for src, dst in init.MAPPING:
            if src.endswith("/") and yaml_rel.startswith(dst):
                file = init.templates() / (src + yaml_rel[len(dst):])
                return file if file.is_file() else None
    return None


def template_comments(text: str, source: str = "<template>") -> dict[tuple, str]:
    """The comment written directly before each mapping key of a YAML text (no blank line between, at
    the key's indentation), by key path; keys inside lists are left out (a project's list items aren't
    the template's). The comment at the top of the file, apart from the first key by a blank line, is
    not a key's."""
    parser = yamlconf._Parser(text, source)  # noqa: SLF001  (the key positions only the parser knows)
    parser.document()
    out: dict[tuple, str] = {}
    for path_, (line, col, _after) in parser.keys.items():
        if not path_ or not all(isinstance(k, str) for k in path_):
            continue
        above: list[str] = []
        i = line - 1
        while i >= 0:
            raw = parser.raw[i]
            stripped = raw.lstrip(" ")
            if not stripped.startswith("#") or len(raw) - len(stripped) != col:
                break
            above.append(stripped[1:].removeprefix(" ").rstrip())
            i -= 1
        if above:
            out[path_] = "\n".join(reversed(above))
    return out


def _keys_of(value, path_: tuple = ()):
    """The paths of `value`'s mapping keys reached through mappings only."""
    if isinstance(value, dict):
        for k, v in value.items():
            yield (*path_, k)
            yield from _keys_of(v, (*path_, k))


def _spaced(text: str, header: int) -> str:
    """`dumps`' text laid out as the templates are: a blank line after the comment at the top (its first
    `header` lines) and, when any top-level key has a comment, between the top-level keys (a key's
    comment goes with it)."""
    lines = text.split("\n")
    body = lines[header:]
    out = lines[:header] + ([""] if header and body and body[0] else [])
    spaced = any(line.startswith("#") for line in body)
    for line in body:
        top = line[:1] not in ("", " ", "-")
        if spaced and top and out and out[-1] and not out[-1].startswith("#"):
            out.append("")
        out.append(line)
    return "\n".join(out)


def to_yaml(value, template: str | None = None) -> tuple[object, str]:
    """(the value without its `_comment` keys, its YAML text) for a config's older JSON value: the
    top-level `_comment` the comment at the top, deeper ones a comment before their mapping, and the
    template's (`template`, its YAML text) comment before each key the value has."""
    comments: dict[tuple, str] = {}
    plain = _uncommented(value, (), comments)
    if template:
        keys = set(_keys_of(plain))
        for path_, text in template_comments(template).items():
            if path_ in keys:
                comments[path_] = f"{text}\n{comments[path_]}" if path_ in comments else text
    header = len(comments[()].split("\n")) if () in comments else 0
    return plain, _spaced(yamlconf.dumps(plain, comments), header)


def _committed(root: Path, rel_path: str) -> bool:
    """Whether git has `rel_path` as it is in the working tree, in HEAD."""
    blob = _blob("HEAD", rel_path, root)
    try:
        return blob is not None and blob == (root / rel_path).read_bytes()
    except OSError:
        return False


def migrate(root: Path | str | None = None, dry_run: bool = False, show=print) -> int:
    """`discipline config migrate`: each config that has only its JSON file gets its YAML file, written by
    `to_yaml`, checked to load (schema included) to the same value as the JSON (`_comment` keys aside), and
    only then its JSON file deleted. One line per file through `show`. 0 when every config was migrated or
    already YAML, 1 otherwise; `dry_run` says what it would write and delete, and changes nothing."""
    base = _root(root)
    ok, any_found = True, False
    for name in CONFIGS:
        yaml_rel, json_rel = names(name, base)
        has_yaml, has_json = (base / yaml_rel).is_file(), (base / json_rel).is_file()
        if not has_json:
            if has_yaml:
                any_found = True
                show(f"{yaml_rel}: already YAML, left as it is")
            continue
        any_found = True
        if has_yaml:
            ok = False
            show(f"kept {json_rel}: {_both(yaml_rel, json_rel)}; nothing written")
            continue
        try:
            value = _finish(name, (base / json_rel).read_text(encoding="utf-8"), json_rel, validate=True)
            tpl = template_file(name)
            plain, text = to_yaml(value, tpl.read_text(encoding="utf-8") if tpl else None)
            back = _finish(name, text, yaml_rel, validate=True)
            if not yamlconf._same(back, plain):  # noqa: SLF001  (the one comparison of loaded values)
                raise ConfigError(f"{yaml_rel} would not load to the value of {json_rel}", yaml_rel)
        except (ConfigError, OSError, UnicodeDecodeError, yamlconf.YamlError) as e:
            ok = False
            show(f"kept {json_rel}: {e}; nothing written")
            continue
        if dry_run:
            show(f"would write {yaml_rel} (the value of {json_rel}):")
            show("\n".join(f"    {line}" if line else "" for line in text.rstrip("\n").split("\n")))
            show(f"would delete {json_rel}")
            continue
        committed = _committed(base, json_rel)
        (base / yaml_rel).write_text(text, encoding="utf-8")
        try:
            same = yamlconf._same(load_file(name, base / yaml_rel), plain)  # noqa: SLF001  (as above)
        except ConfigError:
            same = False
        if not same:
            (base / yaml_rel).unlink()
            ok = False
            show(f"kept {json_rel}: {yaml_rel} did not read back as written; removed it, nothing changed")
            continue
        (base / json_rel).unlink()
        show(f"wrote {yaml_rel} (the value of {json_rel})")
        show(f"deleted {json_rel} " + ("(git still has it)" if committed else
                                       "(it wasn't committed as it was: git doesn't have it; its value is in "
                                       f"{yaml_rel})"))
    if not any_found:
        show("no config files: nothing to migrate")
    return 0 if ok else 1


CONFIG_HELP = """The config files people edit (.agents/profile.yaml, .discipline/project.yaml,
.discipline/units.yaml; before 0.9 .claude/review/project.yaml and .claude/review/units.yaml).

    discipline config migrate [--dry-run]

migrate: each config that has only its older JSON file gets its YAML file, with the same value (checked,
schema included, before anything is deleted); its `_comment` keys become comments, and the template's
comment is added before each key the file has. Then the JSON file is deleted, and the command says so,
and whether git still has it (only when it was committed as it is). A config already in YAML is left
alone; one with both files is an error, with nothing written. --dry-run prints what it would write and
delete, and changes nothing. Exit 0 when every config was migrated or already YAML, 1 otherwise."""


def main(argv: list[str] | None = None) -> int:
    import argparse  # noqa: PLC0415  (only the command needs it)
    p = argparse.ArgumentParser(prog="discipline config", description=CONFIG_HELP,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("cmd", choices=["migrate"])
    p.add_argument("--dry-run", action="store_true", help="print what it would write and delete; change nothing")
    a = p.parse_args(argv)
    return migrate(dry_run=a.dry_run)
