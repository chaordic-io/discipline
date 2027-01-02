"""Several people on several branches: per-branch work files, one file per decision, append-only review
state merged by git's union driver, and the gate checks that keep it all consistent. The merge tests use
real git repositories and real merges."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN / "src"))
from discipline import config, decisions, init, paths, yamlconf  # noqa: E402

DISCIPLINE = str(PLUGIN / "bin" / "discipline")
PROFILE = {"product": "Invoicing", "kinds": ["backend-service"], "languages": ["en"], "interfaces": [],
           "performance": "minor", "data": "tenant data", "overrides": {"add": {}, "remove": {}}}


# What a test repository must not inherit from whoever runs the tests: the plugin's own project, and a
# git identity set in the environment, which would override the repository's own (user.name "t").
LEAKS = ("CLAUDE_PROJECT_DIR", "GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL",
         "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")


def clean_env() -> dict:
    """The environment every subprocess a test starts gets: every git command, the CLI and the hooks. Git
    exports GIT_DIR and GIT_INDEX_FILE to the hooks it runs (a pre-commit hook running the gate), and a test
    that inherits them works on the outer repository instead of its temporary one (E5)."""
    return {k: v for k, v in os.environ.items() if k not in LEAKS}


def read_config(root: Path, name: str):
    """Config `name` ("profile", "project", "units") of the repository at `root`, whichever format init
    wrote: its YAML file, else its JSON file (`config.load`, unvalidated: a test may read back a value it
    broke on purpose)."""
    return config.load(name, root, validate=False)


def write_config(root: Path, name: str, value) -> Path:
    """Write config `name` of the repository at `root` to the file in use (`config.path`), in that file's
    format: YAML through `yamlconf.dumps`, JSON as `json.dumps`. A test never leaves both files (two
    sources of truth, docs/proposals/configs-in-yaml.md §3.5). The file written."""
    return write_config_file(config.path(name, root), value)


def write_config_file(file: Path, value) -> Path:
    """`value` written to the config file `file` in the format its suffix names (`.json`: JSON, else YAML
    through `yamlconf.dumps`), for a test that has already chosen the file (`write_config` chooses it)."""
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(value) if file.suffix == ".json" else yamlconf.dumps(value))
    return file


def as_yaml(root: Path, name: str):
    """Config `name` of the repository at `root` as its YAML file only, the same value, whichever format
    init wrote: what `discipline config migrate` does. The value."""
    return _as(root, name, 0)


def as_json(root: Path, name: str):
    """Config `name` of the repository at `root` as its older JSON file only, the same value, whichever
    format init wrote: a repository from before configs in YAML (docs/proposals/configs-in-yaml.md §3.1).
    The value."""
    return _as(root, name, 1)


def _as(root: Path, name: str, which: int):
    """`as_yaml` (`which` 0) and `as_json` (1): every file of config `name` removed, then its value written
    to the `which`-th of `config.names(name)`."""
    value, names = config.load(name, root, validate=False), config.names(name, root)  # the place in use
    for rel in names:
        (root / rel).unlink(missing_ok=True)
    write_config_file(root / names[which], value)
    return value


# The two layouts a test repository can be made in (docs/proposals/agents-md-and-discipline-home.md §3.1,
# §3.5): OLD, the pre-0.9 one `init` writes (CLAUDE.md, .claude/review/, .claude/build/), read through 0.9.x;
# NEW, the 0.9 one (AGENTS.md, .discipline/project.yaml, units.yaml, .discipline/review/, .discipline/build/).
OLD, NEW = "old", "new"


class Layout:
    """The layout test repositories are made in now (`L`), and its places as the repository names them, for the
    tests that write or read a record by its path: `L.review`, `L.build` (folders), `L.project`, `L.units` (the
    YAML config files), `L.instructions`. OLD unless a test runs in another (`NewLayout`). One test runs at a
    time in a process, so the one current layout is the running test's."""

    def __init__(self) -> None:
        self.name = OLD

    def place(self, name: str) -> str:
        loc = paths.LOCATIONS[name]
        return loc.new if self.name == NEW else loc.old

    @property
    def review(self) -> str:
        return self.place("review")

    @property
    def build(self) -> str:
        return self.place("build")

    @property
    def project(self) -> str:
        return self.place("project") + ".yaml"

    @property
    def units(self) -> str:
        return self.place("units") + ".yaml"

    @property
    def instructions(self) -> str:
        return self.place("instructions")


L = Layout()


class NewLayout:
    """Mixin: the tests of the TestCase after it, run with their repositories on the NEW layout (`L`). Put
    before the suite's class: `class BuildTest(NewLayout, test_build.BuildTest)`."""
    LAYOUT = NEW

    def run(self, result=None):
        before, L.name = L.name, self.LAYOUT
        try:
            return super().run(result)
        finally:
            L.name = before


