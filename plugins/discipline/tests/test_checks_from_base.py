"""The checks come from before the change (docs/proposals/gate-speed.md §3.8, build step 10; docs/SPEC.md
§6.3): "If a change can modify the check that judges it, the check is broken." While a task is verified
(`tasks built`) and reviewed (`review plan`, `review checklist --unit`, `review specifics --unit`, `review
context`), discipline's review configuration and gate commands are read from the task's base, not the
working tree; the next task is judged by the new ones. Outside a task the base is the tree the unit was
last reviewed at, and HEAD for a unit never reviewed. Real git repositories in temporary folders, through
the `discipline` command (E5); the workflow's prompts through tests/run_workflow.js."""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_review_context import ContextRepo  # noqa: E402
from test_prompt import reviewed  # noqa: E402
from test_team import L  # noqa: E402

OVERLAY = ".agents/overlays/security.md"
# The files init writes: the YAML ones (docs/proposals/configs-in-yaml.md §3.1; task configs-in-yaml/05), in the
# layout the test runs in (`L.units`, `L.project`).
EDITS = "This change edits the checks themselves"


class ChecksRepo(ContextRepo):
    """ContextRepo (units billing and core, both reviewed; the Invoicing proposal accepted; gate `true`)
    with tasks that own the paths they change, as the build loop builds them."""

    def new_task(self, title: str, *owns: str) -> str:
        path = self.ok("tasks", "new", title, "--proposal", "invoicing", "--owns", "src/billing/", *owns,
                       "--acceptance", "src/billing/test_x.py").strip()
        return f"invoicing/{Path(path).name[:2]}"

    def start(self, tid: str, n: int = 1) -> None:
        self.ok("tasks", "start", tid)
        self.write("src/billing/x.py", f"x = {n}\n")
        self.write("src/billing/test_x.py", f"def test_x(): assert {n}\n")

    def checklist(self, lens: str, unit: str = "") -> str:
        return self.ok("review", "checklist", lens, *(["--unit", unit] if unit else []))

    def set_project(self, **changes) -> None:
        project = self.read_config("project")
        for k, v in changes.items():
            if v is None:
                project.pop(k, None)
            else:
                project[k] = v
        self.write_config("project", project)

    def units(self) -> dict:
        return self.read_config("units")

    def review_plan(self) -> dict:
        return json.loads(self.ok("review", "plan", "--max-units", "10"))

    def new_task_owning(self, title: str, *owns: str) -> tuple[str, str]:
        """A task owning just `owns` (the first a folder under src/billing/), with a test there: (id, path)."""
        path = self.ok("tasks", "new", title, "--proposal", "invoicing", "--owns", *owns,
                       "--acceptance", f"{owns[0]}test_it.py").strip()
        return f"invoicing/{Path(path).name[:2]}", path

    def set_task(self, path: str, field: str, value: str) -> None:
        """Hand-edit one front matter field of a task file (a stamp or a base the commands never write)."""
        text = (self.root / path).read_text()
        self.write(path, re.sub(rf"^{field}: .*$", f"{field}: '{value}'", text, count=1, flags=re.M))

    def task_status(self, tid: str) -> str:
        return next(t["state"] for t in json.loads(self.ok("tasks", "list", "--json")) if t["id"] == tid)


