"""Tasks: the build steps of accepted proposals, what can be built next, and when a task is done (built,
then reviewed); assumptions built on and kept visible until a person confirms or reverses them. Real git
repositories, through the `discipline` command."""
import copy
import json
import os
import shlex
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

PLUGIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from discipline import config, frontmatter, gate, tasks, yamlconf  # noqa: E402
from test_team import DISCIPLINE, Repo, clean_env, write_config_file  # noqa: E402

PROPOSAL = "---\ntitle: Invoicing\nstatus: {status}             # proposal | accepted | building | built | dropped\ndate: 2026-12-01\narea: [invoicing]\ndecisions: []\n---\n\n## Summary\n"


class TaskRepo(Repo):
    """Two units, billing (src/billing/**) and core (the rest of src/), and one proposal."""

    def __init__(self, status: str = "accepted") -> None:
        super().__init__()
        units = self.read_config("units")
        lenses = list(units["lenses"])
        units["units"] = [{"id": "billing", "include": ["src/billing/**"], "lenses": lenses},
                          {"id": "core", "include": ["src/**"], "exclude": ["src/billing/**"], "lenses": lenses}]
        self.write_config("units", units)
        self.write("src/billing/invoice.py", "total = 0\n")
        self.write("docs/proposals/invoicing.md", PROPOSAL.format(status=status))
        project = self.read_config("project")
        project["gate"] = "true"  # the gate `tasks built` runs; a test sets it to fail where it matters
        self.write_config("project", project)
        self.commit("units and a proposal")

    def ok(self, *args: str) -> str:
        r = self.run(*args)
        assert r.returncode == 0, (args, r.stdout, r.stderr)
        return r.stdout

    def plan(self, *args: str) -> dict:
        return json.loads(self.ok("tasks", "plan", *args))

    def meta(self, rel: str) -> dict:
        return frontmatter.read((self.root / rel).read_text())

    def review_all(self, *units: str) -> None:
        plan = json.loads(self.ok("review", "plan", "--max-units", "10", *[a for u in units for a in ("--unit", u)]))
        pairs = [f"{s['unit']}:{l}" for s in plan["selected"] for l in s["lenses"]]
        if pairs:
            self.ok("review", "mark", *pairs)


class QueueTest(unittest.TestCase):
    def setUp(self):
        self.repo = TaskRepo(status="proposal")

    def tearDown(self):
        self.repo.close()

    def test_accepting_the_proposal_is_the_approval_and_a_task_is_done_once_reviewed(self):
        r = self.repo
        first = r.ok("tasks", "new", "Invoice numbers", "--proposal", "invoicing", "--owns", "src/billing/").strip()
        self.assertEqual(first, "docs/tasks/invoicing/01-invoice-numbers.md")
        r.ok("tasks", "new", "Invoice PDF", "--proposal", "docs/proposals/invoicing.md", "--owns", "src/billing/pdf/",
             "--depends-on", "invoicing/01")
        plan = r.plan()
        self.assertEqual(plan["selected"], [])
        self.assertIn("not accepted", plan["waiting"][0]["reason"])

        r.write("docs/proposals/invoicing.md", PROPOSAL.format(status="accepted"))
        plan = r.plan()
        self.assertEqual([t["id"] for t in plan["selected"]], ["invoicing/01"])
        self.assertEqual(plan["selected"][0]["units"], ["billing"])
        self.assertIn("depends on invoicing/01", plan["waiting"][0]["reason"])

        r.ok("tasks", "start", "invoicing/01")
        self.assertEqual(r.meta("docs/tasks/invoicing/01-invoice-numbers.md")["status"], "building")
        prop = (r.root / "docs/proposals/invoicing.md").read_text()
        self.assertIn("status: building             # proposal", prop)  # only the status changed, comment kept
        self.assertEqual(r.plan()["selected"], [])  # the next one depends on it

        r.write("src/billing/numbers.py", "seq = 1\n")
        out = r.ok("tasks", "built", "invoicing/01", "--no-tests", "fixture code; these tests are about other behaviour")
        self.assertIn("reviews units billing", out)
        meta = r.meta("docs/tasks/invoicing/01-invoice-numbers.md")
        self.assertEqual((meta["status"], meta["units"]), ("built", ["billing"]))

        plan = r.plan()  # built is not done: the dependent task waits for the review
        self.assertEqual(plan["selected"], [])
        self.assertIn("review pending", plan["waiting"][0]["reason"])
        self.assertEqual(plan["reviewPending"][0]["id"], "invoicing/01")

        r.review_all()
        plan = r.plan()
        self.assertEqual(plan["done"], 1)
        self.assertEqual([t["id"] for t in plan["selected"]], ["invoicing/02"])
        listed = r.ok("tasks", "list")
        self.assertRegex(listed, r"invoicing/01\s+done")

    def test_a_baseline_is_not_a_review_and_a_requeue_makes_it_pending_again(self):
        r = self.repo
        r.write("docs/proposals/invoicing.md", PROPOSAL.format(status="accepted"))
        r.ok("tasks", "new", "Numbers", "--proposal", "invoicing", "--owns", "src/billing/")
        r.ok("tasks", "start", "invoicing/01")
        r.write("src/billing/numbers.py", "seq = 1\n")
        r.ok("tasks", "built", "invoicing/01", "--no-tests", "fixture code; these tests are about other behaviour")
        r.ok("review", "baseline", "--reason", "test")
        self.assertEqual(r.plan()["done"], 0)
        r.review_all()  # a baselined pair isn't due, so the task stays pending until the unit is named
        self.assertEqual(r.plan()["done"], 0)
        r.review_all("billing")
        self.assertEqual(r.plan()["done"], 1)
        r.ok("review", "requeue", "--lens", "security", "--reason", "checklist changed")
        pending = r.plan()["reviewPending"]
        self.assertEqual(pending, [{"id": "invoicing/01", "pairs": ["billing:security"]}])


class ReviewableChangeTest(unittest.TestCase):
    """A task waits only for reviews the review loop will run: what `globalExclude` leaves out is not a
    change in any unit, and a unit whose reviewable content is already reviewed is not pending (0.7.1:
    a build-loop commit waited forever for a frontend review after a task regenerated a generated API
    client the review loop never looks at)."""

    def setUp(self):
        self.repo = r = TaskRepo()
        units = r.read_config("units")
        units["globalExclude"] = [*units.get("globalExclude", []), "src/billing/generated/**"]
        r.write_config("units", units)
        r.write("src/billing/generated/schema.py", "v = 1\n")
        r.write("src/core.py", "x = 1\n")
        r.commit("generated code, left out of review")
        r.review_all()  # every unit current before the task starts
        r.commit("reviewed")

    def tearDown(self):
        self.repo.close()

    def build(self, owns: list[str], change, claims: list[str] | None = None) -> dict:
        r = self.repo
        r.ok("tasks", "new", "Api change", "--proposal", "invoicing", "--owns", *owns)
        if claims is not None:  # the units the task's paths claim while it builds (`units_of`)
            self.assertEqual(r.plan()["selected"][0]["units"], claims)
        r.ok("tasks", "start", "invoicing/01")
        change(r)
        r.ok("tasks", "built", "invoicing/01", "--no-tests", "fixture code; these tests are about the review rule")
        return r.meta("docs/tasks/invoicing/01-api-change.md")

    def test_a_globally_excluded_file_is_no_change_in_its_unit(self):
        def change(r):
            r.write("src/core.py", "x = 2\n")
            r.write("src/billing/generated/schema.py", "v = 2\n")
        meta = self.build(["src/core.py", "src/billing/generated/"], change, claims=["core"])
        self.assertEqual(meta["units"], ["core"])
        self.repo.review_all()
        self.assertEqual(self.repo.plan()["done"], 1)

    def test_a_unit_whose_reviewable_content_is_already_reviewed_is_not_pending(self):
        # The unit was reviewed at its final content before the task was stamped built (a person, or a
        # review run while the builder worked): the review loop never selects it again, so the task must
        # not wait for a ledger row after its build.
        def change(r):
            r.write("src/billing/invoice.py", "total = 1\n")
            r.review_all()
        meta = self.build(["src/billing/"], change)
        self.assertEqual(meta["units"], ["billing"])
        self.repo.review_all()
        self.assertEqual(self.repo.plan()["reviewPending"], [])
        self.assertEqual(self.repo.plan()["done"], 1)

    def test_a_change_to_a_lens_context_file_touches_the_unit_reviewed_against_it(self):
        # billing's first lens reads src/core.py as context: changing it makes that pair stale for the
        # review loop, so the task waits for billing too (it no longer goes in before that review).
        r = self.repo
        units = r.read_config("units")
        lens = units["units"][0]["lenses"][0]
        units["units"][0]["context"] = {lens: ["src/core.py"]}
        r.write_config("units", units)
        r.commit("billing reviewed against core")
        r.review_all()
        r.commit("reviewed")
        meta = self.build(["src/core.py"], lambda r: r.write("src/core.py", "x = 5\n"))
        self.assertEqual(meta["units"], ["billing", "core"])
        self.assertEqual(r.plan()["reviewPending"], [{"id": "invoicing/01", "pairs": [f"billing:{lens}"] + [
            f"core:{l}" for l in units["units"][1]["lenses"]]}])
        r.review_all()
        self.assertEqual(r.plan()["done"], 1)

    def test_a_file_in_two_units_touches_both(self):
        r = self.repo
        units = r.read_config("units")
        units["units"].append({"id": "everything", "include": ["src/**"], "lenses": units["units"][0]["lenses"]})
        r.write_config("units", units)
        r.commit("an overlapping unit")
        r.review_all()
        r.commit("reviewed")
        meta = self.build(["src/core.py"], lambda r: r.write("src/core.py", "x = 6\n"))
        self.assertEqual(meta["units"], ["core", "everything"])

    def test_a_baselined_content_still_waits_for_a_review(self):
        # Content accepted by `baseline`, never reviewed, doesn't count (as before).
        r = self.repo
        meta = self.build(["src/"], lambda r: r.write("src/core.py", "x = 4\n"))
        self.assertIn("core", meta["units"])
        r.ok("review", "baseline", "--reason", "test")
        self.assertEqual(r.plan()["done"], 0)


