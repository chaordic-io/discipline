"""The lens registry (lenses.yaml) and the rules that turn the profile into lenses (lenses.py), and the
lenses commands' edits in place of a YAML config (EditsInPlaceTest)."""
import json
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from discipline import ai_evals, plugin, yamlconf  # noqa: E402
from discipline import lenses  # noqa: E402
from test_team import Repo  # noqa: E402

EVALS = {"prompts": ["prompts/**"], "evals": "evals/{name}"}

# Today's rules as they were written in code before the registry (lenses.py `decide` up to 0.8.1), kept
# here verbatim so the registry-driven `decide` can be compared with them.
OLD_ORDER = ["security", "behaviour", "tests", "architecture", "duplication", "simplicity", "performance",
             "supply-chain", "contracts", "ai", "localisation"]
OLD_UI_KINDS = {"web-app", "mobile-app", "desktop-app", "internal-tool", "static-site"}
OLD_PERFORMANCE = {
    "critical": "latency or throughput budgets are part of the product",
    "normal": "it must stay fast at the expected sizes",
    "minor": "small data, few users, or nothing on a hot path",
}
OLD_CORE = {
    "security": "every project",
    "behaviour": "every project has intended behaviour",
    "tests": "every project",
    "architecture": "every project",
    "duplication": "every project",
    "simplicity": "every project (agents tend to build more structure than the code needs)",
    "supply-chain": "every project has dependencies, a build or CI",
}


def old_decide(profile: dict) -> list[tuple[str, bool, str]]:
    lenses.validate(profile)
    kinds, interfaces, langs = set(profile["kinds"]), profile.get("interfaces", []), profile["languages"]
    out: dict[str, tuple[bool, str]] = {lens: (True, why) for lens, why in OLD_CORE.items()}
    perf = profile["performance"]
    out["performance"] = (perf != "minor", f"performance: {perf} ({OLD_PERFORMANCE[perf]})")
    if interfaces:
        out["contracts"] = (True, "interfaces: " + ", ".join(interfaces))
    else:
        out["contracts"] = (False, "no interface that a separately built or released part depends on")
    ai = profile.get("ai", [])
    out["ai"] = (bool(ai), "calls models: " + ", ".join(ai) if ai else "calls no models")
    ui = sorted(kinds & OLD_UI_KINDS)
    if len(langs) > 1 and ui:
        out["localisation"] = (True, f"{len(langs)} languages ({', '.join(langs)}) shown in {', '.join(ui)}")
    elif not ui:
        out["localisation"] = (False, "no user interface")
    else:
        out["localisation"] = (False, f"one language ({langs[0]})")
    own = lenses.custom(profile)
    for lens, entry in own.items():
        out[lens] = (True, f"custom: {entry['why']}")
    overrides = profile.get("overrides", {})
    for lens, reason in overrides.get("add", {}).items():
        out[lens] = (True, f"override: {reason}")
    for lens, reason in overrides.get("remove", {}).items():
        out[lens] = (False, f"override: {reason}")
    return [(lens, *out[lens]) for lens in [*OLD_ORDER, *own]]


def generated_profiles(seed: int = 20261228, count: int = 600):
    """Every kind, interface, performance value and ai mode alone, then random mixes of them: one and
    several languages, with and without UI kinds, custom lenses and overrides."""
    rnd = random.Random(seed)
    kinds, interfaces, modes = sorted(lenses.KINDS), sorted(lenses.INTERFACES), sorted(ai_evals.MODES)
    langs = ["en", "de", "sv", "fr"]
    custom = {"gdpr": {"checklist": ".claude/agents/gdpr-reviewer.md", "why": "EU personal data"},
              "a11y": {"checklist": "review/a11y.md", "why": "public sector", "secondOpinion": True}}
    base = {"product": "x", "languages": ["en"], "performance": "normal"}
    for kind in kinds:
        for n in (1, 2):
            yield {**base, "kinds": [kind], "languages": langs[:n]}
    for interface in interfaces:
        yield {**base, "kinds": ["library"], "interfaces": [interface]}
    for perf in lenses.PERFORMANCE:
        yield {**base, "kinds": ["cli"], "performance": perf}
    for mode in modes:
        yield {**base, "kinds": ["web-app"], "ai": [mode], "aiEvals": EVALS}
    every = [*lenses.CATALOGUE, *custom]
    for _ in range(count):
        profile = {**base,
                   "kinds": rnd.sample(kinds, rnd.randint(1, 3)),
                   "languages": rnd.sample(langs, rnd.randint(1, 3)),
                   "interfaces": rnd.sample(interfaces, rnd.randint(0, 2)),
                   "performance": rnd.choice(list(lenses.PERFORMANCE))}
        ai = rnd.sample(modes, rnd.randint(0, 2))
        if ai or rnd.random() < 0.5:
            profile["ai"] = ai
        if ai:
            profile["aiEvals"] = EVALS
        if rnd.random() < 0.4:
            profile["customLenses"] = {k: custom[k] for k in rnd.sample(sorted(custom), rnd.randint(1, 2))}
        if rnd.random() < 0.5:
            known = [l for l in every if l in lenses.CATALOGUE or l in profile.get("customLenses", {})]
            picked = rnd.sample(known, rnd.randint(0, 4))
            cut = rnd.randint(0, len(picked))
            profile["overrides"] = {"add": {l: f"add {l}" for l in picked[:cut]},
                                    "remove": {l: f"remove {l}" for l in picked[cut:]}}
        yield profile


