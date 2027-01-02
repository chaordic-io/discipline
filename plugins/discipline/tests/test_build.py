"""The build loop's bookkeeping (`discipline build`): preparing a builder in place or in a worktree,
bringing a worktree's work back as a patch, committing with trailers only through the gate, cleaning
up; and `discipline assumptions add --json`. Real git repositories, through the `discipline` command."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

PLUGIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_tasks import TaskRepo  # noqa: E402
from test_proposals import FILLED as PROPOSAL_TEXT  # noqa: E402
from test_team import DISCIPLINE, NEW, Repo, clean_env, L  # noqa: E402
from discipline import paths, proposals  # noqa: E402


class BuildTest(unittest.TestCase):
    def setUp(self):
        self.repo = TaskRepo()
        r = self.repo
        r.ok("tasks", "new", "Numbers", "--proposal", "invoicing", "--owns", "src/billing/", "tests/billing/")
        r.ok("tasks", "new", "Pages", "--proposal", "invoicing", "--owns", "src/pages/", "tests/pages/")
        r.commit("tasks")

    def tearDown(self):
        self.repo.close()

    def json(self, *args: str) -> dict:
        return json.loads(self.repo.ok(*args))

    def task_file(self, where: Path) -> dict:
        return json.loads((where / f"{L.build}/task.json").read_text())

    def test_plan_gives_the_brief_and_the_settings(self):
        plan = self.json("build", "plan")
        self.assertEqual([t["id"] for t in plan["selected"]], ["invoicing/01"])  # concurrency 1 by default
        self.assertIn("## Brief", plan["selected"][0]["brief"])
        # build.batch defaults to one task, today's behaviour (docs/proposals/gate-speed.md §3.4, §Q-a 1)
        self.assertEqual(plan["settings"]["build"], {"concurrency": 1, "maxTasks": 8, "batch": {"tasks": 1}})
        self.assertEqual(plan["batch"], {"limits": {"tasks": 1, "lines": None}, "open": [], "lines": 0, "close": ""})
        self.assertEqual(plan["settings"]["commits"]["by"], "user")
        # who pushes: the user when absent, never the default branch (gate-speed.md §3.6)
        self.assertEqual((plan["settings"]["commits"]["push"], plan["settings"]["commits"]["pushDefault"]), ("user", False))
        self.assertEqual(plan["settings"]["gate"], "true")
        self.assertEqual(plan["settings"]["affectedGate"], "")  # none set: the builder gets the prose
        self.assertIn("ok", plan["quota"])
        self.assertEqual(len(self.json("build", "plan", "--max", "2")["selected"]), 2)

    def test_plan_gives_review_pending_tasks_with_their_recorded_units_paths_and_brief(self):
        """docs/proposals/gate-speed.md §3.7: the build loop reviews and commits them before anything new."""
        r = self.repo
        self.assertEqual(self.json("build", "plan")["reviewPending"], [])
        r.ok("tasks", "start", "invoicing/01")
        r.write("src/billing/numbers.py", "seq = 1\n")
        r.ok("tasks", "built", "invoicing/01", "--no-tests", "fixture code; these tests are about the plan")
        pending = self.json("build", "plan")["reviewPending"]
        self.assertEqual([p["id"] for p in pending], ["invoicing/01"])
        p = pending[0]
        self.assertEqual((p["units"], p["owns"], p["file"], p["proposal"], p["title"]),
                         (["billing"], ["src/billing/", "tests/billing/"], "docs/tasks/invoicing/01-numbers.md",
                          "docs/proposals/invoicing.md", "Numbers"))
        self.assertTrue(p["pairs"])
        self.assertIn("## Brief", p["brief"])
        self.assertEqual(p["reviewing"], [])

    def test_a_review_pending_task_on_units_a_live_review_run_holds_is_tagged_until_the_run_marks(self):
        """Regression (review-loop#1): the build loop started a second review over units a live run held."""
        r = self.repo
        r.ok("tasks", "start", "invoicing/01")
        r.write("src/billing/numbers.py", "seq = 1\n")
        r.ok("tasks", "built", "invoicing/01", "--no-tests", "fixture code; these tests are about the plan")
        r.ok("review", "plan", "--unit", "billing")
        self.assertEqual(self.json("build", "plan")["reviewPending"][0]["reviewing"], ["billing"])
        r.ok("review", "mark")
        self.assertEqual(self.json("build", "plan")["reviewPending"][0]["reviewing"], [])

    def test_plan_leaves_out_another_live_runs_claimed_tasks(self):
        """docs/proposals/dag-runner.md §3.6: claims in git's common directory, from another live run (this
        test's process stands in for it), keep `build plan` off its tasks, its owned paths and the units it
        reviews; the run's own claims don't, and nothing changes without claims."""
        from discipline import worktrees  # noqa: PLC0415
        r = self.repo
        before = self.json("build", "plan", "--max", "2")
        self.assertEqual([t["id"] for t in before["selected"]], ["invoicing/01", "invoicing/02"])
        self.assertEqual(worktrees.claim_task(r.root, "other", "invoicing/01", ["src/billing/"]), [])
        plan = self.json("build", "plan", "--max", "2")
        self.assertEqual([t["id"] for t in plan["selected"]], ["invoicing/02"])
        self.assertEqual(plan["waiting"], [{"id": "invoicing/01", "title": "Numbers", "reason": "run other is building it"}])
        own = json.loads(subprocess.run([DISCIPLINE, "build", "plan", "--max", "2"], cwd=r.root, capture_output=True,
                                        text=True, env={**clean_env(), "DISCIPLINE_RUN": "other"}).stdout)
        self.assertEqual([t["id"] for t in own["selected"]], ["invoicing/01", "invoicing/02"], "the run's own claims")
        worktrees.release(r.root, "other")
        worktrees.claim(r.root, "other", [("path", "src/pages/index.py")])  # a path lock alone
        plan = self.json("build", "plan", "--max", "2")
        self.assertEqual(plan["waiting"], [{"id": "invoicing/02", "title": "Pages",
                                            "reason": "its paths overlap those of run other"}])
        worktrees.release(r.root, "other")
        worktrees.claim_units(r.root, "other", ["billing"])
        plan = self.json("build", "plan", "--max", "2")
        self.assertEqual(plan["waiting"], [{"id": "invoicing/01", "title": "Numbers",
                                            "reason": "run other is reviewing billing"}])
        r.ok("tasks", "start", "invoicing/01")
        r.write("src/billing/numbers.py", "seq = 1\n")
        r.ok("tasks", "built", "invoicing/01", "--no-tests", "fixture code; these tests are about the plan")
        self.assertEqual(self.json("build", "plan")["reviewPending"][0]["reviewing"], ["billing"],
                         "a unit another run reviews is held as a live review run's is")
        worktrees.release(r.root, "other")
        self.assertEqual(self.json("build", "plan")["reviewPending"][0]["reviewing"], [])

    def shipping(self, *tasks_: tuple[str, list[str], list[str]]) -> None:
        """A second accepted proposal, shipping, with tasks (title, owns, depends-on)."""
        from test_tasks import PROPOSAL  # noqa: PLC0415
        r = self.repo
        r.write("docs/proposals/shipping.md", PROPOSAL.format(status="accepted").replace("Invoicing", "Shipping"))
        for title, owns, deps in tasks_:
            r.ok("tasks", "new", title, "--proposal", "shipping", "--owns", *owns,
                 *(["--depends-on", *deps] if deps else []))
        r.commit("shipping")

    def test_plan_with_proposals_plans_only_their_tasks(self):
        """docs/proposals/dag-runner.md §3.1 (task dag-runner/13): `build plan --proposal P` picks and lists only P's
        tasks; another proposal's ready task is never picked, though there is room for it; without --proposal
        nothing changes."""
        self.shipping(("Rates", ["src/shipping/"], []))
        everything = self.json("build", "plan", "--max", "3")
        self.assertEqual([t["id"] for t in everything["selected"]], ["invoicing/01", "invoicing/02", "shipping/01"])
        self.assertEqual(everything["proposals"], [])
        plan = self.json("build", "plan", "--max", "3", "--proposal", "shipping")
        self.assertEqual([t["id"] for t in plan["selected"]], ["shipping/01"])
        self.assertEqual((plan["waiting"], plan["proposals"]), ([], ["shipping"]))
        plan = self.json("build", "plan", "--max", "3", "--proposal", "invoicing")
        self.assertEqual([t["id"] for t in plan["selected"]], ["invoicing/01", "invoicing/02"])
        # Several, by name or path, once each; queued tasks are only theirs.
        both = self.json("build", "plan", "--proposal", "docs/proposals/shipping.md", "invoicing.md", "--proposal", "shipping")
        self.assertEqual(both["proposals"], ["shipping", "invoicing"])
        self.assertEqual([t["id"] for t in both["selected"]], ["invoicing/01"])
        self.assertEqual([w["id"] for w in both["waiting"]], ["invoicing/02", "shipping/01"])
        only = self.json("build", "plan", "--proposal", "invoicing")
        self.assertEqual([w["id"] for w in only["waiting"]], ["invoicing/02"], "shipping/01 isn't listed as waiting")

    def test_plan_with_proposals_keeps_other_proposals_claims_and_dependencies(self):
        """Another proposal's building task still claims its paths, and a task depending on another proposal's
        ready task waits for it, saying it is outside the plan's proposals; another proposal's built task
        pending review is not the scoped plan's to review."""
        r = self.repo
        self.shipping(("Rates", ["src/shipping/"], ["invoicing/01"]), ("Labels", ["src/pages/labels/"], []))
        plan = self.json("build", "plan", "--max", "3", "--proposal", "shipping")
        self.assertEqual(plan["selected"][0]["id"], "shipping/02")
        self.assertEqual(plan["waiting"], [{"id": "shipping/01", "title": "Rates",
                                            "reason": "depends on invoicing/01 (ready, outside the plan's proposals)"}])
        r.ok("tasks", "start", "invoicing/02")  # owns src/pages/, a folder of shipping/02's path
        plan = self.json("build", "plan", "--max", "3", "--proposal", "shipping")
        self.assertEqual(plan["selected"], [])
        self.assertEqual([(w["id"], w["reason"]) for w in plan["waiting"]][1],
                         ("shipping/02", "its paths overlap those of invoicing/02"))
        r.write("src/pages/index.py", "page = 1\n")
        r.ok("tasks", "built", "invoicing/02", "--no-tests", "fixture code; these tests are about the plan")
        self.assertEqual([t["id"] for t in self.json("build", "plan")["reviewPending"]], ["invoicing/02"])
        self.assertEqual(self.json("build", "plan", "--proposal", "shipping")["reviewPending"], [])
        self.assertEqual([t["id"] for t in self.json("build", "plan", "--proposal", "invoicing")["reviewPending"]],
                         ["invoicing/02"])

    def test_plan_refuses_a_proposal_that_doesn_t_exist(self):
        for name in ("nope", "TEMPLATE", ""):
            with self.subTest(name=name):
                p = self.repo.run("build", "plan", "--proposal", name)
                self.assertEqual(p.returncode, 2, p.stdout)
                self.assertIn("--proposal", p.stderr)
                self.assertEqual(p.stdout, "")

    def set_affected_gate(self, command) -> None:
        r = self.repo
        project = r.read_config("project")
        project["affectedGate"] = command
        r.write_config("project", project)
        r.commit("an affected gate")

    def test_plan_carries_the_affected_gate_for_the_builders_prompt(self):
        self.set_affected_gate("`go test {files}`")
        self.assertEqual(self.json("build", "plan")["settings"]["affectedGate"], "go test {files}")
        self.set_affected_gate(["not", "a", "command"])  # `discipline check` reports it; the loop treats it as none
        self.assertEqual(self.json("build", "plan")["settings"]["affectedGate"], "")

    def test_a_builder_in_place_runs_the_affected_gate_over_its_own_task(self):
        r = self.repo
        self.set_affected_gate(f"printf '%s\\n' {{files}} > {L.build}/args")
        r.write("src/pages/early.py", "x = 1\n")  # in the tree before the task started: not its change
        r.ok("build", "prepare", "invoicing/01")
        r.write("src/billing/numbers.py", "seq = 1\n")
        out = self.json("gate", "--affected", "--json")
        self.assertEqual((out["scope"], out["files"]), ("affected", ["src/billing/numbers.py"]))
        self.assertEqual((r.root / f"{L.build}/args").read_text(), "src/billing/numbers.py\n")
        gates = [json.loads(line) for line in (r.root / f"{L.review}/runs.jsonl").read_text().splitlines()]
        self.assertEqual([(g["scope"], g["tasks"]) for g in gates if g.get("kind") == "gate"], [("affected", ["invoicing/01"])])

    def test_in_place_the_builder_works_in_the_repository_and_integrate_clears_its_guard(self):
        r = self.repo
        prep = self.json("build", "prepare", "invoicing/01")
        self.assertFalse(prep["worktree"])
        self.assertEqual(self.task_file(r.root)["owns"], ["src/billing/", "tests/billing/"])
        self.assertEqual(r.meta("docs/tasks/invoicing/01-numbers.md")["status"], "building")
        r.write("src/billing/numbers.py", "seq = 1\n")
        r.write("tests/billing/test_numbers.py", "def test(): pass\n")
        self.json("build", "integrate", "invoicing/01")
        self.assertFalse((r.root / f"{L.build}/task.json").exists())
        r.ok("tasks", "built", "invoicing/01", "--strict")

    def test_parallel_builders_work_in_worktrees_and_come_back_one_at_a_time(self):
        r = self.repo
        a = Path(self.json("build", "prepare", "invoicing/01", "--worktree")["path"])
        b = Path(self.json("build", "prepare", "invoicing/02", "--worktree")["path"])
        self.assertEqual(self.task_file(a)["id"], "invoicing/01")
        (a / "src/billing").mkdir(parents=True, exist_ok=True)
        (a / "src/billing/numbers.py").write_text("seq = 1\n")
        (a / "tests/billing").mkdir(parents=True)
        (a / "tests/billing/test_numbers.py").write_text("def test(): pass\n")
        (b / "src/pages").mkdir(parents=True, exist_ok=True)
        (b / "src/pages/home.py").write_text("home = 1\n")
        (b / "tests/pages").mkdir(parents=True)
        (b / "tests/pages/test_home.py").write_text("def test(): pass\n")
        self.assertFalse((r.root / "src/billing/numbers.py").exists())  # nothing in the repository yet
        out = self.json("build", "integrate", "invoicing/01")
        self.assertEqual(sorted(out["applied"]), ["src/billing/numbers.py", "tests/billing/test_numbers.py"])
        self.assertFalse(a.exists())
        r.ok("tasks", "built", "invoicing/01", "--strict")
        self.json("build", "integrate", "invoicing/02")
        r.ok("tasks", "built", "invoicing/02", "--strict")  # sees only its own change, not invoicing/01's
        self.assertEqual(r.meta("docs/tasks/invoicing/02-pages.md")["units"], ["core"])
        self.assertTrue((r.root / "src/billing/numbers.py").exists() and (r.root / "src/pages/home.py").exists())

    def test_parallel_builds_need_the_code_committed(self):
        r = self.repo
        r.write("src/billing/wip.py", "x = 1\n")
        out = r.run("build", "prepare", "invoicing/01", "--worktree")
        self.assertEqual(out.returncode, 2)
        self.assertIn("commit the code first (uncommitted: src/billing/wip.py)", out.stderr)
        self.assertEqual(r.meta("docs/tasks/invoicing/01-numbers.md")["status"], "ready")  # not started
        r.write("docs/SPEC.md", "records may be uncommitted\n")
        (r.root / "src/billing/wip.py").unlink()
        self.json("build", "prepare", "invoicing/01", "--worktree")

    def test_a_patch_that_no_longer_applies_keeps_the_worktree(self):
        r = self.repo
        a = Path(self.json("build", "prepare", "invoicing/01", "--worktree")["path"])
        (a / "src/billing/invoice.py").write_text("total = 1\n")
        r.write("src/billing/invoice.py", "total = 2\n")  # changed in the repository meanwhile
        out = r.run("build", "integrate", "invoicing/01")
        self.assertEqual(out.returncode, 2)
        self.assertIn("don't apply", out.stderr)
        self.assertTrue(a.exists())
        self.assertIn("removed 1 worktrees: invoicing/01", r.ok("build", "cleanup"))
        self.assertFalse(a.exists())

    def test_a_retried_integrate_applies_only_the_tasks_own_changes(self):
        # A failed integrate must keep the task's base where its worktree started: moving it first made the
        # retry's patch delete what other tasks integrated meanwhile.
        r = self.repo
        r.write("src/pages/home.py", "home = 0\n")
        r.commit("home")
        a = Path(self.json("build", "prepare", "invoicing/01", "--worktree")["path"])
        b = Path(self.json("build", "prepare", "invoicing/02", "--worktree")["path"])
        (a / "src/billing").mkdir(parents=True, exist_ok=True)
        (a / "src/billing/numbers.py").write_text("seq = 1\n")
        self.json("build", "integrate", "invoicing/01")
        (b / "src/pages/home.py").write_text("home = 1\n")
        r.write("src/pages/home.py", "home = 2\n")  # conflicts with invoicing/02's change
        out = r.run("build", "integrate", "invoicing/02")
        self.assertEqual(out.returncode, 2)
        self.assertIn("don't apply", out.stderr)
        r.write("src/pages/home.py", "home = 0\n")  # the conflict resolved in the repository
        out = self.json("build", "integrate", "invoicing/02")
        self.assertEqual(out["applied"], ["src/pages/home.py"])
        self.assertEqual((r.root / "src/pages/home.py").read_text(), "home = 1\n")
        self.assertEqual((r.root / "src/billing/numbers.py").read_text(), "seq = 1\n")  # invoicing/01's work stays

    def test_commit_runs_the_gate_and_adds_trailers(self):
        r = self.repo
        r.git("config", "user.name", "Builder Test")
        self.json("build", "prepare", "invoicing/01")
        r.write("src/billing/numbers.py", "seq = 1\n")
        r.write("tests/billing/test_numbers.py", "def test(): pass\n")
        self.json("build", "integrate", "invoicing/01")
        self.assertIn("only built tasks are committed", r.run("build", "commit", "invoicing/01").stderr)
        r.ok("tasks", "built", "invoicing/01")
        project = r.read_config("project")
        project["gate"] = "exit 1"
        r.write_config("project", project)
        self.assertIn("nothing committed: the gate", r.run("build", "commit", "invoicing/01").stderr)
        project["gate"] = "true"
        r.write_config("project", project)
        r.write("notes/inbox.md", "a person's notes\n")  # another tool's untracked file: not the task's
        r.write("docs/templates/weekly.md", "x\n")
        out = r.ok("build", "commit", "invoicing/01")
        self.assertIn("left out, new files outside the tasks' paths and the records: docs/templates/weekly.md, notes/inbox.md", out)
        self.assertEqual(r.git("ls-files", "notes", "docs/templates").strip(), "")
        self.assertIn("tests/billing/test_numbers.py", r.git("show", "--name-only", "--format=", "HEAD"))
        log = r.git("log", "-1", "--format=%s%n%(trailers:key=Task,valueonly)%(trailers:key=Proposal,valueonly)")
        self.assertEqual(log.split(), ["Numbers", "invoicing/01", "invoicing"])
        self.assertEqual(sorted(r.git("status", "--porcelain").split()), ["??", "??", "docs/templates/", "notes/"])

    def test_commit_logs_its_gate_run_with_the_batch_and_that_line_alone_is_nothing_to_commit(self):
        """docs/proposals/gate-speed.md §3.1: the commit's gate run is logged with the tasks it commits (the
        batch), and committed with them; the gate's own line is not work to commit. The commit's gate
        would be the last verification's pass reused (§3.2, the gate cache): `--no-cache` makes it run."""
        r = self.repo
        for tid, path in (("invoicing/01", "billing/numbers"), ("invoicing/02", "pages/home")):
            self.json("build", "prepare", tid)
            r.write(f"src/{path}.py", "x = 1\n")
            r.write(f"tests/{path.split('/')[0]}/test_{path.split('/')[1]}.py", "def test(): pass\n")
            self.json("build", "integrate", tid)
            r.ok("tasks", "built", tid)
        r.ok("build", "commit", "invoicing/01", "invoicing/02", "--no-cache")
        gates = [g for g in self.runs() if g.get("kind") == "gate"]
        self.assertEqual([(g["step"], g["tasks"]) for g in gates],
                         [("verify", ["invoicing/01"]), ("verify", ["invoicing/02"]),
                          ("commit", ["invoicing/01", "invoicing/02"])])
        self.assertTrue(all(g["passed"] and g["scope"] == "full" and g["tree"] for g in gates))
        self.assertIn(f"{L.review}/runs.jsonl", r.git("show", "--name-only", "--format=", "HEAD"))
        out = r.run("build", "commit", "invoicing/01", "invoicing/02", "--no-cache")
        self.assertEqual(out.returncode, 2)
        self.assertIn("nothing to commit", out.stderr)
        self.assertEqual(len([g for g in self.runs() if g.get("kind") == "gate"]), 4)

    def test_commit_keeps_a_runs_log_its_own_gate_started(self):
        # Regression: the runs log may not exist until the commit's gate logs its run; that line goes in.
        # (`--no-cache`: otherwise the verification's pass is reused and the commit's gate doesn't run,
        # docs/proposals/gate-speed.md §3.2.)
        r = self.repo
        self.json("build", "prepare", "invoicing/01")
        r.write("src/billing/numbers.py", "seq = 1\n")
        r.write("tests/billing/test_numbers.py", "def test(): pass\n")
        self.json("build", "integrate", "invoicing/01")
        r.ok("tasks", "built", "invoicing/01")
        (r.root / f"{L.review}/runs.jsonl").unlink()
        r.ok("build", "commit", "invoicing/01", "--no-cache")
        self.assertIn(f"{L.review}/runs.jsonl", r.git("show", "--name-only", "--format=", "HEAD").split())
        committed = [json.loads(line) for line in r.git("show", f"HEAD:{L.review}/runs.jsonl").splitlines()]
        self.assertEqual([g["step"] for g in committed if g.get("kind") == "gate"], ["commit"])

    def test_commit_leaves_out_files_its_own_gate_wrote(self):
        # Regression: what the commit's gate generates (snapshots, codegen, reports), even under the task's
        # paths or the records, is not part of the tree it judged, so it stays out of the commit.
        r = self.repo
        self.json("build", "prepare", "invoicing/01")
        r.write("src/billing/numbers.py", "seq = 1\n")
        r.write("tests/billing/test_numbers.py", "def test(): pass\n")
        self.json("build", "integrate", "invoicing/01")
        r.ok("tasks", "built", "invoicing/01")
        project = r.read_config("project")
        project["gate"] = ("mkdir -p src/billing/__snapshots__ && echo x > src/billing/__snapshots__/x.snap"
                           f" && echo r > {L.review}/gate-report.txt")
        r.write_config("project", project)
        r.ok("build", "commit", "invoicing/01")
        files = r.git("show", "--name-only", "--format=", "HEAD").split()
        self.assertIn("src/billing/numbers.py", files)
        self.assertIn(f"{L.review}/runs.jsonl", files)
        self.assertNotIn("src/billing/__snapshots__/x.snap", files)
        self.assertNotIn(f"{L.review}/gate-report.txt", files)
        self.assertTrue((r.root / "src/billing/__snapshots__/x.snap").exists())


    def test_commit_holds_the_new_docs_its_verification_saw_and_not_later_ones(self):
        # A task may write any file under docs/ (tasks.BUILD_RECORDS): a guide it added and verified goes
        # into its commit; one that appears after `tasks built` is someone else's and stays out.
        r = self.repo
        r.git("config", "user.name", "Builder Test")
        r.write("docs/guides/old.md", "a person's draft, there before the task started\n")
        self.json("build", "prepare", "invoicing/01")
        r.write("src/billing/numbers.py", "seq = 1\n")
        r.write("tests/billing/test_numbers.py", "def test(): pass\n")
        r.write("docs/guides/invoicing.md", "how numbering works\n")
        self.json("build", "integrate", "invoicing/01")
        r.ok("tasks", "built", "invoicing/01", "--strict")
        self.assertTrue(r.meta("docs/tasks/invoicing/01-numbers.md")["built-tree"])
        r.write("docs/guides/later.md", "written after the verification\n")
        out = r.ok("build", "commit", "invoicing/01")
        self.assertIn("left out, new files outside the tasks' paths and the records: docs/guides/later.md, docs/guides/old.md", out)
        self.assertEqual(r.git("ls-files", "docs/guides").split(), ["docs/guides/invoicing.md"])

    def test_commit_refuses_when_new_code_it_would_leave_out_could_pass_the_gate(self):
        # The gate runs on the working tree: a new module outside the tasks' paths would be there for it
        # and missing from the commit, so the committed tree could fail the gate that passed.
        r = self.repo
        r.git("config", "user.name", "Builder Test")
        self.build_numbers()
        r.write("src/shared/helper.py", "def help(): pass\n")
        r.write("notes/inbox.md", "a person's notes\n")
        head = r.git("rev-parse", "HEAD")
        err = r.run("build", "commit", "invoicing/01").stderr
        self.assertIn("nothing committed: new code outside the tasks' paths would be left out", err)
        self.assertIn("src/shared/helper.py", err)
        self.assertNotIn("notes/inbox.md", err)
        self.assertEqual(r.git("rev-parse", "HEAD"), head)
        self.assertEqual(r.git("diff", "--cached", "--name-only").strip(), "")  # nothing staged either
        (r.root / "src/shared/helper.py").unlink()
        self.assertIn("left out, new files outside the tasks' paths and the records: notes/inbox.md",
                      r.ok("build", "commit", "invoicing/01"))

    def test_the_changelog_names_every_record_the_commit_keeps(self):
        from discipline import tasks  # noqa: PLC0415
        text = (PLUGIN.parents[1] / "CHANGELOG.md").read_text(encoding="utf-8")
        entry = text[text.index("`discipline build commit` no longer commits"):]
        entry = entry[:entry.index("\n- ")]
        # The review records are named in both layouts since docs/proposals/agents-md-and-discipline-home.md
        # §3.1 (`paths.prefixes`); this 0.x entry names the pre-0.9 folder, which held them all.
        old = paths.LOCATIONS["review"].old + "/"
        for record in tasks.COMMIT_RECORDS:
            self.assertIn(f"`{old if record in tasks.REVIEW_RECORDS else record}`", entry)

    def in_worktree(self, where: Path, *args: str) -> subprocess.CompletedProcess:
        env = clean_env()
        return subprocess.run([DISCIPLINE, *args], cwd=where, capture_output=True, text=True, env=env)

    def build_numbers(self) -> None:
        r = self.repo
        self.json("build", "prepare", "invoicing/01")
        r.write("src/billing/numbers.py", "seq = 1\n")
        r.write("tests/billing/test_numbers.py", "def test(): pass\n")
        self.json("build", "integrate", "invoicing/01")
        r.ok("tasks", "built", "invoicing/01")

    def test_a_repair_after_integrate_is_confined_to_the_task_again(self):
        r = self.repo
        self.assertIn("not building", r.run("build", "prepare", "invoicing/01", "--resume").stderr)
        self.json("build", "prepare", "invoicing/01")
        self.json("build", "integrate", "invoicing/01")
        self.assertFalse((r.root / f"{L.build}/task.json").exists())
        out = self.json("build", "prepare", "invoicing/01", "--resume")
        self.assertEqual((out["path"], out["worktree"]), (str(r.root), False))
        self.assertEqual(self.task_file(r.root)["owns"], ["src/billing/", "tests/billing/"])
        self.assertEqual(r.meta("docs/tasks/invoicing/01-numbers.md")["status"], "building")  # not started again
        self.json("build", "integrate", "invoicing/01")  # in place: only clears the task file again
        self.assertFalse((r.root / f"{L.build}/task.json").exists())

    def test_nothing_is_committed_while_another_task_building_here_has_changes_in_the_tree(self):
        r = self.repo
        self.build_numbers()
        r.ok("tasks", "start", "invoicing/02")  # building in place: its changes are in this tree, unverified
        r.write("src/pages/home.py", "home = 1\n")
        out = r.run("build", "commit", "invoicing/01")
        self.assertEqual(out.returncode, 2)
        self.assertIn("invoicing/02 is building in this tree", out.stderr)
        self.assertEqual(r.git("log", "-1", "--format=%s").strip(), "tasks")  # no commit made

    def test_a_built_task_whose_build_is_not_committed_goes_in_under_its_own_trailer(self):
        # Regression (build loop, 2026-12-30): tasks reviewed by a run that couldn't commit were committed
        # by the next run under a third task's `Task:` trailer only, since their changes were in the tree.
        r = self.repo
        self.build_numbers()
        self.json("build", "prepare", "invoicing/02")
        r.write("src/pages/home.py", "home = 1\n")
        r.write("tests/pages/test_home.py", "def test(): pass\n")
        self.json("build", "integrate", "invoicing/02")
        r.ok("tasks", "built", "invoicing/02")
        # --reviewed holds the task that comes along to the same rule: not reviewed, nothing committed.
        r.review_all("billing")
        out = r.run("build", "commit", "invoicing/01", "--reviewed")
        self.assertEqual(out.returncode, 2)
        self.assertIn("not reviewed since they were built: invoicing/02", out.stderr)
        self.assertEqual(r.git("log", "-1", "--format=%s").strip(), "tasks")  # no commit made
        r.review_all("core")
        out = r.ok("build", "commit", "invoicing/01", "--reviewed")
        trailers = r.git("log", "-1", "--format=%(trailers:key=Task,valueonly)").split()
        self.assertEqual(sorted(trailers), ["invoicing/01", "invoicing/02"])
        # The output names every task the commit holds, and says which came along unnamed.
        sha = r.git("rev-parse", "--short", "HEAD").strip()
        self.assertIn(f"committed {sha}: invoicing/01, invoicing/02 (invoicing/02 came along: its built work "
                      "was in the tree)", out)

    def test_a_task_building_in_its_worktree_does_not_hold_back_a_commit(self):
        r = self.repo
        self.json("build", "prepare", "invoicing/02", "--worktree")
        self.build_numbers()
        r.ok("build", "commit", "invoicing/01")
        self.assertEqual(r.git("log", "-1", "--format=%(trailers:key=Task,valueonly)").strip(), "invoicing/01")

    def test_reviewed_refuses_tasks_whose_units_await_review(self):
        r = self.repo
        self.build_numbers()
        out = r.run("build", "commit", "invoicing/01", "--reviewed")
        self.assertEqual(out.returncode, 2)
        self.assertIn("not reviewed since they were built: invoicing/01 (billing:", out.stderr)
        # 0.7.1: pairs reviewed at their current content before the task was marked built now count as
        # reviewed (README "Done means reviewed"), so the refusal no longer names a requeue for that case.
        self.assertIn("(run the review loop over their units first)", out.stderr)
        self.assertNotIn("requeue", out.stderr)
        r.review_all("billing")
        r.ok("build", "commit", "invoicing/01", "--reviewed")

    def verified(self) -> str:
        return self.repo.git("log", "-1", "--format=%(trailers:key=Verified,valueonly)").strip()

    def test_the_commit_says_what_ran_on_the_committed_tree(self):
        """docs/proposals/gate-speed.md §3.8: `Verified:` after the trailers: `gate` when the commit's gate
        ran, `gate (cached)` when it reused the verification's pass on the same code, `review` only with
        --reviewed (the review checked)."""
        r = self.repo
        self.build_numbers()
        r.ok("build", "commit", "invoicing/01", "--no-cache")
        self.assertEqual(self.verified(), "gate")
        body = r.git("log", "-1", "--format=%B").rstrip("\n").splitlines()
        self.assertEqual(body[-3:], ["Task: invoicing/01", "Proposal: invoicing", "Verified: gate"])
        self.json("build", "prepare", "invoicing/02")
        r.write("src/pages/home.py", "home = 1\n")
        r.write("tests/pages/test_home.py", "def test(): pass\n")
        self.json("build", "integrate", "invoicing/02")
        r.ok("tasks", "built", "invoicing/02")
        r.review_all("core")
        r.ok("build", "commit", "invoicing/02", "--reviewed")
        self.assertEqual(self.verified(), "gate (cached), review")

    def test_the_verified_value_per_combination_reads_back_as_written(self):
        build = build_module()
        from discipline import trace  # noqa: PLC0415
        for gate in (False, True):
            for cached in (False, True):
                for reviewed in (False, True):
                    for smoke in (False, True):
                        for affected in (False, True):
                            value = build.verified_value(gate, cached, reviewed, smoke, affected)
                            want = [n for n, on in (("gate (cached)" if cached else "gate", gate), ("review", reviewed),
                                                    ("smoke", smoke), ("affected", affected)) if on]
                            self.assertEqual(value, ", ".join(want) or "none")
                            self.assertEqual(trace.verified_value(value), value)  # what trace and retro read
                            parsed = trace.parse_verified(value)
                            self.assertEqual(parsed["none"], not want)
                            self.assertEqual(parsed["cached"], gate and cached)
        self.assertEqual(build.verified_value(reason="docs only, a typo"), "none (docs only, a typo)")
        # One line, and parentheses that would end the reason early made brackets: it reads back whole.
        odd = build.verified_value(reason="  no (real)\n change ")
        self.assertEqual(odd, "none (no [real] change)")
        self.assertEqual(trace.parse_verified(odd)["reason"], "no [real] change")
        self.assertEqual(build.verified_value(gate=True, reason="ignored: something ran"), "gate")
        self.assertEqual(build.message([], "Fix", "none (typo)").splitlines()[-1], "Verified: none (typo)")
        self.assertNotIn("Verified", build.message([], "Fix"))

    def fix_task(self, changed: bool = True) -> str:
        """invoicing/01 committed; then its guess answered (changed from what was built, or the guess kept
        in the settled line when `changed` is off), and the answer's task (`from:`) built: its id."""
        r = self.repo
        self.build_numbers()
        r.ok("build", "commit", "invoicing/01")
        r.ok("assumptions", "add", "Gaps in numbers?", "--proposal", "invoicing", "--task", "invoicing/01",
             "--option", "Allow", "--option", "No gaps")
        text = (r.root / "docs/assumptions/invoicing.md").read_text()
        r.write("docs/assumptions/invoicing.md", text.replace("- [ ] **A1.", "- [x] **A1.").replace(
            "  - [x] Allow", "  - [ ] Allow").replace("  - [ ] No gaps", "  - [x] No gaps"))
        dec = r.ok("decisions", "new", "No gaps", "--kind", "product", "--by", "people", "--people", "Ann").strip()
        r.ok("assumptions", "settle", "invoicing#a1", "--decision", dec.splitlines()[-1], "--people", "Ann",
             "--owns", "src/billing/gaps/", "tests/billing/")
        settled = (r.root / "docs/assumptions/invoicing.md").read_text()
        self.assertIn("(changed from what was built)", settled)
        if not changed:  # a checklist whose settled line keeps the guess: its task builds, it fixes nothing
            r.write("docs/assumptions/invoicing.md", settled.replace(" (changed from what was built)", ""))
        tid = next(t["id"] for t in self.json("tasks", "list", "--json") if t["id"] not in ("invoicing/01", "invoicing/02"))
        self.json("build", "prepare", tid)
        r.write("src/billing/gaps/check.py", "gaps = False\n")
        r.write("tests/billing/test_gaps.py", "def test(): pass\n")
        self.json("build", "integrate", tid)
        r.ok("tasks", "built", tid)
        return tid

    def fixes(self) -> str:
        return self.repo.git("log", "-1", "--format=%(trailers:key=Fixes,valueonly,separator=%x2C)").strip()

    def test_a_fix_task_is_committed_with_what_it_fixes(self):
        """docs/proposals/harness-independence.md §3.12: the task building an answer that changed what was
        built fixes the task that built the guess: `Fixes: invoicing/01`, before `Verified:`. A task
        that is no fix (invoicing/01 itself) gets none."""
        r = self.repo
        tid = self.fix_task()
        self.assertEqual(r.git("log", "-1", "--format=%(trailers:key=Fixes)").strip(), "")  # invoicing/01's commit
        r.ok("build", "commit", tid)
        self.assertEqual(self.fixes(), "invoicing/01")
        body = r.git("log", "-1", "--format=%B").rstrip("\n").splitlines()
        self.assertEqual(body[-4:], [f"Task: {tid}", "Proposal: invoicing", "Fixes: invoicing/01", "Verified: gate (cached)"])

    def test_an_answer_that_kept_the_guess_fixes_nothing(self):
        r = self.repo
        tid = self.fix_task(changed=False)
        r.ok("build", "commit", tid)
        self.assertEqual(self.fixes(), "")

    def fix_of(self, tid: str) -> list:
        """`trace.fix_of` of a task, read in the temporary repository (its own process, so the module's
        paths are the repository's): [is a fix, what it fixes]."""
        code = ("import json, sys; from discipline import tasks, trace; "
                "print(json.dumps(trace.fix_of(tasks.find(sys.argv[1]))))")
        out = subprocess.run([sys.executable, "-c", code, tid], cwd=self.repo.root, capture_output=True, text=True,
                             env={**clean_env(), "PYTHONPATH": str(PLUGIN / "src")}, check=True)
        return json.loads(out.stdout)

    def test_an_answer_that_changed_a_guess_no_task_built_is_a_fix_naming_nothing(self):
        """SPEC §6.1 (assumption a14): a task building an answer that changed what was built is a fix task,
        and its commit has no `Fixes:` line when the checklist names no task that built the guess."""
        r = self.repo
        self.build_numbers()
        r.ok("build", "commit", "invoicing/01")
        r.ok("assumptions", "add", "Gaps in numbers?", "--proposal", "invoicing", "--option", "Allow", "--option", "No gaps")
        text = (r.root / "docs/assumptions/invoicing.md").read_text()
        r.write("docs/assumptions/invoicing.md", text.replace("- [ ] **A1.", "- [x] **A1.").replace(
            "  - [x] Allow", "  - [ ] Allow").replace("  - [ ] No gaps", "  - [x] No gaps"))
        dec = r.ok("decisions", "new", "No gaps", "--kind", "product", "--by", "people", "--people", "Ann").strip()
        r.ok("assumptions", "settle", "invoicing#a1", "--decision", dec.splitlines()[-1], "--people", "Ann",
             "--owns", "src/billing/gaps/", "tests/billing/")
        self.assertIn("(changed from what was built)", (r.root / "docs/assumptions/invoicing.md").read_text())
        tid = next(t["id"] for t in self.json("tasks", "list", "--json") if t["id"] not in ("invoicing/01", "invoicing/02"))
        self.json("build", "prepare", tid)
        r.write("src/billing/gaps/check.py", "gaps = False\n")
        r.write("tests/billing/test_gaps.py", "def test(): pass\n")
        self.json("build", "integrate", tid)
        r.ok("tasks", "built", tid)
        self.assertEqual(self.fix_of(tid), [True, []])
        r.ok("build", "commit", tid)
        self.assertEqual(self.fixes(), "")

    def test_fix_of_a_guess_built_by_the_fix_task_itself_or_an_unreadable_checklist(self):
        """`trace.fix_of`'s other edges: the guess's task is the fix task itself (a fix naming nothing), and a
        `from:` whose checklist can't be read (no fix: nothing says what was built)."""
        from discipline import tasks, trace  # noqa: PLC0415
        changed = "A1. Gaps? Settled: No gaps (changed from what was built) (task invoicing/05)"
        t = tasks.Task("invoicing/05", Path("t.md"), source="docs/assumptions/invoicing.md#a1")
        views = {"invoicing": [{"ref": "invoicing#a1", "state": "settled", "settled": changed, "task": "invoicing/05"}]}
        self.assertEqual(trace.fix_of(t, views), (True, []))
        other = tasks.Task("invoicing/06", Path("t.md"), source="docs/assumptions/invoicing.md#a1")
        self.assertEqual(trace.fix_of(other, views), (True, ["invoicing/05"]))
        for error in (OSError("unreadable"), UnicodeDecodeError("utf-8", b"\xff", 0, 1, "bad byte")):
            with mock.patch.object(trace, "assumption_view", side_effect=error):
                views = {}
                self.assertEqual(trace.fix_of(t, views), (False, []))
                self.assertEqual(views, {"invoicing": []})

    def test_a_task_naming_what_it_fixes_carries_it(self):
        """`fixes:` in a task's front matter (`tasks new --fixes`), written only when given, goes into its
        commit's `Fixes:` trailer as `trace` reads it (case and spaces don't matter)."""
        r = self.repo
        self.build_numbers()
        r.ok("build", "commit", "invoicing/01")
        sha = r.git("rev-parse", "--short=9", "HEAD").strip()
        out = r.ok("tasks", "new", "Numbers again", "--proposal", "invoicing", "--owns", "src/billing/", "tests/billing/",
                   "--fixes", sha.upper(), "Invoicing/1").strip()
        self.assertIn(f"fixes: [{sha.upper()}, Invoicing/1]", (r.root / out).read_text())
        self.assertNotIn("fixes:", (r.root / "docs/tasks/invoicing/02-pages.md").read_text())
        self.json("build", "prepare", "invoicing/03")
        r.write("src/billing/numbers.py", "seq = 2\n")
        r.write("tests/billing/test_numbers.py", "def test(): assert True\n")
        self.json("build", "integrate", "invoicing/03")
        r.ok("tasks", "built", "invoicing/03")
        r.ok("build", "commit", "invoicing/03")
        self.assertEqual(self.fixes(), f"{sha.lower()}, invoicing/01")

    def test_stamp_reports_what_the_records_show_ran_on_the_tree_running_nothing(self):
        """`discipline build stamp` for a person's own commit: nothing recorded is `none` (with --none, the
        reason); a full gate pass on this code is `gate`; every changed unit reviewed adds `review`; a
        change to the code after the pass loses it. It runs nothing: the gate here would fail."""
        r = self.repo
        r.write("src/billing/numbers.py", "seq = 1\n")
        self.assertEqual(r.ok("build", "stamp").strip(), "Verified: none")
        out = r.run("build", "stamp", "--none", "a comment only")
        self.assertEqual((out.returncode, out.stdout.strip()), (0, "Verified: none (a comment only)"))
        self.assertIn("note: the full gate has not passed on this code", out.stderr)
        self.assertIn("not every lens of billing is reviewed", out.stderr)
        r.ok("gate")
        self.assertEqual(r.ok("build", "stamp").strip(), "Verified: gate")
        r.review_all("billing")
        self.assertEqual(r.ok("build", "stamp").strip(), "Verified: gate, review")
        noted = r.run("build", "stamp", "--none", "nothing ran")
        self.assertEqual(noted.stdout.strip(), "Verified: gate, review")  # the records win
        self.assertIn("names them rather than the reason", noted.stderr)
        project = r.read_config("project")
        project["gate"] = "exit 1"  # stamp never runs it: the line stays what the records show
        r.write_config("project", project)
        self.assertEqual(r.ok("build", "stamp").strip(), "Verified: review")  # a different gate passed nothing
        project["gate"] = "true"
        r.write_config("project", project)
        self.assertEqual(r.ok("build", "stamp").strip(), "Verified: gate, review")
        r.write("src/billing/numbers.py", "seq = 2\n")
        self.assertEqual(r.ok("build", "stamp").strip(), "Verified: none")
        self.assertEqual(len([g for g in self.runs() if g.get("kind") == "gate"]), 1)  # only `discipline gate` ran

    def test_stamp_says_affected_only_for_an_affected_pass_on_this_code(self):
        """`discipline build stamp` reads `affected` from the gate cache: a pass of `discipline gate
        --affected` on this code (whatever command the files made), not a full pass, and lost once the code
        changes or the cache is one git tracks (other machines' passes; review finding records#2)."""
        r = self.repo
        self.set_affected_gate("true {files}")
        r.ok("build", "prepare", "invoicing/01")
        r.write("src/billing/numbers.py", "seq = 1\n")
        self.assertEqual(self.json("gate", "--affected", "--json")["scope"], "affected")
        self.assertEqual(r.ok("build", "stamp").strip(), "Verified: affected")
        r.ok("gate")
        self.assertEqual(r.ok("build", "stamp").strip(), "Verified: gate, affected")
        r.write("src/billing/numbers.py", "seq = 2\n")
        self.assertEqual(r.ok("build", "stamp").strip(), "Verified: none")
        r.ok("gate")  # a full pass alone is not the affected checks
        self.assertEqual(r.ok("build", "stamp").strip(), "Verified: gate")
        self.assertEqual(self.json("gate", "--affected", "--json")["scope"], "affected")
        self.assertEqual(r.ok("build", "stamp").strip(), "Verified: gate, affected")
        # The cache's place (docs/proposals/dag-runner.md §3.6): in git's common directory, outside the tree;
        # only the old file under .claude/review/ can be one git tracks (other machines' passes), and it is
        # read only while the new file is missing, never when git tracks it.
        new, old = r.root / ".git/discipline/gate.jsonl", r.root / f"{L.review}/gate.jsonl"
        old.write_text(new.read_text())
        new.unlink()
        self.assertEqual(r.ok("build", "stamp").strip(), "Verified: gate, affected", "the old file, read while the new is missing")
        r.git("add", "-f", f"{L.review}/gate.jsonl")
        self.assertEqual(r.ok("build", "stamp").strip(), "Verified: none", "a tracked old file is not read")

    def set_smoke(self, value, commit: bool = True) -> None:
        r = self.repo
        project = r.read_config("project")
        project["smoke"] = value
        r.write_config("project", project)
        if commit:
            r.commit("a smoke command")

    def test_the_commit_runs_the_smoke_command_after_the_gate_and_names_it(self):
        """gate-speed.md §3.8, build step 12: `build commit` runs `smoke` after the gate, every time (its pass
        is never reused: the product is started and checked again), timed with scope `smoke` and the
        batch; `Verified:` names it. Unset, the line is what it was."""
        r = self.repo
        self.set_smoke(f"mkdir -p {L.build} && echo ran >> {L.build}/smoke-ran")
        self.json("build", "prepare", "invoicing/01")
        r.write("src/billing/numbers.py", "seq = 1\n")
        r.write("tests/billing/test_numbers.py", "def test(): pass\n")
        self.json("build", "integrate", "invoicing/01")
        r.ok("tasks", "built", "invoicing/01", "--strict")
        r.ok("build", "commit", "invoicing/01")
        self.assertEqual(self.verified(), "gate (cached), smoke")
        self.assertEqual((r.root / f"{L.build}/smoke-ran").read_text(), "ran\nran\n")  # tasks built, then the commit
        smoke = [(g["step"], g["tasks"], g["passed"]) for g in self.runs() if g.get("scope") == "smoke"]
        self.assertEqual(smoke, [("verify", ["invoicing/01"], True), ("commit", ["invoicing/01"], True)])
        self.assertNotIn(f"{L.build}/smoke-ran", r.git("show", "--name-only", "--format=", "HEAD").split())
        self.assertEqual(self.json("build", "plan")["settings"]["smoke"], f"mkdir -p {L.build} && echo ran >> {L.build}/smoke-ran")
        self.set_smoke("")
        self.assertEqual(self.json("build", "plan")["settings"]["smoke"], "")
        self.json("build", "prepare", "invoicing/02")
        r.write("src/pages/home.py", "home = 1\n")
        r.write("tests/pages/test_home.py", "def test(): pass\n")
        self.json("build", "integrate", "invoicing/02")
        r.ok("tasks", "built", "invoicing/02", "--strict")
        r.ok("build", "commit", "invoicing/02")
        self.assertEqual(self.verified(), "gate (cached)")

    def test_a_failing_smoke_command_commits_nothing(self):
        """A failure fails like the gate: nothing committed, the tail of its output, and the first line the
        build loop's batch repair starts on (`SMOKE_FAILS`)."""
        r = self.repo
        self.build_numbers()  # verified without --strict: no smoke ran yet
        head = r.git("rev-parse", "HEAD").strip()
        self.set_smoke({"command": "echo 'GET /health: 503'; exit 1", "timeout": 30}, commit=False)
        out = r.run("build", "commit", "invoicing/01")
        self.assertEqual(out.returncode, 2)
        self.assertTrue(out.stderr.startswith(build_module().SMOKE_FAILS), out.stderr)
        self.assertIn("the smoke command (`echo 'GET /health: 503'; exit 1`) fails:\nGET /health: 503", out.stderr)
        self.assertEqual(r.git("rev-parse", "HEAD").strip(), head)
        self.assertIn("src/billing/numbers.py", r.git("status", "--porcelain"))
        self.set_smoke({"command": "sleep 30", "timeout": 1}, commit=False)
        out = r.run("build", "commit", "invoicing/01")
        self.assertIn("nothing committed: the smoke command (`sleep 30`) didn't finish within 1 s", out.stderr)

    def test_stamp_names_smoke_when_it_passed_on_this_code(self):
        """`discipline build stamp` reads a smoke pass from the gate cache: the project's command, on this code."""
        r = self.repo
        self.set_smoke("true")
        self.build_numbers()
        r.ok("gate")
        self.assertEqual(r.ok("build", "stamp").strip(), "Verified: gate")  # `tasks built` without --strict: no smoke
        r.ok("tasks", "set", "invoicing/01", "ready")
        r.ok("tasks", "start", "invoicing/01")
        r.ok("tasks", "built", "invoicing/01", "--strict")
        self.assertEqual(r.ok("build", "stamp").strip(), "Verified: gate, smoke")
        self.set_smoke("true && true")  # another command passed nothing
        self.assertEqual(r.ok("build", "stamp").strip(), "Verified: gate")

    def test_a_worktree_has_the_uncommitted_records_and_its_patch_applies_on_them(self):
        r = self.repo
        r.write("docs/SPEC.md", "# Spec\n\n## Numbers\nOne sequence.\n")  # uncommitted, as after the answers step
        a = Path(self.json("build", "prepare", "invoicing/01", "--worktree")["path"])
        self.assertEqual((a / "docs/SPEC.md").read_text(), "# Spec\n\n## Numbers\nOne sequence.\n")
        (a / "docs/SPEC.md").write_text("# Spec\n\n## Numbers\nOne sequence, no gaps.\n")
        (a / "src/billing/numbers.py").write_text("seq = 1\n")
        (a / "tests/billing").mkdir(parents=True)
        (a / "tests/billing/test_numbers.py").write_text("def test(): pass\n")
        out = self.json("build", "integrate", "invoicing/01")
        self.assertEqual(sorted(out["applied"]), ["docs/SPEC.md", "src/billing/numbers.py", "tests/billing/test_numbers.py"])
        self.assertEqual((r.root / "docs/SPEC.md").read_text(), "# Spec\n\n## Numbers\nOne sequence, no gaps.\n")
        r.ok("tasks", "built", "invoicing/01", "--strict")

    def test_a_decision_made_in_a_worktree_comes_back_with_the_index_rebuilt(self):
        r = self.repo
        a = Path(self.json("build", "prepare", "invoicing/01", "--worktree")["path"])
        made = self.in_worktree(a, "decisions", "new", "Numbers from one sequence", "--kind", "technical", "--by", "agent")
        self.assertEqual(made.returncode, 0, made.stderr)
        decision = made.stdout.strip()
        out = self.json("build", "integrate", "invoicing/01")
        self.assertIn(decision, out["applied"])
        self.assertNotIn("docs/DECISIONS.md", out["applied"])  # rebuilt, not patched
        self.assertTrue((r.root / decision).is_file())
        self.assertIn(Path(decision).name, (r.root / "docs/DECISIONS.md").read_text())
        check = json.loads(r.run("check", "--json").stdout)
        self.assertFalse([p for p in check["problems"] if "DECISIONS" in p or "decision" in p.lower()], check["problems"])

    def test_a_write_into_the_repository_during_a_parallel_build_stops_the_integration(self):
        r = self.repo
        a = Path(self.json("build", "prepare", "invoicing/01", "--worktree")["path"])
        (a / "src/billing/numbers.py").write_text("seq = 1\n")
        r.write("docs/notes.md", "records may change meanwhile\n")
        ledger = r.root / f"{L.review}/ledger.jsonl"
        r.write(f"{L.review}/ledger.jsonl", (ledger.read_text() if ledger.exists() else "")
                + json.dumps({"unit": "billing", "lens": "tests", "hash": "x", "at": 1}) + "\n")
        out = r.run("build", "integrate", "invoicing/01")
        self.assertEqual(out.returncode, 2)
        self.assertIn("changed outside the records", out.stderr)
        self.assertIn(f"{L.review}/ledger.jsonl", out.stderr)
        self.assertNotIn("docs/notes.md", out.stderr)
        self.assertTrue(a.exists())
        self.assertFalse((r.root / "src/billing/numbers.py").exists())  # nothing integrated
        ledger.unlink()
        r.write("src/other.py", "x = 1  # a builder's shell write into the repository, outside its paths\n")
        self.assertIn("src/other.py", r.run("build", "integrate", "invoicing/01").stderr)
        (r.root / "src/other.py").unlink()
        self.json("build", "integrate", "invoicing/01")
        self.assertTrue((r.root / "src/billing/numbers.py").exists())

    def runs(self) -> list[dict]:
        path = self.repo.root / f"{L.review}/runs.jsonl"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def test_record_logs_the_run_once_with_what_the_workflow_counted(self):
        r = self.repo
        started = self.json("build", "plan")["now"]
        run = {"started": started, "agents": 7, "tasks": ["invoicing/01"], "repairs": 1, "flakes": [{"step": "built:invoicing/01"}]}
        (r.root / "run.json").write_text(json.dumps(run))
        out = self.json("build", "record", "run.json")
        self.assertTrue(out["logged"])
        [row] = self.runs()
        self.assertEqual({k: row[k] for k in ("loop", "started", "agents", "tasks", "repairs", "flakes")},
                         {"loop": "build", **{k: v for k, v in run.items()}})
        self.assertTrue(row["run"].startswith("build-"), row["run"])
        self.assertGreaterEqual(row["finished"], started)
        self.assertEqual(row["run"], out["run"])
        # A retried record step logs nothing twice.
        self.assertFalse(self.json("build", "record", "run.json")["logged"])
        self.assertEqual(len(self.runs()), 1)
        # Without a start (the first plan failed), the run is logged as starting when it finished.
        (r.root / "run.json").write_text(json.dumps({"agents": 1, "tasks": [], "repairs": 0, "flakes": [{"step": "plan:1"}]}))
        later = self.json("build", "record", "run.json")
        self.assertEqual(later["started"], later["finished"])
        self.assertEqual(len(self.runs()), 2)

    def test_a_bad_run_is_an_error_and_logs_nothing(self):
        r = self.repo
        for bad in ("[]", "{", json.dumps({"agents": -2}), json.dumps({"tasks": "invoicing/01"}),
                    json.dumps({"repairs": 1.5}), json.dumps({"flakes": {"step": "x"}})):
            (r.root / "run.json").write_text(bad)
            out = r.run("build", "record", "run.json")
            self.assertEqual(out.returncode, 2, bad)
            self.assertNotIn("Traceback", out.stderr)
        self.assertEqual(r.run("build", "record", "missing.json").returncode, 2)
        self.assertEqual(self.runs(), [])

    STEP = {"role": "builder", "label": "build:invoicing/01", "model": "default", "promptHash": "0f" * 32,
            "inputs": {"task": "invoicing/01"}, "result": "finished", "started": 1765211000123, "seconds": 61.25,
            "tokens": None, "cost": None, "billing": "unknown"}

    def test_record_writes_each_step_as_a_line_of_its_own_with_its_run_once(self):
        """Task harness-independence/02 (docs/SPEC.md §6.1): the steps go with their run, `kind: step`, and the
        loop runs and gate runs read back as before."""
        from discipline import review  # noqa: PLC0415
        r = self.repo
        gate = {"kind": "gate", "started": 1765211000000, "seconds": 12.5, "passed": True, "scope": "full", "tree": "t",
                "tasks": ["invoicing/01"], "step": "verify"}
        r.write(f"{L.review}/runs.jsonl", json.dumps(gate) + "\n")
        command = {"role": "command", "label": "plan:1", "result": "ok", "started": 1765211000100, "seconds": 3}  # defaults
        run = {"started": 1765211000100, "agents": 3, "tasks": ["invoicing/01"], "repairs": 0, "flakes": [],
               "steps": [command, self.STEP]}
        (r.root / "run.json").write_text(json.dumps(run))
        out = self.json("build", "record", "run.json")
        self.assertEqual((out["logged"], out["stepsLogged"]), (True, 2))
        lines = self.runs()
        self.assertEqual([x.get("kind") for x in lines], ["gate", None, "step", "step"])
        plan_step, build_step = lines[2], lines[3]
        self.assertEqual(build_step, {"kind": "step", "run": out["run"], **self.STEP, "seconds": 61.2})
        self.assertEqual({k: plan_step[k] for k in ("model", "promptHash", "inputs", "tokens", "cost", "billing")},
                         {"model": "default", "promptHash": None, "inputs": {}, "tokens": None, "cost": None, "billing": "unknown"})
        # Recording again writes neither the run nor its steps twice.
        again = self.json("build", "record", "run.json")
        self.assertEqual((again["logged"], again["stepsLogged"]), (False, 0))
        self.assertEqual(len(self.runs()), 4)
        # The readers: runs() the loop run alone, gates() the gate alone, steps() the steps (round trip).
        with mock.patch.object(review, "RUNS", r.root / f"{L.review}/runs.jsonl"):
            self.assertEqual([x["run"] for x in review.runs()], [out["run"]])
            self.assertEqual(review.gates(), [gate])
            self.assertEqual([x["label"] for x in review.steps()], ["plan:1", "build:invoicing/01"])

    def test_a_step_without_times_takes_the_runs_start_and_unknown_seconds(self):
        # The workflow runtime gives a script no clock, so the loops send steps with null times
        # (docs/SPEC.md §6.1): a step takes its run's start, and its seconds stay null, never estimated.
        r = self.repo
        (r.root / "run.json").write_text(json.dumps({"started": 1798000000000, "agents": 2, "tasks": [],
                                                     "steps": [{**self.STEP, "started": None, "seconds": None}]}))
        out = r.run("build", "record", "run.json")
        self.assertEqual(out.returncode, 0, out.stderr)
        step = [x for x in self.runs() if x.get("kind") == "step"]
        self.assertEqual([(x["started"], x["seconds"]) for x in step], [(1798000000000, None)])

    def test_a_malformed_step_is_refused_with_a_message_and_logs_nothing(self):
        r = self.repo
        bad = [{"role": "Builder"}, {"role": 3}, {"label": ""}, {"label": None}, {"model": ""}, {"model": 4},
               {"promptHash": "abc"}, {"promptHash": 7}, {"inputs": "invoicing/01"}, {"inputs": {"findings": [{"id": 1}]}},
               {"inputs": {"ok": True}}, {"result": ""}, {"result": "Not OK"}, {"result": None}, {"started": "now"},
               {"started": True}, {"started": 0}, {"seconds": -1}, {"seconds": "61"}, {"tokens": 1.5},
               {"tokens": -3}, {"cost": "free"}, {"cost": True}, {"billing": "free"}]
        for change in bad:
            (r.root / "run.json").write_text(json.dumps({"agents": 2, "tasks": [], "steps": [{**self.STEP, **change}]}))
            out = r.run("build", "record", "run.json")
            self.assertEqual(out.returncode, 2, change)
            self.assertIn("bad step", out.stderr, change)
            self.assertNotIn("Traceback", out.stderr, change)
        for steps in ("builder", {"role": "builder"}, ["builder"]):
            (r.root / "run.json").write_text(json.dumps({"agents": 2, "tasks": [], "steps": steps}))
            self.assertEqual(r.run("build", "record", "run.json").returncode, 2, steps)
        self.assertEqual(self.runs(), [])


class BatchRulesTest(unittest.TestCase):
    """docs/proposals/gate-speed.md §3.4 and §5: the batch limits and the closing rules as pure functions,
    over tables. Decision 2026-12-14-one-commit-per-batch-every-commit-passes-the-full-gate."""

    def test_the_limits_come_from_build_batch_and_need_an_affected_gate(self):
        from discipline import build  # noqa: PLC0415
        table = [
            # (build.batch, affectedGate set, limits)
            (None, True, {"tasks": 1, "lines": None}),                       # the default: one task, today's behaviour
            ({"tasks": 1}, True, {"tasks": 1, "lines": None}),
            ({"tasks": 3}, True, {"tasks": 3, "lines": None}),
            ({"tasks": 3, "lines": 500}, True, {"tasks": 3, "lines": 500}),
            ({"tasks": 3, "lines": 500}, False, {"tasks": 1, "lines": 500}),  # no affectedGate: one task whatever it says
            ({"lines": 200}, True, {"tasks": 1, "lines": 200}),
            ({"tasks": 0, "lines": -5}, True, {"tasks": 1, "lines": None}),  # not positive: the default
            ({"tasks": "3", "lines": 2.5}, True, {"tasks": 1, "lines": None}),  # not whole numbers
            ({"tasks": True}, True, {"tasks": 1, "lines": None}),            # a boolean is not a number here
            ("3", True, {"tasks": 1, "lines": None}),                        # not an object
        ]
        for setting, affected, want in table:
            with self.subTest(setting=setting, affected=affected):
                self.assertEqual(build.batch_limits(setting, affected), want)

    def test_when_a_batch_closes(self):
        from discipline import build  # noqa: PLC0415
        three, lines = {"tasks": 3, "lines": None}, {"tasks": 3, "lines": 500}
        table = [
            # (count, lines changed, limits, keyword arguments, why it closes; "" while a task may join)
            (0, 0, three, {"more_ready": False, "usage_ok": False}, ""),  # an empty batch never closes
            (1, 10, {"tasks": 1, "lines": None}, {}, "it holds 1 task, the limit"),
            (1, 10, three, {}, ""),
            (2, 10, three, {}, ""),
            (3, 10, three, {}, "it holds 3 tasks, the limit"),
            (4, 10, three, {}, "it holds 4 tasks, the limit"),
            (1, 499, lines, {}, ""),
            (1, 500, lines, {}, "it changed 500 lines, the limit is 500"),
            (2, 900, lines, {}, "it changed 900 lines, the limit is 500"),
            (1, 10_000, three, {}, ""),  # no lines limit
            (1, 10, three, {"alone": True}, "a task in it stands alone"),
            (3, 900, lines, {"alone": True}, "a task in it stands alone"),  # the first rule that applies names it
            (1, 10, three, {"next_alone": True}, "the next task stands alone"),
            (1, 10, three, {"more_ready": False}, "nothing more is ready"),
            (1, 10, three, {"usage_ok": False}, "the usage limit is reached"),
            (3, 10, three, {"more_ready": False}, "it holds 3 tasks, the limit"),
        ]
        for count, changed, limits, kw, want in table:
            with self.subTest(count=count, lines=changed, limits=limits, **kw):
                self.assertEqual(build.batch_closes(count, changed, limits, **kw), want)

    def test_the_build_loop_closes_a_full_batch_with_the_same_rules(self):
        # build-loop.js `full` applies the first three rules after each verification, in the same words.
        script = (PLUGIN / "workflows" / "build-loop.js").read_text()
        for words in ("a task in it stands alone", "the limit", "lines, the limit is"):
            self.assertIn(words, script)
        self.assertIn(f"const GATE_FAILS = '{build_module().GATE_FAILS}'", script)
        self.assertIn(f"const SMOKE_FAILS = '{build_module().SMOKE_FAILS}'", script)


class BatchTest(unittest.TestCase):
    """Batches in `discipline build` (docs/proposals/gate-speed.md §3.4): the plan and the start of a task
    joining an open batch, its changed lines, the batch's repair, its reopening, and its one commit."""

    def setUp(self):
        self.repo = TaskRepo()
        r = self.repo
        r.ok("tasks", "new", "Numbers", "--proposal", "invoicing", "--owns", "src/billing/", "tests/billing/")
        r.ok("tasks", "new", "Pages", "--proposal", "invoicing", "--owns", "src/pages/", "tests/pages/",
             "--depends-on", "invoicing/01")
        r.ok("tasks", "new", "Schema", "--proposal", "invoicing", "--owns", "src/schema/", "tests/schema/", "--alone")
        project = r.read_config("project")
        project["affectedGate"] = "true {files}"
        project["build"] = {"batch": {"tasks": 3, "lines": 50}}
        r.write_config("project", project)
        r.commit("tasks")

    def tearDown(self):
        self.repo.close()

    def json(self, *args: str) -> dict:
        return json.loads(self.repo.ok(*args))

    def build(self, tid: str, path: str, lines: int = 1, *batch: str) -> dict:
        r = self.repo
        self.json("build", "prepare", tid, *(("--batch", *batch) if batch else ()))
        r.write(f"src/{path}.py", "x = 1\n" * lines)
        r.write(f"tests/{path.split('/')[0]}/test_{path.split('/')[1]}.py", "def test(): pass\n")
        self.json("build", "integrate", tid)
        return self.json("tasks", "built", tid, "--strict", "--affected", "--json")

    def test_a_dependent_task_joins_the_open_batch_once_the_earlier_one_verified(self):
        r = self.repo
        plan = self.json("build", "plan", "--max", "3")
        self.assertEqual(plan["batch"], {"limits": {"tasks": 3, "lines": 50}, "open": [], "lines": 0, "close": ""})
        self.assertEqual([t["id"] for t in plan["selected"]], ["invoicing/01"])  # the schema stands alone: not beside it
        self.assertEqual({w["id"]: w["reason"] for w in plan["waiting"]}["invoicing/03"], build_module().tasks.ALONE_WAIT)
        built = self.build("invoicing/01", "billing/numbers", 3)
        self.assertEqual(built["lines"], 4)  # code and test lines; the task file under docs/ isn't counted
        self.assertEqual(built["gateScope"], "affected")
        # Without the batch, the dependent waits for invoicing/01 to be reviewed; joining it, it may start.
        self.assertIn("depends on invoicing/01", {w["id"]: w["reason"] for w in self.json("build", "plan")["waiting"]}["invoicing/02"])
        plan = self.json("build", "plan", "--max", "3", "--batch", "invoicing/01")
        self.assertEqual([t["id"] for t in plan["selected"]], ["invoicing/02"])  # one at a time, in place
        self.assertEqual(plan["batch"], {"limits": {"tasks": 3, "lines": 50}, "open": ["invoicing/01"], "lines": 4, "close": ""})
        refused = r.run("build", "prepare", "invoicing/02", "--worktree", "--batch", "invoicing/01")
        self.assertIn("built in place", refused.stderr)
        self.assertIn("depends on invoicing/01", r.run("build", "prepare", "invoicing/02").stderr)
        self.build("invoicing/02", "pages/home", 1, "invoicing/01")
        # The task that stands alone waits until the batch is committed, and the batch closes for it.
        plan = self.json("build", "plan", "--batch", "invoicing/01", "invoicing/02")
        self.assertEqual(plan["selected"], [])
        self.assertEqual({w["id"]: w["reason"] for w in plan["waiting"]}["invoicing/03"], build_module().tasks.ALONE_WAIT)
        self.assertEqual(plan["batch"]["close"], "the next task stands alone")
        self.assertEqual(plan["batch"]["lines"], 6)
        self.assertIn("only built tasks", r.run("build", "plan", "--batch", "invoicing/03").stderr)

    def test_a_full_batch_picks_nothing_more(self):
        r = self.repo
        self.build("invoicing/01", "billing/numbers", 60)
        plan = self.json("build", "plan", "--batch", "invoicing/01")
        self.assertEqual((plan["selected"], plan["batch"]["close"]), ([], "it changed 61 lines, the limit is 50"))
        project = r.read_config("project")
        project["affectedGate"] = ""  # without one, a batch is one task whatever build.batch says
        r.write_config("project", project)
        plan = self.json("build", "plan", "--batch", "invoicing/01")
        self.assertEqual((plan["batch"]["limits"], plan["batch"]["close"]), ({"tasks": 1, "lines": 50}, "it holds 1 task, the limit"))

    def test_one_commit_names_every_task_of_the_batch(self):
        r = self.repo
        self.build("invoicing/01", "billing/numbers")
        self.build("invoicing/02", "pages/home", 1, "invoicing/01")
        r.ok("build", "commit", "invoicing/01", "invoicing/02")
        log = r.git("log", "-1", "--format=%B")
        self.assertEqual(log.splitlines()[0], "2 tasks: invoicing/01, invoicing/02")
        self.assertIn("- invoicing/01: Numbers\n- invoicing/02: Pages\n", log)
        self.assertEqual(r.git("log", "-1", "--format=%(trailers:key=Task,valueonly)").split(), ["invoicing/01", "invoicing/02"])
        files = r.git("show", "--name-only", "--format=", "HEAD").split()
        self.assertTrue({"src/billing/numbers.py", "src/pages/home.py"} <= set(files), files)
        gates = [json.loads(x) for x in (r.root / f"{L.review}/runs.jsonl").read_text().splitlines()]
        self.assertEqual([(g["scope"], g["step"], g["tasks"]) for g in gates if g.get("kind") == "gate"],
                         [("affected", "verify", ["invoicing/01"]), ("affected", "verify", ["invoicing/02"]),
                          ("full", "commit", ["invoicing/01", "invoicing/02"])])  # every commit passes the full gate

    def test_a_batch_verified_with_the_affected_checks_says_so(self):
        """gate-speed.md §3.8: `affected` names the batch's per-task checks; the commit's full gate ran (an
        affected pass is not a full one), and the review ran with --reviewed."""
        r = self.repo
        self.build("invoicing/01", "billing/numbers")
        self.build("invoicing/02", "pages/home", 1, "invoicing/01")
        r.review_all("billing", "core")
        r.ok("build", "commit", "invoicing/01", "invoicing/02", "--reviewed")
        self.assertEqual(r.git("log", "-1", "--format=%(trailers:key=Verified,valueonly)").strip(), "gate, review, affected")
        # Verified with the full gate instead (`tasks built` without --affected): no `affected`.
        self.json("build", "prepare", "invoicing/03")
        r.write("src/schema/tables.py", "x = 1\n")
        r.write("tests/schema/test_tables.py", "def test(): pass\n")
        self.json("build", "integrate", "invoicing/03")
        r.ok("tasks", "built", "invoicing/03", "--strict")
        r.ok("build", "commit", "invoicing/03")
        self.assertEqual(r.git("log", "-1", "--format=%(trailers:key=Verified,valueonly)").strip(), "gate (cached)")

    def test_the_latest_verification_of_a_task_decides_whether_its_batch_says_affected(self):
        """build.affected_verified: verified with the affected checks, then again with the full gate, the
        task's latest passing verification is the full gate's, so the commit names no `affected` (review
        finding records#2)."""
        r = self.repo
        self.build("invoicing/01", "billing/numbers")
        r.ok("build", "reopen", "invoicing/01")  # building again, its start kept: both verifications count
        r.ok("tasks", "built", "invoicing/01", "--strict")
        r.ok("build", "commit", "invoicing/01")
        self.assertNotIn("affected", r.git("log", "-1", "--format=%(trailers:key=Verified,valueonly)"))

    def test_a_failing_batch_gate_gets_one_repair_over_the_joint_paths_then_goes_back_to_building(self):
        r = self.repo
        self.build("invoicing/01", "billing/numbers")
        self.build("invoicing/02", "pages/home", 1, "invoicing/01")
        project = r.read_config("project")
        project["gate"] = "echo broken; exit 1"
        r.write_config("project", project)
        failed = r.run("build", "commit", "invoicing/01", "invoicing/02")
        self.assertEqual(failed.returncode, 2)
        self.assertTrue(failed.stderr.startswith(build_module().GATE_FAILS), failed.stderr)  # the loop's repair starts on it
        self.assertIn("broken", failed.stderr)
        out = self.json("build", "repair", "invoicing/01", "invoicing/02")
        self.assertEqual(out["owns"], ["src/billing/", "tests/billing/", "src/pages/", "tests/pages/"])
        guard = json.loads((r.root / f"{L.build}/task.json").read_text())
        self.assertEqual((guard["id"], guard["owns"], guard["tasks"]),
                         ("batch invoicing/01, invoicing/02", out["owns"], ["invoicing/01", "invoicing/02"]))
        r.ok("build", "repair", "--end")
        self.assertFalse((r.root / f"{L.build}/task.json").exists())
        self.assertEqual(r.run("build", "repair").returncode, 2)  # neither tasks nor --end
        self.assertIn("building again, nothing committed: invoicing/01, invoicing/02", r.ok("build", "reopen", "invoicing/01", "invoicing/02"))
        for f in ("docs/tasks/invoicing/01-numbers.md", "docs/tasks/invoicing/02-pages.md"):
            meta = r.meta(f)
            self.assertEqual((meta["status"], meta["built"], meta["built-tree"]), ("building", "", ""), f)
            self.assertTrue(meta["base"])  # kept: `tasks built` verifies it again from where it started
        self.assertEqual(r.git("log", "-1", "--format=%s").strip(), "tasks")  # nothing committed
        self.assertIn("only built tasks", r.run("build", "reopen", "invoicing/01").stderr)

    def test_a_task_that_stands_alone_never_joins_an_open_batch_by_hand(self):
        # Regression: `build plan` held it back (ALONE_WAIT), but `build prepare --batch` started it.
        r = self.repo
        self.build("invoicing/01", "billing/numbers")
        refused = r.run("build", "prepare", "invoicing/03", "--batch", "invoicing/01")
        self.assertEqual(refused.returncode, 2)
        self.assertIn("invoicing/03 stands alone: commit the open batch (invoicing/01) first", refused.stderr)
        self.assertEqual(r.meta("docs/tasks/invoicing/03-schema.md")["status"], "ready")
        self.json("build", "prepare", "invoicing/03")  # on its own it starts

    def break_gate(self) -> None:
        r = self.repo
        project = r.read_config("project")
        project["gate"] = "echo broken; exit 1"
        r.write_config("project", project)

    def test_the_batch_repair_adds_the_units_it_changed_to_every_task_so_the_commit_waits_for_their_review(self):
        # Regression: the repair changed a unit no task of the batch had changed, and `commit --reviewed`
        # checked only the units the tasks recorded, so the repair's change went in unreviewed.
        r = self.repo
        units = r.read_config("units")
        lenses = units["units"][0]["lenses"]
        units["units"] = [{"id": "helpers", "include": ["src/billing/helpers/**"], "lenses": lenses},
                          {"id": "billing", "include": ["src/billing/**"], "exclude": ["src/billing/helpers/**"], "lenses": lenses},
                          {"id": "core", "include": ["src/**"], "exclude": ["src/billing/**"], "lenses": lenses}]
        r.write_config("units", units)
        r.commit("a unit for the helpers")
        self.build("invoicing/01", "billing/numbers")
        self.build("invoicing/02", "pages/home", 1, "invoicing/01")
        self.assertNotIn("helpers", r.meta("docs/tasks/invoicing/01-numbers.md")["units"])
        r.review_all("billing", "core")
        self.break_gate()
        self.json("build", "repair", "invoicing/01", "invoicing/02")
        r.write("src/billing/helpers/fmt.py", "def fmt(x):\n    return str(x)\n")  # the repair, in 01's paths
        ended = r.ok("build", "repair", "--end").strip().splitlines()
        self.assertEqual(json.loads(ended[-1]), {"units": ["helpers"], "tasks": ["invoicing/01", "invoicing/02"]})
        for f in ("docs/tasks/invoicing/01-numbers.md", "docs/tasks/invoicing/02-pages.md"):
            self.assertIn("helpers", r.meta(f)["units"], f)
        refused = r.run("build", "commit", "invoicing/01", "invoicing/02", "--reviewed")
        self.assertIn("not reviewed since they were built", refused.stderr)
        self.assertIn("helpers:", refused.stderr)
        # Without a repair's task file there is nothing to add.
        self.assertEqual(json.loads(r.ok("build", "repair", "--end").strip().splitlines()[-1]), {"units": [], "tasks": []})

    def test_a_reopened_batch_can_be_verified_again_strictly(self):
        # Regression: each task's base predates its batch-mates' work and the repair, so `tasks built
        # --strict` refused their files as outside what the task owns, and the batch stayed building.
        r = self.repo
        self.build("invoicing/01", "billing/numbers")
        self.build("invoicing/02", "pages/home", 1, "invoicing/01")
        self.break_gate()
        self.json("build", "repair", "invoicing/01", "invoicing/02")
        r.write("src/billing/numbers.py", "x = 2\n")  # the repair, in 01's paths
        r.write("src/pages/home.py", "y = 2\n")      # and in 02's
        r.ok("build", "repair", "--end")
        r.ok("build", "reopen", "invoicing/01", "invoicing/02")
        self.assertEqual(r.meta("docs/tasks/invoicing/01-numbers.md")["batch"], ["invoicing/02"])
        self.assertEqual(r.meta("docs/tasks/invoicing/02-pages.md")["batch"], ["invoicing/01"])
        project = r.read_config("project")
        project["gate"] = "true"
        r.write_config("project", project)
        for tid in ("invoicing/01", "invoicing/02"):
            self.assertEqual(self.json("tasks", "built", tid, "--strict", "--affected", "--json")["status"], "built", tid)
        # The batch-mates' paths only: a file nobody in the batch owns is still refused.
        r.ok("build", "reopen", "invoicing/01", "invoicing/02")
        r.write("src/schema/tables.py", "t = 1\n")
        self.assertIn("outside what it owns: src/schema/tables.py", r.run("tasks", "built", "invoicing/01", "--strict").stderr)
        # Started afresh, a task is no longer part of that batch.
        (r.root / "src/schema/tables.py").unlink()
        r.ok("tasks", "set", "invoicing/01", "ready")
        r.ok("tasks", "start", "invoicing/01")
        self.assertFalse(r.meta("docs/tasks/invoicing/01-numbers.md").get("batch"))


class ChangedLinesTest(unittest.TestCase):
    """`tasks.changed_lines` over real trees: `git diff --numstat` parsed, the records left out."""

    def setUp(self):
        self.repo = TaskRepo()
        root = self.repo.root
        self.patches = [mock.patch.object(review_module(), "ROOT", root),
                        mock.patch.object(review_module(), "INDEX", root / f"{L.review}/snapshot.index")]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.repo.close()

    def test_the_lines_of_code_changed_between_two_trees(self):
        r, tasks = self.repo, build_module().tasks
        before = review_module().snapshot_tree()
        table = [
            # (what changes, the change, lines of code counted)
            ("a new text file", lambda: r.write("src/core/a.py", "x\ny\nz\n"), 3),
            ("a changed line: one deleted, one added", lambda: r.write("src/core/a.py", "x\nY\nz\n"), 2),
            ("a binary file", lambda: (r.root / "src/core/logo.bin").write_bytes(b"\x00\x01\x02\xff" * 8), 0),
            ("a deleted file", lambda: (r.root / "src/billing/invoice.py").unlink(), 1),
            (f"under {L.build}/", lambda: r.write(f"{L.build}/notes.txt", "a\nb\nc\n"), 0),
            ("under docs/", lambda: r.write("docs/notes.md", "a\nb\n"), 0),
            ("under .agents/", lambda: r.write(".agents/work/x.md", "a\n"), 0),
            (f"under {L.review}/", lambda: r.write(f"{L.review}/extra.json", "{}\n"), 0),
        ]
        for what, change, lines in table:
            with self.subTest(what):
                change()
                now = review_module().snapshot_tree()
                self.assertEqual(tasks.changed_lines(before, now), lines)
                before = now
        self.assertEqual(tasks.changed_lines("", before), 0)
        self.assertEqual(tasks.changed_lines("0" * 40, before), 0)  # a tree that is gone
        self.assertEqual(tasks.changed_lines(before, ""), 0)


def build_module():
    from discipline import build  # noqa: PLC0415
    return build


def review_module():
    from discipline import review  # noqa: PLC0415
    return review


class AddManyTest(unittest.TestCase):
    def setUp(self):
        self.repo = TaskRepo()

    def tearDown(self):
        self.repo.close()

    def test_a_list_is_added_in_order_and_a_bad_item_adds_nothing(self):
        r = self.repo
        items = [{"question": "Gaps in numbers?", "options": ["Allow", "No gaps"], "proposal": "invoicing",
                  "task": "invoicing/01", "where": "src/billing/numbers.py"},
                 {"question": "Delete sent invoices?", "options": ["Void only", "Delete"], "proposal": "invoicing",
                  "task": "invoicing/01", "blocking": True}]
        f = r.root / "items.json"
        f.write_text(json.dumps(items + [{"question": "No options", "options": ["one"]}]))
        out = r.run("assumptions", "add", "--json", str(f))
        self.assertIn("item 3: needs a question and at least two options", out.stderr)
        self.assertFalse((r.root / "docs/assumptions/invoicing.md").exists())
        f.write_text(json.dumps(items))
        self.assertEqual(r.ok("assumptions", "add", "--json", str(f)).split(),
                         ["docs/assumptions/invoicing.md#a1", "docs/assumptions/invoicing.md#a2"])
        text = (r.root / "docs/assumptions/invoicing.md").read_text()
        self.assertIn("**A1. Gaps in numbers?** — built (task invoicing/01 · src/billing/numbers.py)", text)
        self.assertIn("**A2. Delete sent invoices?** — **blocking**", text)

    def test_every_item_is_checked_before_any_is_written(self):
        r = self.repo
        good = {"question": "Gaps in numbers?", "options": ["Allow", "No gaps"], "proposal": "invoicing"}
        f = r.root / "items.json"
        for bad, why in [({"built": 3}, "`built` is the number of the option built, 1 to 2"),
                         ({"built": 0}, "`built` is the number"), ({"built": "2nd"}, "`built` is the number"),
                         ({"built": True}, "`built` is the number"),
                         ({"options": ["Allow", None]}, "every option are non-empty text"),
                         ({"options": "Allow, No gaps"}, "at least two options"),
                         ({"where": 12}, "`where` is text")]:
            f.write_text(json.dumps([good, {**good, "question": "Second?", **bad}]))
            out = r.run("assumptions", "add", "--json", str(f))
            self.assertEqual(out.returncode, 2, (bad, out.stderr))
            self.assertIn(f"item 2: ", out.stderr)
            self.assertIn(why, out.stderr)
            self.assertNotIn("Traceback", out.stderr)
            self.assertFalse((r.root / "docs/assumptions/invoicing.md").exists(), bad)
        f.write_text(json.dumps([{**good, "built": 2}, {**good, "question": "Null built?", "built": None}]))
        r.ok("assumptions", "add", "--json", str(f))
        text = (r.root / "docs/assumptions/invoicing.md").read_text()
        self.assertRegex(text, r"\[x\] No gaps|No gaps.*built")

    def test_an_unreadable_items_file_is_an_error_not_a_traceback(self):
        r = self.repo
        for content in (None, "[{"):
            f = r.root / "items.json"
            if content is None:
                f.unlink(missing_ok=True)
            else:
                f.write_text(content)
            out = r.run("assumptions", "add", "--json", str(f))
            self.assertEqual(out.returncode, 2)
            self.assertIn("can't read the items in", out.stderr)
            self.assertNotIn("Traceback", out.stderr)


class PushTest(unittest.TestCase):
    """`discipline build push` (docs/proposals/gate-speed.md §3.6): the branch to its upstream, never forced,
    never the default branch unless `commits.pushDefault`. A real bare remote in a temporary folder (E5)."""

    def setUp(self):
        self.repo = TaskRepo()
        self.remote = Path(tempfile.mkdtemp())
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.remote)], check=True, env=clean_env())
        self.repo.git("remote", "add", "origin", str(self.remote))

    def tearDown(self):
        self.repo.close()
        shutil.rmtree(self.remote, ignore_errors=True)

    def on_remote(self, branch: str) -> str | None:
        r = subprocess.run(["git", "--git-dir", str(self.remote), "rev-parse", "-q", "--verify", f"refs/heads/{branch}"],
                           capture_output=True, text=True, env=clean_env())
        return r.stdout.strip() or None

    def head(self) -> str:
        return self.repo.git("rev-parse", "HEAD").strip()

    def commits(self, **values) -> None:
        r = self.repo
        project = r.read_config("project")
        project["commits"] = {"by": "agent", "granularity": "task", "since": "", **values}
        r.write_config("project", project)
        r.commit("commit policy")

    def change(self, text: str) -> None:
        self.repo.write("src/a.py", text)
        self.repo.commit(f"change: {text.strip()}")

    def refused(self, why: str) -> None:
        out = self.repo.run("build", "push")
        self.assertEqual(out.returncode, 2, out.stdout)
        self.assertIn(why, out.stderr)
        self.assertNotIn("Traceback", out.stderr)

    def test_a_branch_is_pushed_to_its_upstream_after_each_commit(self):
        r = self.repo
        self.commits(push="agent")
        r.git("checkout", "-q", "-b", "feature")
        r.git("push", "-q", "--set-upstream", "origin", "feature")
        self.change("a = 2\n")
        self.assertNotEqual(self.on_remote("feature"), self.head())
        self.assertEqual(r.ok("build", "push").strip(), f"pushed feature to origin/feature ({self.head()[:12]})")
        self.assertEqual(self.on_remote("feature"), self.head())
        self.assertIsNone(self.on_remote("main"))  # only the branch, to the branch it tracks

    def test_an_upstream_of_another_name_gets_the_push(self):
        r = self.repo
        self.commits(push="agent")
        r.git("checkout", "-q", "-b", "local-name")
        r.git("push", "-q", "--set-upstream", "origin", "local-name:remote-name")
        self.change("a = 2\n")
        r.ok("build", "push")
        self.assertEqual(self.on_remote("remote-name"), self.head())
        self.assertIsNone(self.on_remote("local-name"))

    def test_without_an_upstream_it_says_how_to_set_one(self):
        r = self.repo
        r.git("checkout", "-q", "-b", "feature")
        self.refused("feature has no upstream on a remote")
        self.refused("git push --set-upstream origin feature")
        self.assertIsNone(self.on_remote("feature"))
        r.git("branch", "--set-upstream-to", "main")  # a local upstream is no remote to push to
        self.refused("feature has no upstream on a remote")

    def test_a_detached_head_is_refused(self):
        self.repo.git("checkout", "-q", "--detach")
        self.refused("HEAD is detached")

    def test_the_default_branch_only_with_push_default(self):
        r = self.repo
        r.git("push", "-q", "--set-upstream", "origin", "main")
        pushed = self.head()
        self.commits(push="agent")
        self.refused("main is the default branch")
        self.commits(push="agent", pushDefault="yes")  # only true allows it
        self.refused("main is the default branch")
        self.assertEqual(self.on_remote("main"), pushed)
        self.commits(push="agent", pushDefault=True)
        r.ok("build", "push")
        self.assertEqual(self.on_remote("main"), self.head())

    def test_a_branch_tracking_the_default_branch_is_refused(self):
        r = self.repo
        r.git("push", "-q", "origin", "main")
        r.git("checkout", "-q", "-b", "feature")
        r.git("branch", "--set-upstream-to", "origin/main")
        self.commits(push="agent")
        self.refused("main is the default branch")

    def test_the_default_branch_of_a_remote_other_than_origin_is_refused(self):
        """Review finding records#1: the remote's own HEAD (`refs/remotes/<remote>/HEAD`) names a default
        branch too, here `trunk` on `upstream`, which neither origin nor a local main or master names."""
        r = self.repo
        other = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, other, True)
        subprocess.run(["git", "init", "-q", "--bare", "-b", "trunk", str(other)], check=True, env=clean_env())
        r.git("remote", "add", "upstream", str(other))
        r.git("push", "-q", "upstream", "main:trunk")
        r.git("remote", "set-head", "upstream", "trunk")
        r.git("checkout", "-q", "-b", "work")
        r.git("branch", "--set-upstream-to", "upstream/trunk")
        self.commits(push="agent")
        self.change("a = 2\n")
        before = subprocess.run(["git", "--git-dir", str(other), "rev-parse", "refs/heads/trunk"],
                                capture_output=True, text=True, env=clean_env()).stdout.strip()
        self.refused("trunk is the default branch")
        after = subprocess.run(["git", "--git-dir", str(other), "rev-parse", "refs/heads/trunk"],
                               capture_output=True, text=True, env=clean_env()).stdout.strip()
        self.assertEqual(after, before)
        self.commits(push="agent", pushDefault=True)
        r.ok("build", "push")
        self.assertEqual(subprocess.run(["git", "--git-dir", str(other), "rev-parse", "refs/heads/trunk"],
                                        capture_output=True, text=True, env=clean_env()).stdout.strip(), self.head())

    def test_never_forced_a_rejected_push_fails_and_the_commit_stays(self):
        r = self.repo
        self.commits(push="agent")
        r.git("checkout", "-q", "-b", "feature")
        r.git("push", "-q", "--set-upstream", "origin", "feature")
        remote = self.on_remote("feature")
        r.git("commit", "-q", "--amend", "-m", "rewritten")  # history the remote doesn't have: not a fast-forward
        local = self.head()
        self.refused("not pushed (feature to origin/feature)")
        self.assertEqual(self.on_remote("feature"), remote)
        self.assertEqual(self.head(), local)


