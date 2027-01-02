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
import unittest.mock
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
        # docs/SPEC.md §5 (`discipline config migrate`): with both files present migrate writes nothing, so
        # the hint names what resolves it (review finding method#2), not migrate keeping the YAML.
        self.assertIn("keep one: delete the file you don't want (git keeps a committed one)", str(e.exception))
        self.assertNotIn("`discipline config migrate` keeps", str(e.exception))
        self.assertEqual(config.old_format(self.f.root), [], "a JSON file next to its YAML file is not read")

    def test_neither_file_gives_the_default(self):
        self.assertEqual(config.load("units", self.f.root, default={"units": []}), {"units": []})
        self.assertIsNone(config.load("units", self.f.root, default=None))
        with self.assertRaises(config.ConfigError) as e:
            config.load("units", self.f.root)
        self.assertEqual(e.exception.reason, "missing")
        # A new file goes to the new place, `.discipline/` (docs/proposals/agents-md-and-discipline-home.md
        # §3.1, accepted 2027-01-01: "else the new one (what a new file gets)"); before it, `.claude/review/`.
        self.assertEqual(config.path("units", self.f.root), self.f.root / ".discipline/units.yaml",
                         "a new file would be YAML, in the new place")
        self.assertFalse(config.exists("units", self.f.root))

    def test_the_names_of_a_config_are_alike(self):
        self.assertEqual(config.alike(UNITS_JSON), (UNITS_YAML, UNITS_JSON))
        self.assertEqual(config.alike(UNITS_YAML), (UNITS_YAML, UNITS_JSON))
        self.assertEqual(config.alike("src/units.json"), ("src/units.json",))
        self.assertEqual(config.of(PROFILE_YAML), "profile")
        self.assertIsNone(config.of(".claude/review/ledger.jsonl"))
        # the new place's names are the config's too, each alike with its pair in the same place
        self.assertEqual(config.of(".discipline/units.json"), "units")
        self.assertEqual(config.alike(".discipline/units.json"), (".discipline/units.yaml", ".discipline/units.json"))
        self.assertIsNone(config.of(".discipline/review/units.yaml"))

    def test_all_names_of_a_config_are_both_names_in_both_places_whatever_is_in_use(self):
        self.assertEqual(config.all_names("units"), (".discipline/units.yaml", ".discipline/units.json",
                                                     UNITS_YAML, UNITS_JSON))
        self.assertEqual(config.all_names("project"), (".discipline/project.yaml", ".discipline/project.json",
                                                       ".claude/review/project.yaml", ".claude/review/project.json"))
        self.assertEqual(config.all_names("profile"), (PROFILE_YAML, ".agents/profile.json"))  # one place: once
        for name in config.PLACES:  # every name is the config's, and names() in use is among them
            self.assertTrue(all(config.of(n) == name for n in config.all_names(name)), name)
            self.assertTrue(set(config.names(name, self.f.root)) <= set(config.all_names(name)), name)

    def test_a_yaml_error_names_the_file_and_line(self):
        self.f.write(UNITS_YAML, "roots:\n  - src/\nunits: &a []\n")
        with self.assertRaises(config.ConfigError) as e:
            config.load("units", self.f.root)
        self.assertEqual((e.exception.file, e.exception.line, e.exception.reason), (UNITS_YAML, 3, "parse"))
        self.assertIn(f"{UNITS_YAML}:3:", str(e.exception))


