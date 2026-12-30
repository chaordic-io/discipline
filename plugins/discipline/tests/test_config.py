"""The config loader (docs/proposals/configs-in-yaml.md §3.3, §3.5, §3.6; docs/SPEC.md §5 "The config files and their loader"):
the YAML file first, the older JSON file while there is no YAML one (with a `discipline check` warning),
both present an error, a schema per file, and the readers switched to it. Real git repositories in
temporary folders (tests/test_team.py `Repo`, E5), never this repository."""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from discipline import config, yamlconf  # noqa: E402
from test_tasks import TaskRepo  # noqa: E402
from test_team import Repo, as_json, as_yaml, clean_env  # noqa: E402

UNITS_JSON, UNITS_YAML = ".claude/review/units.json", ".claude/review/units.yaml"
PROJECT_JSON, PROJECT_YAML = ".claude/review/project.json", ".claude/review/project.yaml"
PROFILE_JSON, PROFILE_YAML = ".agents/profile.json", ".agents/profile.yaml"
HOOK = str(PLUGIN / "hooks" / "session_hooks.py")


def to_yaml(repo: Repo, json_rel: str) -> dict:
    """One of `repo`'s configs (named by its JSON file) as its YAML file only, the same value, whichever
    format init wrote: what `discipline config migrate` does."""
    return as_yaml(repo.root, config.of(json_rel))


def to_json(repo: Repo, json_rel: str) -> dict:
    """One of `repo`'s configs as its older JSON file only, the same value, whichever format init wrote: a
    repository from before configs in YAML (docs/proposals/configs-in-yaml.md §3.1)."""
    return as_json(repo.root, config.of(json_rel))


def json_era(repo: Repo) -> Repo:
    """`repo` as a repository set up before configs in YAML: its three configs as their older JSON files,
    each with the `_comment` key the JSON templates carried, committed (docs/proposals/configs-in-yaml.md
    §3.1). Whichever format init writes now, the tests that start from a JSON project start from one."""
    for name in ("profile", "project", "units"):
        json_rel = config.names(name)[1]
        to_json(repo, json_rel)
        value = json.loads((repo.root / json_rel).read_text())
        repo.write(json_rel, json.dumps({"_comment": f"{name} settings", **value}))
    repo.git("add", "-A")
    repo.git("commit", "-q", "--allow-empty", "-m", "configs in JSON")
    return repo


class Folder:
    """A temporary folder (not a repository): the loader reads files, nothing else."""

    def __init__(self) -> None:
        self.root = Path(tempfile.mkdtemp())

    def write(self, rel: str, text: str) -> None:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def close(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)


class LoadTest(unittest.TestCase):
    def setUp(self):
        self.f = Folder()

    def tearDown(self):
        self.f.close()

    def test_the_yaml_file_is_read(self):
        self.f.write(PROJECT_YAML, "# the gate\ngate: make check\ncommits:\n  by: agent   # agents commit\n  push: user\n")
        self.assertEqual(config.load("project", self.f.root), {"gate": "make check", "commits": {"by": "agent", "push": "user"}})
        self.assertEqual(config.path("project", self.f.root), self.f.root / PROJECT_YAML)
        self.assertEqual(config.rel("project", self.f.root), PROJECT_YAML)

    def test_the_json_file_is_read_while_there_is_no_yaml_file(self):
        self.f.write(PROJECT_JSON, json.dumps({"_comment": "settings", "gate": "make check"}))
        self.assertEqual(config.load("project", self.f.root), {"_comment": "settings", "gate": "make check"})
        self.assertEqual(config.rel("project", self.f.root), PROJECT_JSON)
        self.assertEqual(config.old_format(self.f.root), [PROJECT_JSON])

    def test_both_files_are_two_sources_of_truth(self):
        self.f.write(PROJECT_JSON, json.dumps({"gate": "make check"}))
        self.f.write(PROJECT_YAML, "gate: make check\n")
        with self.assertRaises(config.ConfigError) as e:
            config.load("project", self.f.root)
        self.assertIn(f"two sources of truth: `{PROJECT_YAML}` and `{PROJECT_JSON}`", str(e.exception))
        self.assertIn("`discipline config migrate` keeps the YAML", str(e.exception))
        self.assertEqual(config.old_format(self.f.root), [], "a JSON file next to its YAML file is not read")

    def test_neither_file_gives_the_default(self):
        self.assertEqual(config.load("units", self.f.root, default={"units": []}), {"units": []})
        self.assertIsNone(config.load("units", self.f.root, default=None))
        with self.assertRaises(config.ConfigError) as e:
            config.load("units", self.f.root)
        self.assertEqual(e.exception.reason, "missing")
        self.assertEqual(config.path("units", self.f.root), self.f.root / UNITS_YAML, "a new file would be YAML")
        self.assertFalse(config.exists("units", self.f.root))

    def test_the_names_of_a_config_are_alike(self):
        self.assertEqual(config.alike(UNITS_JSON), (UNITS_YAML, UNITS_JSON))
        self.assertEqual(config.alike(UNITS_YAML), (UNITS_YAML, UNITS_JSON))
        self.assertEqual(config.alike("src/units.json"), ("src/units.json",))
        self.assertEqual(config.of(PROFILE_YAML), "profile")
        self.assertIsNone(config.of(".claude/review/ledger.jsonl"))

    def test_a_yaml_error_names_the_file_and_line(self):
        self.f.write(UNITS_YAML, "roots:\n  - src/\nunits: &a []\n")
        with self.assertRaises(config.ConfigError) as e:
            config.load("units", self.f.root)
        self.assertEqual((e.exception.file, e.exception.line, e.exception.reason), (UNITS_YAML, 3, "parse"))
        self.assertIn(f"{UNITS_YAML}:3:", str(e.exception))


