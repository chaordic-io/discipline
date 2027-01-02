"""`discipline review context <unit>`: why a review unit changed since its last review, for the review
loop's reviewers, skeptics and delta reviewer (docs/proposals/gate-speed.md §3.5; decision
docs/decisions/2026-12-14-gate-speed-answers-reviewers-always-know-why-code-changed.md). Real git
repositories in temporary folders, through the `discipline` command; the workflow's prompts through
tests/run_workflow.js."""
import json
import shutil
import subprocess
import sys
import time
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_tasks import TaskRepo  # noqa: E402
from test_prompt import reviewed  # noqa: E402
from test_team import L  # noqa: E402


class ContextRepo(TaskRepo):
    """Units billing (src/billing/**) and core (the rest of src/), both reviewed once, and one accepted
    proposal titled Invoicing."""

    def __init__(self, reviewed: bool = True) -> None:
        super().__init__()
        if reviewed:
            self.review_all()

    def context(self, unit: str) -> dict:
        return json.loads(self.ok("review", "context", unit, "--json"))

    def text(self, unit: str) -> str:
        return self.ok("review", "context", unit)

    def build_task(self, title: str, owns: list[str], files: dict[str, str], brief: str = "") -> str:
        """A task created, started, its files written and marked built, as the build loop does."""
        path = self.ok("tasks", "new", title, "--proposal", "invoicing", "--owns", *owns,
                       "--acceptance", next(f for f in files if "test_" in f)).strip()
        tid = f"invoicing/{Path(path).name[:2]}"
        if brief:
            text = (self.root / path).read_text()
            self.write(path, text.replace("## Brief\n\n", f"## Brief\n\n{brief}\n\n", 1))
        self.ok("tasks", "start", tid)
        for rel, body in files.items():
            self.write(rel, body)
        self.ok("tasks", "built", tid)
        return tid


class TasksTest(unittest.TestCase):
    def setUp(self):
        self.repo = ContextRepo()

    def tearDown(self):
        self.repo.close()

    def test_a_task_built_since_the_last_review_is_listed_with_its_intent(self):
        r = self.repo
        tid = r.build_task("Invoice numbers", ["src/billing/"],
                           {"src/billing/numbers.py": "seq = 1\n", "src/billing/test_numbers.py": "def test(): pass\n"},
                           brief="Number invoices from a sequence, without gaps.")
        r.ok("assumptions", "add", "Gaps after a cancelled invoice?", "--proposal", "invoicing", "--task", tid,
             "--option", "No gaps", "--option", "Allow gaps")
        ctx = r.context("billing")
        self.assertTrue(ctx["reviewed"])
        [t] = ctx["tasks"]
        self.assertEqual((t["id"], t["title"]), ("invoicing/01", "Invoice numbers"))
        self.assertEqual(t["brief"], "Number invoices from a sequence, without gaps.")
        self.assertEqual(t["acceptance"], ["src/billing/test_numbers.py"])
        self.assertEqual(t["proposal"], {"path": "docs/proposals/invoicing.md", "title": "Invoicing"})
        self.assertEqual([(a["ref"], a["question"], a["built"]) for a in t["assumptions"]],
                         [("invoicing#a1", "Gaps after a cancelled invoice?", "No gaps")])
        # The task's own files are explained by it: neither a commit nor "uncommitted" is listed for them.
        self.assertEqual((ctx["commits"], ctx["uncommitted"]), ([], []))
        md = r.text("billing")
        self.assertIn("Task invoicing/01: Invoice numbers", md)
        self.assertIn("Proposal: Invoicing (docs/proposals/invoicing.md)", md)
        self.assertIn("    Number invoices from a sequence, without gaps.", md)
        self.assertIn("invoicing#a1 (open): Gaps after a cancelled invoice? Built: No gaps", md)
        self.assertIn("don't raise them again", md)
        # The other unit didn't change: nothing to say, and no error.
        self.assertEqual(r.text("core"), "")

    def test_a_task_spanning_two_units_is_listed_in_both(self):
        r = self.repo
        r.build_task("Totals", ["src/billing/", "src/shared/"],
                     {"src/billing/totals.py": "t = 1\n", "src/shared/money.py": "m = 1\n",
                      "src/billing/test_totals.py": "def test(): pass\n"})
        self.assertEqual([t["id"] for t in r.context("billing")["tasks"]], ["invoicing/01"])
        self.assertEqual([t["id"] for t in r.context("core")["tasks"]], ["invoicing/01"])

    def test_a_task_reviewed_since_it_was_built_is_no_longer_listed(self):
        r = self.repo
        r.build_task("Invoice numbers", ["src/billing/"],
                     {"src/billing/numbers.py": "seq = 1\n", "src/billing/test_numbers.py": "def test(): pass\n"})
        r.review_all()
        self.assertEqual(r.context("billing")["tasks"], [])
        # Committing the reviewed code (what `build commit` does after the review) explains nothing new.
        r.commit("Invoice numbers\n\nTask: invoicing/01\nProposal: invoicing")
        self.assertEqual(r.text("billing"), "")