class ParallelTest(unittest.TestCase):
    def setUp(self):
        self.repo = TaskRepo()

    def tearDown(self):
        self.repo.close()

    def test_one_at_a_time_by_default_and_never_two_on_the_same_paths(self):
        r = self.repo
        r.ok("tasks", "new", "Billing", "--proposal", "invoicing", "--owns", "src/billing/")
        r.ok("tasks", "new", "Billing PDF", "--proposal", "invoicing", "--owns", "src/billing/pdf/")
        r.ok("tasks", "new", "Docs page", "--proposal", "invoicing", "--owns", "src/pages/")
        self.assertEqual([t["id"] for t in r.plan()["selected"]], ["invoicing/01"])
        plan = r.plan("--max", "3")
        self.assertEqual([t["id"] for t in plan["selected"]], ["invoicing/01", "invoicing/03"])
        self.assertIn("overlap those of invoicing/01", plan["waiting"][0]["reason"])
        r.ok("tasks", "start", "invoicing/01")
        failed = r.run("tasks", "start", "invoicing/02")
        self.assertEqual(failed.returncode, 2)
        self.assertIn("overlap those of invoicing/01", failed.stderr)

    def test_a_task_that_stands_alone_is_never_picked_beside_another(self):
        # docs/proposals/gate-speed.md §3.4: `alone: yes` (optional, no when absent) commits a task in a batch
        # of its own; `tasks new --alone` writes it, and a file without it reads as no.
        r = self.repo
        path = r.ok("tasks", "new", "Migration", "--proposal", "invoicing", "--owns", "migrations/", "--alone").strip()
        r.ok("tasks", "new", "Docs page", "--proposal", "invoicing", "--owns", "src/pages/")
        r.ok("tasks", "new", "Help page", "--proposal", "invoicing", "--owns", "src/help/")
        self.assertEqual(r.meta(path)["alone"], "yes")
        self.assertIn("alone: yes                   # yes: committed in a batch of its own", (r.root / path).read_text())
        self.assertNotIn("alone", r.meta("docs/tasks/invoicing/02-docs-page.md"))
        plan = r.plan("--max", "3")
        self.assertEqual([(t["id"], t["alone"]) for t in plan["selected"]], [("invoicing/01", True)])
        self.assertEqual([w["reason"] for w in plan["waiting"]], ["queued", "queued"])
        listed = {t["id"]: t["alone"] for t in json.loads(r.ok("tasks", "list", "--json"))}
        self.assertEqual(listed, {"invoicing/01": True, "invoicing/02": False, "invoicing/03": False})
        r.ok("tasks", "set", "invoicing/01", "draft")
        plan = r.plan("--max", "3")
        self.assertEqual([t["id"] for t in plan["selected"]], ["invoicing/02", "invoicing/03"])
        # Behind a task picked first, it waits for the next batch.
        r.ok("tasks", "new", "Seed data", "--proposal", "invoicing", "--owns", "seeds/", "--alone")
        plan = r.plan("--max", "3")
        self.assertEqual({w["id"]: w["reason"] for w in plan["waiting"]}["invoicing/04"],
                         "stands alone: waits until the open batch is committed")

    def test_an_exclusive_task_runs_alone(self):
        r = self.repo
        r.ok("tasks", "new", "Rename money type", "--proposal", "invoicing", "--owns", "src/", "--exclusive")
        r.ok("tasks", "new", "Docs page", "--proposal", "invoicing", "--owns", "docs-site/")
        plan = r.plan("--max", "3")
        self.assertEqual([t["id"] for t in plan["selected"]], ["invoicing/01"])
        self.assertIn("exclusive task runs alone", plan["waiting"][0]["reason"])

    def test_a_blocking_assumption_holds_back_its_task_until_settled_and_the_task_carries_the_answer(self):
        r = self.repo
        r.ok("tasks", "new", "Delete invoices", "--proposal", "invoicing", "--owns", "src/billing/")
        r.ok("tasks", "new", "Pages", "--proposal", "invoicing", "--owns", "src/pages/")
        r.ok("assumptions", "add", "May sent invoices be deleted?", "--proposal", "invoicing", "--blocking",
             "--task", "invoicing/01", "--option", "No, only voided", "--option", "Yes, by admins")
        plan = r.plan("--max", "2")
        self.assertEqual([t["id"] for t in plan["selected"]], ["invoicing/02"])
        self.assertIn("waits on blocking assumptions docs/assumptions/invoicing.md#a1", plan["waiting"][0]["reason"])
        text = (r.root / "docs/assumptions/invoicing.md").read_text()
        r.write("docs/assumptions/invoicing.md", text.replace("- [ ] **A1.", "- [x] **A1.").replace(
            "  - [ ] No, only voided", "  - [x] No, only voided"))
        dec = r.ok("decisions", "new", "Sent invoices are voided, never deleted", "--kind", "product", "--by", "people").strip()
        out = r.ok("assumptions", "settle", "invoicing#a1", "--decision", dec, "--people", "Ann")
        self.assertIn("task invoicing/01 builds the answer", out)  # no new task: the one held back carries it
        brief = (r.root / "docs/tasks/invoicing/01-delete-invoices.md").read_text()
        self.assertIn("May sent invoices be deleted? Answer: No, only voided (Ann,", brief)
        self.assertEqual([t["id"] for t in r.plan("--max", "2")["selected"]], ["invoicing/01", "invoicing/02"])

    def test_review_questions_recorded_before_the_checklist_still_hold_work_back(self):
        r = self.repo
        r.ok("tasks", "new", "Billing", "--proposal", "invoicing", "--owns", "src/billing/")
        r.ok("tasks", "new", "Pages", "--proposal", "invoicing", "--owns", "src/pages/")
        r.write(".claude/review/history.jsonl", json.dumps({"unit": "billing", "lens": "behaviour", "file": "src/billing/invoice.py",
                                                            "title": "Rounding?", "status": "question", "at": 1}) + "\n")
        plan = r.plan()
        self.assertEqual([t["id"] for t in plan["selected"]], ["invoicing/02"])
        self.assertIn("open review questions in billing (1)", plan["waiting"][0]["reason"])

    def test_built_warns_about_files_changed_outside_what_the_task_owns(self):
        r = self.repo
        r.ok("tasks", "new", "Billing", "--proposal", "invoicing", "--owns", "src/billing/")
        r.ok("tasks", "start", "invoicing/01")
        r.write("src/billing/x.py", "x = 1\n")
        r.write("src/other.py", "y = 1\n")
        r.write("docs/SPEC.md", (r.root / "docs/SPEC.md").read_text() + "\nmore\n")  # records are expected
        out = r.ok("tasks", "built", "invoicing/01", "--no-tests", "fixture code; these tests are about other behaviour")
        self.assertIn("outside what it owns: src/other.py", out)
        self.assertNotIn("SPEC", out)
        self.assertEqual(r.meta("docs/tasks/invoicing/01-billing.md")["units"], ["billing", "core"])

    def test_blocked_needs_a_reason_and_shows_at_session_start(self):
        r = self.repo
        r.ok("tasks", "new", "Billing", "--proposal", "invoicing", "--owns", "src/billing/")
        self.assertEqual(r.run("tasks", "set", "invoicing/01", "blocked").returncode, 2)
        r.ok("tasks", "set", "invoicing/01", "blocked", "--reason", "waits on docs/assumptions/invoicing.md#a1")
        r.git("checkout", "-q", "-b", "feature")
        r.ok("work")
        out = subprocess.run([sys.executable, str(PLUGIN / "hooks/session_hooks.py")], capture_output=True, text=True,
                             input=json.dumps({"hook_event_name": "SessionStart", "cwd": str(r.root)})).stdout
        self.assertIn("blocked: invoicing/01 (waits on docs/assumptions/invoicing.md#a1)", out)


class ReviewClaimTest(unittest.TestCase):
    """While a review run works on units, no task starts on them; a finished or dead run frees them."""

    def setUp(self):
        self.repo = TaskRepo()
        self.repo.ok("tasks", "new", "Billing", "--proposal", "invoicing", "--owns", "src/billing/")
        self.repo.ok("tasks", "new", "Pages", "--proposal", "invoicing", "--owns", "src/pages/")

    def tearDown(self):
        self.repo.close()

    def run_file(self) -> Path:
        return self.repo.root / ".claude/review/run.json"

    def test_a_running_review_holds_back_tasks_on_its_units_until_it_marks(self):
        r = self.repo
        r.ok("review", "plan", "--unit", "billing")
        plan = r.plan("--max", "2")
        self.assertEqual([t["id"] for t in plan["selected"]], ["invoicing/02"])
        self.assertIn("the review loop is working on billing", plan["waiting"][0]["reason"])
        self.assertIn("review loop is working on billing", r.run("tasks", "start", "invoicing/01").stderr)
        r.ok("review", "mark")
        self.assertIn("finished", json.loads(self.run_file().read_text()))
        self.assertEqual([t["id"] for t in r.plan("--max", "2")["selected"]], ["invoicing/01", "invoicing/02"])

    def test_a_run_that_died_frees_its_units_after_three_hours(self):
        r = self.repo
        r.ok("review", "plan", "--unit", "billing")
        run = json.loads(self.run_file().read_text())
        run["started"] -= 3 * 60 * 60 * 1000 + 1
        self.run_file().write_text(json.dumps(run))
        self.assertEqual(len(r.plan("--max", "2")["selected"]), 2)


class AcceptancePathTest(unittest.TestCase):
    """Which acceptance entries name a file `tasks built` checks; the rest are left to the review."""

    def test_entries(self):
        cases = {
            "tests/test_numbers.py": "tests/test_numbers.py",
            "tests/test_tasks.py::BuiltTest::test_x": "tests/test_tasks.py",
            "tests/test_tasks.py:12": "tests/test_tasks.py",
            "docs/SPEC.md#tasks": "docs/SPEC.md",
            "test_numbers.py": "test_numbers.py",
            "tests/billing/": "tests/billing/",
            "tests.test_tasks.BuiltTest": None,
            "tests.test_tasks.BuiltTest.test_seq_has_no_gaps": None,
            "tests.e2e.login": None,  # a dotted test name ending in a short lowercase part is not a file
            "tests.test_x.Foo.test": None,
            "SPEC.md §4": None,
            "spec rule 4.1.3": None,
            "": None,
        }
        for entry, want in cases.items():
            self.assertEqual(tasks.acceptance_path(entry), want, entry)


class BuildTimeVerificationTest(unittest.TestCase):
    """`tasks built` checks the task before marking it built: acceptance tests, tests with code, the gate."""

    def setUp(self):
        self.repo = TaskRepo()
        self.repo.ok("tasks", "new", "Numbers", "--proposal", "invoicing", "--owns", "src/billing/",
                     "--acceptance", "tests/test_numbers.py", "spec rule 4.1.3")
        self.repo.ok("tasks", "start", "invoicing/01")

    def tearDown(self):
        self.repo.close()

    def gate(self, command: str) -> None:
        project = self.repo.read_config("project")
        project["gate"] = command
        self.repo.write_config("project", project)

    def start_with_gate(self, command: str) -> None:
        """The task started again with `command` as the gate: the gate that judges a task is the one of its
        base, not one it sets itself (docs/proposals/gate-speed.md §3.8, docs/SPEC.md §6.3)."""
        self.gate(command)
        self.repo.ok("tasks", "set", "invoicing/01", "ready")
        self.repo.ok("tasks", "start", "invoicing/01")

    def built(self, *extra: str):
        return self.repo.run("tasks", "built", "invoicing/01", *extra)

    def status(self) -> str:
        return self.repo.meta("docs/tasks/invoicing/01-numbers.md")["status"]

    def test_acceptance_tests_must_exist_and_change_and_code_needs_a_test(self):
        r = self.repo
        r.write("src/billing/numbers.py", "seq = 1\n")
        out = self.built()
        self.assertEqual(out.returncode, 2)
        self.assertIn("acceptance test tests/test_numbers.py doesn't exist", out.stderr)
        self.assertIn("code changed without a test (src/billing/numbers.py)", out.stderr)
        self.assertNotIn("spec rule", out.stderr)  # not a path: left to the review
        self.assertEqual(self.status(), "building")
        r.write("tests/test_numbers.py", "def test_seq(): pass\n")
        out = self.built()
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(self.status(), "built")

    def test_an_acceptance_test_that_existed_must_change(self):
        r = self.repo
        r.write("tests/test_numbers.py", "def test_old(): pass\n")
        r.commit("an older test")
        r.ok("tasks", "set", "invoicing/01", "ready")
        r.ok("tasks", "start", "invoicing/01")
        r.write("src/billing/numbers.py", "seq = 1\n")
        r.write("tests/test_other.py", "def test_x(): pass\n")
        self.assertIn("acceptance test tests/test_numbers.py didn't change with the task", self.built().stderr)

    def test_a_failing_gate_keeps_the_task_building_and_shows_why(self):
        # The gate is set before the task starts, and the code is fixed rather than the gate: a gate the
        # task edits judges only the next task (docs/proposals/gate-speed.md §3.8, docs/SPEC.md §6.3).
        r = self.repo
        self.start_with_gate("`test -e src/billing/fixed.py || { echo 'lint: 3 problems'; exit 1; }`")  # backticks from prose are dropped
        r.write("src/billing/numbers.py", "seq = 1\n")
        r.write("tests/test_numbers.py", "def test_seq(): pass\n")
        out = self.built()
        self.assertEqual(out.returncode, 2)
        self.assertIn("the gate (`test -e src/billing/fixed.py || { echo 'lint: 3 problems'; exit 1; }`) fails", out.stderr)
        self.assertIn("lint: 3 problems", out.stderr)
        self.assertEqual(self.status(), "building")
        r.write("src/billing/fixed.py", "ok = 1\n")
        self.assertEqual(self.built().returncode, 0)

    def gates(self) -> list[dict]:
        path = self.repo.root / ".claude/review/runs.jsonl"
        rows = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
        return [g for g in rows if g.get("kind") == "gate"]

    def test_each_gate_run_is_timed_and_logged_in_the_runs_log(self):
        """docs/proposals/gate-speed.md §3.1: {kind: gate, started, seconds, passed, scope, tree}, a line of
        its own (append-only, union-merge safe), failing runs included."""
        r = self.repo
        self.start_with_gate("sleep 0.3; test -e src/billing/fixed.py")  # the gate from before the task (§3.8)
        r.write("src/billing/numbers.py", "seq = 1\n")
        r.write("tests/test_numbers.py", "def test_seq(): pass\n")
        self.assertEqual(self.built().returncode, 2)
        r.write("src/billing/fixed.py", "ok = 1\n")
        self.assertEqual(self.built().returncode, 0)
        failed, passed = self.gates()
        self.assertEqual(set(passed), {"kind", "started", "seconds", "passed", "scope", "tree", "tasks", "step"})
        self.assertEqual([(g["passed"], g["scope"], g["step"], g["tasks"]) for g in (failed, passed)],
                         [(False, "full", "verify", ["invoicing/01"]), (True, "full", "verify", ["invoicing/01"])])
        for g in (failed, passed):
            self.assertGreaterEqual(g["seconds"], 0.3)
            self.assertLess(g["seconds"], 30)
            self.assertIsInstance(g["started"], int)
        self.assertLessEqual(failed["started"], passed["started"])
        # The tree is the working tree the gate judged: the one `tasks built` records as verified.
        self.assertEqual(passed["tree"], r.meta("docs/tasks/invoicing/01-numbers.md")["built-tree"])
        # Not a loop run: no `run` id or `loop`, so the loop-run readers never take it for one.
        self.assertTrue(all("run" not in g and "loop" not in g for g in (failed, passed)))

    def test_a_gate_row(self):
        row = gate.gate_row(1_800_000_000_000, 12.345, True, "affected", "abc", ["p/01"], "commit")
        self.assertEqual(row, {"kind": "gate", "started": 1_800_000_000_000, "seconds": 12.3, "passed": True,
                               "scope": "affected", "tree": "abc", "tasks": ["p/01"], "step": "commit"})
        self.assertEqual(gate.gate_row(1, -0.5, False)["seconds"], 0.0)  # a clock that stepped back
        self.assertEqual((gate.gate_row(1, 1, True)["scope"], gate.gate_row(1, 1, True)["step"]), ("full", ""))
        for bad in ({"scope": "some"}, {"step": "review"}):
            with self.assertRaises(ValueError):
                gate.gate_row(1, 1, True, **bad)
        # The smoke command's runs are gate rows too (review records#2), but gate_run never runs one.
        self.assertEqual(gate.gate_row(1, 1, False, "smoke", "t", ["p/01"], "verify")["scope"], "smoke")
        with self.assertRaises(ValueError):
            gate.gate_run("smoke")

    def test_a_runs_log_that_cannot_be_written_never_decides_the_gate(self):
        r = self.repo
        r.write("tests/test_numbers.py", "def test_seq(): pass\n")
        (r.root / ".claude/review/runs.jsonl").mkdir()  # appending to it fails
        out = self.built()
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(self.status(), "built")

    def test_no_gate_command_is_an_error_not_a_pass(self):
        r = self.repo
        self.start_with_gate("")  # none before the task, and none in it (§3.8: the gate comes from the base)
        r.write("tests/test_numbers.py", "def test_seq(): pass\n")
        self.assertIn("no gate command", self.built().stderr)

    def test_waiving_tests_needs_a_reason_and_is_recorded(self):
        r = self.repo
        r.write("tests/test_numbers.py", "def test_seq(): pass\n")
        r.write("src/billing/numbers.py", "seq = 1\n")
        r.write("docs/SPEC.md", "spec\n")  # records never need a test
        self.assertEqual(self.built().returncode, 0)
        r.ok("tasks", "new", "Config", "--proposal", "invoicing", "--owns", "src/billing/config.py")
        r.ok("tasks", "start", "invoicing/02")
        r.write("src/billing/config.py", "RATE = 1\n")
        self.assertIn("code changed without a test", r.run("tasks", "built", "invoicing/02").stderr)
        r.ok("tasks", "built", "invoicing/02", "--no-tests", "a constant; covered by the numbers tests")
        meta = r.meta("docs/tasks/invoicing/02-config.md")
        self.assertEqual(meta["tests-waived"], "a constant; covered by the numbers tests")

    def test_strict_refuses_files_outside_what_the_task_owns(self):
        r = self.repo
        r.write("tests/test_numbers.py", "def test_seq(): pass\n")
        r.write("src/billing/numbers.py", "seq = 1\n")
        r.write("src/other.py", "x = 1\n")
        out = self.built("--strict")
        self.assertIn("changed files outside what it owns: src/other.py", out.stderr)
        self.assertIn("tests/test_numbers.py", out.stderr)  # a task lists its tests in owns too
        self.assertEqual(self.status(), "building")

    def test_strict_refuses_review_state_for_its_own_units_and_handover_files(self):
        r = self.repo
        r.write("tests/test_numbers.py", "def test_seq(): pass\n")
        r.write("src/billing/numbers.py", "seq = 1\n")
        r.write("docs/SPEC.md", "spec\n")  # records a build updates
        r.write(".agents/work/main.md", "continuation point\n")  # a person's session keeps it current meanwhile
        ledger = r.root / ".claude/review/ledger.jsonl"
        before = ledger.read_text() if ledger.exists() else ""
        r.write(".claude/review/history.jsonl", json.dumps({"unit": "core", "status": "fixed", "at": 1}) + "\n")
        # A loop running in another session logs its run meanwhile.
        r.write(".claude/review/runs.jsonl", json.dumps({"run": "review-1", "loop": "review", "agents": 3}) + "\n")
        r.write(".claude/review/ledger.jsonl", before + json.dumps({"unit": "core", "lens": "tests", "hash": "h", "at": 1}) + "\n")
        status = (r.root / ".agents/STATUS.md").read_text()
        r.write(".agents/STATUS.md", status + "a line nobody reviews\n")
        out = self.built("--strict")
        self.assertIn("changed files outside what it owns: .agents/STATUS.md", out.stderr)
        self.assertNotIn("ledger", out.stderr)  # a row for a unit the task doesn't touch: another review run
        r.write(".agents/STATUS.md", status)
        r.write(".claude/review/ledger.jsonl", before + json.dumps({"unit": "billing", "lens": "tests", "hash": "h", "at": 2}) + "\n")
        out = self.built("--strict")
        self.assertIn(".claude/review/ledger.jsonl", out.stderr)  # it would mark its own unit reviewed
        self.assertEqual(self.status(), "building")
        r.write(".claude/review/ledger.jsonl", before + "not json\n")
        self.assertIn(".claude/review/ledger.jsonl", self.built("--strict").stderr)
        r.write(".claude/review/ledger.jsonl", before)
        units_file, units = config.path("units", r.root), r.read_config("units")
        before_units = units_file.read_bytes()
        r.write_config("units", {**units, "note": "fewer lenses"})
        self.assertIn(config.rel("units", r.root), self.built("--strict").stderr)
        units_file.write_bytes(before_units)
        # Only the test outside its paths is left (this task's owns name no tests/): the records, the work
        # file, the history and the other unit's ledger row all pass.
        self.assertTrue(self.built("--strict").stderr.endswith("changed files outside what it owns: tests/test_numbers.py\n"))

    def test_dotted_test_names_and_spec_anchors_are_not_missing_files(self):
        r = self.repo
        r.write("docs/SPEC.md", "## Numbers\n")
        r.commit("spec")
        r.ok("tasks", "new", "Gaps", "--proposal", "invoicing", "--owns", "src/gaps.py", "tests/test_gaps.py",
             "--acceptance", "tests.test_gaps.GapTest", "docs/SPEC.md#numbers", "tests/test_gaps.py::GapTest")
        r.ok("tasks", "start", "invoicing/02")
        r.write("src/gaps.py", "gaps = False\n")
        r.write("tests/test_gaps.py", "class GapTest: pass\n")
        out = r.run("tasks", "built", "invoicing/02", "--strict")
        self.assertEqual(out.returncode, 0, out.stderr)  # the spec didn't change: a spec section need not

    def test_built_json_gives_the_units_it_changed(self):
        r = self.repo
        r.write("tests/test_numbers.py", "def test_seq(): pass\n")
        r.write("src/billing/numbers.py", "seq = 1\n")
        r.write("src/other.py", "x = 1\n")
        out = json.loads(r.ok("tasks", "built", "invoicing/01", "--json"))
        self.assertEqual((out["id"], out["status"], out["units"], out["outside"]),
                         ("invoicing/01", "built", ["billing", "core"], ["src/other.py", "tests/test_numbers.py"]))

    def test_project_test_globs_decide_what_counts_as_a_test(self):
        r = self.repo
        project = r.read_config("project")
        project["testGlobs"] = ["checks/**"]
        r.write_config("project", project)
        r.write("src/billing/numbers.py", "seq = 1\n")
        r.write("tests/test_numbers.py", "def test_seq(): pass\n")  # not a test by this project's globs
        self.assertIn("code changed without a test", self.built().stderr)

    def test_the_brief_asks_how_the_task_proves_it_works(self):
        text = (self.repo.root / "docs/tasks/invoicing/01-numbers.md").read_text()
        self.assertIn("## Tests", text)
        self.assertLess(text.index("## Brief"), text.index("## Tests"))
        self.assertLess(text.index("## Tests"), text.index("## Built"))


