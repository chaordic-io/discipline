"""Run worktrees, claims and locks in git's common directory, and delivery by merge
(docs/proposals/dag-runner.md §3.6, §5 "Worktrees and delivery"; docs/SPEC.md §6.9): against real git
repositories in temporary folders (`tests/test_team.py` `Repo`), never this one (E5)."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

PLUGIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from discipline import frontmatter, run as run_mod, runs, worktrees  # noqa: E402
from test_tasks import TaskRepo  # noqa: E402
from test_team import clean_env, write_config  # noqa: E402


class Base(unittest.TestCase):
    """A set-up repository on `main` (its gate `true`), and a scratch folder outside it for what a gate
    writes down."""

    def setUp(self):
        self.repo = TaskRepo()
        self.scratch = Path(tempfile.mkdtemp())
        self.children: list[subprocess.Popen] = []

    def tearDown(self):
        for child in self.children:
            if child.poll() is None:
                child.kill()
            child.wait()
            for stream in (child.stdin, child.stdout):
                if stream is not None and not stream.closed:
                    stream.close()
        self.repo.close()
        shutil.rmtree(self.scratch, ignore_errors=True)

    def set_project(self, **values) -> None:
        r = self.repo
        project = r.read_config("project")
        project.update(values)
        r.write_config("project", project)
        r.commit("settings")

    def rev(self, ref: str) -> str:
        return self.repo.git("rev-parse", ref).strip()

    def commit_in(self, where: Path, rel: str, text: str, msg: str = "work") -> str:
        (where / rel).parent.mkdir(parents=True, exist_ok=True)
        (where / rel).write_text(text)
        subprocess.run(["git", "add", "-A"], cwd=where, check=True, env=clean_env())
        subprocess.run(["git", "commit", "-q", "-m", msg], cwd=where, check=True, env=clean_env())
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=where, check=True, capture_output=True, text=True,
                              env=clean_env()).stdout.strip()

    def worktree_count(self) -> int:
        return sum(1 for line in self.repo.git("worktree", "list", "--porcelain").splitlines() if line.startswith("worktree "))

    def child(self, code: str) -> subprocess.Popen:
        """A Python process with this package importable, waiting on its standard input to end."""
        env = {**clean_env(), "PYTHONPATH": str(PLUGIN / "src")}
        p = subprocess.Popen([sys.executable, "-c", textwrap.dedent(code)], cwd=self.repo.root, env=env,
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.children.append(p)
        return p


class RunWorktreeTest(Base):
    def test_a_runs_worktree_and_branch(self):
        r = self.repo
        made = worktrees.create(r.root, "r1")
        path = Path(made["path"])
        self.assertEqual(path, r.root / ".discipline" / "worktrees" / "r1")
        self.assertEqual((made["branch"], made["target"], made["base"]), ("discipline/run/r1", "main", self.rev("main")))
        self.assertEqual(self.rev("discipline/run/r1"), self.rev("main"), "the branch starts at the target's head")
        self.assertEqual(worktrees.checked_out_in(r.root, "discipline/run/r1"), path)
        self.assertTrue((path / "src" / "a.py").is_file())
        self.assertEqual(r.git("status", "--porcelain"), "", "the person's checkout doesn't see run worktrees")
        self.assertEqual(worktrees.worktree_of(path, "r1"), path, "the primary worktree's folder, from any worktree")
        with self.assertRaises(worktrees.WorktreeError):
            worktrees.create(r.root, "r1")  # its worktree is there already
        with self.assertRaises(worktrees.WorktreeError):
            worktrees.create(r.root, "r2", "no-such-branch")
        with self.assertRaises(worktrees.WorktreeError):
            worktrees.create(r.root, "../escape")

    def test_worktree_setup_runs_there_first(self):
        r = self.repo
        self.set_project(worktreeSetup="`touch .setup-ran && echo installed`")
        made = worktrees.create(r.root, "r1")
        self.assertEqual(made["setup"], "touch .setup-ran && echo installed")
        self.assertEqual(made["output"], "installed")
        self.assertTrue((Path(made["path"]) / ".setup-ran").is_file(), "run in the run's worktree")
        self.assertFalse((r.root / ".setup-ran").exists())
        self.assertEqual(worktrees.setup_command(r.root), "touch .setup-ran && echo installed")

    def test_no_setup_and_a_placeholder_run_nothing(self):
        for value in ("", "<the command that installs dependencies>", None, 3):
            self.set_project(worktreeSetup=value)
            self.assertEqual(worktrees.setup_command(self.repo.root), "", value)

    def test_a_failing_setup_stops_the_run_with_its_output(self):
        r = self.repo
        self.set_project(worktreeSetup="echo fetching; echo no network >&2; exit 3")
        with self.assertRaises(worktrees.SetupFailed) as e:
            worktrees.create(r.root, "r1")
        self.assertIn("no network", e.exception.output)
        self.assertIn("fetching", str(e.exception))
        self.assertIn("exit 3", str(e.exception))
        self.assertFalse((r.root / ".discipline" / "worktrees" / "r1").exists(), "nothing was built there")
        self.assertEqual(r.try_git("rev-parse", "--verify", "-q", "discipline/run/r1").returncode, 1)
        self.assertEqual(self.worktree_count(), 1)

    def test_the_setup_runner_s_result_and_environment(self):
        # One runner for a run's worktree and a read-only node's (`pin_nodes`), so both are set up alike.
        r = self.repo
        self.set_project(worktreeSetup="")
        self.assertEqual(worktrees.run_setup(r.root), ("", 0, ""))
        self.set_project(worktreeSetup="for i in $(seq 1 50); do echo line$i; done; echo ${GIT_DIR:-nogitdir}; "
                                       "read x || echo nostdin; exit 4")
        with mock.patch.dict(os.environ, {"GIT_DIR": "/elsewhere"}):
            command, code, output = worktrees.run_setup(r.root)
        self.assertEqual(code, 4)
        self.assertTrue(command.startswith("for i in"))
        lines = output.splitlines()
        self.assertEqual(len(lines), 40, "the last 40 lines")
        self.assertEqual(lines[-2:], ["nogitdir", "nostdin"], "no GIT_* leak, no standard input")
        self.assertEqual(lines[0], "line13", "52 lines: the first 12 dropped")

    def test_removed_after_delivery_and_kept_when_undelivered(self):
        r = self.repo
        run = runs.Run.create(r.root, time.time(), target="main")
        rid = run.info()["id"]
        path = Path(worktrees.create(r.root, rid, "main")["path"])
        self.commit_in(path, "src/run.py", "r = 1\n")
        worktrees.claim_task(r.root, rid, "invoicing/01", ["src/billing/"])
        kept = worktrees.finish(r.root, rid, "main")
        self.assertFalse(kept["removed"])
        self.assertIn("not delivered", kept["reason"])
        self.assertTrue(path.is_dir())
        self.assertEqual(run.info()["kept"], kept["reason"], "run status reads why it was kept")
        self.assertEqual(worktrees.claims(r.root), [], "the claims are released all the same")
        self.assertEqual(worktrees.deliver(r.root, rid, "main")["state"], "delivered")
        (path / "src" / "scratch.py").write_text("unfinished\n")
        self.assertIn("uncommitted", worktrees.finish(r.root, rid, "main")["reason"], "nothing uncommitted is lost")
        (path / "src" / "scratch.py").unlink()
        done = worktrees.finish(r.root, rid, "main")
        self.assertTrue(done["removed"], done)
        self.assertFalse(path.exists())
        self.assertEqual(r.try_git("rev-parse", "--verify", "-q", f"discipline/run/{rid}").returncode, 1)
        self.assertEqual(self.worktree_count(), 1)
        self.assertEqual((r.root / "src" / "run.py").read_text(), "r = 1\n", "the work is in the target")

    def test_a_kept_reason_names_every_uncommitted_path_whole(self):
        """Regression (dag-runner/14): the porcelain output was stripped as a whole, so a first line with
        a status of ` M` lost the space and its path lost its first letter (`rc/a.py`)."""
        r = self.repo
        rid = "r1"
        path = Path(worktrees.create(r.root, rid, "main")["path"])
        (path / "src" / "a.py").write_text("a = 'changed, uncommitted'\n")
        reason = worktrees.finish(r.root, rid, "main")["reason"]
        self.assertEqual(reason, "its worktree has uncommitted changes: src/a.py")
        (path / "src" / "a.py").write_text((r.root / "src" / "a.py").read_text())
        (path / "src" / "my notes.py").write_text("n = 1\n")
        (path / "zz.txt").write_text("z\n")
        reason = worktrees.finish(r.root, rid, "main")["reason"]
        self.assertEqual(reason, "its worktree has uncommitted changes: src/my notes.py, zz.txt",
                         "untracked files, and a path with a space, unquoted and whole")

    def test_uncommitted_paths_of_renames_and_staged_changes(self):
        r = self.repo
        path = Path(worktrees.create(r.root, "r1", "main")["path"])
        subprocess.run(["git", "mv", "src/a.py", "src/renamed a.py"], cwd=path, check=True, env=clean_env())
        self.assertEqual(worktrees.uncommitted(path), ["src/renamed a.py"], "a rename names its new path, once")
        self.assertEqual(worktrees.uncommitted(r.root), [], "a clean worktree has nothing uncommitted")

    def test_a_run_id_that_leads_out_of_the_worktrees_folder_is_refused_and_deletes_nothing(self):
        """Review finding records#1: `finish`, `deliver` and `worktree_of` build paths from the run id, so
        they refuse one that isn't (`../../src` would make `finish` delete the repository's `src/`)."""
        r = self.repo
        for bad in ("../escape", "../../src", "../../.."):
            with self.assertRaises(worktrees.WorktreeError):
                worktrees.finish(r.root, bad, "main")
            with self.assertRaises(worktrees.WorktreeError):
                worktrees.deliver(r.root, bad, "main")
            with self.assertRaises(worktrees.WorktreeError):
                worktrees.worktree_of(r.root, bad)
        self.assertTrue((r.root / "src" / "a.py").is_file(), "nothing outside .discipline/worktrees/ is deleted")

    def test_what_git_leaves_is_deleted_only_inside_the_worktrees_folder(self):
        """records#1: the rmtree fallback of `_remove_worktree` never reaches outside `.discipline/worktrees/`,
        nor deletes the folder itself."""
        r = self.repo
        outside = r.root / "src"
        worktrees._remove_worktree(r.root, outside)
        self.assertTrue((outside / "a.py").is_file())
        folder = r.root / worktrees.WORKTREES
        folder.mkdir(parents=True, exist_ok=True)
        worktrees._remove_worktree(r.root, folder)
        self.assertTrue(folder.is_dir())
        leftover = folder / "gone-run"
        leftover.mkdir()
        (leftover / "f").write_text("x")
        worktrees._remove_worktree(r.root, leftover)
        self.assertFalse(leftover.exists(), "a leftover inside it is cleared")


class TaskWorktreeTest(Base):
    def test_a_task_worktree_is_made_from_the_runs_worktree(self):
        r = self.repo
        r.ok("tasks", "new", "Numbers", "--proposal", "invoicing", "--owns", "src/billing/")
        r.commit("a task")
        path = Path(worktrees.create(r.root, "r1")["path"])
        tip = self.commit_in(path, "src/run.py", "r = 1\n", "the run's own commit")
        made = worktrees.task_worktree(path, "invoicing/01", "r1")
        task_path = Path(made["path"])
        self.assertTrue(made["worktree"])
        self.assertEqual(task_path, path / ".claude" / "build" / "worktrees" / "invoicing__01")
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=task_path, capture_output=True, text=True,
                              env=clean_env()).stdout.strip()
        self.assertEqual(head, tip, "it starts from the run's commit, not the target's")
        self.assertTrue((task_path / "src" / "run.py").is_file())
        with self.assertRaises(worktrees.WorktreeError):
            worktrees.task_worktree(path, "invoicing/09")


class ClaimTest(Base):
    def test_a_claim_names_its_run_and_process_and_holds_others_off(self):
        r = self.repo
        self.assertEqual(worktrees.claim_task(r.root, "a", "invoicing/01", ["src/billing/"]), [])
        [task] = [c for c in worktrees.claims(r.root) if c["kind"] == "task"]
        self.assertEqual((task["key"], task["run"], task["pid"]), ("invoicing/01", "a", os.getpid()))
        self.assertTrue(task["start"])
        folder = r.root / ".git" / "discipline" / "claims"
        self.assertEqual(sorted(p.name for p in folder.glob("*.json")),
                         ["path-src%2Fbilling%2F.json", "task-invoicing%2F01.json"])
        self.assertEqual(worktrees.claim_task(r.root, "a", "invoicing/01", ["src/billing/"]), [], "a run's own claim")
        [held] = worktrees.claim_task(r.root, "b", "invoicing/01", ["src/pages/"])
        self.assertEqual((held["kind"], held["run"]), ("task", "a"))
        # Path locks hold when the paths overlap: one a folder of the other.
        [held] = worktrees.claim_task(r.root, "b", "invoicing/02", ["src/billing/numbers.py"])
        self.assertEqual((held["kind"], held["key"]), ("path", "src/billing/"))
        self.assertEqual(sorted(c["key"] for c in worktrees.claims(r.root)), ["invoicing/01", "src/billing/"],
                         "a refused claim claims nothing")
        self.assertEqual(worktrees.claim_task(r.root, "b", "invoicing/02", ["src/pages/"]), [])
        self.assertEqual(worktrees.held_elsewhere(r.root, "b"),
                         {"task": {"invoicing/01": "a"}, "unit": {}, "path": {"src/billing/": "a"}})
        self.assertEqual(set(worktrees.held_elsewhere(r.root)["task"]), {"invoicing/01", "invoicing/02"})
        self.assertEqual(worktrees.release(r.root, "a"), 2)
        self.assertEqual(worktrees.held_elsewhere(r.root, "b")["task"], {})

    def test_claims_are_shared_by_every_worktree(self):
        r = self.repo
        path = Path(worktrees.create(r.root, "a")["path"])
        worktrees.claim_units(path, "a", ["billing"])
        self.assertEqual(worktrees.held_elsewhere(r.root, "b")["unit"], {"billing": "a"})
        self.assertEqual(worktrees.common_dir(path), worktrees.common_dir(r.root))

    def test_two_runs_claiming_from_one_queue_never_take_the_same_task_or_unit(self):
        r = self.repo
        go = self.scratch / "go"
        code = f"""
            import json, sys, time
            from pathlib import Path
            from discipline import worktrees
            run = sys.argv[1]
            while not Path({str(go)!r}).exists():
                time.sleep(0.01)
            tasks = [t for t in (f"q/{{i:02}}" for i in range(30))
                     if not worktrees.claim_task(".", run, t, [f"src/{{t}}/"])]
            units, _ = worktrees.claim_units(".", run, [f"u{{i}}" for i in range(30)])
            print(json.dumps({{"tasks": tasks, "units": units}}), flush=True)
            sys.stdin.read()  # alive until the test has looked: a finished run's claims lapse
            """
        env = {**clean_env(), "PYTHONPATH": str(PLUGIN / "src")}
        kids = [subprocess.Popen([sys.executable, "-c", textwrap.dedent(code), run], cwd=r.root, env=env,
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) for run in ("a", "b")]
        self.children += kids
        go.write_text("go")
        got = [json.loads(k.stdout.readline()) for k in kids]
        for kind, n in (("tasks", 30), ("units", 30)):
            a, b = set(got[0][kind]), set(got[1][kind])
            self.assertEqual(a & b, set(), f"no {kind[:-1]} taken twice")
            self.assertEqual(len(a | b), n, f"every {kind[:-1]} taken by one of them")
        held = worktrees.held_elsewhere(r.root)
        self.assertEqual({held["task"][t] for t in got[0]["tasks"]}, {"a"} if got[0]["tasks"] else set())
        for k in kids:
            k.stdin.close()
            k.wait()
        self.assertEqual(worktrees.claims(r.root), [], "both runs ended: their claims lapsed")

    def test_a_crashed_runs_claims_lapse(self):
        r = self.repo
        sleeper = subprocess.Popen(["sleep", "30"])
        self.children.append(sleeper)
        dead = {"pid": sleeper.pid, "start": worktrees.process_start(sleeper.pid)}
        self.assertTrue(dead["start"])
        self.assertEqual(worktrees.claim_task(r.root, "crashed", "invoicing/01", ["src/billing/"], dead), [])
        self.assertEqual(len(worktrees.claim_task(r.root, "b", "invoicing/01", [])), 1, "held while it runs")
        sleeper.kill()
        sleeper.wait()
        self.assertEqual(worktrees.process_start(sleeper.pid), "")
        self.assertEqual(worktrees.held_elsewhere(r.root)["task"], {}, "a dead pid's claim lapsed")
        self.assertEqual(worktrees.claim_task(r.root, "b", "invoicing/01", ["src/billing/"]), [])
        # A reused pid: a live process, but not the one that claimed (another start time).
        reused = {"pid": os.getpid(), "start": "proc:1" if Path("/proc/self/stat").exists() else "ps:Thu Jan  1 00:00:00 1970"}
        self.assertFalse(worktrees.alive(reused))
        self.assertEqual(worktrees.claim(r.root, "reused", [("unit", "billing")], reused), [])
        self.assertEqual(worktrees.held_elsewhere(r.root)["unit"], {})
        self.assertEqual(worktrees.claim_units(r.root, "b", ["billing"]), (["billing"], []))
        # A claim file cut short (a crash mid-write) is no claim.
        (r.root / ".git" / "discipline" / "claims" / "unit-core.json").write_text('{"run": "x", "pi')
        self.assertEqual(worktrees.claim_units(r.root, "b", ["core"]), (["core"], []))

    def test_a_resumed_run_takes_over_its_own_claims(self):
        r = self.repo
        sleeper = subprocess.Popen(["sleep", "30"])
        self.children.append(sleeper)
        before = {"pid": sleeper.pid, "start": worktrees.process_start(sleeper.pid)}
        worktrees.claim_task(r.root, "a", "invoicing/01", [], before)
        self.assertEqual(worktrees.claim_task(r.root, "a", "invoicing/01", []), [])
        [mine] = worktrees.claims(r.root)
        self.assertEqual((mine["run"], mine["pid"]), ("a", before["pid"]), "still the live process's")
        sleeper.kill()
        sleeper.wait()
        self.assertEqual(worktrees.claims(r.root), [], "its process is gone")
        self.assertEqual(worktrees.claim_task(r.root, "a", "invoicing/01", []), [])
        [mine] = worktrees.claims(r.root)
        self.assertEqual(mine["pid"], os.getpid(), "the resumed process holds it now")

    def test_refused_claims(self):
        with self.assertRaises(worktrees.WorktreeError):
            worktrees.claim(self.repo.root, "", [("task", "x")])
        with self.assertRaises(worktrees.WorktreeError):
            worktrees.claim(self.repo.root, "a", [("branch", "x")])
        outside = self.scratch / "plain"
        outside.mkdir()
        self.assertEqual(worktrees.held_elsewhere(outside), {"task": {}, "unit": {}, "path": {}})
        self.assertEqual(worktrees.claims(outside), [])
        self.assertEqual(worktrees.release(outside, "a"), 0)

    def test_long_keys_get_a_short_file_name(self):
        key = "src/" + "x" * 400
        self.assertEqual(worktrees.claim(self.repo.root, "a", [("path", key)]), [])
        [c] = worktrees.claims(self.repo.root)
        self.assertEqual(c["key"], key)


class ReviewPlanClaimTest(Base):
    def test_review_plan_leaves_out_units_another_live_run_claimed(self):
        r = self.repo

        def plan(**env) -> dict:
            out = subprocess.run([str(PLUGIN / "bin" / "discipline"), "review", "plan", "--max-units", "10"],
                                 cwd=r.root, capture_output=True, text=True, env={**clean_env(), **env})
            self.assertEqual(out.returncode, 0, out.stderr)
            return json.loads(out.stdout)

        before = plan()
        self.assertEqual(sorted(s["unit"] for s in before["selected"]), ["billing", "core"])
        self.assertNotIn("claimed", before, "no claims: the plan is as it was")
        self.assertEqual(worktrees.claim_units(r.root, "other", ["billing"]), (["billing"], []))
        after = plan()
        self.assertEqual([s["unit"] for s in after["selected"]], ["core"])
        self.assertEqual(after["claimed"], [{"unit": "billing", "run": "other"}])
        mine = plan(DISCIPLINE_RUN="other")
        self.assertEqual(sorted(s["unit"] for s in mine["selected"]), ["billing", "core"], "the run's own claim")
        worktrees.release(r.root, "other")
        self.assertEqual(sorted(s["unit"] for s in plan()["selected"]), ["billing", "core"])


    def test_review_plan_holds_back_open_findings_in_a_claimed_unit(self):
        """Review finding review-loop#1: carried open findings in a unit another run claimed are that run's
        to fix, so the plan doesn't hand them to this run's fixer (docs/SPEC.md §6.9)."""
        r = self.repo

        def plan() -> dict:
            out = subprocess.run([str(PLUGIN / "bin" / "discipline"), "review", "plan", "--max-units", "10"],
                                 cwd=r.root, capture_output=True, text=True, env=clean_env())
            self.assertEqual(out.returncode, 0, out.stderr)
            return json.loads(out.stdout)

        history = r.root / ".claude" / "review" / "history.jsonl"
        history.parent.mkdir(parents=True, exist_ok=True)
        rows = [{"at": 1, "unit": u, "lens": "behaviour", "severity": "low", "file": f"src/{u}/x.py", "line": 1,
                 "title": f"open in {u}", "status": "open", "scenario": "s", "fix": "f", "run": 1}
                for u in ("billing", "core")]
        history.write_text("".join(json.dumps(row) + "\n" for row in rows))
        self.assertEqual(sorted(o["unit"] for o in plan()["open"]), ["billing", "core"])
        worktrees.claim_units(r.root, "other", ["billing"])
        after = plan()
        self.assertEqual([o["unit"] for o in after["open"]], ["core"], "billing's finding is run other's to fix")
        self.assertEqual(after["claimed"], [{"unit": "billing", "run": "other", "open": 1}])
        worktrees.release(r.root, "other")
        self.assertEqual(sorted(o["unit"] for o in plan()["open"]), ["billing", "core"], "back once released")


class DeliveryTest(Base):
    def setUp(self):
        super().setUp()
        self.log = self.scratch / "gate.log"

    def gate_logs(self, *files: str) -> None:
        """A gate that writes down where it ran and what the files it names held there."""
        cat = " ".join(files)
        self.set_project(gate=f"git rev-parse --show-toplevel >> {self.log} && cat {cat} >> {self.log}")

    def run_with(self, run: str, rel: str, text: str) -> tuple[Path, str]:
        path = Path(worktrees.create(self.repo.root, run, "main")["path"])
        return path, self.commit_in(path, rel, text)

    def test_fast_forward_when_the_target_hasnt_moved(self):
        r = self.repo
        self.gate_logs("src/a.py")
        _, tip = self.run_with("r1", "src/run.py", "r = 1\n")
        done = worktrees.deliver(r.root, "r1", "main")
        self.assertEqual((done["state"], done["how"], done["commit"]), ("delivered", "fast-forward", tip))
        self.assertEqual(self.rev("main"), tip)
        self.assertEqual((r.root / "src" / "run.py").read_text(), "r = 1\n", "the checked-out target's files follow")
        self.assertFalse(self.log.exists(), "the run's commit was gated already: no gate runs")
        again = worktrees.deliver(r.root, "r1", "main")
        self.assertEqual((again["state"], again["how"]), ("delivered", "up to date"))

    def test_a_target_not_checked_out_moves_only_its_ref(self):
        r = self.repo
        r.git("branch", "release", "main")
        path = Path(worktrees.create(r.root, "r1", "release")["path"])
        tip = self.commit_in(path, "src/run.py", "r = 1\n")
        head = self.rev("HEAD")
        self.assertEqual(worktrees.deliver(r.root, "r1", "release")["state"], "delivered")
        self.assertEqual((self.rev("release"), self.rev("HEAD")), (tip, head))

    def test_a_moved_target_and_a_clean_merge_is_gated_on_its_tree(self):
        r = self.repo
        self.gate_logs("src/run.py", "src/main.py")
        path, tip = self.run_with("r1", "src/run.py", "from the run\n")
        r.write("src/main.py", "from main\n")
        r.commit("main moved")
        moved = self.rev("main")
        done = worktrees.deliver(r.root, "r1", "main")
        self.assertEqual((done["state"], done["how"]), ("delivered", "merge"), done)
        merge = done["commit"]
        self.assertEqual(self.rev("main"), merge)
        self.assertEqual(r.git("rev-parse", f"{merge}^1", f"{merge}^2").split(), [tip, moved])
        body = r.git("log", "-1", "--format=%B", merge)
        self.assertIn("Deliver run r1: merge main into its work", body)
        verified = r.git("log", "-1", "--format=%(trailers:key=Verified,valueonly)", merge).strip()
        self.assertEqual(verified, "gate")
        self.assertEqual(done["verified"], "gate")
        where, *held = self.log.read_text().splitlines()
        self.assertIn(".discipline/worktrees/r1.merge-", where, "the gate ran in the temporary worktree")
        self.assertEqual(held, ["from the run", "from main"], "on exactly the merged tree")
        self.assertEqual(r.git("show", "--name-only", "--format=", merge).split(), [".claude/review/runs.jsonl"],
                         "the merge carries the gate's own line in the runs log, nothing else of its own")
        self.assertEqual(self.worktree_count(), 2, "the temporary worktree is gone; the run's stays")
        self.assertEqual(self.rev("discipline/run/r1"), merge, "the run builds on from the merge")
        self.assertEqual((path / "src" / "main.py").read_text(), "from main\n")

    def test_a_merge_whose_tree_passed_before_is_verified_gate_cached(self):
        """Review finding records#3: a merged tree whose gate pass on the same code is reused carries
        `Verified: gate (cached)` (docs/decisions/2026-12-14-the-verified-line-is-worked-out-from-the-records)."""
        r = self.repo
        self.gate_logs("src/run.py")
        for run in ("r1", "r2"):  # the same change, as two commits
            path = Path(worktrees.create(r.root, run, "main")["path"])
            self.commit_in(path, "src/run.py", "same\n", msg=f"work of {run}")
        r.write("src/main.py", "from main\n")
        r.commit("main moved")
        first = worktrees.deliver(r.root, "r1", "main")
        self.assertEqual((first["how"], first["verified"]), ("merge", "gate"), first)
        second = worktrees.deliver(r.root, "r2", "main")
        self.assertEqual((second["state"], second["how"]), ("delivered", "merge"), second)
        self.assertEqual(second["verified"], "gate (cached)")
        trailer = r.git("log", "-1", "--format=%(trailers:key=Verified,valueonly)", second["commit"]).strip()
        self.assertEqual(trailer, "gate (cached)")
        self.assertEqual(len(self.log.read_text().splitlines()), 2, "the gate ran once, for the first merge")

    def test_a_run_branch_checked_out_nowhere_moves_to_the_merge(self):
        """records#3: `_advance` moves a run branch that has no worktree by its ref, from the run's tip."""
        r = self.repo
        path, tip = self.run_with("r1", "src/run.py", "r = 1\n")
        r.git("worktree", "remove", "--force", str(path))
        self.assertIsNone(worktrees.checked_out_in(r.root, "discipline/run/r1"))
        r.write("src/main.py", "m = 1\n")
        r.commit("main moved")
        done = worktrees.deliver(r.root, "r1", "main")
        self.assertEqual((done["state"], done["how"]), ("delivered", "merge"), done)
        self.assertEqual(self.rev("discipline/run/r1"), done["commit"])
        self.assertEqual(r.git("rev-parse", f"{done['commit']}^1").strip(), tip)

    def test_a_merge_commit_that_fails_stops_delivery_and_leaves_the_target(self):
        """records#3: a refused merge commit (here a `commit-msg` hook) stops the delivery; main is untouched."""
        r = self.repo
        _, tip = self.run_with("r1", "src/run.py", "r = 1\n")
        r.write("src/main.py", "m = 1\n")
        r.commit("main moved")
        moved = self.rev("main")
        hook = r.root / ".git" / "hooks" / "commit-msg"
        hook.parent.mkdir(parents=True, exist_ok=True)
        hook.write_text("#!/bin/sh\necho refused by the hook >&2\nexit 1\n")
        hook.chmod(0o755)
        done = worktrees.deliver(r.root, "r1", "main")
        self.assertEqual(done["state"], "stopped", done)
        self.assertIn("git commit of the merge failed", done["reason"])
        self.assertIn("refused by the hook", done["reason"])
        self.assertEqual((self.rev("main"), self.rev("discipline/run/r1")), (moved, tip))
        self.assertEqual(self.worktree_count(), 2, "the temporary worktree is gone")

    def test_a_conflicting_merge_stops_delivery_and_leaves_the_target(self):
        r = self.repo
        self.gate_logs("src/a.py")
        _, tip = self.run_with("r1", "src/a.py", "a = 'run'\n")
        r.write("src/a.py", "a = 'main'\n")
        r.commit("main moved")
        moved = self.rev("main")
        done = worktrees.deliver(r.root, "r1", "main")
        self.assertEqual((done["state"], done["conflicts"]), ("stopped", ["src/a.py"]))
        self.assertIn("conflicts in src/a.py", done["reason"])
        self.assertEqual(self.rev("main"), moved, "the target is untouched")
        self.assertEqual(self.rev("discipline/run/r1"), tip, "the run's branch keeps the work")
        self.assertEqual(r.git("status", "--porcelain"), "")
        self.assertEqual(self.worktree_count(), 2)
        self.assertFalse(self.log.exists(), "no gate on a merge that didn't happen")

    def test_a_merge_whose_gate_fails_stops_delivery_and_leaves_the_target(self):
        r = self.repo
        self.set_project(gate="echo the merged tree fails; exit 1")
        _, tip = self.run_with("r1", "src/run.py", "r = 1\n")
        r.write("src/main.py", "m = 1\n")
        r.commit("main moved")
        moved = self.rev("main")
        done = worktrees.deliver(r.root, "r1", "main")
        self.assertEqual(done["state"], "stopped")
        self.assertIn("the merged tree fails", done["tail"])
        self.assertIn("the gate fails", done["reason"])
        self.assertEqual((self.rev("main"), self.rev("discipline/run/r1")), (moved, tip))
        self.assertEqual(self.worktree_count(), 2)

    def test_a_checked_out_target_keeps_unrelated_uncommitted_changes(self):
        """(verify) dag-runner.md §2: `git merge --ff-only` in a worktree keeps uncommitted changes that
        don't conflict."""
        r = self.repo
        _, tip = self.run_with("r1", "src/run.py", "r = 1\n")
        r.write("src/b.py", "b = 'mine, uncommitted'\n")
        r.write("notes.txt", "a person's notes\n")
        done = worktrees.deliver(r.root, "r1", "main")
        self.assertEqual((done["state"], self.rev("main")), ("delivered", tip))
        self.assertEqual((r.root / "src" / "b.py").read_text(), "b = 'mine, uncommitted'\n")
        self.assertEqual((r.root / "notes.txt").read_text(), "a person's notes\n")
        self.assertEqual((r.root / "src" / "run.py").read_text(), "r = 1\n")
        self.assertEqual(sorted(r.git("status", "--porcelain").splitlines()), [" M src/b.py", "?? notes.txt"])

    def test_a_checked_out_target_with_conflicting_changes_waits_and_loses_nothing(self):
        """(verify) dag-runner.md §2: `git merge --ff-only` refuses when uncommitted changes would be
        overwritten; the delivery waits, and the run's branch keeps the work."""
        r = self.repo
        rid = runs.Run.create(r.root, time.time(), target="main").info()["id"]
        path = Path(worktrees.create(r.root, rid, "main")["path"])
        tip = self.commit_in(path, "src/a.py", "a = 'run'\n")
        head = self.rev("main")
        r.write("src/a.py", "a = 'mine, uncommitted'\n")
        done = worktrees.deliver(r.root, rid, "main")
        self.assertEqual(done["state"], "waiting", done)
        self.assertIn("git refused to fast-forward main", done["reason"])
        self.assertEqual(done["commit"], tip)
        self.assertEqual(self.rev("main"), head)
        self.assertEqual((r.root / "src" / "a.py").read_text(), "a = 'mine, uncommitted'\n")
        self.assertEqual(self.rev(f"discipline/run/{rid}"), tip)
        recorded = runs.Run.open(r.root, rid).info()["delivery"]
        self.assertEqual((recorded["state"], recorded["commit"]), ("waiting", tip), "recorded for a retry")
        r.git("checkout", "--", "src/a.py")  # the person puts their change away: the retry delivers
        self.assertEqual(worktrees.deliver(r.root, rid, "main")["state"], "delivered")
        self.assertEqual(self.rev("main"), tip)

    def test_one_delivery_at_a_time_under_the_lock(self):
        r = self.repo
        _, tip = self.run_with("r1", "src/run.py", "r = 1\n")
        head = self.rev("main")
        holder = self.child(f"""
            import sys
            from discipline import worktrees
            with worktrees.lock({str(r.root)!r}, "delivery", "other"):
                print("held", flush=True)
                sys.stdin.read()
            """)
        self.assertEqual(holder.stdout.readline().strip(), "held")
        lock = json.loads((r.root / ".git" / "discipline" / "locks" / "delivery.json").read_text())
        self.assertEqual((lock["run"], lock["pid"]), ("other", holder.pid))
        busy = worktrees.deliver(r.root, "r1", "main", lock_timeout=0.3)
        self.assertEqual(busy["state"], "waiting")
        self.assertIn("run other", busy["reason"])
        self.assertEqual(self.rev("main"), head)
        out: dict = {}
        waiter = threading.Thread(target=lambda: out.update(worktrees.deliver(r.root, "r1", "main", lock_timeout=60)))
        waiter.start()
        time.sleep(0.8)
        self.assertTrue(waiter.is_alive(), "it waits for the lock")
        self.assertEqual(self.rev("main"), head)
        holder.stdin.close()
        holder.wait()
        waiter.join(30)
        self.assertEqual((out.get("state"), self.rev("main")), ("delivered", tip))
        self.assertFalse((r.root / ".git" / "discipline" / "locks" / "delivery.json").exists(), "released")

    def hold_delivery_lock(self) -> None:
        holder = self.child(f"""
            import sys
            from discipline import worktrees
            with worktrees.lock({str(self.repo.root)!r}, "delivery", "other"):
                print("held", flush=True)
                sys.stdin.read()
            """)
        self.assertEqual(holder.stdout.readline().strip(), "held")

    def test_the_delivery_wait_is_the_build_deliverywait_setting(self):
        # docs/SPEC.md §6.9 "Delivery by merge": `build.deliveryWait` minutes (decided 2027-01-01, was
        # docs/assumptions/dag-runner.md#a46). A fake clock stands in for the minute; the lock and git are real.
        r = self.repo
        self.set_project(build={**r.read_config("project").get("build", {}), "deliveryWait": 1})
        self.assertEqual(worktrees.delivery_wait(r.root), 60.0)
        _, tip = self.run_with("r1", "src/run.py", "r = 1\n")
        head = self.rev("main")
        self.hold_delivery_lock()

        class Clock:
            now = 1000.0
            slept = 0.0

            def monotonic(self):
                return self.now

            def sleep(self, seconds):
                self.now += seconds
                self.slept += seconds

        clock = Clock()
        with mock.patch.object(worktrees, "time", clock):
            busy = worktrees.deliver(r.root, "r1", "main", poll=0.5)
        self.assertEqual(busy["state"], "waiting")
        self.assertIn("past 60 s", busy["reason"])
        self.assertTrue(60 <= clock.slept < 61, f"stopped waiting after the minute, not {clock.slept} s")
        self.assertEqual(self.rev("main"), head)
        self.assertNotEqual(self.rev("main"), tip)

    def test_an_unset_delivery_wait_is_30_minutes(self):
        r = self.repo
        self.assertNotIn("deliveryWait", r.read_config("project").get("build", {}))
        self.assertEqual(worktrees.delivery_wait(r.root), 1800.0)
        self.assertEqual(worktrees.LOCK_TIMEOUT, 1800.0)
        for bad in (0, -1, "5", True, None):
            self.set_project(build={"deliveryWait": bad})
            self.assertEqual(worktrees.delivery_wait(r.root), 1800.0, f"{bad!r} falls back to 30 minutes")
        self.set_project(build={"deliveryWait": 0.5})
        self.assertEqual(worktrees.delivery_wait(r.root), 30.0, "a fraction of a minute is allowed")
        shutil.rmtree(r.root / ".claude")
        self.assertEqual(worktrees.delivery_wait(r.root), 1800.0, "no settings: 30 minutes")

    def test_a_crashed_deliverys_lock_lapses(self):
        r = self.repo
        _, tip = self.run_with("r1", "src/run.py", "r = 1\n")
        holder = self.child(f"""
            import sys
            from discipline import worktrees
            with worktrees.lock({str(r.root)!r}, "delivery", "crashed"):
                print("held", flush=True)
                sys.stdin.read()
            """)
        self.assertEqual(holder.stdout.readline().strip(), "held")
        holder.kill()
        holder.wait()
        self.assertTrue((r.root / ".git" / "discipline" / "locks" / "delivery.json").exists(), "left behind")
        self.assertEqual(worktrees.deliver(r.root, "r1", "main", lock_timeout=0.3)["state"], "delivered")
        self.assertEqual(self.rev("main"), tip)

    def test_a_run_never_delivers_to_its_own_branch(self):
        worktrees.create(self.repo.root, "r1")
        with self.assertRaises(worktrees.WorktreeError):
            worktrees.deliver(self.repo.root, "r1", "discipline/run/r1")
        with self.assertRaises(worktrees.WorktreeError):
            worktrees.deliver(self.repo.root, "r1", "no-such-branch")