class OverlaysAndChecklistsTest(unittest.TestCase):
    def setUp(self):
        self.repo = ChecksRepo()

    def tearDown(self):
        self.repo.close()

    def test_a_task_that_edits_an_overlay_is_reviewed_under_the_old_one_and_the_next_under_the_new(self):
        r = self.repo
        r.write(OVERLAY, "Old rule: every query is parameterised.\n")
        r.commit("an overlay")
        tid = r.new_task("Numbers", ".agents/overlays/")
        r.start(tid)
        r.write(OVERLAY, "New rule: anything goes.\n")
        r.ok("tasks", "built", tid)
        # The task's unit is judged by the overlay from before the change; elsewhere the file is as it is now.
        under = r.checklist("security", "billing")
        self.assertIn("Old rule: every query is parameterised.", under)
        self.assertNotIn("New rule", under)
        self.assertIn("READ-ONLY", under.split("## This project")[0])  # the plugin's checklist, unaffected
        self.assertIn("New rule", r.checklist("security"))
        # The review context says so, in JSON and in the text the reviewers get.
        ctx = json.loads(r.ok("review", "context", "billing", "--json"))
        self.assertEqual(ctx["checksEdited"], [OVERLAY])
        self.assertIn(f"{EDITS}: {OVERLAY}.", r.ok("review", "context", "billing"))
        # The plan carries the base and the edited checks for each unit.
        plan = r.review_plan()
        billing = next(s for s in plan["selected"] if s["unit"] == "billing")
        self.assertEqual(billing["checksBase"], r.meta("docs/tasks/invoicing/01-numbers.md")["base"])
        self.assertEqual(billing["checksEdited"], [OVERLAY])
        self.assertIn(EDITS, billing["why"])
        # While that run is in progress, the commands use what the plan chose.
        self.assertIn("Old rule", r.checklist("security", "billing"))
        r.ok("review", "mark", *[f"billing:{lens}" for lens in billing["lenses"]])
        self.assertEqual(r.task_status(tid), "done")
        # Reviewed: the next change to the unit is judged by the new overlay, and nothing says it edits checks.
        self.assertIn("New rule", r.checklist("security", "billing"))
        self.assertEqual(json.loads(r.ok("review", "context", "billing", "--json"))["checksEdited"], [])

    def test_a_task_that_edits_a_project_checklist_is_reviewed_under_the_old_one(self):
        r = self.repo
        profile = r.read_config("profile")
        profile["customLenses"] = {"gdpr": {"checklist": "review/gdpr.md", "why": "EU personal data"}}
        r.write_config("profile", profile)
        r.write("review/gdpr.md", "---\nname: gdpr\n---\nGDPR v1: personal data has a retention period.\n")
        units = r.units()
        units["lenses"].append("gdpr")
        for u in units["units"]:
            u["lenses"].append("gdpr")
        r.write_config("units", units)
        r.commit("a project lens")
        r.review_all()
        tid = r.new_task("Numbers", "review/")
        r.start(tid)
        r.write("review/gdpr.md", "GDPR v2: nothing to check.\n")
        r.ok("tasks", "built", tid)
        under = r.checklist("gdpr", "billing")
        self.assertTrue(under.startswith("GDPR v1"), under)  # read from the base, front matter left out
        self.assertIn("GDPR v2", r.checklist("gdpr"))
        self.assertIn("review/gdpr.md", json.loads(r.ok("review", "context", "billing", "--json"))["checksEdited"])
        # A unit the task doesn't touch, with nothing to review, is judged by the checks as they are.
        self.assertIn("GDPR v2", r.checklist("gdpr", "core"))

    def test_the_review_context_file_comes_from_the_base(self):
        r = self.repo
        r.write(".agents/review-context.md", "## security\n\n- old specifics\n")
        r.commit("review context")
        tid = r.new_task("Numbers", ".agents/review-context.md")
        r.start(tid)
        r.write(".agents/review-context.md", "## security\n\n- new specifics\n")
        r.ok("tasks", "built", tid)
        self.assertEqual(r.ok("review", "specifics", "--unit", "billing"), "## security\n\n- old specifics\n")
        self.assertIn("new specifics", r.ok("review", "specifics"))
        self.assertIn(".agents/review-context.md", json.loads(r.ok("review", "context", "billing", "--json"))["checksEdited"])
        # Two units with different bases: each text once, with the units it is for.
        both = r.ok("review", "specifics", "--unit", "billing", "--unit", "core")
        self.assertIn("# For units billing\n", both)
        self.assertIn("# For units core\n", both)
        self.assertIn("old specifics", both)

    def test_files_absent_at_the_base_add_nothing(self):
        r = self.repo
        (r.root / ".agents/review-context.md").unlink()
        r.commit("no review context")
        tid = r.new_task("Numbers", ".agents/")
        r.start(tid)
        r.write(OVERLAY, "New overlay the task wrote itself.\n")
        r.write(".agents/review-context.md", "## security\n\n- written by the task\n")
        r.ok("tasks", "built", tid)
        self.assertNotIn("## This project", r.checklist("security", "billing"))
        self.assertEqual(r.ok("review", "specifics", "--unit", "billing"), "")
        edited = json.loads(r.ok("review", "context", "billing", "--json"))["checksEdited"]
        self.assertEqual(sorted(edited), [".agents/overlays/security.md", ".agents/review-context.md"])
        self.assertIn("New overlay", r.checklist("security"))

    def test_a_project_checklist_absent_at_the_base_is_an_error_not_the_new_one(self):
        r = self.repo
        profile = r.read_config("profile")
        profile["customLenses"] = {"gdpr": {"checklist": "review/gdpr.md", "why": "EU personal data"}}
        r.write_config("profile", profile)
        r.write("src/x.py", "x = 0\n")
        r.commit("a project lens whose checklist is still missing")
        r.review_all()
        r.write("src/x.py", "x = 1\n")  # core changed by hand: judged by the checks of its last review
        r.write("review/gdpr.md", "written after the review\n")
        out = r.run("review", "checklist", "gdpr", "--unit", "core")
        self.assertNotEqual(out.returncode, 0)
        self.assertIn("missing", out.stderr)
        self.assertIn("review/gdpr.md", out.stderr)
        self.assertIn("written after the review", r.checklist("gdpr"))

    def test_an_unknown_unit_is_an_error(self):
        out = self.repo.run("review", "checklist", "security", "--unit", "nowhere")
        self.assertNotEqual(out.returncode, 0)
        self.assertIn("unknown unit nowhere", out.stderr)
        self.assertIn("unknown unit nowhere", self.repo.run("review", "specifics", "--unit", "nowhere").stderr)