class CommitsTest(unittest.TestCase):
    def setUp(self):
        self.repo = ContextRepo()

    def tearDown(self):
        self.repo.close()

    def test_commits_with_and_without_trailers(self):
        r = self.repo
        r.ok("tasks", "new", "Rounding", "--proposal", "invoicing", "--owns", "src/billing/")
        r.write("src/a.py", "a = 2\n")
        r.commit("Round half up\n\nThe spec says so.\n\nTask: invoicing/1\nProposal: docs/proposals/invoicing.md")
        r.write("src/b.py", "b = 2\n")
        r.commit("Quick fix by hand")
        ctx = r.context("core")
        self.assertEqual(ctx["tasks"], [])
        hand, trailed = ctx["commits"]  # newest first
        self.assertEqual((hand["files"], hand["tasks"], hand["proposals"]), (["src/b.py"], [], []))
        self.assertEqual(hand["message"], "Quick fix by hand")
        self.assertEqual(trailed["files"], ["src/a.py"])
        self.assertEqual(trailed["tasks"], [{"id": "invoicing/01", "title": "Rounding",
                                             "proposal": {"path": "docs/proposals/invoicing.md", "title": "Invoicing"}}])
        self.assertEqual(trailed["proposals"], [{"path": "docs/proposals/invoicing.md", "title": "Invoicing"}])
        self.assertIn("The spec says so.", trailed["message"])
        md = r.text("core")
        self.assertIn("No `Task:` or `Proposal:` trailer.", md)
        self.assertIn("Names task invoicing/01 (Rounding); proposal Invoicing (docs/proposals/invoicing.md)", md)
        # Another unit's commits are not this unit's.
        self.assertEqual(r.text("billing"), "")

    def test_a_commit_whose_change_was_undone_explains_nothing(self):
        r = self.repo
        r.write("src/a.py", "a = 2\n")
        r.commit("try")
        r.write("src/a.py", "a = 1\n")
        r.commit("undo")
        self.assertEqual(r.context("core")["commits"], [])

    def test_uncommitted_changes_are_said_to_be_uncommitted(self):
        r = self.repo
        r.write("src/b.py", "b = 3\n")
        r.write("src/new.py", "n = 1\n")
        ctx = r.context("core")
        self.assertEqual((ctx["commits"], ctx["uncommitted"]), ([], ["src/b.py", "src/new.py"]))
        self.assertIn("Uncommitted changes, no reason recorded: src/b.py, src/new.py", r.text("core"))

    def test_the_bounds(self):
        r = self.repo
        for i in range(12):
            r.write("src/a.py", f"a = {i + 10}\n")
            r.commit(f"change {i}\n\n" + "\n".join(f"line {n}" for n in range(80)))
        ctx = r.context("core")
        self.assertEqual(len(ctx["commits"]), 10)
        self.assertEqual(ctx["moreCommits"], 2)
        self.assertEqual(ctx["commits"][0]["message"].splitlines()[0], "change 11")
        lines = ctx["commits"][0]["message"].splitlines()
        self.assertEqual((len(lines), lines[-1]), (61, "… (22 more lines)"))
        self.assertIn("(2 older commits not listed)", r.text("core"))