class SchemaTest(unittest.TestCase):
    """docs/proposals/configs-in-yaml.md §3.3: an error names the file, the line, the key and the fix;
    values are never coerced."""

    def setUp(self):
        self.f = Folder()

    def tearDown(self):
        self.f.close()

    def refused(self, name: str, rel: str, text: str) -> str:
        self.f.write(rel, text)
        with self.assertRaises(config.ConfigError) as e:
            config.load(name, self.f.root)
        return str(e.exception)

    def issues(self, name: str, rel: str, text: str) -> list:
        value, lines = yamlconf.loads_with_lines(text, rel)
        return config.issues(name, value, rel, lines, text)

    def test_a_bare_number_where_a_string_is_wanted(self):
        why = self.refused("profile", PROFILE_YAML, "kinds: [cli]\ndiscipline: 0.10\n")
        self.assertEqual(why, f"`discipline` in {PROFILE_YAML}:2 must be a string, not 0.1: quote it, write `'0.10'`")
        self.f.write(PROFILE_YAML, "kinds: [cli]\ndiscipline: '0.10'\n")
        self.assertEqual(config.load("profile", self.f.root)["discipline"], "0.10")
        why = self.refused("project", PROJECT_YAML, "name: discipline\ngate: 3   # the gate\n")
        self.assertIn(f"`gate` in {PROJECT_YAML}:2 must be a string or null, not 3: quote it, write `'3'`", why)

    def test_a_list_where_a_mapping_is_wanted(self):
        why = self.refused("units", UNITS_YAML, "roots: [src/]\nunits:\n  - id: core\n    include: [src/**]\n"
                           "    context:\n      - api/**\n")
        self.assertIn(f"`units[0].context` in {UNITS_YAML}:6 must be a mapping, not a list: write a mapping", why)

    def test_an_unknown_commits_by_value(self):
        text = "commits:\n  by: agents\n  push: user\n"
        [issue] = self.issues("project", PROJECT_YAML, text)
        self.assertEqual((issue.level, issue.section, issue.line), (config.PROBLEM, "commits", 2))
        self.assertEqual(issue.message, f'`commits.by` in {PROJECT_YAML}:2 must be "user" or "agent", not "agents": '
                                        "write user or agent")
        self.f.write(PROJECT_YAML, text)
        self.assertEqual(config.load("project", self.f.root)["commits"]["by"], "agents",
                         "its readers fall back on it: `discipline check` fails, the load doesn't")

    def test_a_wrong_item_of_a_flow_list_quotes_the_item_not_the_list(self):
        # Regression (review records#3): the item shares the list's line, so the hint quoted `'[src/**, 3]'`.
        [issue] = [i for i in self.issues("units", UNITS_YAML, "units:\n  - id: core\n    include: [src/**, 3]\n"
                                          "    lenses: []\n") if i.level == config.ERROR]
        self.assertEqual(issue.message, f"`units[0].include[1]` in {UNITS_YAML}:3 must be a string, not 3: quote it, "
                                        "write `'3'`")
        [issue] = self.issues("units", UNITS_YAML, "lenses: [a, 1]\nunits: []\n")
        self.assertTrue(issue.message.endswith("write `'1'`"), issue.message)
        [issue] = self.issues("units", UNITS_YAML, "lenses:\n  - a\n  - 1\nunits: []\n")
        self.assertEqual(issue.message, f"`lenses[1]` in {UNITS_YAML}:3 must be a string, not 1: quote it, write `'1'`")

    def test_a_unit_without_lenses_is_a_check_problem(self):
        # Regression (review gate#3): every reader indexes a unit's `lenses`; it passed the schema and then
        # crashed `discipline check` with a KeyError. A check problem, as its wrong type is (a10).
        [issue] = self.issues("units", UNITS_YAML, "roots: [src/]\nunits:\n  - id: core\n    include: [src/**]\n")
        self.assertEqual((issue.level, issue.section, issue.line), (config.PROBLEM, "units", 3))
        self.assertEqual(issue.message, f"`units[0].lenses` is missing in {UNITS_YAML}:3: every entry has its `lenses`")
        levels = {i.level for i in self.issues("units", UNITS_YAML, "units:\n  - lenses: []\n")}
        self.assertEqual(levels, {config.ERROR}, "a missing id or include still stops the load")

    def test_no_coercion_of_booleans_and_numbers(self):
        # YAML 1.2: `no` is a string, so it is not the boolean `pushDefault` wants.
        [issue] = self.issues("project", PROJECT_YAML, "commits:\n  pushDefault: no\n")
        self.assertIn(f'`commits.pushDefault` in {PROJECT_YAML}:2 must be true or false, not "no": write true or false',
                      issue.message)
        [issue] = self.issues("project", PROJECT_YAML, "build:\n  batch:\n    tasks: '3'\n")
        self.assertEqual((issue.level, issue.line), (config.WARNING, 3), "a fallback setting is a warning")
        self.assertIn("`build.batch.tasks`", issue.message)

    def test_comments_in_json_are_allowed_and_unknown_keys_warned(self):
        self.f.write(PROJECT_JSON, json.dumps({"_comment": "x", "_adapt": "y", "gate": "true"}))
        self.assertEqual(config.issues("project", config.load("project", self.f.root), PROJECT_JSON), [])
        [issue] = self.issues("project", PROJECT_YAML, "gate: 'true'\ngaet: make\n")
        self.assertEqual((issue.level, issue.line), (config.WARNING, 2))
        self.assertIn("unknown fields gaet", issue.message)

    def test_a_file_that_is_not_a_mapping(self):
        why = self.refused("units", UNITS_YAML, "- a\n- b\n")
        self.assertIn(f"{UNITS_YAML}: must be a mapping of settings, not a list", why)

    def test_every_setting_the_templates_and_this_method_use_is_known(self):
        """A key the code reads that the schema doesn't know would be a warning in every project: the
        templates `discipline init` copies have none."""
        templates = PLUGIN / "skills" / "bootstrap" / "templates"
        for name, base in (("profile", "agents-folder/profile"), ("project", "claude/review/project"),
                           ("units", "claude/review/units")):
            # Whichever format the template is in (docs/proposals/configs-in-yaml.md §3.1).
            rel = next(f"{base}{ext}" for ext in (".yaml", ".json") if (templates / f"{base}{ext}").is_file())
            value = config.load_file(name, templates / rel, validate=False)
            self.assertEqual([i.message for i in config.issues(name, value, rel)], [], rel)