PB = "discipline/proposal/invoicing"


class RebaseDeliveryTest(Base):
    """`delivery.integrate: rebase` (docs/proposals/node-worktrees-and-delivery.md §3.3; docs/SPEC.md §6.9): the
    run's commits rebased onto a target that moved, in a temporary worktree, each gated oldest first; the
    target moves only when all pass; the old-to-new map in `<git common dir>/discipline/rewrites.jsonl`."""

    def setUp(self):
        super().setUp()
        self.log = self.scratch / "gate.log"

    def three_commits(self, gate: str = "") -> tuple[Path, list[str]]:
        """A run with three commits on its branch (src/one.py; src/two.py; src/two.py removed and src/three.py), and main
        moved meanwhile (src/main.py). The gate writes down the subject of the commit it ran on, then runs
        `gate` (nothing when empty)."""
        r = self.repo
        self.set_project(gate=f"git log -1 --format=%s >> {self.log}" + (f" && {gate}" if gate else ""))
        path = Path(worktrees.create(r.root, "r1", "main")["path"])
        olds = [self.commit_in(path, "src/one.py", "a = 'one'\n", msg="one")]
        olds.append(self.commit_in(path, "src/two.py", "b = 1\n", msg="two"))
        (path / "src" / "two.py").unlink()
        olds.append(self.commit_in(path, "src/three.py", "c = 1\n", msg="three"))
        r.write("src/main.py", "m = 1\n")
        r.commit("main moved")
        return path, olds

    def rewrites(self) -> list[dict]:
        f = worktrees.rewrites_file(self.repo.root)
        return [json.loads(line) for line in f.read_text().splitlines()] if f.is_file() else []

    def test_a_clean_rebase_of_three_commits_gates_each_and_moves_the_target(self):
        r = self.repo
        path, olds = self.three_commits()
        moved = self.rev("main")
        done = worktrees.deliver(r.root, "r1", "main", integrate="rebase")
        self.assertEqual((done["state"], done["how"]), ("delivered", "rebase"), done)
        self.assertEqual(self.rev("main"), done["commit"])
        news = r.git("log", "--reverse", "--format=%H", f"{moved}..main").split()
        self.assertEqual(len(news), 3, "no merge commit: the three commits, rebased")
        self.assertEqual(r.git("log", "--reverse", "--format=%s", f"{moved}..main").split(), ["one", "two", "three"])
        self.assertEqual(r.git("rev-parse", f"{news[0]}^").strip(), moved)
        self.assertEqual(self.log.read_text().splitlines(), ["one", "two", "three"], "each commit gated, oldest first")
        self.assertEqual([g["commit"] for g in done["gates"]], news)
        self.assertEqual([g["was"] for g in done["gates"]], olds)
        self.assertTrue(all(isinstance(g["seconds"], float) and g["verified"] == "gate" for g in done["gates"]))
        self.assertEqual(done["gateSeconds"], round(sum(g["seconds"] for g in done["gates"]), 1))
        self.assertEqual(done["rewrites"], [{"old": o, "new": n} for o, n in zip(olds, news)])
        self.assertEqual([(x["old"], x["new"], x["run"], x["target"]) for x in self.rewrites()],
                         [(o, n, "r1", "main") for o, n in zip(olds, news)])
        self.assertEqual(self.rev("discipline/run/r1"), news[-1], "the run's branch follows, so it builds on from there")
        self.assertEqual((path / "src" / "main.py").read_text(), "m = 1\n")
        self.assertEqual(self.worktree_count(), 2, "the temporary worktree is gone")
        self.assertTrue(worktrees.finish(r.root, "r1", "main")["removed"], "delivered: the run's worktree goes")

    def test_a_tree_that_passed_before_is_not_gated_again(self):
        """A retry rebases onto the same target: commit one's tree passed the first time, so the gate cache
        skips it (`gate (cached)`); commit two failed then (a flag outside the repository), and runs again."""
        r = self.repo
        flag = self.scratch / "flag"
        flag.write_text("fail two\n")
        self.three_commits(gate=f'test "$(git log -1 --format=%s)" != two -o ! -f {flag}')
        first = worktrees.deliver(r.root, "r1", "main", integrate="rebase")
        self.assertEqual(first["state"], "stopped", first)
        flag.unlink()
        again = worktrees.deliver(r.root, "r1", "main", integrate="rebase")
        self.assertEqual(again["state"], "delivered", again)
        self.assertEqual(self.log.read_text().splitlines(), ["one", "two", "two", "three"], "one isn't gated again")
        self.assertEqual([g["verified"] for g in again["gates"]], ["gate (cached)", "gate", "gate"])

    def test_a_conflict_stops_the_delivery_with_the_target_and_the_branch_untouched(self):
        r = self.repo
        self.set_project(gate=f"git log -1 --format=%s >> {self.log}")
        path = Path(worktrees.create(r.root, "r1", "main")["path"])
        self.commit_in(path, "src/one.py", "a = 'one'\n", msg="one")
        tip = self.commit_in(path, "src/main.py", "from the run\n", msg="two")
        r.write("src/main.py", "from main\n")
        r.commit("main moved")
        moved = self.rev("main")
        done = worktrees.deliver(r.root, "r1", "main", integrate="rebase")
        self.assertEqual((done["state"], done["how"], done["conflicts"]), ("stopped", "rebase", ["src/main.py"]), done)
        self.assertIn("conflicts in src/main.py", done["reason"])
        self.assertIn("two", done["reason"], "names the commit that conflicted")
        self.assertEqual((self.rev("main"), self.rev("discipline/run/r1")), (moved, tip))
        self.assertEqual(r.git("status", "--porcelain"), "")
        self.assertEqual(self.worktree_count(), 2)
        self.assertFalse(self.log.exists(), "no gate on a rebase that didn't happen")
        self.assertEqual(self.rewrites(), [])

    def test_a_middle_commit_failing_its_gate_leaves_the_target(self):
        """Commit two fails only once rebased (src/two.py next to main's src/main.py); three passes again. The
        target stays put, whatever the commits after it would do."""
        r = self.repo
        path, olds = self.three_commits(gate="test ! -f src/two.py -o ! -f src/main.py")
        moved = self.rev("main")
        done = worktrees.deliver(r.root, "r1", "main", integrate="rebase")
        self.assertEqual((done["state"], done["how"]), ("stopped", "rebase"), done)
        self.assertIn("commit 2 of 3", done["reason"])
        self.assertIn("the target is untouched", done["reason"])
        self.assertEqual([g["verified"] for g in done["gates"]], ["gate", "failed"])
        self.assertEqual(self.log.read_text().splitlines(), ["one", "two"], "stops at the first commit that fails")
        self.assertEqual(self.rev("main"), moved)
        self.assertEqual(self.rev("discipline/run/r1"), olds[-1], "the run's branch is as it was")
        self.assertEqual(self.worktree_count(), 2)
        self.assertEqual(self.rewrites(), [], "nothing rewritten reached the target")

    def test_a_target_that_hasnt_moved_is_fast_forwarded_without_a_gate(self):
        r = self.repo
        self.set_project(gate=f"git log -1 --format=%s >> {self.log}")
        path = Path(worktrees.create(r.root, "r1", "main")["path"])
        tip = self.commit_in(path, "src/one.py", "a = 'one'\n", msg="one")
        done = worktrees.deliver(r.root, "r1", "main", integrate="rebase")
        self.assertEqual((done["state"], done["how"], self.rev("main")), ("delivered", "fast-forward", tip))
        self.assertFalse(self.log.exists())

    def test_the_runs_branch_stays_when_git_refuses_to_move_it_over_an_uncommitted_change(self):
        """Assumption a10 (docs/assumptions/node-worktrees-and-delivery.md): the target moves to the rebased
        commits, but `git reset --keep` refuses to lose the uncommitted change in the run's worktree, so the
        run's branch keeps its commits before the rebase, `branchKept` says why, and the change is intact."""
        r = self.repo
        r.write("src/shared.py", "s = 0\n")
        r.commit("shared")
        path = Path(worktrees.create(r.root, "r1", "main")["path"])
        tip = self.commit_in(path, "src/one.py", "a = 'one'\n", msg="one")
        r.write("src/shared.py", "s = 'main'\n")
        r.commit("main moved")
        (path / "src" / "shared.py").write_text("s = 'uncommitted'\n")
        done = worktrees.deliver(r.root, "r1", "main", integrate="rebase")
        self.assertEqual((done["state"], done["how"]), ("delivered", "rebase"), done)
        self.assertEqual(self.rev("main"), done["commit"], "the target moves to the rebased commit")
        self.assertEqual(self.rev("discipline/run/r1"), tip, "the run's branch stays at its old tip")
        self.assertIn("discipline/run/r1 stays at its commits before the rebase", done["branchKept"])
        self.assertEqual((path / "src" / "shared.py").read_text(), "s = 'uncommitted'\n", "the change is intact")

    def test_the_runs_branch_follows_when_nothing_uncommitted_is_in_the_way(self):
        r = self.repo
        path = Path(worktrees.create(r.root, "r1", "main")["path"])
        self.commit_in(path, "src/one.py", "a = 'one'\n", msg="one")
        r.write("src/main.py", "m = 1\n")
        r.commit("main moved")
        (path / "src" / "one.py").write_text("a = 'kept'\n")
        done = worktrees.deliver(r.root, "r1", "main", integrate="rebase")
        self.assertEqual((done["state"], done["how"]), ("delivered", "rebase"), done)
        self.assertNotIn("branchKept", done)
        self.assertEqual(self.rev("discipline/run/r1"), done["commit"])
        self.assertEqual((path / "src" / "one.py").read_text(), "a = 'kept'\n", "--keep keeps what it may")

    def test_a_branch_not_checked_out_follows_only_from_its_old_tip(self):
        """`_follow` without a worktree: a compare-and-swap of the ref, never forced."""
        r = self.repo
        path = Path(worktrees.create(r.root, "r1", "main")["path"])
        old = self.commit_in(path, "src/one.py", "a = 1\n", msg="one")
        moved = self.commit_in(path, "src/two.py", "b = 1\n", msg="two")
        worktrees._remove_worktree(r.root, path)
        main = self.rev("main")
        kept = worktrees._follow(r.root, "discipline/run/r1", old, main)
        self.assertIn("discipline/run/r1 stays at its commits before the rebase", kept)
        self.assertEqual(self.rev("discipline/run/r1"), moved, "a branch that moved isn't moved again")
        self.assertEqual(worktrees._follow(r.root, "discipline/run/r1", moved, main), "")
        self.assertEqual(self.rev("discipline/run/r1"), main)

    def test_the_mode_is_kept_in_run_json_for_a_retry(self):
        """`discipline run deliver` calls `deliver` without a mode: it retries the way the run delivered."""
        r = self.repo
        run = runs.Run.create(r.root, time.time(), target="main")
        rid = run.info()["id"]
        path = Path(worktrees.create(r.root, rid, "main")["path"])
        self.commit_in(path, "src/one.py", "a = 'one'\n", msg="one")
        r.write("src/main.py", "m = 1\n")
        r.commit("main moved")
        first = worktrees.deliver(r.root, rid, "main", integrate="rebase")
        self.assertEqual((first["state"], first["how"]), ("delivered", "rebase"), first)
        self.commit_in(path, "src/three.py", "c = 1\n", msg="two")
        r.write("src/two.py", "b = 1\n")
        r.commit("main moved again")
        again = worktrees.deliver(r.root, rid, "main")
        self.assertEqual((again["state"], again["how"]), ("delivered", "rebase"), again)
        info = run.info()
        self.assertEqual(info["integrate"], "rebase")
        self.assertEqual(info["rewrites"], first["rewrites"] + again["rewrites"], "every pair of the run's deliveries")
        self.assertEqual(info["delivery"]["gates"], again["gates"])
        self.assertEqual(r.git("rev-list", "--merges", "--count", "main").strip(), "0", "never a merge commit")

    def test_the_rewrite_map_leads_a_gone_commit_to_its_rebased_one(self):
        r = self.repo
        _, olds = self.three_commits()
        done = worktrees.deliver(r.root, "r1", "main", integrate="rebase")
        news = [g["commit"] for g in done["gates"]]
        r.git("reflog", "expire", "--expire=now", "--all")
        r.git("gc", "-q", "--prune=now")
        self.assertNotEqual(r.try_git("cat-file", "-e", f"{olds[1]}^{{commit}}").returncode, 0, "gone")
        self.assertEqual(worktrees.rewritten(r.root, olds[1]), news[1])
        self.assertEqual(worktrees.rewritten(r.root, olds[1][:10].upper()), news[1], "abbreviated, any case")
        self.assertEqual(worktrees.rewritten(r.root, "not-a-commit"), "")
        self.assertEqual(worktrees.rewritten(r.root, "0" * 40), "")

    def test_the_rewrite_map_reader(self):
        """Chains through later rewrites, skips lines it can't read, refuses an ambiguous abbreviation."""
        r = self.repo
        head = self.rev("HEAD")
        f = worktrees.rewrites_file(r.root)
        f.parent.mkdir(parents=True, exist_ok=True)
        a, b = "a" * 40, "ab" + "c" * 38
        f.write_text("\n".join([json.dumps({"old": a, "new": "b" * 40}), "{not json", json.dumps({"old": 1, "new": 2}),
                                json.dumps({"old": "b" * 40, "new": head}), json.dumps({"old": b, "new": head}), ""]))
        self.assertEqual(worktrees.rewrite_map(r.root), {a: "b" * 40, "b" * 40: head, b: head})
        self.assertEqual(worktrees.rewritten(r.root, a), head, "through b..., which is gone too")
        self.assertEqual(worktrees.rewritten(r.root, "aaaa"), head)
        self.assertEqual(worktrees.rewritten(r.root, "a"), "", "too short to be a commit name")
        f.write_text(json.dumps({"old": a, "new": b}) + "\n" + json.dumps({"old": b, "new": a}) + "\n")
        self.assertEqual(worktrees.rewritten(r.root, a), "", "a loop leads nowhere, and ends")
        self.assertEqual(worktrees.rewritten(r.root, "a"), "")

    def test_rewrite_pairs_pair_in_order_and_name_dropped_commits(self):
        """A commit whose change the target has already is dropped by the rebase: it pairs with none."""
        r = self.repo
        path = Path(worktrees.create(r.root, "r1", "main")["path"])
        one = self.commit_in(path, "src/one.py", "a = 'one'\n", msg="same")
        two = self.commit_in(path, "src/two.py", "b = 1\n", msg="same")  # the same message, told apart by order
        three = self.commit_in(path, "src/three.py", "c = 1\n", msg="three")
        r.git("cherry-pick", two)
        moved = self.rev("main")
        done = worktrees.deliver(r.root, "r1", "main", integrate="rebase")
        self.assertEqual(done["state"], "delivered", done)
        news = r.git("log", "--reverse", "--format=%H", f"{moved}..main").split()
        self.assertEqual(done["rewrites"], [{"old": one, "new": news[0]}, {"old": three, "new": news[1]}])
        self.assertEqual(done["dropped"], [two])

    def test_a_proposal_branch_lands_by_rebase(self):
        r = self.repo
        r.ok("tasks", "new", "Numbers", "--proposal", "invoicing", "--owns", "src/billing/")
        r.commit("a task")
        self.set_project(gate=f"git log -1 --format=%s >> {self.log}")
        run = runs.Run.create(r.root, time.time(), target="main")
        rid = run.info()["id"]
        path = Path(worktrees.create(r.root, rid, "main")["path"])
        worktrees.start_on_proposal(r.root, rid, "invoicing", "main")
        (path / "src" / "billing").mkdir(parents=True, exist_ok=True)
        (path / "src" / "billing" / "n.py").write_text("n = 1\n")
        frontmatter.update_fields(path / "docs/tasks/invoicing/01-numbers.md", status="built")
        subprocess.run(["git", "add", "-A"], cwd=path, check=True, env=clean_env())
        subprocess.run(["git", "commit", "-q", "-m", "Numbers\n\nTask: invoicing/01\nProposal: invoicing"], cwd=path,
                       check=True, env=clean_env())
        self.assertEqual(worktrees.deliver(r.root, rid, "main", integrate="rebase")["how"], "fast-forward",
                         "batches go to the proposal branch, by merge")
        ptip = self.rev(PB)
        r.write("src/main.py", "m = 1\n")
        r.commit("main moved")
        done = worktrees.land_proposal(r.root, rid, "invoicing", "main", integrate="rebase")
        self.assertEqual((done["state"], done["how"]), ("delivered", "rebase"), done)
        self.assertEqual(r.git("log", "-1", "--format=%s", "main").strip(), "Numbers")
        self.assertEqual(done["squashed"], ptip, "what landed holds the run's work")
        self.assertEqual(done["rewrites"][0]["old"], ptip)
        self.assertEqual(r.try_git("rev-parse", "-q", "--verify", PB).returncode, 1, "the proposal branch is deleted")
        self.assertTrue(worktrees.finish(r.root, rid, "main")["removed"])