class HumanUnitTest(unittest.TestCase):
    """docs/proposals/gate-speed.md §3.8 (build step 13): a unit marked `"human": true` in units.json; a
    task that changed it is built, verified and reviewed as usual, but only committed once a person has
    approved it for the code as it is, with an `Approved-by:` trailer. Real git repositories."""

    def setUp(self):
        self.repo = r = TaskRepo()
        units = r.read_config("units")
        units["units"][0]["human"] = True  # billing
        r.write_config("units", units)
        r.ok("tasks", "new", "Numbers", "--proposal", "invoicing", "--owns", "src/billing/", "tests/billing/")
        r.ok("tasks", "new", "Pages", "--proposal", "invoicing", "--owns", "src/pages/", "tests/pages/")
        r.ok("tasks", "new", "Reports", "--proposal", "invoicing", "--owns", "src/reports/", "--depends-on", "invoicing/01")
        r.commit("billing needs a person; tasks")

    def tearDown(self):
        self.repo.close()

    NUMBERS = "docs/tasks/invoicing/01-numbers.md"

    def build_numbers(self) -> None:
        """invoicing/01 built and reviewed: a new file and a change to one HEAD has, in the billing unit."""
        r = self.repo
        r.ok("tasks", "start", "invoicing/01")
        r.write("src/billing/numbers.py", "seq = 1\n")
        r.write("src/billing/invoice.py", "total = 1\n")
        r.write("tests/billing/test_numbers.py", "def test(): pass\n")
        r.ok("tasks", "built", "invoicing/01", "--strict")
        r.review_all("billing")

    def plan(self) -> dict:
        return json.loads(self.repo.ok("build", "plan", "--max", "3"))

    def trailers(self, key: str) -> list[str]:
        return [x for x in self.repo.git("log", "-1", f"--format=%(trailers:key={key},valueonly)").splitlines() if x]

    def test_refused_without_approval_and_committed_with_it(self):
        r = self.repo
        self.build_numbers()
        listed = json.loads(r.ok("tasks", "list", "--json"))[0]
        self.assertEqual((listed["state"], listed["approval"], listed["approvedBy"]), ("approval", ["billing"], ""))
        text = r.ok("tasks", "list")
        self.assertIn("invoicing/01                 approval", text)
        self.assertIn("waits for a person's approval of billing (`discipline build approve invoicing/01`", text)
        self.assertIn("3 tasks, 0 done", text)
        plan = self.plan()
        self.assertEqual([(a["id"], a["approval"], a["approved"]) for a in plan["approval"]], [("invoicing/01", ["billing"], False)])
        self.assertEqual(plan["reviewPending"], [])
        # The task depending on it waits; the one beside it doesn't.
        self.assertEqual([t["id"] for t in plan["selected"]], ["invoicing/02"])
        self.assertIn("depends on invoicing/01, which waits for a person's approval of billing", plan["waiting"][0]["reason"])
        self.assertIn("built tasks waiting for a person's approval before they are committed: invoicing/01 (billing)",
                      r.run("check").stdout)

        out = r.run("build", "commit", "invoicing/01", "--reviewed")
        self.assertEqual(out.returncode, 2)
        self.assertIn("nothing committed: waiting for a person: invoicing/01 changes billing", out.stderr)
        self.assertEqual(r.git("log", "-1", "--format=%s").strip(), "billing needs a person; tasks")

        r.git("config", "user.name", "Pat Person")
        self.assertIn("approved invoicing/01 for billing, by Pat Person", r.ok("build", "approve", "invoicing/01"))
        meta = r.meta(self.NUMBERS)
        self.assertEqual(meta["approved-by"], "Pat Person")
        self.assertTrue(meta["approved"] and meta["approved-tree"])
        self.assertEqual(r.git("rev-parse", f"refs/review/trees/{meta['approved-tree']}^{{tree}}").strip(), meta["approved-tree"])
        self.assertEqual(json.loads(r.ok("tasks", "list", "--json"))[0]["approvedBy"], "Pat Person")
        self.assertEqual(self.plan()["approval"][0]["approved"], True)
        self.assertEqual([t["id"] for t in self.plan()["selected"]], ["invoicing/02", "invoicing/03"])  # approved: done

        r.ok("build", "commit", "invoicing/01", "--reviewed")
        self.assertEqual(self.trailers("Approved-by"), ["Pat Person"])
        self.assertEqual(self.trailers("Task"), ["invoicing/01"])
        self.assertIn("src/billing/numbers.py", r.git("show", "--name-only", "--format=", "HEAD"))
        listed = json.loads(r.ok("tasks", "list", "--json"))[0]
        self.assertEqual((listed["state"], listed["approval"]), ("done", []))  # committed: nothing waits
        self.assertEqual(self.plan()["approval"], [])
        self.assertNotIn("waiting for a person's approval", r.run("check").stdout)

    def test_a_scoped_plan_lists_only_its_proposals_approvals_and_blocked_tasks(self):
        """docs/proposals/dag-runner.md §3.1 (task dag-runner/13): a build run commits every approved entry of its
        plan's `approval` (run_build.py), so a plan scoped to another proposal must not list invoicing's approved
        task, nor another proposal's blocked task."""
        from test_tasks import PROPOSAL  # noqa: PLC0415
        r = self.repo
        r.write("docs/proposals/shipping.md", PROPOSAL.format(status="accepted").replace("Invoicing", "Shipping"))
        r.ok("tasks", "new", "Rates", "--proposal", "shipping", "--owns", "src/shipping/")
        r.ok("tasks", "set", "shipping/01", "blocked", "--reason", "waits on the carrier's contract")
        r.commit("shipping")
        self.build_numbers()
        r.ok("build", "approve", "invoicing/01", "--by", "Pat")
        everything = self.plan()
        self.assertEqual([(a["id"], a["approved"]) for a in everything["approval"]], [("invoicing/01", True)])
        self.assertEqual([b["id"] for b in everything["blocked"]], ["shipping/01"])
        shipping = json.loads(r.ok("build", "plan", "--max", "3", "--proposal", "shipping"))
        self.assertEqual(shipping["approval"], [])
        self.assertEqual([b["id"] for b in shipping["blocked"]], ["shipping/01"])
        invoicing = json.loads(r.ok("build", "plan", "--max", "3", "--proposal", "invoicing"))
        self.assertEqual([a["id"] for a in invoicing["approval"]], ["invoicing/01"])
        self.assertEqual(invoicing["blocked"], [])

    def test_a_tree_changed_after_approval_needs_approving_again(self):
        r = self.repo
        self.build_numbers()
        r.ok("build", "approve", "invoicing/01", "--by", "Pat")
        r.write("docs/notes.md", "records may change\n")  # not code: the approval stands
        self.assertEqual(self.plan()["approval"][0]["approved"], True)
        r.write("src/billing/numbers.py", "seq = 2\n")  # the review's fixer, or anyone, changes the code
        self.assertEqual(json.loads(r.ok("tasks", "list", "--json"))[0]["state"], "approval")
        self.assertIn("approval of billing again: its code changed since it was approved", self.plan()["approval"][0]["reason"])
        out = r.run("build", "commit", "invoicing/01")
        self.assertEqual(out.returncode, 2)
        self.assertIn("invoicing/01 changes billing, which needs a person's approval before an agent commits it "
                      "(changed since Pat approved it", out.stderr)
        r.ok("build", "approve", "invoicing/01", "--by", "Sam")
        r.ok("build", "commit", "invoicing/01")
        self.assertEqual(self.trailers("Approved-by"), ["Sam"])

    def test_other_tasks_are_committed_while_it_waits_and_its_work_stays_out_and_in_the_tree(self):
        r = self.repo
        self.build_numbers()
        r.ok("tasks", "start", "invoicing/02")
        r.write("src/pages/home.py", "home = 1\n")
        r.write("tests/pages/test_home.py", "def test(): pass\n")
        r.ok("tasks", "built", "invoicing/02", "--strict")
        # The commit's gate judges exactly what is committed: here it fails if the waiting task's work is in it.
        project = r.read_config("project")
        project["gate"] = "test ! -e src/billing/numbers.py && grep -q 'total = 0' src/billing/invoice.py"
        r.write_config("project", project)
        r.ok("build", "commit", "invoicing/02")
        committed = r.git("show", "--name-only", "--format=", "HEAD").split()
        self.assertIn("src/pages/home.py", committed)
        self.assertFalse([f for f in committed if f.startswith(("src/billing/", "tests/billing/"))], committed)
        self.assertEqual(self.trailers("Approved-by"), [])
        # Its work is back in the tree as it was, uncommitted, and nothing of it is staged.
        self.assertEqual((r.root / "src/billing/numbers.py").read_text(), "seq = 1\n")
        self.assertEqual((r.root / "src/billing/invoice.py").read_text(), "total = 1\n")
        self.assertEqual(r.git("diff", "--cached", "--name-only"), "")
        self.assertFalse((r.root / f"{L.build}/aside.json").exists())
        self.assertEqual(json.loads(r.ok("tasks", "list", "--json"))[0]["state"], "approval")
        # Approved, it is committed on its own (the gate as it was).
        project["gate"] = "true"
        r.write_config("project", project)
        r.ok("build", "approve", "invoicing/01")
        r.ok("build", "commit", "invoicing/01")
        self.assertIn("src/billing/numbers.py", r.git("show", "--name-only", "--format=", "HEAD"))
        self.assertEqual(r.git("status", "--porcelain", "--", "src", "tests"), "")

    def test_work_set_aside_by_an_interrupted_commit_comes_back(self):
        r = self.repo
        self.build_numbers()
        r.ok("tasks", "start", "invoicing/02")
        r.write("src/pages/home.py", "home = 1\n")
        r.write("tests/pages/test_home.py", "def test(): pass\n")
        r.ok("tasks", "built", "invoicing/02", "--strict")
        project = r.read_config("project")
        project["gate"] = "kill -9 $PPID"  # the commit dies while the waiting task's work is set aside
        r.write_config("project", project)
        self.assertNotEqual(r.run("build", "commit", "invoicing/02").returncode, 0)
        self.assertFalse((r.root / "src/billing/numbers.py").exists())
        self.assertTrue((r.root / f"{L.build}/aside.json").exists())
        r.ok("build", "cleanup")
        self.assertEqual((r.root / "src/billing/numbers.py").read_text(), "seq = 1\n")
        self.assertEqual((r.root / "src/billing/invoice.py").read_text(), "total = 1\n")
        self.assertFalse((r.root / f"{L.build}/aside.json").exists())

    def test_a_set_aside_file_changed_after_an_interrupted_commit_is_kept(self):
        """Regression (records#2): restoring after an interrupted commit overwrote a person's later edits."""
        r = self.repo
        self.build_numbers()
        r.ok("tasks", "start", "invoicing/02")
        r.write("src/pages/home.py", "home = 1\n")
        r.write("tests/pages/test_home.py", "def test(): pass\n")
        r.ok("tasks", "built", "invoicing/02", "--strict")
        project = r.read_config("project")
        project["gate"] = "kill -9 $PPID"
        r.write_config("project", project)
        self.assertNotEqual(r.run("build", "commit", "invoicing/02").returncode, 0)
        r.write("src/billing/numbers.py", "seq = 'mine'\n")  # a person rewrites a file that was set aside
        out = r.run("build", "cleanup")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual((r.root / "src/billing/numbers.py").read_text(), "seq = 'mine'\n")
        self.assertIn("not put back, changed since a commit set them aside: src/billing/numbers.py", out.stderr)
        self.assertEqual((r.root / "src/billing/invoice.py").read_text(), "total = 1\n")  # unchanged: put back
        self.assertFalse((r.root / f"{L.build}/aside.json").exists())

    def test_a_waiting_task_s_change_to_a_tracked_symlink_comes_back(self):
        """Regression (open#1): a set-aside symlink was compared by its target's content with HEAD's link
        text, so it always looked changed and the waiting task's change to it was never put back."""
        r = self.repo
        r.write("src/billing/a.txt", "a\n")
        r.write("src/billing/b.txt", "b\n")
        os.symlink("a.txt", r.root / "src/billing/current")
        r.commit("a tracked symlink in billing")
        self.build_numbers()
        (r.root / "src/billing/current").unlink()
        os.symlink("b.txt", r.root / "src/billing/current")  # the waiting task points it elsewhere
        r.ok("tasks", "start", "invoicing/02")
        r.write("src/pages/home.py", "home = 1\n")
        r.write("tests/pages/test_home.py", "def test(): pass\n")
        r.ok("tasks", "built", "invoicing/02", "--strict")
        out = r.run("build", "commit", "invoicing/02")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertNotIn("not put back", out.stderr)
        self.assertEqual(os.readlink(r.root / "src/billing/current"), "b.txt")
        self.assertEqual((r.root / "src/billing/numbers.py").read_text(), "seq = 1\n")

    def test_the_paths_of_a_waiting_task_stay_claimed(self):
        """Review finding records#3 (assumption gate-speed#a82): no task over a waiting task's paths starts."""
        r = self.repo
        r.ok("tasks", "new", "Totals", "--proposal", "invoicing", "--owns", "src/billing/totals.py")
        r.commit("a task over billing")
        self.build_numbers()
        plan = self.plan()
        self.assertNotIn("invoicing/04", [t["id"] for t in plan["selected"]])
        self.assertIn("its paths overlap those of invoicing/01", json.dumps(plan["waiting"]))
        self.assertIn("invoicing/01", r.run("tasks", "start", "invoicing/04").stderr)
        self.assertNotEqual(r.run("tasks", "start", "invoicing/04").returncode, 0)
        r.ok("build", "approve", "invoicing/01", "--by", "Pat")
        r.ok("build", "commit", "invoicing/01", "--reviewed")
        r.ok("tasks", "start", "invoicing/04")

    def test_a_waiting_task_in_the_open_batch_still_holds_its_dependents(self):
        """Review finding records#3: a task that needs a person is not done because its batch is open."""
        self.build_numbers()
        plan = json.loads(self.repo.ok("build", "plan", "--max", "3", "--batch", "invoicing/01"))
        self.assertNotIn("invoicing/03", [t["id"] for t in plan["selected"]])
        self.assertIn("waits for a person's approval", json.dumps(plan["waiting"]))

    def test_a_commit_is_refused_when_a_waiting_tasks_base_tree_is_gone(self):
        """Review finding records#3: its work can't be told apart from the commit's, so nothing is touched."""
        r = self.repo
        self.build_numbers()
        r.ok("tasks", "start", "invoicing/02")
        r.write("src/pages/home.py", "home = 1\n")
        r.write("tests/pages/test_home.py", "def test(): pass\n")
        r.ok("tasks", "built", "invoicing/02", "--strict")
        base = r.meta(self.NUMBERS)["base"]
        text = (r.root / self.NUMBERS).read_text()
        self.assertIn(base, text)
        r.write(self.NUMBERS, text.replace(base, "0" * 40))  # pruned: a tree the repository no longer has
        status = r.git("status", "--porcelain")
        out = r.run("build", "commit", "invoicing/02")
        self.assertEqual(out.returncode, 2)
        self.assertIn("invoicing/01 waits for a person, and the tree it started from is gone", out.stderr)
        self.assertEqual(r.git("status", "--porcelain"), status)
        self.assertEqual((r.root / "src/billing/numbers.py").read_text(), "seq = 1\n")

    def test_approve_needs_a_built_task_in_a_unit_that_needs_a_person_and_a_name(self):
        r = self.repo
        self.assertIn("only a built task is approved", r.run("build", "approve", "invoicing/01", "--by", "Pat").stderr)
        r.ok("tasks", "start", "invoicing/02")
        r.write("src/pages/home.py", "home = 1\n")
        r.ok("tasks", "built", "invoicing/02", "--no-tests", "fixture code")
        self.assertIn("changed no unit that needs a person", r.run("build", "approve", "invoicing/02", "--by", "Pat").stderr)
        self.build_numbers()
        r.git("config", "user.name", "")
        self.assertIn("say who approves it (--by <name>)", r.run("build", "approve", "invoicing/01").stderr)
        r.ok("build", "approve", "invoicing/01", "--by", "  Pat   Person ")
        self.assertEqual(r.meta(self.NUMBERS)["approved-by"], "Pat Person")

    def test_the_mark_in_the_tree_the_task_started_from_counts(self):
        """The checks come from before the change (§3.8, step 10): a task can't take the mark off its unit."""
        r = self.repo
        r.ok("tasks", "start", "invoicing/01")
        units = r.read_config("units")
        del units["units"][0]["human"]
        r.write_config("units", units)
        r.write("src/billing/numbers.py", "seq = 1\n")
        r.ok("tasks", "built", "invoicing/01", "--no-tests", "fixture code")
        self.assertEqual(json.loads(r.ok("tasks", "list", "--json"))[0]["approval"], ["billing"])
        self.assertIn("waiting for a person", r.run("build", "commit", "invoicing/01").stderr)

    def test_a_new_build_needs_a_new_approval(self):
        r = self.repo
        self.build_numbers()
        r.ok("build", "approve", "invoicing/01", "--by", "Pat")
        tasks_file = r.root / self.NUMBERS
        tasks_file.write_text(tasks_file.read_text().replace("status: built", "status: ready", 1))
        r.ok("tasks", "start", "invoicing/01")
        self.assertEqual(r.meta(self.NUMBERS)["approved-by"], "")
        r.write("src/billing/numbers.py", "seq = 3\n")
        r.ok("tasks", "built", "invoicing/01", "--no-tests", "fixture code")
        self.assertIn("(not approved;", r.run("build", "commit", "invoicing/01").stderr)