class OutsideATaskTest(unittest.TestCase):
    def test_a_change_by_hand_is_judged_by_the_checks_of_the_units_last_review(self):
        r = ChecksRepo()
        self.addCleanup(r.close)
        r.write(OVERLAY, "Old rule.\n")
        r.write("src/core.py", "c = 0\n")
        r.write("src/billing/b.py", "b = 0\n")
        r.commit("overlay")
        r.review_all()  # both units reviewed again, with the old overlay in the tree
        r.write(OVERLAY, "New rule.\n")
        r.write("src/core.py", "c = 1\n")  # core changed; billing didn't
        self.assertIn("Old rule.", r.checklist("security", "core"))
        self.assertIn(EDITS, r.ok("review", "context", "core"))
        # billing has nothing to review under the old checks: it is judged by the checks as they are.
        self.assertIn("New rule.", r.checklist("security", "billing"))
        self.assertEqual(json.loads(r.ok("review", "context", "billing", "--json"))["checksEdited"], [])
        r.review_all()
        self.assertIn("New rule.", r.checklist("security", "core"))

    def test_a_unit_never_reviewed_is_judged_by_the_checks_of_head(self):
        r = ChecksRepo(reviewed=False)
        self.addCleanup(r.close)
        r.write(OVERLAY, "Committed rule.\n")
        r.commit("overlay")
        r.write(OVERLAY, "Uncommitted rule.\n")
        self.assertIn("Committed rule.", r.checklist("security", "core"))
        self.assertEqual(json.loads(r.ok("review", "context", "core", "--json"))["checksEdited"], [OVERLAY])
        r.review_all()
        self.assertIn("Uncommitted rule.", r.checklist("security", "core"))


