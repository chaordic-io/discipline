"""Assumption checklists: the parser over tricky inputs, render → parse round trips, how an answer is
read from the ticks, and settling an answer (in real git repositories, through the `discipline` command)."""
import contextlib
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

PLUGIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from discipline import assumptions, decisions, review, signals, tasks, trace  # noqa: E402
from test_tasks import PROPOSAL, TaskRepo  # noqa: E402

HEAD = assumptions.INTRO.format(title="Invoicing", what="the proposal", link="Proposal: x\n")


class ParseTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def checklist(self, body: str, settled: str = "", after: str = "") -> Path:
        path = self.tmp / "invoicing.md"
        path.write_text(HEAD.replace("## Open\n", "## Open\n\n" + body).replace("## Settled\n", "## Settled\n\n" + settled) + after,
                        encoding="utf-8")
        return path

    def item(self, body: str) -> assumptions.Item:
        items, _ = assumptions.parse(self.checklist(body))
        self.assertEqual(len(items), 1, body)
        return items[0]

    def test_render_then_parse_keeps_everything(self):
        ref = {"file": "src/a.py", "lens": "behaviour", "title": "Gaps?", "unit": "billing"}
        block = assumptions.render(3, "Do credit notes keep the invoice's number?", ["Keep it", "Their own"], "built", 1,
                                   task="invoicing/02", where="src/billing/credit.py:4",
                                   context="Spec 4.2 is silent.\nSecond line.", review_ref=ref)
        i = self.item(block)
        self.assertEqual((i.n, i.question, i.ticked, i.task, i.blocking, i.built, i.state()),
                         (3, "Do credit notes keep the invoice's number?", False, "invoicing/02", False, True, "open"))
        self.assertEqual(i.context, ["Spec 4.2 is silent.", "Second line."])
        self.assertEqual([(o.text, o.ticked, o.recommended, o.built) for o in i.options],
                         [("Keep it", True, True, True), ("Their own", False, False, False), ("Other:", False, False, False)])
        self.assertEqual(i.review, ref)

    def test_a_path_or_task_containing_blocking_is_not_blocking(self):
        for where, task in (("src/net/nonblocking_io.py", ""), ("src/a.py", "blocking-io/01"), ("lib/BLOCKING.md", "")):
            block = assumptions.render(1, "Q?", ["a", "b"], "built", 1, task=task, where=where)
            self.assertFalse(self.item(block).blocking, (where, task))
            self.assertTrue(self.item(assumptions.render(1, "Q?", ["a", "b"], "blocking", 1, task=task, where=where)).blocking)
        self.assertFalse(self.item(assumptions.render(1, "Is the queue non-blocking?", ["a", "b"], "open", 1)).blocking)

    def test_a_question_may_contain_bold_text(self):
        block = assumptions.render(2, "Is **net** or **gross** shown?", ["net", "gross"], "blocking", 1, where="src/a.py")
        i = self.item(block)
        self.assertEqual((i.question, i.blocking), ("Is **net** or **gross** shown?", True))

    def test_an_item_without_a_note_still_parses(self):
        i = self.item("- [ ] **A4. Old item?**\n  - [x] a _(recommended, built)_\n  - [ ] b\n")
        self.assertEqual((i.n, i.question, i.note, i.built), (4, "Old item?", "", True))

    def test_settled_numbers_count_even_with_a_section_after_settled(self):
        path = self.checklist(assumptions.render(3, "Q?", ["a", "b"], "built", 1), settled="- A1. X → a (Ann, 2026-12-01)\n",
                              after="\n## Notes\n\n- A2. not an item, just a note\n")
        items, settled = assumptions.parse(path)
        self.assertEqual(([i.n for i in items], settled), ([3], {1}))

    def tick(self, block: str, *pairs: tuple[str, str]) -> assumptions.Item:
        for old, new in pairs:
            self.assertIn(old, block)
            block = block.replace(old, new, 1)
        return self.item(block)

    def test_how_an_answer_is_read_from_the_ticks(self):
        block = assumptions.render(1, "Q?", ["Keep", "Change"], "built", 1)
        asked = ("- [ ] **A1.", "- [x] **A1.")
        self.assertEqual(self.tick(block).state(), "open")
        self.assertEqual(self.tick(block, asked).state(), "confirmed")
        self.assertEqual(self.tick(block, asked, ("  - [x] Keep", "  - [ ] Keep"), ("  - [ ] Change", "  - [x] Change")).state(), "changed")
        # The built option left ticked next to another one: the other one is the answer. (Changed from
        # "unclear" after the maintainer answered exactly this way, docs/assumptions/general.md A1, 2026-12-01.)
        left = self.tick(block, asked, ("  - [ ] Change", "  - [x] Change"))
        self.assertEqual((left.state(), left.answer()), ("changed", "Change"))
        three = assumptions.render(1, "Q?", ["Keep", "Change", "Drop"], "built", 1)
        both = self.tick(three, asked, ("  - [ ] Change", "  - [x] Change"), ("  - [ ] Drop", "  - [x] Drop"))
        self.assertEqual(both.state(), "unclear")  # two options besides the built one: which did they mean?
        said = self.tick(block, asked, ("  - [ ] Other:", "  - [x] Other: defects are always fixed"))
        self.assertEqual((said.state(), said.answer()), ("changed", "Other: defects are always fixed"))
        self.assertEqual(self.tick(block, asked, ("  - [x] Keep", "  - [ ] Keep")).state(), "unclear")  # nothing ticked
        other = (asked, ("  - [x] Keep", "  - [ ] Keep"))
        self.assertEqual(self.tick(block, *other, ("  - [ ] Other:", "  - [x] Other:")).state(), "unclear")  # no words
        for words, state in (("discuss in chat", "discuss"), ("let's discuss this", "discuss"), ("Discussion first", "discuss"),
                             ("number them like chat messages", "changed"), ("use the talk-page format", "changed"),
                             ("see docs/notes/credit.md", "changed")):
            self.assertEqual(self.tick(block, *other, ("  - [ ] Other:", f"  - [x] Other: {words}")).state(), state, words)

    def test_a_review_recommendation_repeated_among_the_options_is_listed_once(self):
        self.assertTrue(assumptions._same_option("Record them as open", "Record them as open. This is the safer option."))
        self.assertTrue(assumptions._same_option("record them as OPEN!", "Record them as open"))
        self.assertFalse(assumptions._same_option("Record", "Build them"))
        self.assertFalse(assumptions._same_option("", "Build them"))

    def test_a_link_in_other(self):
        for text, link in (("Other: see [the note](docs/notes/a.md)", "docs/notes/a.md"),
                           ("Other: https://example.invalid/x?y=1", "https://example.invalid/x?y=1"),
                           ("Other: read ../notes/credit.md first", "../notes/credit.md"),
                           ("Other: just keep it", "")):
            self.assertEqual(assumptions.Option(text, True).link, link, text)

    def test_render_refuses_too_few_options_and_a_built_option_out_of_range(self):
        with self.assertRaises(assumptions.AssumptionError):
            assumptions.render(1, "Q?", ["only"], "built", 1)
        with self.assertRaises(assumptions.AssumptionError):
            assumptions.render(1, "Q?", ["a", "b"], "built", 3)

    def test_a_checklist_that_is_not_utf8_is_reported_not_raised(self):
        path = self.checklist(assumptions.render(1, "Crédit?", ["a", "b"], "built", 1))
        path.write_bytes(path.read_text(encoding="utf-8").encode("utf-16"))
        with self.assertRaises(assumptions.AssumptionError):
            assumptions.parse(path)


