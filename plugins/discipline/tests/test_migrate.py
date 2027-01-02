"""`discipline migrate [--dry-run]` (docs/proposals/agents-md-and-discipline-home.md §3.4, §5; docs/SPEC.md §5
"`discipline migrate`"): golden repositories on the pre-0.9 layout (init's old layout with YAML configs, the same
with v0.8.1's JSON configs, one with its own AGENTS.md, one with a live run, one with uncommitted changes), each
run with --dry-run (nothing changes) and for real (history follows the moves, the records still merge by union),
and run twice (the second does nothing). Real git repositories in temporary folders, through the command (E5)."""
import json
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_team import DISCIPLINE, as_json, clean_env  # noqa: E402
from discipline import config, init, migrate, paths, runs, worktrees, yamlconf  # noqa: E402

OLD_REVIEW, OLD_BUILD = paths.LOCATIONS["review"].old, paths.LOCATIONS["build"].old
NEW_REVIEW, NEW_BUILD = paths.LOCATIONS["review"].new, paths.LOCATIONS["build"].new
RULES = "# Our project\n\nThe rules, as init wrote them before 0.9, and a line a person added.\n"


class Golden:
    """A repository on the pre-0.9 layout, as `discipline init` set it up before 0.9 (`init.OLD`): its configs
    and review records in .claude/review/, the rules in CLAUDE.md, init's .gitignore and .gitattributes lines;
    with two commits of review records, so history has something to follow, a unit whose globs name the
    old places, and the per-run scratch files a review and a build leave behind (git-ignored). `json`: the
    configs in v0.8.1's JSON format."""

    def __init__(self, test: unittest.TestCase, json_configs: bool = False) -> None:
        self.root = Path(tempfile.mkdtemp())
        test.addCleanup(shutil.rmtree, self.root, True)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "t@example.invalid")
        self.git("config", "user.name", "t")
        self.git("config", "commit.gpgsign", "false")
        init.install(self.root, layout_=init.OLD)
        (self.root / "CLAUDE.md").write_text(RULES)
        units_file = self.root / f"{OLD_REVIEW}/units.yaml"
        text = yamlconf.read_file(units_file)
        units = yamlconf.loads(text)
        units["roots"] = ["src/"]
        units["units"] = [{"id": "core", "include": ["src/**"], "lenses": list(units["lenses"]),
                           "context": {"contracts": [f"{OLD_REVIEW}/project.yaml", "api/**"]}}]
        units_file.write_text(yamlconf.dumps(units))
        if json_configs:
            for name in ("profile", "project", "units"):
                as_json(self.root, name)
        self.write("src/a.py", "a = 1\n")
        self.write(f"{OLD_REVIEW}/ledger.jsonl", '{"unit": "core", "lens": "tests", "hash": "1"}\n')
        self.commit("set up")
        self.append(f"{OLD_REVIEW}/ledger.jsonl", '{"unit": "core", "lens": "tests", "hash": "2"}\n')
        self.write(f"{OLD_REVIEW}/history.jsonl", '{"unit": "core", "title": "a finding"}\n')
        self.commit("a review")
        self.write(f"{OLD_REVIEW}/run.json", json.dumps({"started": 1, "finished": 2}))  # a finished review run
        self.write(f"{OLD_BUILD}/task.json", "{}")
        assert self.git("status", "--porcelain") == "", self.git("status", "--porcelain")

    def git(self, *args: str) -> str:
        return subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True, text=True,
                              env=clean_env()).stdout

    def write(self, rel: str, text: str) -> None:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def append(self, rel: str, text: str) -> None:
        with (self.root / rel).open("a") as fh:
            fh.write(text)

    def read(self, rel: str) -> str:
        return (self.root / rel).read_text()

    def commit(self, msg: str) -> None:
        self.git("add", "-A")
        self.git("commit", "-q", "-m", msg)

    def migrate(self, *args: str) -> subprocess.CompletedProcess:
        env = clean_env()
        env.pop(worktrees.RUN_ENV, None)
        return subprocess.run([DISCIPLINE, "migrate", *args], cwd=self.root, capture_output=True, text=True, env=env)

    def snapshot(self) -> tuple:
        """Every file of the working tree (ignored ones too) with its bytes, and the index."""
        files = {p.relative_to(self.root).as_posix(): p.read_bytes() for p in sorted(self.root.rglob("*"))
                 if p.is_file() and ".git" not in p.relative_to(self.root).parts}
        return files, self.git("ls-files", "-s"), self.git("status", "--porcelain")

    def log_follow(self, rel: str) -> list[str]:
        return self.git("log", "--follow", "--format=%s", "--", rel).split("\n")[:-1]