class WhatDiffersFromTheReviewTest(unittest.TestCase):
    """What changed is what differs from the tree the unit was reviewed at, not what is dated after it."""

    def setUp(self):
        self.repo = ContextRepo()

    def tearDown(self):
        self.repo.close()

    def review_later(self, ms: int = 3_600_000) -> None:
        """Move the last reviews `ms` into the future: every commit and task so far is dated before them."""
        for name in ("trees.jsonl", "ledger.jsonl"):
            path = self.repo.root / L.review / name
            rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
            path.write_text("".join(json.dumps({**row, "at": int(row["at"]) + ms}) + "\n" for row in rows))

    def test_a_branch_merged_after_the_review_is_explained_although_its_commits_are_older(self):
        # Regression: commits and tasks were chosen by date, and a merge keeps the branch's earlier dates.
        r = self.repo
        r.commit("reviewed")
        r.git("checkout", "-q", "-b", "feature")
        tid = r.build_task("Invoice numbers", ["src/billing/"],
                           {"src/billing/numbers.py": "seq = 1\n", "src/billing/test_numbers.py": "def test(): pass\n"})
        r.commit(f"Invoice numbers\n\nTask: {tid}")
        r.write("src/a.py", "a = 5\n")
        r.commit("Tidy a by hand")
        r.git("checkout", "-q", "main")
        r.write("src/b.py", "b = 5\n")
        r.commit("Main work")
        r.git("merge", "-q", "--no-ff", "--no-edit", "feature")
        self.review_later()
        billing = r.context("billing")
        self.assertEqual([t["id"] for t in billing["tasks"]], [tid])
        self.assertEqual(billing["commits"], [])  # the task's own commit: its files are what it built
        core = r.context("core")
        self.assertEqual(sorted((c["message"], tuple(c["files"])) for c in core["commits"]),
                         [("Main work", ("src/b.py",)), ("Tidy a by hand", ("src/a.py",))])

    def test_commits_before_the_review_are_left_out_whatever_their_order(self):
        r = self.repo
        r.write("src/a.py", "a = 2\n")
        r.commit("before the review")
        r.review_all()
        r.write("src/a.py", "a = 3\n")
        r.commit("after the review")
        self.assertEqual([c["message"] for c in r.context("core")["commits"]], ["after the review"])

    def test_commits_before_a_review_of_uncommitted_content_are_left_out(self):
        # Regression: when no commit ever held the reviewed content (an edit made before `review mark` and
        # changed again before committing), every commit that touched the file was listed as after the review.
        r = self.repo
        r.write("src/a.py", "a = 11\n")
        r.commit("ancient one")
        r.write("src/a.py", "a = 12\n")
        r.commit("ancient two")
        time.sleep(1.1)  # commit dates have whole seconds: one in the review's second may be after it
        r.write("src/a.py", "a = 13\n")
        r.review_all()
        r.write("src/a.py", "a = 14\n")
        r.commit("after the review")
        self.assertEqual([c["message"] for c in r.context("core")["commits"]], ["after the review"])

    def test_a_hand_commit_after_a_task_was_built_is_listed(self):
        # Regression: every file under a built task's owned paths counted as explained by the task.
        r = self.repo
        tid = r.build_task("Invoice numbers", ["src/billing/"],
                           {"src/billing/numbers.py": "seq = 1\n", "src/billing/test_numbers.py": "def test(): pass\n"})
        r.write("src/billing/numbers.py", "seq = 2  # quick hack\n")
        r.commit("quick hack")
        ctx = r.context("billing")
        self.assertEqual([t["id"] for t in ctx["tasks"]], [tid])
        [c] = ctx["commits"]
        self.assertEqual((c["message"], c["files"]), ("quick hack", ["src/billing/numbers.py"]))

    def test_an_uncommitted_hand_edit_after_a_task_was_built_is_listed(self):
        r = self.repo
        r.build_task("Invoice numbers", ["src/billing/"],
                     {"src/billing/numbers.py": "seq = 1\n", "src/billing/test_numbers.py": "def test(): pass\n"})
        r.write("src/billing/numbers.py", "seq = 2  # quick hack\n")
        self.assertEqual(r.context("billing")["uncommitted"], ["src/billing/numbers.py"])