class NewFilesInUnitsTest(unittest.TestCase):
    """docs/proposals/gate-speed.md §3.7, step 9: `tasks built --strict` accepts a units.json change outside
    the task's paths when it only adds paths covering files the task added; any other change still needs
    the task to own the file, and the refusal says why."""

    def setUp(self):
        self.repo = r = TaskRepo()
        r.write("lib/old.py", "old = 1\n")
        r.commit("a file before the task")
        r.ok("tasks", "new", "Feed", "--proposal", "invoicing", "--owns", "lib/", "tests/test_feed.py",
             "--acceptance", "tests/test_feed.py")
        r.ok("tasks", "start", "invoicing/01")
        r.write("lib/feed.py", "feed = 1\n")
        r.write("lib/new/a.py", "a = 1\n")
        r.write("lib/new/b.py", "b = 1\n")
        r.write("tests/test_feed.py", "def test_feed(): pass\n")
        self.path = config.path("units", r.root)  # the file init wrote, whichever format
        self.before = self.path.read_text()
        self.data = r.read_config("units")

    def tearDown(self):
        self.repo.close()

    def units(self, change) -> None:
        data = copy.deepcopy(self.data)
        change(data)
        write_config_file(self.path, data)  # this file even once the test removed it
        with self.path.open("a") as fh:
            fh.write("\n")  # a different text whatever the format, so an unchanged value is "reformatted only"

    def unit(self, data: dict, uid: str) -> dict:
        return next(u for u in data["units"] if u["id"] == uid)

    def built(self):
        return self.repo.run("tasks", "built", "invoicing/01", "--strict")

    def accepted(self, change) -> None:
        self.units(change)
        out = self.built()
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(self.repo.meta("docs/tasks/invoicing/01-feed.md")["status"], "built")

    def refused(self, change, why: str) -> None:
        self.units(change)
        out = self.built()
        self.assertEqual(out.returncode, 2, out.stderr)
        units = config.rel("units", self.repo.root)  # the file init wrote (docs/proposals/configs-in-yaml.md §3.1)
        self.assertIn(f"changed files outside what it owns: {units}", out.stderr)
        self.assertIn(f"{units}: {why}; a task that doesn't own it may only add paths", out.stderr)
        self.assertEqual(self.repo.meta("docs/tasks/invoicing/01-feed.md")["status"], "building")

    def test_a_new_path_in_an_existing_unit(self):
        self.accepted(lambda d: self.unit(d, "core")["include"].append("lib/feed.py"))

    def test_a_new_glob_matching_only_added_files_in_an_existing_unit(self):
        self.accepted(lambda d: self.unit(d, "billing")["include"].append("lib/new/**"))

    def test_a_new_unit_made_only_of_added_files(self):
        def change(d):
            d["units"].append({"id": "lib", "include": ["lib/new/**", "lib/feed.py"], "lenses": list(d["lenses"])})
        self.accepted(change)

    def test_a_glob_that_also_matches_a_file_the_task_did_not_add(self):
        self.refused(lambda d: self.unit(d, "core")["include"].append("lib/*.py"),
                     "'lib/*.py' also covers lib/old.py, which the task didn't add")

    def test_a_path_that_matches_nothing_the_task_added(self):
        self.refused(lambda d: self.unit(d, "core")["include"].append("lib/old.py"),
                     "'lib/old.py' covers no file the task added")
        self.refused(lambda d: self.unit(d, "core")["include"].append("nowhere/**"),
                     "'nowhere/**' covers no file the task added")

    def test_removing_or_renaming_a_unit_or_a_path(self):
        self.refused(lambda d: d["units"].pop(), "it removes or renames unit 'core'")
        self.refused(lambda d: self.unit(d, "billing").update(id="money"), "it removes or renames unit 'billing'")
        def remove_path(d):
            self.unit(d, "core")["include"] = ["lib/feed.py"]
        self.refused(remove_path, "it removes 'src/**' from unit 'core'")
        self.refused(lambda d: d["units"].reverse(), "it reorders units")

    def test_changing_lenses_exclude_or_context(self):
        def lenses(d):
            self.unit(d, "core")["lenses"] = ["tests"]
            self.unit(d, "core")["include"].append("lib/feed.py")
        self.refused(lenses, "it changes 'lenses' of unit 'core'")
        self.refused(lambda d: self.unit(d, "core").update(context={"tests": ["lib/feed.py"]}),
                     "it changes 'context' of unit 'core'")
        self.refused(lambda d: self.unit(d, "core")["exclude"].append("lib/feed.py"),
                     "it changes 'exclude' of unit 'core'")
        self.refused(lambda d: d["units"].append({"id": "lib", "include": ["lib/feed.py"], "lenses": [],
                                                  "context": {"tests": ["src/**"]}}),
                     "new unit 'lib' sets context")

    def test_any_other_setting_or_no_path_added(self):
        self.refused(lambda d: d["globalExclude"].append("lib/**"), "it changes 'globalExclude'")
        self.refused(lambda d: d.update(note="x"), "it changes 'note'")
        self.refused(lambda d: None, "it adds no paths")  # reformatted only
        self.refused(lambda d: d["units"].append(dict(self.unit(d, "core"))), "two units have the same id")

    def refusal_of_text(self, text: str) -> str:
        """units_change_refusal called directly: a units.json that isn't a JSON object of well-formed units
        stops `tasks built` when review.py loads or reads it, before it reaches the check."""
        self.path.write_text(text)
        base = self.repo.meta("docs/tasks/invoicing/01-feed.md")["base"]
        with mock.patch.object(tasks.review, "ROOT", self.repo.root):
            return tasks.units_change_refusal(base, [tasks.config.rel("units")])

    def test_a_new_unit_without_a_lenses_list(self):
        # records#2: the review tooling reads every unit's lenses as a list of names.
        self.refused(lambda d: d["units"].append({"id": "lib", "include": ["lib/feed.py"]}),
                     "new unit 'lib' has no lenses list")
        self.refused(lambda d: d["units"].append({"id": "lib", "include": ["lib/feed.py"], "lenses": "security"}),
                     "new unit 'lib' has no lenses list")
        self.refused(lambda d: d["units"].append({"id": "lib", "include": ["lib/feed.py"], "lenses": [1]}),
                     "new unit 'lib' has no lenses list")

    def test_a_new_unit_with_fewer_or_other_lenses(self):
        # Assumed (records#1, docs/assumptions/gate-speed.md): a new unit has every lens units.json lists.
        every = self.data["lenses"]
        self.refused(lambda d: d["units"].append({"id": "lib", "include": ["lib/feed.py"], "lenses": []}),
                     f"new unit 'lib' leaves out lenses {', '.join(every)}")
        self.refused(lambda d: d["units"].append({"id": "lib", "include": ["lib/feed.py"], "lenses": every[:1]}),
                     f"new unit 'lib' leaves out lenses {', '.join(every[1:])}")
        self.refused(lambda d: d["units"].append({"id": "lib", "include": ["lib/feed.py"],
                                                  "lenses": [*every, "made-up"]}),
                     f"new unit 'lib' has lenses {self.path.name} doesn't list: made-up")

    def test_a_path_that_takes_an_added_file_from_the_unit_that_covered_it(self):
        # Assumed (records#1): a new file stays in the unit that covered it at the task's base.
        r = self.repo
        r.ok("tasks", "new", "Src", "--proposal", "invoicing", "--owns", "src/new/", "tests/test_feed.py",
             "--acceptance", "tests/test_feed.py")
        r.ok("tasks", "set", "invoicing/01", "dropped")
        r.ok("tasks", "start", "invoicing/02")
        r.write("src/new/c.py", "c = 1\n")
        r.write("tests/test_feed.py", "def test_feed(): assert True\n")
        every = self.data["lenses"]
        for change, why in [
            (lambda d: d["units"].insert(0, {"id": "new", "include": ["src/new/**"], "lenses": list(every)}),
             "'new' takes src/new/c.py from unit 'core'"),
            (lambda d: self.unit(d, "billing")["include"].append("src/new/**"),
             "'billing' takes src/new/c.py from unit 'core'"),
        ]:
            self.units(change)
            out = r.run("tasks", "built", "invoicing/02", "--strict")
            self.assertEqual(out.returncode, 2, out.stderr)
            self.assertIn(f"{config.rel('units', r.root)}: {why}; a task that doesn't own it", out.stderr)
            self.assertEqual(r.meta("docs/tasks/invoicing/02-src.md")["status"], "building")

    def test_units_json_that_does_not_parse_as_units(self):
        # records#3: the parser's refusals over malformed files, named in the format of the file init wrote
        # (docs/proposals/configs-in-yaml.md §3.1).
        is_json = self.path.suffix == ".json"
        self.assertEqual(self.refusal_of_text("{"), f"it isn't valid {'JSON' if is_json else 'YAML'}")
        self.assertEqual(self.refusal_of_text("[]"), f"it isn't a {'JSON object' if is_json else 'YAML mapping'}")
        self.assertEqual(self.refusal_of_text(self.before), "it adds no paths")
        def changed(change) -> str:
            data = copy.deepcopy(self.data)
            change(data)
            return self.refusal_of_text(json.dumps(data) if is_json else yamlconf.dumps(data))
        self.assertEqual(changed(lambda d: d["units"].append({"id": "lib", "lenses": list(d["lenses"])})),
                         "its units aren't a list of units with an id and include paths")
        self.assertEqual(changed(lambda d: d.update(units={"core": {}})),
                         "its units aren't a list of units with an id and include paths")
        self.assertEqual(changed(lambda d: self.unit(d, "core")["include"].append(1)),
                         "it adds a path that isn't a string")

    def test_units_json_created_by_the_task(self):
        r = self.repo
        r.ok("tasks", "set", "invoicing/01", "dropped")
        self.path.unlink()
        r.commit("no units.json")
        r.ok("tasks", "new", "Again", "--proposal", "invoicing", "--owns", "lib/", "tests/test_feed.py",
             "--acceptance", "tests/test_feed.py")
        r.ok("tasks", "start", "invoicing/02")
        r.write("tests/test_feed.py", "def test_feed(): assert True\n")
        self.units(lambda d: self.unit(d, "core")["include"].append("lib/feed.py"))
        out = r.run("tasks", "built", "invoicing/02", "--strict")
        self.assertEqual(out.returncode, 2, out.stderr)
        self.assertIn(f"{config.rel('units', r.root)}: it is new; a task that doesn't own it", out.stderr)

    def test_a_task_that_owns_units_json_may_change_it_as_it_likes(self):
        r = self.repo
        r.ok("tasks", "new", "Units", "--proposal", "invoicing", "--owns", "lib/", "tests/test_feed.py",
             ".claude/review/units.json", "--acceptance", "tests/test_feed.py")
        r.ok("tasks", "set", "invoicing/01", "dropped")
        r.ok("tasks", "start", "invoicing/02")
        r.write("tests/test_feed.py", "def test_feed(): assert True\n")
        self.units(lambda d: (d["units"].reverse(), d.update(note="x"), self.unit(d, "core")["include"].append("lib/*.py")))
        out = r.run("tasks", "built", "invoicing/02", "--strict")
        self.assertEqual(out.returncode, 0, out.stderr)