class MigrateGoldenTest(unittest.TestCase):
    """The golden repositories, each with --dry-run and for real."""

    def assert_dry_run_changes_nothing(self, repo: Golden, rc: int) -> str:
        before = repo.snapshot()
        r = repo.migrate("--dry-run")
        self.assertEqual(r.returncode, rc, r.stdout + r.stderr)
        self.assertEqual(repo.snapshot(), before, "--dry-run changed nothing")
        return r.stdout

    def assert_on_new_layout(self, repo: Golden) -> None:
        root = repo.root
        self.assertEqual(paths.pre09(root), [])
        self.assertEqual(paths.both_places(root), [])
        for name in ("project", "units", "review"):
            self.assertEqual(paths.rel(name, root), paths.LOCATIONS[name].new, name)
        self.assertFalse((root / OLD_REVIEW).exists(), "the old records folder is gone once empty")
        self.assertFalse((root / OLD_BUILD).exists())
        self.assertTrue((root / NEW_BUILD / "task.json").is_file(), "the build scratch moved as it is")
        self.assertTrue((root / NEW_REVIEW / "run.json").is_file(), "the per-run scratch moved as it is")
        self.assertEqual(repo.read("AGENTS.md"), RULES, "CLAUDE.md's text is AGENTS.md's now")
        self.assertEqual(repo.read("CLAUDE.md"), (init.templates() / init.FOLDED).read_text())
        self.assertTrue(init.imports_rules(root / "CLAUDE.md"))
        units = config.load("units", root)
        self.assertIn(f"{NEW_REVIEW}/**", units["globalExclude"])
        self.assertNotIn(f"{OLD_REVIEW}/**", units["globalExclude"])
        self.assertEqual(units["units"][0]["context"]["contracts"], [".discipline/project.yaml", "api/**"])
        ignore, attrs = repo.read(".gitignore").splitlines(), repo.read(".gitattributes").splitlines()
        for line in init.gitignore(init.NEW):
            self.assertIn(line, ignore)
        for line in init.gitattributes(init.NEW):
            self.assertIn(line, attrs)
        self.assertFalse([line for line in ignore + attrs if ".claude/review" in line or ".claude/build" in line])
        self.assertNotIn("run.json", repo.git("ls-files"), "scratch isn't staged")
        check = subprocess.run([DISCIPLINE, "check"], cwd=root, capture_output=True, text=True, env=clean_env())
        self.assertNotIn("pre-0.9", check.stdout + check.stderr)
        self.assertNotIn("both `", check.stdout + check.stderr)

    def assert_history_and_merge(self, repo: Golden) -> None:
        repo.git("commit", "-q", "-m", migrate.COMMIT_MESSAGE)
        self.assertEqual(repo.git("status", "--porcelain"), "", "everything it changed was staged")
        self.assertEqual(repo.log_follow(f"{NEW_REVIEW}/ledger.jsonl"), [migrate.COMMIT_MESSAGE, "a review", "set up"])
        self.assertEqual(repo.log_follow("AGENTS.md"), [migrate.COMMIT_MESSAGE, "set up"])
        # A new CLAUDE.md in the same commit makes AGENTS.md a copy of the old one, which --follow follows too.
        self.assertIn("C100\tCLAUDE.md\tAGENTS.md",
                      repo.git("show", "--find-copies-harder", "--name-status", "--format=", "HEAD"))
        ledger = f"{NEW_REVIEW}/ledger.jsonl"
        repo.git("checkout", "-q", "-b", "other")
        repo.append(ledger, '{"unit": "core", "lens": "tests", "hash": "other"}\n')
        repo.commit("other's review")
        repo.git("checkout", "-q", "main")
        repo.append(ledger, '{"unit": "core", "lens": "tests", "hash": "main"}\n')
        repo.commit("main's review")
        repo.git("merge", "-q", "--no-edit", "other")
        lines = repo.read(ledger).splitlines()
        self.assertEqual(len(lines), 4, lines)
        self.assertTrue(any('"other"' in line for line in lines) and any('"main"' in line for line in lines))

    def assert_second_run_does_nothing(self, repo: Golden) -> None:
        before = repo.snapshot()
        r = repo.migrate()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("nothing to do", r.stdout)
        self.assertEqual(repo.snapshot(), before)

    def test_init_s_old_layout(self):
        repo = Golden(self)
        out = self.assert_dry_run_changes_nothing(repo, 0)
        self.assertIn(f"would move {OLD_REVIEW}/units.yaml → .discipline/units.yaml (git mv)", out)
        self.assertIn(f"would move {OLD_REVIEW}/ledger.jsonl → {NEW_REVIEW}/ledger.jsonl (git mv)", out)
        self.assertIn("would move CLAUDE.md → AGENTS.md (git mv)", out)
        self.assertIn(f"would change .gitignore: `{OLD_REVIEW}/run.json` → `{NEW_REVIEW}/run.json`", out)
        self.assertNotIn("config migrate", out, "nothing to convert")
        r = repo.migrate()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn(f'git commit -m "{migrate.COMMIT_MESSAGE}"', r.stdout)
        self.assert_on_new_layout(repo)
        self.assert_second_run_does_nothing(repo)  # before the commit too
        self.assert_history_and_merge(repo)
        self.assert_second_run_does_nothing(repo)

    def test_v0_8_1_s_json_configs(self):
        repo = Golden(self, json_configs=True)
        self.assertTrue((repo.root / f"{OLD_REVIEW}/units.json").is_file())
        out = self.assert_dry_run_changes_nothing(repo, 0)
        self.assertIn("config migrate: would write", out)
        self.assertIn(f"would move {OLD_REVIEW}/units.yaml → .discipline/units.yaml (moved)", out)
        self.assertIn("would rewrite the units' `globalExclude` (once YAML)", out)
        r = repo.migrate()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn(f"config migrate: deleted {OLD_REVIEW}/units.json", r.stdout)
        self.assert_on_new_layout(repo)
        self.assertEqual([p for p in repo.root.rglob("*.json") if config.of(p.relative_to(repo.root).as_posix())], [],
                         "no config is left in JSON")
        self.assertTrue((repo.root / ".agents/profile.yaml").is_file())
        self.assert_history_and_merge(repo)
        self.assert_second_run_does_nothing(repo)

    def test_an_agents_md_already_there_is_left_with_the_merge_printed(self):
        repo = Golden(self)
        repo.write("AGENTS.md", "# Our own agent rules\n")
        repo.commit("our AGENTS.md")
        out = self.assert_dry_run_changes_nothing(repo, 1)
        self.assertIn("Merge by hand", out)
        r = repo.migrate()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("left for a person: `AGENTS.md` and `CLAUDE.md` are both here", r.stdout)
        self.assertEqual(repo.read("AGENTS.md"), "# Our own agent rules\n", "AGENTS.md untouched")
        self.assertEqual(repo.read("CLAUDE.md"), RULES, "CLAUDE.md untouched")
        self.assertEqual(paths.rel("review", repo.root), NEW_REVIEW, "the rest moved")
        self.assertEqual(config.rel("units", repo.root), ".discipline/units.yaml")
        repo.git("commit", "-q", "-m", migrate.COMMIT_MESSAGE)
        self.assertEqual(repo.log_follow(f"{NEW_REVIEW}/ledger.jsonl")[-2:], ["a review", "set up"])
        again = repo.migrate()
        self.assertEqual(again.returncode, 1, "still left for a person")
        self.assertNotIn("(git mv)", again.stdout)
        repo.write("CLAUDE.md", "@AGENTS.md\n")  # the person merged
        repo.commit("merged the rules")
        self.assertEqual(repo.migrate().returncode, 0)

    def test_a_live_run_refuses(self):
        repo = Golden(self)
        self.assertEqual(worktrees.claim(repo.root, "other-run", [("task", "p/01")]), [])
        for args in (("--dry-run",), ()):
            before = repo.snapshot()
            r = repo.migrate(*args)
            self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
            self.assertIn("refused: a run is live", r.stdout)
            self.assertIn("run other-run holds 1 claim (task p/01)", r.stdout)
            self.assertEqual(repo.snapshot(), before)
        worktrees.release(repo.root, "other-run")
        self.assertEqual(repo.migrate("--dry-run").returncode, 0, "the claim released, it would move")

    def test_the_run_it_works_for_doesnt_count(self):
        repo = Golden(self)
        self.assertEqual(worktrees.claim(repo.root, "this-run", [("task", "p/06")]), [])
        env = {**clean_env(), worktrees.RUN_ENV: "this-run"}
        r = subprocess.run([DISCIPLINE, "migrate", "--dry-run"], cwd=repo.root, capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(len(migrate.live_runs(repo.root)), 1, "another run's view: this-run is live")

    def sleeper(self) -> subprocess.Popen:
        """A live process whose command line names discipline, as a DAG run's does (`run.running`)."""
        proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)", "discipline"])
        self.addCleanup(proc.wait)
        self.addCleanup(proc.kill)
        return proc

    def test_a_running_dag_run_refuses(self):
        """Review finding records#2: a DAG run whose process runs and hasn't finished (SPEC §5 step 1, a12)."""
        repo = Golden(self)
        run = runs.Run.create(repo.root, time.time(), pid=self.sleeper().pid)
        for args in (("--dry-run",), ()):
            before = repo.snapshot()
            r = repo.migrate(*args)
            self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
            self.assertIn(f"run {run.id} is running", r.stdout)
            self.assertEqual(repo.snapshot(), before)

    def test_a_finished_dag_run_doesnt_refuse(self):
        """Review finding records#2: a run whose last event is `run-stopped` with `done` has finished, even if
        its pid is alive."""
        repo = Golden(self)
        run = runs.Run.create(repo.root, time.time(), pid=self.sleeper().pid)
        run.append({"event": "run-stopped", "at": time.time(), "done": True})
        r = repo.migrate("--dry-run")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("is running", r.stdout)

    def test_a_review_run_in_progress_refuses(self):
        repo = Golden(self)
        repo.write(f"{OLD_REVIEW}/run.json", json.dumps({"started": int(time.time() * 1000), "selected": []}))
        before = repo.snapshot()
        r = repo.migrate()
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn(f"a review run is in progress ({OLD_REVIEW}/run.json)", r.stdout)
        self.assertEqual(repo.snapshot(), before)

    def test_uncommitted_changes_in_the_files_it_moves_refuse(self):
        repo = Golden(self)
        repo.append(f"{OLD_REVIEW}/ledger.jsonl", '{"unit": "core", "lens": "tests", "hash": "3"}\n')
        repo.write(f"{OLD_REVIEW}/trees.jsonl", "{}\n")  # new, not ignored
        for args in (("--dry-run",), ()):
            before = repo.snapshot()
            r = repo.migrate(*args)
            self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
            self.assertIn("uncommitted changes", r.stdout)
            self.assertIn(f"  {OLD_REVIEW}/ledger.jsonl", r.stdout)
            self.assertIn(f"  {OLD_REVIEW}/trees.jsonl", r.stdout)
            self.assertEqual(repo.snapshot(), before)

    def test_uncommitted_changes_elsewhere_dont_refuse(self):
        repo = Golden(self)
        repo.write("src/a.py", "a = 2\n")
        r = repo.migrate()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(repo.read("src/a.py"), "a = 2\n")
        self.assertNotIn("src/a.py", repo.git("diff", "--cached", "--name-only"), "a person's change isn't staged")

    def test_a_new_repository_has_nothing_to_do(self):
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root, True)
        subprocess.run(["git", "init", "-q"], cwd=root, check=True, env=clean_env())
        init.install(root)
        r = subprocess.run([DISCIPLINE, "migrate"], cwd=root, capture_output=True, text=True, env=clean_env())
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "already on the 0.9 layout: nothing to do"))

    def test_outside_a_repository_refuses(self):
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root, True)
        r = subprocess.run([DISCIPLINE, "migrate", "--dry-run"], cwd=root, capture_output=True, text=True,
                           env={**clean_env(), "GIT_CEILING_DIRECTORIES": str(root.parent)})
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)