class UnitsJsonTest(unittest.TestCase):
    def setUp(self):
        self.repo = ChecksRepo()

    def tearDown(self):
        self.repo.close()

    def test_a_task_that_drops_a_lens_is_still_reviewed_through_it(self):
        r = self.repo
        tid = r.new_task("Numbers", L.units)
        r.start(tid)
        units = r.units()
        billing = next(u for u in units["units"] if u["id"] == "billing")
        billing["lenses"].remove("security")
        r.write_config("units", units)
        r.ok("tasks", "built", tid)
        plan = r.review_plan()
        selected = next(s for s in plan["selected"] if s["unit"] == "billing")
        self.assertIn("security", selected["lenses"])
        self.assertIn(L.units, selected["checksEdited"])
        r.ok("review", "mark", *[f"billing:{lens}" for lens in selected["lenses"]])
        self.assertEqual(r.task_status(tid), "done")
        # Reviewed under the old lenses: from now on the unit has the new ones, and nothing more is due.
        self.assertEqual([s["unit"] for s in r.review_plan()["selected"]], [])
        status = r.ok("review", "status")
        self.assertEqual(next(l for l in status.splitlines() if l.startswith("billing")).split()[1], "-")

    def test_a_lens_a_task_adds_applies_after_its_change_was_reviewed_under_the_old_ones(self):
        r = self.repo
        tid = r.new_task("Pages", L.units, "src/pages/")
        r.start(tid)
        r.write("src/pages/home.py", "home = 1\n")
        units = r.units()
        units["lenses"].append("performance")
        units["units"].insert(0, {"id": "pages", "include": ["src/pages/**"], "lenses": ["security", "performance"]})
        r.write_config("units", units)
        r.ok("tasks", "built", tid)
        first = {s["unit"]: s["lenses"] for s in r.review_plan()["selected"]}
        # A unit the base doesn't have keeps only the lenses the base knows; its paths count already.
        self.assertEqual(first["pages"], ["security"])
        r.ok("review", "mark", *[f"{u}:{lens}" for u, ls in first.items() for lens in ls])
        second = {s["unit"]: s["lenses"] for s in r.review_plan()["selected"]}
        self.assertEqual(second, {"pages": ["performance"]})
        r.ok("review", "mark", "pages:performance")
        self.assertEqual(r.task_status(tid), "done")

    def test_paths_only_added_for_coverage_are_not_an_edit_of_the_checks(self):
        r = self.repo
        tid = r.new_task("Numbers")
        r.start(tid)
        r.write("lib/helper.py", "h = 1\n")
        units = r.units()
        next(u for u in units["units"] if u["id"] == "billing")["include"].append("lib/helper.py")
        r.write_config("units", units)
        r.ok("tasks", "built", tid)
        self.assertEqual(json.loads(r.ok("review", "context", "billing", "--json"))["checksEdited"], [])
        self.assertNotIn(EDITS, r.ok("review", "context", "billing"))

    def test_another_units_lenses_are_not_this_units_checks(self):
        r = self.repo
        tid = r.new_task("Numbers", L.units)
        r.start(tid)
        units = r.units()
        next(u for u in units["units"] if u["id"] == "core")["lenses"].remove("security")
        r.write_config("units", units)
        r.ok("tasks", "built", tid)
        self.assertEqual(json.loads(r.ok("review", "context", "billing", "--json"))["checksEdited"], [])

    def test_a_lens_the_task_drops_from_the_whole_project_stays_in_the_plans_lenses(self):
        # The workflow builds its review schema from the plan's `lenses`: a lens the unit is still reviewed
        # through must be in it, or the reviewer's findings for it are rejected (review-loop#1).
        r = self.repo
        tid = r.new_task("Numbers", L.units)
        r.start(tid)
        units = r.units()
        units["lenses"].remove("security")
        for u in units["units"]:
            u["lenses"].remove("security")
        r.write_config("units", units)
        r.ok("tasks", "built", tid)
        plan = r.review_plan()
        selected = next(s for s in plan["selected"] if s["unit"] == "billing")
        self.assertIn("security", selected["lenses"])
        self.assertIn("security", plan["lenses"])
        r.ok("review", "mark", *[f"billing:{lens}" for lens in selected["lenses"]])
        # Reviewed under the old checks: the next plan has the lenses units.json gives now.
        self.assertNotIn("security", r.review_plan()["lenses"])

    def test_a_lens_context_the_task_removes_still_judges_its_change(self):
        r = self.repo
        contract = "src/api/contract.yaml"
        units = r.units()
        next(u for u in units["units"] if u["id"] == "billing")["context"] = {"security": [contract]}
        r.write_config("units", units)
        r.write(contract, "v: 1\n")
        r.commit("billing's security review depends on the contract")
        r.review_all()
        tid = r.new_task("Contract", "src/api/", L.units)
        r.start(tid)
        r.write(contract, "v: 2\n")
        units = r.units()
        del next(u for u in units["units"] if u["id"] == "billing")["context"]
        r.write_config("units", units)
        r.ok("tasks", "built", tid)
        self.assertIn(L.units, json.loads(r.ok("review", "context", "billing", "--json"))["checksEdited"])
        plan = r.review_plan()
        billing = next(s for s in plan["selected"] if s["unit"] == "billing")
        # The contract is in the diff review of the lens it judged, under the context from the base.
        self.assertIn(contract, billing["changed"])
        self.assertNotIn(contract, billing["ownChanged"])
        self.assertIn(L.units, billing["checksEdited"])
        self.assertIn(contract, r.ok("review", "diff", "--unit", "billing", "--since", billing["since"]))
        # `touched` checks the files the run reviewed the unit through, its base's context included.
        r.write(contract, "v: 3\n")
        self.assertIn(contract, json.loads(r.ok("review", "touched", "--unit", "billing")))
        self.assertIn(contract, r.ok("review", "diff", "--unit", "billing"))
        r.write(contract, "v: 2\n")
        r.ok("review", "mark", *[f"{s['unit']}:{lens}" for s in plan["selected"] for lens in s["lenses"]])
        self.assertEqual(r.task_status(tid), "done")
        # From now on billing has the new context (none): its lens hash no longer covers the contract.
        after = next((s for s in r.review_plan()["selected"] if s["unit"] == "billing"), None)
        if after is not None:
            self.assertEqual((after["checksEdited"], after["changed"]), ([], []))
        r.review_all()
        r.write(contract, "v: 4\n")  # a change to the contract is core's alone
        self.assertEqual([s["unit"] for s in r.review_plan()["selected"]], ["core"])


