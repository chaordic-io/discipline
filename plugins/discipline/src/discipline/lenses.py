#!/usr/bin/env python3
"""Choose the review lenses from the project profile (.agents/profile.yaml, or the older profile.json).

    discipline lenses show    # each lens, on or off, and why
    discipline lenses apply   # write the selection into the units config in use: .discipline/units.yaml,
                              # or units.yaml in the pre-0.9 review folder under .claude/ (or the older units.json)
    discipline lenses check   # exit 1 if the units and the profile disagree
    discipline lenses new NAME --why REASON [--checklist PATH] [--second-opinion]
                              # add a project's own lens: its checklist, profile entry and context section

The profile records what kind of product this is: its kinds, its languages, the interfaces that
separately built or released parts depend on, and how much performance matters. The rules in the
plugin's lens registry (lenses.yaml, next to this module) turn that into lenses, so reviewers run only
where they can find something: no localisation review for a product in one language, no contract
review without an interface. `overrides` adds or removes a lens by hand, with the reason written next
to it; `overrides.rules` replaces a built-in lens's rule: {lens: {when, why}}, `when` in the rule
language described above REGISTRY_FILE.

`customLenses` adds the project's own lenses next to the plugin's: {name: {checklist, why,
secondOpinion?, when?}}. The checklist is a file in the repository, written like the plugin's (by default
`.claude/agents/<name>-reviewer.md`, so it also works as a project agent by hand). A custom lens is on
while it is declared, or with a `when` rule while that holds; `overrides.remove` turns it off like any other. With `secondOpinion`, a refuted
critical/high finding of the lens gets a second verifier, as security and supply-chain findings do.
Editing a custom checklist does not re-queue earlier reviews; `discipline review requeue` does.

Re-run `apply` whenever the profile changes (a second language, a public API, a mobile client).
`apply` only edits the `lenses` map, the units' lens lists and their `context`; it never adds a lens
to a unit, because only you know where a newly enabled lens applies. A YAML file is edited in place:
only those values' lines change, the rest (comments included) stays byte for byte, and where a value
can't be edited so (a comment inside it) nothing is written and the line is named. An older JSON file
is written as JSON, as before.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from . import ai_evals, config, frontmatter, plugin, review, spec_rules, yamlconf

ROOT = review.ROOT

KINDS = {
    "web-app": "an application used in a browser",
    "mobile-app": "an iOS or Android app",
    "desktop-app": "an installed desktop application",
    "internal-tool": "an application for the organisation's own staff",
    "static-site": "a static or mostly static website (marketing, docs)",
    "public-api": "an API offered to third parties",
    "backend-service": "a service consumed by the organisation's own clients or services",
    "library": "a package other code depends on",
    "cli": "a command-line tool",
    "data-pipeline": "batch or streaming data processing, ML",
}
INTERFACES = {
    "frontend-backend": "a browser client and its backend, built from the same repository or not",
    "mobile-backend": "a mobile app and its backend; old app versions stay in use",
    "public-api": "an API third parties integrate with",
    "service-to-service": "APIs, events or queues between the organisation's own services",
    "published-library": "the public exports of a published package",
}

PERFORMANCE = {
    "critical": "latency or throughput budgets are part of the product",
    "normal": "it must stay fast at the expected sizes",
    "minor": "small data, few users, or nothing on a hot path",
}

# A custom lens name: it becomes a status column, a CLI argument and a review-context heading.
LENS_NAME = re.compile(r"^[a-z][a-z0-9]*(-[a-z0-9]+)*$")

# The template's placeholder, spelled so that `discipline init` doesn't list this file as still to adapt.
PLACEHOLDER = "<" + "PROJECT>"


class ProfileError(ValueError):
    pass


# The lens registry (lenses.yaml, shipped inside the package, read with `yamlconf`; the plugin's own file, so
# there is no JSON fallback): the built-in lenses and the rules that turn
# them on, as data. A rule ("when") is one of:
#   "always"
#   {"nonEmpty": FIELD}                  a list field has an entry
#   {"notEqual": [FIELD, VALUE]}         a single-valued field is not VALUE
#   {"intersects": [FIELD, SET]}         a list field has an entry in SET (a set name in "sets", or a list)
#   {"countAbove": [FIELD, N]}           a list field has more than N entries
#   {"allOf": [RULE, ...]}               every rule holds
# over the profile's fields below. A lens has "cases", [{when, on, why}, ...]: the first whose rule holds
# decides it, and the last is "always", so every profile gets an answer. A built-in reason may name the
# profile's values: {field} (a list joined with ", "), {field.count}, {field.about} (the value's
# description) and {field&SET} (the list's entries in SET, sorted). Decision:
# docs/decisions/2026-12-28-the-lens-rules-are-a-small-json-rule-language-in-a-registry.md.
REGISTRY_FILE = Path(__file__).with_name("lenses.yaml")

# The profile fields a rule may read: whether each holds a list, and its allowed values (None: any).
FIELDS: dict[str, tuple[bool, object]] = {
    "kinds": (True, KINDS),
    "interfaces": (True, INTERFACES),
    "languages": (True, None),
    "ai": (True, ai_evals.MODES),
    "performance": (False, PERFORMANCE),
}
OPERATORS = ("always", "nonEmpty", "notEqual", "intersects", "countAbove", "allOf")
PLACEHOLDER_RE = re.compile(r"\{([^{}]*)\}")


@dataclass(frozen=True)
class Case:
    when: object
    on: bool
    why: str


@dataclass(frozen=True)
class Lens:
    name: str
    checklist: str
    cases: tuple[Case, ...]
    second_opinion: bool = False


@dataclass(frozen=True)
class Registry:
    sets: dict
    lenses: tuple[Lens, ...]


def _field_problems(field, where: str, want_list: bool | None = None) -> list[str]:
    if not isinstance(field, str) or field not in FIELDS:
        return [f"{where}: unknown field {field!r} (one of {', '.join(FIELDS)})"]
    if want_list is not None and FIELDS[field][0] != want_list:
        return [f"{where}: {field} is {'a list' if FIELDS[field][0] else 'a single value'}"]
    return []


def rule_problems(rule, where: str, sets: dict) -> list[str]:
    """What is wrong with the rule `rule` ([] when it is well formed); `where` names the lens in each."""
    if rule == "always":
        return []
    if not isinstance(rule, dict) or len(rule) != 1:
        return [f"{where}: malformed rule {rule!r} (\"always\" or one operator: {{{', '.join(OPERATORS[1:])}}})"]
    (op, arg), = rule.items()
    if op not in OPERATORS[1:]:
        return [f"{where}: unknown operator {op!r} (one of {', '.join(OPERATORS)})"]
    if op == "nonEmpty":
        return _field_problems(arg, f"{where}.nonEmpty", want_list=True)
    if op == "allOf":
        if not isinstance(arg, list) or not arg:
            return [f"{where}.allOf: give a list of rules"]
        return [p for i, r in enumerate(arg) for p in rule_problems(r, f"{where}.allOf[{i}]", sets)]
    if not isinstance(arg, list) or len(arg) != 2:
        return [f"{where}.{op}: give [field, {'value' if op == 'notEqual' else 'set' if op == 'intersects' else 'n'}]"]
    field, value = arg
    problems = _field_problems(field, f"{where}.{op}", want_list=op != "notEqual")
    if problems:
        return problems
    allowed = FIELDS[field][1]
    if op == "notEqual":
        if not isinstance(value, str) or (allowed is not None and value not in allowed):
            return [f"{where}.notEqual: {value!r} is no value of {field}"]
    elif op == "countAbove":
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            return [f"{where}.countAbove: {value!r} is not a count (0 or more)"]
    else:
        values = sets.get(value) if isinstance(value, str) else value
        if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
            return [f"{where}.intersects: {value!r} is neither a set name ({', '.join(sets) or 'none'}) nor a list of values"]
        stray = [v for v in values if allowed is not None and v not in allowed]
        if stray:
            return [f"{where}.intersects: unknown values of {field} {stray}"]
    return []


def holds(rule, profile: dict, sets: dict) -> bool:
    """Whether the (well-formed) rule holds for the (valid) profile."""
    if rule == "always":
        return True
    (op, arg), = rule.items()
    if op == "nonEmpty":
        return bool(profile.get(arg))
    if op == "allOf":
        return all(holds(r, profile, sets) for r in arg)
    field, value = arg
    if op == "notEqual":
        return profile.get(field) != value
    if op == "countAbove":
        return len(profile.get(field) or []) > value
    values = sets[value] if isinstance(value, str) else value
    return bool(set(profile.get(field) or []) & set(values))


def _placeholder_problems(why: str, where: str, sets: dict) -> list[str]:
    problems = []
    for name in PLACEHOLDER_RE.findall(why):
        field, _, rest = name.partition("&")
        if rest:
            ok = field in FIELDS and FIELDS[field][0] and rest in sets
        else:
            field, _, part = name.partition(".")
            ok = field in FIELDS and (not part or (part == "count" and FIELDS[field][0])
                                      or (part == "about" and isinstance(FIELDS[field][1], dict) and not FIELDS[field][0]))
        if not ok:
            problems.append(f"{where}: unknown placeholder {{{name}}}")
    return problems


def _fill(why: str, profile: dict, sets: dict) -> str:
    def value(m: re.Match) -> str:
        name = m.group(1)
        field, _, rest = name.partition("&")
        if rest:
            return ", ".join(sorted(set(profile.get(field) or []) & set(sets[rest])))
        field, _, part = name.partition(".")
        v = profile.get(field, [] if FIELDS[field][0] else "")
        if part == "count":
            return str(len(v))
        if part == "about":
            return FIELDS[field][1].get(v, "")
        return ", ".join(v) if isinstance(v, list) else str(v)
    return PLACEHOLDER_RE.sub(value, why)


def parse_registry(data) -> Registry:
    """The registry from its loaded value (lenses.yaml); ValueError naming the lens for anything malformed."""
    if not isinstance(data, dict) or not isinstance(data.get("lenses"), list):
        raise ValueError("lens registry: give {sets, lenses: [...]}")
    sets = data.get("sets", {})
    if not isinstance(sets, dict) or not all(isinstance(v, list) and all(isinstance(x, str) for x in v) for v in sets.values()):
        raise ValueError("lens registry: sets must map a name to a list of values")
    problems, lenses, seen = [], [], set()
    for i, entry in enumerate(data["lenses"]):
        name = entry.get("name") if isinstance(entry, dict) else None
        where = f"lens {name}" if isinstance(name, str) else f"lens #{i}"
        if not isinstance(entry, dict) or not isinstance(name, str) or not LENS_NAME.match(name):
            problems.append(f"{where}: give a name (lowercase letters, digits and hyphens)")
            continue
        if name in seen:
            problems.append(f"{where}: listed twice")
        seen.add(name)
        stray = sorted(set(entry) - {"name", "checklist", "cases", "secondOpinion"})
        if stray:
            problems.append(f"{where}: unknown fields {stray}")
        if not isinstance(entry.get("checklist"), str) or not entry["checklist"].strip():
            problems.append(f"{where}: give its checklist file")
        if not isinstance(entry.get("secondOpinion", False), bool):
            problems.append(f"{where}: secondOpinion must be true or false")
        cases = entry.get("cases")
        if not isinstance(cases, list) or not cases:
            problems.append(f"{where}: give its cases, [{{when, on, why}}, ...]")
            continue
        parsed = []
        for j, case in enumerate(cases):
            at = f"{where} case {j + 1}"
            if not isinstance(case, dict) or set(case) != {"when", "on", "why"}:
                problems.append(f"{at}: give exactly {{when, on, why}}")
                continue
            problems.extend(rule_problems(case["when"], f"{at} when", sets))
            if not isinstance(case["on"], bool):
                problems.append(f"{at}: on must be true or false")
            if not isinstance(case["why"], str) or not case["why"].strip():
                problems.append(f"{at}: give the reason")
            else:
                problems.extend(_placeholder_problems(case["why"], f"{at} why", sets))
            parsed.append(Case(case["when"], case["on"], case["why"]))
        if not isinstance(cases[-1], dict) or cases[-1].get("when") != "always":
            problems.append(f"{where}: its last case must be \"always\", so every profile decides it")
        lenses.append(Lens(name, entry.get("checklist"), tuple(parsed), entry.get("secondOpinion", False)))
    if problems:
        raise ValueError("lens registry: " + "; ".join(problems))
    return Registry(sets, tuple(lenses))


def dump_registry(registry: Registry) -> dict:
    """The registry as its JSON value (parse_registry reads it back equal)."""
    def lens(l: Lens) -> dict:
        out = {"name": l.name, "checklist": l.checklist}
        if l.second_opinion:
            out["secondOpinion"] = True
        return {**out, "cases": [{"when": c.when, "on": c.on, "why": c.why} for c in l.cases]}
    return {"sets": registry.sets, "lenses": [lens(l) for l in registry.lenses]}


REGISTRY = parse_registry(yamlconf.loads(REGISTRY_FILE.read_text(encoding="utf-8"), "lenses.yaml"))

# Every lens the plugin knows, with its checklist (an agent in the plugin's agents/ folder, also usable
# by hand as `discipline:<name>`). The order is the column order of `discipline review status`.
CATALOGUE: dict[str, str] = {l.name: l.checklist for l in REGISTRY.lenses}

# Built-in lenses whose refuted critical/high findings get a second, independent verifier.
SECOND_OPINION = [l.name for l in REGISTRY.lenses if l.second_opinion]


def _decide_cases(cases, profile: dict, sets: dict) -> tuple[bool, str]:
    for case in cases:
        if holds(case.when, profile, sets):
            return case.on, _fill(case.why, profile, sets)
    raise AssertionError("the last case is always")  # parse_registry guarantees it


def load_profile(path: Path | None = None) -> dict:
    """The profile (`config.load("profile")`), or the file `path` (YAML, or JSON by its suffix); ProfileError
    when it is missing or unreadable, naming the file and, for YAML, the line."""
    try:
        return config.load("profile", ROOT) if path is None else config.load_file("profile", path)
    except config.ConfigError as e:
        raise ProfileError(str(e)) from e


def project_profile() -> dict:
    """This repository's profile, or {} when there is none yet or it can't be read."""
    try:
        return load_profile()
    except ProfileError:
        return {}


def custom(profile: dict) -> dict[str, dict]:
    """The profile's own lenses ({name: {checklist, why, secondOpinion?}}), as declared."""
    entries = profile.get("customLenses") or {}
    return entries if isinstance(entries, dict) else {}


