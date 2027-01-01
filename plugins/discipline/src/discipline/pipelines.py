"""The pipeline files: what the DAG runner executes, the build and the review
pipelines, as files anyone can read (docs/SPEC.md §6.9 "Pipeline files"; docs/proposals/dag-runner.md §3.7, §3.4 for what the stages do).

    discipline pipelines show [build|review]     the pipeline in effect, and where it came from
    discipline pipelines init                    write the defaults into .discipline/pipelines/, filled
                                                 from the project's settings; never overwrites a file
    discipline pipelines diff --default [build|review]
                                                 a unified diff of the project's copy against the default

A pipeline is `.discipline/pipelines/<name>.yaml` in the project, else the plugin's default
(`pipelines/<name>.yaml` beside this module), read with the plugin's YAML subset (`yamlconf`): `version: 1`,
then `stages`, a list of mappings, each with a `kind` from the pipeline's fixed set, its `role` and
`readOnly` where an agent does it, `concurrency`, `idle` (minutes) and its bounds. The fixed rules
(`rules`) are checked by `discipline check` and when a run starts; a copy may drop the optional stages,
reorder stages that don't depend on each other and tune the numbers.
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

from . import config, runners, yamlconf

NAMES = ("build", "review")
VERSION = 1
DEFAULTS = Path(__file__).with_name("pipelines")
FOLDER = Path(".discipline") / "pipelines"

# The stage kinds of each pipeline, in the order the loops run them (dag-runner §3.4).
KINDS: dict[str, tuple[str, ...]] = {
    "build": ("answers", "slice", "pending", "plan", "build", "verify", "repair", "review", "commit",
              "batch-repair", "deliver", "push", "record"),
    "review": ("plan", "review", "verify", "second-verify", "touched", "fix", "delta", "record"),
}
# The stages a copy may drop: `answers`, and `push` (which runs only when `commits.push` is `agent`).
OPTIONAL: dict[str, tuple[str, ...]] = {"build": ("answers", "push"), "review": ()}
# The role of each stage an agent does (`discipline prompt <role>`); the other stages are the CLI's.
ROLE_OF: dict[str, dict[str, str]] = {
    "build": {"answers": "answers", "slice": "slicer", "build": "builder", "repair": "repairer",
              "batch-repair": "batch-repairer"},
    "review": {"review": "reviewer", "verify": "skeptic", "second-verify": "second-verifier", "fix": "fixer",
               "delta": "delta-reviewer"},
}
# The roles that write; the read-only ones are the runners' (`runners.READ_ONLY_ROLES`).
WRITING_ROLES = ("builder", "repairer", "batch-repairer", "fixer", "slicer", "answers")
# What each stage must come after, when both are there: the dependencies; stages not ordered by them are
# independent, and a copy may reorder them.
AFTER: dict[str, dict[str, tuple[str, ...]]] = {
    "build": {"slice": ("answers",), "pending": ("answers",), "plan": ("answers", "slice", "pending"),
              "build": ("plan",), "verify": ("build",), "repair": ("verify",), "review": ("verify", "repair"),
              "commit": ("verify", "review", "repair"), "batch-repair": ("commit",),
              "deliver": ("commit", "batch-repair"), "push": ("deliver",),
              "record": ("answers", "slice", "pending", "plan", "build", "verify", "repair", "review", "commit",
                         "batch-repair", "deliver", "push")},
    "review": {"review": ("plan",), "verify": ("review",), "second-verify": ("verify",),
               "touched": ("review", "verify", "second-verify"), "fix": ("touched",), "delta": ("fix",),
               "record": ("plan", "review", "verify", "second-verify", "touched", "fix", "delta")},
}
# The keys each stage may have, past `kind`: (type check, what it must be in words).
_POS_INT = (lambda v: isinstance(v, int) and not isinstance(v, bool) and v >= 1, "a whole number of at least 1")
_NAT_INT = (lambda v: isinstance(v, int) and not isinstance(v, bool) and v >= 0, "a whole number of at least 0")
_POS_NUM = (lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and 0 < v < float("inf"),
            "a positive number (minutes)")
_BOOL = (lambda v: isinstance(v, bool), "true or false")
_STR = (lambda v: isinstance(v, str), "a string")
_MAP = (lambda v: isinstance(v, dict), "a mapping {tasks, lines?}")
_BRANCH = (lambda v: isinstance(v, str) and bool(v.strip()), "a branch name (a string that isn't empty)")


def _one_of(values: tuple) -> tuple:
    return (lambda v: isinstance(v, str) and v in values, " or ".join(values))


COMMON_KEYS = {"concurrency": _POS_INT, "idle": _POS_NUM}
# The deliver stage's keys: the settings' `delivery:` (config.DELIVERY_VALUES), filled from them (`_fills`).
DELIVER_KEYS = {"target": _BRANCH, **{k: _one_of(v) for k, v in config.DELIVERY_VALUES.items()}, "autoMerge": _BOOL}
AGENT_KEYS = {"role": _STR, "readOnly": _BOOL}
STAGE_KEYS: dict[str, dict[str, dict]] = {
    "build": {"slice": {"proposals": _STR}, "plan": {"proposals": _STR, "maxTasks": _POS_INT, "batch": _MAP},
              "repair": {"repairs": _NAT_INT}, "batch-repair": {"repairs": _NAT_INT}, "deliver": DELIVER_KEYS},
    "review": {"plan": {"maxUnits": _POS_INT}, "delta": {"maxDelta": _NAT_INT}},
}
BATCH_KEYS = {"tasks": _POS_INT, "lines": _POS_INT}
# The proposals a pipeline builds: only accepted ones (the `proposals` of the stages that pick them).
ACCEPTED = "accepted"


class PipelineError(ValueError):
    """A pipeline file that can't be read: it doesn't parse, or isn't a pipeline at all."""


