"""Proposals: recording a person's acceptance, the structure check and returning a thin proposal
(docs/proposals/accept-to-build.md §3.1, §3.5, build steps 1 and 3). The text edits are tested as pure functions; the command against
real git repositories in temporary folders."""
import datetime as dt
import json
import random
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
REPO = PLUGIN.parents[1]
sys.path.insert(0, str(PLUGIN / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from discipline import frontmatter, proposals  # noqa: E402
from test_team import Repo  # noqa: E402

TEMPLATE = (PLUGIN / "skills/bootstrap/templates/docs/proposals/TEMPLATE.md").read_text()

FILLED = """---
title: Invoicing
status: proposal             # proposal | accepted | building | built | dropped
date: 2026-12-01
accepted-by:                 # who accepted it (names or roles); set by `discipline proposals accept`
accepted:                    # the date it was accepted
area: [invoicing]            # the area
decisions: []
---

## Request

The owner asked for invoices, 2026-12-01.

## Purpose fit

<!-- How this serves the purpose. -->
Teams bill their customers.

## 3. Design

Numbers per tenant.

## 6. Build steps

<!-- Numbered. -->
| # | Step | Estimate |
|---|---|---|
| 1 | Invoice numbers | 1 h |
| 2 | | |

## Q. Questions for the user

1. **Numbering.** Options: (a) per tenant *(recommended)*, (b) global.
2. **Prefix.** Options: (a) none *(recommended)*, (b) the year.

## Q-a. Answers

<!-- Filled in when the user answers. -->

## Built

<!-- Conventions. -->
"""


def body(text: str) -> str:
    return frontmatter.strip(text)


def without(text: str, heading: str) -> str:
    """`text` with the content of the section `heading` replaced by a template comment."""
    start = text.index(f"## {heading}\n") + len(f"## {heading}\n")
    end = text.index("\n## ", start)
    return text[:start] + "\n<!-- to fill in -->\n" + text[end:]


class StructureTest(unittest.TestCase):
    def test_the_empty_template_misses_every_required_section(self):
        self.assertEqual(proposals.structure(TEMPLATE), ["Request", "Purpose fit", "Design", "Build steps"])
        self.assertEqual(proposals.structure((REPO / "docs/proposals/TEMPLATE.md").read_text()),
                         ["Request", "Purpose fit", "Design", "Build steps"])

    def test_a_filled_proposal_passes(self):
        self.assertEqual(proposals.structure(FILLED), [])

    def test_each_required_section_empty_in_turn(self):
        for heading, name in (("Request", "Request"), ("Purpose fit", "Purpose fit"), ("3. Design", "Design"),
                              ("6. Build steps", "Build steps")):
            with self.subTest(heading):
                self.assertEqual(proposals.structure(without(FILLED, heading)), [name])

    def test_a_missing_section_counts_as_empty(self):
        text = FILLED.replace("## Purpose fit\n", "## Why\n")
        self.assertEqual(proposals.structure(text), ["Purpose fit"])

    def test_a_build_steps_table_with_only_an_empty_row_fails(self):
        text = FILLED.replace("| 1 | Invoice numbers | 1 h |\n", "")
        self.assertEqual(proposals.structure(text), ["Build steps"])
        # A number and an estimate don't make a step.
        text = FILLED.replace("| 1 | Invoice numbers | 1 h |\n", "| 1 |  | 1 h |\n")
        self.assertEqual(proposals.structure(text), ["Build steps"])

    def test_a_numbered_list_of_steps_counts(self):
        start = FILLED.index("| # |")
        end = FILLED.index("\n## Q.")
        text = FILLED[:start] + "1. Invoice numbers (1 h)\n" + FILLED[end:]
        self.assertEqual(proposals.structure(text), [])
        self.assertEqual(proposals.structure(FILLED[:start] + "Some prose, no steps.\n" + FILLED[end:]), ["Build steps"])

    def test_a_step_inside_a_comment_or_a_heading_in_a_code_block_does_not_count(self):
        text = FILLED.replace("| 1 | Invoice numbers | 1 h |\n", "<!--\n| 1 | Invoice numbers | 1 h |\n-->\n")
        self.assertEqual(proposals.structure(text), ["Build steps"])
        fenced = without(FILLED, "Purpose fit").replace("## Purpose fit\n", "```\n## Purpose fit\nfake\n```\n\n## Purpose fit\n")
        self.assertEqual(proposals.structure(fenced), ["Purpose fit"])

    def test_headings_as_this_repository_writes_them(self):
        text = FILLED.replace("## Request\n", "## Request (verbatim)\n").replace("## 3. Design\n", "## 3. Approach\n")
        self.assertEqual(proposals.structure(text), [])

    def test_this_repositorys_built_proposals_pass(self):
        built = [p for p in sorted((REPO / "docs/proposals").glob("*.md"))
                 if frontmatter.read(p.read_text()).get("status") == "built"]
        self.assertGreater(len(built), 2)
        for p in built:
            self.assertEqual(proposals.structure(p.read_text()), [], p.name)


class SlicingRulesTest(unittest.TestCase):
    """The pure parts of what the build loop may slice (§3.2) and the returned reason (§3.5); the git
    parts are tested against real repositories in test_build.SliceTest and test_check.ProposalWarningsTest."""

    def test_a_trailer_names_a_proposal_by_name_or_path(self):
        for value, want in (("invoicing", "invoicing"), (" docs/proposals/invoicing.md ", "invoicing"),
                            ("docs/proposals/sub/invoicing.md", ""), ("invoicing/01", ""), ("", ""),
                            ("docs/proposals/invoicing", "")):
            with self.subTest(value):
                self.assertEqual(proposals.named(value), want)

    def test_the_first_failing_reason_in_order(self):
        p = proposals.Proposal("x", "docs/proposals/x.md", status="accepted", accepted_by=["ann"])
        self.assertEqual(proposals.why_not(p, True, []), "")
        self.assertEqual(proposals.why_not(p, True, ["abc1234", "def5678"]), "has commits: abc1234, def5678")
        p.missing = ["Design", "Build steps"]
        self.assertEqual(proposals.why_not(p, True, ["abc1234"]), "incomplete: Design, Build steps")
        self.assertEqual(proposals.why_not(p, False, ["abc1234"]), "acceptance not committed")
        p.accepted_by = []
        self.assertEqual(proposals.why_not(p, False, ["abc1234"]), "no accepted-by")
        q = proposals.Proposal("y", "docs/proposals/y.md", status="accepted", accepted_by=["ann"], error="no front matter")
        self.assertEqual(proposals.why_not(q, True, []), "incomplete: no front matter")

    def test_the_returned_reason_is_the_first_visible_line_of_its_section(self):
        self.assertEqual(proposals.returned_reason(FILLED), "")
        text = FILLED + "\n## Returned\n\n<!-- why\nit is back -->\n\n  Structure: Design is empty.  \nmore\n"
        self.assertEqual(proposals.returned_reason(text), "Structure: Design is empty.")
        self.assertEqual(proposals.returned_reason(FILLED + "\n## Returned\n\n<!-- nothing -->\n"), "")
        fenced = FILLED + "\n```\n## Returned\nfake\n```\n"
        self.assertEqual(proposals.returned_reason(fenced), "")

    def test_warnings_only_for_accepted_proposals_without_tasks(self):
        def make(**kw) -> proposals.Proposal:
            return proposals.Proposal("x", "docs/proposals/x.md", **kw)
        for p in (make(status="proposal"), make(status="built"), make(status="accepted", tasks=3),
                  make(status="building", tasks=2), make(status="accepted", accepted_by=["ann"])):
            with self.subTest(p):
                self.assertEqual(proposals.warnings([p], []), [])
        waiting = make(status="accepted", accepted_by=["ann", "bo"], accepted="2026-12-16")
        self.assertEqual(proposals.warnings([waiting], [{"proposal": "x"}]),
                         ["docs/proposals/x.md is accepted (by ann and bo, 2026-12-16) and waits for its tasks: the "
                          "build loop writes them on its next run"])
        # A returned proposal warns with the reason load() read (one source for `list` and `check`), or
        # without one when it has none.
        why = make(status="proposal", returned="2026-12-16", returned_why="Design: what")
        self.assertEqual(proposals.warnings([why], []),
                         ["docs/proposals/x.md was returned 2026-12-16: Design: what (answer the questions of its "
                          "\"Returned\" section, then accept it again)"])
        self.assertEqual(proposals.warnings([make(status="proposal", returned="2026-12-16")], []),
                         ["docs/proposals/x.md was returned 2026-12-16 (answer the questions of its \"Returned\" "
                          "section, then accept it again)"])


class FrontMatterEditTest(unittest.TestCase):
    def test_changed_fields_keep_their_comments_and_everything_else_is_byte_for_byte(self):
        new = proposals.edit_front_matter(FILLED, {"status": "accepted", "accepted-by": ["ann", "bo b"],
                                                   "accepted": "2026-12-16"})
        self.assertEqual(body(new), body(FILLED))
        head = new.split("\n---\n", 1)[0].splitlines()
        self.assertIn("status: accepted             # proposal | accepted | building | built | dropped", head)
        self.assertIn("accepted-by: [ann, bo b]     # who accepted it (names or roles); set by `discipline proposals accept`", head)
        self.assertIn("accepted: 2026-12-16         # the date it was accepted", head)
        self.assertIn("area: [invoicing]            # the area", head)
        meta = frontmatter.read(new)
        self.assertEqual((meta["status"], meta["accepted-by"], meta["accepted"]), ("accepted", ["ann", "bo b"], "2026-12-16"))
        self.assertEqual({k: v for k, v in meta.items() if k not in ("status", "accepted-by", "accepted")},
                         {k: v for k, v in frontmatter.read(FILLED).items() if k not in ("status", "accepted-by", "accepted")})

    def test_new_fields_go_after_the_anchor_and_a_removed_one_takes_its_list_items(self):
        old = "---\ntitle: X\nstatus: proposal # s\ndate: 2026-01-01\nreturned: 2026-02-01\nnotes:\n  - a\n  - b\narea: [x]\n---\nbody\n"
        new = proposals.edit_front_matter(old, {"accepted-by": ["ann"], "accepted": "2026-12-16", "returned": None,
                                                "notes": None}, after=("status", "date"))
        self.assertEqual(new, "---\ntitle: X\nstatus: proposal # s\ndate: 2026-01-01\naccepted-by: [ann]\n"
                              "accepted: 2026-12-16\narea: [x]\n---\nbody\n")

    def test_a_value_with_a_hash_or_quotes_keeps_its_comment_where_it_was(self):
        old = "---\ntitle: 'C# and #things' # the title\nstatus: proposal\n---\n"
        new = proposals.edit_front_matter(old, {"title": "New"})
        self.assertEqual(new, "---\ntitle: New              # the title\nstatus: proposal\n---\n")
        new = proposals.edit_front_matter(old, {"accepted-by": ["O'Brien, A."]})
        self.assertEqual(frontmatter.read(new)["accepted-by"], ["O'Brien, A."])

    def test_round_trip_over_random_values(self):
        rng = random.Random(7)
        alphabet = "ab #,'\"[]:-x"
        for _ in range(300):
            people = ["".join(rng.choice(alphabet) for _ in range(rng.randint(1, 8))).strip() or "z" for _ in range(rng.randint(1, 3))]
            new = proposals.edit_front_matter(FILLED, {"accepted-by": people, "title": people[0]})
            meta = frontmatter.read(new)
            self.assertEqual(meta["accepted-by"], people, new)
            self.assertEqual(meta["title"], people[0], new)
            self.assertEqual(body(new), body(FILLED))

    def test_no_front_matter_is_an_error(self):
        with self.assertRaises(proposals.ProposalError):
            proposals.edit_front_matter("## Request\n", {"status": "accepted"})


class AcceptTextTest(unittest.TestCase):
    def accept(self, text: str, *people: str) -> str:
        return proposals.accept_text(text, "invoicing", list(people) or ["ann"], "2026-12-16")

    def test_accepting_sets_the_fields_and_adds_the_answers_line(self):
        new = self.accept(FILLED, "ann", "bob", "cy")
        meta = frontmatter.read(new)
        self.assertEqual((meta["status"], meta["accepted-by"], meta["accepted"]), ("accepted", ["ann", "bob", "cy"], "2026-12-16"))
        answers = new.split("## Q-a. Answers\n", 1)[1].split("## Built", 1)[0]
        self.assertEqual(answers, "\n<!-- Filled in when the user answers. -->\n"
                                  "- Accepted by ann, bob and cy, 2026-12-16. Recommendations accepted.\n\n")
        # Everything else is unchanged: take the new line out and the old body is back.
        self.assertEqual(body(new).replace("- Accepted by ann, bob and cy, 2026-12-16. Recommendations accepted.\n", ""),
                         body(FILLED))

    def test_answered_questions_mean_no_recommendations_line(self):
        for answers in ("- Q1, 2026-12-10: (a).\n- Q2: (b).\n", "- Q1 to Q2: the recommendations.\n",
                        "- Q1-Q2: (a) each.\n", "Recommendations accepted, 2026-12-10.\n"):
            with self.subTest(answers):
                text = FILLED.replace("<!-- Filled in when the user answers. -->\n", answers)
                new = self.accept(text)
                self.assertIn("- Accepted by ann, 2026-12-16.\n", new)
                self.assertNotIn("2026-12-16. Recommendations", new)
        text = FILLED.replace("<!-- Filled in when the user answers. -->\n", "- Q1: (a).\n")
        self.assertEqual(proposals.open_questions(text), [2])
        self.assertIn("- Accepted by ann, 2026-12-16. Recommendations accepted.\n", self.accept(text))

    def test_without_questions_or_without_a_qa_section(self):
        no_q = FILLED.replace("1. **Numbering.** Options: (a) per tenant *(recommended)*, (b) global.\n"
                              "2. **Prefix.** Options: (a) none *(recommended)*, (b) the year.\n", "None.\n")
        self.assertIn("- Accepted by ann, 2026-12-16.\n", self.accept(no_q))
        no_qa = FILLED.replace("## Q-a. Answers\n\n<!-- Filled in when the user answers. -->\n\n", "")
        new = self.accept(no_qa)
        self.assertIn("## Q-a. Answers\n\n- Accepted by ann, 2026-12-16. Recommendations accepted.\n\n## Built\n", new)

    def test_a_returned_proposal_loses_returned_and_keeps_its_section(self):
        text = FILLED.replace("date: 2026-12-01\n", "date: 2026-12-01\nreturned: 2026-12-10\n") \
                     .replace("## Q. Questions", "## Returned\n\nStructure: no design.\n\n## Q. Questions")
        new = self.accept(text)
        self.assertNotIn("returned:", new.split("\n---\n", 1)[0])
        self.assertIn("## Returned\n\nStructure: no design.\n", new)

    def test_refusals_name_the_status(self):
        for status, words in (("accepted", "is accepted already"), ("building", "is accepted and being built"), ("built", "is built"),
                              ("dropped", "is dropped"), ("odd", "has status 'odd'")):
            with self.subTest(status):
                text = FILLED.replace("status: proposal ", f"status: {status} ")
                with self.assertRaises(proposals.ProposalError) as e:
                    self.accept(text)
                self.assertIn(f"invoicing {words}", str(e.exception))
                self.assertIn("`status: proposal`", str(e.exception))
        text = FILLED.replace("status: proposal ", "status: accepted ").replace("accepted-by:  ", "accepted-by: [ann]")
        with self.assertRaises(proposals.ProposalError) as e:
            self.accept(text)
        self.assertIn("(by ann)", str(e.exception))

    def test_a_thin_proposal_is_refused_naming_its_empty_sections(self):
        with self.assertRaises(proposals.ProposalError) as e:
            self.accept(without(without(FILLED, "Request"), "6. Build steps"))
        self.assertIn("its Request, Build steps sections are empty", str(e.exception))
        template = TEMPLATE.replace("<YYYY-MM-DD>", "2026-12-01")
        with self.assertRaises(proposals.ProposalError) as e:
            self.accept(template)
        self.assertIn("Request, Purpose fit, Design, Build steps", str(e.exception))

    def test_nobody_named_is_refused(self):
        with self.assertRaises(proposals.ProposalError):
            proposals.accept_text(FILLED, "invoicing", ["  "], "2026-12-16")

    def test_the_commit_to_make_is_quoted_with_its_trailers(self):
        cmd = proposals.commit_command(Path("docs/proposals/invoicing.md"), "invoicing", ["ann", "Bo O'Neil"])
        # Ends with `-- <file>`: the commit carries that path alone, as docs/proposals/accept-to-build.md
        # §3.1 writes it (`git commit <file>`), whatever else is staged.
        self.assertEqual(cmd, "git add docs/proposals/invoicing.md && git commit -m 'Accept invoicing' "
                              "--trailer 'Proposal: invoicing' --trailer 'Accepted-by: ann' "
                              "--trailer 'Accepted-by: Bo O'\"'\"'Neil' -- docs/proposals/invoicing.md")

    def test_without_qa_or_built_the_answers_go_at_the_end(self):
        self.assertEqual(proposals._add_answer("## Q. Questions\n\nNone.\n", "Accepted by ann, 2026-12-16."),
                         "## Q. Questions\n\nNone.\n\n## Q-a. Answers\n\n- Accepted by ann, 2026-12-16.\n")
        # The last line had no newline.
        self.assertEqual(proposals._add_answer("## Q. Questions\n\nNone.", "Accepted by ann, 2026-12-16."),
                         "## Q. Questions\n\nNone.\n\n## Q-a. Answers\n\n- Accepted by ann, 2026-12-16.\n")
        self.assertEqual(proposals._add_answer("## Q-a. Answers\n\n- Q1: (a).", "Accepted by ann, 2026-12-16."),
                         "## Q-a. Answers\n\n- Q1: (a).\n- Accepted by ann, 2026-12-16.\n")
        no_qa_no_built = FILLED.split("## Q-a. Answers\n", 1)[0].rstrip("\n") + "\n"
        new = self.accept(no_qa_no_built)
        self.assertEqual(body(new), body(no_qa_no_built) + "\n## Q-a. Answers\n\n"
                                                           "- Accepted by ann, 2026-12-16. Recommendations accepted.\n")


ACCEPTED = FILLED.replace("status: proposal ", "status: accepted ") \
                 .replace("accepted-by:                 #", "accepted-by: [ann]           #") \
                 .replace("accepted:                    #", "accepted: 2026-12-10         #")


class ReturnTextTest(unittest.TestCase):
    """Returning a thin proposal (docs/proposals/accept-to-build.md §3.5 "Substance", §Q-a Q8)."""

    def ret(self, text: str = ACCEPTED, reasons=("Build step 1: what done looks like",),
            questions=("What shows step 1 works? (a) a test of the numbering *(recommended)*",), **kw) -> str:
        return proposals.return_text(text, "invoicing", list(reasons), list(questions), "2026-12-16", **kw)

    def test_return_sets_the_fields_and_keeps_who_accepted(self):
        new = self.ret()
        meta = frontmatter.read(new)
        self.assertEqual((meta["status"], meta["returned"], meta["accepted-by"], meta["accepted"]),
                         ("proposal", "2026-12-16", ["ann"], "2026-12-10"))
        head = new.split("\n---\n", 1)[0]
        # status keeps its comment; returned goes right after accepted.
        self.assertIn("status: proposal             # proposal | accepted", head)
        self.assertIn("accepted: 2026-12-10         # the date it was accepted\nreturned: 2026-12-16\n", head)

    def test_the_section_has_the_check_then_the_reasons_then_the_questions_before_built(self):
        new = self.ret(reasons=["Build step 1: what done looks like", "Purpose fit: how it serves docs/SPEC.md §0"],
                       questions=["First? (a) yes *(recommended)*", "Second?"])
        section = new.split("## Returned (2026-12-16)\n", 1)[1].split("## Built", 1)[0]
        self.assertEqual(section, "\nThe substance check failed:\n\n"
                                  "- Build step 1: what done looks like\n"
                                  "- Purpose fit: how it serves docs/SPEC.md §0\n\n"
                                  "Questions (answer them here, then accept the proposal again):\n\n"
                                  "1. First? (a) yes *(recommended)*\n2. Second?\n\n")
        self.assertIn("<!-- Filled in when the user answers. -->\n\n## Returned (2026-12-16)\n", new)
        # Everything else is the accepted proposal, byte for byte.
        rest = new[:new.index("## Returned (")] + new[new.index("## Built"):]
        self.assertEqual(body(rest), body(ACCEPTED))
        self.assertEqual(self.ret(check="structure").count("The structure check failed:"), 1)

    def test_reasons_and_questions_are_one_line_each_and_blanks_are_dropped(self):
        new = self.ret(reasons=["Design:\n  where it goes", "  "], questions=["", "Which\nfile?"])
        self.assertIn("- Design: where it goes\n\nQuestions", new)
        self.assertIn("1. Which file?\n", new)
        self.assertNotIn("2. ", new.split("## Returned", 1)[1])

    def test_without_questions_there_is_no_questions_list(self):
        new = self.ret(questions=())
        self.assertNotIn("Questions (answer", new)
        self.assertIn("- Build step 1: what done looks like\n\n## Built", new)

    def test_without_a_built_section_it_goes_at_the_end(self):
        text = ACCEPTED.split("## Built", 1)[0].rstrip("\n")
        new = self.ret(text)
        self.assertTrue(body(new).startswith(body(text) + "\n\n## Returned (2026-12-16)\n"), new[-300:])
        self.assertTrue(new.endswith("1. What shows step 1 works? (a) a test of the numbering *(recommended)*\n"))
        # A Built heading inside a code block is not the section.
        fenced = text + "\n\n```\n## Built\n```\n"
        self.assertTrue(body(self.ret(fenced)).startswith(body(fenced) + "\n## Returned"))

    def test_the_reason_lists_and_checks_show_is_the_check_and_the_first_reason(self):
        new = self.ret(reasons=["Build step 2: where", "Design: what"])
        self.assertEqual(proposals.returned_reason(new), "The substance check failed: Build step 2: where")
        # Returned twice (accepted again in between): the latest section speaks; the earlier one is kept.
        again = proposals.accept_text(new, "invoicing", ["ann"], "2026-12-17")
        twice = proposals.return_text(again, "invoicing", ["Design: what"], [], "2026-12-18")
        self.assertLess(twice.index("## Returned (2026-12-16)"), twice.index("## Returned (2026-12-18)"))
        self.assertEqual(proposals.returned_reason(twice), "The substance check failed: Design: what")

    def test_the_reason_takes_a_star_bullet_and_a_colon_line_without_one_stands_alone(self):
        star = FILLED + "\n## Returned\n\nReasons:\n\n* Design: what\n- Build step 1: where\n"
        self.assertEqual(proposals.returned_reason(star), "Reasons: Design: what")
        alone = FILLED + "\n## Returned\n\nReasons:\n\nnot a bullet\n"
        self.assertEqual(proposals.returned_reason(alone), "Reasons:")

    def test_accepting_after_a_return_clears_returned_and_keeps_the_section(self):
        new = proposals.accept_text(self.ret(), "invoicing", ["bo"], "2026-12-17")
        meta = frontmatter.read(new)
        self.assertEqual((meta["status"], meta["accepted-by"], meta["accepted"]), ("accepted", ["bo"], "2026-12-17"))
        self.assertNotIn("returned", meta)
        self.assertIn("## Returned (2026-12-16)\n\nThe substance check failed:\n\n- Build step 1:", new)

    def test_refusals(self):
        for status, words in (("proposal", "is not accepted"), ("building", "has status 'building'"),
                              ("built", "has status 'built'"), ("dropped", "has status 'dropped'")):
            with self.subTest(status):
                with self.assertRaises(proposals.ProposalError) as e:
                    self.ret(ACCEPTED.replace("status: accepted ", f"status: {status} "))
                self.assertIn(f"invoicing {words}", str(e.exception))
                self.assertIn("`status: accepted`", str(e.exception))
        with self.assertRaises(proposals.ProposalError) as e:
            self.ret(tasks=2)
        self.assertIn("has 2 task files", str(e.exception))
        self.assertIn("--draft", str(e.exception))
        for reasons in ((), ("  ",)):
            with self.subTest(reasons):
                with self.assertRaises(proposals.ProposalError) as e:
                    self.ret(reasons=reasons)
                self.assertIn("--reason", str(e.exception))
        with self.assertRaises(proposals.ProposalError):
            self.ret(check="vibes")
        with self.assertRaises(proposals.ProposalError):
            self.ret("no front matter\n")

    def test_the_commit_to_make_is_quoted_with_its_trailer(self):
        cmd = proposals.return_commit_command(Path("docs/proposals/invoicing.md"), "invoicing", 1)
        self.assertEqual(cmd, "git add docs/proposals/invoicing.md && git commit -m 'Return invoicing: 1 question' "
                              "--trailer 'Proposal: invoicing' -- docs/proposals/invoicing.md")


class TemplateTest(unittest.TestCase):
    def test_the_templates_point_at_the_command_and_quote_the_line_it_writes(self):
        new = proposals.accept_text(FILLED, "invoicing", ["<people>"], "<date>")
        self.assertIn("- Accepted by <people>, <date>. Recommendations accepted.\n", new)
        for path in (PLUGIN / "skills/bootstrap/templates/docs/proposals/TEMPLATE.md", REPO / "docs/proposals/TEMPLATE.md"):
            with self.subTest(str(path)):
                qa = " ".join(path.read_text().split("## Q-a. Answers\n", 1)[1].split("## Built", 1)[0].split())
                self.assertIn("`discipline proposals accept <name> --by <person>`", qa)
                self.assertIn('"Accepted by <people>, <date>." here (with " Recommendations accepted."', qa)
                self.assertNotIn("Recommendations accepted, <date>", qa)


class StemTest(unittest.TestCase):
    """`stem_of`: a proposal's name from what a person types, the rule `resolve` and a build run's `--proposal`
    share (run.py checks the stem on the target branch)."""

    def test_names_paths_and_the_md_suffix(self):
        for given, stem in (("invoicing", "invoicing"), ("invoicing.md", "invoicing"),
                            ("docs/proposals/invoicing.md", "invoicing"), ("./a/b/x.md", "x"),
                            ("notes.md.md", "notes.md"), ("v1.2", "v1.2")):
            with self.subTest(given=given):
                self.assertEqual(proposals.stem_of(given), stem)

    def test_refuses_an_empty_name_and_the_template(self):
        for given, words in (("", "name a proposal"), (".md", "name a proposal"), ("docs/proposals/.md", "name a proposal"),
                             ("TEMPLATE", "the template"), ("docs/proposals/TEMPLATE.md", "the template")):
            with self.subTest(given=given):
                with self.assertRaises(proposals.ProposalError) as e:
                    proposals.stem_of(given)
                self.assertIn(words, str(e.exception))


class LineEndingsTest(unittest.TestCase):
    def test_lf_text_is_returned_as_is(self):
        self.assertEqual(proposals.keep_line_endings("a\nb\n", "a\nc\n"), "a\nc\n")

    def test_crlf_lines_keep_their_endings_and_new_lines_take_the_files(self):
        raw = "---\r\nstatus: proposal\r\n---\r\nbody\r\nlast"
        new = "---\r\nstatus: accepted\r\naccepted: x\r\n---\r\nbody\r\nlast"
        self.assertEqual(proposals.keep_line_endings(raw, new.replace("\r\n", "\n")), new)

    def test_mixed_endings_keep_each_unchanged_line_as_it_was(self):
        raw = "a\r\nb\nc\r\nd\r\n"
        self.assertEqual(proposals.keep_line_endings(raw, "a\nb\nX\nc\nd\nY\n"), "a\r\nb\nX\r\nc\r\nd\r\nY\r\n")

    def test_a_last_line_without_a_newline_that_gets_one_takes_the_files_ending(self):
        # regression: it kept no ending of its own and was joined with a bare LF
        self.assertEqual(proposals.keep_line_endings("a\r\nb", "a\nb\nc\n"), "a\r\nb\r\nc\r\n")
        self.assertEqual(proposals.keep_line_endings("a\r\nb", "a\nb\n\n## Q-a. Answers\n\n- x\n"),
                         "a\r\nb\r\n\r\n## Q-a. Answers\r\n\r\n- x\r\n")
        self.assertEqual(proposals.keep_line_endings("a\nb\r\nc", "a\nb\nc\nd"), "a\nb\r\nc\r\nd")

    def test_round_trip_over_random_edits(self):
        rng = random.Random(11)
        for _ in range(300):
            old = [rng.choice("abc") for _ in range(rng.randint(0, 8))]
            ends = [rng.choice(("\n", "\r\n")) for _ in old]
            if old and rng.random() < 0.3:
                ends[-1] = ""  # no final newline
            raw = "".join(l + e for l, e in zip(old, ends))
            lf = raw.replace("\r\n", "\n")
            self.assertEqual(proposals.keep_line_endings(raw, lf), raw)  # no edit: every byte back
            open_end = bool(old) and not ends[-1]
            edited = lf + ("\n" if open_end else "") + "z\n"
            out = proposals.keep_line_endings(raw, edited)
            self.assertEqual(out.replace("\r\n", "\n"), edited)
            self.assertTrue(out.startswith(raw), (raw, out))
            if open_end and "\r\n" in raw and 2 * raw.count("\r\n") >= raw.count("\n"):
                self.assertTrue(out.endswith("\r\nz\r\n"), (raw, out))  # the newly ended last line: CRLF too


class CommandTest(unittest.TestCase):
    """`discipline proposals list` and `accept` in a real repository."""

    def setUp(self):
        self.repo = Repo()
        self.repo.write("docs/proposals/invoicing.md", FILLED)
        self.repo.write("docs/proposals/thin.md", TEMPLATE.replace("<feature>", "Thin"))
        self.repo.write("docs/tasks/invoicing/01-numbers.md", "---\ntitle: n\n---\n")
        self.repo.write("docs/tasks/invoicing/notes.txt", "not a task\n")
        self.repo.commit("proposals")

    def tearDown(self):
        self.repo.close()

    def ok(self, *args: str) -> str:
        r = self.repo.run(*args)
        self.assertEqual(r.returncode, 0, (args, r.stdout, r.stderr))
        return r.stdout

    def test_list_shows_every_proposal_but_the_template(self):
        found = {p["proposal"]: p for p in json.loads(self.ok("proposals", "list", "--json"))}
        self.assertNotIn("TEMPLATE", found)
        self.assertEqual(found["invoicing"]["status"], "proposal")
        self.assertEqual(found["invoicing"]["tasks"], 1)
        self.assertTrue(found["invoicing"]["complete"])
        self.assertEqual(found["invoicing"]["returned"], "")
        self.assertEqual(found["thin"]["missing"], ["Request", "Purpose fit", "Design", "Build steps"])
        self.assertFalse(found["thin"]["complete"])
        text = self.ok("proposals", "list")
        self.assertIn("2 proposals", text)
        self.assertIn("empty: Request, Purpose fit, Design, Build steps", text)

    def test_accept_by_name_or_path_with_several_people(self):
        out = self.ok("proposals", "accept", "docs/proposals/invoicing.md", "--by", "ann", "--by", "bob")
        today = dt.date.today().isoformat()
        meta = frontmatter.read((self.repo.root / "docs/proposals/invoicing.md").read_text())
        self.assertEqual((meta["status"], meta["accepted-by"], meta["accepted"]), ("accepted", ["ann", "bob"], today))
        self.assertIn("git commit -m 'Accept invoicing' --trailer 'Proposal: invoicing' --trailer 'Accepted-by: ann' "
                      "--trailer 'Accepted-by: bob'", out)
        # It doesn't commit.
        self.assertEqual(self.repo.git("status", "--porcelain").strip(), "M docs/proposals/invoicing.md")
        found = {p["proposal"]: p for p in json.loads(self.ok("proposals", "list", "--json"))}
        self.assertEqual((found["invoicing"]["acceptedBy"], found["invoicing"]["accepted"]), (["ann", "bob"], today))
        # Once accepted, a second acceptance is refused.
        r = self.repo.run("proposals", "accept", "invoicing", "--by", "cy")
        self.assertEqual(r.returncode, 1)
        self.assertIn("is accepted already (by ann and bob", r.stderr)

    def test_list_shows_why_a_proposal_cant_be_read(self):
        self.repo.write("docs/proposals/bare.md", "## Request\n\nNo front matter.\n")
        (self.repo.root / "docs/proposals/latin1.md").write_bytes(b"---\ntitle: caf\xe9\n---\n")
        self.repo.write("docs/proposals/broken.md", "---\ntitle: a\ntitle: b\n---\n")
        found = {p["proposal"]: p for p in json.loads(self.ok("proposals", "list", "--json"))}
        self.assertEqual(found["bare"]["error"], "no front matter")
        self.assertEqual(found["latin1"]["error"], "unreadable: not UTF-8 text")
        self.assertEqual(found["broken"]["error"], "unreadable front matter, line 3: `title` appears twice")
        for name in ("bare", "latin1", "broken"):
            self.assertFalse(found[name]["complete"], name)
        text = self.ok("proposals", "list")
        self.assertRegex(text, r"(?m)^bare .* no front matter$")
        self.assertRegex(text, r"(?m)^latin1 .* unreadable: not UTF-8 text$")
        self.assertRegex(text, r"(?m)^broken .* unreadable front matter, ")

    def test_a_crlf_proposal_changes_only_the_edited_lines(self):
        path = self.repo.root / "docs/proposals/invoicing.md"
        path.write_bytes(FILLED.replace("\n", "\r\n").encode())
        self.repo.commit("crlf")
        self.ok("proposals", "accept", "invoicing", "--by", "ann")
        raw = path.read_bytes().decode()
        self.assertNotIn("\n", raw.replace("\r\n", ""))  # every line still ends CRLF
        diff = self.repo.git("diff", "--numstat", "--", "docs/proposals/invoicing.md").split()
        # status and accepted-by and accepted changed (3), and the answers line added (1).
        self.assertEqual(diff[:2], ["4", "3"], self.repo.git("diff"))


    def test_a_crlf_proposal_returned_keeps_crlf_on_every_line(self):
        path = self.repo.root / "docs/proposals/billing.md"
        path.write_bytes(ACCEPTED.replace("\n", "\r\n").encode())
        self.repo.commit("crlf accepted")
        self.ok("proposals", "return", "billing", "--reason", "Build step 1: what done looks like",
                "--question", "What shows step 1 works?")
        raw = path.read_bytes().decode()
        self.assertIn("\r\n## Returned (", raw)
        self.assertNotIn("\n", raw.replace("\r\n", ""))  # every line, the inserted section's too, ends CRLF
        self.assertLess(raw.index("## Returned ("), raw.index("## Built"))
    def test_the_printed_commit_commits_only_the_proposal(self):
        self.repo.write("src/a.py", "a = 2\n")
        self.repo.git("add", "src/a.py")
        out = self.ok("proposals", "accept", "invoicing", "--by", "ann")
        cmd = out.splitlines()[-1].strip()
        r = subprocess.run(["sh", "-c", cmd], cwd=self.repo.root, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.repo.git("show", "--name-only", "--format=", "HEAD").split(), ["docs/proposals/invoicing.md"])
        self.assertIn("Proposal: invoicing", self.repo.git("log", "-1", "--format=%B"))
        self.assertEqual(self.repo.git("diff", "--cached", "--name-only").split(), ["src/a.py"])  # still staged

    def test_return_then_list_then_accept_again(self):
        self.ok("proposals", "accept", "invoicing", "--by", "ann")
        self.repo.commit("accept")
        r = self.repo.run("proposals", "return", "invoicing", "--reason", "x: y")
        self.assertEqual(r.returncode, 1)  # it has a task file
        self.assertIn("has 1 task file under docs/tasks/invoicing/", r.stderr)
        shutil.rmtree(self.repo.root / "docs/tasks/invoicing")
        self.repo.commit("no tasks")
        out = self.ok("proposals", "return", "invoicing", "--reason", "Build step 1: what done looks like",
                      "--reason", "Design: where", "--question", "Which test? (a) one *(recommended)*")
        self.assertIn("returned (2 reasons, 1 question)", out)
        cmd = out.splitlines()[-1].strip()
        self.assertIn("git commit -m 'Return invoicing: 1 question' --trailer 'Proposal: invoicing'", cmd)
        r = subprocess.run(["sh", "-c", cmd], cwd=self.repo.root, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.repo.git("status", "--porcelain"), "")
        today = dt.date.today().isoformat()
        inv = {p["proposal"]: p for p in json.loads(self.ok("proposals", "list", "--json"))}["invoicing"]
        self.assertEqual((inv["status"], inv["returned"], inv["acceptedBy"]), ("proposal", today, ["ann"]))
        self.assertEqual(inv["returnedWhy"], "The substance check failed: Build step 1: what done looks like")
        self.assertIn(f"returned {today} (The substance check failed: Build step 1: what done looks like)",
                      self.ok("proposals", "list"))
        # A second return is refused: it is a proposal again.
        r = self.repo.run("proposals", "return", "invoicing", "--reason", "x: y")
        self.assertEqual(r.returncode, 1)
        self.assertIn("is not accepted", r.stderr)
        self.ok("proposals", "accept", "invoicing", "--by", "bo")
        text = (self.repo.root / "docs/proposals/invoicing.md").read_text()
        self.assertNotIn("returned:", text.split("\n---\n", 1)[0])
        self.assertIn(f"## Returned ({today})\n", text)
        inv = {p["proposal"]: p for p in json.loads(self.ok("proposals", "list", "--json"))}["invoicing"]
        self.assertEqual((inv["returned"], inv["returnedWhy"]), ("", ""))

    def test_return_needs_a_reason(self):
        r = self.repo.run("proposals", "return", "invoicing")
        self.assertEqual(r.returncode, 2)  # --reason is required
        self.assertEqual(self.repo.git("status", "--porcelain"), "")

    def test_refusals(self):
        for args, words in ((("missing",), "no proposal docs/proposals/missing.md"),
                            (("TEMPLATE",), "is the template"),
                            (("thin.md",), "can't be accepted")):
            with self.subTest(args):
                r = self.repo.run("proposals", "accept", *args, "--by", "ann")
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertIn(words, r.stderr)
        r = self.repo.run("proposals", "accept", "invoicing")
        self.assertEqual(r.returncode, 2)  # --by is required
        self.assertEqual(self.repo.git("status", "--porcelain"), "")


if __name__ == "__main__":
    unittest.main()