def on_new_layout(module, skip: tuple[str, ...] = (), why: str = "") -> dict[str, type]:
    """Every TestCase class `module` defines, as a class of the same name run on the NEW layout (`NewLayout`),
    for a module that runs a suite in the 0.9 layout too: `globals().update(on_new_layout(test_build))`. The
    classes keep their tests and helpers; only the layout their repositories are made in, and the places `L`
    names, change. `skip` names classes left out (`Class`) and tests skipped there with the reason `why`
    (`Class.test_name`)."""
    out = {}
    for name, cls in vars(module).items():
        if (isinstance(cls, type) and issubclass(cls, unittest.TestCase) and cls.__module__ == module.__name__
                and name not in skip):
            body = {"__doc__": f"{cls.__doc__ or name} (on the 0.9 layout)", "__module__": f"{module.__name__}_new_layout"}
            for entry in skip:
                owner, _, test = entry.partition(".")
                if owner == name and test:
                    if not callable(getattr(cls, test, None)):
                        raise AttributeError(f"{entry}: no such test to skip")
                    body[test] = unittest.skip(why or "not on the 0.9 layout yet")(getattr(cls, test))
            out[name] = type(name, (NewLayout, cls), body)
    return out


def to_new_layout(root: Path) -> None:
    """The repository `init` set up at `root` (the OLD layout) moved to the NEW one, as `discipline migrate`
    will: the configs and review records to .discipline/, the build scratch after them, CLAUDE.md to AGENTS.md
    with a CLAUDE.md that imports it, and the discipline lines of .gitignore, .gitattributes and the units'
    globs on the new paths. Nothing is committed."""
    for name in ("project", "units", "review", "build", "instructions"):
        loc = paths.LOCATIONS[name]
        for old in ([loc.old + ext for ext in paths.CONFIG_EXTENSIONS] if loc.kind == paths.CONFIG else [loc.old]):
            src = root / old
            if src.exists():
                dst = root / (loc.new + old[len(loc.old):])
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(src), str(dst))
    if (root / "AGENTS.md").exists():
        (root / "CLAUDE.md").write_text("@AGENTS.md\n")
    moves = [(paths.LOCATIONS[n].old + "/", paths.LOCATIONS[n].new + "/") for n in ("review", "build")]
    for rel in (".gitignore", ".gitattributes", *(config.rel("units", root),)):
        file = root / rel
        if file.exists():
            text = file.read_text()
            for old, new in moves:
                text = text.replace(old, new)
            file.write_text(text)
    review_old = root / paths.LOCATIONS["review"].old
    if review_old.is_dir() and not any(review_old.iterdir()):
        review_old.rmdir()


class Repo:
    """A set-up repository on `main`, with one unit `core` (src/**) and the lenses the profile selects, on the
    layout `layout` (default: the current one, `L`)."""

    def __init__(self, layout: str | None = None) -> None:
        self.root = Path(tempfile.mkdtemp())
        self.layout = layout or L.name
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "t@example.invalid")
        self.git("config", "user.name", "t")
        self.git("config", "commit.gpgsign", "false")
        init.install(self.root, layout_=init.OLD)
        if self.layout == NEW:
            to_new_layout(self.root)
        profile = self.read_config("profile")
        profile.update(PROFILE)
        self.write_config("profile", profile)
        assert self.run("lenses", "apply").returncode == 0
        units = self.read_config("units")
        units.update({"roots": ["src/"], "units": [{"id": "core", "include": ["src/**"], "lenses": list(units["lenses"])}]})
        self.write_config("units", units)
        self.write("src/a.py", "a = 1\n")
        self.write("src/b.py", "b = 1\n")
        self.commit("set up")

    def git(self, *args: str) -> str:
        return self.try_git(*args, check=True).stdout

    def try_git(self, *args: str, check: bool = False) -> subprocess.CompletedProcess:
        return subprocess.run(["git", *args], cwd=self.root, check=check, capture_output=True, text=True, env=clean_env())

    def write(self, rel: str, text: str) -> None:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def read_config(self, name: str):
        return read_config(self.root, name)

    def write_config(self, name: str, value) -> Path:
        return write_config(self.root, name, value)

    def commit(self, msg: str) -> None:
        self.git("add", "-A")
        self.git("commit", "-q", "-m", msg)

    def run(self, *args: str) -> subprocess.CompletedProcess:
        env = clean_env()
        return subprocess.run([DISCIPLINE, *args], cwd=self.root, capture_output=True, text=True, env=env)

    def review_everything(self) -> None:
        """What the review loop's plan and record steps do, for every pending pair."""
        plan = json.loads(self.run("review", "plan", "--max-units", "10").stdout)
        pairs = [f"{s['unit']}:{l}" for s in plan["selected"] for l in s["lenses"]]
        out = self.root / "o.json"
        out.write_text(json.dumps([{"unit": "core", "lens": "tests", "file": "src/a.py", "title": f"finding on {self.git('branch', '--show-current').strip()}",
                                    "status": "fixed"}]))
        assert self.run("review", "record", str(out)).returncode == 0
        out.unlink()
        r = self.run("review", "mark", *pairs)
        assert r.returncode == 0, r.stderr

    def status_row(self) -> list[str]:
        out = self.run("review", "status").stdout
        return next(l for l in out.splitlines() if l.startswith("core")).split()[1:]

    def close(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)