class ProposalLandingTest(Base):
    """`delivery.unit: proposal` (docs/proposals/node-worktrees-and-delivery.md §3.2; docs/SPEC.md §6.9): a run's
    work goes to the proposal's branch, and the branch lands on the target once its last task is done, as one
    gated squash commit with every task's trailers and each task's committed tree pinned."""

    def setUp(self):
        super().setUp()
        r = self.repo
        r.ok("tasks", "new", "Numbers", "--proposal", "invoicing", "--owns", "src/billing/")
        r.ok("tasks", "new", "Pages", "--proposal", "invoicing", "--owns", "src/pages/")
        r.commit("two tasks")
        self.files = {"01": "docs/tasks/invoicing/01-numbers.md", "02": "docs/tasks/invoicing/02-pages.md"}

    def new_run(self) -> tuple[str, Path]:
        """A run with its record (run.json) and worktree, put on the proposal's branch."""
        run = runs.Run.create(self.repo.root, time.time(), target="main")
        rid = run.info()["id"]
        run.update(target="main")
        path = Path(worktrees.create(self.repo.root, rid, "main")["path"])
        worktrees.start_on_proposal(self.repo.root, rid, "invoicing", "main")
        return rid, path

    def build_task(self, where: Path, nn: str, rel: str, text: str, title: str, *trailers: str) -> str:
        """A task's work committed as `build commit` commits it: its file, its status built, its trailers."""
        (where / rel).parent.mkdir(parents=True, exist_ok=True)
        (where / rel).write_text(text)
        frontmatter.update_fields(where / self.files[nn], status="built", **{"built-tree": "0" * 40})
        message = f"{title}\n\nTask: invoicing/{nn}\nProposal: invoicing\n" + "".join(f"{t}\n" for t in trailers) + "Verified: gate\n"
        subprocess.run(["git", "add", "-A"], cwd=where, check=True, env=clean_env())
        subprocess.run(["git", "commit", "-q", "-F", "-"], cwd=where, input=message, text=True, check=True, env=clean_env())
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=where, check=True, capture_output=True, text=True,
                              env=clean_env()).stdout.strip()

    def both_built(self) -> tuple[str, Path, str, str]:
        rid, path = self.new_run()
        one = self.build_task(path, "01", "src/billing/numbers.py", "n = 1\n", "Numbers")
        two = self.build_task(path, "02", "src/pages/page.py", "p = 1\n", "Pages", "Approved-by: Wille Faler")
        done = worktrees.deliver(self.repo.root, rid, "main")
        self.assertEqual((done["state"], done["target"]), ("delivered", PB), "the run's work goes to the proposal branch")
        return rid, path, one, two

    def test_the_proposal_branch_is_made_from_the_target_and_the_run_delivers_there(self):
        r = self.repo
        main = self.rev("main")
        rid, path = self.new_run()
        self.assertEqual(self.rev(PB), main)
        self.build_task(path, "01", "src/billing/numbers.py", "n = 1\n", "Numbers")
        self.assertEqual(worktrees.deliver(r.root, rid, "main")["target"], PB)
        self.assertEqual(self.rev("main"), main, "nothing reaches the target before the proposal is done")
        self.assertEqual(self.rev(PB), self.rev(f"discipline/run/{rid}"))
        done = worktrees.finish(r.root, rid, "main")
        self.assertTrue(done["removed"], "the run's work is on the proposal branch: its worktree goes")

    def test_a_later_run_starts_on_the_proposal_branch_even_when_the_target_moved(self):
        r = self.repo
        rid, path = self.new_run()
        self.build_task(path, "01", "src/billing/numbers.py", "n = 1\n", "Numbers")
        worktrees.deliver(r.root, rid, "main")
        worktrees.finish(r.root, rid, "main")
        run2 = runs.Run.create(r.root, time.time() + 1, target="main")
        second = run2.info()["id"]
        run2.update(target="main")
        p2 = Path(worktrees.create(r.root, second, "main")["path"])
        self.assertEqual(worktrees.start_on_proposal(r.root, second, "invoicing", "main")["moved"], "fast-forward")
        self.assertEqual((p2 / "src/billing/numbers.py").read_text(), "n = 1\n", "it builds on task 01's work")
        worktrees.finish(r.root, second, "main")
        r.write("src/other.py", "o = 1\n")
        r.commit("main moved")
        run3 = runs.Run.create(r.root, time.time() + 2, target="main")
        third = run3.info()["id"]
        run3.update(target="main")
        p3 = Path(worktrees.create(r.root, third, "main")["path"])
        self.assertEqual(worktrees.start_on_proposal(r.root, third, "invoicing", "main")["moved"], "reset")
        self.assertEqual(self.rev(f"discipline/run/{third}"), self.rev(PB))
        self.assertTrue((p3 / "src/billing/numbers.py").is_file())

    def test_not_done_until_every_task_is_committed_and_nothing_changes(self):
        r = self.repo
        rid, path = self.new_run()
        self.build_task(path, "01", "src/billing/numbers.py", "n = 1\n", "Numbers")
        worktrees.deliver(r.root, rid, "main")
        main, tip = self.rev("main"), self.rev(PB)
        done = worktrees.land_proposal(r.root, rid, "invoicing", "main")
        self.assertEqual(done["state"], "pending")
        self.assertEqual(done["waiting"], ["invoicing/02 is ready"])
        self.assertEqual((self.rev("main"), self.rev(PB)), (main, tip))
        self.assertEqual(r.git("for-each-ref", "refs/discipline/tasks/").strip(), "", "nothing pinned")

    def test_two_tasks_land_as_one_squash_commit_with_both_trailers_and_pinned_trees(self):
        r = self.repo
        self.set_project(gate=f"git rev-parse --show-toplevel > {self.scratch / 'where'}")
        rid, path, one, two = self.both_built()
        main = self.rev("main")
        done = worktrees.land_proposal(r.root, rid, "invoicing", "main")
        self.assertEqual((done["state"], done["how"], done["verified"]), ("delivered", "squash", "gate"), done)
        squash = self.rev("main")
        self.assertEqual(done["commit"], squash)
        self.assertEqual(r.git("rev-parse", f"{squash}^").strip(), main, "one commit on the target, its parent the old tip")
        self.assertEqual(r.try_git("rev-parse", "-q", "--verify", f"{squash}^2").returncode, 1, "not a merge")
        self.assertEqual(r.git("log", "-1", "--format=%s", squash).strip(), "Invoicing", "titled with the proposal's title")
        trailers = r.git("log", "-1", "--format=%(trailers:only,unfold)", squash).strip().splitlines()
        self.assertEqual(trailers, ["Task: invoicing/01", "Task: invoicing/02", "Proposal: invoicing",
                                    "Approved-by: Wille Faler", "Verified: gate"])
        self.assertIn(".discipline/worktrees/", (self.scratch / "where").read_text(), "gated in a temporary worktree")
        # Each task's committed tree is pinned, and its task file's built-tree points at it.
        for nn, commit in (("01", one), ("02", two)):
            ref = f"refs/discipline/tasks/invoicing/{nn}"
            tree = r.git("rev-parse", f"{commit}^{{tree}}").strip()
            self.assertEqual(r.git("rev-parse", ref).strip(), tree)
            self.assertEqual(r.git("cat-file", "-t", ref).strip(), "tree")
            self.assertEqual(frontmatter.read((r.root / self.files[nn]).read_text())["built-tree"], tree)
        self.assertEqual(done["pinned"], {"invoicing/01": r.git("rev-parse", f"{one}^{{tree}}").strip(),
                                          "invoicing/02": r.git("rev-parse", f"{two}^{{tree}}").strip()})
        # Each task's own diff stays recoverable: 01's tree against main before it, 02's against 01's.
        self.assertEqual(r.git("diff", "--name-only", main, "refs/discipline/tasks/invoicing/01", "--", "src").split(),
                         ["src/billing/numbers.py"])
        self.assertEqual(r.git("diff", "--name-only", "refs/discipline/tasks/invoicing/01",
                               "refs/discipline/tasks/invoicing/02", "--", "src").split(), ["src/pages/page.py"])
        # The proposal branch is gone, the run's worktree goes at its end, and the work is in the checkout.
        self.assertTrue(done["branchDeleted"])
        self.assertEqual(r.try_git("rev-parse", "-q", "--verify", PB).returncode, 1)
        self.assertTrue(worktrees.finish(r.root, rid, "main")["removed"])
        self.assertEqual((r.root / "src/pages/page.py").read_text(), "p = 1\n")
        self.assertEqual(runs.Run.open(r.root, rid).info()["delivery"]["how"], "squash")
        self.assertEqual(self.worktree_count(), 1, "the temporary worktree is removed")

    def test_a_proposal_branch_checked_out_in_a_worktree_is_kept_and_says_where(self):
        r = self.repo
        rid, _, _, _ = self.both_built()
        elsewhere = self.scratch / "elsewhere"
        r.git("worktree", "add", "-q", str(elsewhere), PB)
        tip = self.rev(PB)
        done = worktrees.land_proposal(r.root, rid, "invoicing", "main")
        self.assertEqual((done["state"], done["how"]), ("delivered", "squash"), done)
        self.assertFalse(done["branchDeleted"])
        self.assertIn(f"{PB} is checked out in", done["branchKept"])
        self.assertIn("elsewhere", done["branchKept"])
        self.assertEqual(self.rev(PB), tip, "the branch is untouched")

    def test_a_proposal_branch_that_moved_past_the_landed_tip_is_kept(self):
        """`_drop_branch` deletes the branch only at the tip that landed (a compare-and-swap, never forced)."""
        r = self.repo
        rid, path, one, two = self.both_built()
        worktrees.finish(r.root, rid, "main")
        done = worktrees._drop_branch(r.root, PB, one, "main", remote=False)
        self.assertEqual(done, {"branchDeleted": False, "branchKept": f"{PB} moved during the delivery"})
        self.assertEqual(self.rev(PB), two)

    def test_a_failing_gate_on_the_squash_leaves_the_target_and_the_branch_untouched(self):
        r = self.repo
        self.set_project(gate="echo the squashed tree fails; exit 1")
        rid, _, _, _ = self.both_built()
        main, tip = self.rev("main"), self.rev(PB)
        done = worktrees.land_proposal(r.root, rid, "invoicing", "main")
        self.assertEqual(done["state"], "stopped")
        self.assertIn("the squashed tree fails", done["tail"])
        self.assertIn("the target is untouched", done["reason"])
        self.assertEqual((self.rev("main"), self.rev(PB)), (main, tip))
        self.assertEqual(self.worktree_count(), 2, "the temporary worktree is removed; the run's stays")
        self.assertFalse(worktrees.finish(r.root, rid, "main")["reason"], "its work is safe on the proposal branch")

    def test_a_target_moved_before_the_landing_gets_the_squash_on_top(self):
        r = self.repo
        rid, _, _, _ = self.both_built()
        r.write("src/other.py", "o = 1\n")
        r.commit("main moved")
        moved = self.rev("main")
        done = worktrees.land_proposal(r.root, rid, "invoicing", "main")
        self.assertEqual((done["state"], done["how"]), ("delivered", "squash"), done)
        self.assertEqual(r.git("rev-parse", "main^").strip(), moved)
        self.assertEqual(r.git("show", "main:src/other.py"), "o = 1\n")
        self.assertEqual(r.git("show", "main:src/billing/numbers.py"), "n = 1\n")

    def test_a_target_that_moves_during_the_gate_waits_and_is_never_forced(self):
        r = self.repo
        self.set_project(gate=f"git -C {r.root} commit -q --allow-empty -m 'someone else'")
        rid, _, _, _ = self.both_built()
        tip = self.rev(PB)
        done = worktrees.land_proposal(r.root, rid, "invoicing", "main")
        self.assertEqual(done["state"], "waiting", done)
        self.assertEqual(r.git("log", "-1", "--format=%s", "main").strip(), "someone else", "the target keeps their commit")
        self.assertEqual(self.rev(PB), tip, "the proposal branch is kept for the next try")

    def test_a_conflicting_squash_stops_and_leaves_the_target(self):
        r = self.repo
        rid, _, _, _ = self.both_built()
        r.write("src/billing/numbers.py", "n = 2  # theirs\n")
        r.commit("theirs")
        main = self.rev("main")
        done = worktrees.land_proposal(r.root, rid, "invoicing", "main")
        self.assertEqual((done["state"], done["conflicts"]), ("stopped", ["src/billing/numbers.py"]), done)
        self.assertEqual(self.rev("main"), main)

    def test_integrate_merge_delivers_the_branch_as_a_run_s(self):
        r = self.repo
        rid, _, _, two = self.both_built()
        done = worktrees.land_proposal(r.root, rid, "invoicing", "main", integrate="merge")
        self.assertEqual((done["state"], done["how"]), ("delivered", "fast-forward"), done)
        self.assertEqual(self.rev("main"), self.rev(f"discipline/run/{rid}"))
        self.assertTrue(r.git("merge-base", "--is-ancestor", two, "main") == "")
        self.assertEqual(r.try_git("rev-parse", "-q", "--verify", PB).returncode, 1)
        # A mode that isn't one is refused. (Rebase was refused here until task 03 built it:
        # docs/assumptions/node-worktrees-and-delivery.md#a9 "task 03 lifts it".)
        with self.assertRaises(worktrees.WorktreeError):
            worktrees.land_proposal(r.root, rid, "invoicing", "main", integrate="cherry-pick")

    def pushed_proposal(self) -> str:
        """Both tasks built, with a remote that has main and the proposal's branch."""
        r = self.repo
        remote = self.scratch / "remote.git"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remote)], check=True, env=clean_env())
        r.git("remote", "add", "origin", str(remote))
        r.git("push", "-q", "-u", "origin", "main")
        rid, _, _, _ = self.both_built()
        r.git("push", "-q", "origin", PB)
        return rid

    def test_the_remote_branch_is_kept_when_a_person_pushes(self):
        r = self.repo
        rid = self.pushed_proposal()
        done = worktrees.land_proposal(r.root, rid, "invoicing", "main", remote=False)
        self.assertEqual((done["state"], done["branchDeleted"]), ("delivered", True))
        self.assertNotIn("remoteDeleted", done)
        self.assertIn(PB, r.git("ls-remote", "--heads", "origin"))

    def test_the_remote_branch_is_deleted_when_agents_push(self):
        r = self.repo
        rid = self.pushed_proposal()
        done = worktrees.land_proposal(r.root, rid, "invoicing", "main", remote=True)
        self.assertEqual((done["state"], done["branchDeleted"], done["remoteDeleted"]), ("delivered", True, True), done)
        self.assertNotIn(PB, r.git("ls-remote", "--heads", "origin"))
        self.assertIn("refs/heads/main", r.git("ls-remote", "--heads", "origin"), "nothing else goes")

    def test_proposal_names_that_lead_elsewhere_are_refused(self):
        for bad in ("", "../x", "a b", "-x"):
            with self.assertRaises(worktrees.WorktreeError, msg=bad):
                worktrees.proposal_branch(bad)

    def test_the_squash_message_reads_back_as_trailers(self):
        state = {"title": "Invoicing", "approvedBy": ["A Person"], "fixes": ["abc123"],
                 "tasks": [{"id": "invoicing/01", "title": "Numbers"}, {"id": "invoicing/02", "title": "Pages"}]}
        text = worktrees.squash_message(state, "invoicing", "gate (cached)")
        self.assertEqual(text.splitlines()[0], "Invoicing")
        out = subprocess.run(["git", "interpret-trailers", "--parse"], input=text, capture_output=True, text=True,
                             check=True, env=clean_env()).stdout.splitlines()
        self.assertEqual(out, ["Task: invoicing/01", "Task: invoicing/02", "Proposal: invoicing", "Fixes: abc123",
                               "Approved-by: A Person", "Verified: gate (cached)"])