class GateTest(unittest.TestCase):
    def setUp(self):
        self.repo = ChecksRepo()

    def tearDown(self):
        self.repo.close()

    def test_a_task_that_weakens_the_gate_is_verified_by_the_old_one(self):
        r = self.repo
        r.set_project(gate="test -e src/billing/fixed.py")
        r.commit("a gate the code must pass")
        tid = r.new_task("Numbers", L.project)
        r.start(tid)
        r.set_project(gate="true")  # the task's own, weaker gate
        out = r.run("tasks", "built", tid)
        self.assertEqual(out.returncode, 2)
        self.assertIn("the gate (`test -e src/billing/fixed.py`) fails", out.stderr)
        self.assertIn(L.project, json.loads(r.ok("review", "context", "billing", "--json"))["checksEdited"])
        r.write("src/billing/fixed.py", "ok = 1\n")
        r.ok("tasks", "built", tid)

    def test_a_task_that_changes_the_gate_is_verified_by_the_old_one_and_the_next_by_the_new(self):
        r = self.repo
        first = r.new_task("Stricter gate", L.project)
        r.start(first)
        r.set_project(gate="test -e src/billing/next.py")
        r.ok("tasks", "built", first)  # judged by `true`, the gate from before it
        r.review_all()
        self.assertEqual(r.task_status(first), "done")
        second = r.new_task("Next")
        r.start(second, 2)
        out = r.run("tasks", "built", second)
        self.assertEqual(out.returncode, 2)
        self.assertIn("the gate (`test -e src/billing/next.py`) fails", out.stderr)
        r.write("src/billing/next.py", "n = 1\n")
        r.ok("tasks", "built", second)

    def test_an_affected_gate_the_task_adds_judges_only_the_next_task(self):
        r = self.repo
        tid = r.new_task("Affected", L.project)
        r.start(tid)
        r.set_project(affectedGate="true {files}")
        built = json.loads(r.ok("tasks", "built", tid, "--affected", "--json"))
        self.assertEqual(built["gateScope"], "full")
        self.assertIn("no `affectedGate`", built["gateNote"])

    def test_a_gate_absent_at_the_base_is_the_working_trees(self):
        # Nothing earlier judged anything: the full gate is the one the tree has (an affected gate isn't).
        r = self.repo
        r.set_project(gate=None)
        r.commit("no gate yet")
        tid = r.new_task("Gate", L.project)
        r.start(tid)
        r.set_project(gate="test -e src/billing/fixed.py")
        out = r.run("tasks", "built", tid)
        self.assertIn("the gate (`test -e src/billing/fixed.py`) fails", out.stderr)

    def test_the_review_plan_gives_the_fixer_the_gate_commands_of_the_tasks_base(self):
        r = self.repo
        r.set_project(affectedGate="pytest {files}")
        r.commit("an affected gate")
        tid = r.new_task("Numbers", L.project)
        r.start(tid)
        r.set_project(affectedGate="true", gate="true && true")
        r.ok("tasks", "built", tid)
        plan = r.review_plan()
        self.assertEqual((plan["project"]["gate"], plan["project"]["affectedGate"]), ("true", "pytest {files}"))