def checklist_path(lens: str, profile: dict | None = None, where: str = "") -> Path:
    """The checklist file of a lens: the plugin's for a built-in lens, the repository's (as `profile`, the
    working tree's profile by default, names it) for a custom one. ProfileError for a lens `profile` doesn't
    know; `where` says which checks were asked, in that message."""
    if lens in CATALOGUE:
        return plugin.agent_file(CATALOGUE[lens])
    own = custom(project_profile() if profile is None else profile)
    entry = own.get(lens)
    if not isinstance(entry, dict) or not isinstance(entry.get("checklist"), str):
        raise ProfileError(f"unknown lens {lens}{where} (one of {', '.join([*CATALOGUE, *own])})")
    return ROOT / entry["checklist"]


def checklist_text(lens: str, tree: str = "") -> str:
    """The checklist of a lens as the checks of the git tree `tree` have it (the working tree's when ""):
    the plugin's for a built-in lens (the plugin isn't the project's to change); for a project lens, the
    file the profile in `tree` names (`checklist_path`), as `tree` has it (the working tree's profile when
    `tree` has none: `review.config_at`). ProfileError when the lens isn't known there or its checklist is
    missing."""
    profile = review.config_at(tree, "profile") if tree else project_profile()
    path = checklist_path(lens, profile, f" in the checks of {tree[:12]} (from before the change)" if tree else "")
    if lens in CATALOGUE:
        if not path.is_file():
            raise ProfileError(f"the checklist of lens {lens} is missing: {path}")
        return plugin.body(path)
    rel = path.relative_to(ROOT).as_posix()
    text = review.read_at(tree, rel)
    if text is None:
        where = f" in {tree[:12]} (the checks from before the change)" if tree else ""
        raise ProfileError(f"the checklist of lens {lens} is missing{where}: {rel}")
    return frontmatter.strip(text).lstrip("\n")