class ConfigHelpersTest(unittest.TestCase):
    """`read_config` and `write_config`, which every test that changes a config of an init'd repository goes
    through: they work whichever format init wrote (docs/proposals/configs-in-yaml.md §3.1, §3.5; task
    configs-in-yaml/07) and never leave a JSON file beside a YAML one (two sources of truth)."""

    def setUp(self):
        self.repo = Repo()

    def tearDown(self):
        self.repo.close()

    def to_yaml(self, name: str) -> Path:
        """Config `name` as its YAML file only, whichever format init wrote."""
        names = config.names(name, self.repo.root)
        as_yaml(self.repo.root, name)
        return self.repo.root / names[0]

    def to_json(self, name: str) -> Path:
        """Config `name` as its older JSON file only, whichever format init wrote."""
        names = config.names(name, self.repo.root)
        as_json(self.repo.root, name)
        return self.repo.root / names[1]

    def test_they_read_and_rewrite_yaml_profile_and_units_leaving_no_json(self):
        r = self.repo
        for name, key, value in (("profile", "product", "Payroll"), ("units", "roots", ["src/", "lib/"])):
            yaml_file = self.to_yaml(name)
            data = r.read_config(name)
            self.assertEqual(data, config.load(name, r.root))
            data[key] = value
            self.assertEqual(r.write_config(name, data), yaml_file)
            self.assertEqual(yamlconf.loads(yaml_file.read_text()), data)
            self.assertEqual(r.read_config(name), data)
            self.assertFalse((r.root / config.names(name, r.root)[1]).exists(), f"{name}: a JSON file beside the YAML one")
        # The CLI reads what the helpers wrote: no "two sources of truth", the units and lenses as written.
        out = r.run("review", "status")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertNotIn("two sources of truth", out.stdout + out.stderr)
        self.assertIn("core", out.stdout)

    def test_they_keep_a_json_config_json(self):
        r = self.repo
        json_file = self.to_json("project")
        project = r.read_config("project")
        project["gate"] = "true"
        self.assertEqual(r.write_config("project", project), json_file)
        self.assertEqual(json.loads(json_file.read_text()), project)
        self.assertFalse((r.root / L.project).exists())

    def test_a_missing_config_is_written_as_yaml(self):
        r = self.repo
        for rel in config.names("project", r.root):
            (r.root / rel).unlink(missing_ok=True)
        # Proposal agents-md-and-discipline-home §3.1 (accepted 2027-01-01): a file missing from both places is
        # written to the new place, .discipline/ (was .claude/review/project.yaml).
        self.assertEqual(write_config(r.root, "project", {"gate": "true"}), r.root / ".discipline/project.yaml")
        self.assertEqual(read_config(r.root, "project"), {"gate": "true"})