class TasksCoverTheirFilesTest(unittest.TestCase):
    """docs/proposals/tasks-cover-their-files.md §3.4 (task 02): `tasks built` puts the files a task added
    that no unit covers into a unit (`discipline review cover`'s rule) before the checks and the gate, so
    the gate's coverage check (`discipline check`, the gate here) passes with no person involved; where the
    rule can't choose, it fails naming the command. Units name their files one by one, as this
    repository's do, so a new file is covered by nothing until it is added."""

    TASK = "docs/tasks/invoicing/01-feed.md"

    def setUp(self):
        self.repo = r = TaskRepo()
        units = r.read_config("units")
        lenses = list(units["lenses"])
        units["roots"] = ["src/", "tests/"]
        units["units"] = [{"id": "records", "include": ["src/pkg/a.py", "src/pkg/b.py", "tests/test_a.py", "tests/test_b.py"],
                           "lenses": lenses},
                          {"id": "cli", "include": ["src/pkg/c.py", "tests/test_c.py", "src/billing/**"], "lenses": lenses},
                          {"id": "core", "include": ["src/a.py", "src/b.py"], "lenses": lenses}]  # Repo's own files
        r.write_config("units", units)
        for rel in ("src/pkg/a.py", "src/pkg/b.py", "src/pkg/c.py", "tests/test_a.py", "tests/test_b.py", "tests/test_c.py"):
            r.write(rel, "x = 1\n")
        project = r.read_config("project")
        project["gate"] = f"{shlex.quote(DISCIPLINE)} check"  # fails on files no unit covers, as the stops did
        r.write_config("project", project)
        r.commit("files in units by path, and a gate that checks coverage")
        self.units_file = config.path("units", r.root)

    def tearDown(self):
        self.repo.close()

    def start(self, *owns: str) -> None:
        self.repo.ok("tasks", "new", "Feed", "--proposal", "invoicing", "--owns", *owns, "--acceptance", "tests/test_feed.py")
        self.repo.ok("tasks", "start", "invoicing/01")

    def built(self, *extra: str) -> subprocess.CompletedProcess:
        return self.repo.run("tasks", "built", "invoicing/01", "--strict", *extra)

    def test_the_configs_in_yaml_01_shape_is_covered_and_verified_with_no_person(self):
        """Regression (runs wf_e821512e-7cf, wf_fe326a16-3d0): a new module, its test and a new folder of
        test cases stopped the loop, the gate failing on them and the units file outside the task."""
        r = self.repo
        self.start("src/pkg/feed.py", "tests/test_feed.py", "tests/cases/")
        r.write("src/pkg/feed.py", "feed = 1\n")
        r.write("tests/test_feed.py", "def test_feed(): pass\n")
        r.write("tests/cases/one.yaml", "a: 1\n")
        r.write("tests/cases/deep/two.yaml", "b: 2\n")
        before = self.units_file.read_text()
        out = self.built("--json")
        self.assertEqual(out.returncode, 0, out.stderr)
        result = json.loads(out.stdout)
        self.assertEqual(result["status"], "built")
        self.assertEqual([(c["path"], c["unit"], c["include"]) for c in result["covered"]],
                         [("src/pkg/feed.py", "records", "src/pkg/feed.py"),
                          ("tests/cases/deep/two.yaml", "records", "tests/cases/**"),
                          ("tests/cases/one.yaml", "records", "tests/cases/**"),
                          ("tests/test_feed.py", "records", "tests/test_feed.py")])
        self.assertIn("2 of 3 covered files in src/pkg/ are in records", result["covered"][0]["why"])
        self.assertEqual(result["outside"], [])  # the units file is review state, not reported as outside
        units = r.read_config("units")["units"]
        self.assertEqual(units[0]["include"][4:], ["src/pkg/feed.py", "tests/cases/**", "tests/test_feed.py"])
        self.assertEqual(units[1]["include"], ["src/pkg/c.py", "tests/test_c.py", "src/billing/**"])
        self.assertNotEqual(self.units_file.read_text(), before)  # edited in place (bytes kept: test_review's cover tests)
        self.assertEqual(r.run("check").returncode, 0)
        # Its Built section says what was added, for whoever reads the task.
        body = (r.root / self.TASK).read_text()
        built_section = body.split("## Built", 1)[1]
        self.assertIn("`src/pkg/feed.py` added to review unit records as `src/pkg/feed.py` (2 of 3 covered files in "
                      "src/pkg/ are in records; by `discipline tasks built`)", built_section)
        self.assertIn("`tests/cases/one.yaml` added to review unit records as `tests/cases/**`", built_section)
        # The units change is part of the tree it verified.
        tree = r.meta(self.TASK)["built-tree"]
        self.assertIn("tests/cases/**", r.git("show", f"{tree}:{config.rel('units', r.root)}"))

    def test_the_text_output_names_each_path_and_the_change_passes_units_change_refusal(self):
        r = self.repo
        self.start("src/pkg/", "tests/test_feed.py")
        r.write("src/pkg/feed.py", "feed = 1\n")
        r.write("tests/test_feed.py", "def test_feed(): pass\n")
        out = self.built()
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("src/pkg/feed.py: added to review unit records as src/pkg/feed.py (2 of 3 covered files in "
                      "src/pkg/ are in records)\n", out.stdout)
        self.assertIn("tests/test_feed.py: added to review unit records as tests/test_feed.py", out.stdout)
        base = r.meta(self.TASK)["base"]
        with mock.patch.object(tasks.review, "ROOT", r.root):
            changed = ["src/pkg/feed.py", "tests/test_feed.py", config.rel("units", r.root)]
            self.assertEqual(tasks.units_change_refusal(base, changed), "")

    def test_without_strict_too(self):
        r = self.repo
        self.start("src/pkg/", "tests/test_feed.py")
        r.write("src/pkg/feed.py", "feed = 1\n")
        r.write("tests/test_feed.py", "def test_feed(): pass\n")
        out = r.run("tasks", "built", "invoicing/01")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("src/pkg/feed.py", r.read_config("units")["units"][0]["include"])

    def test_nothing_to_cover_leaves_the_units_and_the_built_section_alone(self):
        r = self.repo
        units = r.read_config("units")
        units["units"][1]["include"].append("tests/test_feed.py")  # named before the file exists
        r.write_config("units", units)
        r.commit("the test's path in a unit")
        self.start("src/billing/", "tests/")
        r.write("src/billing/feed.py", "feed = 1\n")  # under src/billing/**
        r.write("tests/test_c.py", "x = 2\n")  # changed, not added
        r.write("tests/test_feed.py", "def test_feed(): pass\n")
        before = self.units_file.read_bytes()
        out = self.built("--json")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(json.loads(out.stdout)["covered"], [])
        self.assertEqual(self.units_file.read_bytes(), before)
        self.assertNotIn("added to review unit", (r.root / self.TASK).read_text())

    def test_a_new_file_with_no_clear_unit_fails_naming_the_command_then_passes_once_it_runs(self):
        r = self.repo
        units = r.read_config("units")
        units["units"][1]["include"].append("src/pkg/d.py")
        r.write_config("units", units)
        r.write("src/pkg/d.py", "d = 1\n")
        r.commit("a tie in src/pkg/: two files each")
        self.start("src/pkg/feed.py", "tests/test_feed.py")
        r.write("src/pkg/feed.py", "feed = 1\n")
        r.write("tests/test_feed.py", "def test_feed(): pass\n")
        out = self.built()
        self.assertEqual(out.returncode, 2, out.stderr)
        self.assertIn("no review unit could be chosen for files it added", out.stderr)
        self.assertIn("src/pkg/feed.py: a tie in src/pkg/", out.stderr)
        self.assertIn("(candidates: records, cli); run `discipline review cover src/pkg/feed.py --unit <records|cli>`",
                      out.stderr)
        self.assertIn("(added meanwhile: tests/test_feed.py to records)", out.stderr)  # the file the rule could place
        self.assertEqual(r.meta(self.TASK)["status"], "building")
        # The repairer runs the command it names (the guard allows it: test_guard), and verification passes.
        r.ok("review", "cover", "src/pkg/feed.py", "--unit", "cli")
        out = self.built("--json")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(json.loads(out.stdout)["covered"], [])  # nothing left to cover
        self.assertEqual(r.meta(self.TASK)["status"], "built")
        self.assertIn("src/pkg/feed.py", r.read_config("units")["units"][1]["include"])

    def test_a_units_file_in_the_older_json_format_is_covered_too(self):
        r = self.repo
        if self.units_file.suffix != ".json":
            data = r.read_config("units")
            self.units_file.unlink()
            self.units_file = r.root / ".claude/review/units.json"
            self.units_file.write_text(json.dumps(data, indent=2) + "\n")
            r.commit("units in the older JSON")
        self.start("src/pkg/feed.py", "tests/test_feed.py")
        r.write("src/pkg/feed.py", "feed = 1\n")
        r.write("tests/test_feed.py", "def test_feed(): pass\n")
        out = self.built()
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("src/pkg/feed.py", json.loads(self.units_file.read_text())["units"][0]["include"])


class WithBuiltTest(unittest.TestCase):
    """`tasks.with_built`: bullets at the end of a task file's Built section, which `append_built` writes."""

    def test_a_file_without_a_built_section_gets_one_at_the_end(self):
        self.assertEqual(tasks.with_built("# T\n\nbody\n\n", ["b"]), "# T\n\nbody\n\n## Built\n\n- b\n")
        self.assertEqual(tasks.with_built("", ["b"]), "## Built\n\n- b\n")

    def test_an_empty_built_section_gets_the_bullets_after_one_blank_line(self):
        self.assertEqual(tasks.with_built("x\n## Built\n", ["b", "c"]), "x\n## Built\n\n- b\n- c\n")
        self.assertEqual(tasks.with_built("x\n## Built\n\n\n", ["b"]), "x\n## Built\n\n- b\n")

    def test_the_bullets_go_before_a_section_after_built(self):
        self.assertEqual(tasks.with_built("x\n## Built\n\n- a\n\n## Notes\n\nn\n", ["b"]),
                         "x\n## Built\n\n- a\n\n- b\n\n## Notes\n\nn\n")

    def test_headings_inside_code_blocks_are_not_sections(self):
        fenced = "x\n## Built\n\n```\n## not\n```\n"
        self.assertEqual(tasks.with_built(fenced, ["b"]), fenced + "\n- b\n")
        # a "## Built" inside a code block above the real one is not it either
        text = "x\n~~~\n## Built\n~~~\n\n## Built\n\n- a\n"
        self.assertEqual(tasks.with_built(text, ["b"]), text + "\n- b\n")

    def test_the_fence_pattern_is_the_one_the_proposals_use(self):
        # Review finding open#1: tasks and proposals each had a copy of the fence pattern, so a fix to one
        # would make `append_built` and `proposals return` disagree on where a section is. One pattern now.
        from discipline import proposals  # noqa: PLC0415
        self.assertFalse(hasattr(tasks, "_FENCE"))
        self.assertFalse(hasattr(proposals, "_FENCE"))
        for line in ("```", "~~~", "  ```python", "\t~~~"):
            self.assertTrue(frontmatter.FENCE.match(line), line)
        for line in ("`` x", "text ```", "~~ x"):
            self.assertIsNone(frontmatter.FENCE.match(line), line)

    def test_crlf_files_keep_their_line_endings_and_their_one_section(self):
        self.assertEqual(tasks.with_built("x\r\n## Built\r\n\r\n- a\r\n", ["b"]), "x\r\n## Built\r\n\r\n- a\r\n\r\n- b\r\n")

    def test_a_last_line_without_a_newline(self):
        self.assertEqual(tasks.with_built("x\n## Built\n\n- a", ["b"]), "x\n## Built\n\n- a\n\n- b\n")

    def test_a_round_trip_through_the_parser_reads_every_bullet(self):
        text = tasks.with_built(tasks.with_built("x\n## Built\n\n```\n## not\n```\n## After\n", ["b"]), ["c"])
        self.assertEqual(text.count("## Built"), 1)
        built = text.split("## Built", 1)[1].split("## After", 1)[0]
        self.assertIn("- b\n\n- c\n", built)
        self.assertTrue(text.endswith("\n## After\n"))


