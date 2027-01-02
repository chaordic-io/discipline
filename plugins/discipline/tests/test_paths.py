"""One table of locations (docs/proposals/agents-md-and-discipline-home.md §3.1; docs/SPEC.md §5 "Where
discipline's files are"): each location's new place if it exists, else its old one if that exists, else the
new one; a location in both places a `discipline check` problem naming both. Every location in each state
(new only, old only, neither, both), in real git repositories in temporary folders (tests/test_team.py
`Repo`, E5), never mocked and never this repository."""
import re
import shutil
import sys
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from discipline import build, config, gate, paths, proposals, signals, tasks, work, worktrees  # noqa: E402
from test_team import NEW, OLD, Repo, to_new_layout  # noqa: E402

SRC = PLUGIN / "src" / "discipline"

STATES = ("new only", "old only", "neither", "both")

# What each location holds in a test: a config's YAML text, a folder's one file, a file's text.
CONTENT = {"profile": "discipline: test\n", "project": "gate: 'true'\n", "units": "units: []\n"}


def remove(root: Path, rel: str, kind: str) -> None:
    """Location `rel` of `kind` removed from `root`, whatever it holds."""
    target = root / rel
    if kind == paths.CONFIG:
        for ext in paths.CONFIG_EXTENSIONS:
            target.with_name(target.name + ext).unlink(missing_ok=True)
    elif kind == paths.DIR:
        shutil.rmtree(target, ignore_errors=True)
    else:
        target.unlink(missing_ok=True)


def make(root: Path, name: str, rel: str, kind: str, ext: str = ".yaml") -> None:
    """Location `name` created at `rel` under `root`: a config's file (`ext`), a folder with a record in it,
    a file."""
    target = root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    if kind == paths.CONFIG:
        target.with_name(target.name + ext).write_text(CONTENT[name] if ext == ".yaml" else "{}\n")
    elif kind == paths.DIR:
        target.mkdir(exist_ok=True)
        (target / "ledger.jsonl").write_text("")
    else:
        target.write_text(f"# {name}\n")


def put(root: Path, name: str, state: str) -> None:
    """Location `name` in `state` at `root`: everything of it removed, then created where the state says."""
    loc = paths.LOCATIONS[name]
    remove(root, loc.new, loc.kind)
    remove(root, loc.old, loc.kind)
    if state in ("new only", "both"):
        make(root, name, loc.new, loc.kind)
    if state in ("old only", "both"):
        make(root, name, loc.old, loc.kind)