def second_opinion(profile: dict) -> list[str]:
    """The lenses whose refuted critical/high findings get a second verifier."""
    return SECOND_OPINION + [l for l, e in custom(profile).items() if isinstance(e, dict) and e.get("secondOpinion")]


def is_filled(profile: dict) -> bool:
    """False for the template as installed (placeholders, no kinds yet)."""
    return PLACEHOLDER not in json.dumps(profile) and bool(profile.get("kinds"))


# Names a custom lens may not take: its overlay (.agents/overlays/<name>.md) would also reach the builder's
# brief or a skill (see overlays.py).
RESERVED = ("builder",)


def plugin_skills() -> set[str]:
    """The plugin's skills (the folders of skills/ with a SKILL.md), whose names are overlay targets."""
    folder = plugin.root() / "skills"
    return {p.name for p in folder.iterdir() if (p / "SKILL.md").is_file()} if folder.is_dir() else set()


def validate(profile: dict, source: str | None = None, lines: dict | None = None, text: str = "") -> None:
    """ProfileError naming every problem of the profile: the types the profile schema gives (`config`,
    each with its file `source` and, from YAML, its line from `lines` and what to write from `text`:
    `config.where` gives the three, without them the file in use is named and no line), then the values:
    kinds, interfaces, performance and AI modes from the catalogues, the custom lenses' names, checklists
    and reasons, the rules, the overrides, `specRules` and `aiEvals`."""
    problems = config.type_problems("profile", profile, source, lines, text)
    if problems:
        raise ProfileError("; ".join(problems))

    def known(field: str, allowed, values) -> None:
        problems.extend(f"{field}: unknown value {v!r} (one of {', '.join(allowed)})" for v in values if v not in allowed)

    known("kinds", KINDS, profile.get("kinds", []))
    known("interfaces", INTERFACES, profile.get("interfaces", []))
    if not profile.get("languages", []) or not all(profile["languages"]):
        problems.append("languages must list at least one language the product's users read")
    if profile.get("performance") not in PERFORMANCE:
        problems.append(f"performance must be one of {', '.join(PERFORMANCE)}")
    own = profile.get("customLenses", {})
    for lens, entry in own.items():
        if lens in CATALOGUE:
            problems.append(f"customLenses: {lens!r} is a built-in lens (use overrides.add to turn it on)")
        elif not LENS_NAME.match(lens):
            problems.append(f"customLenses: {lens!r} is not a lens name (lowercase letters, digits and hyphens)")
        elif lens in RESERVED or lens in plugin_skills():
            reserved = ", ".join(sorted(set(RESERVED) | plugin_skills()))
            problems.append(f"customLenses: {lens!r} is the name of the builder brief or a plugin skill, so "
                            f".agents/overlays/{lens}.md would add to both; rename the lens (its key here, "
                            f"its checklist and its units in {config.rel('units', ROOT)}) to a name outside "
                            f"these reserved ones: {reserved}")
        checklist = entry.get("checklist")
        if not isinstance(checklist, str) or not checklist.strip() or checklist.startswith("/") or ".." in Path(checklist).parts:
            problems.append(f"customLenses.{lens}.checklist must be a repository-relative path")
        if not entry.get("why", "").strip():
            problems.append(f"customLenses.{lens}.why: give the reason")
        if "when" in entry:
            problems.extend(rule_problems(entry["when"], f"customLenses.{lens}.when", REGISTRY.sets))
    overrides = profile.get("overrides", {})
    rules = overrides.get("rules", {})
    for lens, entry in rules.items():
        if lens not in CATALOGUE:
            hint = f" (set customLenses.{lens}.when instead)" if lens in own else ""
            problems.append(f"overrides.rules: {lens!r} is no built-in lens{hint}")
            continue
        if "when" not in entry:
            problems.append(f"overrides.rules.{lens} must be {{when, why}}")
            continue
        problems.extend(rule_problems(entry["when"], f"overrides.rules.{lens}.when", REGISTRY.sets))
        if not entry.get("why", "").strip():
            problems.append(f"overrides.rules.{lens}.why: give the reason")
    for side in ("add", "remove"):
        for lens, reason in overrides.get(side, {}).items():
            if lens not in CATALOGUE and lens not in own:
                problems.append(f"overrides.{side}: unknown lens {lens!r}")
            if not reason.strip():
                problems.append(f"overrides.{side}.{lens}: give the reason")
    problems.extend(spec_rules.validate_config(profile.get("specRules")))
    if not all(d.strip("/") for d in profile.get("decisionsElsewhere", [])):
        problems.append("decisionsElsewhere must be a list of folders (repository-relative)")
    ai = profile.get("ai", [])
    problems.extend(f"ai: unknown mode {m!r} (one of {', '.join(ai_evals.MODES)}; [] for none)" for m in ai if m not in ai_evals.MODES)
    problems.extend(ai_evals.validate_config(profile.get("aiEvals"), ai))
    both = set(overrides.get("add", {})) & set(overrides.get("remove", {}))
    if both:
        problems.append(f"overrides both add and remove {sorted(both)}")
    if problems:
        raise ProfileError("; ".join(problems))