class AppendInPlaceTest(unittest.TestCase):
    """`config.append_in_place`: items appended to lists of a config file, every other byte kept, the result
    read back before it is written (docs/proposals/configs-in-yaml.md §3.4;
    docs/decisions/2026-12-30-config-edits-in-place-are-checked-by-reading-the-result-back.md)."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, True)

    def edit(self, rel: str, text: str, edits, dry_run: bool = False) -> tuple[bool, str]:
        file = self.root / rel
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(text.encode())
        changed = config.append_in_place("units", edits, self.root, dry_run=dry_run)
        return changed, file.read_bytes().decode()

    def test_yaml_lists_in_every_form(self):
        cases = [
            # (text, path, items, expected text)
            ("a:\n  - x   # c\n  # inside\n  - 'y z'\nb: 1\n", ("a",), ["n", "*/q"],
             "a:\n  - x   # c\n  # inside\n  - 'y z'\n  - n\n  - '*/q'\nb: 1\n"),
            ("a:\n- x\nb: 1", ("a",), ["n"], "a:\n- x\n- n\nb: 1"),  # at the key's indentation, no final newline
            ("a: [x, y]  # flow\nb: 1\n", ("a",), ["n"], "a: [x, y, n]  # flow\nb: 1\n"),
            ("a: []\n", ("a",), ["n"], "a: [n]\n"),
            ("u:\n  - id: k\n    include:\n      - x\n    lenses: [t]\n", ("u", 0, "include"), ["n"],
             "u:\n  - id: k\n    include:\n      - x\n      - n\n    lenses: [t]\n"),
            ("a:\r\n  - x\r\nb: 1\r\n", ("a",), ["n"], "a:\r\n  - x\r\n  - n\r\nb: 1\r\n"),
            ("\ufeffa:\n  - x\n", ("a",), ["n"], "\ufeffa:\n  - x\n  - n\n"),
            ("a:\n  - x\n", ("a",), ["x"], "a:\n  - x\n"),  # already there: nothing changes
        ]
        for text, path, items, expected in cases:
            with self.subTest(text):
                changed, got = self.edit(UNITS_YAML, text, [(path, items)])
                self.assertEqual(got, expected)
                self.assertEqual(changed, got != text)

    def test_json_arrays_in_every_form(self):
        cases = [
            ('{"a": ["x"], "b": 1}\n', ["n"], '{"a": ["x", "n"], "b": 1}\n'),
            ('{"a": ["x","y"]}', ["n", "o"], '{"a": ["x","y","n","o"]}'),
            ('{"a": [\n    "x" ,\n    "y"\n  ]}\n', ["n"], '{"a": [\n    "x" ,\n    "y",\n    "n"\n  ]}\n'),
            ('{"a": [\n  "x"\n]}', ["n"], '{"a": [\n  "x",\n  "n"\n]}'),
            ('{"a": [ ]}', ["n"], '{"a": ["n"]}'),
            ('{\r\n  "a": [\r\n    "x"\r\n  ]\r\n}\r\n', ["ü"], '{\r\n  "a": [\r\n    "x",\r\n    "ü"\r\n  ]\r\n}\r\n'),
            ('{"_c": "[not, this]", "a": ["x"]}', ["n"], '{"_c": "[not, this]", "a": ["x", "n"]}'),
        ]
        for text, items, expected in cases:
            with self.subTest(text):
                self.assertEqual(self.edit(UNITS_JSON, text, [(("a",), items)])[1], expected)
        nested = '{"units": [{"id": "k", "include": ["x"]}, {"id": "m", "include": []}]}'
        _, got = self.edit(UNITS_JSON, nested, [(("units", 1, "include"), ["n"]), (("units", 0, "include"), ["o"])])
        self.assertEqual(got, '{"units": [{"id": "k", "include": ["x", "o"]}, {"id": "m", "include": ["n"]}]}')

    def test_dry_run_and_refusals_write_nothing(self):
        text = "a:\n  - x\nb: 1\n"
        self.assertEqual(self.edit(UNITS_YAML, text, [(("a",), ["n"])], dry_run=True), (True, text))
        for path in (("b",), ("c",)):
            with self.subTest(path), self.assertRaises(config.ConfigError) as e:
                self.edit(UNITS_YAML, text, [(path, ["n"])])
            self.assertIn("is not a list", str(e.exception))
        outside = "a: [x,\n  y]\n"  # a flow list over two lines: outside the YAML subset, so not edited
        with self.assertRaises(config.ConfigError) as e:
            self.edit(UNITS_YAML, outside, [(("a",), ["n"])])
        self.assertEqual(e.exception.reason, "parse")
        self.assertEqual((self.root / UNITS_YAML).read_text(), outside)
        (self.root / UNITS_YAML).unlink()
        with self.assertRaises(config.ConfigError) as e:
            config.append_in_place("units", [(("a",), ["n"])], self.root)
        self.assertEqual(e.exception.reason, "missing")

    def test_an_edit_that_would_mean_something_else_is_never_written(self):
        # The read-back check (the decision above): a text edit that changed another value is refused.
        text = "a:\n  - x\nb: 1\n"
        wrong = lambda t, path, items, source: t.replace("b: 1", "  - n\nb: 2")  # noqa: E731
        with unittest.mock.patch.object(config, "_yaml_append", wrong), self.assertRaises(config.ConfigError) as e:
            self.edit(UNITS_YAML, text, [(("a",), ["n"])])
        self.assertIn("would change more than the lists it appends to", str(e.exception))
        self.assertEqual((self.root / UNITS_YAML).read_text(), text)

    def test_items_and_edits_that_cannot_be_written_are_refused(self):
        # Review finding records#3: the refusals of the YAML item writer, of the read-back parse and of the
        # JSON appender; each leaves the file's bytes as they were.
        text = "a:\n  - x\nb: 1\n"
        for item in (3, {"x": 1}, None, ["x"]):
            with self.subTest(item=item), self.assertRaises(config.ConfigError) as e:
                self.edit(UNITS_YAML, text, [(("a",), [item])])
            self.assertIn("can't be written as one line of YAML", str(e.exception))
            self.assertEqual((self.root / UNITS_YAML).read_bytes().decode(), text)
        # A string with a line break is one line of YAML still: a double-quoted scalar.
        self.assertEqual(self.edit(UNITS_YAML, text, [(("a",), ["two\nlines"])])[1], 'a:\n  - x\n  - "two\\nlines"\nb: 1\n')
        (self.root / UNITS_YAML).write_text(text)
        broken = lambda t, path, items, source: t + "c: [x,\n  y]\n"  # noqa: E731  (outside the YAML subset)
        with unittest.mock.patch.object(config, "_yaml_append", broken), self.assertRaises(config.ConfigError) as e:
            self.edit(UNITS_YAML, text, [(("a",), ["n"])])
        self.assertIn("the edit would not read back", str(e.exception))
        self.assertEqual((self.root / UNITS_YAML).read_bytes().decode(), text)
        (self.root / UNITS_YAML).unlink()
        json_text = '{"a": "x", "b": [1]}\n'
        with self.assertRaises(config.ConfigError) as e:
            self.edit(UNITS_JSON, json_text, [(("a",), ["n"])])
        self.assertIn("`a` is not a list", str(e.exception))
        self.assertEqual((self.root / UNITS_JSON).read_bytes().decode(), json_text)
        # The JSON appender's own refusals, for a caller that gives it a text append_in_place has not parsed.
        with self.assertRaises(config.ConfigError) as e:
            config._json_append("{", ("a",), ["n"], UNITS_JSON)  # noqa: SLF001  (the appender's own refusal)
        self.assertEqual(e.exception.reason, "parse")
        with self.assertRaises(config.ConfigError) as e:
            config._json_append(json_text, ("units", 0, "include"), ["n"], UNITS_JSON)  # noqa: SLF001  (as above)
        self.assertIn("`units[0].include` is not a list", str(e.exception))

    def test_round_trip_over_random_lists(self):
        # Property: whatever is appended reads back as exactly the old value with those items, in YAML and JSON.
        import random
        rng = random.Random(11)
        words = ["src/**", "a b.py", "*.py", "x#y", "it's", '"q"', "-dash", "ü/ß", "k: v", "[x]"]
        for n in range(40):
            old = rng.sample(words, rng.randint(1, 4))
            items = [w for w in rng.sample(words, rng.randint(1, 3)) if w not in old]
            value = {"keep": {"n": n}, "list": old, "after": [1, 2]}
            for rel, text in ((UNITS_YAML, yamlconf.dumps(value)), (UNITS_JSON, json.dumps(value, indent=rng.choice([None, 2])))):
                with self.subTest(n=n, rel=rel):
                    _, got = self.edit(rel, text, [(("list",), items)])
                    back = json.loads(got) if rel.endswith(".json") else yamlconf.loads(got)
                    self.assertEqual(back, {**value, "list": old + items})
                    (self.root / rel).unlink()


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

    def test_the_delivery_wait_is_a_positive_number_of_minutes(self):
        # docs/SPEC.md §6.9: `build.deliveryWait`; a malformed value falls back to 30 minutes, so a warning
        # like the other `build` numbers.
        for text in ("build:\n  deliveryWait: 0\n", "build:\n  deliveryWait: -5\n", "build:\n  deliveryWait: '10'\n"):
            [issue] = self.issues("project", PROJECT_YAML, text)
            self.assertEqual((issue.level, issue.line), (config.WARNING, 2), text)
            self.assertIn("`build.deliveryWait`", issue.message)
            self.assertIn("must be a positive number", issue.message)
        for text in ("build:\n  deliveryWait: 45\n", "build:\n  deliveryWait: 0.5\n"):
            self.assertEqual(self.issues("project", PROJECT_YAML, text), [], text)

    def test_comments_in_json_are_allowed_and_unknown_keys_warned(self):
        self.f.write(PROJECT_JSON, json.dumps({"_comment": "x", "_adapt": "y", "gate": "true"}))
        self.assertEqual(config.issues("project", config.load("project", self.f.root), PROJECT_JSON), [])
        [issue] = self.issues("project", PROJECT_YAML, "gate: 'true'\ngaet: make\n")
        self.assertEqual((issue.level, issue.line), (config.WARNING, 2))
        self.assertIn("unknown fields gaet", issue.message)

    def test_a_file_that_is_not_a_mapping(self):
        why = self.refused("units", UNITS_YAML, "- a\n- b\n")
        self.assertIn(f"{UNITS_YAML}: must be a mapping of settings, not a list", why)

    def test_the_runners_and_run_settings_load_from_yaml_and_json(self):
        """docs/proposals/dag-runner.md §3.3 "Mapping", "Liveness" (task dag-runner/04): `runners:` and `run:`
        in the project settings, read alike from either file, with no issue when well formed."""
        value = {"runners": {"default": {"runner": "claude-code", "model": "opus", "billing": "subscription"},
                             "roles": {"second-verifier": {"runner": "claude-code", "model": "haiku", "effort": "low"}},
                             "claude-code": {"billing": "api"}},
                 "run": {"idle": 15, "ceilingFactor": 2.5, "ceilingFallback": 45}}
        text = textwrap.dedent("""\
            runners:
              default:
                runner: claude-code
                model: opus
                billing: subscription
              roles:
                second-verifier:
                  runner: claude-code
                  model: haiku
                  effort: low
              claude-code:
                billing: api   # the subscription is the default's; this machine has a key
            run:
              idle: 15
              ceilingFactor: 2.5
              ceilingFallback: 45
            """)
        self.f.write(PROJECT_YAML, text)
        self.assertEqual(config.load("project", self.f.root), value)
        self.assertEqual(self.issues("project", PROJECT_YAML, text), [])
        (self.f.root / PROJECT_YAML).unlink()
        self.f.write(PROJECT_JSON, json.dumps(value))
        self.assertEqual(config.load("project", self.f.root), value)
        self.assertEqual(config.issues("project", value, PROJECT_JSON), [])
        from discipline import review  # noqa: PLC0415
        self.assertEqual(config.BILLING, review.BILLING)

    def test_a_wrong_runners_or_run_value_is_a_check_problem(self):
        text = textwrap.dedent("""\
            runners:
              default:
                model: 3
                billing: free
              roles:
                reviewer: claude-code
              claude-code:
                billing: maybe
                modle: opus
            run:
              idle: 0
              ceilingFactor: fast
            """)
        found = {(i.level, i.line, i.message) for i in self.issues("project", PROJECT_YAML, text)}
        p = config.PROBLEM
        self.assertEqual(found, {
            # A block mapping's line is its first key's, as for every setting.
            (p, 3, f"`runners.default.runner` is missing in {PROJECT_YAML}:3: every entry has its `runner`"),
            (p, 3, f"`runners.default.model` in {PROJECT_YAML}:3 must be a string, not 3: quote it, write `'3'`"),
            (p, 4, f'`runners.default.billing` in {PROJECT_YAML}:4 must be "api" or "subscription" or "unknown", not '
                   '"free": write api or subscription or unknown'),
            (p, 6, f"`runners.roles.reviewer` in {PROJECT_YAML}:6 must be a mapping {{runner, model?, effort?}}, not "
                   '"claude-code": write a mapping (`key: value` lines indented under it, `{}` for none)'),
            (p, 8, f'`runners.claude-code.billing` in {PROJECT_YAML}:8 must be "api" or "subscription" or "unknown", not '
                   '"maybe": write api or subscription or unknown'),
            (config.WARNING, 9, f"`runners.claude-code` in {PROJECT_YAML}:9 has unknown fields modle: not settings "
                                "discipline reads (misspelt? a key starting with `_` is a comment)"),
            (p, 11, f"`run.idle` in {PROJECT_YAML}:11 must be a positive number, not 0"),
            (p, 12, f'`run.ceilingFactor` in {PROJECT_YAML}:12 must be a positive number, not "fast"')})
        self.assertEqual({i.section for i in self.issues("project", PROJECT_YAML, text)}, {"runners"})
        # A check problem, not a load error: the readers fall back on it.
        self.f.write(PROJECT_YAML, text)
        self.assertEqual(config.load("project", self.f.root)["run"]["idle"], 0)
        [issue] = config.issues("project", {"runners": ["claude-code"]}, PROJECT_JSON)
        self.assertEqual(issue.message, f"`runners` in {PROJECT_JSON} must be a mapping {{default, roles, <runner>}}, "
                                        "not a list")

    def test_worktree_setup_is_an_optional_command(self):
        """docs/proposals/dag-runner.md §3.6 (task dag-runner/06): `worktreeSetup`, the command a new run
        worktree runs first, is a string or null; anything else is a check problem, not a load error."""
        for value in ("npm ci", "", None):
            self.assertEqual(config.issues("project", {"worktreeSetup": value}, PROJECT_JSON), [], value)
        text = "worktreeSetup: [npm, ci]\n"
        [issue] = self.issues("project", PROJECT_YAML, text)
        self.assertEqual((issue.level, issue.line), (config.PROBLEM, 1))
        self.assertIn(f"`worktreeSetup` in {PROJECT_YAML}:1 must be a string or null, not a list", issue.message)
        self.f.write(PROJECT_YAML, text)
        self.assertEqual(config.load("project", self.f.root)["worktreeSetup"], ["npm", "ci"])

    def test_every_setting_the_templates_and_this_method_use_is_known(self):
        """A key the code reads that the schema doesn't know would be a warning in every project: the
        templates `discipline init` copies have none."""
        templates = PLUGIN / "skills" / "bootstrap" / "templates"
        for name, base in (("profile", "agents-folder/profile"), ("project", "discipline-folder/project"),
                           ("units", "discipline-folder/units")):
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
        # The units' new place (docs/proposals/agents-md-and-discipline-home.md §3.3; was .claude/review/units.yaml).
        self.assertIn(".discipline/units.yaml", handover.__doc__)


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


def _plain(value):
    """A JSON config's value without its `_comment` keys, at every depth: what its YAML file loads to."""
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items() if k != "_comment"}
    if isinstance(value, list):
        return [_plain(v) for v in value]
    return value