class MigrateLeftForAPersonTest(unittest.TestCase):
    """What it didn't write is listed and left as it is; a taken new place is never overwritten."""

    def test_a_person_s_line_naming_an_old_place_is_listed_and_kept(self):
        repo = Golden(self)
        repo.append(".gitignore", f"{OLD_REVIEW}/mine.txt\n")
        repo.commit("my ignore line")
        r = repo.migrate()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn(f"`{OLD_REVIEW}/mine.txt` names an old place and isn't a line `discipline init` wrote", r.stdout)
        self.assertIn(f"{OLD_REVIEW}/mine.txt", repo.read(".gitignore").splitlines())
        self.assertIn(f"{NEW_REVIEW}/run.json", repo.read(".gitignore").splitlines(), "init's lines moved")

    def test_a_taken_new_place_is_left(self):
        repo = Golden(self)
        repo.write(".discipline/units.yaml", "roots: []\n")
        repo.commit("a second units file")
        r = repo.migrate()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("units: `.discipline/units.yaml|json` is already here", r.stdout)
        self.assertEqual(repo.read(".discipline/units.yaml"), "roots: []\n", "never overwritten")
        self.assertTrue((repo.root / f"{OLD_REVIEW}/units.yaml").is_file(), "nor the old one moved over it")

    def test_a_taken_records_folder_is_left(self):
        """Review finding records#3: `.discipline/review/` with files in it already: the old records stay and
        are listed, nothing is moved into it."""
        repo = Golden(self)
        repo.write(f"{NEW_REVIEW}/ledger.jsonl", '{"unit": "other", "lens": "tests", "hash": "9"}\n')
        repo.commit("a second ledger")
        old_ledger, new_ledger = repo.read(f"{OLD_REVIEW}/ledger.jsonl"), repo.read(f"{NEW_REVIEW}/ledger.jsonl")
        r = repo.migrate()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn(f"review: `{NEW_REVIEW}/` is already here beside `{OLD_REVIEW}/`: move what is left", r.stdout)
        self.assertEqual(repo.read(f"{OLD_REVIEW}/ledger.jsonl"), old_ledger, "the old records not moved")
        self.assertEqual(repo.read(f"{NEW_REVIEW}/ledger.jsonl"), new_ledger, "nor the new ones overwritten")

    def test_a_json_config_config_migrate_keeps_is_left_for_a_person(self):
        """Review finding records#3: `config migrate` keeps a JSON config it can't convert (here one that
        breaks the schema): it is listed to convert by hand, its value untouched."""
        repo = Golden(self, json_configs=True)
        units_json = repo.root / f"{OLD_REVIEW}/units.json"
        value = json.loads(units_json.read_text())
        value["units"] = "not a list"
        units_json.write_text(json.dumps(value, indent=2) + "\n")
        repo.commit("a units file the schema refuses")
        text = units_json.read_text()
        r = repo.migrate()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn(f"kept {OLD_REVIEW}/units.json", r.stdout)
        self.assertIn("`discipline config migrate` kept a JSON config (above): convert it by hand", r.stdout)
        where = next(p for p in (repo.root / ".discipline/units.json", units_json) if p.is_file())
        self.assertEqual(where.read_text(), text, "the JSON units file is as it was")
        self.assertFalse((repo.root / ".discipline/units.yaml").exists(), "and no YAML file beside it")

    def test_changes_staged_before_are_named(self):
        """Review finding records#3: step 7 names what was staged before it, so the person commits only the
        migration."""
        repo = Golden(self)
        repo.write("src/b.py", "b = 1\n")
        repo.git("add", "src/b.py")
        r = repo.migrate()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("(the index also has changes staged before: src/b.py;", r.stdout)

    def test_lookalike_places_are_not_old_places(self):
        """Review finding records#1: `.claude/reviewers/**` and `.claude/review-notes.md` only start like an
        old place (MovedGlobTest): nothing is left for a person, and a second run has nothing to do."""
        repo = Golden(self)
        repo.append(".gitignore", ".claude/review-notes.md\n.claude/builder.log\n")
        units = repo.root / f"{OLD_REVIEW}/units.yaml"
        value = yamlconf.loads(units.read_text())
        value["units"][0]["exclude"] = [".claude/reviewers/**", ".claude/review-notes.md"]
        units.write_text(yamlconf.dumps(value))
        repo.commit("lookalikes")
        r = repo.migrate()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("left for a person", r.stdout)
        self.assertIn(".claude/review-notes.md", repo.read(".gitignore").splitlines())
        self.assertEqual(config.load("units", repo.root)["units"][0]["exclude"],
                         [".claude/reviewers/**", ".claude/review-notes.md"])
        repo.git("commit", "-q", "-m", migrate.COMMIT_MESSAGE)
        again = repo.migrate()
        self.assertEqual((again.returncode, again.stdout.strip()), (0, "already on the 0.9 layout: nothing to do"))

    def test_a_glob_list_with_a_comment_inside_is_left(self):
        repo = Golden(self)
        units = repo.root / f"{OLD_REVIEW}/units.yaml"
        text = units.read_text().replace(f"  - {OLD_REVIEW}/**\n", f"  # ours\n  - {OLD_REVIEW}/**\n", 1)
        self.assertNotEqual(text, units.read_text())
        units.write_text(text)
        repo.commit("a comment in globalExclude")
        r = repo.migrate()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("`globalExclude` not rewritten", r.stdout)
        self.assertIn(f"  - {OLD_REVIEW}/**\n", repo.read(".discipline/units.yaml"), "left as it was")
        self.assertIn(".discipline/project.yaml", repo.read(".discipline/units.yaml"), "the other globs rewritten")

    def test_crlf_ignore_lines_keep_their_endings(self):
        repo = Golden(self)
        (repo.root / ".gitignore").write_bytes(repo.read(".gitignore").replace("\n", "\r\n").encode())
        repo.commit("crlf")
        self.assertEqual(repo.migrate().returncode, 0)
        data = (repo.root / ".gitignore").read_bytes()
        self.assertIn(f"{NEW_REVIEW}/run.json\r\n".encode(), data)
        self.assertNotIn(b"\n", data.replace(b"\r\n", b""))

    def test_a_new_line_already_there_drops_the_old_one(self):
        repo = Golden(self)
        repo.append(".gitignore", f"{NEW_REVIEW}/run.json\n")
        repo.commit("the new line too")
        self.assertEqual(repo.migrate().returncode, 0)
        lines = repo.read(".gitignore").splitlines()
        self.assertEqual(lines.count(f"{NEW_REVIEW}/run.json"), 1)
        self.assertNotIn(f"{OLD_REVIEW}/run.json", lines)