class FallbackTest(unittest.TestCase):
    """The review recorded only in the ledger, and a reviewed tree that is gone: dates decide."""

    def setUp(self):
        self.repo = ContextRepo(reviewed=False)
        time.sleep(1.1)  # commit dates have whole seconds: one in the review's second may be after it
        self.repo.review_all()

    def tearDown(self):
        self.repo.close()

    def ledger_at(self, unit: str) -> int:
        rows = [json.loads(line) for line in (self.repo.root / f"{L.review}/ledger.jsonl").read_text().splitlines() if line.strip()]
        return max(int(row["at"]) for row in rows if row.get("unit") == unit and not row.get("requeue"))

    def test_a_review_only_in_the_ledger_counts_from_its_latest_review_not_a_requeue(self):
        r = self.repo
        (r.root / f"{L.review}/trees.jsonl").unlink()
        reviewed = self.ledger_at("core")
        lens = r.read_config("units")["units"][1]["lenses"][0]
        r.ok("review", "requeue", "--lens", lens, "--unit", "core", "--reason", "checklist changed")
        r.write("src/a.py", "a = 2\n")
        r.commit("after the review")
        ctx = r.context("core")
        self.assertEqual(ctx["since"], reviewed)
        self.assertEqual([c["message"] for c in ctx["commits"]], ["after the review"])

    def test_a_pruned_review_tree_still_lists_the_commits_since_the_review(self):
        r = self.repo
        path = r.root / f"{L.review}/trees.jsonl"
        rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
        path.write_text("".join(json.dumps({**row, "tree": "1" * 40}) + "\n" for row in rows))
        r.write("src/a.py", "a = 2\n")
        r.commit("after the review")
        r.write("src/b.py", "b = 2\n")
        ctx = r.context("core")
        self.assertTrue(ctx["reviewed"])
        self.assertEqual(([c["message"] for c in ctx["commits"]], ctx["uncommitted"]), (["after the review"], ["src/b.py"]))


class BoundsTest(unittest.TestCase):
    def setUp(self):
        self.repo = ContextRepo()

    def tearDown(self):
        self.repo.close()

    def test_at_most_ten_tasks_newest_first_and_briefs_cut_at_sixty_lines(self):
        r = self.repo
        brief = "\n".join(f"step {n}" for n in range(75))
        for i in range(11):
            r.build_task(f"Task {i}", ["src/billing/"],
                         {f"src/billing/m{i}.py": "x = 1\n", f"src/billing/test_m{i}.py": "def test(): pass\n"}, brief=brief)
        ctx = r.context("billing")
        self.assertEqual([t["title"] for t in ctx["tasks"]], [f"Task {i}" for i in range(10, 0, -1)])
        self.assertEqual(ctx["moreTasks"], 1)
        lines = ctx["tasks"][0]["brief"].splitlines()
        self.assertEqual((len(lines), lines[59], lines[-1]), (61, "step 59", "… (15 more lines)"))
        self.assertIn("(1 older tasks not listed)", r.text("billing"))