def decide(profile: dict) -> list[tuple[str, bool, str]]:
    """(lens, on, reason) for every lens in the catalogue, in catalogue order, then the profile's own
    lenses in the order they are declared: each built-in lens by its cases in the registry (or the
    profile's `overrides.rules`), each custom lens by its `when` (on without one), then `overrides.add`
    and `overrides.remove` win."""
    validate(profile)
    overrides = profile.get("overrides", {})
    rules, sets = overrides.get("rules", {}), REGISTRY.sets
    out: dict[str, tuple[bool, str]] = {}
    for lens in REGISTRY.lenses:
        if lens.name in rules:
            rule = rules[lens.name]
            on = holds(rule["when"], profile, sets)
            out[lens.name] = (on, f"project rule: {rule['why']}" + ("" if on else " (its rule does not hold)"))
        else:
            out[lens.name] = _decide_cases(lens.cases, profile, sets)

    own = custom(profile)
    for lens, entry in own.items():
        on = holds(entry.get("when", "always"), profile, sets)
        out[lens] = (on, f"custom: {entry['why']}" + ("" if on else " (its rule does not hold)"))

    for lens, reason in overrides.get("add", {}).items():
        out[lens] = (True, f"override: {reason}")
    for lens, reason in overrides.get("remove", {}).items():
        out[lens] = (False, f"override: {reason}")
    return [(lens, *out[lens]) for lens in [*CATALOGUE, *own]]