class EquivalenceTest(unittest.TestCase):
    def test_registry_decides_exactly_as_the_code_did(self):
        n = 0
        for profile in generated_profiles():
            self.assertEqual(lenses.decide(profile), old_decide(profile), msg=json.dumps(profile))
            n += 1
        self.assertGreater(n, 600)

    def test_constants_derived_from_the_registry_are_unchanged(self):
        self.assertEqual(list(lenses.CATALOGUE), OLD_ORDER)
        self.assertEqual(lenses.SECOND_OPINION, ["security", "supply-chain"])
        self.assertEqual(lenses.CATALOGUE["security"], "security-auditor.md")


# The registry's value as lenses.json held it before it became lenses.yaml (docs/proposals/configs-in-yaml.md
# §3.1; its `_comment` became the file's comments), pinned here so the conversion can't drift.
OLD_REGISTRY = {'sets': {'ui-kinds': ['web-app', 'mobile-app', 'desktop-app', 'internal-tool', 'static-site']},
 'lenses': [{'name': 'security',
             'checklist': 'security-auditor.md',
             'secondOpinion': True,
             'cases': [{'when': 'always', 'on': True, 'why': 'every project'}]},
            {'name': 'behaviour',
             'checklist': 'behaviour-reviewer.md',
             'cases': [{'when': 'always', 'on': True, 'why': 'every project has intended behaviour'}]},
            {'name': 'tests',
             'checklist': 'test-coverage-reviewer.md',
             'cases': [{'when': 'always', 'on': True, 'why': 'every project'}]},
            {'name': 'architecture',
             'checklist': 'architecture-reviewer.md',
             'cases': [{'when': 'always', 'on': True, 'why': 'every project'}]},
            {'name': 'duplication',
             'checklist': 'duplication-reviewer.md',
             'cases': [{'when': 'always', 'on': True, 'why': 'every project'}]},
            {'name': 'simplicity',
             'checklist': 'simplicity-reviewer.md',
             'cases': [{'when': 'always',
                        'on': True,
                        'why': 'every project (agents tend to build more structure than the code needs)'}]},
            {'name': 'performance',
             'checklist': 'performance-reviewer.md',
             'cases': [{'when': {'notEqual': ['performance', 'minor']},
                        'on': True,
                        'why': 'performance: {performance} ({performance.about})'},
                       {'when': 'always', 'on': False, 'why': 'performance: {performance} ({performance.about})'}]},
            {'name': 'supply-chain',
             'checklist': 'supply-chain-reviewer.md',
             'secondOpinion': True,
             'cases': [{'when': 'always', 'on': True, 'why': 'every project has dependencies, a build or CI'}]},
            {'name': 'contracts',
             'checklist': 'contract-reviewer.md',
             'cases': [{'when': {'nonEmpty': 'interfaces'}, 'on': True, 'why': 'interfaces: {interfaces}'},
                       {'when': 'always',
                        'on': False,
                        'why': 'no interface that a separately built or released part depends on'}]},
            {'name': 'ai',
             'checklist': 'ai-reviewer.md',
             'cases': [{'when': {'nonEmpty': 'ai'}, 'on': True, 'why': 'calls models: {ai}'},
                       {'when': 'always', 'on': False, 'why': 'calls no models'}]},
            {'name': 'localisation',
             'checklist': 'localisation-reviewer.md',
             'cases': [{'when': {'allOf': [{'countAbove': ['languages', 1]},
                                           {'intersects': ['kinds', 'ui-kinds']}]},
                        'on': True,
                        'why': '{languages.count} languages ({languages}) shown in {kinds&ui-kinds}'},
                       {'when': {'intersects': ['kinds', 'ui-kinds']},
                        'on': False,
                        'why': 'one language ({languages})'},
                       {'when': 'always', 'on': False, 'why': 'no user interface'}]}]}