@dataclass
class Pipeline:
    """A pipeline in effect: its `name`, its `value` (the parsed file), where it came from (`source`, a path
    relative to the project for its copy, the plugin's file otherwise), whether it is the plugin's
    default (`default`), its `text` and its `lines` by key path (for messages)."""
    name: str
    value: object
    source: str
    default: bool
    text: str
    lines: dict = field(default_factory=dict)

    @property
    def hash(self) -> str:
        return digest(self.value)

    def where(self) -> str:
        """Where it came from, in a line: the project's copy, or the default and why."""
        if self.default:
            return (f"the plugin's default ({self.source}): {FOLDER.as_posix()}/{self.name}.yaml is missing "
                    "(`discipline pipelines init` writes it)")
        return self.source


def digest(value) -> str:
    """The pipeline's hash: SHA-256 of its canonical JSON (keys sorted, no spaces), for a run's evidence."""
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _check_name(name: str) -> None:
    if name not in NAMES:
        raise PipelineError(f"no pipeline named {name!r} (pipelines: {', '.join(NAMES)})")


def default_file(name: str) -> Path:
    _check_name(name)
    return DEFAULTS / f"{name}.yaml"


def project_file(name: str, root: Path | str) -> Path:
    _check_name(name)
    return Path(root) / FOLDER / f"{name}.yaml"


def parse(text: str, source: str) -> tuple[object, dict]:
    """A pipeline file's value and its lines by key path; PipelineError naming the file and the line."""
    try:
        return yamlconf.loads_with_lines(text, source)
    except yamlconf.YamlError as e:
        raise PipelineError(str(e)) from e


def load(name: str, root: Path | str) -> Pipeline:
    """The pipeline `name` in effect for the project at `root`: its copy in `.discipline/pipelines/`, else
    the plugin's default. PipelineError when the file doesn't parse (the fixed rules are `rules`')."""
    own = project_file(name, root)
    if own.is_file():
        text, source, is_default = _read_own(name, root), (FOLDER / f"{name}.yaml").as_posix(), False
    else:
        text, source, is_default = yamlconf.read_file(default_file(name)), _plugin_source(name), True
    value, lines = parse(text, source)
    return Pipeline(name, value, source, is_default, text, lines)