def selected(profile: dict) -> list[str]:
    """The lenses the profile turns on, in catalogue order."""
    return [lens for lens, on, _ in decide(profile) if on]


def names(units: dict) -> list[str]:
    """The lens names configured in the units (a list; older files had a {lens: path} map)."""
    return list(units.get("lenses") or [])


def apply(profile: dict, units: dict) -> tuple[dict, dict[str, list[str]], list[str]]:
    """The units with the profile's lenses: (new units, {unit: lenses removed}, enabled lenses no unit uses)."""
    lenses = selected(profile)
    removed: dict[str, list[str]] = {}
    new = {**units, "lenses": lenses, "units": []}
    for u in units["units"]:
        u = dict(u)
        gone = [l for l in u["lenses"] if l not in lenses]
        if gone:
            removed[u["id"]] = gone
        u["lenses"] = [l for l in u["lenses"] if l in lenses]
        if "context" in u:
            ctx = {l: p for l, p in u["context"].items() if l in u["lenses"]}
            if ctx:
                u["context"] = ctx
            else:
                del u["context"]
        new["units"].append(u)
    used = {l for u in new["units"] for l in u["lenses"]}
    return new, removed, [l for l in lenses if l not in used]


def check(profile: dict, units: dict) -> list[str]:
    """Problems that make the units (units.yaml) disagree with the profile (empty when they agree)."""
    want = selected(profile)
    problems = []
    if names(units) != want:
        problems.append(f"{config.path('units', ROOT).name} lenses {names(units)} != profile {want} (run `discipline lenses apply`)")
    for u in units["units"]:
        own = u.get("lenses") or []  # a unit without `lenses` is the units schema's problem (`config`)
        extra = [l for l in own if l not in want]
        if extra:
            problems.append(f"unit {u['id']} uses lenses the profile turns off: {extra}")
        stray = [l for l in (u.get("context") or {}) if l not in own]
        if stray:
            problems.append(f"unit {u['id']} has context for lenses it does not use: {stray}")
    for lens, entry in custom(profile).items():
        if lens in want and not (ROOT / entry["checklist"]).is_file():
            problems.append(f"custom lens {lens}: checklist {entry['checklist']} does not exist")
    return problems