class RegistryTest(unittest.TestCase):
    def raw(self) -> dict:
        return yamlconf.loads(lenses.REGISTRY_FILE.read_text(encoding="utf-8"), "lenses.yaml")

    def test_the_registry_is_yaml_and_loads_to_the_value_the_json_had(self):
        # docs/proposals/configs-in-yaml.md §3.1: the catalogue is lenses.yaml, with no JSON beside it.
        self.assertEqual(lenses.REGISTRY_FILE.name, "lenses.yaml")
        self.assertFalse(lenses.REGISTRY_FILE.with_name("lenses.json").exists())
        self.assertEqual(self.raw(), OLD_REGISTRY)
        self.assertEqual(lenses.dump_registry(lenses.REGISTRY), OLD_REGISTRY)

    def test_the_registry_file_explains_the_rule_operators(self):
        text = lenses.REGISTRY_FILE.read_text(encoding="utf-8")
        for op in ("always", "nonEmpty", "notEqual", "intersects", "countAbove", "allOf"):
            self.assertRegex(text, rf"(?m)^#\s+{op}\b", op)

    def test_registry_parses_and_every_checklist_exists(self):
        registry = lenses.parse_registry(self.raw())
        self.assertEqual([l.name for l in registry.lenses], OLD_ORDER)
        for lens in registry.lenses:
            self.assertTrue(plugin.agent_file(lens.checklist).is_file(), lens.name)
            self.assertEqual(lens.cases[-1].when, "always", lens.name)

    def test_registry_is_inside_the_package(self):
        # The wheel packages src/discipline whole (pyproject.toml), so the registry travels with it.
        self.assertEqual(lenses.REGISTRY_FILE.parent, Path(lenses.__file__).parent)
        pyproject = (Path(__file__).resolve().parents[1] / "pyproject.toml").read_text()
        self.assertIn('packages = ["src/discipline"]', pyproject)

    def test_rules_round_trip(self):
        loaded = lenses.parse_registry(self.raw())
        again = lenses.parse_registry(json.loads(json.dumps(lenses.dump_registry(loaded))))
        self.assertEqual(again, loaded)
        self.assertEqual(lenses.dump_registry(again), lenses.dump_registry(loaded))

    def refused(self, mutate, *words):
        raw = self.raw()
        mutate(raw)
        with self.assertRaises(ValueError) as e:
            lenses.parse_registry(raw)
        for word in words:
            self.assertIn(word, str(e.exception))

    def lens(self, raw, name):
        return next(l for l in raw["lenses"] if l["name"] == name)

    def test_registry_refusals_name_the_lens(self):
        self.refused(lambda r: self.lens(r, "contracts")["cases"][0].update(when={"isSet": "interfaces"}),
                     "lens contracts", "unknown operator 'isSet'")
        self.refused(lambda r: self.lens(r, "contracts")["cases"][0].update(when={"nonEmpty": "apis"}),
                     "lens contracts", "unknown field 'apis'")
        self.refused(lambda r: self.lens(r, "ai")["cases"][0].update(when={"nonEmpty": "ai", "allOf": []}),
                     "lens ai", "malformed rule")
        self.refused(lambda r: self.lens(r, "ai")["cases"].pop(), "lens ai", "last case must be \"always\"")
        self.refused(lambda r: self.lens(r, "ai")["cases"][0].update(why="calls {models}"), "lens ai", "{models}")
        self.refused(lambda r: self.lens(r, "localisation")["cases"][1].update(when={"intersects": ["kinds", "gui"]}),
                     "lens localisation", "set name")
        self.refused(lambda r: self.lens(r, "tests").update(severity="high"), "lens tests", "unknown fields")
        self.refused(lambda r: r["lenses"].append(dict(self.lens(r, "tests"))), "lens tests", "listed twice")


