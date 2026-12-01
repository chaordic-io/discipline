"""Tasks: the build steps of accepted proposals, what can be built next, and when a task is done (built,
then reviewed); assumptions built on and kept visible until a person confirms or reverses them. Real git
repositories, through the `discipline` command."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from discipline import frontmatter, tasks  # noqa: E402
from test_team import Repo  # noqa: E402

PROPOSAL = "---\ntitle: Invoicing\nstatus: {status}             # proposal | accepted | building | built | dropped\ndate: 2026-12-01\narea: [invoicing]\ndecisions: []\n---\n\n## Summary\n"


class TaskRepo(Repo):
    """Two units, billing (src/billing/**) and core (the rest of src/), and one proposal."""

    def __init__(self, status: str = "accepted") -> None:
        super().__init__()
        units = json.loads((self.root / ".claude/review/units.json").read_text())
        lenses = list(units["lenses"])
        units["units"] = [{"id": "billing", "include": ["src/billing/**"], "lenses": lenses},
                          {"id": "core", "include": ["src/**"], "exclude": ["src/billing/**"], "lenses": lenses}]
        self.write(".claude/review/units.json", json.dumps(units))
        self.write("src/billing/invoice.py", "total = 0\n")
        self.write("docs/proposals/invoicing.md", PROPOSAL.format(status=status))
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
        out = r.ok("tasks", "built", "invoicing/01")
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
        r.ok("tasks", "built", "invoicing/01")
        r.ok("review", "baseline", "--reason", "test")
        self.assertEqual(r.plan()["done"], 0)
        r.review_all()  # a baselined pair isn't due, so the task stays pending until the unit is named
        self.assertEqual(r.plan()["done"], 0)
        r.review_all("billing")
        self.assertEqual(r.plan()["done"], 1)
        r.ok("review", "requeue", "--lens", "security", "--reason", "checklist changed")
        pending = r.plan()["reviewPending"]
        self.assertEqual(pending, [{"id": "invoicing/01", "pairs": ["billing:security"]}])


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
        out = r.ok("tasks", "built", "invoicing/01")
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
        r.ok("tasks", "built", "invoicing/01")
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
        self.tick("  - [ ] Their own", "  - [x] Their own")  # two options ticked
        self.assertEqual(self.items()[0]["state"], "unclear")
        warns = "\n".join(json.loads(r.run("check", "--json").stdout)["warnings"])
        self.assertIn("ticked without exactly one option: docs/assumptions/invoicing.md#a1", warns)

    def test_review_questions_are_listed_under_the_proposal_that_built_the_unit(self):
        r = self.repo
        r.ok("tasks", "new", "Billing", "--proposal", "invoicing", "--owns", "src/billing/")
        r.ok("tasks", "new", "Pages", "--proposal", "invoicing", "--owns", "src/pages/")
        r.ok("tasks", "start", "invoicing/01")
        r.write("src/billing/numbers.py", "seq = 1\n")
        r.ok("tasks", "built", "invoicing/01")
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
            r.ok("tasks", "built", f"invoicing/0{n + 1}")
        r.ok("tasks", "new", "Next", "--proposal", "invoicing", "--owns", "src/billing/next/", "--depends-on", "invoicing/01",
             "invoicing/02", "invoicing/03")
        r.review_all()
        # `discipline tasks plan` in its own process, counting the reads of the ledger.
        script = ("import json, sys\nfrom discipline import review, tasks\nreads = []\nreal = review.read_jsonl\n"
                  "review.read_jsonl = lambda path: reads.append(str(path)) or real(path)\n"
                  "plan = tasks.plan(max_tasks=5)\n"
                  "print(json.dumps({'plan': plan, 'reads': reads.count(str(review.LEDGER))}))\n")
        env = {k: v for k, v in __import__("os").environ.items() if k != "CLAUDE_PROJECT_DIR"}
        env["PYTHONPATH"] = str(PLUGIN / "src")
        out = subprocess.run([sys.executable, "-c", script], cwd=r.root, capture_output=True, text=True, env=env)
        self.assertEqual(out.returncode, 0, out.stderr)
        res = json.loads(out.stdout)
        self.assertEqual(res["plan"]["done"], 3)
        self.assertEqual([t["id"] for t in res["plan"]["selected"]], ["invoicing/04"])
        self.assertEqual(res["reads"], 1)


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