class NeverReviewedTest(unittest.TestCase):
    def setUp(self):
        self.repo = ContextRepo(reviewed=False)

    def tearDown(self):
        self.repo.close()

    def test_a_never_reviewed_unit_gets_the_proposals_whose_tasks_own_its_paths(self):
        r = self.repo
        self.assertEqual(r.text("billing"), "")  # nothing known yet: empty, never an error
        r.ok("tasks", "new", "Invoice numbers", "--proposal", "invoicing", "--owns", "src/billing/")
        ctx = r.context("billing")
        self.assertFalse(ctx["reviewed"])
        self.assertEqual(ctx["proposals"], [{"path": "docs/proposals/invoicing.md", "title": "Invoicing"}])
        self.assertEqual((ctx["commits"], ctx["uncommitted"]), ([], []))
        md = r.text("billing")
        self.assertIn("Unit billing has never been reviewed.", md)
        self.assertIn("- Invoicing (docs/proposals/invoicing.md)", md)
        self.assertEqual(r.text("core"), "")

    def test_the_plan_carries_each_units_context_as_why(self):
        r = self.repo
        r.ok("tasks", "new", "Invoice numbers", "--proposal", "invoicing", "--owns", "src/billing/")
        plan = json.loads(r.ok("review", "plan", "--max-units", "10"))
        why = {s["unit"]: s["why"] for s in plan["selected"]}
        self.assertEqual(why["billing"], r.text("billing"))
        self.assertEqual(why["core"], "")

    def test_unreadable_records_never_stop_the_plan(self):
        r = self.repo
        (r.root / "docs/proposals/broken.md").mkdir()  # a proposal that can't be read
        out = r.run("review", "plan", "--max-units", "10")
        self.assertEqual(out.returncode, 0, out.stderr)
        for s in json.loads(out.stdout)["selected"]:
            self.assertTrue(s["why"].startswith("(the review context could not be read"), s["why"])

    def test_an_unknown_unit_is_an_error(self):
        out = self.repo.run("review", "context", "nope")
        self.assertNotEqual(out.returncode, 0)
        self.assertIn("unknown unit nope", out.stderr)


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class WorkflowPromptTest(unittest.TestCase):
    """review-loop.js puts the plan's `why` under "Why this changed" in the reviewer's, the skeptic's and
    the delta reviewer's prompts."""

    WHY = "Changes to unit core since its last review:\n\nTask invoicing/01: Rounding (built 2026-12-14)\n"
    FINDING = {"lens": "behaviour", "severity": "medium", "file": "src/a.py", "title": "D1", "type": "defect",
               "kind": "off-by-one", "scenario": "s", "fix": "f"}

    def run_loop(self, selected):
        plan = {"lenses": ["behaviour"], "quota": {"ok": True, "known": False}, "open": [], "selected": selected,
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

    def test_reviewer_skeptic_and_delta_reviewer_know_why_the_code_changed(self):
        prompts = self.run_loop([{"unit": "core", "lenses": ["behaviour"], "reason": "changed", "since": "t", "changed": ["src/a.py"],
                                  "why": self.WHY}])
        for label in ("review:core", "verify:core", "delta:1"):
            self.assertIn("Why this changed (`discipline review context <unit>`):\n" + self.WHY.strip(), prompts[label], label)
        review = prompts["review:core"]
        self.assertIn("it should do what its task asked, and nothing more", review)
        self.assertIn("do not raise them as questions again", review)
        self.assertIn("A change in behaviour that no task, commit message or proposal there explains is itself worth a finding", review)
        self.assertIn("a change that does more than its task asked", prompts["verify:core"])
        self.assertIn("an assumption listed under \"Why this changed\"", prompts["verify:core"])
        self.assertIn("keep to that intent", prompts["delta:1"])

    def test_a_change_nothing_explains_and_a_first_review(self):
        prompts = self.run_loop([{"unit": "core", "lenses": ["behaviour"], "reason": "changed", "since": "t", "changed": ["src/a.py"], "why": ""},
                                 {"unit": "billing", "lenses": ["behaviour"], "reason": "never reviewed", "why": ""}])
        self.assertIn("Unit core: no task, commit message or proposal on record explains these changes.", prompts["review:core"])
        first = prompts["review:billing"]
        self.assertIn("Unit billing has never been reviewed; no task or proposal on record names its paths.", first)
        self.assertNotIn("itself worth a finding", first)

    def test_a_unit_due_with_no_changed_files_is_not_said_to_have_unexplained_changes(self):
        # Regression: a unit due for a new lens, a requeue or a changed context file was said to have
        # changes no record explains, and the reviewer was invited to raise findings about them.
        prompts = self.run_loop([{"unit": "core", "lenses": ["behaviour"], "reason": "changed", "since": "t", "changed": [], "why": ""},
                                 {"unit": "billing", "lenses": ["behaviour"], "reason": "changed", "why": ""}])
        lens_only, full = prompts["review:core"], prompts["review:billing"]
        self.assertIn("Unit core: its files have not changed since its last review; it is due because a lens, a checklist "
                      "or a context file changed.", lens_only)
        self.assertIn("Unit billing: no change to its files since its last review is on record; it is reviewed in full.", full)
        for prompt in (lens_only, full, prompts["verify:core"]):
            self.assertNotIn("no task, commit message or proposal on record explains these changes", prompt)
        for prompt in (lens_only, full):
            self.assertNotIn("itself worth a finding", prompt)

    def test_a_unit_whose_only_change_is_a_context_file_is_not_said_to_have_unexplained_changes(self):
        # Regression: the plan's `changed` includes the lenses' context files (CHANGELOG.md for the
        # contracts lens), so a unit due only because its contract changed was treated as changed.
        prompts = self.run_loop([{"unit": "core", "lenses": ["behaviour"], "reason": "changed", "since": "t",
                                  "changed": ["CHANGELOG.md"], "ownChanged": [], "why": ""}])
        prompt = prompts["review:core"]
        self.assertIn("it is due because a lens, a checklist or a context file changed", prompt)
        self.assertNotIn("no task, commit message or proposal on record explains these changes", prompt)
        self.assertNotIn("itself worth a finding", prompt)

    def test_files_a_unit_took_in_are_named_as_existing_code_not_unexplained_changes(self):
        # Regression (review-loop#1): the plan's `newlyCovered` was dropped, so a module a widened unit
        # took in looked like a new file no record explains, and drew "unexplained change" findings.
        prompts = self.run_loop([{"unit": "core", "lenses": ["behaviour"], "reason": "changed", "since": "t",
                                  "changed": ["src/old.py"], "ownChanged": ["src/old.py"], "newlyCovered": ["src/old.py"],
                                  "why": ""}])
        for key in ("review:core", "verify:core"):
            prompt = prompts[key]
            # The units file by no format's name (docs/SPEC.md §6.2 "its paths in the units file widened"; decision
            # 2026-12-30-configs-people-edit-are-yaml-read-by-our-own-strict-subset-p: units.json is the older format).
            self.assertIn("Unit core took in these files since its last review (its paths in the units file were widened): "
                          "src/old.py.", prompt)
            self.assertIn("they are existing code, not a change: read them in full", prompt)
            self.assertIn("Unit core: its only change since its last review is the files it took in, below.", prompt)
            self.assertNotIn("no task, commit message or proposal on record explains these changes", prompt)
        self.assertNotIn("itself worth a finding", prompts["review:core"])

    def test_a_taken_in_file_that_was_also_edited_is_still_an_unexplained_change(self):
        # Regression (delta1#1): every taken-in file was dropped from the unit's own changes, so an edit to
        # one that no record explains (the edit that widened the unit) was reviewed as long-standing code.
        prompts = self.run_loop([{"unit": "core", "lenses": ["behaviour"], "reason": "changed", "since": "t",
                                  "changed": ["src/new.py", "src/old.py"], "ownChanged": ["src/new.py", "src/old.py"],
                                  "newlyCovered": ["src/new.py", "src/old.py"], "newlyCoveredChanged": ["src/new.py"],
                                  "why": ""}])
        for key in ("review:core", "verify:core"):
            prompt = prompts[key]
            self.assertIn("no task, commit message or proposal on record explains these changes", prompt)
            self.assertIn("Unit core took in these files since its last review", prompt)
            self.assertIn("Of these, src/new.py also changed since that review: that change is a change of the unit "
                          "like any other, not existing code.", prompt)
            self.assertNotIn("its only change since its last review is the files it took in", prompt)
        self.assertIn("itself worth a finding", prompts["review:core"])
        # A file the plan says changed but the unit didn't take in is not named as taken in and edited.
        prompts = self.run_loop([{"unit": "core", "lenses": ["behaviour"], "reason": "changed", "since": "t",
                                  "changed": ["src/old.py"], "ownChanged": ["src/old.py"], "newlyCovered": ["src/old.py"],
                                  "newlyCoveredChanged": ["src/other.py", 3], "why": ""}])
        self.assertNotIn("Of these,", prompts["review:core"])
        self.assertNotIn("itself worth a finding", prompts["review:core"])

    def test_a_unit_that_took_in_files_and_changed_others_is_still_changed(self):
        prompts = self.run_loop([{"unit": "core", "lenses": ["behaviour"], "reason": "changed", "since": "t",
                                  "changed": ["src/a.py", "src/old.py"], "ownChanged": ["src/a.py", "src/old.py"],
                                  "newlyCovered": ["src/old.py"], "why": ""}])
        prompt = prompts["review:core"]
        self.assertIn("no task, commit message or proposal on record explains these changes", prompt)
        self.assertIn("itself worth a finding", prompt)
        self.assertIn("Unit core took in these files since its last review", prompt)

    def test_the_delta_reviewer_gets_only_the_context_of_the_units_the_fixer_worked_on(self):
        prompts = self.run_loop([{"unit": "core", "lenses": ["behaviour"], "reason": "changed", "since": "t", "changed": ["src/a.py"],
                                  "why": self.WHY},
                                 {"unit": "billing", "lenses": ["behaviour"], "reason": "changed", "since": "t",
                                  "changed": ["src/billing/x.py"], "why": "Changes to unit billing: nothing the fixer touched.\n"}])
        self.assertIn(self.WHY.strip(), prompts["delta:1"])
        self.assertNotIn("nothing the fixer touched", prompts["delta:1"])
        self.assertIn("nothing the fixer touched", prompts["review:billing"])

    def test_a_plan_without_why_still_runs(self):
        prompts = self.run_loop([{"unit": "core", "lenses": ["behaviour"], "reason": "changed"}])
        self.assertIn("Why this changed", prompts["review:core"])

    def test_the_plan_schema_asks_for_why(self):
        text = (PLUGIN / "workflows" / "review-loop.js").read_text()
        plan = text.split("const PLAN = {", 1)[1].split("\n}\n", 1)[0]
        self.assertIn("why: { type: 'string'", plan)
        self.assertIn("newlyCovered: { type: 'array'", plan)
        self.assertIn("newlyCoveredChanged: { type: 'array'", plan)


if __name__ == "__main__":
    unittest.main()