class RuleTest(unittest.TestCase):
    SETS = lenses.REGISTRY.sets

    def test_each_operator(self):
        p = {"kinds": ["cli", "web-app"], "interfaces": [], "languages": ["en", "de"], "performance": "minor", "ai": []}
        cases = [("always", True),
                 ({"nonEmpty": "interfaces"}, False), ({"nonEmpty": "kinds"}, True),
                 ({"notEqual": ["performance", "minor"]}, False), ({"notEqual": ["performance", "normal"]}, True),
                 ({"intersects": ["kinds", "ui-kinds"]}, True), ({"intersects": ["kinds", ["library"]]}, False),
                 ({"countAbove": ["languages", 1]}, True), ({"countAbove": ["languages", 2]}, False),
                 ({"allOf": [{"nonEmpty": "kinds"}, {"countAbove": ["languages", 1]}]}, True),
                 ({"allOf": [{"nonEmpty": "kinds"}, {"nonEmpty": "ai"}]}, False)]
        for rule, want in cases:
            self.assertEqual(lenses.rule_problems(rule, "r", self.SETS), [], rule)
            self.assertEqual(lenses.holds(rule, p, self.SETS), want, rule)

    def test_malformed_rules(self):
        for rule, word in [("never", "malformed"), ({}, "malformed"), (["always"], "malformed"),
                           ({"nonEmpty": "kinds", "notEqual": ["performance", "minor"]}, "malformed"),
                           ({"anyOf": []}, "unknown operator"), ({"nonEmpty": "region"}, "unknown field"),
                           ({"nonEmpty": "performance"}, "single value"), ({"notEqual": ["kinds", "cli"]}, "a list"),
                           ({"notEqual": ["performance", "fast"]}, "no value"), ({"notEqual": "performance"}, "give"),
                           ({"countAbove": ["languages", -1]}, "count"), ({"countAbove": ["languages", True]}, "count"),
                           ({"intersects": ["kinds", ["webapp"]]}, "unknown values"), ({"allOf": []}, "list of rules"),
                           ({"allOf": [{"bad": 1}]}, "allOf[0]")]:
            problems = lenses.rule_problems(rule, "lens x", self.SETS)
            self.assertTrue(problems and all(p.startswith("lens x") for p in problems), rule)
            self.assertIn(word, " ".join(problems), rule)


class ProjectRulesTest(unittest.TestCase):
    BASE = {"product": "x", "kinds": ["web-app"], "languages": ["en"], "interfaces": [], "performance": "normal"}
    GDPR = {"checklist": ".claude/agents/gdpr-reviewer.md", "why": "EU personal data"}

    def decided(self, **changes):
        return {l: (on, why) for l, on, why in lenses.decide({**self.BASE, **changes})}

    def test_custom_lens_with_a_when_that_is_off_and_on(self):
        gdpr = {**self.GDPR, "when": {"countAbove": ["languages", 1]}}
        self.assertEqual(self.decided(customLenses={"gdpr": gdpr})["gdpr"],
                         (False, "custom: EU personal data (its rule does not hold)"))
        self.assertEqual(self.decided(customLenses={"gdpr": gdpr}, languages=["en", "de"])["gdpr"],
                         (True, "custom: EU personal data"))
        self.assertEqual(self.decided(customLenses={"gdpr": self.GDPR})["gdpr"], (True, "custom: EU personal data"))
        # overrides still win over the rule
        self.assertEqual(self.decided(customLenses={"gdpr": gdpr}, overrides={"add": {"gdpr": "audit"}})["gdpr"],
                         (True, "override: audit"))

    def test_project_override_of_a_built_in_rule(self):
        rules = {"performance": {"when": {"intersects": ["kinds", ["web-app"]]}, "why": "every page load counts"}}
        self.assertEqual(self.decided(performance="minor", overrides={"rules": rules})["performance"],
                         (True, "project rule: every page load counts"))
        self.assertEqual(self.decided(kinds=["cli"], overrides={"rules": rules})["performance"],
                         (False, "project rule: every page load counts (its rule does not hold)"))
        self.assertEqual(self.decided(overrides={"rules": rules, "remove": {"performance": "paused"}})["performance"],
                         (False, "override: paused"))
        # the other lenses keep the registry's rules
        self.assertEqual(self.decided(overrides={"rules": rules})["contracts"],
                         (False, "no interface that a separately built or released part depends on"))

    def refused(self, *words, **changes):
        with self.assertRaises(lenses.ProfileError) as e:
            lenses.decide({**self.BASE, **changes})
        for word in words:
            self.assertIn(word, str(e.exception))

    def test_refusals_name_the_lens(self):
        self.refused("customLenses.gdpr.when", "unknown operator", customLenses={"gdpr": {**self.GDPR, "when": {"oneOf": []}}})
        self.refused("customLenses.gdpr.when", "unknown field", customLenses={"gdpr": {**self.GDPR, "when": {"nonEmpty": "region"}}})
        self.refused("customLenses.gdpr.when", "malformed", customLenses={"gdpr": {**self.GDPR, "when": "sometimes"}})
        self.refused("overrides.rules.ai.when", "unknown operator", overrides={"rules": {"ai": {"when": {"x": 1}, "why": "w"}}})
        self.refused("overrides.rules.ai.why", overrides={"rules": {"ai": {"when": "always", "why": " "}}})
        self.refused("overrides.rules.ai", "{when, why}", overrides={"rules": {"ai": "always"}})
        self.refused("overrides.rules.ai", "unknown fields", overrides={"rules": {"ai": {"when": "always", "why": "w", "on": True}}})
        self.refused("'speed' is no built-in lens", overrides={"rules": {"speed": {"when": "always", "why": "w"}}})
        self.refused("customLenses.gdpr.when instead", customLenses={"gdpr": self.GDPR},
                     overrides={"rules": {"gdpr": {"when": "always", "why": "w"}}})
        # The type is the profile schema's since docs/proposals/configs-in-yaml.md §3.3 (configs-in-yaml/02): its
        # message names the key, the file and what it must be (it said "overrides.rules must map ..." before).
        self.refused("`overrides.rules` in", "must be a mapping of built-in lenses to {when, why}", overrides={"rules": ["ai"]})