class MergeTest(unittest.TestCase):
    def setUp(self):
        self.repo = Repo()

    def tearDown(self):
        self.repo.close()

    def test_a_merge_ignores_the_git_location_and_identity_of_whoever_runs_the_tests(self):
        """What git exports to a hook (GIT_DIR, GIT_INDEX_FILE) or a shell sets (an identity) must not send
        the test repository's git, CLI or hook calls elsewhere (E5)."""
        r = self.repo
        decoy = Path(tempfile.mkdtemp())
        try:
            subprocess.run(["git", "init", "-q", str(decoy)], check=True, env=clean_env())
            before = sorted(str(p.relative_to(decoy)) for p in decoy.rglob("*"))
            leaks = {"GIT_DIR": str(decoy / ".git"), "GIT_WORK_TREE": str(decoy), "GIT_INDEX_FILE": str(decoy / ".git" / "index"),
                     "GIT_AUTHOR_NAME": "leak", "GIT_AUTHOR_EMAIL": "leak@example.invalid",
                     "GIT_COMMITTER_NAME": "leak", "GIT_COMMITTER_EMAIL": "leak@example.invalid"}
            with mock.patch.dict(os.environ, leaks):
                r.git("checkout", "-q", "-b", "x")
                r.write("src/a.py", "a = 2\n")
                r.commit("x")
                r.git("checkout", "-q", "main")
                r.write("src/b.py", "b = 2\n")
                r.commit("main")
                merged = r.try_git("merge", "--no-edit", "x")
                self.assertEqual(merged.returncode, 0, merged.stdout + merged.stderr)
                self.assertEqual(r.run("check").returncode, 0)
            self.assertEqual(sorted(str(p.relative_to(decoy)) for p in decoy.rglob("*")), before, "the decoy is untouched")
            self.assertEqual(r.git("log", "-1", "--format=%an %cn").split(), ["t", "t"])
            self.assertEqual((r.root / "src/a.py").read_text(), "a = 2\n")
        finally:
            shutil.rmtree(decoy, ignore_errors=True)

    def test_two_branches_review_merge_without_conflicts_and_keep_both_reviews(self):
        r = self.repo
        r.git("checkout", "-q", "-b", "feature/a")
        r.write("src/a.py", "a = 2\n")
        r.review_everything()
        r.commit("a")
        r.git("checkout", "-q", "main")
        r.git("checkout", "-q", "-b", "feature/b")
        r.write("src/b.py", "b = 2\n")
        r.review_everything()
        r.commit("b")
        self.assertTrue(all(s == "ok" for s in r.status_row()))

        r.git("checkout", "-q", "main")
        r.git("merge", "-q", "--no-edit", "feature/a")
        self.assertTrue(all(s == "ok" for s in r.status_row()), "a fast-forward keeps branch a's review")
        merged = r.try_git("merge", "--no-edit", "feature/b")
        self.assertEqual(merged.returncode, 0, merged.stdout + merged.stderr)  # no conflict in the review state
        self.assertNotIn("<<<<<<<", (r.root / f"{L.review}/ledger.jsonl").read_text())

        # Both branches' rows survive, and both findings are in the history.
        titles = {json.loads(l)["title"] for l in (r.root / f"{L.review}/history.jsonl").read_text().splitlines()}
        self.assertEqual(titles, {"finding on feature/a", "finding on feature/b"})
        # The merged content (a = 2 and b = 2 together) was reviewed on neither branch: due again, as a diff.
        self.assertTrue(all(s == "stale" for s in r.status_row()))
        plan = json.loads(r.run("review", "plan").stdout)
        self.assertIn("since", plan["selected"][0])
        self.assertEqual(r.run("check").returncode, 0, r.run("check").stdout)

    def test_two_branches_log_runs_and_a_merge_keeps_both_without_conflicts(self):
        r = self.repo
        runs = r.root / f"{L.review}/runs.jsonl"

        def logged() -> list[str]:
            return sorted(json.loads(line)["run"] for line in runs.read_text().splitlines())

        def build_run(tasks: list[str]) -> str:
            r.write(f"{L.build}/run.json", json.dumps({"agents": 3, "tasks": tasks, "repairs": 0, "flakes": []}))
            out = r.run("build", "record", f"{L.build}/run.json")
            self.assertEqual(out.returncode, 0, out.stderr)
            return json.loads(out.stdout)["run"]

        main_run = build_run(["x/01"])  # both branches append to a file that already has a line
        r.commit("a run on main")
        r.git("checkout", "-q", "-b", "a")
        a_run = build_run(["a/01"])
        r.review_everything()  # `review record` logs the review run too
        r.commit("runs on a")
        a_lines = logged()
        r.git("checkout", "-q", "main")
        r.git("checkout", "-q", "-b", "b")
        b_run = build_run(["b/01"])
        r.commit("a run on b")
        merged = r.try_git("merge", "--no-edit", "a")
        self.assertEqual(merged.returncode, 0, merged.stdout + merged.stderr)  # no conflict in the runs log
        self.assertNotIn("<<<<<<<", runs.read_text())
        self.assertEqual(logged(), sorted(set(a_lines) | {b_run}))
        self.assertTrue({main_run, a_run, b_run} <= set(logged()))
        self.assertEqual(len([x for x in logged() if x.startswith("review-")]), 1)
        attr = r.try_git("check-attr", "merge", f"{L.review}/runs.jsonl").stdout
        self.assertIn("merge: union", attr)

    def test_decisions_from_two_branches_merge_and_the_index_is_regenerated(self):
        r = self.repo
        r.git("checkout", "-q", "-b", "x")
        self.assertEqual(r.run("decisions", "new", "Per-org numbering", "--kind", "product", "--by", "people",
                                     "--people", "Ann", "--area", "numbering").returncode, 0)
        r.commit("x")
        r.git("checkout", "-q", "main")
        r.git("checkout", "-q", "-b", "y")
        self.assertEqual(r.run("decisions", "new", "Half-up rounding", "--kind", "technical", "--by", "agent",
                                     "--area", "money").returncode, 0)
        r.commit("y")
        r.git("checkout", "-q", "main")
        r.git("merge", "-q", "--no-edit", "x")
        merged = r.try_git("merge", "--no-edit", "y")
        self.assertEqual(merged.returncode, 0, merged.stdout + merged.stderr)
        self.assertEqual(len(list((r.root / "docs/decisions").glob("20*.md"))), 2)
        # The union-merged index has both rows; if they aren't in generated order, the gate says regenerate.
        check = r.run("check")
        if check.returncode != 0:
            self.assertIn("discipline decisions index", check.stdout)
        r.run("decisions", "index")
        index = (r.root / "docs/DECISIONS.md").read_text()
        self.assertIn("Per-org numbering", index)
        self.assertIn("Half-up rounding", index)
        self.assertEqual(r.run("decisions", "check").returncode, 0)

    def test_history_entries_from_two_branches_are_both_kept(self):
        r = self.repo
        base = (r.root / ".agents/HISTORY.md").read_text()
        r.git("checkout", "-q", "-b", "x")
        r.write(".agents/HISTORY.md", base + "- **2026-11-05, branch x.** Numbering.\n")
        r.commit("x")
        r.git("checkout", "-q", "main")
        r.git("checkout", "-q", "-b", "y")
        r.write(".agents/HISTORY.md", base + "- **2026-11-05, branch y.** Rounding.\n")
        r.commit("y")
        r.git("checkout", "-q", "main")
        r.git("merge", "-q", "--no-edit", "x")
        merged = r.try_git("merge", "--no-edit", "y")
        self.assertEqual(merged.returncode, 0, merged.stdout + merged.stderr)
        history = (r.root / ".agents/HISTORY.md").read_text()
        self.assertIn("branch x", history)
        self.assertIn("branch y", history)