def _read_own(name: str, root: Path | str) -> str:
    """The text of the project's copy of `name`; PipelineError naming the file when it can't be read or isn't
    UTF-8 text (so `discipline check` reports it rather than ending in a traceback, as `config._read` does)."""
    try:
        return yamlconf.read_file(project_file(name, root))
    except (OSError, UnicodeDecodeError) as e:
        raise PipelineError(f"{(FOLDER / f'{name}.yaml').as_posix()}: unreadable: {e}") from e


def _plugin_source(name: str) -> str:
    return f"src/discipline/pipelines/{name}.yaml"


def settings(root: Path | str) -> dict:
    """The project settings (`config`), {} when there are none or they can't be read (`discipline check`
    reports those)."""
    try:
        value = config.load("project", root, default={}, validate=False)
    except config.ConfigError:
        return {}
    return value if isinstance(value, dict) else {}


# ---- the fixed rules ------------------------------------------------------------------------------------


@dataclass
class Findings:
    """What `rules` finds: `problems` (a fixed rule broken: the run refuses the pipeline, `discipline check`
    fails) and `warnings` (keys the pipeline doesn't read)."""
    problems: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _shown(value) -> str:
    if isinstance(value, list):
        return "a list"
    if isinstance(value, dict):
        return "a mapping"
    try:
        return json.dumps(value, allow_nan=False)
    except ValueError:  # nan and inf are no JSON
        return repr(value)