class FallbackTest(unittest.TestCase):
    def setUp(self):
        self.repo = Repo()  # set up by `init`: the pre-0.9 layout (CLAUDE.md, .claude/review/)
        self.addCleanup(shutil.rmtree, self.repo.root, True)

    def test_the_table_has_each_location_with_its_new_and_old_place(self):
        table = {n: (loc.new, loc.old, loc.kind) for n, loc in paths.LOCATIONS.items()}
        self.assertEqual(table, {
            "instructions": ("AGENTS.md", "CLAUDE.md", paths.FILE),
            "project": (".discipline/project", ".claude/review/project", paths.CONFIG),
            "units": (".discipline/units", ".claude/review/units", paths.CONFIG),
            "review": (".discipline/review", ".claude/review", paths.DIR),
            "build": (".discipline/build", ".claude/build", paths.DIR),
            "profile": (".agents/profile", ".agents/profile", paths.CONFIG),
        })

    def test_every_location_in_each_state(self):
        root = self.repo.root
        for name, loc in paths.LOCATIONS.items():
            for state in STATES:
                with self.subTest(name=name, state=state):
                    put(root, name, state)
                    want = loc.old if state == "old only" else loc.new
                    # The build scratch in neither place follows the review records, here in their old place
                    # (docs/decisions/2027-01-02-the-build-scratch-in-neither-place-follows-the-review-record.md).
                    if state == "neither" and loc.follows:
                        want = loc.old
                    self.assertEqual(paths.rel(name, root), want)
                    self.assertEqual(paths.get(name, root), root / want)
                    both = state == "both" and loc.new != loc.old
                    self.assertEqual(paths.in_both(name, root), both)
                    problems = [p for p in paths.both_places(root) if p.startswith(f"{name}:")]
                    if both and name not in paths.BOTH_ALLOWED:
                        self.assertEqual(len(problems), 1, problems)
                        self.assertIn(f"`{paths.shown(name, loc.new)}`", problems[0])
                        self.assertIn(f"`{paths.shown(name, loc.old)}`", problems[0])
                        self.assertIn("`discipline migrate`", problems[0])
                    else:
                        self.assertEqual(problems, [])
            put(root, name, "old only")  # back to the layout init wrote, for the next location

    def test_a_layout_init_wrote_has_no_problem_and_resolves_to_the_old_places(self):
        """The pre-0.9 layout reads as it always did: every location that init wrote in its old place."""
        root = self.repo.root
        self.assertEqual(paths.both_places(root), [])
        self.assertEqual(paths.rel("instructions", root), "CLAUDE.md")
        self.assertEqual(paths.rel("project", root), ".claude/review/project")
        self.assertEqual(paths.rel("units", root), ".claude/review/units")
        self.assertEqual(paths.rel("review", root), ".claude/review")
        self.assertEqual(paths.rel("profile", root), ".agents/profile")

    def test_a_config_exists_by_its_json_file_too(self):
        root = self.repo.root
        put(root, "units", "neither")
        make(root, "units", ".claude/review/units", paths.CONFIG, ext=".json")
        self.assertEqual(paths.rel("units", root), ".claude/review/units")
        make(root, "units", ".discipline/units", paths.CONFIG, ext=".json")
        self.assertEqual(paths.rel("units", root), ".discipline/units")
        self.assertTrue(paths.in_both("units", root))

    def test_the_wrong_kind_is_not_the_location(self):
        """A file where a folder belongs (or a folder where a file does) isn't the location."""
        root = self.repo.root
        root.joinpath(".discipline").mkdir(exist_ok=True)
        root.joinpath(".discipline/review").write_text("not a folder\n")
        self.assertEqual(paths.rel("review", root), ".claude/review")
        root.joinpath("AGENTS.md").mkdir()
        self.assertEqual(paths.rel("instructions", root), "CLAUDE.md")
        self.assertFalse(paths.in_both("instructions", root))

    def test_an_old_review_folder_holding_only_the_configs_is_not_a_second_place(self):
        """`.claude/review/` with only project and units in it (records moved, configs not yet) isn't the
        review records in two places; the configs are their own locations."""
        root = self.repo.root
        old = root / ".claude/review"
        for p in old.iterdir():
            if p.name not in ("project.yaml", "units.yaml", "project.json", "units.json"):
                shutil.rmtree(p) if p.is_dir() else p.unlink()
        make(root, "review", ".discipline/review", paths.DIR)
        self.assertEqual(paths.rel("review", root), ".discipline/review")
        self.assertFalse(paths.in_both("review", root))
        self.assertEqual(paths.both_places(root), [])
        (old / "history.jsonl").write_text("")
        self.assertTrue(paths.in_both("review", root))
        self.assertEqual(len(paths.both_places(root)), 1)

    def test_the_build_scratch_in_neither_place_follows_the_review_records(self):
        """A fresh worktree has no build scratch (git-ignored): it goes where the review records are, so a
        pre-0.9 repository's builder writes its task file where that layout's hooks read it."""
        root = self.repo.root
        put(root, "build", "neither")
        self.assertEqual(paths.rel("build", root), ".claude/build")
        put(root, "review", "new only")
        self.assertEqual(paths.rel("build", root), ".discipline/build")
        put(root, "build", "old only")  # one there already is used where it is
        self.assertEqual(paths.rel("build", root), ".claude/build")
        shutil.rmtree(root / ".claude")
        put(root, "review", "neither")
        put(root, "build", "neither")
        self.assertEqual(paths.rel("build", root), ".discipline/build", "a repository with neither: the new place")

    def test_prefixes_name_both_places_of_each_location(self):
        self.assertEqual(paths.prefixes("review", "build"),
                         (".discipline/review/", ".claude/review/", ".discipline/build/", ".claude/build/"))
        self.assertEqual(paths.prefixes("project"), (".discipline/project.yaml", ".discipline/project.json",
                                                     ".claude/review/project.yaml", ".claude/review/project.json"))
        self.assertEqual(paths.prefixes("instructions", "profile"),
                         ("AGENTS.md", "CLAUDE.md", ".agents/profile.yaml", ".agents/profile.json"))
        self.assertEqual(paths.under("review", self.repo.root, "runs.jsonl"), ".claude/review/runs.jsonl")

    def test_pre09_names_the_locations_read_from_their_old_place(self):
        root = self.repo.root
        self.assertEqual(paths.pre09(root), ["instructions", "project", "units", "review"])
        for name in ("project", "units", "review"):
            put(root, name, "new only")
        self.assertEqual(paths.pre09(root), ["instructions"])
        (root / "AGENTS.md").write_text("# rules\n")
        self.assertEqual(paths.pre09(root), [], "CLAUDE.md beside AGENTS.md is the new layout")

    def test_a_name_the_table_lacks_is_a_key_error(self):
        with self.assertRaises(KeyError):
            paths.rel("nowhere", self.repo.root)