class GitFolder(Folder):
    """A real git repository in a temporary folder (E5) holding only the configs a test writes."""

    def __init__(self) -> None:
        super().__init__()
        for args in (("init", "-q", "-b", "main"), ("config", "user.email", "t@example.invalid"),
                     ("config", "user.name", "t"), ("config", "commit.gpgsign", "false")):
            self.git(*args)

    def git(self, *args: str) -> str:
        return subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True, text=True,
                              env=clean_env()).stdout

    def commit(self) -> None:
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", "configs")

    def files(self) -> dict:
        """Every file under the folder but .git, with its bytes."""
        return {p.relative_to(self.root).as_posix(): p.read_bytes() for p in sorted(self.root.rglob("*"))
                if p.is_file() and ".git" not in p.relative_to(self.root).parts}

    def migrate(self, dry_run: bool = False) -> tuple[int, str]:
        out: list[str] = []
        rc = config.migrate(self.root, dry_run, out.append)
        return rc, "\n".join(out)

    def cli(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([str(PLUGIN / "bin" / "discipline"), *args], capture_output=True, text=True,
                              env=clean_env(), cwd=self.root)


class DeliveryTest(unittest.TestCase):
    """The project settings' `delivery:` (docs/SPEC.md §6.9; docs/proposals/node-worktrees-and-delivery.md §3.1,
    task 01): every key optional, absent meaning phase 2's behaviour; unknown values refused by the schema;
    the combinations that can't work refused by `discipline check`, one line each, against real git
    repositories (E5); `delivery.unit` against `commits.granularity` a warning naming both."""

    def setUp(self):
        self.f = GitFolder()

    def tearDown(self):
        self.f.close()

    def issues(self, text: str) -> list:
        value, lines = yamlconf.loads_with_lines(text, PROJECT_YAML)
        return config.issues("project", value, PROJECT_YAML, lines, text)

    def report(self, text: str) -> list:
        self.f.write(PROJECT_YAML, text)
        out = config.report(self.f.root)
        self.assertEqual(out.errors, [])
        return out.issues

    def test_absent_means_phase_2(self):
        want = {"target": None, "unit": "run", "via": "merge", "integrate": "merge", "queue": "local", "autoMerge": False}
        for settings in ({}, {"delivery": None}, {"delivery": {}}, {"delivery": "pr"}, None, []):
            self.assertEqual(config.delivery_settings(settings), want, settings)
        self.assertEqual(self.report("gate: make check\ncommits:\n  granularity: proposal\n"), [],
                         "nothing changes for a project without the block, whatever its granularity")
        self.assertEqual(self.report("delivery: {}\n"), [])

    def test_each_key_and_value(self):
        for key, values in (("unit", ("run", "proposal")), ("via", ("merge", "pr")),
                            ("integrate", ("merge", "rebase", "squash")), ("queue", ("local", "merge-queue")),
                            ("autoMerge", (True, False)), ("target", ("main", "release/2.x"))):
            for v in values:
                text = f"delivery:\n  {key}: {yamlconf.dumps(v).strip()}\n"
                self.assertEqual(self.issues(text), [], text)
                self.assertEqual(config.delivery_settings(yamlconf.loads(text))[key], v, text)
                self.f.write(PROJECT_YAML, text)
                self.assertEqual(config.load("project", self.f.root)["delivery"][key], v)

    def test_unknown_values_are_refused_by_the_schema(self):
        for key, bad, words in (("unit", "task", '"run" or "proposal", not "task": write run or proposal'),
                                ("via", "email", '"merge" or "pr", not "email": write merge or pr'),
                                ("integrate", "ff", '"merge" or "rebase" or "squash"'),
                                ("queue", "github", '"local" or "merge-queue"'),
                                ("autoMerge", "yes", "true or false"),
                                ("target", "''", "a branch name (a string that isn't empty)"),
                                ("target", "3", "a branch name (a string that isn't empty)")):
            text = f"delivery:\n  {key}: {bad}\n"
            [issue] = self.issues(text)
            self.assertEqual((issue.level, issue.section, issue.line), (config.PROBLEM, "delivery", 2), text)
            self.assertIn(f"`delivery.{key}` in {PROJECT_YAML}:2 must be {words}", issue.message)
            # The readers fall back on phase 2's behaviour; `discipline check` fails.
            self.assertEqual(config.delivery_settings(yamlconf.loads(text))[key],
                             config.DELIVERY_DEFAULTS[key], text)
        [issue] = self.issues("delivery:\n  vai: pr\n")
        self.assertEqual(issue.level, config.PROBLEM, "a misspelt key would deliver by merge without a word")
        self.assertIn("`delivery` in .claude/review/project.yaml:2 has unknown fields vai", issue.message)
        [issue] = self.issues("delivery: pr\n")
        self.assertIn("must be a mapping {target?, unit?, via?, integrate?, queue?, autoMerge?, forge?}", issue.message)

    def test_the_forge_override(self):
        """`delivery.forge` (docs/SPEC.md §6.9, pull and merge requests): github or gitlab, for a remote on a host
        that is neither github.com nor gitlab.com; absent or malformed reads as "", and the schema refuses any
        other value. It isn't one of phase 2's defaults, so `delivery_settings` leaves it out."""
        for v in ("github", "gitlab"):
            text = f"delivery:\n  forge: {v}\n"
            self.assertEqual(self.issues(text), [], text)
            self.assertEqual(config.delivery_forge(yamlconf.loads(text)), v)
            self.assertNotIn("forge", config.delivery_settings(yamlconf.loads(text)))
            self.assertEqual(self.report(text), [], text)
        for bad in ("bitbucket", "GitHub", "3", "true"):
            text = f"delivery:\n  forge: {bad}\n"
            [issue] = self.issues(text)
            self.assertEqual((issue.level, issue.section, issue.line), (config.PROBLEM, "delivery", 2), text)
            self.assertIn(f"`delivery.forge` in {PROJECT_YAML}:2 must be \"github\" or \"gitlab\"", issue.message)
            self.assertEqual(config.delivery_forge(yamlconf.loads(text)), "", text)
        for settings in ({}, {"delivery": None}, {"delivery": {}}, {"delivery": "pr"}, None, [],
                         {"delivery": {"forge": None}}, {"delivery": {"forge": ["github"]}}):
            self.assertEqual(config.delivery_forge(settings), "", settings)

    def test_a_merge_queue_without_a_pull_request_is_refused(self):
        self.f.git("remote", "add", "origin", "https://example.invalid/x.git")
        for text in ("delivery:\n  queue: merge-queue\n", "delivery:\n  queue: merge-queue\n  via: merge\n"):
            [issue] = self.report(text)
            self.assertEqual((issue.level, issue.section, issue.line), (config.PROBLEM, "delivery", 2))
            self.assertEqual(issue.message, f"`delivery.queue` in {PROJECT_YAML}:2 is merge-queue but `delivery.via` is "
                                            "merge: a merge queue takes pull requests, so it needs `via: pr`")
        # Not refused; with `autoMerge` off only warned of (docs/SPEC.md §6.9, "Merge queues"), none with it on.
        self.assertEqual([i.level for i in self.report("delivery:\n  via: pr\n  queue: merge-queue\n")], [config.WARNING])
        self.assertEqual(self.report("delivery:\n  via: pr\n  queue: merge-queue\n  autoMerge: true\n"), [])
        # A `via` the schema refuses is its line only, not a second one about the queue.
        [issue] = self.report("delivery:\n  via: pull\n  queue: merge-queue\n")
        self.assertIn("`delivery.via`", issue.message)
        self.assertIn("must be", issue.message)

    def test_squash_without_a_proposal_branch_is_refused(self):
        """Assumed 2027-01-01 (docs/assumptions/node-worktrees-and-delivery.md): squash lands a proposal's
        branch, so with `unit: run` it is a problem rather than a silent merge."""
        for text in ("delivery:\n  integrate: squash\n", "delivery:\n  integrate: squash\n  unit: run\n"):
            [issue] = self.report(text)
            self.assertEqual((issue.level, issue.section, issue.line), (config.PROBLEM, "delivery", 2))
            self.assertEqual(issue.message, f"`delivery.integrate` in {PROJECT_YAML}:2 is squash but `delivery.unit` "
                                            "is run: squash lands a proposal's branch, so it needs `unit: proposal` "
                                            "(or use `integrate: merge` or `rebase`)")
        for ok in ("delivery:\n  unit: proposal\n  integrate: squash\n", "delivery:\n  integrate: rebase\n",
                   "delivery:\n  integrate: merge\n"):
            self.assertEqual(self.report(ok), [], ok)
        # A `unit` the schema refuses is its line only, not a second one about squash.
        [issue] = self.report("delivery:\n  unit: batch\n  integrate: squash\n")
        self.assertIn("`delivery.unit`", issue.message)
        self.assertIn("must be", issue.message)

    def test_a_pull_request_with_no_remote_is_refused(self):
        [issue] = self.report("delivery:\n  via: pr\n")
        self.assertEqual((issue.level, issue.section, issue.line), (config.PROBLEM, "delivery", 2))
        self.assertEqual(issue.message, f"`delivery.via` in {PROJECT_YAML}:2 is pr but the repository has no git remote: "
                                        "a pull request needs one to push to (add it with `git remote add`, or use "
                                        "`via: merge`)")
        self.f.git("remote", "add", "upstream", "https://example.invalid/x.git")
        self.assertEqual(self.report("delivery:\n  via: pr\n"), [])
        # Both combinations broken: one line each.
        self.f.git("remote", "remove", "upstream")
        # The problems only: a merge queue with `autoMerge` off also warns (docs/SPEC.md §6.9, "Merge queues").
        for text in ("delivery:\n  via: pr\n  queue: merge-queue\n", "delivery:\n  queue: merge-queue\n  via: pr\n"):
            self.assertEqual(len([i for i in self.report(text) if i.level == config.PROBLEM]), 1, text)
        plain = Folder()  # not a repository at all: no remote either
        try:
            plain.write(PROJECT_YAML, "delivery:\n  via: pr\n")
            self.assertEqual(len(config.report(plain.root).issues), 1)
        finally:
            plain.close()

    def test_unit_and_granularity_that_disagree_are_a_warning_naming_both(self):
        for unit, granularity in (("proposal", "task"), ("run", "proposal")):
            text = f"commits:\n  granularity: {granularity}\ndelivery:\n  unit: {unit}\n"
            [issue] = self.report(text)
            self.assertEqual((issue.level, issue.section, issue.line), (config.WARNING, "delivery", 4))
            self.assertIn(f"`delivery.unit` in {PROJECT_YAML}:4 is {unit} but `commits.granularity` is {granularity}",
                          issue.message)
            self.assertIn("`delivery.unit` decides", issue.message)
        for unit, granularity in (("proposal", "proposal"), ("run", "task")):
            self.assertEqual(self.report(f"commits:\n  granularity: {granularity}\ndelivery:\n  unit: {unit}\n"), [])
        # No unit given, or no granularity: nothing to disagree.
        self.assertEqual(self.report("commits:\n  granularity: proposal\ndelivery:\n  via: merge\n"), [])
        self.assertEqual(self.report("delivery:\n  unit: proposal\n"), [])

    def test_a_merge_queue_without_auto_merge_is_a_warning(self):
        self.f.git("remote", "add", "origin", "https://example.invalid/x.git")
        for text in ("delivery:\n  via: pr\n  queue: merge-queue\n",
                     "delivery:\n  via: pr\n  queue: merge-queue\n  autoMerge: false\n"):
            [issue] = self.report(text)
            self.assertEqual((issue.level, issue.section, issue.line, issue.key),
                             (config.WARNING, "delivery", 3, "delivery.queue"), text)
            self.assertEqual(issue.message, f"`delivery.queue` in {PROJECT_YAML} is merge-queue but `delivery.autoMerge` "
                                            "is off: a run's pull or merge request then waits for a person to add it to "
                                            "the merge queue (GitLab: the merge train); set `delivery.autoMerge: true` "
                                            "to let it enter once its checks pass")
        for text in ("delivery:\n  via: pr\n  queue: merge-queue\n  autoMerge: true\n",
                     "delivery:\n  via: pr\n  queue: local\n", "delivery:\n  via: pr\n"):
            self.assertEqual(self.report(text), [], text)
        # A malformed autoMerge is the schema's line, a refused via the refusal's: no warning besides.
        for text in ("delivery:\n  via: pr\n  queue: merge-queue\n  autoMerge: yes please\n",
                     "delivery:\n  via: merge\n  queue: merge-queue\n", "delivery:\n  via: fax\n  queue: merge-queue\n"):
            self.assertEqual([i for i in self.report(text) if "autoMerge` is off" in i.message], [], text)
        # From the value alone, as `delivery_issues` reads it.
        self.assertEqual(config.delivery_issues({}, PROJECT_YAML, root=self.f.root), [])
        self.assertEqual(config.delivery_issues(None, PROJECT_YAML, root=self.f.root), [])
        self.assertEqual(config.delivery_issues({"delivery": "pr"}, PROJECT_YAML, root=self.f.root), [])
        self.assertEqual(len(config.delivery_issues({"delivery": {"via": "pr", "queue": "merge-queue"}}, PROJECT_YAML,
                                                    root=self.f.root)), 1)

    def test_discipline_check_fails_and_warns(self):
        self.f.write(PROJECT_YAML, "commits:\n  granularity: task\ndelivery:\n  unit: proposal\n  queue: merge-queue\n"
                                   "  integrate: fast\n")
        self.f.commit()
        r = self.f.cli("check", "--json")
        self.assertNotIn("Traceback", r.stderr)
        out = json.loads(r.stdout)
        self.assertEqual(r.returncode, 1)
        delivery = [p for p in out["problems"] if p.startswith("delivery: ")]
        self.assertEqual(len(delivery), 2, out["problems"])
        self.assertIn("`delivery.integrate`", delivery[0] + delivery[1])
        self.assertIn("is merge-queue but `delivery.via` is merge", delivery[0] + delivery[1])
        self.assertTrue(any(w.startswith("delivery: `delivery.unit`") and "`commits.granularity` is task" in w
                            for w in out["warnings"]), out["warnings"])

    def test_the_template_block_is_commented_and_valid_uncommented(self):
        text = (PLUGIN / "skills" / "bootstrap" / "templates" / "discipline-folder" / "project.yaml").read_text()
        self.assertNotIn("delivery", yamlconf.loads(text), "nothing changes for a new project")
        block = text[text.index("\n# delivery:\n") + 1:]
        uncommented = "\n".join(line[2:] for line in block.splitlines() if line.startswith("# ") or line == "#")
        value = yamlconf.loads(uncommented)
        self.assertEqual(set(value["delivery"]), set(config.DELIVERY_DEFAULTS))
        self.assertEqual([i.message for i in self.issues(uncommented)], [])
        self.assertEqual({k: v for k, v in config.delivery_settings(value).items() if k != "target"},
                         {k: v for k, v in config.DELIVERY_DEFAULTS.items() if k != "target"},
                         "the example is phase 2's behaviour")


class MigrateTest(unittest.TestCase):
    """`discipline config migrate` (docs/proposals/configs-in-yaml.md §3.5; docs/SPEC.md §5 "The config files
    and their loader"): each JSON-only config becomes YAML loading to the same value, `_comment` keys aside,
    and only then is the JSON file deleted, the command naming it."""

    def setUp(self):
        self.f = GitFolder()

    def tearDown(self):
        self.f.close()

    def assert_migrates(self, texts: dict[str, str]) -> str:
        """`texts` ({config name: its JSON text}) written and committed, then migrated: exit 0, each YAML file
        loading to its JSON value without `_comment`, each JSON file gone and named as deleted. The output."""
        for name, text in texts.items():
            self.f.write(config.names(name)[1], text)
        self.f.commit()
        rc, out = self.f.migrate()
        self.assertEqual(rc, 0, out)
        for name, text in texts.items():
            yaml_rel, json_rel = config.names(name)
            self.assertFalse((self.f.root / json_rel).exists(), json_rel)
            self.assertEqual(config.load(name, self.f.root), _plain(json.loads(text)), name)
            self.assertEqual(config.rel(name, self.f.root), yaml_rel)
            self.assertIn(f"wrote {yaml_rel} (the value of {json_rel})", out)
            self.assertIn(f"deleted {json_rel} (git still has it)", out)
        self.assertEqual(config.old_format(self.f.root), [])
        return out

    def test_the_old_templates_json_configs_migrate_to_the_same_value(self):
        self.assert_migrates({"profile": TEMPLATE_PROFILE_JSON, "project": TEMPLATE_PROJECT_JSON,
                              "units": TEMPLATE_UNITS_JSON})

    def test_this_repositorys_json_configs_migrate_to_the_same_value(self):
        self.assert_migrates({"profile": OWN_PROFILE_JSON, "project": OWN_PROJECT_JSON, "units": OWN_UNITS_JSON})
        text = (self.f.root / UNITS_YAML).read_text()
        # The top-level `_comment` is the comment at the top, apart from the first key's by a blank line.
        self.assertTrue(text.startswith("# Review units for the review-loop workflow (ADAPT: "), text[:200])
        self.assertIn("\n\n# Every lens in use, written by `discipline lenses apply`", text)
        header = text[:text.index("\n\n")].splitlines()
        self.assertEqual(len(header), 10)
        self.assertTrue(all(len(line) <= 100 for line in header), header)

    def test_each_config_migrates_alone(self):
        for name, text in (("profile", OWN_PROFILE_JSON), ("project", TEMPLATE_PROJECT_JSON), ("units", OWN_UNITS_JSON)):
            with self.subTest(name):
                self.f.close()
                self.f = GitFolder()
                out = self.assert_migrates({name: text})
                self.assertEqual(len(out.splitlines()), 2, out)

    def test_the_test_fixtures_json_configs_migrate_through_the_command(self):
        repo = json_era(Repo())
        try:
            values = {n: _plain(json.loads((repo.root / config.names(n)[1]).read_text())) for n in config.CONFIGS}
            r = repo.run("config", "migrate")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            for name in config.CONFIGS:
                yaml_rel, json_rel = config.names(name)
                self.assertEqual(config.load(name, repo.root), values[name])
                self.assertIn(f"deleted {json_rel} (git still has it)", r.stdout)
                self.assertIn(f"# {name} settings\n", (repo.root / yaml_rel).read_text())
            self.assertEqual(repo.run("check").returncode, 0)
        finally:
            repo.close()

    def test_comments_top_level_and_nested_and_the_templates_per_key_ones(self):
        self.f.write(PROJECT_JSON, json.dumps({
            "_comment": ["Our settings.", "Second line."],
            "gate": "make check",
            "commits": {"_comment": "Agents commit here.", "by": "agent", "push": "user"},
            "build": {"batch": {"_comment": "Batches of two.", "tasks": 2}},
            "testGlobs": ["tests/**"]}))
        self.f.commit()
        self.assertEqual(self.f.migrate()[0], 0)
        text = (self.f.root / PROJECT_YAML).read_text()
        self.assertTrue(text.startswith("# Our settings.\n# Second line.\n\n# The full gate: a runnable command."), text)
        self.assertIn("# The full gate: a runnable command. `discipline tasks built` runs it, and it passes before "
                      "every commit.\ngate: make check\n", text)
        # The template's comment on `commits`, then the file's own.
        self.assertRegex(text, r"# The commit policy for tools\.[^\n]*\n(#[^\n]*\n)*# Agents commit here\.\ncommits:\n")
        self.assertIn("  # Batches of two.\n  batch:\n    tasks: 2\n", text)
        # Keys the file doesn't have get no comment; a key the template doesn't comment gets none.
        self.assertNotIn("starts the product and checks it from outside", text)
        self.assertNotIn("# The project's name", text)
        self.assertIn("\ntestGlobs: [tests/**]\n", text)
        self.assertNotIn("_comment", text)
        self.assertEqual(config.load("project", self.f.root),
                         {"gate": "make check", "commits": {"by": "agent", "push": "user"},
                          "build": {"batch": {"tasks": 2}}, "testGlobs": ["tests/**"]})

    def test_a_comment_on_a_list_item(self):
        self.f.write(UNITS_JSON, json.dumps({"lenses": ["security"], "units": [
            {"_comment": "The core.", "id": "core", "include": ["src/**"], "lenses": ["security"]}]}))
        self.f.commit()
        self.assertEqual(self.f.migrate()[0], 0)
        self.assertIn("units:\n  # The core.\n  - id: core\n", (self.f.root / UNITS_YAML).read_text())

    def test_template_comments(self):
        text = textwrap.dedent("""\
            # the top of the file

            # a's comment
            a: 1
            b:
              # c's comment,
              # two lines
              c: 2
                # not d's: deeper than it
              d: 3
            # e's
            e:
              - id: x  # items are left out
            """)
        self.assertEqual(config.template_comments(text),
                         {("a",): "a's comment", ("b", "c"): "c's comment,\ntwo lines", ("e",): "e's"})

    def test_dry_run_changes_no_file_and_says_what_it_would_do(self):
        self.f.write(PROFILE_JSON, OWN_PROFILE_JSON)
        self.f.write(PROJECT_JSON, OWN_PROJECT_JSON)
        self.f.commit()
        before = self.f.files()
        rc, out = self.f.migrate(dry_run=True)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.f.files(), before)
        for name in ("profile", "project"):
            yaml_rel, json_rel = config.names(name)
            self.assertIn(f"would write {yaml_rel} (the value of {json_rel}):", out)
            self.assertIn(f"would delete {json_rel}", out)
        self.assertIn("    discipline: 0.8.1\n", out)
        self.assertNotIn("wrote ", out)
        self.assertNotIn("deleted ", out)

    def test_a_second_run_is_a_no_op(self):
        self.assert_migrates({"profile": OWN_PROFILE_JSON, "units": OWN_UNITS_JSON})
        after = self.f.files()
        rc, out = self.f.migrate()
        self.assertEqual(rc, 0)
        self.assertEqual(self.f.files(), after)
        self.assertEqual(out.splitlines(), [f"{PROFILE_YAML}: already YAML, left as it is",
                                            f"{UNITS_YAML}: already YAML, left as it is"])

    def test_both_files_present_is_an_error_with_nothing_written(self):
        self.f.write(PROJECT_JSON, OWN_PROJECT_JSON)
        self.f.write(PROJECT_YAML, "gate: make test\n")
        self.f.write(PROFILE_JSON, OWN_PROFILE_JSON)
        self.f.commit()
        rc, out = self.f.migrate()
        self.assertEqual(rc, 1)
        self.assertIn(f"kept {PROJECT_JSON}: two sources of truth: `{PROJECT_YAML}` and `{PROJECT_JSON}`", out)
        self.assertEqual((self.f.root / PROJECT_YAML).read_text(), "gate: make test\n")
        self.assertEqual((self.f.root / PROJECT_JSON).read_text(), OWN_PROJECT_JSON)
        # The other configs are still migrated.
        self.assertIn(f"deleted {PROFILE_JSON} (git still has it)", out)

    def test_a_value_failing_the_schema_keeps_its_json_file_and_exits_1(self):
        self.f.write(PROJECT_JSON, json.dumps({"gate": 3}))
        self.f.write(UNITS_JSON, "{not json")
        self.f.commit()
        before = self.f.files()
        rc, out = self.f.migrate()
        self.assertEqual(rc, 1)
        self.assertEqual(self.f.files(), before)
        self.assertIn(f"kept {PROJECT_JSON}: `gate` in {PROJECT_JSON} must be a string or null, not 3; nothing written", out)
        self.assertIn(f"kept {UNITS_JSON}: {UNITS_JSON}: not valid JSON", out)
        self.assertTrue(all(line.endswith("nothing written") for line in out.splitlines()), out)

    def test_a_value_that_does_not_round_trip_keeps_its_json_file(self):
        # The YAML text is checked against the JSON value before anything is written: a writer that changed
        # a value (here simulated) stops that file.
        self.f.write(PROJECT_JSON, json.dumps({"gate": "make check"}))
        self.f.commit()
        before = self.f.files()
        with unittest.mock.patch.object(config, "_spaced", lambda text, header: text.replace("make check", "make test")):
            rc, out = self.f.migrate()
        self.assertEqual(rc, 1)
        self.assertEqual(self.f.files(), before)
        self.assertEqual(out, f"kept {PROJECT_JSON}: {PROJECT_YAML} would not load to the value of {PROJECT_JSON}; "
                              "nothing written")

    def test_an_uncommitted_json_file_is_named_as_not_in_git(self):
        self.f.write(PROFILE_JSON, OWN_PROFILE_JSON)
        rc, out = self.f.migrate()
        self.assertEqual(rc, 0)
        self.assertIn(f"deleted {PROFILE_JSON} (it wasn't committed as it was: git doesn't have it; its value is "
                      f"in {PROFILE_YAML})", out)
        self.assertNotIn("git still has it", out)

    def test_no_configs_is_nothing_to_migrate(self):
        self.assertEqual(self.f.migrate(), (0, "no config files: nothing to migrate"))

    def test_the_command_and_its_help(self):
        r = self.f.cli("config", "--help")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("discipline config migrate [--dry-run]", r.stdout)
        self.f.write(PROFILE_JSON, OWN_PROFILE_JSON)
        self.f.commit()
        r = self.f.cli("config", "migrate", "--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(f"would delete {PROFILE_JSON}", r.stdout)
        self.assertTrue((self.f.root / PROFILE_JSON).exists())
        r = self.f.cli("config", "migrate")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(f"deleted {PROFILE_JSON} (git still has it)", r.stdout)


class MigrateChangesNoCheckTest(unittest.TestCase):
    """docs/SPEC.md §6.3: the checks come from before the change, and `config.load_at` compares by value, so
    running `config migrate` on a reviewed repository makes no unit stale."""

    def test_the_command_alone_makes_no_unit_stale(self):
        repo = json_era(Repo())
        try:
            repo.review_everything()
            repo.commit("reviewed")
            r = repo.run("config", "migrate")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            plan = json.loads(repo.run("review", "plan", "--max-units", "10").stdout)
            self.assertEqual(plan["selected"], [])
            self.assertEqual(repo.status_row().count("ok"), len(repo.status_row()))
        finally:
            repo.close()


# ---------------------------------------------------------------- fixtures of `config migrate`
# The bootstrap templates' JSON configs as the plugin shipped them before they became YAML (commit f71d7b3^,
# docs/tasks/configs-in-yaml/05), and this repository's own three JSON configs as they were before
# configs-in-yaml/04 migrated them: kept here, so the migration is tested on them in a temporary folder
# (E5), never on this repository, and stays tested after the files themselves are gone.
TEMPLATE_PROFILE_JSON = r'''{
  "_comment": "The project profile: what kind of product this is. discipline lenses turns it into the review lenses (show / apply / check). Fill it from the bootstrap questions; allowed values are listed in discipline lenses. Re-run `discipline lenses apply` whenever it changes. 'specRules' is null, or switches on the gate check that every business rule in the spec is pinned by a test (see discipline spec-rules). 'ai' lists how the product uses models (rag, assistive, agentic; [] for none); with any mode, 'aiEvals' says where prompts and their eval sets live (see discipline ai-evals). 'decisionsElsewhere' lists folders of decisions recorded before discipline was adopted (e.g. [\"docs/adr\"]), which stay where they are and are searched too. 'overrides' turns a lens on or off by hand, with the reason ('add', 'remove'), or replaces a built-in lens's rule ('rules': {lens: {when, why}}). 'customLenses' adds the project's own lenses, {name: {checklist, why, secondOpinion?, when?}}: create one with `discipline lenses new`; with 'when', it is on only while that rule holds.",
  "product": "<PROJECT>: one line on what it is and who it is for",
  "kinds": [],
  "languages": ["en"],
  "interfaces": [],
  "performance": "normal",
  "data": "<PROJECT>: the sensitive data it holds (personal data, payments, health, several tenants), or none",
  "specRules": null,
  "ai": [],
  "aiEvals": null,
  "decisionsElsewhere": [],
  "customLenses": {},
  "overrides": {
    "add": {},
    "remove": {}
  }
}
'''

TEMPLATE_PROJECT_JSON = r'''{
  "_comment": "This project's settings for the review-loop workflow; the workflow itself is generic. Every field is optional: a missing one uses the workflow's generic default. A worked example is in /discipline:stack (reference/examples/go-react-postgres.md). `gate` must be a runnable command: `discipline tasks built` runs it. `affectedGate` (optional; empty means none) is a command that runs only the checks affected by the changed files, which builders and fixers run through `discipline gate --affected` while building (the full gate still runs before every commit): it gets the changed files in place of `{files}` (space separated, shell quoted) or, without `{files}`, on standard input, one per line; the stack's own tools decide what is affected (examples: Go's test cache, `nx affected`, `pytest --testmon`). `smoke` (optional; empty means none) is a command that starts the product and checks it from outside (examples: an HTTP health check after start-up, a browser script, a run of the CLI), for products with something to run (web apps, services, mobile and desktop apps): `discipline tasks built --strict` and `discipline build commit` run it after the gate passes, a failure fails like the gate's, and the commit's `Verified:` line names it; it gets 300 seconds unless given as {\"command\": \"...\", \"timeout\": seconds}, and its process group is stopped when it ends (what it starts outside that group, such as containers or detached daemons, it stops itself, for example with a trap that runs `docker compose down`); lint and tests stay the gate.`testGlobs` says which files are tests (fnmatch globs like units.json, such as **/test_* or src/**/*.spec.ts; left out, as here, the generic defaults apply: test_*, *_test.*, *.test.*, *.spec.*, tests/, test/, __tests__/, spec/, specs/). `build` sets the build loop: `concurrency` (tasks built at once; more than 1 builds in parallel worktrees), `maxTasks` per run and `batch` (`{\"tasks\": N, \"lines\": M}`: how many tasks, and changed lines of code, it builds before one review, one full gate and one commit for them all; 1 task by default, and always 1 without an `affectedGate`; retro proposes a larger batch only once the records show it costs no first-time quality). `commits` is the commit policy for tools: `by` (user | agent: whether the build loop commits), `push` (user | agent: whether the build loop pushes the branch to its upstream after each commit, with `discipline build push`, never forced; user when absent), `pushDefault` (true lets it push the default branch; false when absent),`granularity` (task | proposal: per proposal means a branch per proposal, a commit per task on it, squash-merged) and `since` (the date this policy took effect; commits after it carry Task:/Proposal: trailers). `.agents/WORKING.md` \"Git\" says the same in words, and `discipline check` fails when `by` or `push` disagrees with it.",
  "name": "<PROJECT>",
  "docs": "CLAUDE.md and docs/SPEC.md",
  "gate": "make check",
  "affectedGate": "",
  "smoke": "",
  "fixGate": "`make lint` and `discipline check`",
  "affectedTests": "the test files covering the files you changed, and those of modules importing them",
  "targetedChecks": "the single test files or packages you touched, and the linter for the touched part of the repo",
  "scriptCheckable": "lockfiles (check them through the manifest, `git diff` and targeted searches)",
  "deltaFocus": "bugs or regressions introduced, new code without tests (or tests that don't assert the behaviour), and tests weakened or re-pinned to match the code without a spec change or decision behind it",
  "_adapt": "ADAPT: set name, gate, affectedGate (or leave it empty), smoke (or leave it empty when there is nothing to run), fixGate, affectedTests and targetedChecks to this project's commands; add translation catalogues to scriptCheckable if localisation is on",
  "build": {
    "concurrency": 1,
    "maxTasks": 8,
    "batch": {
      "tasks": 1
    }
  },
  "commits": {
    "by": "user",
    "push": "user",
    "granularity": "task",
    "since": "<YYYY-MM-DD>"
  }
}
'''

TEMPLATE_UNITS_JSON = r'''{
  "_comment": "Review units for the review-loop workflow (ADAPT: replace the example units with your repository's). The 'lenses' list is written by `discipline lenses apply` from .agents/profile.json; don't edit it by hand. Each unit is reviewed by the listed lenses; a (unit, lens) pair is re-reviewed only when its content hash changes. 'context' lists, per lens, files outside the unit whose changes also make that lens stale (e.g. the API contract for the contracts lens). Order = priority for never-reviewed units: put security-sensitive units first. Globs are fnmatch patterns on repo-relative paths ('*' matches within one path segment, '**' across segments). 'exclude' wins over 'include'. Every file under 'roots' must belong to exactly one unit (discipline check fails otherwise). Generated files and build output go in globalExclude; lockfiles do not: they belong to the dependencies unit, so a dependency change is reviewed. 'human': true (optional, false when absent) marks a unit that always needs a person (billing, user data, security, logging in, credentials, where the product has them): the build loop builds, verifies and reviews a task that changes it, but it is committed only once a person approves it with `discipline build approve <task>`.",
  "lenses": [
    "security",
    "behaviour",
    "tests",
    "architecture",
    "duplication",
    "simplicity",
    "performance",
    "supply-chain",
    "contracts",
    "ai",
    "localisation"
  ],
  "globalExclude": [
    "**/node_modules/**",
    "**/__pycache__/**",
    "**/*.pyc",
    ".claude/review/**",
    "**/dist/**",
    "**/coverage/**",
    "**/*.png",
    "**/*.svg"
  ],
  "roots": [
    "src/",
    "tests/",
    "api/",
    "scripts/",
    ".github/",
    "Makefile",
    "Dockerfile",
    "package.json",
    "package-lock.json",
    "prompts/",
    "evals/"
  ],
  "units": [
    {
      "id": "auth",
      "include": [
        "src/auth/**",
        "tests/auth/**"
      ],
      "lenses": [
        "security",
        "behaviour",
        "tests",
        "architecture",
        "duplication",
        "simplicity",
        "performance",
        "contracts"
      ],
      "context": {
        "contracts": [
          "api/**"
        ]
      }
    },
    {
      "id": "dependencies",
      "include": [
        "package.json",
        "package-lock.json",
        "Dockerfile",
        ".github/**"
      ],
      "lenses": [
        "supply-chain",
        "security"
      ]
    },
    {
      "id": "core",
      "include": [
        "src/**",
        "tests/**"
      ],
      "exclude": [
        "src/auth/**",
        "tests/auth/**",
        "src/ai/**",
        "tests/ai/**"
      ],
      "lenses": [
        "security",
        "behaviour",
        "tests",
        "architecture",
        "duplication",
        "simplicity",
        "performance",
        "contracts",
        "localisation"
      ],
      "context": {
        "contracts": [
          "api/**"
        ]
      }
    },
    {
      "id": "ai",
      "include": [
        "src/ai/**",
        "tests/ai/**",
        "prompts/**",
        "evals/**"
      ],
      "lenses": [
        "ai",
        "security",
        "behaviour",
        "tests",
        "architecture",
        "simplicity"
      ]
    },
    {
      "id": "api-contract",
      "include": [
        "api/**"
      ],
      "lenses": [
        "contracts",
        "architecture"
      ]
    },
    {
      "id": "infra",
      "include": [
        "scripts/**",
        "Makefile"
      ],
      "lenses": [
        "security",
        "architecture",
        "duplication"
      ]
    }
  ]
}
'''

OWN_PROFILE_JSON = r'''{
  "_comment": "The project profile: what kind of product this is. discipline lenses turns it into the review lenses (show / apply / check). Fill it from the bootstrap questions; allowed values are listed in discipline lenses. Re-run `discipline lenses apply` whenever it changes. 'specRules' is null, or switches on the gate check that every business rule in the spec is pinned by a test (see discipline spec-rules). 'ai' lists how the product uses models (rag, assistive, agentic; [] for none); with any mode, 'aiEvals' says where prompts and their eval sets live (see discipline ai-evals). 'decisionsElsewhere' lists folders of decisions recorded before discipline was adopted (e.g. [\"docs/adr\"]), which stay where they are and are searched too. 'overrides' turns a lens on or off by hand, with the reason. 'customLenses' adds the project's own lenses, {name: {checklist, why, secondOpinion?}}: create one with `discipline lenses new`.",
  "discipline": "0.8.1",
  "product": "discipline: a Claude Code plugin and CLI that give coding agents a dependable working method (spec first, one gate, incremental multi-agent review, tasks and assumptions, handover files), for teams who let agents work unattended",
  "kinds": [
    "cli",
    "library"
  ],
  "languages": [
    "en"
  ],
  "interfaces": [
    "published-library"
  ],
  "performance": "minor",
  "data": "none of its own; it runs hooks and commands inside users' Claude Code sessions and repositories",
  "specRules": null,
  "ai": [],
  "aiEvals": null,
  "decisionsElsewhere": [],
  "customLenses": {},
  "overrides": {
    "add": {
      "ai": "the skills, the lens checklists and the review-loop workflow are prompts that drive agents; ai stays [] until they have eval sets"
    },
    "remove": {}
  }
}
'''

OWN_PROJECT_JSON = r'''{
  "_comment": "This project's settings for the review-loop workflow; the workflow itself is generic. Every field is optional: a missing one uses the workflow's generic default. A worked example is in /discipline:stack (reference/examples/go-react-postgres.md).",
  "name": "discipline",
  "docs": "CLAUDE.md, the plugin's skills (plugins/discipline/skills/, which are the method's specification), README.md and CHANGELOG.md",
  "gate": "make check",
  "affectedGate": "python3 .github/affected.py {files}",
  "fixGate": "`make lint` (syntax of every Python module and of the workflow) and `plugins/discipline/bin/discipline check`",
  "affectedTests": "the test modules in plugins/discipline/tests/ covering the modules you changed (python3 -m unittest tests.test_<name>, run in plugins/discipline); test_team and test_tasks exercise most modules end to end",
  "targetedChecks": "python3 -m unittest tests.test_<module> in plugins/discipline, and `node -e` parsing of review-loop.js",
  "scriptCheckable": "",
  "deltaFocus": "bugs or regressions introduced, new code without tests (or tests that don't assert the behaviour), and tests weakened or re-pinned to match the code without a spec change or decision behind it",
  "testGlobs": [
    "plugins/discipline/tests/**"
  ],
  "build": {
    "concurrency": 1,
    "maxTasks": 8,
    "batch": {
      "tasks": 3
    }
  },
  "commits": {
    "by": "agent",
    "push": "user",
    "granularity": "task",
    "since": "2026-12-01"
  }
}
'''

OWN_UNITS_JSON = r'''{
  "_comment": "Review units for the review-loop workflow (ADAPT: replace the example units with your repository's). The 'lenses' list is written by `discipline lenses apply` from .agents/profile.json; don't edit it by hand. Each unit is reviewed by the listed lenses; a (unit, lens) pair is re-reviewed only when its content hash changes. 'context' lists, per lens, files outside the unit whose changes also make that lens stale (e.g. the API contract for the contracts lens). Order = priority for never-reviewed units: put security-sensitive units first. Globs are fnmatch patterns on repo-relative paths ('*' matches within one path segment, '**' across segments). 'exclude' wins over 'include'. Every file under 'roots' must belong to exactly one unit (discipline check fails otherwise). Generated files and build output go in globalExclude; lockfiles do not: they belong to the dependencies unit, so a dependency change is reviewed.",
  "lenses": [
    "security",
    "behaviour",
    "tests",
    "architecture",
    "duplication",
    "simplicity",
    "supply-chain",
    "contracts",
    "ai"
  ],
  "globalExclude": [
    "**/__pycache__/**",
    "**/*.pyc",
    ".claude/review/**",
    "**/dist/**",
    "**/*.egg-info/**"
  ],
  "roots": [
    "plugins/discipline/",
    ".claude-plugin/",
    "README.md",
    "PRACTICE.md",
    "CHANGELOG.md",
    "LICENSE",
    "Makefile",
    ".github/"
  ],
  "units": [
    {
      "id": "review-loop",
      "include": [
        "plugins/discipline/agents/**",
        "plugins/discipline/hooks/readonly_guard.py",
        "plugins/discipline/src/discipline/lenses.py",
        "plugins/discipline/src/discipline/lenses.yaml",
        "plugins/discipline/src/discipline/prompt.py",
        "plugins/discipline/src/discipline/review.py",
        "plugins/discipline/tests/parse_workflow.js",
        "plugins/discipline/tests/run_workflow.js",
        "plugins/discipline/tests/test_build_loop.py",
        "plugins/discipline/tests/test_checks_from_base.py",
        "plugins/discipline/tests/test_guard.py",
        "plugins/discipline/tests/test_lenses.py",
        "plugins/discipline/tests/test_prompt.py",
        "plugins/discipline/tests/test_review.py",
        "plugins/discipline/tests/test_review_context.py",
        "plugins/discipline/workflows/**"
      ],
      "lenses": [
        "security",
        "behaviour",
        "tests",
        "architecture",
        "duplication",
        "simplicity",
        "contracts",
        "ai"
      ],
      "context": {
        "contracts": [
          "CHANGELOG.md"
        ]
      }
    },
    {
      "id": "gate",
      "include": [
        "plugins/discipline/src/discipline/check.py",
        "plugins/discipline/src/discipline/spec_rules.py",
        "plugins/discipline/src/discipline/ai_evals.py",
        "plugins/discipline/src/discipline/handover.py",
        "plugins/discipline/tests/test_check.py"
      ],
      "lenses": [
        "security",
        "behaviour",
        "tests",
        "architecture",
        "duplication",
        "simplicity",
        "contracts"
      ],
      "context": {
        "contracts": [
          "CHANGELOG.md"
        ]
      }
    },
    {
      "id": "records",
      "include": [
        "plugins/discipline/hooks/session_hooks.py",
        "plugins/discipline/src/discipline/assumptions.py",
        "plugins/discipline/src/discipline/build.py",
        "plugins/discipline/src/discipline/decisions.py",
        "plugins/discipline/src/discipline/frontmatter.py",
        "plugins/discipline/src/discipline/gate.py",
        "plugins/discipline/src/discipline/proposals.py",
        "plugins/discipline/src/discipline/tasks.py",
        "plugins/discipline/src/discipline/trace.py",
        "plugins/discipline/src/discipline/work.py",
        "plugins/discipline/tests/test_assumptions.py",
        "plugins/discipline/tests/test_build.py",
        "plugins/discipline/tests/test_decisions.py",
        "plugins/discipline/tests/test_gate_cache.py",
        "plugins/discipline/tests/test_proposals.py",
        "plugins/discipline/tests/test_tasks.py",
        "plugins/discipline/tests/test_team.py",
        "plugins/discipline/tests/test_trace.py",
        "plugins/discipline/src/discipline/yamlconf.py",
        "plugins/discipline/tests/test_yamlconf.py",
        "plugins/discipline/tests/yaml_cases/**",
        "plugins/discipline/src/discipline/config.py",
        "plugins/discipline/tests/test_config.py"
      ],
      "lenses": [
        "security",
        "behaviour",
        "tests",
        "architecture",
        "duplication",
        "simplicity",
        "contracts"
      ],
      "context": {
        "contracts": [
          "CHANGELOG.md"
        ]
      }
    },
    {
      "id": "feedback",
      "include": [
        "plugins/discipline/src/discipline/signals.py",
        "plugins/discipline/src/discipline/report.py",
        "plugins/discipline/src/discipline/overlays.py",
        "plugins/discipline/tests/test_signals.py",
        "plugins/discipline/tests/test_report.py",
        "plugins/discipline/tests/test_overlays.py"
      ],
      "lenses": [
        "security",
        "behaviour",
        "tests",
        "architecture",
        "duplication",
        "simplicity",
        "contracts"
      ],
      "context": {
        "contracts": [
          "CHANGELOG.md"
        ]
      }
    },
    {
      "id": "cli",
      "include": [
        "plugins/discipline/src/discipline/cli.py",
        "plugins/discipline/src/discipline/__init__.py",
        "plugins/discipline/src/discipline/__main__.py",
        "plugins/discipline/src/discipline/init.py",
        "plugins/discipline/src/discipline/doc.py",
        "plugins/discipline/src/discipline/plugin.py",
        "plugins/discipline/bin/**",
        "plugins/discipline/tests/test_plugin.py"
      ],
      "lenses": [
        "security",
        "behaviour",
        "tests",
        "architecture",
        "duplication",
        "simplicity",
        "contracts"
      ],
      "context": {
        "contracts": [
          "CHANGELOG.md"
        ]
      }
    },
    {
      "id": "method",
      "include": [
        "plugins/discipline/skills/**",
        "README.md",
        "PRACTICE.md",
        "plugins/discipline/README.md",
        "CHANGELOG.md"
      ],
      "lenses": [
        "behaviour",
        "ai",
        "contracts",
        "duplication",
        "simplicity",
        "security"
      ]
    },
    {
      "id": "packaging",
      "include": [
        "plugins/discipline/pyproject.toml",
        "plugins/discipline/.claude-plugin/**",
        ".claude-plugin/**",
        "plugins/discipline/hooks/hooks.json",
        "LICENSE",
        "Makefile",
        ".github/**"
      ],
      "lenses": [
        "supply-chain",
        "security",
        "contracts",
        "architecture"
      ]
    }
  ]
}
'''


if __name__ == "__main__":
    unittest.main()