def yaml_edits(units: dict, new: dict) -> list[tuple[tuple, object]]:
    """The edits in place that turn the units `units` into `apply`'s `new` ones: the `lenses` list, and each
    unit's `lenses` and `context` that changed. A unit's `context` left with no lens is set to `{}` (an edit
    in place replaces a value, it doesn't delete a key), which means the same as none."""
    edits: list[tuple[tuple, object]] = []
    if units.get("lenses") != new["lenses"]:
        edits.append((("lenses",), new["lenses"]))
    for i, (old, u) in enumerate(zip(units["units"], new["units"])):
        if old.get("lenses") != u["lenses"]:
            edits.append((("units", i, "lenses"), u["lenses"]))
        if "context" in old and old["context"] != u.get("context", {}):
            edits.append((("units", i, "context"), u.get("context", {})))
    return edits


CONTEXT_FILE = ROOT / ".agents" / "review-context.md"


def _write_json(path: Path, value: dict) -> None:
    """Write an older JSON config the CLI changed, as JSON (it is never migrated as a side effect: that is
    the planned `discipline config migrate`'s, task configs-in-yaml/04)."""
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")


def _shown(path: Path) -> str:
    """`path` as messages name it: repository-relative when it is in the repository."""
    try:
        return path.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return str(path)