class NodeWorktreeTest(Base):
    """node-worktrees-and-delivery §3.5: read-only nodes in detached worktrees of their own."""

    def test_a_read_only_node_s_worktree_has_the_run_s_files_as_they_are_and_its_edit_never_reaches_the_run(self):
        r = self.repo
        self.set_project(worktreeSetup="touch .setup-ran && echo made > setup-made.txt")
        run = Path(worktrees.create(r.root, "r1")["path"])
        (run / "setup-made.txt").unlink()                             # the run's own setup made it too
        (run / "src/a.py").write_text("changed = 1\n")              # uncommitted in the run's worktree
        (run / "src/new.py").write_text("new = 1\n")                # a new file
        tracked = next(p for p in r.git("ls-files", "src").split() if p != "src/a.py")
        (run / tracked).unlink()                                      # a deleted one
        (run / ".claude/review").mkdir(parents=True, exist_ok=True)
        (run / ".claude/review/run.json").write_text('{"tree": "x"}')  # the plan, ignored
        before = worktrees.tree_of(run)
        head = self.rev("discipline/run/r1")
        pinned = worktrees.pin_nodes(run, "r1", ["review:billing", "verify:billing"])
        self.assertEqual((pinned["tree"], pinned["failed"]), (before, {}))
        path = Path(pinned["nodes"]["review:billing"])
        self.assertEqual(path, worktrees.node_worktree(r.root, "r1", "review:billing"))
        self.assertTrue(path.is_relative_to(r.root / ".discipline" / "worktrees"))
        self.assertEqual(((path / "src/a.py").read_text(), (path / "src/new.py").read_text()), ("changed = 1\n", "new = 1\n"))
        self.assertFalse((path / tracked).exists())
        self.assertTrue((path / "setup-made.txt").is_file(), "worktreeSetup runs in a node's worktree")
        self.assertEqual((path / ".claude/review/run.json").read_text(), '{"tree": "x"}')
        detached = subprocess.run(["git", "symbolic-ref", "-q", "HEAD"], cwd=path, capture_output=True, env=clean_env())
        self.assertEqual(detached.returncode, 1, "detached: no branch is checked out there")
        self.assertIn("src/a.py", worktrees.uncommitted(path), "git diff there shows the run's uncommitted change")
        self.assertEqual(r.git("status", "--porcelain"), "", "the person's checkout doesn't see them")
        # A reader edits; the check names the file, removes the worktree, and the run's worktree and branch are untouched.
        # What the setup made is not the node's: its tree is the one after the setup.
        self.assertNotEqual(pinned["trees"]["review:billing"], before)
        (path / "src/a.py").write_text("a reader's edit\n")
        checked = worktrees.unpin_nodes(r.root, "r1", pinned["trees"])
        self.assertEqual(checked["changed"], {"review:billing": ["src/a.py"]})
        self.assertEqual((run / "src/a.py").read_text(), "changed = 1\n")
        self.assertEqual(self.rev("discipline/run/r1"), head)
        self.assertFalse(path.exists())
        self.assertFalse((r.root / ".discipline/worktrees" / worktrees.NODES / "r1").exists())
        self.assertEqual(self.worktree_count(), 2, "the primary and the run's")

    def test_a_failing_setup_leaves_that_node_without_a_worktree(self):
        r = self.repo
        run = Path(worktrees.create(r.root, "r1")["path"])
        (run / ".claude/review").mkdir(parents=True, exist_ok=True)
        project = r.read_config("project")
        project["worktreeSetup"] = "echo broken && false"
        write_config(run, "project", project)  # the settings as the run's worktree has them
        got = worktrees.pin_nodes(run, "r1", ["review:core"])
        self.assertEqual(got["nodes"], {})
        self.assertIn("broken", got["failed"]["review:core"])
        self.assertFalse(worktrees.node_worktree(r.root, "r1", "review:core").exists())
        self.assertFalse(worktrees.node_worktree(r.root, "r1", "review:core").parent.exists(),
                         "no node got a worktree, so no unpin follows: the run's empty folder goes with them")

    def test_a_run_s_removal_removes_what_its_nodes_left(self):
        r = self.repo
        run = Path(worktrees.create(r.root, "r1")["path"])
        left = Path(worktrees.pin_nodes(run, "r1", ["review:core"])["nodes"]["review:core"])  # a crash before the check
        done = worktrees.finish(r.root, "r1", "main")
        self.assertTrue(done["removed"], done)
        self.assertFalse(left.exists())
        self.assertEqual(self.worktree_count(), 1)

    def test_node_keys_are_one_ref_component_and_never_shared(self):
        self.assertEqual(worktrees.node_key("fix"), "fix")
        keys = {worktrees.node_key(n) for n in ("build:a/01", "build:a-01", "build-a-01", "review:x#2", "..", "a.lock", "")}
        self.assertEqual(len(keys), 7)
        for k in keys:
            ok = subprocess.run(["git", "check-ref-format", f"refs/discipline/checkpoints/r1/{k}"], env=clean_env())
            self.assertEqual(ok.returncode, 0, k)