class MovedGlobTest(unittest.TestCase):
    """`moved_glob` over the tricky inputs: a config's path inside the old records folder, the folder itself,
    a lookalike prefix, an old place not at the start."""

    def test_globs(self):
        cases = {
            ".claude/review/**": ".discipline/review/**",
            ".claude/review": ".discipline/review",
            ".claude/review/ledger.jsonl": ".discipline/review/ledger.jsonl",
            ".claude/review/units.yaml": ".discipline/units.yaml",
            ".claude/review/project.json": ".discipline/project.json",
            ".claude/review/project.*": ".discipline/project.*",
            ".claude/build/**": ".discipline/build/**",
            ".claude/reviewers/**": None,
            ".claude/review-notes.md": None,
            "**/.claude/review/**": None,
            ".claude/settings.json": None,
            "src/**": None,
            "": None,
        }
        for glob, want in cases.items():
            self.assertEqual(migrate.moved_glob(glob), want, glob)

    def test_names_old_place_matches_whole_components_only(self):
        """Review finding records#1: the check for the globs and the ignore lines `moved_glob` leaves."""
        for text in (".claude/review", ".claude/review/**", "**/.claude/review/**", "!.claude/build/x",
                     ".claude/review/mine.txt", "src/.claude/review*", ".claude/build", ".claude/review ",
                     ".claude/review[12]", ".claude/review?", ".claude/review{a,b}"):
            self.assertTrue(migrate.names_old_place(text), text)
        for text in (".claude/reviewers/**", ".claude/review-notes.md", ".claude/review.md", ".claude/builder.log",
                     "x.claude/review/**", ".claude/settings.json", "", "src/**"):
            self.assertFalse(migrate.names_old_place(text), text)

    def test_every_old_place_maps_to_its_new_one(self):
        for name, loc in paths.LOCATIONS.items():
            if loc.old == loc.new or name == "instructions":
                continue
            probe = loc.old + (".yaml" if loc.kind == paths.CONFIG else "/x")
            self.assertEqual(migrate.moved_glob(probe), loc.new + probe[len(loc.old):], name)


if __name__ == "__main__":
    unittest.main()