def _edited(path: Path, edits: list[tuple[tuple, object]]) -> str | None:
    """The text of the YAML file `path` with each (key path, value) of `edits` set in place
    (`yamlconf.set`: every other byte kept), None when that changes nothing; ProfileError, with the file,
    the line and what to change by hand, where a value can't be edited in place. Nothing is written."""
    text = yamlconf.read_file(path)
    new = text
    try:
        # Each edit on the file as it is first, so a refusal names the line the person has (an earlier
        # edit can move the lines below it); then all of them, one after the other.
        for key_path, value in edits:
            yamlconf.set(text, key_path, value, _shown(path))
        for key_path, value in edits:
            new = yamlconf.set(new, key_path, value, _shown(path))
    except yamlconf.YamlError as e:
        raise ProfileError(f"nothing was written: {e}") from e
    return None if new == text else new


def _units(path: Path) -> dict:
    try:
        return config.load_file("units", path)
    except config.ConfigError as e:
        raise ProfileError(str(e)) from e


def new_lens(name: str, why: str, checklist: str | None, second: bool, profile_path: Path,
             units_path: Path) -> list[str]:
    """Add a custom lens: its checklist (from the template, never overwritten), its profile entry, its
    review-context section, and a globalExclude entry when the checklist sits under a review root.
    Returns what was done, one line each."""
    checklist = checklist or f".claude/agents/{name}-reviewer.md"
    profile = load_profile(profile_path)
    entry = {"checklist": checklist, "why": why.strip()}
    if second:
        entry["secondOpinion"] = True
    candidate = {**profile, "customLenses": {**custom(profile), name: entry}}
    validate(candidate, **config.where("profile", file=profile_path))  # name, clash with a built-in lens, path, reason
    if name in custom(profile):
        raise ProfileError(f"{name} is already a custom lens in {profile_path.name}")
    units = _units(units_path) if units_path.exists() else None
    roots = [r + "**" if r.endswith("/") else r for r in (units or {}).get("roots", [])]
    exclude = units is not None and review.matches(checklist, roots) and not review.matches(
        checklist, units.get("globalExclude", []))
    # Every write is decided before any is made: a YAML file that can't be edited in place refuses the
    # whole command with nothing written.
    excluded = [*units.get("globalExclude", []), checklist] if exclude else []
    profile_text = None if profile_path.suffix == ".json" else _edited(profile_path, [(("customLenses", name), entry)])
    units_text = None if not exclude or units_path.suffix == ".json" else _edited(units_path, [(("globalExclude",), excluded)])
    done = []
    path = ROOT / checklist
    if path.exists():
        done.append(f"kept {checklist} (already there)")
    else:
        template = plugin.root() / "skills" / "bootstrap" / "reference" / "lens-checklist.md"
        text = template.read_text(encoding="utf-8")
        text = text.replace("{name}", name).replace("{NAME}", name.replace("-", " ").upper()).replace("{why}", why.strip())
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        done.append(f"wrote {checklist} (fill in its ADAPT parts)")
    if profile_path.suffix == ".json":
        _write_json(profile_path, candidate)
    elif profile_text is not None:
        yamlconf.write_file(profile_path, profile_text)
    done.append(f"added {name} to customLenses in {profile_path.name}")
    if CONTEXT_FILE.exists() and f"\n## {name}\n" not in CONTEXT_FILE.read_text(encoding="utf-8"):
        with CONTEXT_FILE.open("a", encoding="utf-8") as fh:
            fh.write(f"\n## {name}\n\n- <!-- ADAPT: this project's specifics for the {name} lens -->\n")
        done.append(f"added a ## {name} section to .agents/review-context.md")
    if exclude:
        if units_path.suffix == ".json":
            _write_json(units_path, {**units, "globalExclude": excluded})
        elif units_text is not None:
            yamlconf.write_file(units_path, units_text)
        done.append(f"added {checklist} to globalExclude in {units_path.name} (a checklist is not reviewed code)")
    return done


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="discipline lenses", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("cmd", choices=["show", "apply", "check", "new"])
    p.add_argument("name", nargs="?", help="new: the lens name (lowercase, hyphens)")
    p.add_argument("--why", help="new: why the project needs this lens")
    p.add_argument("--checklist", help="new: where the checklist goes (default .claude/agents/NAME-reviewer.md)")
    p.add_argument("--second-opinion", action="store_true",
                   help="new: refuted critical/high findings of this lens get a second verifier")
    p.add_argument("--profile", type=Path, help="the profile (default: .agents/profile.yaml, or the older .json)")
    p.add_argument("--units", type=Path, help="the units (default: the units config in use, .discipline/units.yaml or its pre-0.9 place, or the older .json)")
    a = p.parse_args(argv)
    a.profile = a.profile or config.path("profile", ROOT)
    a.units = a.units or config.path("units", ROOT)
    try:
        return _main(p, a)
    except ProfileError as e:
        print(f"discipline lenses: {e}", file=sys.stderr)
        return 2