class RefTest(unittest.TestCase):
    """The one reading of item references and task ids, which settle, `decisions new --from` and trace share."""

    def test_item_references(self):
        for ref in ("invoicing#a3", "invoicing.md#a3", "docs/assumptions/invoicing.md#a3", " invoicing#A3 ", "invoicing#a03"):
            self.assertEqual(assumptions.parse_ref(ref), ("invoicing", 3), ref)
        self.assertEqual(assumptions.parse_ref("general#a1"), ("general", 1))
        for ref in ("invoicing", "invoicing#3", "invoicing#a", "docs/other/x.md#a1", "", None, "invoicing/01"):
            self.assertIsNone(assumptions.parse_ref(ref), ref)

    def test_task_ids(self):
        self.assertEqual(tasks.parse_id("invoicing/02"), ("invoicing", 2))
        self.assertEqual(tasks.parse_id(" build-workflow/10 "), ("build-workflow", 10))
        for ref in ("invoicing", "invoicing/x", "a/b/01", "invoicing#a1", "", None):
            self.assertIsNone(tasks.parse_id(ref), ref)

    def test_decisions_and_trace_accept_the_same_spellings(self):
        self.assertEqual(trace.norm_ref("docs/assumptions/invoicing.md#A3"), "invoicing#a3")
        repo = TaskRepo()
        try:
            r = repo
            r.ok("assumptions", "add", "Gaps?", "--proposal", "invoicing", "--option", "Allow", "--option", "No")
            r.ok("tasks", "new", "Numbers", "--proposal", "invoicing", "--owns", "src/billing/")
            for ref in ("invoicing#a1", "invoicing#A1", "docs/assumptions/invoicing.md#a1", "invoicing/01", "invoicing/1"):
                self.assertTrue(decisions.source_exists(ref, r.root), ref)
            for ref in ("invoicing#a2", "invoicing/02", "nothing"):
                self.assertFalse(decisions.source_exists(ref, r.root), ref)
            # Every task spelling it accepts names the one task file, and trace reads it the same way.
            for ref in ("invoicing/01", "invoicing/1", "invoicing/001"):
                self.assertEqual(decisions.task_file_id(ref, r.root), "invoicing/01", ref)
                self.assertEqual(trace.norm_ref(ref), "invoicing/01", ref)
            self.assertEqual(decisions.task_file_id("invoicing/02", r.root), "")
            self.assertEqual(tasks.norm_id("x/100"), "x/100")
            self.assertEqual(tasks.norm_id(" nothing "), "nothing")
        finally:
            repo.close()