class WorkFileTest(unittest.TestCase):
    def setUp(self):
        self.repo = Repo()

    def tearDown(self):
        self.repo.close()

    def test_each_branch_gets_its_own_work_file(self):
        r = self.repo
        r.git("checkout", "-q", "-b", "feature/numbering")
        out = r.run("work")
        self.assertEqual(out.stdout.strip(), "created .agents/work/feature--numbering.md")
        self.assertIn("# Work on `feature/numbering`", (r.root / ".agents/work/feature--numbering.md").read_text())
        self.assertEqual(r.run("work").stdout.strip(), ".agents/work/feature--numbering.md")  # not recreated

    def test_list_shows_every_branch_in_flight_from_its_own_work_file(self):
        """Nobody edits a shared list: each branch's header is read from git, even from another branch."""
        r = self.repo
        for branch, who in (("feature/a", "Ann"), ("feature/b", "Bob")):
            r.git("checkout", "-q", "main")
            r.git("checkout", "-q", "-b", branch)
            r.run("work")
            path = r.root / ".agents/work" / f"{branch.replace('/', '--')}.md"
            path.write_text(path.read_text().replace("who: ", f"who: {who}", 1)
                            .replace("owns: []", f"owns: [src/{who.lower()}/]", 1))
            r.commit(f"start {branch}")
        listed = r.run("work", "--list").stdout  # run on feature/b: feature/a's file isn't in this checkout
        self.assertIn("| feature/a | Ann | ? | src/ann/ |", listed)
        self.assertIn("| feature/b | Bob | ? | src/bob/ |", listed)

    def test_on_the_default_branch_leftover_work_files_are_a_warning(self):
        r = self.repo
        r.git("checkout", "-q", "-b", "feature/x")
        r.run("work")
        r.commit("work on x")
        r.git("checkout", "-q", "main")
        r.git("merge", "-q", "--no-edit", "feature/x")
        out = json.loads(r.run("check", "--json").stdout)
        self.assertEqual(out["problems"], [])
        self.assertTrue(any("feature--x.md" in w for w in out["warnings"]), out["warnings"])
        r.git("checkout", "-q", "feature/x")
        out = json.loads(r.run("check", "--json").stdout)
        self.assertFalse(any("work files" in w for w in out["warnings"]), "no warning on the branch itself")

    def test_detached_head_has_no_work_file(self):
        r = self.repo
        r.git("checkout", "-q", "--detach")
        self.assertEqual(r.run("work").returncode, 2)


class DecisionsTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_new_files_are_unique_and_the_index_is_newest_first(self):
        d = self.dir / "decisions"
        a = decisions.new("Per-org numbering!", today="2026-11-04", directory=d)
        b = decisions.new("Per-org numbering!", today="2026-11-04", directory=d)
        c = decisions.new("Half-up rounding", today="2026-11-05", directory=d)
        self.assertEqual([a.name, b.name, c.name], ["2026-11-04-per-org-numbering.md", "2026-11-04-per-org-numbering-2.md",
                                                    "2026-11-05-half-up-rounding.md"])
        c.write_text(c.read_text().replace("kind: <product | technical>", "kind: technical")
                     .replace("decided-by: <agent | together | people>", "decided-by: together")
                     .replace("people: []", "people: [Ann]").replace("area: []", "area: [money]")
                     .replace("superseded-by:", "superseded-by: 2026-11-06-banker.md"))
        items = decisions.entries(d)
        self.assertEqual([e.date for e in items], ["2026-11-05", "2026-11-04", "2026-11-04"])
        index = decisions.render(items)
        self.assertIn("| 2026-11-05 | [Half-up rounding](decisions/2026-11-05-half-up-rounding.md) | technical | "
                      "together (Ann) | money | superseded |", index)
        self.assertIn("| 2026-11-04 | [Per-org numbering!](decisions/2026-11-04-per-org-numbering.md) |  |  |  |  |", index)

    def test_problems_stale_index_badly_named_files_and_missing_area(self):
        d, index = self.dir / "decisions", self.dir / "DECISIONS.md"
        decisions.new("Something", today="2026-11-05", directory=d, kind="technical", by="agent")
        (d / "notes.md").write_text("# not a decision\n")
        errs, warns = decisions.problems(d, index)
        self.assertEqual(len(errs), 2)
        self.assertIn("out of date", errs[0])
        self.assertIn("notes.md", errs[1])
        self.assertIn("without an area", warns[0])
        index.write_text(decisions.render(decisions.entries(d)))
        (d / "notes.md").unlink()
        self.assertEqual(decisions.problems(d, index)[0], [])