class SliceTest(unittest.TestCase):
    """docs/proposals/accept-to-build.md §3.2, §3.5, build step 2: `build plan` lists the accepted proposals
    without tasks the loop may slice (`toSlice`), and the others with the first reason (`skipped`). Real git
    repositories in temporary folders."""
    FILE = "docs/proposals/invoicing.md"

    def setUp(self):
        self.repo = Repo()
        self.repo.write(self.FILE, PROPOSAL_TEXT)
        self.repo.commit("propose invoicing")

    def tearDown(self):
        self.repo.close()

    def plan(self) -> dict:
        r = self.repo.run("build", "plan")
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def lists(self) -> tuple[list, list]:
        p = self.plan()
        return p["toSlice"], p["skipped"]

    def commit_with(self, subject: str, trailer: str) -> str:
        self.repo.git("add", "-A")
        self.repo.git("commit", "-q", "-m", f"{subject}\n\n{trailer}")
        return self.repo.git("rev-parse", "--short", "HEAD").strip()

    def accept(self, commit: bool = True) -> None:
        r = self.repo.run("proposals", "accept", "invoicing", "--by", "maintainer")
        self.assertEqual(r.returncode, 0, r.stderr)
        if commit:
            self.commit_with("Accept invoicing", "Proposal: invoicing\nAccepted-by: maintainer")

    def test_an_accepted_committed_proposal_is_to_slice(self):
        self.assertEqual(self.lists(), ([], []))  # a proposal, not accepted: in neither list
        self.accept()
        self.assertEqual(self.lists(), ([{"proposal": "invoicing", "file": self.FILE, "acceptedBy": ["maintainer"]}], []))

    def test_an_uncommitted_acceptance_is_skipped(self):
        self.accept(commit=False)
        self.assertEqual(self.lists(), ([], [{"proposal": "invoicing", "why": "acceptance not committed"}]))
        # A new, untracked proposal is not committed either.
        self.repo.write("docs/proposals/billing.md", (self.repo.root / self.FILE).read_text())
        self.assertIn({"proposal": "billing", "why": "acceptance not committed"}, self.lists()[1])

    def test_a_plan_with_proposals_slices_only_them(self):
        """Task dag-runner/13: a build run scoped to proposals (`build plan --proposal`) writes tasks only for
        them; another accepted proposal without tasks is in neither list."""
        self.accept()
        self.repo.write("docs/proposals/billing.md", (self.repo.root / self.FILE).read_text())
        self.repo.commit("billing")
        self.repo.write("docs/proposals/shipping.md", (self.repo.root / self.FILE).read_text())  # not committed: skipped
        to_slice, skipped = self.lists()
        self.assertEqual(([s["proposal"] for s in to_slice], [s["proposal"] for s in skipped]),
                         (["billing", "invoicing"], ["shipping"]))
        r = self.repo.run("build", "plan", "--proposal", "invoicing")
        self.assertEqual(r.returncode, 0, r.stderr)
        plan = json.loads(r.stdout)
        self.assertEqual(([s["proposal"] for s in plan["toSlice"]], plan["skipped"]), (["invoicing"], []))
        plan = json.loads(self.repo.run("build", "plan", "--proposal", "shipping").stdout)
        self.assertEqual((plan["toSlice"], [s["proposal"] for s in plan["skipped"]]), ([], ["shipping"]))

    def test_accepted_without_accepted_by_is_skipped(self):
        self.repo.write(self.FILE, PROPOSAL_TEXT.replace("status: proposal", "status: accepted", 1))
        self.repo.commit("accepted by hand")
        self.assertEqual(self.lists(), ([], [{"proposal": "invoicing", "why": "no accepted-by"}]))

    def test_an_incomplete_proposal_is_skipped_naming_its_empty_sections(self):
        self.accept()
        text = (self.repo.root / self.FILE).read_text()
        start = text.index("## 3. Design\n") + len("## 3. Design\n")
        self.repo.write(self.FILE, text[:start] + "\n<!-- to fill in -->\n" + text[text.index("\n## ", start):])
        self.repo.commit("emptied by hand")
        self.assertEqual(self.lists(), ([], [{"proposal": "invoicing", "why": "incomplete: Design"}]))

    def test_a_proposal_with_tasks_is_in_neither_list(self):
        self.accept()
        self.assertEqual(self.repo.run("tasks", "new", "Numbers", "--proposal", "invoicing", "--owns", "src/").returncode, 0)
        self.assertEqual(self.lists(), ([], []))

    def test_built_and_dropped_proposals_are_in_neither_list(self):
        for status in ("built", "dropped", "building"):
            with self.subTest(status):
                self.repo.write(self.FILE, PROPOSAL_TEXT.replace("status: proposal", f"status: {status}", 1)
                                .replace("accepted-by:  ", "accepted-by: [maintainer]  ", 1))
                self.repo.commit(status)
                self.assertEqual(self.lists(), ([], []))

    def test_record_commits_naming_the_proposal_dont_stop_it(self):
        self.accept()
        self.repo.write("docs/tasks/notes.md", "not a task file\n")
        self.repo.write(".agents/STATUS.md", "status\n")
        self.repo.write(f"{L.review}/notes.md", "notes\n")
        self.commit_with("Return invoicing: 2 questions", "Proposal: invoicing")
        self.repo.write(".agents/work/main.md", "work\n")
        self.commit_with("Records", "proposal: docs/proposals/invoicing.md")
        self.assertEqual([s["proposal"] for s in self.lists()[0]], ["invoicing"])

    def test_a_code_commit_naming_the_proposal_skips_it(self):
        self.accept()
        self.repo.write("src/billing.py", "total = 0\n")
        sha = self.commit_with("Invoices built by hand", "Proposal: docs/proposals/invoicing.md")
        self.assertEqual(self.lists(), ([], [{"proposal": "invoicing", "why": f"has commits: {sha}"}]))

    def test_trailer_keys_match_in_any_case_and_other_proposals_code_doesnt_count(self):
        self.accept()
        self.repo.write("src/other.py", "x = 1\n")
        self.commit_with("Other work", "Proposal: invoicing-v2\nProposal: docs/proposals/sub/invoicing.md")
        self.assertEqual([s["proposal"] for s in self.lists()[0]], ["invoicing"])
        self.repo.write("src/billing.py", "total = 0\n")
        sha = self.commit_with("Invoices", "PROPOSAL: invoicing")
        self.assertEqual(self.lists()[1], [{"proposal": "invoicing", "why": f"has commits: {sha}"}])

    def test_has_commits_lists_every_code_commit_newest_first(self):
        """docs/assumptions/accept-to-build.md a7: the SHAs, newest first."""
        self.accept()
        self.repo.write("src/billing.py", "total = 0\n")
        older = self.commit_with("Invoices", "Proposal: invoicing")
        self.repo.write("src/billing.py", "total = 1\n")
        newer = self.commit_with("More invoices", "Proposal: docs/proposals/invoicing.md")
        self.assertEqual(self.lists(), ([], [{"proposal": "invoicing", "why": f"has commits: {newer}, {older}"}]))

    def test_an_ignored_proposal_file_is_not_committed(self):
        """a8: a proposal git ignores and doesn't track is not committed, though `git status` shows nothing."""
        self.repo.write(".gitignore", "docs/proposals/billing.md\n")
        self.repo.commit("ignore billing")
        self.accept()
        text = (self.repo.root / self.FILE).read_text()
        self.repo.write("docs/proposals/billing.md", text)
        self.assertEqual(self.repo.git("status", "--porcelain", "--", "docs/proposals/billing.md").strip(), "")
        self.assertIn({"proposal": "billing", "why": "acceptance not committed"}, self.lists()[1])

    def test_a_merge_naming_the_proposal_is_not_work(self):
        """a10: a merge commit's own trailer doesn't make the code its side branch brought in work for the
        proposal; only the commits that changed it count, and those don't name it here."""
        self.accept()
        main = self.repo.git("rev-parse", "--abbrev-ref", "HEAD").strip()
        self.repo.git("checkout", "-q", "-b", "side")
        self.repo.write("src/other.py", "x = 1\n")
        self.commit_with("Other work", "Proposal: billing")
        self.repo.git("checkout", "-q", main)
        self.repo.write(".agents/STATUS.md", "status\n")
        self.commit_with("Records", "Proposal: invoicing")
        self.repo.git("merge", "-q", "--no-ff", "side", "-m", "Merge side\n\nProposal: invoicing")
        self.assertEqual(len(self.repo.git("log", "-1", "--format=%P").split()), 2)
        self.assertEqual([s["proposal"] for s in self.lists()[0]], ["invoicing"])

    def test_the_first_failing_reason_is_given(self):
        # Uncommitted and with a code commit: the commit test is the last one.
        self.accept()
        self.repo.write("src/billing.py", "total = 0\n")
        self.commit_with("Invoices built by hand", "Proposal: invoicing")
        self.repo.write(self.FILE, (self.repo.root / self.FILE).read_text() + "\nmore\n")
        self.assertEqual(self.lists()[1], [{"proposal": "invoicing", "why": "acceptance not committed"}])


