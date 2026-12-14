"""The build loop's bookkeeping (`discipline build`): preparing a builder in place or in a worktree,
bringing a worktree's work back as a patch, committing with trailers only through the gate, cleaning
up; and `discipline assumptions add --json`. Real git repositories, through the `discipline` command."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_tasks import TaskRepo  # noqa: E402
from test_team import DISCIPLINE, clean_env  # noqa: E402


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
        return json.loads((where / ".claude/build/task.json").read_text())

    def test_plan_gives_the_brief_and_the_settings(self):
        plan = self.json("build", "plan")
        self.assertEqual([t["id"] for t in plan["selected"]], ["invoicing/01"])  # concurrency 1 by default
        self.assertIn("## Brief", plan["selected"][0]["brief"])
        self.assertEqual(plan["settings"]["build"], {"concurrency": 1, "maxTasks": 8})
        self.assertEqual(plan["settings"]["commits"]["by"], "user")
        self.assertEqual(plan["settings"]["gate"], "true")
        self.assertEqual(plan["settings"]["affectedGate"], "")  # none set: the builder gets the prose
        self.assertIn("ok", plan["quota"])
        self.assertEqual(len(self.json("build", "plan", "--max", "2")["selected"]), 2)

    def set_affected_gate(self, command) -> None:
        r = self.repo
        project = json.loads((r.root / ".claude/review/project.json").read_text())
        project["affectedGate"] = command
        r.write(".claude/review/project.json", json.dumps(project))
        r.commit("an affected gate")

    def test_plan_carries_the_affected_gate_for_the_builders_prompt(self):
        self.set_affected_gate("`go test {files}`")
        self.assertEqual(self.json("build", "plan")["settings"]["affectedGate"], "go test {files}")
        self.set_affected_gate(["not", "a", "command"])  # `discipline check` reports it; the loop treats it as none
        self.assertEqual(self.json("build", "plan")["settings"]["affectedGate"], "")

    def test_a_builder_in_place_runs_the_affected_gate_over_its_own_task(self):
        r = self.repo
        self.set_affected_gate("printf '%s\\n' {files} > .claude/build/args")
        r.write("src/pages/early.py", "x = 1\n")  # in the tree before the task started: not its change
        r.ok("build", "prepare", "invoicing/01")
        r.write("src/billing/numbers.py", "seq = 1\n")
        out = self.json("gate", "--affected", "--json")
        self.assertEqual((out["scope"], out["files"]), ("affected", ["src/billing/numbers.py"]))
        self.assertEqual((r.root / ".claude/build/args").read_text(), "src/billing/numbers.py\n")
        gates = [json.loads(line) for line in (r.root / ".claude/review/runs.jsonl").read_text().splitlines()]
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
        self.assertFalse((r.root / ".claude/build/task.json").exists())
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
        project = json.loads((r.root / ".claude/review/project.json").read_text())
        project["gate"] = "exit 1"
        r.write(".claude/review/project.json", json.dumps(project))
        self.assertIn("nothing committed: the gate", r.run("build", "commit", "invoicing/01").stderr)
        project["gate"] = "true"
        r.write(".claude/review/project.json", json.dumps(project))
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
        self.assertIn(".claude/review/runs.jsonl", r.git("show", "--name-only", "--format=", "HEAD"))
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
        (r.root / ".claude/review/runs.jsonl").unlink()
        r.ok("build", "commit", "invoicing/01", "--no-cache")
        self.assertIn(".claude/review/runs.jsonl", r.git("show", "--name-only", "--format=", "HEAD").split())
        committed = [json.loads(line) for line in r.git("show", "HEAD:.claude/review/runs.jsonl").splitlines()]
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
        project = json.loads((r.root / ".claude/review/project.json").read_text())
        project["gate"] = ("mkdir -p src/billing/__snapshots__ && echo x > src/billing/__snapshots__/x.snap"
                           " && echo r > .claude/review/gate-report.txt")
        r.write(".claude/review/project.json", json.dumps(project))
        r.ok("build", "commit", "invoicing/01")
        files = r.git("show", "--name-only", "--format=", "HEAD").split()
        self.assertIn("src/billing/numbers.py", files)
        self.assertIn(".claude/review/runs.jsonl", files)
        self.assertNotIn("src/billing/__snapshots__/x.snap", files)
        self.assertNotIn(".claude/review/gate-report.txt", files)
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
        for record in tasks.COMMIT_RECORDS:
            self.assertIn(f"`{record}`", entry)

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
        self.assertFalse((r.root / ".claude/build/task.json").exists())
        out = self.json("build", "prepare", "invoicing/01", "--resume")
        self.assertEqual((out["path"], out["worktree"]), (str(r.root), False))
        self.assertEqual(self.task_file(r.root)["owns"], ["src/billing/", "tests/billing/"])
        self.assertEqual(r.meta("docs/tasks/invoicing/01-numbers.md")["status"], "building")  # not started again
        self.json("build", "integrate", "invoicing/01")  # in place: only clears the task file again
        self.assertFalse((r.root / ".claude/build/task.json").exists())

    def test_nothing_is_committed_while_another_task_building_here_has_changes_in_the_tree(self):
        r = self.repo
        self.build_numbers()
        r.ok("tasks", "start", "invoicing/02")  # building in place: its changes are in this tree, unverified
        r.write("src/pages/home.py", "home = 1\n")
        out = r.run("build", "commit", "invoicing/01")
        self.assertEqual(out.returncode, 2)
        self.assertIn("invoicing/02 is building in this tree", out.stderr)
        self.assertEqual(r.git("log", "-1", "--format=%s").strip(), "tasks")  # no commit made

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
        r.review_all("billing")
        r.ok("build", "commit", "invoicing/01", "--reviewed")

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
        ledger = r.root / ".claude/review/ledger.jsonl"
        r.write(".claude/review/ledger.jsonl", (ledger.read_text() if ledger.exists() else "")
                + json.dumps({"unit": "billing", "lens": "tests", "hash": "x", "at": 1}) + "\n")
        out = r.run("build", "integrate", "invoicing/01")
        self.assertEqual(out.returncode, 2)
        self.assertIn("changed outside the records", out.stderr)
        self.assertIn(".claude/review/ledger.jsonl", out.stderr)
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
        path = self.repo.root / ".claude/review/runs.jsonl"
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


if __name__ == "__main__":
    unittest.main()