class AssumptionsAndSearchTest(unittest.TestCase):
    def setUp(self):
        self.repo = Repo()

    def tearDown(self):
        self.repo.close()

    def test_assumptions_are_listed_and_warned_about_until_confirmed(self):
        r = self.repo
        spec = (r.root / "docs/SPEC.md").read_text()
        r.write("docs/SPEC.md", spec + "\n- Un-voiding is admin-only (assumed 2026-11-05, not confirmed).\n")
        r.write("docs/decisions/2026-11-04-old.md", "# Old\n- **Area:** x\n- quoted: (assumed 2026-11-01, not confirmed)\n")
        r.run("decisions", "index")
        listed = r.run("assumptions").stdout
        self.assertIn("spec markers naming no item: docs/SPEC.md:", listed)  # the decision quoting a marker doesn't count
        out = json.loads(r.run("check", "--json").stdout)
        self.assertEqual(out["problems"], [])
        self.assertTrue(any("1 spec markers naming no item" in w for w in out["warnings"]), out["warnings"])
        r.write("docs/SPEC.md", spec + "\n- Un-voiding is admin-only.\n")  # confirmed: the marker goes
        out = json.loads(r.run("check", "--json").stdout)
        self.assertFalse(any("assumptions" in w for w in out["warnings"]))

    def test_search_finds_decisions_and_answered_questions_before_anyone_asks_again(self):
        r = self.repo
        r.run("decisions", "new", "Un-voiding is admin-only")
        q = r.root / "q.json"
        q.write_text(json.dumps([{"unit": "core", "lens": "behaviour", "file": "src/a.py", "title": "Rounding of negative lines?",
                                  "status": "question", "scenario": "spec silent", "fix": "half away from zero", "options": ["a", "b"]}]))
        r.run("review", "record", str(q))
        r.run("review", "answer", "1", "--reason", "half away from zero; SPEC 3.1")
        self.assertIn("Un-voiding is admin-only", r.run("decisions", "search", "un-voiding").stdout)
        hits = r.run("decisions", "search", "rounding", "negative").stdout
        self.assertIn("answered review question [core] Rounding of negative lines?: half away from zero", hits)
        self.assertIn("0 found: nothing decided", r.run("decisions", "search", "refunds").stdout)


class EvidenceTest(unittest.TestCase):
    def setUp(self):
        self.repo = Repo()

    def tearDown(self):
        self.repo.close()

    def test_every_outcome_keeps_its_evidence_and_the_report_shows_it(self):
        r = self.repo
        plan = json.loads(r.run("review", "plan").stdout)
        snapshot = json.loads((r.root / f"{L.review}/run.json").read_text())["tree"]
        o = r.root / "o.json"
        o.write_text(json.dumps([
            {"unit": "core", "lens": "security", "severity": "critical", "file": "src/a.py", "line": 1, "title": "SQL injection",
             "status": "fixed", "scenario": "x' OR '1'='1 returns every org", "fix": "parameterise", "verdict": "reproduced"},
            {"unit": "core", "lens": "tests", "severity": "low", "file": "src/b.py", "title": "Taste", "status": "rejected",
             "reason": "a matter of style", "scenario": "s", "verdict": "refuted: style only"},
        ]))
        self.assertEqual(r.run("review", "record", str(o)).returncode, 0)
        r.run("review", "mark", *[f"{s['unit']}:{l}" for s in plan["selected"] for l in s["lenses"]])
        row = json.loads((r.root / f"{L.review}/history.jsonl").read_text().splitlines()[0])
        self.assertEqual((row["scenario"], row["verdict"], row["run"]), ("x' OR '1'='1 returns every org", "reproduced", snapshot))
        report = r.run("review", "evidence").stdout
        self.assertIn("## Coverage", report)
        self.assertRegex(report, r"\| core \| ok \d{4}-\d{2}-\d{2}")
        self.assertIn("### Fixed: 1 (1 critical)", report)
        self.assertIn("- Scenario: x' OR '1'='1 returns every org", report)
        self.assertIn("- Verifier: reproduced", report)
        self.assertIn(f"reviewed snapshot `{snapshot[:10]}`", report)
        self.assertIn("### Rejected (with the reason): 1", report)
        self.assertIn("- Reason: a matter of style", report)
        self.assertNotIn("Taste", r.run("review", "evidence", "--since", "2999-01-01").stdout)