def rules(name: str, value, settings_value: dict | None = None, source: str = "", lines: dict | None = None) -> Findings:
    """The fixed rules on the pipeline `name`'s `value`, each broken one a line in `problems`: an unknown
    version or stage kind; a stage twice, a required one missing (`verify`, the full gate, before a commit
    among them) or before a stage it depends on (`commit` before `verify` or `review`); a value of the wrong
    type; a stage's role not its kind's, a writing role marked read-only or a read-only role given write;
    a stage that would pick proposals that aren't accepted; a role its runner can't do (`runners.plan`
    under `settings_value`). A key the pipeline doesn't read is a warning."""
    _check_name(name)
    lines = lines or {}
    out = Findings()

    def at(path: tuple) -> str:
        p = tuple(path)
        while p and p not in lines:
            p = p[:-1]
        n = lines.get(p)
        return f"{source}:{n}" if source and n else (source or f"the {name} pipeline")

    def problem(path: tuple, message: str) -> None:
        out.problems.append(f"{at(path)}: {message}")

    if not isinstance(value, dict):
        problem((), f"a pipeline is a mapping {{version, stages}}, not {_shown(value)}")
        return out
    if value.get("version") != VERSION or isinstance(value.get("version"), bool):
        shown = "missing" if "version" not in value else _shown(value["version"])
        problem(("version",), f"`version` must be {VERSION}, not {shown}: this discipline reads version {VERSION}")
    unknown_top = [k for k in value if k not in ("version", "stages") and not str(k).startswith("_")]
    if unknown_top:
        out.warnings.append(f"{at((unknown_top[0],))}: unknown keys {', '.join(map(str, unknown_top))}: not read "
                            "by the pipeline (misspelt? a key starting with `_` is a comment)")
    stages = value.get("stages")
    if not isinstance(stages, list):
        problem(("stages",), f"`stages` must be a list of stages, not {'missing' if 'stages' not in value else _shown(stages)}")
        return out
    if not stages:
        problem(("stages",), "`stages` is empty: a pipeline needs its stages")
        return out
    kinds, order = KINDS[name], []
    roles_used: list[tuple[str, tuple]] = []
    for i, stage in enumerate(stages):
        path = ("stages", i)
        if not isinstance(stage, dict):
            problem(path, f"`stages[{i}]` must be a mapping with its `kind`, not {_shown(stage)}")
            continue
        kind = stage.get("kind")
        if not isinstance(kind, str) or kind not in kinds:
            what = "missing" if "kind" not in stage else repr(kind) if isinstance(kind, str) else _shown(kind)
            problem((*path, "kind"), f"`stages[{i}].kind` is {what}: the {name} pipeline's stage kinds are "
                                     f"{', '.join(kinds)}")
            continue
        if kind in order:
            problem((*path, "kind"), f"the stage `{kind}` is there twice: each stage once")
            continue
        order.append(kind)
        allowed = {**COMMON_KEYS, **STAGE_KEYS[name].get(kind, {})}
        role_of = ROLE_OF[name].get(kind)
        if role_of:
            allowed.update(AGENT_KEYS)
        unknown = []
        for key, v in stage.items():
            if key == "kind" or str(key).startswith("_"):
                continue
            if key not in allowed:
                if key in AGENT_KEYS:
                    problem((*path, key), f"the stage `{kind}` is the CLI's, not an agent's: it has no `{key}`")
                else:
                    unknown.append(key)
                continue
            ok, words = allowed[key]
            if not ok(v):
                problem((*path, key), f"`stages[{i}].{key}` ({kind}) must be {words}, not {_shown(v)}")
            elif key == "batch":
                for bk, bv in v.items():
                    if bk not in BATCH_KEYS:
                        unknown.append(f"batch.{bk}")
                    elif not BATCH_KEYS[bk][0](bv):
                        problem((*path, key, bk), f"`stages[{i}].batch.{bk}` must be {BATCH_KEYS[bk][1]}, not {_shown(bv)}")
            elif key == "proposals" and v != ACCEPTED:
                problem((*path, key), f"`stages[{i}].proposals` is {v!r}: a pipeline builds only accepted "
                                      f"proposals (write `{ACCEPTED}`)")
        if unknown:
            out.warnings.append(f"{at((*path, unknown[0].split('.')[0]))}: the stage `{kind}` has unknown keys "
                                f"{', '.join(map(str, unknown))}: not read by the pipeline (misspelt?)")
        if role_of:
            role = stage.get("role")
            if "role" not in stage:
                problem(path, f"the stage `{kind}` is an agent's: give its `role: {role_of}`")
            elif isinstance(role, str) and role != role_of:
                problem((*path, "role"), f"the stage `{kind}` is done by the role {role_of}, not {role!r}")
            read_only = stage.get("readOnly")
            if isinstance(read_only, bool):
                if read_only and role_of in WRITING_ROLES:
                    problem((*path, "readOnly"), f"the role {role_of} writes: it can't be marked read-only")
                if not read_only and role_of in runners.READ_ONLY_ROLES:
                    problem((*path, "readOnly"), f"the role {role_of} only reads: it can't be given write "
                                                 "(`readOnly: true`)")
            roles_used.append((role_of, (*path, "role") if "role" in stage else path))
    droppable = ", ".join(f"`{k}`" for k in OPTIONAL[name]) or "none"
    for kind in kinds:
        if kind in order or kind in OPTIONAL[name]:
            continue
        if name == "build" and kind == "verify":
            problem(("stages",), "no `verify` stage: the full gate must run before a commit")
        else:
            problem(("stages",), f"the stage `{kind}` is missing: of the {name} pipeline's stages, only "
                                 f"{droppable} may be dropped")
    for i, kind in enumerate(order):
        later = [p for p in AFTER[name].get(kind, ()) if p in order[i + 1:]]
        if later:
            idx = next(j for j, s in enumerate(stages) if isinstance(s, dict) and s.get("kind") == kind)
            problem(("stages", idx, "kind"), f"`{kind}` comes before {', '.join(f'`{p}`' for p in later)}: it must "
                                              "come after")
    for role, path in roles_used:  # task 04's resolution, at plan time: each role's runner can do it
        try:
            runners.plan([role], settings_value or {})
        except runners.RunnerError as e:
            for line in str(e).splitlines():
                problem(path, line)
    return out


def check(pipeline: Pipeline, settings_value: dict | None = None) -> Findings:
    """`rules` on a loaded pipeline."""
    return rules(pipeline.name, pipeline.value, settings_value, pipeline.source, pipeline.lines)