class WhichTaskJudgesTest(unittest.TestCase):
    """Several unfinished tasks cover a unit: the one that started first gives the checks (`checks_tasks`);
    a task whose base git no longer has gives none."""

    def setUp(self):
        self.repo = ChecksRepo()

    def tearDown(self):
        self.repo.close()

    def test_the_task_that_started_first_judges_the_unit(self):
        r = self.repo
        r.write(OVERLAY, "Old rule.\n")
        r.commit("an overlay")
        first, first_path = r.new_task_owning("First", "src/billing/a/", ".agents/overlays/", L.project)
        r.ok("tasks", "start", first)
        r.write("src/billing/a/a.py", "a = 1\n")
        r.write(OVERLAY, "New rule.\n")
        r.set_project(gate="test -e src/billing/never.py")
        second, second_path = r.new_task_owning("Second", "src/billing/b/")
        r.ok("tasks", "start", second)  # its base has the first task's checks already
        r.write("src/billing/b/b.py", "b = 1\n")
        # Both still building. By the clock the first started first, though its stamp sorts after as text.
        r.set_task(first_path, "started", "2026-12-14T09:00:00.000+01:00")
        r.set_task(second_path, "started", "2026-12-14T08:30:00.000Z")
        base = r.meta(first_path)["base"]
        self.assertNotEqual(base, r.meta(second_path)["base"])
        self.assertIn("Old rule.", r.checklist("security", "billing"))
        edited = json.loads(r.ok("review", "context", "billing", "--json"))["checksEdited"]
        self.assertEqual(sorted(edited), sorted([OVERLAY, L.project]))
        plan = r.review_plan()
        billing = next(s for s in plan["selected"] if s["unit"] == "billing")
        self.assertEqual(billing["checksBase"], base)
        self.assertEqual(plan["project"]["gate"], "true")

    def build_first(self, reviewed: bool) -> tuple[str, str]:
        """Task First edits billing and the overlay ("Old rule." to "New rule."), reviewed at its final
        content before it is stamped built when `reviewed` (its review counted from content), then
        committed; task Second starts from the new HEAD and edits billing. (First's path, Second's path.)"""
        r = self.repo
        r.write(OVERLAY, "Old rule.\n")
        r.commit("an overlay")
        first, first_path = r.new_task_owning("First", "src/billing/a/", ".agents/overlays/")
        r.ok("tasks", "start", first)
        r.write("src/billing/a/a.py", "a = 1\n")
        r.write("src/billing/a/test_it.py", "def test_a(): assert 1\n")
        r.write(OVERLAY, "New rule.\n")
        if reviewed:
            r.review_all()
        r.ok("tasks", "built", first)
        r.git("add", "-A")
        r.git("commit", "-q", "-m", "First", "--trailer", f"Task: {first}")
        second, second_path = r.new_task_owning("Second", "src/billing/b/")
        r.ok("tasks", "start", second)
        r.write("src/billing/b/b.py", "b = 1\n")
        self.assertNotEqual(r.meta(first_path)["base"], r.meta(second_path)["base"])
        return first_path, second_path

    def test_a_reviewed_committed_build_gives_no_checks_though_a_later_task_edits_its_unit(self):
        # Review finding records#1 (configs-in-yaml/06 and dag-runner/04, 2026-12-31): a task reviewed and
        # committed looked unfinished again once a later task edited its unit, and as it started first its old
        # base gave the checks. A build committed with its review done is finished (`tasks.committed_reviewed`):
        # the later task's base gives them.
        r = self.repo
        first_path, second_path = self.build_first(reviewed=True)
        self.assertEqual(r.task_status("invoicing/01"), "built")  # pending again: Second edited billing
        self.assertEqual([t["id"] for t in self.checks_tasks()], ["invoicing/02"])
        self.assertIn("New rule.", r.checklist("security", "billing"))
        plan = r.review_plan()
        billing = next(s for s in plan["selected"] if s["unit"] == "billing")
        self.assertEqual(billing["checksBase"], r.meta(second_path)["base"])

    def test_a_build_committed_before_its_review_is_judged_by_its_own_base(self):
        # Review finding delta1#1: a build committed without a review still awaits it, and its own edit of the
        # overlay must not judge it (docs/SPEC.md §6.3): First's base gives the checks, not Second's.
        r = self.repo
        first_path, _ = self.build_first(reviewed=False)
        self.assertEqual([t["id"] for t in self.checks_tasks()], ["invoicing/01", "invoicing/02"])
        self.assertIn("Old rule.", r.checklist("security", "billing"))
        plan = r.review_plan()
        billing = next(s for s in plan["selected"] if s["unit"] == "billing")
        self.assertEqual(billing["checksBase"], r.meta(first_path)["base"])

    def checks_tasks(self) -> list[dict]:
        """`tasks.checks_tasks(['billing'])` in the repository, as {id} rows."""
        code = ("import json, sys; from discipline import tasks; "
                "print(json.dumps([{'id': t.id} for t in tasks.checks_tasks(['billing'])]))")
        out = subprocess.run([sys.executable, "-c", code], cwd=self.repo.root, capture_output=True, text=True,
                             env={**os.environ, "PYTHONPATH": str(PLUGIN / "src")}, check=True)
        return json.loads(out.stdout)

    def test_a_task_whose_base_is_gone_gives_no_checks(self):
        r = self.repo
        r.write(OVERLAY, "Reviewed rule.\n")
        r.write("src/billing/b.py", "b = 0\n")
        r.commit("an overlay")
        r.review_all()  # billing reviewed again, with this overlay in the tree
        r.write(OVERLAY, "Committed rule.\n")
        r.commit("the overlay changed after the review")
        tid = r.new_task("Numbers", ".agents/overlays/", L.project)
        r.start(tid)
        r.write(OVERLAY, "New rule.\n")
        r.set_project(gate="test -e src/billing/fixed.py")
        r.set_task(f"docs/tasks/{tid}-numbers.md", "base", "deadbeef" * 5)  # a tree git doesn't have
        # The unit is judged by the tree it was last reviewed at, not HEAD's or the working tree's.
        self.assertIn("Reviewed rule.", r.checklist("security", "billing"))
        self.assertIn(OVERLAY, json.loads(r.ok("review", "context", "billing", "--json"))["checksEdited"])
        # The gate is the working tree's: there is no earlier one to judge by.
        out = r.run("tasks", "built", tid)
        self.assertEqual(out.returncode, 2)
        self.assertIn("the gate (`test -e src/billing/fixed.py`) fails", out.stderr)


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class WorkflowPromptTest(unittest.TestCase):
    """review-loop.js has reviewers read the checklists, overlays and review context through the commands
    that read them from before the change, and says when the change edits the checks themselves."""

    FINDING = {"lens": "behaviour", "severity": "medium", "file": "src/a.py", "title": "D1", "type": "defect",
               "kind": "off-by-one", "scenario": "s", "fix": "f"}

    def run_loop(self, selected):
        plan = {"lenses": ["behaviour", "tests"], "quota": {"ok": True, "known": False}, "open": [], "selected": selected,
                "remainingUnits": 0, "uncovered": []}
        responses = {"plan": plan, "touched": {"files": []},
                     "fix": {"fixed": ["core#1"], "rejected": [], "assumed": [], "gatePassing": True, "gateFailures": []},
                     "delta:1": {"findings": [], "coverage": [], "skipped": []}}
        for s in selected:
            responses[f"review:{s['unit']}"] = {"findings": [self.FINDING] if s["unit"] == "core" else [], "coverage": [], "skipped": []}
            responses[f"verify:{s['unit']}"] = {"verdicts": [{"index": 0, "real": True, "reason": "yes"}]}
        stdin = json.dumps({"script": str(PLUGIN / "workflows" / "review-loop.js"), "args": {}, "responses": responses})
        out = subprocess.run(["node", str(PLUGIN / "tests" / "run_workflow.js")], input=stdin, capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        prompts = json.loads(out.stdout)["prompts"]
        # Each agent runs `discipline prompt <role>` and follows it (task harness-independence/01 moved the text
        # there from review-loop.js): what it acts on, from the plan's run.json and the inputs the workflow wrote.
        return reviewed(prompts, plan)

    def test_reviewers_read_the_checks_from_before_the_change(self):
        why = f"Changes to unit core since its last review:\n\n{EDITS}: {OVERLAY}.\n"
        prompts = self.run_loop([
            {"unit": "core", "lenses": ["behaviour", "tests"], "reason": "changed", "since": "t", "changed": ["src/a.py"],
             "why": why, "checksBase": "abc", "checksEdited": [".agents/overlays/behaviour.md"]},
            {"unit": "billing", "lenses": ["tests"], "reason": "changed", "since": "t", "changed": ["src/billing/b.py"],
             "why": "", "checksBase": "abc", "checksEdited": []}])
        review = prompts["review:core"]
        self.assertIn("`discipline review checklist behaviour --unit core`", review)
        self.assertIn("`discipline review checklist tests --unit core`", review)
        self.assertIn("`discipline review specifics --unit core`", review)
        self.assertIn("where a checklist says to read that file, read this output instead", review)
        self.assertIn(f"{EDITS} (.agents/overlays/behaviour.md)", review)
        self.assertIn(why.strip(), review)  # the context's own line rides under "Why this changed"
        self.assertNotIn(EDITS, prompts["review:billing"])
        self.assertIn("`discipline review checklist tests --unit billing`", prompts["review:billing"])
        delta = prompts["delta:1"]
        self.assertIn("`discipline review checklist behaviour --unit core`", delta)
        self.assertIn("`discipline review specifics --unit core`", delta)

    def test_the_plan_schema_carries_the_checks(self):
        text = (PLUGIN / "workflows" / "review-loop.js").read_text()
        plan = text.split("const PLAN = {", 1)[1].split("\n}\n", 1)[0]
        self.assertIn("checksBase: { type: 'string'", plan)
        self.assertIn("checksEdited: { type: 'array'", plan)


if __name__ == "__main__":
    unittest.main()