class SettleTest(unittest.TestCase):
    def setUp(self):
        self.repo = TaskRepo()

    def tearDown(self):
        self.repo.close()

    def checklist(self) -> str:
        return (self.repo.root / "docs/assumptions/invoicing.md").read_text()

    def answered_with_a_change(self) -> str:
        r = self.repo
        r.ok("assumptions", "add", "Do credit notes keep the number?", "--proposal", "invoicing",
             "--option", "Keep it", "--option", "Their own")
        text = self.checklist()
        for old, new in (("- [ ] **A1.", "- [x] **A1."), ("  - [x] Keep", "  - [ ] Keep"), ("  - [ ] Their own", "  - [x] Their own")):
            text = text.replace(old, new, 1)
        r.write("docs/assumptions/invoicing.md", text)
        return r.ok("decisions", "new", "Own numbers", "--kind", "product", "--by", "people").strip()

    def test_settle_into_a_missing_proposal_changes_nothing(self):
        r = self.repo
        dec = self.answered_with_a_change()
        before = self.checklist()
        out = r.run("assumptions", "settle", "invoicing#a1", "--decision", dec, "--people", "Ann", "--owns", "src/x/",
                    "--proposal", "typo")
        self.assertEqual(out.returncode, 2, out.stderr)
        self.assertIn("no proposal docs/proposals/typo.md", out.stderr)
        self.assertNotIn("Traceback", out.stderr)
        self.assertEqual(self.checklist(), before)  # still open, can be settled once corrected
        self.assertFalse((r.root / "docs/tasks/typo").exists())

    def test_settle_into_another_proposal(self):
        r = self.repo
        dec = self.answered_with_a_change()
        r.write("docs/proposals/credit.md", PROPOSAL.format(status="accepted").replace("Invoicing", "Credit notes"))
        out = r.ok("assumptions", "settle", "invoicing#a1", "--decision", dec, "--people", "Ann", "--owns", "src/x/",
                   "--proposal", "credit")
        self.assertIn("task credit/01 builds the answer", out)
        self.assertIn("- A1. Do credit notes keep the number? → Their own (changed from what was built)", self.checklist())

    def in_repo(self):
        """Call the functions in-process against the temporary repository (nothing written outside it)."""
        stack = contextlib.ExitStack()
        stack.enter_context(mock.patch.object(review, "ROOT", self.repo.root))
        stack.enter_context(mock.patch.object(assumptions, "DIR", self.repo.root / "docs/assumptions"))
        return stack

    def tasks_on_disk(self) -> list[str]:
        return sorted(p.relative_to(self.repo.root).as_posix() for p in (self.repo.root / "docs/tasks").rglob("*.md"))

    def test_settle_via_a_proposal_makes_no_task_and_names_the_proposal(self):
        r = self.repo
        dec = self.answered_with_a_change()
        r.write("docs/proposals/own-numbers.md", PROPOSAL.format(status="proposal").replace("Invoicing", "Own numbers"))
        before = self.tasks_on_disk()
        out = r.ok("assumptions", "settle", "invoicing#a1", "--decision", dec, "--people", "Ann",
                   "--via-proposal", "own-numbers")
        self.assertIn("settled docs/assumptions/invoicing.md#a1", out)
        self.assertIn("via docs/proposals/own-numbers.md", out)
        self.assertNotIn("task ", out.replace("no task made", ""))
        text = self.checklist()
        line = next(x for x in text.splitlines() if x.startswith("- A1. "))
        self.assertIn("→ Their own (changed from what was built) (Ann, ", line)
        self.assertTrue(line.endswith(f"→ docs/decisions/{Path(dec).name} (via docs/proposals/own-numbers.md)"), line)
        self.assertNotIn("**A1.", text)  # no open item left
        self.assertEqual(self.tasks_on_disk(), before)  # no task made
        self.assertEqual(decisions.entry(r.root / "docs/decisions" / Path(dec).name).source, "invoicing#a1")
        # The retro reads it as a changed answer: the exact "(changed from what was built)" text is kept.
        with self.in_repo():
            states = {i["ref"]: i["state"] for i in signals.assumption_items(r.root)}
        self.assertEqual(states["invoicing#a1"], "changed")

    def test_settle_via_a_proposal_leaves_the_task_a_blocking_question_held_back_alone(self):
        r = self.repo
        r.ok("tasks", "new", "Delete invoices", "--proposal", "invoicing", "--owns", "src/billing/")
        r.ok("assumptions", "add", "May sent invoices be deleted?", "--proposal", "invoicing", "--blocking",
             "--task", "invoicing/01", "--option", "No, only voided", "--option", "Yes, by admins")
        text = self.checklist()
        r.write("docs/assumptions/invoicing.md", text.replace("- [ ] **A1.", "- [x] **A1.").replace(
            "  - [ ] Yes, by admins", "  - [x] Yes, by admins"))
        r.write("docs/proposals/deletion.md", PROPOSAL.format(status="proposal").replace("Invoicing", "Deletion"))
        dec = r.ok("decisions", "new", "Admins may delete", "--kind", "product", "--by", "people").strip()
        # Review finding records#1/method#2 (assumed 2026-12-30, docs/assumptions/settle-via-proposal.md#a3): while
        # the task is ready, settling would free it to be built without the answer, so it is refused first.
        checklist, tasks_before = self.checklist(), self.tasks_on_disk()
        out = r.run("assumptions", "settle", "invoicing#a1", "--decision", dec, "--people", "Ann",
                    "--via-proposal", "deletion")
        self.assertEqual(out.returncode, 2, out.stderr)
        self.assertIn("docs/assumptions/invoicing.md#a1 holds back task invoicing/01, which would then be built from a brief without "
                      "this answer: set it aside first (`discipline tasks set invoicing/01 blocked --reason", out.stderr)
        self.assertEqual((self.checklist(), self.tasks_on_disk()), (checklist, tasks_before))
        r.ok("tasks", "set", "invoicing/01", "blocked", "--reason", "superseded by docs/proposals/deletion.md (invoicing#a1)")
        brief = (r.root / "docs/tasks/invoicing/01-delete-invoices.md").read_text()
        before = self.tasks_on_disk()
        r.ok("assumptions", "settle", "invoicing#a1", "--decision", dec, "--people", "Ann",
             "--via-proposal", "docs/proposals/deletion.md")  # a path works as a name
        self.assertEqual((r.root / "docs/tasks/invoicing/01-delete-invoices.md").read_text(), brief)
        self.assertEqual(self.tasks_on_disk(), before)
        self.assertIn("(task invoicing/01) (via docs/proposals/deletion.md)", self.checklist())
        plan = json.loads(r.ok("tasks", "plan"))  # still set aside: not built from the old brief
        self.assertEqual(([t["id"] for t in plan["selected"]], [t["id"] for t in plan["blocked"]]), ([], ["invoicing/01"]))

    def test_settle_via_a_proposal_goes_ahead_once_the_held_task_is_dropped(self):
        r = self.repo
        r.ok("tasks", "new", "Delete invoices", "--proposal", "invoicing", "--owns", "src/billing/")
        r.ok("assumptions", "add", "May sent invoices be deleted?", "--proposal", "invoicing", "--blocking",
             "--task", "invoicing/01", "--option", "No, only voided", "--option", "Yes, by admins")
        r.write("docs/assumptions/invoicing.md", self.checklist().replace("- [ ] **A1.", "- [x] **A1.").replace(
            "  - [ ] Yes, by admins", "  - [x] Yes, by admins"))
        r.write("docs/proposals/deletion.md", PROPOSAL.format(status="proposal").replace("Invoicing", "Deletion"))
        dec = r.ok("decisions", "new", "Admins may delete", "--kind", "product", "--by", "people").strip()
        r.ok("tasks", "set", "invoicing/01", "dropped")
        r.ok("assumptions", "settle", "invoicing#a1", "--decision", dec, "--people", "Ann", "--via-proposal", "deletion")
        self.assertIn("(via docs/proposals/deletion.md)", self.checklist())

    def test_settle_via_a_proposal_is_refused_with_nothing_changed(self):
        r = self.repo
        dec = self.answered_with_a_change()
        r.write("docs/proposals/own-numbers.md", PROPOSAL.format(status="proposal").replace("Invoicing", "Own numbers"))
        before, tasks_before = self.checklist(), self.tasks_on_disk()

        def unchanged():
            self.assertEqual(self.checklist(), before)
            self.assertEqual(self.tasks_on_disk(), tasks_before)

        out = r.run("assumptions", "settle", "invoicing#a1", "--decision", dec, "--people", "Ann", "--via-proposal", "typo")
        self.assertEqual(out.returncode, 2, out.stderr)
        self.assertIn("no proposal docs/proposals/typo.md: write it first", out.stderr)
        self.assertNotIn("Traceback", out.stderr)
        unchanged()
        out = r.run("assumptions", "settle", "invoicing#a1", "--decision", dec, "--people", "Ann",
                    "--via-proposal", "own-numbers", "--owns", "src/x/")
        self.assertEqual(out.returncode, 2)  # argparse: not allowed with each other
        self.assertIn("not allowed with argument", out.stderr)
        unchanged()
        with self.in_repo(), self.assertRaisesRegex(assumptions.AssumptionError, "makes no task: leave out --owns"):
            assumptions.settle("invoicing#a1", dec, ["Ann"], owns=["src/x/"], via_proposal="own-numbers")
        unchanged()
        # A confirmed answer: nothing for a proposal to change.
        r.write("docs/assumptions/invoicing.md", before.replace("  - [x] Their own", "  - [ ] Their own")
                .replace("  - [ ] Keep it", "  - [x] Keep it"))
        before = self.checklist()
        out = r.run("assumptions", "settle", "invoicing#a1", "--decision", dec, "--people", "Ann",
                    "--via-proposal", "own-numbers")
        self.assertEqual(out.returncode, 2)
        self.assertIn("confirms what was built: there is nothing for a proposal to change", out.stderr)
        unchanged()

    def test_a_settled_entry_goes_into_settled_even_when_a_section_follows_it(self):
        r = self.repo
        dec = self.answered_with_a_change()
        r.write("docs/assumptions/invoicing.md", self.checklist().replace("  - [x] Their own", "  - [ ] Their own")
                .replace("  - [ ] Keep it", "  - [x] Keep it") + "\n## Notes\n\nfree text\n")
        r.ok("assumptions", "settle", "invoicing#a1", "--decision", dec, "--people", "Ann")
        text = self.checklist()
        self.assertLess(text.index("- A1. Do credit"), text.index("## Notes"))
        self.assertGreater(text.index("- A1. Do credit"), text.index("## Settled"))
        out = r.ok("assumptions", "add", "Next?", "--proposal", "invoicing", "--option", "a", "--option", "b")
        self.assertEqual(out.splitlines()[0], "docs/assumptions/invoicing.md#a2")  # A1 is not reused

    def test_blocking_needs_the_task_it_holds_back(self):
        r = self.repo
        out = r.run("assumptions", "add", "Delete sent invoices?", "--unit", "billing", "--option", "void", "--option", "delete",
                    "--blocking")
        self.assertEqual(out.returncode, 2)
        self.assertIn("--task", out.stderr)
        self.assertEqual(sorted(p.name for p in (r.root / "docs/assumptions").glob("*.md") if p.name != "README.md"), [])

    def test_an_unreadable_checklist_is_a_warning_not_a_crash(self):
        r = self.repo
        r.ok("assumptions", "add", "Crédit?", "--proposal", "invoicing", "--option", "a", "--option", "b")
        path = r.root / "docs/assumptions/invoicing.md"
        path.write_bytes(path.read_text(encoding="utf-8").encode("utf-16"))  # e.g. saved by an editor on Windows
        out = r.run("check", "--json")
        self.assertNotIn("Traceback", out.stderr)
        self.assertIn("docs/assumptions/invoicing.md: unreadable (not UTF-8 text)", "\n".join(json.loads(out.stdout)["warnings"]))
        self.assertEqual(r.run("assumptions").returncode, 0)

    def test_review_items_whose_proposal_is_gone_go_to_general(self):
        r = self.repo
        r.ok("tasks", "new", "Billing", "--proposal", "invoicing", "--owns", "src/billing/")
        r.ok("tasks", "start", "invoicing/01")
        r.write("src/billing/numbers.py", "seq = 1\n")
        r.ok("tasks", "built", "invoicing/01", "--no-tests", "fixture code; these tests are about other behaviour")
        (r.root / "docs/proposals/invoicing.md").unlink()  # renamed or removed since
        rows = [{"unit": "billing", "lens": "behaviour", "file": "src/billing/numbers.py", "title": f"Gaps {n}?", "status": "assumed",
                 "scenario": "spec silent", "fix": "allow", "options": ["allow", "no"]} for n in (1, 2)]
        q = r.root / "q.json"
        q.write_text(json.dumps(rows))
        out = r.run("review", "record", str(q))
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("recorded 2", out.stdout)
        text = (r.root / "docs/assumptions/general.md").read_text()
        self.assertIn("**A1. Gaps 1?**", text)
        self.assertIn("**A2. Gaps 2?**", text)


if __name__ == "__main__":
    unittest.main()