class GateTest(unittest.TestCase):
    def setUp(self):
        self.repo = TaskRepo()

    def tearDown(self):
        self.repo.close()

    def check(self) -> dict:
        return json.loads(self.repo.run("check", "--json").stdout)

    def test_new_tasks_pass_the_gate(self):
        r = self.repo
        r.ok("tasks", "new", "Billing", "--proposal", "invoicing", "--owns", "src/billing/")
        out = self.check()
        self.assertFalse([p for p in out["problems"] if p.startswith("tasks")], out["problems"])

    def test_the_gate_catches_broken_tasks(self):
        r = self.repo
        a = r.ok("tasks", "new", "A", "--proposal", "invoicing", "--owns", "src/a/").strip()
        b = r.ok("tasks", "new", "B", "--proposal", "invoicing", "--owns", "src/b/", "--depends-on", "invoicing/01").strip()
        text = (r.root / a).read_text().replace("depends-on: []", "depends-on: [invoicing/02]")
        r.write(a, text)
        r.write(b, (r.root / b).read_text().replace("status: ready", "status: finished"))
        r.write("docs/tasks/invoicing/03-c.md", "---\ntitle: C\nproposal: docs/proposals/gone.md\nstatus: ready\nowns: []\n"
                "depends-on: [invoicing/09]\n---\n")
        r.write("docs/tasks/loose.md", "x")
        problems = "\n".join(self.check()["problems"])
        self.assertIn("cycle: invoicing/01 → invoicing/02 → invoicing/01", problems)
        self.assertIn("status must be one of", problems)
        self.assertIn("proposal docs/proposals/gone.md doesn't exist", problems)
        self.assertIn("a ready task names what it owns", problems)
        self.assertIn("depends on tasks that don't exist: invoicing/09", problems)
        self.assertIn("folder named after their proposal: loose.md", problems)

    def test_a_proposal_whose_tasks_are_all_done_is_a_warning(self):
        r = self.repo
        r.ok("tasks", "new", "Billing", "--proposal", "invoicing", "--owns", "src/billing/")
        r.ok("tasks", "start", "invoicing/01")
        r.write("src/billing/x.py", "x = 1\n")
        r.ok("tasks", "built", "invoicing/01", "--no-tests", "fixture code; these tests are about other behaviour")
        r.review_all()
        warns = "\n".join(self.check()["warnings"])
        self.assertIn("every task is done; set its status to `built`", warns)

    def test_search_finds_tasks(self):
        r = self.repo
        r.ok("tasks", "new", "Invoice numbering", "--proposal", "invoicing", "--owns", "src/billing/")
        self.assertIn("task (ready)  docs/tasks/invoicing/01-invoice-numbering.md", r.ok("decisions", "search", "numbering"))


class AssumptionTest(unittest.TestCase):
    def setUp(self):
        self.repo = TaskRepo()

    def tearDown(self):
        self.repo.close()

    def add(self, *extra: str) -> str:
        out = self.repo.ok("assumptions", "add", "Do credit notes keep the invoice's number?", "--proposal", "invoicing",
                           "--option", "Keep the invoice's number", "--option", "Their own sequence",
                           "--task", "invoicing/02", "--where", "src/billing/credit.py",
                           "--context", "Spec 4.2 doesn't say whether a credit note is a document of its own.", *extra)
        return out.splitlines()[0]

    def checklist(self) -> str:
        return (self.repo.root / "docs/assumptions/invoicing.md").read_text()

    def tick(self, old: str, new: str) -> None:
        text = self.checklist()
        self.assertIn(old, text)
        self.repo.write("docs/assumptions/invoicing.md", text.replace(old, new, 1))

    def items(self) -> list:
        return json.loads(self.repo.ok("assumptions", "list", "--json"))

    def test_an_assumption_is_a_checklist_item_with_the_built_option_ticked(self):
        r = self.repo
        self.assertEqual(self.add(), "docs/assumptions/invoicing.md#a1")
        text = self.checklist()
        self.assertIn("# Assumptions: Invoicing", text)
        self.assertIn("- [ ] **A1. Do credit notes keep the invoice's number?** — built (task invoicing/02 · src/billing/credit.py)", text)
        self.assertIn("  - [x] Keep the invoice's number _(recommended, built)_", text)
        self.assertIn("  - [ ] Their own sequence\n  - [ ] Other:", text)
        self.assertLess(text.index("A1."), text.index("## Settled"))
        self.assertEqual(self.items()[0]["state"], "open")
        warns = "\n".join(json.loads(r.run("check", "--json").stdout)["warnings"])
        self.assertIn("1 assumptions open for a person", warns)
        self.assertEqual(self.add().strip(), "docs/assumptions/invoicing.md#a2")

    def test_ticking_the_question_confirms_and_settling_records_who_from_git(self):
        r = self.repo
        self.add()
        r.write("docs/SPEC.md", (r.root / "docs/SPEC.md").read_text()
                + "\nCredit notes keep it (assumed 2026-12-01, not confirmed; docs/assumptions/invoicing.md#a1).\n")
        dec = r.ok("decisions", "new", "Credit notes keep the invoice number", "--kind", "product", "--by", "people",
                   "--people", "t").strip()
        self.assertEqual(r.run("assumptions", "settle", "invoicing#a1", "--decision", dec).returncode, 2)  # not answered
        self.tick("- [ ] **A1.", "- [x] **A1.")
        self.assertEqual(self.items()[0]["state"], "confirmed")
        failed = r.run("assumptions", "settle", "invoicing#a1", "--decision", dec)
        self.assertIn("isn't committed yet", failed.stderr)  # who answered comes from git
        r.commit("answered")
        out = r.ok("assumptions", "settle", "invoicing#a1", "--decision", dec)
        self.assertIn("settled docs/assumptions/invoicing.md#a1: Keep the invoice's number (t)", out)
        self.assertIn("remove its marker: docs/SPEC.md:", out)
        text = self.checklist()
        self.assertNotIn("**A1.", text)
        self.assertRegex(text, r"## Settled\n\n- A1\. Do credit notes keep the invoice's number\? → Keep the invoice's number "
                               r"\(t, \d{4}-\d{2}-\d{2}\) → docs/decisions/")
        warns = "\n".join(json.loads(r.run("check", "--json").stdout)["warnings"])
        self.assertIn("spec markers naming assumptions that are settled or missing", warns)
        self.assertEqual(self.add().strip(), "docs/assumptions/invoicing.md#a2")  # numbers are never reused

    def test_another_option_asks_for_a_change(self):
        r = self.repo
        self.add()
        self.tick("- [ ] **A1.", "- [x] **A1.")
        self.tick("  - [x] Keep", "  - [ ] Keep")
        self.tick("  - [ ] Their own", "  - [x] Their own")
        self.assertEqual((self.items()[0]["state"], self.items()[0]["answer"]), ("changed", "Their own sequence"))
        dec = r.ok("decisions", "new", "Credit notes numbered on their own", "--kind", "product", "--by", "people").strip()
        self.assertIn("--owns", r.run("assumptions", "settle", "invoicing#a1", "--decision", dec, "--people", "Ann").stderr)
        r.write("docs/proposals/invoicing.md", PROPOSAL.format(status="built"))  # the answer approves the work by itself
        out = r.ok("assumptions", "settle", "invoicing#a1", "--decision", dec, "--people", "Ann", "--owns", "src/billing/credit/")
        self.assertIn("task invoicing/01 builds the answer", out)
        self.assertIn("(changed from what was built) (Ann,", self.checklist())
        made = next((r.root / "docs/tasks/invoicing").glob("01-change-*.md"))
        task = r.meta(made.relative_to(r.root).as_posix())
        self.assertEqual((task["status"], task["from"], task["owns"]), ("ready", "docs/assumptions/invoicing.md#a1", ["src/billing/credit/"]))
        self.assertEqual([t["id"] for t in r.plan()["selected"]], ["invoicing/01"])
        r.ok("tasks", "start", "invoicing/01")
        self.assertIn("status: building", (r.root / "docs/proposals/invoicing.md").read_text())

    def test_other_can_link_to_more_or_ask_to_discuss_in_chat(self):
        r = self.repo
        self.add()
        self.tick("- [ ] **A1.", "- [x] **A1.")
        self.tick("  - [x] Keep", "  - [ ] Keep")
        self.tick("  - [ ] Other:", "  - [x] Other: see [the note](docs/notes/credit-notes.md)")
        self.assertEqual((self.items()[0]["state"], self.items()[0]["link"]), ("changed", "docs/notes/credit-notes.md"))
        self.tick("  - [x] Other: see [the note](docs/notes/credit-notes.md)", "  - [x] Other: let's discuss this in chat")
        self.assertEqual(self.items()[0]["state"], "discuss")
        self.assertIn("DISCUSS in chat", r.ok("assumptions"))
        dec = r.ok("decisions", "new", "X", "--kind", "product", "--by", "people").strip()
        self.assertIn("discuss it", r.run("assumptions", "settle", "invoicing#a1", "--decision", dec, "--people", "A").stderr)
        r.git("checkout", "-q", "-b", "feature")
        r.ok("work")
        out = subprocess.run([sys.executable, str(PLUGIN / "hooks/session_hooks.py")], capture_output=True, text=True,
                             input=json.dumps({"hook_event_name": "SessionStart", "cwd": str(r.root)})).stdout
        self.assertIn("1 assumptions the user asked to DISCUSS IN CHAT", out)

    def test_an_unclear_answer_is_a_warning(self):
        r = self.repo
        self.add()
        self.tick("- [ ] **A1.", "- [x] **A1.")
        self.tick("  - [ ] Their own", "  - [x] Their own")
        self.tick("  - [ ] Other:", "  - [x] Other: or no numbers at all")
        # Two options besides the built one: which did they mean? (The built tick left next to one other
        # option is an answer since docs/assumptions/general.md A1, 2026-12-01.)
        self.assertEqual(self.items()[0]["state"], "unclear")
        warns = "\n".join(json.loads(r.run("check", "--json").stdout)["warnings"])
        self.assertIn("ticked without exactly one option: docs/assumptions/invoicing.md#a1", warns)

    def test_review_questions_are_listed_under_the_proposal_that_built_the_unit(self):
        r = self.repo
        r.ok("tasks", "new", "Billing", "--proposal", "invoicing", "--owns", "src/billing/")
        r.ok("tasks", "new", "Pages", "--proposal", "invoicing", "--owns", "src/pages/")
        r.ok("tasks", "start", "invoicing/01")
        r.write("src/billing/numbers.py", "seq = 1\n")
        r.ok("tasks", "built", "invoicing/01", "--no-tests", "fixture code; these tests are about other behaviour")
        rows = [{"unit": "billing", "lens": "behaviour", "file": "src/billing/numbers.py", "line": 1, "title": "Gaps in numbers?",
                 "status": "assumed", "scenario": "spec silent on gaps", "fix": "allow gaps", "options": ["allow gaps", "no gaps"]},
                {"unit": "billing", "lens": "behaviour", "file": "src/billing/invoice.py", "title": "Delete sent invoices?",
                 "status": "question", "blocking": True, "scenario": "deleting is final", "fix": "void only",
                 "options": ["void only", "delete"]},
                {"unit": "core", "lens": "behaviour", "file": "src/a.py", "title": "Default page size?",
                 "status": "question", "blocking": False, "scenario": "unspecified", "fix": "50", "options": ["50", "100"]}]
        q = r.root / "q.json"
        q.write_text(json.dumps(rows))
        out = r.ok("review", "record", str(q))
        self.assertIn("listed 3 for people", out)
        text = self.checklist()
        self.assertIn("**A1. Gaps in numbers?** — built (src/billing/numbers.py:1)", text)
        self.assertIn("  - [x] allow gaps _(recommended, built)_\n  - [ ] no gaps", text)
        self.assertIn("**A2. Delete sent invoices?** — **blocking**: nothing built", text)
        self.assertIn("- [ ] **A1. Default page size?** — nothing built", (r.root / "docs/assumptions/general.md").read_text())
        q.write_text(json.dumps(rows))
        self.assertNotIn("listed", r.ok("review", "record", str(q)))  # a question is listed once
        # The blocking question holds back billing work; the one built on, and the other, don't.
        r.review_all()
        r.ok("tasks", "new", "More billing", "--proposal", "invoicing", "--owns", "src/billing/more/")
        plan = r.plan("--max", "3")
        self.assertEqual([t["id"] for t in plan["selected"]], ["invoicing/02"])
        self.assertIn("waits on blocking assumptions docs/assumptions/invoicing.md#a2", plan["waiting"][0]["reason"])
        # Settling it closes the review question too, and the answer becomes a task as it would from a build.
        self.tick("- [ ] **A2.", "- [x] **A2.")
        self.tick("  - [ ] void only _(recommended)_", "  - [x] void only _(recommended)_")
        dec = r.ok("decisions", "new", "Sent invoices are voided", "--kind", "product", "--by", "people").strip()
        out = r.ok("assumptions", "settle", "invoicing#a2", "--decision", dec, "--people", "Ann", "--owns", "src/billing/void/")
        self.assertIn("task invoicing/04 builds the answer", out)
        self.assertNotIn("Delete sent invoices?", r.ok("review", "questions"))
        self.assertEqual([t["id"] for t in r.plan("--max", "4")["selected"]], ["invoicing/02", "invoicing/03", "invoicing/04"])

    def test_decisions_have_no_assumed_kind_and_can_supersede(self):
        r = self.repo
        self.assertEqual(r.run("decisions", "new", "X", "--assumed").returncode, 2)
        old = r.ok("decisions", "new", "Credit notes keep the number", "--kind", "product", "--by", "people", "--people", "Ann").strip()
        out = r.ok("decisions", "new", "Credit notes get their own numbers", "--kind", "product", "--by", "people",
                   "--people", "Ann", "--supersedes", Path(old).name)
        self.assertEqual(r.meta(old)["superseded-by"], Path(out.strip().splitlines()[-1]).name)
        agent = r.ok("decisions", "new", "Y", "--kind", "product", "--by", "agent").strip()
        r.ok("decisions", "confirm", Path(agent).name, "--people", "Bob")
        self.assertEqual(r.meta(agent)["decided-by"], "together")