class ConfigFromPathsTest(unittest.TestCase):
    """`config` resolves its files through `paths`: the `.yaml`/`.json` rule inside the folder chosen."""

    def setUp(self):
        self.repo = Repo()
        self.addCleanup(shutil.rmtree, self.repo.root, True)

    def test_the_config_places_are_the_tables(self):
        for name in config.CONFIGS:
            loc = paths.LOCATIONS[name]
            self.assertEqual(config.PLACES[name], (loc.new, loc.old))
            self.assertEqual(config.CONFIGS[name], loc.old)

    def test_each_state_reads_from_the_place_in_use(self):
        root = self.repo.root
        for name in ("project", "units"):
            loc = paths.LOCATIONS[name]
            for state in STATES:
                with self.subTest(name=name, state=state):
                    put(root, name, state)
                    want = loc.old if state == "old only" else loc.new
                    self.assertEqual(config.rel(name, root), f"{want}.yaml")
                    self.assertEqual(config.names(name, root), (f"{want}.yaml", f"{want}.json"))
                    self.assertEqual(config.exists(name, root), state != "neither")
                    if state == "neither":
                        self.assertIsNone(config.load(name, root, default=None, validate=False))
                    else:
                        self.assertEqual(config.load(name, root, validate=False),
                                         config.parse(CONTENT[name], "x.yaml")[0])
            put(root, name, "old only")

    def test_the_json_rule_applies_inside_the_chosen_folder(self):
        root = self.repo.root
        put(root, "units", "neither")
        make(root, "units", ".discipline/units", paths.CONFIG, ext=".json")
        self.assertEqual(config.rel("units", root), ".discipline/units.json")
        self.assertEqual(config.old_format(root), [".discipline/units.json"])
        make(root, "units", ".discipline/units", paths.CONFIG)
        with self.assertRaises(config.ConfigError) as e:
            config.load("units", root)
        self.assertEqual(e.exception.reason, "both")

    def test_both_places_is_a_check_problem_naming_both(self):
        root = self.repo.root
        units = (root / ".claude/review/units.yaml").read_text()
        (root / ".discipline").mkdir(exist_ok=True)
        (root / ".discipline/units.yaml").write_text(units)
        problems = [i for i in config.report(root).issues if i.section == "layout"]
        self.assertEqual([i.level for i in problems], [config.PROBLEM])
        self.assertIn("`.discipline/units.yaml|json`", problems[0].message)
        self.assertIn("`.claude/review/units.yaml|json`", problems[0].message)
        r = self.repo.run("check")
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("discipline migrate", r.stdout + r.stderr)

    def test_load_at_a_tree_reads_the_place_that_tree_has(self):
        """A tree from before 0.9 has the old place, a later one the new: `load_at` reads each; a tree with
        neither is missing, named by the new place."""
        r = self.repo
        old_tree = r.git("rev-parse", "HEAD").strip()
        old_value = config.load("project", r.root, validate=False)
        (r.root / ".discipline").mkdir(exist_ok=True)
        r.git("mv", ".claude/review/project.yaml", ".discipline/project.yaml")
        r.write(".discipline/project.yaml", "gate: 'true'\n")
        r.commit("project in the new place")
        self.assertEqual(config.load_at("HEAD", "project", validate=False, root=r.root), {"gate": "true"})
        self.assertEqual(config.load_at(old_tree, "project", validate=False, root=r.root), old_value)
        r.git("rm", "-q", ".discipline/project.yaml")
        r.commit("no project")
        self.assertIsNone(config.load_at("HEAD", "project", default=None, root=r.root))
        with self.assertRaises(config.ConfigError) as e:
            config.load_at("HEAD", "project", root=r.root)
        self.assertEqual((e.exception.reason, e.exception.file), ("missing", ".discipline/project.yaml"))

    def test_the_template_is_found_for_either_place(self):
        for name in ("project", "units"):
            self.assertIsNotNone(config.template_file(name), name)