class CheckTest(unittest.TestCase):
    """`discipline check`: the old-format warning, the schema's problems with their lines, and a broken
    config reported by the command, not at import."""

    def setUp(self):
        self.repo = json_era(Repo())

    def tearDown(self):
        self.repo.close()

    def check(self) -> dict:
        r = self.repo.run("check", "--json")
        self.assertNotIn("Traceback", r.stderr)
        out = json.loads(r.stdout)
        out["rc"] = r.returncode
        return out

    def test_a_json_config_is_the_old_format(self):
        warnings = self.check()["warnings"]
        for rel in (PROFILE_JSON, PROJECT_JSON, UNITS_JSON):
            self.assertIn(f"config: `{rel}` is the old format: run `discipline config migrate`", warnings)
        for rel in (PROFILE_JSON, PROJECT_JSON, UNITS_JSON):
            to_yaml(self.repo, rel)
        out = self.check()
        self.assertFalse([w for w in out["warnings"] if "old format" in w], out["warnings"])
        self.assertEqual(out["rc"], 0, out["problems"])

    def test_both_files_are_a_problem(self):
        self.repo.write(PROJECT_YAML, "gate: 'true'\n")
        out = self.check()
        self.assertEqual(out["rc"], 1)
        self.assertTrue(any(p.startswith("config: invalid two sources of truth") and PROJECT_JSON in p
                            for p in out["problems"]), out["problems"])

    def test_a_schema_problem_has_its_line(self):
        project = to_yaml(self.repo, PROJECT_JSON)
        self.repo.write(PROJECT_YAML, yamlconf.dumps({**project, "commits": {"by": "agents"}}))
        line = next(n for n, text in enumerate((self.repo.root / PROJECT_YAML).read_text().splitlines(), 1)
                    if text.strip() == "by: agents")
        out = self.check()
        self.assertIn(f'commits: `commits.by` in {PROJECT_YAML}:{line} must be "user" or "agent", not "agents": '
                      "write user or agent", out["problems"])

    def test_a_profile_type_problem_has_its_line_and_what_to_write(self):
        # Regression (review review-loop#1): lenses.validate checked the types without the YAML lines.
        profile = to_yaml(self.repo, PROFILE_JSON)
        self.repo.write(PROFILE_YAML, yamlconf.dumps({**profile, "kinds": "web-app"}))
        line = next(n for n, t in enumerate((self.repo.root / PROFILE_YAML).read_text().splitlines(), 1)
                    if t.startswith("kinds:"))
        out = self.check()
        self.assertEqual(out["rc"], 1)
        self.assertIn(f'profile: invalid: `kinds` in {PROFILE_YAML}:{line} must be a list, not "web-app": write a list '
                      "(`- item` lines indented under it, or `[a, b]`, `[]` for none)", out["problems"])
        r = self.repo.run("lenses", "show")
        self.assertEqual(r.returncode, 2)
        self.assertIn(f"`kinds` in {PROFILE_YAML}:{line} must be a list", r.stderr)

    def test_a_profile_given_on_the_command_line_is_named(self):
        profile = json.loads((self.repo.root / PROFILE_JSON).read_text())
        self.repo.write("other.yaml", yamlconf.dumps({**profile, "kinds": "web-app"}))
        r = self.repo.run("lenses", "show", "--profile", "other.yaml")
        self.assertEqual(r.returncode, 2)
        self.assertIn("`kinds` in other.yaml:", r.stderr)
        self.assertNotIn(PROFILE_JSON, r.stderr)

    def test_a_unit_without_lenses_is_reported_not_a_traceback(self):
        units = to_yaml(self.repo, UNITS_JSON)
        del units["units"][0]["lenses"]
        self.repo.write(UNITS_YAML, yamlconf.dumps(units))
        line = next(n for n, t in enumerate((self.repo.root / UNITS_YAML).read_text().splitlines(), 1)
                    if t.strip() == "- id: core")
        out = self.check()
        self.assertEqual(out["rc"], 1)
        self.assertIn(f"units: `units[0].lenses` is missing in {UNITS_YAML}:{line}: every entry has its `lenses`",
                      out["problems"])

    def test_a_broken_units_file_is_reported_by_the_command_not_at_import(self):
        units = to_yaml(self.repo, UNITS_JSON)
        self.repo.write(UNITS_YAML, yamlconf.dumps({**units, "roots": "src/"}))
        line = next(n for n, t in enumerate((self.repo.root / UNITS_YAML).read_text().splitlines(), 1) if t == "roots: src/")
        imported = subprocess.run([sys.executable, "-c", "import discipline.review, discipline.tasks, discipline.check"],
                                  cwd=self.repo.root, capture_output=True, text=True,
                                  env={**clean_env(), "PYTHONPATH": str(PLUGIN / "src")})
        self.assertEqual(imported.returncode, 0, imported.stderr)
        out = self.check()
        self.assertEqual(out["rc"], 1)
        self.assertIn(f'config: invalid `roots` in {UNITS_YAML}:{line} must be a list, not "src/": write a list '
                      "(`- item` lines indented under it, or `[a, b]`, `[]` for none)", out["problems"])
        for command in (("review", "status"), ("review", "plan"), ("lenses", "check")):
            r = self.repo.run(*command)
            self.assertEqual(r.returncode, 2, command)
            self.assertNotIn("Traceback", r.stderr, command)
            self.assertIn(f"{UNITS_YAML}:{line}", r.stderr, command)