UNITS_JSON, UNITS_YAML = ".claude/review/units.json", ".claude/review/units.yaml"
PROFILE_JSON, PROFILE_YAML = ".agents/profile.json", ".agents/profile.yaml"


class EditsInPlaceTest(unittest.TestCase):
    """`lenses apply` and `lenses new` edit a YAML config a person wrote in place, by path: only the values
    they change move, the comments and the rest stay byte for byte (docs/proposals/configs-in-yaml.md §3.4,
    Q3 (a); docs/SPEC.md §5). An older JSON config is still written as JSON, never migrated on the way.
    Real repositories in temporary folders (tests/test_team.py `Repo`, E5)."""

    def setUp(self):
        self.repo = Repo()
        self.selected = self.repo.read_config("units")["lenses"]

    def tearDown(self):
        self.repo.close()

    def read(self, rel: str) -> str:
        return (self.repo.root / rel).read_text()

    def units_yaml(self, core_lenses: str) -> str:
        for rel in (UNITS_JSON, UNITS_YAML):  # init writes YAML (configs-in-yaml/05); either way, this one replaces it
            (self.repo.root / rel).unlink(missing_ok=True)
        text = ("# The review units of this repository.\n"
                f"lenses: [{', '.join([*self.selected, 'performance'])}]   # set by `discipline lenses apply`\n"
                "roots: [src/]\n"
                "\n"
                "units:\n"
                "  # Everything under src.\n"
                "  - id: core   # the code\n"
                "    include: [src/**]\n"
                "    lenses:\n"
                f"{core_lenses}"
                "    context:\n"
                "      performance: [docs/**]\n"
                "\n"
                "  # The docs.\n"
                "  - id: docs\n"
                "    include: [docs/**]\n"
                "    lenses: [behaviour, performance]  # what reads them\n")
        self.repo.write(UNITS_YAML, text)
        return text

    def test_apply_changes_only_the_lens_lines_of_a_commented_units_file(self):
        core = "".join(f"      - {l}\n" for l in self.selected)
        text = self.units_yaml(core + "      - performance\n")  # a lens the profile (performance: minor) turns off
        r = self.repo.run("lenses", "apply")
        self.assertEqual(r.returncode, 0, r.stderr)
        top = yamlconf.dumps({"lenses": self.selected}).rstrip("\n").split("\n")
        top[0] += "   # set by `discipline lenses apply`"
        expected = text.split("\n")
        expected[1:2] = top
        expected = "\n".join(expected)
        expected = expected.replace("      - performance\n", "")
        expected = expected.replace("    context:\n      performance: [docs/**]\n", "    context: {}\n")
        expected = expected.replace("[behaviour, performance]  # what reads them", "[behaviour]  # what reads them")
        self.assertEqual(self.read(UNITS_YAML), expected)
        self.assertIn("removed from unit core: performance", r.stdout)
        self.assertEqual(self.repo.run("lenses", "check").returncode, 0)
        self.assertFalse((self.repo.root / UNITS_JSON).exists(), "no JSON file next to it")
        again = self.repo.run("lenses", "apply")
        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertEqual(self.read(UNITS_YAML), expected, "nothing more to change")

    def test_apply_refuses_a_value_it_cannot_edit_and_writes_nothing(self):
        core = "".join(f"      - {l}\n" for l in self.selected)
        text = self.units_yaml(core + "      # slow paths\n      - performance\n")
        r = self.repo.run("lenses", "apply")
        self.assertEqual(r.returncode, 2)
        self.assertNotIn("Traceback", r.stderr)
        line = text.split("\n").index("      # slow paths") + 1
        self.assertIn(f"nothing was written: {UNITS_YAML}:{line}: a comment inside the value of `units[0].lenses`",
                      r.stderr)
        self.assertEqual(self.read(UNITS_YAML), text)

    PROFILE = ("# What kind of product this is.\n"
               "product: Invoicing\n"
               "kinds: [backend-service]   # one kind\n"
               "languages: [en]\n"
               "interfaces: []\n"
               "\n"
               "performance: minor  # small data\n"
               "data: tenant data\n"
               "overrides:\n"
               "  add: {}\n"
               "  # nothing removed yet\n"
               "  remove: {}")  # no final newline

    def test_new_adds_the_lens_to_a_commented_profile(self):
        for rel in (PROFILE_JSON, PROFILE_YAML):
            (self.repo.root / rel).unlink(missing_ok=True)
        self.repo.write(PROFILE_YAML, self.PROFILE)
        r = self.repo.run("lenses", "new", "gdpr", "--why", "we process EU personal data")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(f"added gdpr to customLenses in {Path(PROFILE_YAML).name}", r.stdout)
        self.assertEqual(self.read(PROFILE_YAML), self.PROFILE + "\ncustomLenses:\n  gdpr:\n"
                         "    checklist: .claude/agents/gdpr-reviewer.md\n    why: we process EU personal data")
        self.assertTrue((self.repo.root / ".claude/agents/gdpr-reviewer.md").is_file())
        self.assertFalse((self.repo.root / PROFILE_JSON).exists())

    def test_new_adds_the_exclude_to_a_commented_units_file(self):
        core = "".join(f"      - {l}\n" for l in self.selected)
        text = self.units_yaml(core)
        r = self.repo.run("lenses", "new", "gdpr", "--why", "we process EU personal data", "--checklist", "src/gdpr.md")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.read(UNITS_YAML), text + "globalExclude: [src/gdpr.md]\n")
        self.assertIn("gdpr", self.repo.read_config("profile")["customLenses"])

    def as_json(self, name: str, json_rel: str, yaml_rel: str) -> dict:
        """Config `name` turned back into the older JSON file a project set up before 0.9.0 has."""
        value = self.repo.read_config(name)
        (self.repo.root / yaml_rel).unlink()
        self.repo.write(json_rel, json.dumps(value, indent=2) + "\n")
        return value

    def test_json_configs_are_still_written_as_json(self):
        self.as_json("profile", PROFILE_JSON, PROFILE_YAML)
        units = self.as_json("units", UNITS_JSON, UNITS_YAML)
        units["units"][0]["lenses"].append("performance")
        self.repo.write(UNITS_JSON, json.dumps(units))
        r = self.repo.run("lenses", "apply")
        self.assertEqual(r.returncode, 0, r.stderr)
        units["units"][0]["lenses"].remove("performance")
        self.assertEqual(self.read(UNITS_JSON), json.dumps(units, indent=2, ensure_ascii=False) + "\n")
        r = self.repo.run("lenses", "new", "gdpr", "--why", "we process EU personal data")
        self.assertEqual(r.returncode, 0, r.stderr)
        profile = json.loads(self.read(PROFILE_JSON))
        self.assertEqual(profile["customLenses"]["gdpr"]["why"], "we process EU personal data")
        self.assertEqual(self.read(PROFILE_JSON), json.dumps(profile, indent=2, ensure_ascii=False) + "\n")
        for rel in (UNITS_YAML, PROFILE_YAML):
            self.assertFalse((self.repo.root / rel).exists(), f"{rel}: never migrated as a side effect")


if __name__ == "__main__":
    unittest.main()