class EveryReaderThroughPathsTest(unittest.TestCase):
    """docs/proposals/agents-md-and-discipline-home.md §3.1, §6 step 2: every module that reads or writes a
    location gets it from `paths`; no literal place of the review records or the build scratch is left in the
    CLI's code outside the table, in any spelling, nor in its help texts and messages."""

    # `.claude` then `review` or `build` with only punctuation between: a path string, `Path(".claude") /
    # "review"`, `'.claude' / 'build'`, `".claude", "review"` and f-strings alike.
    SPELLING = re.compile(r"\.claude\W{1,8}(review|build)\b")

    def names_a_place(self, line: str) -> bool:
        """Whether source `line` names an old place literally (the grep's predicate)."""
        return self.SPELLING.search(line) is not None

    def test_no_literal_place_outside_the_table(self):
        found = []
        for file in sorted(SRC.rglob("*.py")):
            if file.name == "paths.py":
                continue
            for n, line in enumerate(file.read_text(encoding="utf-8").splitlines(), 1):
                if self.names_a_place(line):
                    found.append(f"{file.relative_to(SRC)}:{n}: {line.strip()}")
        self.assertEqual(found, [], "name the place through `paths` (paths.get, paths.under, paths.prefixes)")

    def test_the_grep_finds_each_spelling(self):
        """The grep flags the ways the old places have been written in the sources, and passes a line that
        names them through `paths`."""
        written = ('RUNS_LOG = Path(".claude") / "review" / "runs.jsonl"',
                   'f = review.ROOT / ".claude" / "build" / TASK_FILE',
                   "d = root / '.claude' / 'review'",
                   'LOG = ".claude/review/runs.jsonl"',
                   "SCRATCH = '.claude/build'",
                   'p = f"{root}/.claude/review/{name}"',
                   'Path(root, ".claude", "build", "task.json")')
        for line in written:
            with self.subTest(line):
                self.assertTrue(self.names_a_place(line))
        for line in ('paths.get("review", root)', 'paths.under("build", root, "task.json")',
                     'Path(".claude") / "settings.json"'):
            with self.subTest(line):
                self.assertFalse(self.names_a_place(line))

    def test_the_record_lists_are_one_list(self):
        """tasks and signals share the table's list of records, so a location added to it counts in both."""
        self.assertIs(tasks.RECORDS, paths.RECORDS)
        self.assertIs(signals.RECORDS, paths.RECORDS)
        self.assertIs(tasks.REVIEW_RECORDS, paths.REVIEW_RECORDS)
        self.assertEqual(paths.RECORDS, ("docs/", ".agents/", *paths.prefixes("review", "project", "units")))

    def test_the_record_lists_hold_both_layouts(self):
        """The lists of records a change may touch besides its paths, built from the table, mean the same in
        either layout and in one half migrated."""
        review_both = set(paths.prefixes("review"))
        configs_both = set(paths.prefixes("project", "units"))
        for name, records in (("tasks.RECORDS", tasks.RECORDS), ("tasks.COMMIT_RECORDS", tasks.COMMIT_RECORDS),
                              ("signals.RECORDS", signals.RECORDS), ("proposals.RECORDS", proposals.RECORDS),
                              ("build.LOOP_STATE", build.LOOP_STATE), ("gate.CODE_RECORDS", gate.CODE_RECORDS)):
            with self.subTest(name):
                self.assertLessEqual(review_both | configs_both, set(records))
        self.assertLessEqual(set(paths.prefixes("build")), set(build.LOOP_STATE) & set(gate.CODE_RECORDS))
        self.assertLessEqual(review_both, set(work.NOT_WORK))
        self.assertEqual({k for k in tasks.REVIEW_APPENDED if k.endswith("/ledger.jsonl")},
                         {".discipline/review/ledger.jsonl", ".claude/review/ledger.jsonl"})
        self.assertEqual(worktrees.REVIEW_STATE, ("run.json",))