class UnorderedOverlapTest(unittest.TestCase):
    """docs/proposals/tasks-cover-their-files.md §3.7, task 03: tasks of one proposal that own the same path
    must be ordered (the configs-in-yaml/03 and /04 gap: both owned a test file, with no order)."""

    def task(self, tid: str, owns, deps=(), status="ready", proposal="") -> tasks.Task:
        name = tid.split("/")[0]
        return tasks.Task(tid, Path(f"docs/tasks/{tid}.md"), proposal=proposal or f"docs/proposals/{name}.md",
                          status=status, owns=list(owns), depends_on=list(deps))

    def pairs(self, *ts: tasks.Task) -> list[tuple[str, str, str]]:
        return [(a.id, b.id, path) for a, b, path in tasks.unordered_overlaps(list(ts), rows=[])]

    def test_two_unordered_tasks_owning_the_same_path_are_reported(self):
        self.assertEqual(self.pairs(self.task("p/01", ["tests/test_x.py", "src/a.py"]), self.task("p/02", ["tests/test_x.py"])),
                         [("p/01", "p/02", "tests/test_x.py")])

    def test_a_parent_folder_of_the_others_path_is_reported_with_the_narrower_path(self):
        self.assertEqual(self.pairs(self.task("p/01", ["src/"]), self.task("p/02", ["src/billing/x.py"])),
                         [("p/01", "p/02", "src/billing/x.py")])
        self.assertEqual(self.pairs(self.task("p/01", ["src/billing/x.py"]), self.task("p/02", ["src/**"])),
                         [("p/01", "p/02", "src/billing/x.py")])
        self.assertEqual(self.pairs(self.task("p/01", ["src/bill"]), self.task("p/02", ["src/billing/"])), [])  # siblings

    def test_a_direct_dependency_and_order_through_a_third_task_count_as_order(self):
        self.assertEqual(self.pairs(self.task("p/01", ["src/a.py"]), self.task("p/02", ["src/a.py"], deps=["p/01"])), [])
        self.assertEqual(self.pairs(self.task("p/01", ["src/a.py"], deps=["p/02"]), self.task("p/02", ["src/a.py"])), [])
        third = (self.task("p/01", ["src/a.py"]), self.task("p/02", ["src/b.py"], deps=["p/01"]),
                 self.task("p/03", ["src/a.py"], deps=["p/02"]))
        self.assertEqual(self.pairs(*third), [])
        # a dropped task in between still orders them: the order is in the files, whatever its status
        self.assertEqual(self.pairs(third[0], self.task("p/02", ["src/b.py"], deps=["p/01"], status="dropped"), third[2]), [])
        # a dependency on a task that doesn't exist, or a cycle, orders nothing else and doesn't hang
        self.assertEqual(self.pairs(self.task("p/01", ["src/a.py"], deps=["p/09"]), self.task("p/02", ["src/a.py"], deps=["p/03"]),
                                    self.task("p/03", ["src/c.py"], deps=["p/02"])), [("p/01", "p/02", "src/a.py")])

    def test_dropped_tasks_tasks_of_other_proposals_and_broken_files_are_not_reported(self):
        self.assertEqual(self.pairs(self.task("p/01", ["src/a.py"], status="dropped"), self.task("p/02", ["src/a.py"])), [])
        self.assertEqual(self.pairs(self.task("p/01", ["src/a.py"]), self.task("q/01", ["src/a.py"])), [])
        broken = self.task("p/01", ["src/a.py"])
        broken.error = "front matter doesn't read"
        self.assertEqual(self.pairs(broken, self.task("p/02", ["src/a.py"])), [])

    def test_drafts_and_building_tasks_are_unfinished(self):
        self.assertEqual(len(self.pairs(self.task("p/01", ["src/a.py"], status="draft"), self.task("p/02", ["src/a.py"], status="building"))), 1)

    def test_a_config_files_two_names_count_as_one_path(self):
        self.assertEqual(self.pairs(self.task("p/01", [".claude/review/units.yaml"]), self.task("p/02", [".claude/review/units.json"])),
                         [("p/01", "p/02", ".claude/review/units.json")])

    def test_the_problem_names_both_tasks_the_path_and_the_fix(self):
        a, b = self.task("p/01", ["src/a.py"]), self.task("p/02", ["src/a.py"])
        self.assertEqual(tasks.overlap_problem(a, b, "src/a.py"),
                         "tasks p/01 and p/02 of one proposal both own src/a.py with no order between them: "
                         "add `depends-on: [p/01]` to docs/tasks/p/02.md (or the other way round)")

    def test_shared_path_agrees_with_overlaps(self):
        paths = ["src/", "src/a.py", "src/a.pyc", "src/*.py", "src/b/**", "src/b/c.py", "docs/", "*", "",
                 ".claude/review/units.json", ".claude/review/units.yaml", ".claude/review/"]
        for x in paths:
            for y in paths:
                found = tasks.shared_path([x], [y])
                self.assertEqual(bool(found), tasks.overlaps([x], [y]), (x, y))
                self.assertIn(found, ("", x, y), (x, y))


class UnorderedOverlapCheckTest(unittest.TestCase):
    """The same rule through `discipline check`, in a real repository: done tasks are left out."""

    def setUp(self):
        self.repo = TaskRepo()

    def tearDown(self):
        self.repo.close()

    def problems(self) -> list[str]:
        out = json.loads(self.repo.run("check", "--json").stdout)
        return [p for p in out["problems"] if "no order between them" in p]

    def test_check_reports_an_unordered_pair_and_stops_once_it_is_ordered(self):
        r = self.repo
        r.ok("tasks", "new", "A", "--proposal", "invoicing", "--owns", "src/billing/")
        b = r.ok("tasks", "new", "B", "--proposal", "invoicing", "--owns", "src/billing/invoice.py").strip()
        [problem] = self.problems()
        self.assertIn("tasks invoicing/01 and invoicing/02 of one proposal both own src/billing/invoice.py", problem)
        self.assertIn(f"add `depends-on: [invoicing/01]` to {b}", problem)
        r.write(b, (r.root / b).read_text().replace("depends-on: []", "depends-on: [invoicing/01]"))
        self.assertEqual(self.problems(), [])

    def test_a_done_task_is_not_reported_but_a_built_one_awaiting_review_is(self):
        r = self.repo
        r.ok("tasks", "new", "A", "--proposal", "invoicing", "--owns", "src/billing/")
        r.ok("tasks", "start", "invoicing/01")
        r.write("src/billing/x.py", "x = 1\n")
        r.ok("tasks", "built", "invoicing/01", "--no-tests", "fixture code; these tests are about the ordering rule")
        r.ok("tasks", "new", "B", "--proposal", "invoicing", "--owns", "src/billing/x.py")
        self.assertEqual(len(self.problems()), 1)  # built, its review pending: it may still change
        r.review_all()
        self.assertEqual(self.problems(), [])

    def test_a_committed_build_is_not_reported_though_its_review_is_pending(self):
        # Review finding records#1: a built task whose build is committed is finished (`tasks.unfinished`).
        r = self.repo
        r.ok("tasks", "new", "A", "--proposal", "invoicing", "--owns", "src/billing/")
        r.ok("tasks", "start", "invoicing/01")
        r.write("src/billing/x.py", "x = 1\n")
        r.ok("tasks", "built", "invoicing/01", "--no-tests", "fixture code; these tests are about the ordering rule")
        r.ok("tasks", "new", "B", "--proposal", "invoicing", "--owns", "src/billing/x.py")
        self.assertEqual(len(self.problems()), 1)
        r.git("add", "-A")
        r.git("commit", "-q", "-m", "A", "--trailer", "Task: invoicing/01")
        self.assertEqual(self.problems(), [])


class PathAndCycleTest(unittest.TestCase):
    """The ownership and dependency rules on their own, over the tricky inputs."""

    def test_prefix_of_globs_and_directories(self):
        for path, prefix in (("src/billing/", "src/billing"), ("src/*.py", "src"), ("src/billing/**", "src/billing"),
                             ("src/[ab]/x", "src"), ("src/a?.py", "src/a"), ("*", ""), ("**/x.py", ""), ("src/a.py", "src/a.py")):
            self.assertEqual(tasks._prefix(path), prefix, path)

    def test_overlaps(self):
        for a, b, expected in ((["src/bill"], ["src/billing"], False),      # siblings sharing a prefix
                               (["src/billing"], ["src/billing/x.py"], True),
                               (["src/billing/"], ["src/billing"], True),
                               (["src/*.py"], ["src/billing/x"], True),      # a glob owns its whole folder
                               (["src/a.py"], ["src/a.pyc"], False),
                               (["*"], ["anything"], True),
                               (["docs/"], ["src/"], False), ([], ["src/"], False)):
            self.assertEqual(tasks.overlaps(a, b), expected, (a, b))
            self.assertEqual(tasks.overlaps(b, a), expected, (b, a))

    def test_owned(self):
        self.assertTrue(tasks.owned("src/billing/x.py", ["src/billing/"]))
        self.assertTrue(tasks.owned("src/billing", ["src/billing"]))
        self.assertFalse(tasks.owned("src/billing2/x.py", ["src/billing"]))
        self.assertTrue(tasks.owned("src/billing/x.py", ["src/**"]))
        self.assertFalse(tasks.owned("srcx/a.py", ["src/*.py"]))
        self.assertFalse(tasks.owned("src/a.py", []))

    def by_id(self, deps: dict) -> dict:
        return {tid: tasks.Task(tid, Path(f"{tid}.md"), depends_on=list(d)) for tid, d in deps.items()}

    def test_cycles(self):
        self.assertEqual(tasks._cycle(self.by_id({"p/01": ["p/01"]})), ["p/01", "p/01"])  # depends on itself
        self.assertEqual(tasks._cycle(self.by_id({"p/01": ["p/02"], "p/02": ["p/03"], "p/03": ["p/01"]})),
                         ["p/01", "p/02", "p/03", "p/01"])
        self.assertEqual(tasks._cycle(self.by_id({"p/01": [], "p/02": ["p/01"], "p/03": ["p/01", "p/02"], "p/04": ["p/09"]})), [])
        cycle = tasks._cycle(self.by_id({"p/01": ["p/02"], "p/02": ["p/03"], "p/03": ["p/02"]}))  # a cycle not through the start
        self.assertEqual(cycle, ["p/02", "p/03", "p/02"])


class RobustnessTest(unittest.TestCase):
    def setUp(self):
        self.repo = TaskRepo()

    def tearDown(self):
        self.repo.close()

    def test_a_task_file_that_is_not_utf8_is_a_problem_not_a_crash(self):
        r = self.repo
        path = r.ok("tasks", "new", "Crédit notes", "--proposal", "invoicing", "--owns", "src/billing/").strip()
        (r.root / path).write_bytes((r.root / path).read_text(encoding="utf-8").encode("utf-16"))
        out = r.run("check", "--json")
        self.assertNotIn("Traceback", out.stderr)
        self.assertIn(f"{path}: unreadable: not UTF-8 text", "\n".join(json.loads(out.stdout)["problems"]))
        self.assertEqual(r.run("tasks", "list").returncode, 0)

    def test_changing_a_task_without_front_matter_is_refused(self):
        r = self.repo
        r.write("docs/tasks/invoicing/01-x.md", "# no front matter\n")
        for args in (("set", "invoicing/01", "dropped"), ("start", "invoicing/01"), ("built", "invoicing/01")):
            out = r.run("tasks", *args)
            self.assertEqual(out.returncode, 2, args)
            self.assertIn("no front matter", out.stderr)
            self.assertNotIn("Traceback", out.stderr)

    def test_superseding_a_decision_without_front_matter_writes_nothing(self):
        r = self.repo
        r.write("docs/decisions/2026-01-01-old.md", "# Old\n\nNo front matter yet.\n")
        before = sorted(p.name for p in (r.root / "docs/decisions").iterdir())
        out = r.run("decisions", "new", "New", "--kind", "product", "--by", "people", "--supersedes", "2026-01-01-old.md")
        self.assertEqual(out.returncode, 2)
        self.assertIn("no front matter", out.stderr)
        self.assertNotIn("Traceback", out.stderr)
        self.assertEqual(sorted(p.name for p in (r.root / "docs/decisions").iterdir()), before)

    def test_plan_reads_the_ledger_once(self):
        r = self.repo
        for n in range(3):
            r.ok("tasks", "new", f"T{n}", "--proposal", "invoicing", "--owns", f"src/billing/t{n}/")
            r.ok("tasks", "start", f"invoicing/0{n + 1}")
            r.write(f"src/billing/t{n}/x.py", "x = 1\n")
            r.ok("tasks", "built", f"invoicing/0{n + 1}", "--no-tests", "fixture code; these tests are about other behaviour")
        r.ok("tasks", "new", "Next", "--proposal", "invoicing", "--owns", "src/billing/next/", "--depends-on", "invoicing/01",
             "invoicing/02", "invoicing/03")
        r.review_all()
        # `discipline tasks plan` in its own process, counting the reads of the ledger.
        script = ("import json, sys\nfrom discipline import review, tasks\nreads = []\nreal = review.read_jsonl\n"
                  "review.read_jsonl = lambda path: reads.append(str(path)) or real(path)\n"
                  "plan = tasks.plan(max_tasks=5)\n"
                  "print(json.dumps({'plan': plan, 'reads': reads.count(str(review.LEDGER))}))\n")
        env = clean_env()
        env["PYTHONPATH"] = str(PLUGIN / "src")
        out = subprocess.run([sys.executable, "-c", script], cwd=r.root, capture_output=True, text=True, env=env)
        self.assertEqual(out.returncode, 0, out.stderr)
        res = json.loads(out.stdout)
        self.assertEqual(res["plan"]["done"], 3)
        self.assertEqual([t["id"] for t in res["plan"]["selected"]], ["invoicing/04"])
        self.assertEqual(res["reads"], 1)