class ReturnedDetailsTest(unittest.TestCase):
    """records#2, records#4: the reasons and questions of the latest "Returned" section, comments aside."""

    def test_comments_and_both_numberings(self):
        text = ("---\nstatus: proposal\n---\n# X\n\n## Returned 2026-01-01\n\n- old reason\n1. old?\n\n"
                "## Returned 2026-02-01\n\nThe substance check failed:\n<!-- - hidden reason\n1. hidden? -->\n"
                "- Build step 1: what done looks like\n* Purpose fit\n\n1) Which test?\n2. Why?\n10) Where?\n<!-- unclosed\n- gone\n")
        self.assertEqual(proposals.returned_details(text),
                         (["Build step 1: what done looks like", "Purpose fit"], ["Which test?", "Why?", "Where?"]))
        self.assertEqual(proposals.returned_details("# X\n\n## Context\n- a\n1. b\n"), ([], []))

    def test_the_subject_is_shared(self):
        self.assertEqual(proposals.return_subject("invoicing", 1), "Return invoicing: 1 question")
        self.assertEqual(proposals.return_subject("invoicing", 2), "Return invoicing: 2 questions")
        self.assertIn("Return invoicing: 0 questions", proposals.return_commit_command(Path("docs/proposals/invoicing.md"), "invoicing", 0))