class ChecksFromBeforeTest(unittest.TestCase):
    """docs/SPEC.md §6.3 with `config.load_at`: a base tree from before a project migrated has units.json,
    the working tree units.yaml; the two compare by value, so the migration alone edits no check and makes
    no unit stale, and a real change in the YAML does both."""

    def setUp(self):
        self.repo = json_era(Repo())
        self.repo.review_everything()
        self.repo.commit("reviewed")

    def tearDown(self):
        self.repo.close()

    def context(self) -> list:
        r = self.repo.run("review", "context", "core", "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)["checksEdited"]

    def selected(self) -> list:
        plan = json.loads(self.repo.run("review", "plan", "--max-units", "10").stdout)
        return [s["unit"] for s in plan["selected"]]

    def test_load_at_reads_either_file_at_a_tree(self):
        tree = self.repo.git("rev-parse", "HEAD^{tree}").strip()
        units = to_yaml(self.repo, UNITS_JSON)
        self.repo.commit("units in YAML")
        yaml_tree = self.repo.git("rev-parse", "HEAD^{tree}").strip()
        self.assertEqual(config.load_at(tree, "units", root=self.repo.root), units)
        self.assertEqual(config.load_at(yaml_tree, "units", root=self.repo.root), units)
        empty = self.repo.git("hash-object", "-t", "tree", "/dev/null").strip()
        self.assertIsNone(config.load_at(empty, "units", default=None, root=self.repo.root))
        with self.assertRaises(config.ConfigError) as e:
            config.load_at(empty, "units", root=self.repo.root)
        self.assertEqual(e.exception.reason, "missing")
        self.repo.write(UNITS_JSON, json.dumps(units))
        self.repo.commit("both")
        with self.assertRaises(config.ConfigError) as e:
            config.load_at(self.repo.git("rev-parse", "HEAD^{tree}").strip(), "units", root=self.repo.root)
        self.assertEqual(e.exception.reason, "both")

    def test_a_migration_alone_changes_no_check(self):
        self.assertEqual((self.context(), self.selected()), ([], []))
        for rel in (UNITS_JSON, PROFILE_JSON, PROJECT_JSON):
            to_yaml(self.repo, rel)
        self.assertEqual(self.selected(), [], "no unit is stale from the migration alone")
        self.assertEqual(self.repo.status_row().count("ok"), len(self.repo.status_row()))
        # A code change makes core's change judged by the checks of the tree it was reviewed at (units.json
        # there): the same checks by value, so none is edited.
        self.repo.write("src/a.py", "a = 2\n")
        self.assertEqual(self.context(), [])
        self.assertEqual(self.selected(), ["core"])

    def lens_context(self) -> None:
        units = to_yaml(self.repo, UNITS_JSON)
        core = units["units"][0]
        core["context"] = {core["lenses"][0]: ["docs/**"]}
        self.repo.write(UNITS_YAML, yamlconf.dumps(units))

    def test_a_real_change_in_the_yaml_does(self):
        self.lens_context()
        self.repo.write("src/a.py", "a = 2\n")
        self.assertEqual(self.context(), [UNITS_YAML], "judged by the checks from before, which it edits")
        self.assertEqual(self.selected(), ["core"])

    def test_a_real_change_alone_makes_its_lens_due(self):
        self.lens_context()
        self.assertEqual(self.selected(), ["core"], "the new lens context makes its lens due")


class UnitsChangeRuleTest(unittest.TestCase):
    """docs/SPEC.md §6.1 "New files and units.json" with units.yaml: a task that doesn't own the units may
    add a path covering files it added; any other change is refused."""

    def setUp(self):
        self.repo = r = json_era(TaskRepo())
        to_yaml(r, UNITS_JSON)
        r.commit("units in YAML")
        r.ok("tasks", "new", "Feed", "--proposal", "invoicing", "--owns", "lib/", "tests/test_feed.py",
             "--acceptance", "tests/test_feed.py")
        r.ok("tasks", "start", "invoicing/01")
        r.write("lib/feed.py", "feed = 1\n")
        r.write("tests/test_feed.py", "def test_feed(): pass\n")

    def tearDown(self):
        self.repo.close()

    def change(self, edit) -> subprocess.CompletedProcess:
        units = yamlconf.loads((self.repo.root / UNITS_YAML).read_text())
        edit(units)
        self.repo.write(UNITS_YAML, yamlconf.dumps(units))
        return self.repo.run("tasks", "built", "invoicing/01", "--strict")

    def test_an_added_path_is_accepted(self):
        out = self.change(lambda u: u["units"][1]["include"].append("lib/feed.py"))
        self.assertEqual(out.returncode, 0, out.stderr)

    def test_a_changed_lens_is_refused(self):
        out = self.change(lambda u: u["units"][1]["lenses"].pop())
        self.assertEqual(out.returncode, 2, out.stderr)
        self.assertIn(f"changed files outside what it owns: {UNITS_YAML}", out.stderr)
        self.assertIn(f"{UNITS_YAML}: it changes 'lenses' of unit 'core'; a task that doesn't own it", out.stderr)

    def test_a_task_owning_units_json_owns_units_yaml(self):
        r = self.repo
        r.ok("tasks", "set", "invoicing/01", "dropped")
        r.ok("tasks", "new", "Units", "--proposal", "invoicing", "--owns", "lib/", "tests/test_feed.py", UNITS_JSON,
             "--acceptance", "tests/test_feed.py")
        r.ok("tasks", "start", "invoicing/02")
        r.write("tests/test_feed.py", "def test_feed(): assert True\n")
        units = yamlconf.loads((r.root / UNITS_YAML).read_text())
        units["units"][1]["lenses"].pop()
        r.write(UNITS_YAML, yamlconf.dumps(units))
        out = r.run("tasks", "built", "invoicing/02", "--strict")
        self.assertEqual(out.returncode, 0, out.stderr)


class UnitsChangeBranchesTest(unittest.TestCase):
    """The units-change rule's other branches: a task started while the units were JSON, built after the
    project migrated (review records#2), and the refusals for a deleted, unparsable or doubled file."""

    def setUp(self):
        self.repo = r = json_era(TaskRepo())
        self.assertIn("_comment", json.loads((r.root / UNITS_JSON).read_text()))
        r.ok("tasks", "new", "Feed", "--proposal", "invoicing", "--owns", "lib/", "tests/test_feed.py",
             "--acceptance", "tests/test_feed.py")
        r.ok("tasks", "start", "invoicing/01")
        r.write("lib/feed.py", "feed = 1\n")
        r.write("tests/test_feed.py", "def test_feed(): pass\n")

    def tearDown(self):
        self.repo.close()

    def built(self) -> subprocess.CompletedProcess:
        return self.repo.run("tasks", "built", "invoicing/01", "--strict")

    def migrate(self, edit) -> None:
        """What `discipline config migrate` does (proposal §3.5): `_` keys become comments."""
        units = json.loads((self.repo.root / UNITS_JSON).read_text())
        (self.repo.root / UNITS_JSON).unlink()
        units = {k: v for k, v in units.items() if not k.startswith("_")}
        edit(units)
        self.repo.write(UNITS_YAML, "# Review units\n" + yamlconf.dumps(units))

    def test_base_json_now_yaml_with_an_added_path_is_accepted(self):
        self.migrate(lambda u: u["units"][1]["include"].append("lib/feed.py"))
        out = self.built()
        self.assertEqual(out.returncode, 0, out.stderr)

    def test_base_json_now_yaml_with_a_changed_lens_is_refused_naming_the_yaml(self):
        self.migrate(lambda u: u["units"][1]["lenses"].pop())
        out = self.built()
        self.assertEqual(out.returncode, 2)
        self.assertIn(f"{UNITS_YAML}: it changes 'lenses' of unit 'core'", out.stderr)

    def test_a_changed_json_file_is_named(self):
        units = json.loads((self.repo.root / UNITS_JSON).read_text())
        units["units"][1]["lenses"].pop()
        self.repo.write(UNITS_JSON, json.dumps(units))
        out = self.built()
        self.assertEqual(out.returncode, 2)
        self.assertIn(f"changed files outside what it owns: {UNITS_JSON}", out.stderr)
        self.assertIn(f"{UNITS_JSON}: it changes 'lenses' of unit 'core'", out.stderr)

    def refusal(self) -> str:
        from discipline import review, tasks
        base = self.repo.git("rev-parse", "HEAD^{tree}").strip()
        root, review.ROOT = review.ROOT, self.repo.root
        try:
            return tasks.units_change_refusal(base, [UNITS_JSON, UNITS_YAML, "lib/feed.py"])
        finally:
            review.ROOT = root

    def test_a_deleted_unparsable_or_doubled_file_is_refused(self):
        (self.repo.root / UNITS_JSON).unlink()
        self.assertEqual(self.refusal(), "it is deleted")
        self.repo.write(UNITS_YAML, "units: &a []\n")
        self.assertEqual(self.refusal(), "it isn't valid YAML")
        self.repo.write(UNITS_JSON, "{}")
        self.assertIn("two sources of truth", self.refusal())


class LoadFileAndReportTest(unittest.TestCase):
    """`config.load_file` (a path given on the command line), `config.report`'s parse errors, and
    `decisions.elsewhere` from a YAML profile (review records#4)."""

    def setUp(self):
        self.f = Folder()

    def tearDown(self):
        self.f.close()

    def test_load_file_reads_yaml_or_json_by_suffix(self):
        self.f.write("p.yaml", "kinds: [cli]\n")
        self.f.write("p.json", json.dumps({"kinds": ["cli"]}))
        self.assertEqual(config.load_file("profile", self.f.root / "p.yaml"), {"kinds": ["cli"]})
        self.assertEqual(config.load_file("profile", self.f.root / "p.json"), {"kinds": ["cli"]})
        self.f.write("bad.yaml", "kinds: [cli]\ndiscipline: 0.10\n")
        with self.assertRaises(config.ConfigError) as e:
            config.load_file("profile", self.f.root / "bad.yaml")
        self.assertEqual(e.exception.line, 2)
        self.assertIn("bad.yaml:2", str(e.exception))
        with self.assertRaises(config.ConfigError) as e:
            config.load_file("profile", self.f.root / "none.yaml")
        self.assertEqual(e.exception.reason, "missing")
        self.assertEqual(config.where("profile", file=self.f.root / "bad.yaml")["lines"][("discipline",)], 2)
        self.assertEqual(config.where("profile", file=self.f.root / "none.yaml"), {})
        self.assertEqual(config.where("profile", self.f.root), {})

    def test_report_gives_a_parse_error_and_stops(self):
        self.f.write(UNITS_YAML, "roots: [src/\n")
        out = config.report(self.f.root)
        self.assertEqual(len(out.errors), 1, out.errors)
        self.assertTrue(out.errors[0].startswith(f"invalid {UNITS_YAML}:1:"), out.errors)
        self.assertEqual(out.issues, [])

    def test_decisions_elsewhere_from_a_yaml_profile(self):
        from discipline import decisions
        self.f.write(PROFILE_YAML, "kinds: [cli]\ndecisionsElsewhere: [docs/adr/]\n")
        self.assertEqual(decisions.elsewhere(self.f.root), ["docs/adr"])
        self.f.write(PROFILE_YAML, "kinds: [cli]\ndecisionsElsewhere: docs/adr\n")
        self.assertEqual(decisions.elsewhere(self.f.root), [], "not a list: none, and `discipline check` says why")


class OverlapsTest(unittest.TestCase):
    """Two tasks owning a config's two names claim one file (review records#1: `owned` treated them alike,
    `overlaps` didn't, so both could be planned or started together)."""

    def test_a_configs_two_names_overlap(self):
        from discipline import tasks
        self.assertTrue(tasks.overlaps([UNITS_JSON], [UNITS_YAML]))
        self.assertTrue(tasks.overlaps(["lib/", PROFILE_YAML], [PROFILE_JSON]))
        self.assertTrue(tasks.overlaps([".claude/review/"], [UNITS_YAML]))
        self.assertFalse(tasks.overlaps([UNITS_JSON], [PROJECT_YAML]))
        self.assertFalse(tasks.overlaps(["lib/units.json"], ["lib/units.yaml"]))


class ReadersTest(unittest.TestCase):
    """The readers switched to the loader keep a person's YAML file: `discipline init` adds no JSON file
    next to it, and `discipline lenses` edits it in place (docs/proposals/configs-in-yaml.md §3.4, task
    configs-in-yaml/03; until then it refused to write YAML at all, assumption a8), writing nothing where a
    value can't be edited so."""

    def setUp(self):
        self.repo = json_era(Repo())

    def tearDown(self):
        self.repo.close()

    def test_init_keeps_a_yaml_config_and_adds_no_json_one(self):
        for rel in (PROFILE_JSON, PROJECT_JSON, UNITS_JSON):
            to_yaml(self.repo, rel)
        r = self.repo.run("init")
        self.assertEqual(r.returncode, 0, r.stderr)
        for rel in (PROFILE_JSON, PROJECT_JSON, UNITS_JSON):
            self.assertFalse((self.repo.root / rel).exists(), rel)
            self.assertIn(f"kept (exists, merge by hand): {rel[:-len('.json')]}.yaml", r.stdout)
        self.assertEqual(self.repo.run("init", "--dry-run").returncode, 0)
        # Regression (review cli#1): the survey judged "kept" by the template's own (JSON) name.
        survey = self.repo.run("init", "--survey")
        self.assertEqual(survey.returncode, 0, survey.stderr)
        kept = next(line for line in survey.stdout.splitlines() if line.startswith("Templates that would be kept"))
        for rel in (PROFILE_YAML, PROJECT_YAML, UNITS_YAML):
            self.assertIn(rel, kept)
        for rel in (PROFILE_JSON, PROJECT_JSON, UNITS_JSON):
            self.assertNotIn(rel, kept)

    def test_lenses_read_yaml_and_edit_it_in_place(self):
        to_yaml(self.repo, PROFILE_JSON)
        units = to_yaml(self.repo, UNITS_JSON)
        self.assertEqual(self.repo.run("lenses", "check").returncode, 0)
        before = (self.repo.root / UNITS_YAML).read_text()
        self.assertEqual(self.repo.run("lenses", "apply").returncode, 0)
        self.assertEqual((self.repo.root / UNITS_YAML).read_text(), before, "nothing to change: nothing written")
        lenses = list(units["units"][0]["lenses"])
        units["units"][0]["lenses"].append("performance")  # a lens the profile turns off
        self.repo.write(UNITS_YAML, yamlconf.dumps(units))
        r = self.repo.run("lenses", "apply")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(yamlconf.loads((self.repo.root / UNITS_YAML).read_text())["units"][0]["lenses"], lenses)
        self.assertFalse((self.repo.root / UNITS_JSON).exists())

    def written(self) -> str:
        return self.repo.git("status", "--porcelain", "--untracked-files=all")

    def test_lenses_new_with_a_yaml_profile_it_cannot_edit_writes_nothing(self):
        # Regression (review review-loop#2): the checklist was written before the profile was refused.
        to_yaml(self.repo, PROFILE_JSON)
        text = (self.repo.root / PROFILE_YAML).read_text()
        (self.repo.root / PROFILE_YAML).write_bytes(text.replace("\n", "\r\n", 1).encode())  # mixed line endings
        self.repo.commit("profile in YAML")
        r = self.repo.run("lenses", "new", "gdpr", "--why", "we process EU personal data")
        self.assertEqual(r.returncode, 2)
        self.assertNotIn("Traceback", r.stderr)
        self.assertIn(f"nothing was written: {PROFILE_YAML}:1: mixed line endings", r.stderr)
        self.assertEqual(self.written(), "", "nothing written")

    def test_lenses_new_with_yaml_units_it_cannot_edit_writes_nothing(self):
        units = to_yaml(self.repo, UNITS_JSON)
        units["globalExclude"] = ["src/vendor/**"]
        self.repo.write(UNITS_YAML, yamlconf.dumps(units, {("globalExclude", 0): "vendored code"}))
        self.repo.commit("units in YAML")
        r = self.repo.run("lenses", "new", "gdpr", "--why", "we process EU personal data", "--checklist", "src/gdpr.md")
        self.assertEqual(r.returncode, 2)
        self.assertIn(f"nothing was written: {UNITS_YAML}:", r.stderr)
        self.assertIn("a comment inside the value of `globalExclude`", r.stderr)
        self.assertEqual(self.written(), "", "the JSON profile isn't written either")

    def test_lenses_new_with_yaml_units_needing_an_exclude_edits_them(self):
        to_yaml(self.repo, UNITS_JSON)
        self.repo.commit("units in YAML")
        r = self.repo.run("lenses", "new", "gdpr", "--why", "we process EU personal data", "--checklist", "src/gdpr.md")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(yamlconf.loads((self.repo.root / UNITS_YAML).read_text())["globalExclude"][-1], "src/gdpr.md")
        self.assertIn("added gdpr to customLenses in profile.json", r.stdout)

    def test_lenses_new_with_yaml_units_needing_no_exclude_goes_ahead(self):
        to_yaml(self.repo, UNITS_JSON)
        self.repo.commit("units in YAML")
        r = self.repo.run("lenses", "new", "gdpr", "--why", "we process EU personal data")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("added gdpr to customLenses in profile.json", r.stdout)
        self.assertNotIn(UNITS_YAML, self.written())

    def test_a_broken_project_file_is_a_task_error_naming_its_line(self):
        to_yaml(self.repo, PROJECT_JSON)
        self.repo.write(PROJECT_YAML, "gate: make check\nfixGate: [make, lint]\n")
        r = self.repo.run("gate")
        self.assertEqual(r.returncode, 2)
        self.assertIn(f"invalid `fixGate` in {PROJECT_YAML}:2 must be a string, not a list", r.stderr)
        self.assertNotIn("Traceback", r.stderr)


class HelpTextTest(unittest.TestCase):
    """The help texts show settings in the YAML they tell people to write (E10: claims match the code;
    review gate#1, where the examples were JSON that yamlconf refuses)."""

    @staticmethod
    def example(doc: str, after: str) -> dict:
        block = re.search(r":\n\n((?:    .*\n)+)", doc[doc.index(after):]).group(1)
        return yamlconf.loads(textwrap.dedent(block))

    def test_the_examples_are_yaml_the_loader_reads(self):
        from discipline import ai_evals, handover, spec_rules
        ai = self.example(ai_evals.__doc__, "Switched on by")
        self.assertEqual(ai["ai"], ["rag", "agentic"])
        self.assertEqual(ai_evals.validate_config(ai["aiEvals"], ai["ai"]), [])
        rules = self.example(spec_rules.__doc__, "Switched on by")
        self.assertEqual(spec_rules.validate_config(rules["specRules"]), [])
        self.assertEqual(rules["specRules"]["pattern"], spec_rules.DEFAULTS["pattern"], "the default, as it says")
        budgets = self.example(handover.__doc__, "Budgets can be changed")
        self.assertEqual(config.issues("units", {**budgets, "units": []}, UNITS_YAML), [])
        for doc in (ai_evals.__doc__, spec_rules.__doc__):
            self.assertIn(".agents/profile.yaml", doc)
        self.assertIn(".claude/review/units.yaml", handover.__doc__)


class BrokenProfileCommandTest(unittest.TestCase):
    """`discipline spec-rules` and `discipline ai-evals` report a profile they can't use and exit 2, with
    no traceback (review gate#2)."""

    def setUp(self):
        self.repo = json_era(Repo())
        to_yaml(self.repo, PROFILE_JSON)

    def tearDown(self):
        self.repo.close()

    def test_an_unusable_profile_exits_2_naming_its_line(self):
        for text, line in (("kinds: [cli]\ndiscipline: 0.10\n", 2), ("kinds: [cli\n", 1)):
            self.repo.write(PROFILE_YAML, text)
            for command in ("spec-rules", "ai-evals"):
                r = self.repo.run(command)
                self.assertEqual(r.returncode, 2, (command, text, r.stdout))
                self.assertNotIn("Traceback", r.stderr)
                self.assertIn(f"discipline {command}: ", r.stderr)
                self.assertIn(f"{PROFILE_YAML}:{line}", r.stderr)


class SessionHookTest(unittest.TestCase):
    """The session hook acts in a repository whose profile is only YAML (a file test, nothing parsed)."""

    def setUp(self):
        self.repo = json_era(Repo())
        self.assertEqual(self.repo.run("work").returncode, 0)
        work = self.repo.root / ".agents/work/main.md"
        work.write_text(work.read_text().replace("## Continuation point (start here)\n",
                                                 "## Continuation point (start here)\n\nAdd VAT (spec 3.2).\n"))

    def tearDown(self):
        self.repo.close()

    def hook(self) -> str:
        r = subprocess.run([sys.executable, HOOK], capture_output=True, text=True, env=clean_env(),
                           input=json.dumps({"hook_event_name": "SessionStart", "cwd": str(self.repo.root)}))
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def test_it_acts_with_only_profile_yaml(self):
        to_yaml(self.repo, PROFILE_JSON)
        self.assertFalse((self.repo.root / PROFILE_JSON).exists())
        self.assertIn("Add VAT (spec 3.2).", self.hook())

    def test_it_stays_quiet_without_a_profile(self):
        (self.repo.root / PROFILE_JSON).unlink()
        self.assertEqual(self.hook().strip(), "")


if __name__ == "__main__":
    unittest.main()