class AffectedGateTest(unittest.TestCase):
    """docs/proposals/gate-speed.md §3.3 and §5: `affectedGate` gets the changed files as `{files}` (space
    separated, shell quoted) or on standard input; `discipline gate --affected` runs it over the files
    changed since the task's base (or HEAD, or --since); no changed files, deleted files and no
    `affectedGate` at all; `tasks built --affected` uses it in place of the full gate."""

    ARGS = ".claude/build/args"  # where the test commands write what they were given (no check reads it)

    def setUp(self):
        self.repo = TaskRepo()

    def tearDown(self):
        self.repo.close()

    def settings(self, commit: bool = True, **changes) -> None:
        r = self.repo
        project = r.read_config("project")
        project.update(changes)
        r.write_config("project", project)
        if commit:
            r.commit("settings")

    def given(self) -> list[str]:
        return (self.repo.root / self.ARGS).read_text().splitlines()

    def gates(self) -> list[dict]:
        path = self.repo.root / ".claude/review/runs.jsonl"
        rows = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
        return [g for g in rows if g.get("kind") == "gate"]

    def gate(self, *args: str) -> dict:
        r = self.repo.run("gate", *args, "--json")
        self.assertIn(r.returncode, (0, 1), r.stderr)
        return json.loads(r.stdout)

    def test_files_with_spaces_and_quotes_are_shell_quoted_in_place_of_files(self):
        r = self.repo
        self.settings(affectedGate=f"mkdir -p .claude/build && printf '%s\\n' {{files}} > {self.ARGS}")
        names = ["src/billing/a b.py", "src/billing/it's \"quoted\".py", "src/billing/$(echo no).py", "src/billing/-x.py"]
        for name in names:
            r.write(name, "x = 1\n")
        r.write("src/billing/invoice.py", "total = 1\n")
        out = self.gate("--affected")
        self.assertTrue(out["passed"], out)
        self.assertEqual(out["scope"], "affected")
        expected = sorted(names + ["src/billing/invoice.py"])
        self.assertEqual(sorted(out["files"]), expected)
        self.assertEqual(sorted(self.given()), expected, "each name arrives as one argument, unexpanded")
        self.assertFalse((r.root / "no.py").exists() or (r.root / "src/billing/no.py").exists())
        self.assertEqual([(g["scope"], g["passed"]) for g in self.gates()], [("affected", True)])

    def test_without_files_the_command_reads_them_on_standard_input(self):
        r = self.repo
        self.settings(affectedGate=f"`mkdir -p .claude/build && cat > {self.ARGS}`")  # backticks from prose dropped
        r.write("src/billing/a b.py", "x = 1\n")
        r.write("src/new.py", "y = 1\n")
        out = self.gate("--affected")
        self.assertTrue(out["passed"], out)
        self.assertEqual(self.given(), ["src/billing/a b.py", "src/new.py"])
        self.assertEqual((r.root / self.ARGS).read_text(), "src/billing/a b.py\nsrc/new.py\n")

    def test_with_files_standard_input_is_closed(self):
        r = self.repo
        self.settings(affectedGate=f"mkdir -p .claude/build && cat > {self.ARGS}; true {{files}}")
        r.write("src/new.py", "y = 1\n")
        self.assertTrue(self.gate("--affected")["passed"])
        self.assertEqual(self.given(), [])

    def test_no_changed_files_runs_nothing_and_passes(self):
        r = self.repo
        self.settings(affectedGate="exit 1")
        res = r.run("gate", "--affected")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("nothing to check", res.stdout)
        self.assertEqual(self.gates(), [], "nothing ran, so nothing is timed")

    def test_the_records_are_not_changed_code(self):
        r = self.repo
        self.settings(affectedGate="exit 1")
        r.write(".claude/review/runs.jsonl", "{}\n")
        r.write(".claude/build/task.json", "{}\n")
        r.write("docs/SPEC.md", "a rule\n")
        r.write(".agents/work/main.md", "continuation point\n")
        out = self.gate("--affected")
        self.assertTrue(out["passed"], out)
        self.assertIn("nothing to check", out["note"])

    def test_deleted_files_are_left_out_and_only_deletions_run_the_full_gate(self):
        r = self.repo
        self.settings(affectedGate=f"mkdir -p .claude/build && printf '%s\\n' {{files}} > {self.ARGS}",
                      gate=f"mkdir -p .claude/build && echo full > {self.ARGS}")
        (r.root / "src/billing/invoice.py").unlink()
        out = self.gate("--affected")
        self.assertTrue(out["passed"], out)
        self.assertEqual(out["scope"], "full")
        self.assertIn("only deleted files changed", out["note"])
        self.assertIn("src/billing/invoice.py", out["note"])
        self.assertEqual(self.given(), ["full"])
        r.write("src/billing/numbers.py", "seq = 1\n")
        out = self.gate("--affected")
        self.assertEqual((out["scope"], out["files"]), ("affected", ["src/billing/numbers.py"]))
        self.assertEqual(self.given(), ["src/billing/numbers.py"])
        self.assertEqual([g["scope"] for g in self.gates()], ["full", "affected"])

    def test_unset_runs_the_full_gate_and_says_so(self):
        r = self.repo
        self.settings(gate=f"mkdir -p .claude/build && echo full > {self.ARGS}")
        r.write("src/new.py", "y = 1\n")
        res = r.run("gate", "--affected")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("no `affectedGate`", res.stdout)
        self.assertIn("the full gate runs instead", res.stdout)
        self.assertEqual(self.given(), ["full"])
        self.assertEqual([g["scope"] for g in self.gates()], ["full"])
        for placeholder in ("", "<the affected checks>"):
            self.settings(affectedGate=placeholder)
            self.assertEqual(self.gate("--affected", "--no-cache")["scope"], "full", placeholder)

    def test_without_affected_the_full_gate_runs_and_a_failure_shows_why(self):
        r = self.repo
        self.settings(gate="echo 'lint: 2 problems' && exit 1", affectedGate="true")
        res = r.run("gate")
        self.assertEqual(res.returncode, 1)
        self.assertIn("the gate (`echo 'lint: 2 problems' && exit 1`) fails", res.stderr)
        self.assertIn("lint: 2 problems", res.stderr)
        self.assertEqual([(g["scope"], g["passed"]) for g in self.gates()], [("full", False)])

    def test_a_failing_affected_gate_fails(self):
        r = self.repo
        self.settings(affectedGate="echo 'broken: {files}' && exit 3")
        r.write("src/new.py", "y = 1\n")
        res = r.run("gate", "--affected")
        self.assertEqual(res.returncode, 1)
        self.assertIn("the affected gate (`echo 'broken: src/new.py' && exit 3`) fails", res.stderr)  # a safe name needs no quotes
        self.assertIn("broken: src/new.py", res.stderr)
        self.assertEqual([(g["scope"], g["passed"]) for g in self.gates()], [("affected", False)])

    def test_since_compares_with_a_given_revision_and_refuses_an_unknown_one(self):
        r = self.repo
        self.settings(affectedGate=f"mkdir -p .claude/build && printf '%s\\n' {{files}} > {self.ARGS}")
        r.write("src/one.py", "1\n")
        r.commit("one")
        r.write("src/two.py", "2\n")
        self.assertEqual(self.gate("--affected")["files"], ["src/two.py"])  # HEAD: no task is building
        self.assertEqual(self.gate("--affected", "--since", "HEAD~1")["files"], ["src/one.py", "src/two.py"])
        res = r.run("gate", "--affected", "--since", "no-such-rev")
        self.assertEqual(res.returncode, 2)
        self.assertIn("--since no-such-rev", res.stderr)

    def test_since_without_affected_is_refused_not_ignored(self):
        """Regression: `--since` without `--affected` was ignored and the full gate ran, though the help
        promises exit 2 for an unknown REV."""
        r = self.repo
        self.settings(gate=f"mkdir -p .claude/build && echo full > {self.ARGS}")
        for rev in ("no-such-rev", "HEAD"):
            res = r.run("gate", "--since", rev)
            self.assertEqual(res.returncode, 2, rev)
            self.assertIn("use it with --affected", res.stderr)
        self.assertFalse((r.root / self.ARGS).exists(), "nothing ran")
        self.assertEqual(self.gates(), [])

    def test_too_many_files_for_the_command_line_run_the_full_gate(self):
        """Regression: thousands of changed files in place of {files} made the command longer than one
        argument may be (E2BIG), and the gate crashed with a traceback."""
        r = self.repo
        self.settings(affectedGate=f"mkdir -p .claude/build && printf '%s\\n' {{files}} > {self.ARGS}",
                      gate=f"mkdir -p .claude/build && echo full > {self.ARGS}")
        folder = r.root / "src" / ("vendored_" + "x" * 40)
        folder.mkdir(parents=True)
        for i in range(3000):
            (folder / f"module_{i:05d}_generated.py").write_text("x = 1\n")
        res = r.run("gate", "--affected", "--json")
        self.assertEqual(res.returncode, 0, res.stderr)
        out = json.loads(res.stdout)
        self.assertEqual((out["scope"], out["files"]), ("full", []))
        self.assertIn("too many changed files for {files} (3000", out["note"])
        self.assertEqual(self.given(), ["full"])
        self.assertEqual([g["scope"] for g in self.gates()], ["full"])
        self.settings(commit=False, affectedGate=f"mkdir -p .claude/build && cat > {self.ARGS}")
        out = self.gate("--affected")  # standard input has no such limit
        self.assertEqual((out["scope"], len(self.given())), ("affected", 3000))

    def test_the_default_base_is_the_task_being_built(self):
        r = self.repo
        self.settings(affectedGate=f"mkdir -p .claude/build && printf '%s\\n' {{files}} > {self.ARGS}")
        r.ok("tasks", "new", "Numbers", "--proposal", "invoicing", "--owns", "src/billing/")
        r.commit("a task")
        r.write("src/early.py", "1\n")  # changed before the task started: not the task's
        r.ok("tasks", "start", "invoicing/01")
        r.write("src/billing/numbers.py", "seq = 1\n")
        out = self.gate("--affected")
        self.assertEqual(out["files"], ["src/billing/numbers.py"])
        self.assertEqual(self.gates()[-1]["tasks"], ["invoicing/01"])

    def test_tasks_built_affected_uses_the_affected_gate_over_the_tasks_changes(self):
        r = self.repo
        self.settings(gate="exit 1", affectedGate=f"mkdir -p .claude/build && printf '%s\\n' {{files}} > {self.ARGS}")
        r.ok("tasks", "new", "Numbers", "--proposal", "invoicing", "--owns", "src/billing/", "tests/")
        r.commit("a task")
        r.ok("tasks", "start", "invoicing/01")
        r.write("src/billing/numbers.py", "seq = 1\n")
        r.write("tests/test_numbers.py", "def test(): pass\n")
        self.assertIn("the gate (`exit 1`) fails", r.run("tasks", "built", "invoicing/01").stderr)
        out = json.loads(r.ok("tasks", "built", "invoicing/01", "--affected", "--json"))
        self.assertEqual((out["status"], out["gateScope"], out["gateNote"]), ("built", "affected", ""))
        self.assertIn("src/billing/numbers.py", self.given())
        self.assertIn("tests/test_numbers.py", self.given())
        self.assertEqual([(g["scope"], g["step"], g["passed"]) for g in self.gates()],
                         [("full", "verify", False), ("affected", "verify", True)])

    def test_tasks_built_affected_failing_keeps_the_task_building(self):
        r = self.repo
        self.settings(affectedGate="echo nope; exit 1")
        r.ok("tasks", "new", "Numbers", "--proposal", "invoicing", "--owns", "src/billing/", "tests/")
        r.commit("a task")
        r.ok("tasks", "start", "invoicing/01")
        r.write("tests/test_numbers.py", "def test(): pass\n")
        res = r.run("tasks", "built", "invoicing/01", "--affected")
        self.assertEqual(res.returncode, 2)
        self.assertIn("the affected gate (`echo nope; exit 1`) fails", res.stderr)
        self.assertEqual(r.meta("docs/tasks/invoicing/01-numbers.md")["status"], "building")

    def test_tasks_built_affected_without_one_runs_the_full_gate_and_says_so(self):
        r = self.repo
        r.ok("tasks", "new", "Numbers", "--proposal", "invoicing", "--owns", "src/billing/", "tests/")
        r.commit("a task")
        r.ok("tasks", "start", "invoicing/01")
        r.write("tests/test_numbers.py", "def test(): pass\n")
        out = r.ok("tasks", "built", "invoicing/01", "--affected")
        self.assertIn("no `affectedGate`", out)
        self.assertEqual([g["scope"] for g in self.gates()], ["full"])