def _main(p: argparse.ArgumentParser, a: argparse.Namespace) -> int:
    profile = load_profile(a.profile)
    if not is_filled(profile):
        print(f"{a.profile} is still the template: fill it in first (see /discipline:bootstrap)", file=sys.stderr)
        return 2
    if a.cmd == "new":
        if not a.name or not (a.why or "").strip():
            print("usage: discipline lenses new NAME --why REASON [--checklist PATH] [--second-opinion]", file=sys.stderr)
            return 2
        try:
            done = new_lens(a.name, a.why, a.checklist, a.second_opinion, a.profile, a.units)
        except ProfileError as e:
            print(f"cannot add lens {a.name}: {e}", file=sys.stderr)
            return 2
        print("\n".join(done))
        print(f"\nNext: fill in the checklist and the review-context section, run `discipline lenses apply`, "
              f"then add {a.name} to the units where it applies.")
        return 0
    if a.name:
        p.error(f"{a.cmd} takes no lens name")
    try:
        validate(profile, **config.where("profile", file=a.profile))  # the types with their file and line
        decisions = decide(profile)
    except ProfileError as e:
        print(f"invalid profile: {e}", file=sys.stderr)
        return 2
    units = _units(a.units)
    if a.cmd == "show":
        for lens, on, why in decisions:
            print(f"{'on ' if on else 'off'}  {lens:13} {why}")
        return 0
    if a.cmd == "check":
        problems = check(profile, units)
        for problem in problems:
            print(problem)
        return 1 if problems else 0
    new, removed, unused = apply(profile, units)
    if a.units.suffix == ".json":
        _write_json(a.units, new)
    else:
        text = _edited(a.units, yaml_edits(units, new))
        if text is not None:
            yamlconf.write_file(a.units, text)
    for lens, on, why in decisions:
        print(f"{'on ' if on else 'off'}  {lens:13} {why}")
    for uid, gone in removed.items():
        print(f"removed from unit {uid}: {', '.join(gone)}")
    if unused:
        print(f"\nEnabled but used by no unit yet; add them to the units where they apply: {', '.join(unused)}")
    return 0