class InitTeamTest(unittest.TestCase):
    def test_init_marks_union_merges_and_ignores_personal_preferences(self):
        root = Path(tempfile.mkdtemp())
        try:
            subprocess.run(["git", "init", "-q", str(root)], check=True, env=clean_env())
            init.install(root)
            init.install(root)  # idempotent
            attrs = (root / ".gitattributes").read_text()
            for line in init.GITATTRIBUTES_NEW:
                self.assertEqual(attrs.count(line), 1, line)
            self.assertTrue((root / ".agents/USER.local.md").exists())
            r = subprocess.run(["git", "check-ignore", ".agents/USER.local.md", ".agents/USER.md"], cwd=root,
                               capture_output=True, text=True, env=clean_env())
            self.assertEqual(r.stdout.split(), [".agents/USER.local.md"])
            # A new repository gets the 0.9 layout (docs/proposals/agents-md-and-discipline-home.md §3.3, §6 step 3):
            # its review records are under .discipline/review/ (was .claude/review/ before that step).
            r = subprocess.run(["git", "check-attr", "merge", ".discipline/review/ledger.jsonl"], cwd=root, capture_output=True, text=True, env=clean_env())
            self.assertIn("merge: union", r.stdout)
            self.assertEqual((root / "docs/DECISIONS.md").read_text(), decisions.render([]))
        finally:
            shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()


class AdoptionTest(unittest.TestCase):
    """Adopting discipline on an existing project: nothing is overwritten, what exists is found, old code
    can be baselined instead of reviewed, and old decision records stay where they are."""

    def setUp(self):
        self.repo = Repo()

    def tearDown(self):
        self.repo.close()

    def test_baseline_accepts_old_code_without_calling_it_reviewed(self):
        self.assertEqual(set(self.repo.status_row()), {"never"})
        self.assertNotEqual(self.repo.run("review", "baseline", "--reason", " ").returncode, 0, "a reason is required")
        r = self.repo.run("review", "baseline", "--reason", "adopted on existing code; changes only")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(set(self.repo.status_row()), {"baseline"})
        plan = json.loads(self.repo.run("review", "plan").stdout)
        self.assertEqual(plan["selected"], [], "a baseline is current: nothing to review")
        report = self.repo.run("review", "evidence").stdout
        self.assertIn("baseline", report)
        self.assertIn("adopted on existing code; changes only", report)
        self.assertNotIn("| core | ok", report)

        self.repo.write("src/a.py", "a = 2\n")
        plan = json.loads(self.repo.run("review", "plan").stdout)
        [entry] = plan["selected"]
        self.assertIn("since", entry, "a change after the baseline is reviewed as a diff")
        self.assertEqual(entry["changed"], ["src/a.py"])

    def test_a_named_unit_is_reviewed_in_full_over_its_baseline(self):
        self.repo.run("review", "baseline", "--reason", "adopted")
        [entry] = json.loads(self.repo.run("review", "plan", "--unit", "core").stdout)["selected"]
        self.assertNotIn("since", entry)
        self.assertIn("baseline", entry["reason"])
        pairs = [f"core:{l}" for l in entry["lenses"]]
        self.assertEqual(self.repo.run("review", "mark", *pairs).returncode, 0)
        self.assertEqual(set(self.repo.status_row()), {"ok"})

    def test_decisions_kept_elsewhere_are_indexed_and_searched(self):
        self.repo.write("docs/adr/0001-use-postgres.md", "# Use Postgres\n\nWe chose Postgres for invoicing.\n")
        profile = self.repo.read_config("profile")
        profile["decisionsElsewhere"] = ["docs/adr"]
        self.repo.write_config("profile", profile)
        self.assertEqual(self.repo.run("decisions", "check").returncode, 1, "the index must mention the old folder")
        self.assertEqual(self.repo.run("decisions", "index").returncode, 0)
        index = (self.repo.root / "docs/DECISIONS.md").read_text()
        self.assertIn("[docs/adr/](adr/)", index)
        self.assertEqual(self.repo.run("decisions", "check").returncode, 0)
        hits = self.repo.run("decisions", "search", "postgres").stdout
        self.assertIn("docs/adr/0001-use-postgres.md", hits)
        profile["decisionsElsewhere"] = "docs/adr"
        self.repo.write_config("profile", profile)
        self.assertIn("decisionsElsewhere", self.repo.run("check").stdout)

    def test_survey_finds_what_exists_and_init_overwrites_none_of_it(self):
        root = Path(tempfile.mkdtemp())
        try:
            subprocess.run(["git", "init", "-q", str(root)], check=True, env=clean_env())
            files = {"CLAUDE.md": "our rules\n", "AGENTS.md": "agents\n", "docs/adr/0001-x.md": "# X\n",
                     "docs/decisions/0002-y.md": "# Y\n", "docs/product-requirements.md": "# PRD\n",
                     "Makefile": "check:\n", ".gitignore": "node_modules/\n", "docs/SPEC.md": "# Our spec\n"}
            for rel, text in files.items():
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_text(text)
            found = {(k, p) for k, p, _ in init.survey(root)["found"]}
            for item in [("instructions", "CLAUDE.md"), ("instructions", "AGENTS.md"), ("decisions", "docs/adr"),
                         ("decisions", "docs/decisions"), ("spec", "docs/product-requirements.md"),
                         ("spec", "docs/SPEC.md"), ("gate", "Makefile")]:
                self.assertIn(item, found)
            self.assertTrue(init.survey(root)["dirty"])
            out = subprocess.run([DISCIPLINE, "init", "--survey"], cwd=root, capture_output=True, text=True, env=clean_env()).stdout
            self.assertIn("Uncommitted changes", out)
            self.assertFalse((root / ".agents").exists(), "--survey copies nothing")
            init.install(root)
            for rel, text in files.items():
                if rel == ".gitignore":
                    self.assertTrue((root / rel).read_text().startswith(text))
                else:
                    self.assertEqual((root / rel).read_text(), text, rel)
        finally:
            shutil.rmtree(root, ignore_errors=True)


