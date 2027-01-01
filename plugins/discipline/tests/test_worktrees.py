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
from discipline import runs, worktrees  # noqa: E402
from test_tasks import TaskRepo  # noqa: E402
from test_team import clean_env  # noqa: E402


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