class SlicingTest(unittest.TestCase):
    """docs/proposals/accept-to-build.md §3.3, §3.5, build step 4: `build prepare --slice` confines the
    slicing agent, `build integrate --slice` says what it left and commits it on its own. Real git repositories."""
    FILE = "docs/proposals/invoicing.md"
    @property
    def TASK_FILE(self) -> str:  # noqa: N802 -- was a constant; the layout's build folder now (`L`)
        return f"{L.build}/task.json"

    def setUp(self):
        self.repo = Repo()
        self.repo.write(self.FILE, PROPOSAL_TEXT)
        self.repo.commit("propose invoicing")
        self.assertEqual(self.repo.run("proposals", "accept", "invoicing", "--by", "maintainer").returncode, 0)
        self.repo.git("add", "-A")
        self.repo.git("commit", "-q", "-m", "Accept invoicing\n\nProposal: invoicing\nAccepted-by: maintainer")

    def tearDown(self):
        self.repo.close()

    def ok(self, *args: str) -> str:
        r = self.repo.run(*args)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def done(self, *args: str) -> dict:
        """`build integrate --slice`'s JSON: its last line."""
        return json.loads(self.ok("build", "integrate", "--slice", *args).strip().splitlines()[-1])

    def head(self) -> tuple[str, list[str]]:
        """The last commit's message and the files it changed."""
        return (self.repo.git("log", "-1", "--format=%B").strip(),
                sorted(self.repo.git("show", "--name-only", "--format=", "HEAD").split()))

    def test_prepare_slice_writes_the_task_file_of_the_proposals_two_paths(self):
        out = json.loads(self.ok("build", "prepare", "--slice", "invoicing"))
        self.assertEqual((out["proposal"], out["file"], out["owns"]),
                         ("invoicing", self.FILE, ["docs/tasks/invoicing/", self.FILE]))
        data = json.loads((self.repo.root / self.TASK_FILE).read_text())
        self.assertEqual((data["slice"], data["owns"]), ("invoicing", ["docs/tasks/invoicing/", self.FILE]))
        self.assertTrue(data["before"])
        self.assertEqual(json.loads(self.ok("build", "prepare", "--slice", "docs/proposals/invoicing.md"))["proposal"], "invoicing")

    def test_prepare_slice_refuses_a_proposal_the_loop_may_not_slice_with_the_reason(self):
        self.repo.write(self.FILE, (self.repo.root / self.FILE).read_text() + "\nmore\n")
        r = self.repo.run("build", "prepare", "--slice", "invoicing")
        self.assertEqual(r.returncode, 2)
        self.assertIn("doesn't write the tasks of invoicing: acceptance not committed", r.stderr)
        self.assertFalse((self.repo.root / self.TASK_FILE).exists())
        r = self.repo.run("build", "prepare", "--slice", "nothing")
        self.assertEqual((r.returncode, "no proposal docs/proposals/nothing.md" in r.stderr), (2, True))
        for args in (["invoicing/01", "--slice", "invoicing"], [], ["--slice", "invoicing", "--worktree"]):
            self.assertEqual(self.repo.run("build", "prepare", *args).returncode, 2, args)
        for args in (["invoicing/01", "--slice", "invoicing"], [], ["--commit"], ["invoicing/01", "--failed"]):
            self.assertEqual(self.repo.run("build", "integrate", *args).returncode, 2, args)

    def test_tasks_written_are_committed_on_their_own_with_the_trailers(self):
        # someone else's work in the tree before the slicing, staged or not, stays out of the commit
        self.repo.write("notes/inbox.md", "a note\n")
        self.repo.write("src/other.py", "x = 1\n")
        self.repo.git("add", "src/other.py")
        self.ok("build", "prepare", "--slice", "invoicing")
        self.ok("tasks", "new", "Numbers", "--proposal", "invoicing", "--owns", "src/billing/")
        self.ok("tasks", "new", "Pages", "--proposal", "invoicing", "--draft")
        done = self.done("invoicing", "--commit")
        self.assertEqual({k: done[k] for k in ("proposal", "outcome", "tasks", "drafts", "reasons", "questions")},
                         {"proposal": "invoicing", "outcome": "tasks", "tasks": ["invoicing/01", "invoicing/02"],
                          "drafts": ["invoicing/02"], "reasons": [], "questions": 0})
        message, files = self.head()
        self.assertEqual(done["committed"], self.repo.git("rev-parse", "--short", "HEAD").strip())
        self.assertEqual(message, "Tasks for invoicing\n\nProposal: invoicing\nVerified: none (records only)")
        self.assertEqual(files, ["docs/tasks/invoicing/01-numbers.md", "docs/tasks/invoicing/02-pages.md"])
        self.assertFalse((self.repo.root / self.TASK_FILE).exists())  # the guard is released
        status = self.repo.git("status", "--porcelain")
        self.assertIn("A  src/other.py", status)
        self.assertIn("?? notes/", status)
        # A records-only commit: the proposal's tasks are planned, and it is in neither slicing list.
        plan = json.loads(self.ok("build", "plan"))
        self.assertEqual(([t["id"] for t in plan["selected"]], plan["toSlice"], plan["skipped"]), (["invoicing/01"], [], []))

    def test_a_return_is_committed_with_its_question_count_and_its_reasons_given(self):
        self.ok("build", "prepare", "--slice", "invoicing")
        self.ok("proposals", "return", "invoicing", "--reason", "Build step 1: what done looks like",
                "--reason", "Purpose fit: how it serves section 0", "--question", "Which test? (a) unit", "--question", "Why?")
        done = self.done("invoicing", "--commit")
        self.assertEqual((done["outcome"], done["tasks"], done["questions"]), ("returned", [], 2))
        self.assertEqual(done["reasons"], ["Build step 1: what done looks like", "Purpose fit: how it serves section 0"])
        message, files = self.head()
        self.assertEqual(message, "Return invoicing: 2 questions\n\nProposal: invoicing\nVerified: none (records only)")
        self.assertEqual(files, [self.FILE])
        # one question: singular
        self.repo.write(self.FILE, PROPOSAL_TEXT)
        self.repo.commit("again")
        self.ok("proposals", "accept", "invoicing", "--by", "maintainer")
        self.repo.commit("accepted again")
        self.ok("build", "prepare", "--slice", "invoicing")
        self.ok("proposals", "return", "invoicing", "--reason", "Design: where", "--question", "Where?")
        self.assertEqual(self.done("invoicing", "--commit")["questions"], 1)
        self.assertTrue(self.head()[0].startswith("Return invoicing: 1 question\n"))

    def test_without_commit_nothing_is_committed(self):
        before = self.repo.git("rev-parse", "HEAD")
        self.ok("build", "prepare", "--slice", "invoicing")
        self.ok("tasks", "new", "Numbers", "--proposal", "invoicing", "--owns", "src/billing/")
        self.assertEqual(self.done("invoicing")["committed"], "")
        self.assertEqual(self.repo.git("rev-parse", "HEAD"), before)
        self.assertFalse((self.repo.root / self.TASK_FILE).exists())

    def refused(self, *args: str) -> str:
        before = self.repo.git("rev-parse", "HEAD")
        r = self.repo.run("build", "integrate", "--slice", "invoicing", "--commit", *args)
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertEqual(self.repo.git("rev-parse", "HEAD"), before)  # nothing committed
        self.assertFalse((self.repo.root / self.TASK_FILE).exists())  # released all the same
        return r.stderr

    def status_of(self, rel: str) -> str:
        line = next(l for l in (self.repo.root / rel).read_text().splitlines() if l.startswith("status:"))
        return line.split(":", 1)[1].split("#")[0].strip()

    def test_neither_tasks_nor_a_return_is_refused(self):
        self.ok("build", "prepare", "--slice", "invoicing")
        self.assertIn("left neither tasks under docs/tasks/invoicing/ nor a return (the proposal is accepted)", self.refused())

    def test_changes_outside_the_proposals_paths_are_refused_and_its_tasks_held_back_as_drafts(self):
        self.ok("build", "prepare", "--slice", "invoicing")
        self.ok("tasks", "new", "Numbers", "--proposal", "invoicing", "--owns", "src/billing/")
        self.repo.write("src/billing/numbers.py", "seq = 1\n")
        self.repo.write("docs/SPEC.md", "changed\n")
        err = self.refused()
        self.assertIn("changed files outside docs/tasks/invoicing/ and docs/proposals/invoicing.md: docs/SPEC.md, "
                      "src/billing/numbers.py", err)
        self.assertIn("held back as drafts: invoicing/01", err)
        self.assertEqual(self.status_of("docs/tasks/invoicing/01-numbers.md"), "draft")

    def test_loop_state_changed_beside_the_slicing_is_not_a_stray(self):
        self.ok("build", "prepare", "--slice", "invoicing")
        self.ok("tasks", "new", "Numbers", "--proposal", "invoicing", "--owns", "src/billing/")
        self.repo.write(f"{L.review}/runs.jsonl", "{}\n")
        self.assertEqual(self.done("invoicing")["outcome"], "tasks")

    def test_a_failed_slicing_agent_holds_back_what_it_wrote(self):
        self.ok("build", "prepare", "--slice", "invoicing")
        self.ok("tasks", "new", "Numbers", "--proposal", "invoicing", "--owns", "src/billing/")
        err = self.refused("--failed")
        self.assertIn("the slicing agent failed", err)
        self.assertIn("held back as drafts: invoicing/01", err)
        self.assertEqual(self.status_of("docs/tasks/invoicing/01-numbers.md"), "draft")
        self.assertEqual(json.loads(self.ok("build", "plan"))["selected"], [])  # nothing is built from it

    def test_both_a_return_and_tasks_are_refused(self):
        self.ok("build", "prepare", "--slice", "invoicing")
        self.ok("proposals", "return", "invoicing", "--reason", "Design: where")
        self.repo.write("docs/tasks/invoicing/01-numbers.md", "---\ntitle: Numbers\nproposal: docs/proposals/invoicing.md\n"
                        "status: ready\nowns: [src/]\ndepends-on: []\nexclusive: no\nspec: []\nacceptance: []\ntracker:\n---\n")
        self.assertIn("both returned the proposal and wrote tasks", self.refused())

    def test_another_task_file_is_left_alone(self):
        """`integrate --slice` removes only its own slicing's task file: a builder's stays. Without a slicing
        of this proposal prepared it is refused (records#1): docs/SPEC.md §accept-to-build refuses changes
        outside the two paths "since it started" and holds back "the ready tasks the slicing wrote", neither
        of which can be told without the task file's start tree, so the old expectation (ending it anyway,
        with no check) was wrong."""
        self.repo.write(self.TASK_FILE, json.dumps({"id": "billing/01", "owns": ["src/"]}))
        self.ok("tasks", "new", "Numbers", "--proposal", "invoicing", "--owns", "src/billing/")
        before = self.repo.git("rev-parse", "HEAD")
        r = self.repo.run("build", "integrate", "--slice", "invoicing", "--commit")
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn("no slicing of invoicing was prepared", r.stderr)
        self.assertEqual(self.repo.git("rev-parse", "HEAD"), before)
        self.assertTrue((self.repo.root / self.TASK_FILE).exists())
        self.assertEqual(self.status_of("docs/tasks/invoicing/01-numbers.md"), "ready")

    def test_without_a_prepare_nothing_is_committed_nor_held_back(self):
        """records#1: a slicing whose task file is gone skips no check, and committed ready tasks stay ready."""
        self.ok("tasks", "new", "Numbers", "--proposal", "invoicing", "--owns", "src/billing/")
        self.repo.commit("tasks by hand")
        before = self.repo.git("rev-parse", "HEAD")
        for args in (["--failed"], ["--commit"], []):
            r = self.repo.run("build", "integrate", "--slice", "invoicing", *args)
            self.assertEqual(r.returncode, 2, args)
            self.assertIn("no slicing of invoicing was prepared", r.stderr)
            self.assertEqual(self.status_of("docs/tasks/invoicing/01-numbers.md"), "ready", args)
        self.assertEqual(self.repo.git("rev-parse", "HEAD"), before)
        # a slicing that removed its own task file can't skip the check on files outside its paths
        self.repo.write(self.FILE, PROPOSAL_TEXT)
        self.repo.git("rm", "-rq", "docs/tasks/invoicing")
        self.repo.commit("again")
        self.ok("proposals", "accept", "invoicing", "--by", "maintainer")
        self.repo.commit("accepted again")
        self.ok("build", "prepare", "--slice", "invoicing")
        self.ok("tasks", "new", "Numbers", "--proposal", "invoicing", "--owns", "src/billing/")
        self.repo.write("docs/SPEC.md", "changed\n")
        (self.repo.root / self.TASK_FILE).unlink()
        head = self.repo.git("rev-parse", "HEAD")
        r = self.repo.run("build", "integrate", "--slice", "invoicing", "--commit")
        self.assertEqual((r.returncode, self.repo.git("rev-parse", "HEAD")), (2, head))

    def test_a_slicing_committed_already_is_refused(self):
        """records#4: tasks committed by hand meanwhile leave nothing to commit; HEAD stays."""
        self.ok("build", "prepare", "--slice", "invoicing")
        self.ok("tasks", "new", "Numbers", "--proposal", "invoicing", "--owns", "src/billing/")
        self.repo.commit("tasks by hand")
        self.assertIn("nothing to commit for invoicing: its tasks are committed already", self.refused())

    def test_a_staged_rename_inside_the_slice_is_committed_as_one(self):
        """records#4: a `git mv` inside docs/tasks/<name>/ commits both its source and its target."""
        self.repo.write("docs/tasks/invoicing/notes.md", "a note, not a task\n")
        self.repo.commit("notes")
        self.ok("build", "prepare", "--slice", "invoicing")
        self.repo.git("mv", "docs/tasks/invoicing/notes.md", "docs/tasks/invoicing/notes-old.md")
        self.ok("tasks", "new", "Numbers", "--proposal", "invoicing", "--owns", "src/billing/")
        self.assertEqual(self.done("invoicing", "--commit")["tasks"], ["invoicing/01"])
        lines = sorted(self.repo.git("show", "--name-status", "--format=", "HEAD").strip().splitlines())
        self.assertEqual([l.split("\t") for l in lines],
                         [["A", "docs/tasks/invoicing/01-numbers.md"],
                          ["R100", "docs/tasks/invoicing/notes.md", "docs/tasks/invoicing/notes-old.md"]])
        self.assertEqual(self.repo.git("status", "--porcelain"), "")