HOOK = str(PLUGIN / "hooks" / "session_hooks.py")


class ResumeTest(unittest.TestCase):
    """The session hooks: a new session is shown where to resume; a stop asks for a stale work file."""

    def setUp(self):
        self.repo = Repo()
        self.assertEqual(self.repo.run("work").returncode, 0)
        self.work = self.repo.root / ".agents/work/main.md"
        text = self.work.read_text().replace("## Continuation point (start here)\n",
                                             "## Continuation point (start here)\n\nAdd VAT to invoice totals (spec 3.2).\n")
        self.work.write_text(text)
        self.repo.commit("work file")

    def tearDown(self):
        self.repo.close()

    def hook(self, event: dict, **env) -> dict | None:
        e = {k: v for k, v in clean_env().items() if k != "DISCIPLINE_STOP_CHECK"}
        r = subprocess.run([HOOK], input=json.dumps({"cwd": str(self.repo.root), **event}), capture_output=True,
                           text=True, env={**e, **env})
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout) if r.stdout.strip() else None

    def age_work_file(self) -> None:
        old = self.work.stat().st_mtime - 3600
        os.utime(self.work, (old, old))

    def test_session_start_shows_the_continuation_point_and_an_unfinished_step(self):
        out = self.hook({"hook_event_name": "SessionStart", "source": "startup"})
        context = out["hookSpecificOutput"]["additionalContext"]
        self.assertIn("Add VAT to invoice totals (spec 3.2).", context)
        self.assertNotIn("In progress when", context)

        self.work.write_text(self.work.read_text().replace("- nothing", "- Rounding VAT in src/a.py and its tests"))
        self.age_work_file()
        self.repo.write("src/a.py", "a = 2\n")
        context = self.hook({"hook_event_name": "SessionStart", "source": "resume"})["hookSpecificOutput"]["additionalContext"]
        self.assertIn("stopped in the middle of this step): - Rounding VAT in src/a.py", context)
        self.assertIn("changed after the work file was last updated (src/a.py)", context)

    def test_stop_asks_once_for_a_stale_work_file(self):
        self.assertIsNone(self.hook({"hook_event_name": "Stop"}), "nothing changed: no reason to stop the stop")
        self.age_work_file()
        self.repo.write("src/a.py", "a = 2\n")
        out = self.hook({"hook_event_name": "Stop"})
        self.assertEqual(out["decision"], "block")
        self.assertIn("src/a.py", out["reason"])
        self.assertIsNone(self.hook({"hook_event_name": "Stop", "stop_hook_active": True}), "the second stop goes through")
        self.assertIsNone(self.hook({"hook_event_name": "Stop"}, DISCIPLINE_STOP_CHECK="0"))
        self.assertIn("files changed after this branch's work file", self.repo.run("check").stdout)
        self.assertIn("warning: 1 files changed", self.repo.run("work").stdout)
        self.work.write_text(self.work.read_text() + "\n")  # the agent updates it
        self.assertIsNone(self.hook({"hook_event_name": "Stop"}))

    def test_review_state_and_the_work_files_do_not_count_as_changes(self):
        self.age_work_file()
        self.repo.write(f"{L.review}/ledger.jsonl", "{}\n")
        self.repo.write(".agents/work/other.md", "x\n")
        self.assertIsNone(self.hook({"hook_event_name": "Stop"}))

    def test_outside_a_set_up_repository_and_on_bad_input_the_hooks_do_nothing(self):
        plain = Path(tempfile.mkdtemp())
        try:
            subprocess.run(["git", "init", "-q", str(plain)], check=True, env=clean_env())
            (plain / "x.txt").write_text("x")
            for event in ({"hook_event_name": "SessionStart"}, {"hook_event_name": "Stop"}):
                r = subprocess.run([HOOK], input=json.dumps({"cwd": str(plain), **event}), capture_output=True, text=True,
                                   env=clean_env())
                self.assertEqual((r.returncode, r.stdout), (0, ""))
            r = subprocess.run([HOOK], input="not json", capture_output=True, text=True, env=clean_env())
            self.assertEqual((r.returncode, r.stdout), (0, ""))
        finally:
            shutil.rmtree(plain, ignore_errors=True)