class AffectedCommandTest(unittest.TestCase):
    """The `{files}` substitution: every name, however written, reaches the command as exactly one argument."""

    NAMES = ["a.py", "a b.py", "it's.py", 'say "hi".py', "$(rm -rf x).py", "`x`.py", "-n.py", "*.py", "a\\b.py",
             "tab\there.py", "ünï.py", "semi;colon.py", "amp&.py", "brace{files}.py", "dollar$HOME.py"]

    def test_round_trip_through_the_shell_parser(self):
        import random  # noqa: PLC0415
        import shlex  # noqa: PLC0415
        rnd = random.Random(4)
        for n in range(200):
            files = rnd.sample(self.NAMES, rnd.randint(1, len(self.NAMES)))
            command, stdin = gate.affected_command("lint --fast {files} --end", files)
            self.assertIsNone(stdin)
            self.assertEqual(shlex.split(command), ["lint", "--fast", *files, "--end"], n)

    def test_the_files_reach_a_real_shell_as_one_argument_each(self):
        command, _ = gate.affected_command("printf '%s\\0' {files}", self.NAMES)
        out = subprocess.run(command, shell=True, capture_output=True, check=True).stdout.decode()
        self.assertEqual(out.split("\0")[:-1], self.NAMES)

    def test_without_files_they_go_on_standard_input_one_per_line(self):
        self.assertEqual(gate.affected_command("check", ["a b.py", "c.py"]), ("check", "a b.py\nc.py\n"))
        self.assertEqual(gate.affected_command("check", []), ("check", ""))

    def test_a_placeholder_twice_gets_the_files_twice(self):
        command, _ = gate.affected_command("a {files} && b {files}", ["x y"])
        self.assertEqual(command, "a 'x y' && b 'x y'")


class SmokeTest(unittest.TestCase):
    """docs/proposals/gate-speed.md §3.8, build step 12: `smoke` in project.json, a command that starts the
    product and checks it from outside. Unset, nothing changes; set, `tasks built --strict` runs it after
    the gate passes, a failure (or a run past `smoke.timeout`, 300 s by default) refuses the task with the
    tail of its output, and each run is timed in the runs log as a gate run of scope `smoke`."""

    def setUp(self):
        self.repo = TaskRepo()
        self.repo.ok("tasks", "new", "Numbers", "--proposal", "invoicing", "--owns", "src/billing/", "tests/billing/")

    def tearDown(self):
        self.repo.close()

    def start(self, smoke=None, gate_command: str = "true") -> None:
        """Set the gate and `smoke` (None leaves it out), then start the task: its base holds them."""
        r = self.repo
        project = r.read_config("project")
        project["gate"] = gate_command
        project.pop("smoke", None)
        if smoke is not None:
            project["smoke"] = smoke
        r.write_config("project", project)
        r.ok("tasks", "start", "invoicing/01")
        r.write("src/billing/numbers.py", "seq = 1\n")
        r.write("tests/billing/test_numbers.py", "def test(): pass\n")

    def built(self, *extra: str):
        return self.repo.run("tasks", "built", "invoicing/01", *extra)

    def status(self) -> str:
        return self.repo.meta("docs/tasks/invoicing/01-numbers.md")["status"]

    def gates(self) -> list[dict]:
        path = self.repo.root / ".claude/review/runs.jsonl"
        rows = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
        return [g for g in rows if g.get("kind") == "gate"]

    def test_unset_nothing_changes(self):
        for unset in (None, "", "<the smoke command>", {"command": ""}):
            with self.subTest(smoke=unset):
                self.repo.ok("tasks", "set", "invoicing/01", "ready")
                self.start(unset)
                out = self.built("--strict", "--json")
                self.assertEqual(out.returncode, 0, out.stderr)
                self.assertIsNone(json.loads(out.stdout)["smoke"])
                self.assertNotIn("smoke", [g["scope"] for g in self.gates()])

    def test_a_passing_smoke_runs_after_the_gate_and_is_timed(self):
        r = self.repo
        self.start("mkdir -p .claude/build && echo ran >> .claude/build/smoke-ran && echo product up")
        out = self.built("--strict", "--json")
        self.assertEqual(out.returncode, 0, out.stderr)
        smoke = json.loads(out.stdout)["smoke"]
        self.assertEqual((smoke["passed"], smoke["timedOut"], smoke["timeout"]), (True, False, 300.0))
        self.assertEqual(self.status(), "built")
        self.assertEqual((r.root / ".claude/build/smoke-ran").read_text(), "ran\n")
        rows = [(g["scope"], g["step"], g["tasks"], g["passed"]) for g in self.gates()]
        self.assertEqual(rows, [("full", "verify", ["invoicing/01"], True), ("smoke", "verify", ["invoicing/01"], True)])
        self.assertIsInstance(self.gates()[-1]["seconds"], float)
        self.assertTrue(self.gates()[-1]["tree"])

    def test_without_strict_it_does_not_run(self):
        r = self.repo
        self.start("mkdir -p .claude/build && touch .claude/build/smoke-ran")
        out = self.built()
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertFalse((r.root / ".claude/build/smoke-ran").exists())

    def test_it_runs_only_after_the_gate_passes(self):
        r = self.repo
        self.start("mkdir -p .claude/build && touch .claude/build/smoke-ran", gate_command="exit 1")
        out = self.built("--strict")
        self.assertEqual(out.returncode, 2)
        self.assertIn("the gate (`exit 1`) fails", out.stderr)
        self.assertFalse((r.root / ".claude/build/smoke-ran").exists())

    def test_a_failing_smoke_refuses_the_task_with_the_tail_of_its_output(self):
        self.start("echo starting; for i in $(seq 1 40); do echo line $i; done; echo 'health check: 503' >&2; exit 3")
        out = self.built("--strict", "--json")
        self.assertEqual(out.returncode, 2)
        self.assertIn("invoicing/01 isn't built yet: the smoke command (`echo starting;", out.stderr)
        self.assertIn(") fails:\n", out.stderr)
        self.assertIn("health check: 503", out.stderr)  # its standard error too
        self.assertNotIn("starting", out.stderr.split("fails:\n", 1)[1])  # only the tail
        self.assertEqual(self.status(), "building")
        self.assertEqual([(g["scope"], g["passed"]) for g in self.gates()], [("full", True), ("smoke", False)])

    def test_a_smoke_that_hangs_past_its_timeout_fails_and_leaves_nothing_running(self):
        """A command that never ends, with a child holding its output open (a server it started), is killed
        at `smoke.timeout`, child and all; the task stays building."""
        r = self.repo
        self.start({"command": "echo waiting for the port; sleep 60 & sleep 60", "timeout": 1})
        clock = time.monotonic()
        out = self.built("--strict")
        self.assertLess(time.monotonic() - clock, 30, "the timeout stops it, children included")
        self.assertEqual(out.returncode, 2)
        self.assertIn("the smoke command (`echo waiting for the port; sleep 60 & sleep 60`) didn't finish within 1 s:\n"
                      "waiting for the port", out.stderr)
        self.assertEqual(self.status(), "building")
        self.assertEqual([(g["scope"], g["passed"]) for g in self.gates()], [("full", True), ("smoke", False)])
        self.assertTrue((r.root / "src/billing/numbers.py").exists())  # the task's work is kept, to fix

    def test_what_a_passing_smoke_started_is_stopped_when_it_ends(self):
        r = self.repo
        self.start("mkdir -p .claude/build && (sleep 60 & echo $! > .claude/build/server.pid; wait) & "
                   "while [ ! -s .claude/build/server.pid ]; do sleep 0.05; done; echo checked")
        out = self.built("--strict")
        self.assertEqual(out.returncode, 0, out.stderr)
        pid = int((r.root / ".claude/build/server.pid").read_text())
        for _ in range(50):
            if not _alive(pid):
                break
            time.sleep(0.1)
        self.assertFalse(_alive(pid), "the server the smoke command started outlived it")

    def test_the_smoke_command_comes_from_the_tasks_base(self):
        """A task that changes `smoke` is checked by the one it started with (docs/SPEC.md §6.3)."""
        r = self.repo
        r.ok("tasks", "set", "invoicing/01", "ready")
        text = (r.root / "docs/tasks/invoicing/01-numbers.md").read_text()
        r.write("docs/tasks/invoicing/01-numbers.md", text.replace("owns: [src/billing/, tests/billing/]",
                                                                    "owns: [src/billing/, tests/billing/, .claude/review/project.json]"))
        self.start("echo the old smoke; exit 1")
        project = r.read_config("project")
        project["smoke"] = "true"
        r.write_config("project", project)
        out = self.built("--strict")
        self.assertEqual(out.returncode, 2, out.stdout)
        self.assertIn("the smoke command (`echo the old smoke; exit 1`) fails", out.stderr)

    def test_settings_read_a_string_or_an_object(self):
        default = tasks.SMOKE_TIMEOUT
        self.assertEqual(default, 300.0)
        cases = [(None, ("", default)), ("", ("", default)), ("  `make smoke`  ", ("make smoke", default)),
                 ("<an HTTP check>", ("", default)), (3, ("", default)), (["make", "smoke"], ("", default)),
                 ({"command": "make smoke"}, ("make smoke", default)), ({"command": "x", "timeout": 20}, ("x", 20.0)),
                 ({"command": "x", "timeout": 2.5}, ("x", 2.5)), ({"command": "x", "timeout": 0}, ("x", default)),
                 ({"command": "x", "timeout": -1}, ("x", default)), ({"command": "x", "timeout": True}, ("x", default)),
                 ({"command": "x", "timeout": "60"}, ("x", default)), ({"timeout": 5}, ("", 5.0)),
                 ({"command": 3}, ("", default))]
        for value, want in cases:
            with self.subTest(value=value):
                self.assertEqual(tasks.smoke_settings(value), want)

    @staticmethod
    def smoke_problems(project_settings: dict) -> list[str]:
        """What `discipline check` reports of the `smoke` setting: the project schema's check (`config`)."""
        return config.messages("project", {"smoke": project_settings.get("smoke")}, only=("smoke",))

    def test_problems_name_values_of_the_wrong_type(self):
        for ok in ({}, {"smoke": None}, {"smoke": ""}, {"smoke": "make smoke"}, {"smoke": {"command": "x"}},
                   {"smoke": {"command": "x", "timeout": 60}}, {"smoke": {"command": "x", "timeout": 0.5}},
                   {"smoke": {}}, {"smoke": {"command": ""}}, {"smoke": {"command": "", "timeout": 60}}):
            self.assertEqual(self.smoke_problems(ok), [], ok)
        for bad, words in (({"smoke": 3}, "must be a command (a string) or"), ({"smoke": ["make", "smoke"]}, "not list"),
                           ({"smoke": True}, "not bool"), ({"smoke": {"command": 3}}, "`smoke.command`"),
                           ({"smoke": {"command": "x", "timeout": "60"}}, "`smoke.timeout`"),
                           ({"smoke": {"command": "x", "timeout": 0}}, "positive number of seconds, not 0"),
                           ({"smoke": {"command": "x", "timeout": False}}, "`smoke.timeout`"),
                           ({"smoke": {"cmd": "x"}}, "keys it doesn't know: cmd"),
                           # Regression (review gate#1): a timeout with no command turned smoke off silently.
                           ({"smoke": {"timeout": 600}}, "has `timeout` but no `command`"),
                           ({"smoke": {"command": None, "timeout": 600}}, "but no `command`"),
                           # Regression (review open#1): the null command was listed as a key it has.
                           ({"smoke": {"command": None, "timeout": 600}}, "has `timeout` but no `command` (`smoke.command` is null)"),
                           # The config file in use, not a fixed name: this repository's configs moved to YAML
                           # (docs/proposals/configs-in-yaml.md §3.5).
                           ({"smoke": {"command": None}}, f"`smoke.command` in {config.rel('project')} is null, so no smoke command runs")):
            with self.subTest(bad=bad):
                problems = self.smoke_problems(bad)
                self.assertEqual(len(problems), 1, problems)
                self.assertIn(words, problems[0])


def _alive(pid: int) -> bool:
    """Whether a process runs (a zombie, ended and not yet reaped, counts as ended)."""
    try:
        with open(f"/proc/{pid}/stat") as fh:
            return fh.read().split(") ", 1)[1][:1] != "Z"
    except OSError:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        return True


class GuardTest(unittest.TestCase):
    def test_reviewers_cannot_change_tasks_or_confirm_decisions(self):
        sys.path.insert(0, str(PLUGIN / "hooks"))
        import readonly_guard  # noqa: PLC0415
        for command in ("discipline tasks start invoicing/01", "discipline tasks built invoicing/01",
                        "discipline tasks set invoicing/01 dropped", "discipline decisions confirm x.md --people A",
                        "discipline assumptions add Q --option a --option b", "discipline assumptions settle x#a1 --decision d"):
            out = readonly_guard.decide({"agent_type": "discipline:review-reader", "tool_name": "Bash",
                                         "tool_input": {"command": command}})
            self.assertIsNotNone(out, command)
        for command in ("discipline tasks list", "discipline tasks plan", "discipline assumptions", "discipline assumptions list"):
            self.assertIsNone(readonly_guard.decide({"agent_type": "discipline:review-reader", "tool_name": "Bash",
                                                     "tool_input": {"command": command}}), command)


if __name__ == "__main__":
    unittest.main()