class LayoutWarningTest(unittest.TestCase):
    """§3.5: through 0.9.x a repository on the pre-0.9 layout is read where it is, and `discipline check` warns
    once, "this repository uses the pre-0.9 layout: run `discipline migrate`"; never a problem."""

    def repo(self, layout: str) -> Repo:
        r = Repo(layout=layout)
        self.addCleanup(r.close)
        return r

    def warnings(self, r: Repo) -> list[str]:
        out = r.run("check", "--json")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        import json  # noqa: PLC0415
        return [w for w in json.loads(out.stdout)["warnings"] if w.startswith("layout:")]

    def test_the_old_layout_is_warned_about_once(self):
        r = self.repo(OLD)
        self.assertEqual(self.warnings(r), [f"layout: {paths.PRE09_WARNING}"])
        self.assertEqual(paths.PRE09_WARNING, "this repository uses the pre-0.9 layout: run `discipline migrate`")
        out = r.run("check")
        self.assertEqual(out.stdout.count("pre-0.9 layout"), 1, out.stdout)
        self.assertIn("0 problems", out.stdout)

    def test_the_new_layout_is_not_warned_about(self):
        r = self.repo(NEW)
        self.assertEqual(paths.pre09(r.root), [])
        self.assertEqual(self.warnings(r), [])

    def test_half_moved_is_still_one_warning(self):
        r = self.repo(OLD)
        (r.root / ".discipline").mkdir(exist_ok=True)
        r.git("mv", ".claude/review/project.yaml", ".discipline/project.yaml")
        self.assertEqual(paths.pre09(r.root), ["instructions", "units", "review"])
        self.assertEqual(self.warnings(r), [f"layout: {paths.PRE09_WARNING}"])


class NewLayoutRepoTest(unittest.TestCase):
    """The test repositories on the 0.9 layout (`test_team.Repo(layout=NEW)`, `to_new_layout`) that the suites
    run in too (tests/test_new_layout_*.py): every location in its new place, and the CLI writes its records
    there, nothing under .claude/."""

    def test_every_location_is_in_its_new_place_and_the_records_go_there(self):
        r = Repo(layout=NEW)
        self.addCleanup(r.close)
        for name, loc in paths.LOCATIONS.items():
            self.assertEqual(paths.rel(name, r.root), loc.new, name)
        self.assertEqual(paths.both_places(r.root), [])
        self.assertEqual((r.root / "CLAUDE.md").read_text(), "@AGENTS.md\n")
        r.review_everything()
        self.assertTrue((r.root / ".discipline/review/ledger.jsonl").is_file())
        self.assertTrue((r.root / ".discipline/review/history.jsonl").is_file())
        self.assertFalse((r.root / ".claude/review").exists())
        self.assertEqual(r.try_git("check-ignore", "-q", ".discipline/review/run.json").returncode, 0)
        attr = r.try_git("check-attr", "merge", ".discipline/review/ledger.jsonl").stdout
        self.assertIn("merge: union", attr)

    def test_a_snapshot_where_the_records_folder_is_not_there_yet(self):
        """Regression: on the 0.9 layout a fresh worktree has no .discipline/review/ until its first record
        (the pre-0.9 folder held the configs, so it always existed), and `review plan`'s snapshot failed
        because git could not make its index's lock file there."""
        r = Repo(layout=NEW)
        self.addCleanup(r.close)
        shutil.rmtree(r.root / ".discipline/review", ignore_errors=True)
        out = r.run("review", "plan", "--max-units", "1")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertTrue((r.root / ".discipline/review/run.json").is_file())

    def test_to_new_layout_moves_an_init_layout(self):
        r = Repo(layout=OLD)
        self.addCleanup(r.close)
        rules = (r.root / "CLAUDE.md").read_text()
        to_new_layout(r.root)
        self.assertEqual((r.root / "AGENTS.md").read_text(), rules)
        self.assertEqual(paths.pre09(r.root), [])
        self.assertNotIn(".claude/review/", (r.root / ".gitignore").read_text())
        self.assertNotIn(".claude/review/", (r.root / ".gitattributes").read_text())


if __name__ == "__main__":
    unittest.main()