class WidenTest(unittest.TestCase):
    """`discipline build widen` (docs/proposals/tasks-cover-their-files.md §3.6, task 04): a building task's
    paths are widened once, by paths checked first; refused with the reason and nothing written; the
    not-started tasks of its proposal owning them are ordered after it; the widening is an assumption. Real git
    repositories in temporary folders."""

    NUMBERS = "docs/tasks/invoicing/01-numbers.md"
    PAGES = "docs/tasks/invoicing/02-pages.md"
    LIST = "docs/assumptions/invoicing.md"

    def setUp(self):
        self.repo = r = TaskRepo()
        r.ok("tasks", "new", "Numbers", "--proposal", "invoicing", "--owns", "src/billing/", "tests/billing/")
        r.ok("tasks", "new", "Pages", "--proposal", "invoicing", "--owns", "src/pages/", "tests/pages/",
             "--depends-on", "invoicing/01")
        units = r.read_config("units")
        units["roots"] = ["src/", "tests/"]
        r.write_config("units", units)
        r.commit("tasks")
        r.ok("tasks", "start", "invoicing/01")

    def tearDown(self):
        self.repo.close()

    def widen(self, *args: str, why: str = "pins the old numbers") -> subprocess.CompletedProcess:
        return self.repo.run("build", "widen", "invoicing/01", *args, "--why", why)

    def records(self) -> dict:
        r = self.repo
        return {rel: (r.root / rel).read_text() if (r.root / rel).exists() else None for rel in (self.NUMBERS, self.PAGES, self.LIST)}

    def refused(self, *paths: str, why: str = "pins the old numbers") -> str:
        before = self.records()
        out = self.widen(*paths, why=why)
        self.assertEqual(out.returncode, 2, (paths, out.stdout))
        self.assertNotIn("Traceback", out.stderr)
        self.assertEqual(self.records(), before, paths)  # nothing written
        return out.stderr

    def test_a_widening_adds_the_paths_records_them_and_lists_the_assumption(self):
        r = self.repo
        out = self.widen("src/core/totals.py", "src/core/test_totals.py", why="src/core/test_totals.py: pins the old totals")
        self.assertEqual(out.returncode, 0, out.stderr)
        done = json.loads(out.stdout.strip().splitlines()[-1])
        self.assertEqual(done, {"id": "invoicing/01", "widened": ["src/core/totals.py", "src/core/test_totals.py"],
                                "owns": ["src/billing/", "tests/billing/", "src/core/totals.py", "src/core/test_totals.py"],
                                "ordered": [], "assumption": "docs/assumptions/invoicing.md#a1"})
        meta = r.meta(self.NUMBERS)
        self.assertEqual(meta["owns"], done["owns"])
        self.assertEqual(meta["widened"], ["src/core/totals.py", "src/core/test_totals.py"])
        self.assertEqual(meta["status"], "building")
        text = (r.root / self.LIST).read_text()
        self.assertIn("**A1. Task invoicing/01 could not be finished inside its paths: the build loop widened them by "
                      "src/core/totals.py, src/core/test_totals.py. Does the widening stand?** — built (task invoicing/01 · "
                      "src/core/totals.py, src/core/test_totals.py)", text)
        self.assertIn("Why: src/core/test_totals.py: pins the old totals", text)
        self.assertIn("- [x] Confirmed: the task needed these paths, and the widening stands _(recommended, built)_", text)
        self.assertIn("- [ ] It should have been a task of its own\n", text)
        self.assertIn("- [ ] Other:", text)
        self.assertIn("Paths widened by the build loop: src/core/totals.py, src/core/test_totals.py", (r.root / self.NUMBERS).read_text())
        # the widened paths are the task's now: `tasks built --strict` accepts a change to them
        r.write("src/core/totals.py", "t = 0\n")
        r.write("src/core/test_totals.py", "def test_t():\n    pass\n")
        r.write("src/billing/test_n.py", "def test_n():\n    pass\n")
        built = r.run("tasks", "built", "invoicing/01", "--strict")
        self.assertEqual(built.returncode, 0, built.stdout + built.stderr)

    def test_the_form_the_build_loop_sends_reads_the_paths_after_a_double_dash(self):
        # the loop sends `build widen <id> --why=TEXT -- <path>...` (docs/SPEC.md §6.1): paths that look like
        # options are read as paths and refused as such, writing nothing
        r = self.repo
        before = self.records()
        out = r.run("build", "widen", "invoicing/01", "--why=-h: y; --help: x", "--", "--help", "-h")
        self.assertEqual(out.returncode, 2, out.stdout + out.stderr)
        self.assertIn("not a repository path", out.stderr)
        self.assertNotIn("usage:", out.stdout + out.stderr)
        self.assertEqual(self.records(), before)  # nothing written
        out = r.run("build", "widen", "invoicing/01", "--why", "x", "--", "src/core/totals.py")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(json.loads(out.stdout.strip().splitlines()[-1])["widened"], ["src/core/totals.py"])

    def test_a_second_widening_is_refused(self):
        self.assertEqual(self.widen("src/core/a.py").returncode, 0)
        self.assertIn("invoicing/01 was widened once already (src/core/a.py): a second widening is a person's call",
                      self.refused("src/core/b.py"))

    def test_the_gates_own_definition_is_refused(self):
        r = self.repo
        profile = r.read_config("profile")
        profile["customLenses"] = {"money": {"checklist": "src/lenses/money.md", "when": "always"}}
        r.write_config("profile", profile)
        for path, file in ((L.project, L.project),
                           (f"{L.place('units')}.json", L.units),  # one config, two names
                           (".agents/profile.yaml", ".agents/profile.yaml"),
                           (".agents/overlays/security.md", ".agents/overlays/security.md"),
                           (".agents/overlays/", ".agents/overlays/"),
                           (".agents/", ".agents/profile.yaml"),
                           (".agents/review-context.md", ".agents/review-context.md"),
                           ("src/lenses/money.md", "src/lenses/money.md"),
                           ("src/lenses/", "src/lenses/money.md")):
            self.assertIn(f"{path}: the gate's own definition ({file}) judges a change from before it (docs/SPEC.md §6.3)",
                          self.refused("src/core/ok.py", path), path)

    def test_the_gate_definition_in_the_place_not_in_use_yet_is_refused(self):
        # Regression: on the pre-0.9 layout the gate's definition listed only `.claude/review/`, so a builder
        # could widen to `.discipline/project.yaml`, which once written is the config in use (docs/SPEC.md §6.3).
        # On the 0.9 layout the place not in use is the old one: the same refusal.
        r = self.repo
        self.assertTrue((r.root / L.units).exists() or (r.root / f"{L.place('units')}.json").exists())
        unused = {n: paths.LOCATIONS[n].old if L.name == NEW else paths.LOCATIONS[n].new for n in ("project", "units")}
        folder = unused["units"].rsplit("/", 1)[0] + "/"
        self.assertFalse(any((r.root / f"{p}.yaml").exists() for p in unused.values()))
        units = r.read_config("units")
        units["roots"] = ["src/", "tests/", folder]  # so only the gate-definition check can refuse it
        r.write_config("units", units)
        for path, file in ((f"{unused['project']}.yaml", f"{unused['project']}.yaml"),
                           (f"{unused['units']}.yaml", f"{unused['units']}.yaml"),
                           (f"{unused['units']}.json", f"{unused['units']}.yaml"),  # one config, two names
                           (folder, f"{unused['units']}.yaml")):
            self.assertIn(f"{path}: the gate's own definition ({file}) judges a change from before it (docs/SPEC.md §6.3)",
                          self.refused("src/core/ok.py", path), path)

    def test_the_review_state_docs_and_paths_outside_the_roots_are_refused(self):
        err = self.refused(f"{L.review}/ledger.jsonl")
        self.assertIn(f"{L.review}/ledger.jsonl: the loop's state ({L.review}/, {L.build}/)", err)
        self.assertIn(f"{L.build}/task.json: the loop's state", self.refused(f"{L.build}/task.json"))
        self.assertIn("docs/SPEC.md: docs/ is open to every builder already", self.refused("docs/SPEC.md"))
        self.assertIn("lib/x.py: outside the repository's roots", self.refused("lib/x.py"))
        self.assertIn("README.md: outside the repository's roots", self.refused("README.md"))
        self.assertIn("src/billing/x.py: invoicing/01 owns it already", self.refused("src/billing/x.py"))
        for bad in ("/etc/passwd", "../other/x.py", "src/../../x"):
            self.assertIn("not a repository path", self.refused(bad), bad)
        self.assertIn("say why", self.refused("src/core/a.py", why="  "))
        # several paths: every refusal is named, and none of the paths is added
        err = self.refused("src/core/ok.py", "lib/x.py", "docs/a.md")
        self.assertIn("lib/x.py: outside", err)
        self.assertIn("docs/a.md: docs/", err)

    def test_a_path_a_building_or_built_unreviewed_task_owns_is_refused(self):
        r = self.repo
        r.ok("tasks", "new", "Totals", "--proposal", "invoicing", "--owns", "src/totals/")
        r.ok("tasks", "start", "invoicing/03")
        self.assertIn("src/totals/sum.py: invoicing/03, which is building, owns src/totals/", self.refused("src/totals/sum.py"))
        self.assertIn("src/: invoicing/03, which is building, owns", self.refused("src/"))
        r.write("src/totals/sum.py", "s = 0\n")
        r.ok("tasks", "built", "invoicing/03", "--no-tests", "fixture code; these tests are about widening")
        self.assertIn("src/totals/sum.py: invoicing/03, which is built and not yet reviewed, owns src/totals/",
                      self.refused("src/totals/sum.py"))
        r.review_all("core")
        self.assertEqual(self.widen("src/totals/sum.py").returncode, 0)  # reviewed: done, and nobody's any more

    def test_a_path_a_committed_build_owns_is_free_even_when_its_units_changed_since(self):
        # dag-runner/04, 2026-12-31: configs-in-yaml/06 was reviewed and committed, then another task's
        # uncommitted edit to one of its units made its review look pending again, and the widening was refused
        # as if 06 were unfinished. A build that is committed holds no paths.
        r = self.repo
        r.ok("tasks", "new", "Totals", "--proposal", "invoicing", "--owns", "src/totals/")
        r.ok("tasks", "start", "invoicing/03")
        r.write("src/totals/sum.py", "s = 0\n")
        r.ok("tasks", "built", "invoicing/03", "--no-tests", "fixture code; these tests are about widening")
        r.git("add", "-A")
        r.git("commit", "-q", "-m", "Totals", "--trailer", "Task: invoicing/03")
        self.assertEqual(r.meta("docs/tasks/invoicing/03-totals.md")["status"], "built")  # not reviewed: not done
        out = self.widen("src/totals/sum.py")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(json.loads(out.stdout.strip().splitlines()[-1])["widened"], ["src/totals/sum.py"])

    def test_a_task_not_building_is_refused(self):
        r = self.repo
        out = r.run("build", "widen", "invoicing/02", "src/core/a.py", "--why", "x")
        self.assertEqual(out.returncode, 2)
        self.assertIn("invoicing/02 is ready, not building: only a task being built is widened", out.stderr)

    def test_a_not_started_task_owning_a_widened_path_is_ordered_after_it(self):
        r = self.repo
        r.ok("tasks", "new", "Totals", "--proposal", "invoicing", "--owns", "src/totals/")
        r.ok("tasks", "new", "Draft", "--proposal", "invoicing", "--owns", "src/drafts/x.py", "--draft")
        out = self.widen("src/totals/sum.py", "src/drafts/")
        self.assertEqual(out.returncode, 0, out.stderr)
        done = json.loads(out.stdout.strip().splitlines()[-1])
        self.assertEqual(done["ordered"], ["invoicing/03", "invoicing/04"])
        self.assertEqual(r.meta("docs/tasks/invoicing/03-totals.md")["depends-on"], ["invoicing/01"])
        self.assertEqual(r.meta("docs/tasks/invoicing/04-draft.md")["depends-on"], ["invoicing/01"])
        self.assertIn("Ordered after it: invoicing/03, invoicing/04", (r.root / self.LIST).read_text())
        # the two now share a path, and they are ordered: `discipline check` reports no unordered pair
        check = r.run("check")
        self.assertNotIn("with no order between them", check.stdout + check.stderr)

    def test_an_order_that_would_make_a_cycle_is_refused(self):
        r = self.repo
        r.ok("tasks", "new", "Totals", "--proposal", "invoicing", "--owns", "src/totals/")
        # 01 depends on 03 (written after it started, by hand): ordering 03 after 01 would close a cycle
        text = (r.root / self.NUMBERS).read_text().replace("depends-on: []", "depends-on: [invoicing/03]")
        r.write(self.NUMBERS, text)
        err = self.refused("src/totals/sum.py")
        self.assertIn("ordering invoicing/03 after it would make a cycle", err)
        self.assertIn("invoicing/01", err)

    def test_the_guard_keeps_denying_agents_discipline_build(self):
        """The loop runs the command, never a builder: the read-only guard's denial of `discipline build` stays."""
        sys.path.insert(0, str(PLUGIN / "hooks"))
        import readonly_guard  # noqa: E402,PLC0415 -- the hook is a script, importable only from its folder
        event = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "agent_type": "discipline:builder",
                 "tool_input": {"command": "discipline build widen invoicing/01 tests/x.py --why x"}}
        self.assertIn("changes the build or review loop's state", readonly_guard.builder_reason(event) or "")


if __name__ == "__main__":
    unittest.main()