class CheckpointTest(Base):
    """node-worktrees-and-delivery §3.5: a writing node's tree kept when it ends other than ok, and pruned."""

    def test_a_checkpoint_is_a_tree_under_its_ref_and_a_repair_restores_it(self):
        r = self.repo
        run = Path(worktrees.create(r.root, "r1")["path"])
        head = self.rev("discipline/run/r1")
        (run / "src/half.py").write_text("half = 1\n")
        (run / "src/a.py").write_text("edited = 1\n")
        row = worktrees.checkpoint(run, "r1", "build:invoicing/01", "ended by its idle limit")
        self.assertEqual(row["ref"], worktrees.checkpoint_ref("r1", "build:invoicing/01"))
        self.assertTrue(row["ref"].startswith("refs/discipline/checkpoints/r1/"))
        self.assertEqual(r.git("cat-file", "-t", row["ref"]).strip(), "tree", "never a commit")
        self.assertEqual(self.rev("discipline/run/r1"), head, "no branch moves")
        self.assertEqual(sorted(worktrees.uncommitted(run)), ["src/a.py", "src/half.py"], "the worktree's index is left alone")
        # The worktree reset (as a resume resets a node's directory), then the checkpoint restored.
        subprocess.run(["git", "checkout", "-q", "--", "."], cwd=run, check=True, env=clean_env())
        (run / "src/half.py").unlink()
        (run / "src/stray.py").write_text("stray = 1\n")
        self.assertEqual(worktrees.restore_checkpoint(r.root, "r1", "build:invoicing/01", run), row["tree"])
        self.assertEqual(((run / "src/half.py").read_text(), (run / "src/a.py").read_text()), ("half = 1\n", "edited = 1\n"))
        self.assertFalse((run / "src/stray.py").exists(), "what it didn't have is removed")
        self.assertEqual(worktrees.restore_checkpoint(r.root, "r1", "no-such-node", run), "")
        # Never into a person's checkout.
        self.assertEqual(worktrees.restore_checkpoint(r.root, "r1", "build:invoicing/01", r.root), "")
        self.assertFalse((r.root / "src/half.py").exists())
        self.assertEqual([(c["node"], c["reason"]) for c in worktrees.checkpoints(r.root)],
                         [("build:invoicing/01", "ended by its idle limit")])

    def test_a_node_s_snapshot_and_a_checkpoint_treat_a_worktree_the_same(self):
        # `run.snapshot` and `run.restore` are `tree_of` and `reset_files` behind their own guard and errors, so a
        # resume's reset of a node's directory and a checkpoint's restore can't drift apart.
        r = self.repo
        run = Path(worktrees.create(r.root, "r1")["path"])
        (run / "src/half.py").write_text("half = 1\n")
        (run / "ignored.log").write_text("kept\n")
        (run / ".gitignore").write_text("*.log\n")
        shot = run_mod.snapshot(run)
        self.assertEqual(shot, worktrees.tree_of(run))
        self.assertEqual(shot, worktrees.checkpoint(run, "r1", "build:x")["tree"])
        (run / "src/half.py").write_text("changed\n")
        (run / "src/stray.py").write_text("stray = 1\n")
        run_mod.restore(run, shot, run)
        self.assertEqual((run / "src/half.py").read_text(), "half = 1\n")
        self.assertFalse((run / "src/stray.py").exists(), "what the snapshot didn't have is removed")
        self.assertEqual((run / "ignored.log").read_text(), "kept\n", "ignored files aside")
        self.assertEqual(run_mod.snapshot(run), shot)
        # Outside the run's worktree nothing is reset; a git failure is the run's error, not the worktrees'.
        (r.root / "src/mine.py").write_text("mine = 1\n")
        run_mod.restore(r.root, shot, run)
        self.assertTrue((r.root / "src/mine.py").exists(), "a person's checkout is never reset")
        with self.assertRaises(run_mod.RunFailed):
            run_mod.restore(run, "0" * 40, run)
        with self.assertRaises(worktrees.WorktreeError):
            worktrees.reset_files(run, "0" * 40)
        self.assertEqual(run_mod.snapshot(self.scratch), "", "outside a git worktree")

    def test_pruning_removes_the_checkpoints_older_than_14_days_only(self):
        r = self.repo
        run = Path(worktrees.create(r.root, "r1")["path"])
        now = time.time()
        old = worktrees.checkpoint(run, "r1", "build:old", now=now - 15 * 86400)
        new = worktrees.checkpoint(run, "r1", "fix", now=now - 13 * 86400)
        unknown = worktrees.checkpoint(run, "r1", "slice:x", now=now - 30 * 86400)
        (worktrees.state_dir(r.root) / "checkpoints" / "r1" / f"{worktrees.node_key('slice:x')}.json").unlink()
        self.assertEqual(worktrees.prune_checkpoints(r.root, now=now), [old["ref"]])
        refs = r.git("for-each-ref", "--format=%(refname)", "refs/discipline/checkpoints").split()
        self.assertEqual(sorted(refs), sorted([new["ref"], unknown["ref"]]), "a newer one, and one of unknown age, stay")
        self.assertEqual(worktrees.prune_checkpoints(r.root, now=now + 2 * 86400), [new["ref"]])
        self.assertEqual(worktrees.prune_checkpoints(r.root, now=now + 2 * 86400), [])

    def test_build_cleanup_and_a_run_s_removal_prune_old_checkpoints(self):
        r = self.repo
        run = Path(worktrees.create(r.root, "r1")["path"])
        old = worktrees.checkpoint(run, "r1", "build:old", now=time.time() - 20 * 86400)
        kept = worktrees.checkpoint(run, "r1", "build:new")
        out = r.ok("build", "cleanup")
        self.assertIn(f"pruned 1 checkpoints older than 14 days: {old['ref']}", out)
        worktrees.checkpoint(run, "r1", "build:old", now=time.time() - 20 * 86400)
        done = worktrees.finish(r.root, "r1", "main")
        self.assertEqual(done["prunedCheckpoints"], [old["ref"]])
        self.assertEqual(r.git("for-each-ref", "--format=%(refname)", "refs/discipline/checkpoints").split(), [kept["ref"]])


class ProcessTest(unittest.TestCase):
    def test_process_start_tells_a_live_process_from_a_gone_one(self):
        me = worktrees.this_process()
        self.assertTrue(me["start"])
        self.assertTrue(worktrees.alive(me))
        self.assertEqual(worktrees.process_start(os.getpid()), me["start"], "the same reading every time")
        for pid in (0, -1, True, "1", None, 2 ** 22 + 12345):
            self.assertEqual(worktrees.process_start(pid), "", pid)
        for holder in (None, {}, {"pid": os.getpid()}, {"pid": os.getpid(), "start": ""}, [os.getpid()]):
            self.assertFalse(worktrees.alive(holder), holder)

    def test_current_run_comes_from_the_environment(self):
        old = os.environ.pop(worktrees.RUN_ENV, None)
        try:
            self.assertEqual(worktrees.current_run(), "")
            os.environ[worktrees.RUN_ENV] = " r1 "
            self.assertEqual(worktrees.current_run(), "r1")
        finally:
            os.environ.pop(worktrees.RUN_ENV, None)
            if old is not None:
                os.environ[worktrees.RUN_ENV] = old


if __name__ == "__main__":
    unittest.main()