def problems(root: Path | str) -> tuple[list[str], list[str]]:
    """What `discipline check` reports of the project's pipeline files (only those that exist): (problems,
    warnings). A missing file is the default, which is the plugin's to keep right."""
    errs, warns = [], []
    s = None
    for name in NAMES:
        if not project_file(name, root).is_file():
            continue
        try:
            p = load(name, root)
        except PipelineError as e:
            errs.append(str(e))
            continue
        if s is None:
            s = settings(root)
        found = check(p, s)
        errs += found.problems
        warns += found.warnings + drift(name, p.value, s, p.source)
    return errs, warns


def _at(value, path: tuple):
    """The value at `path` (keys and list indexes) in `value`; `_MISSING` when there is none."""
    for key in path:
        if isinstance(key, int) and isinstance(value, list) and 0 <= key < len(value):
            value = value[key]
        elif isinstance(key, str) and isinstance(value, dict) and key in value:
            value = value[key]
        else:
            return _MISSING
    return value


_MISSING = object()


def drift(name: str, value, settings_value: dict, source: str = "") -> list[str]:
    """A warning for each value the project's copy of `name` holds where the default is filled from the build
    or delivery settings (`_fills`) and that differs from those settings now: `discipline run` reads the copy, so a later
    change to the settings doesn't reach it (a warning, not a failure)."""
    if not isinstance(value, dict):
        return []
    stage_list = value.get("stages") if isinstance(value.get("stages"), list) else []
    out = []
    for path, want, setting in _fills(name, value, settings_value or {}):
        have = _at(value, path)
        if have == want and type(have) is type(want):
            continue
        stage = stage_list[path[1]] if isinstance(path[1], int) and path[1] < len(stage_list) else {}
        kind = stage.get("kind") if isinstance(stage, dict) else "?"
        key = ".".join(map(str, path[2:]))
        shown = "missing" if have is _MISSING else _shown(have)
        out.append(f"{source or (FOLDER / f'{name}.yaml').as_posix()}: the {kind} stage's {key} is {shown} but the "
                   f"settings' {setting} is {_shown(want)}: `discipline run` reads this copy, not the settings "
                   f"(`discipline pipelines diff --default {name}` shows the difference; edit the copy, or delete it "
                   "and run `discipline pipelines init`)")
    return out


# ---- the defaults, filled from the settings --------------------------------------------------------------


def _positive_int(value) -> bool:
    return _POS_INT[0](value)


def _fills(name: str, value: dict, settings_value: dict) -> list[tuple[tuple, object, str]]:
    """The (key path, value, setting) edits that fill the default `value` of `name` from the project
    settings: `build.maxTasks` and `build.batch` into the plan stage, `build.concurrency` into the stages per
    task (build, verify, repair), and each key of `delivery:` the settings give into the deliver stage. A
    setting missing or malformed leaves the default (the settings' schema reports it), so a project without
    a `delivery:` block gets phase 2's deliver stage as it was. The review pipeline has no settings yet: its
    limits are the loop's defaults (8 units, 2 delta passes)."""
    if name != "build":
        return []
    b = settings_value.get("build") if isinstance(settings_value.get("build"), dict) else {}
    index = {s.get("kind"): i for i, s in enumerate(value.get("stages") or []) if isinstance(s, dict)}
    edits: list[tuple[tuple, object, str]] = []
    if "plan" in index:
        if _positive_int(b.get("maxTasks")):
            edits.append((("stages", index["plan"], "maxTasks"), b["maxTasks"], "build.maxTasks"))
        batch = b.get("batch") if isinstance(b.get("batch"), dict) else {}
        for key in ("tasks", "lines"):
            if _positive_int(batch.get(key)):
                edits.append((("stages", index["plan"], "batch", key), batch[key], f"build.batch.{key}"))
    if _positive_int(b.get("concurrency")):
        for kind in ("build", "verify", "repair"):
            if kind in index:
                edits.append((("stages", index[kind], "concurrency"), b["concurrency"], "build.concurrency"))
    d = settings_value.get("delivery") if isinstance(settings_value.get("delivery"), dict) else {}
    if "deliver" in index:
        for key, (ok, _words) in DELIVER_KEYS.items():
            if key in d and ok(d[key]):
                edits.append((("stages", index["deliver"], key), d[key], f"delivery.{key}"))
    return edits


def default_text(name: str, settings_value: dict | None = None) -> str:
    """The plugin's default for `name`, its comments kept, filled from the project settings (`_fills`)."""
    text = yamlconf.read_file(default_file(name))
    value = yamlconf.loads(text, _plugin_source(name))
    for path, v, _setting in _fills(name, value, settings_value or {}):
        text = yamlconf.set(text, path, v, _plugin_source(name))
    return text


def default_value(name: str, settings_value: dict | None = None):
    return yamlconf.loads(default_text(name, settings_value), _plugin_source(name))


def init(root: Path | str, show=print) -> int:
    """Write each default into `.discipline/pipelines/`, filled from the project settings; a file that
    exists is kept, and said so. 0."""
    s = settings(root)
    for name in NAMES:
        target = project_file(name, root)
        rel = (FOLDER / f"{name}.yaml").as_posix()
        if target.exists():
            show(f"kept {rel}: it exists (`discipline pipelines diff --default {name}` shows how it differs)")
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        yamlconf.write_file(target, default_text(name, s))
        show(f"wrote {rel}")
    return 0


def diff(name: str, root: Path | str) -> str:
    """A unified diff of the project's copy of `name` against the current default filled from the project
    settings; '' when they are the same, or when the project has no copy (the default is in effect)."""
    own = project_file(name, root)
    if not own.is_file():
        return ""
    rel = (FOLDER / f"{name}.yaml").as_posix()
    base = default_text(name, settings(root))
    mine = _read_own(name, root)
    return "".join(difflib.unified_diff(base.splitlines(keepends=True), mine.splitlines(keepends=True),
                                        fromfile=f"default/{name}.yaml", tofile=rel))


# ---- the command ----------------------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    from . import review  # noqa: PLC0415  (the project root, found when the command runs)
    p = argparse.ArgumentParser(prog="discipline pipelines", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sh = sub.add_parser("show", help="the pipeline in effect and where it came from")
    sh.add_argument("name", nargs="?", choices=NAMES)
    sub.add_parser("init", help="write the defaults into .discipline/pipelines/, never overwriting a file")
    df = sub.add_parser("diff", help="the project's copy against the current default")
    df.add_argument("--default", action="store_true", required=True, help="against the plugin's current default")
    df.add_argument("name", nargs="?", choices=NAMES)
    a = p.parse_args(argv)
    root = review.ROOT
    if a.cmd == "init":
        return init(root)
    names = (a.name,) if a.name else NAMES
    if a.cmd == "diff":
        rc = 0
        for name in names:
            if not project_file(name, root).is_file():
                print(f"{name}: no {FOLDER.as_posix()}/{name}.yaml: the default is in effect")
                continue
            try:
                d = diff(name, root)
            except PipelineError as e:
                print(f"discipline pipelines: {e}", file=sys.stderr)
                rc = 1
                continue
            print(d.rstrip("\n") if d else f"{name}: {FOLDER.as_posix()}/{name}.yaml is the default")
        return rc
    rc, s = 0, settings(root)
    for n, name in enumerate(names):
        try:
            pl = load(name, root)
        except PipelineError as e:
            print(f"discipline pipelines: {e}", file=sys.stderr)
            rc = 1
            continue
        found = check(pl, s)
        print(("\n" if n else "") + f"# {name}: {pl.where()}\n# hash {pl.hash}")
        print(pl.text.rstrip("\n"))
        for w in found.warnings:
            print(f"warning  {w}")
        for pr in found.problems:
            print(f"PROBLEM  {pr}")
        rc = rc or (1 if found.problems else 0)
    return rc
