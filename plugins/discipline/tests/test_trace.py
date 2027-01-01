"""`discipline trace`: from a proposal, a task, an assumption or a file, to the request, the decisions,
the tasks, their commits (by trailer) and review outcomes, and the assumptions with their answers. Real
git repositories, through the `discipline` command."""
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_tasks import PROPOSAL, TaskRepo  # noqa: E402
from discipline import frontmatter, trace, worktrees  # noqa: E402
from test_team import clean_env  # noqa: E402


class TraceTest(unittest.TestCase):
    def setUp(self):
        self.repo = r = TaskRepo()
        r.git("config", "user.name", "Trace Test")
        r.write("docs/proposals/invoicing.md", PROPOSAL.format(status="accepted").replace(
            "## Summary", '## Request (verbatim)\n\n"Number our invoices." (Ann, 2026-12-01)\n\n## Summary'))
        r.ok("tasks", "new", "Numbers", "--proposal", "invoicing", "--owns", "src/billing/")
        r.ok("tasks", "new", "Pages", "--proposal", "invoicing", "--owns", "src/pages/")
        r.ok("assumptions", "add", "Gaps in numbers?", "--proposal", "invoicing", "--task", "invoicing/01",
             "--option", "Allow", "--option", "No gaps")
        r.ok("decisions", "new", "Numbers from a sequence", "--kind", "technical", "--by", "agent", "--from", "invoicing/01")
        r.ok("decisions", "new", "Unrelated", "--kind", "technical", "--by", "agent")
        r.ok("build", "prepare", "invoicing/01")
        r.write("src/billing/numbers.py", "seq = 1\n")
        r.write("src/billing/test_numbers.py", "def test(): pass\n")
        r.ok("build", "integrate", "invoicing/01")
        r.ok("tasks", "built", "invoicing/01")
        rows = [{"unit": "billing", "lens": "tests", "severity": "low", "file": "src/billing/numbers.py",
                 "title": "No property test", "status": "fixed"}]
        (r.root / "o.json").write_text(json.dumps(rows))
        r.ok("review", "record", str(r.root / "o.json"))
        (r.root / "o.json").unlink()
        r.ok("build", "commit", "invoicing/01")
        r.write("src/billing/numbers.py", "seq = 2\n")
        r.commit("a fix without trailers")

    def tearDown(self):
        self.repo.close()

    def trace(self, ref: str) -> dict:
        return json.loads(self.repo.ok("trace", ref, "--json"))

    def test_a_proposal_from_request_to_commit(self):
        v = self.trace("invoicing")
        self.assertEqual(v["proposal"]["request"], '"Number our invoices." (Ann, 2026-12-01)')
        self.assertEqual([d["title"] for d in v["decisions"]], ["Numbers from a sequence"])
        t1, t2 = v["tasks"]
        self.assertEqual((t1["id"], t1["state"], [c["subject"] for c in t1["commits"]]), ("invoicing/01", "built", ["Numbers"]))
        self.assertEqual([r["title"] for r in t1["review"]], ["No property test"])
        self.assertEqual((t2["id"], t2["commits"]), ("invoicing/02", []))
        self.assertEqual([(a["ref"], a["state"], a["built"]) for a in v["assumptions"]], [("invoicing#a1", "open", "Allow")])
        md = self.repo.ok("trace", "invoicing")
        self.assertIn("# Trace: Proposal invoicing", md)
        self.assertIn("### Task invoicing/01: Numbers (built)", md)
        self.assertIn("fixed: (tests/low) No property test", md)

    def test_a_task_narrows_to_its_own(self):
        v = self.trace("invoicing/01")
        self.assertEqual([t["id"] for t in v["tasks"]], ["invoicing/01"])
        self.assertEqual([a["ref"] for a in v["assumptions"]], ["invoicing#a1"])
        self.assertEqual([t["id"] for t in self.trace("invoicing/02")["tasks"]], ["invoicing/02"])
        self.assertEqual(self.trace("invoicing/02")["assumptions"], [])

    def test_an_assumption_follows_its_answer_to_the_decision_and_the_task(self):
        r = self.repo
        text = (r.root / "docs/assumptions/invoicing.md").read_text()
        r.write("docs/assumptions/invoicing.md", text.replace("- [ ] **A1.", "- [x] **A1.").replace(
            "  - [x] Allow", "  - [ ] Allow").replace("  - [ ] No gaps", "  - [x] No gaps"))
        dec = r.ok("decisions", "new", "No gaps in invoice numbers", "--kind", "product", "--by", "people", "--people", "Ann").strip()
        r.ok("assumptions", "settle", "invoicing#a1", "--decision", dec, "--people", "Ann", "--owns", "src/billing/gaps/")
        for ref in ("invoicing#a1", "docs/assumptions/invoicing.md#a1"):
            v = self.trace(ref)
            self.assertEqual(v["assumptions"][0]["state"], "settled")
            self.assertIn("No gaps", v["assumptions"][0]["settled"])
            self.assertEqual([d["title"] for d in v["decisions"]], ["No gaps in invoice numbers"])
            self.assertEqual(sorted(t["id"] for t in v["tasks"]), ["invoicing/01", "invoicing/03"])  # where it came up, what it built
        # The task that builds the answer leads back to the assumption and its decision too.
        self.assertIn("(task invoicing/01) (answer task invoicing/03)", (r.root / "docs/assumptions/invoicing.md").read_text())
        v = self.trace("invoicing/03")
        self.assertEqual([t["id"] for t in v["tasks"]], ["invoicing/03"])
        self.assertEqual([(a["ref"], a["state"]) for a in v["assumptions"]], [("invoicing#a1", "settled")])
        self.assertEqual([d["title"] for d in v["decisions"]], ["No gaps in invoice numbers"])
        self.assertIn("No gaps in invoice numbers", [d["title"] for d in self.trace("invoicing/01")["decisions"]])

    def test_a_file_leads_back_to_its_tasks_and_says_which_commits_cant(self):
        v = self.trace("src/billing/numbers.py")
        self.assertEqual([c["tasks"] for c in v["commits"]], [[], ["invoicing/01"]])
        self.assertEqual(len(v["untraced"]), 1)
        self.assertEqual([t["tasks"][0]["id"] for t in v["traces"]], ["invoicing/01"])
        self.assertIn("not traceable to a task", self.repo.ok("trace", "src/billing/numbers.py"))

    def test_a_task_id_in_any_spelling_the_gate_accepts_is_traced_to_the_task(self):
        r = self.repo
        out = r.ok("decisions", "new", "Pages are numbered", "--kind", "technical", "--by", "agent", "--from", "invoicing/2")
        stored = (r.root / out.strip().splitlines()[-1]).read_text()
        self.assertIn("from: invoicing/02", stored)  # stored as the task file spells its id
        # A hand-written `from:` in another spelling still traces: ids are compared in one spelling.
        hand = r.root / r.ok("decisions", "new", "Pages by hand", "--kind", "technical", "--by", "agent").strip().splitlines()[-1]
        hand.write_text(re.sub(r"(?m)^from:.*$", "from: invoicing/002", hand.read_text(), count=1))
        for ref in ("invoicing/02", "invoicing/2"):
            v = self.trace(ref)
            self.assertEqual([t["id"] for t in v["tasks"]], ["invoicing/02"], ref)
            self.assertEqual(sorted(d["title"] for d in v["decisions"]), ["Pages are numbered", "Pages by hand"], ref)
        self.assertEqual([d["title"] for d in self.trace("invoicing/1")["decisions"]], ["Numbers from a sequence"])

    def test_each_commit_shows_its_verified_line(self):
        """docs/proposals/gate-speed.md §3.8: `discipline trace` shows how each commit was verified. The
        build commit reused the pass `tasks built` left on the same code: `gate (cached)`."""
        r = self.repo
        [c] = self.trace("invoicing/01")["tasks"][0]["commits"]
        self.assertEqual(c["verified"], "gate (cached)")
        self.assertIn("(Trace Test; Verified: gate (cached))", r.ok("trace", "invoicing/01"))
        f = self.trace("src/billing/numbers.py")
        self.assertEqual([c["verified"] for c in f["commits"]], ["", "gate (cached)"])
        md = r.ok("trace", "src/billing/numbers.py")
        self.assertIn("(no task; no `Verified:` line)", md)
        self.assertIn("(invoicing/01; Verified: gate (cached))", md)
        # A person's commit naming the proposal, stamped by hand in another case and spacing.
        r.write("src/billing/numbers.py", "seq = 3\n")
        r.commit("by hand\n\nProposal: invoicing\nverified:  NONE ( typo,  in a comment )")
        [other] = self.trace("invoicing")["otherCommits"]
        self.assertEqual(other["verified"], "none (typo, in a comment)")
        self.assertIn("by hand (Verified: none (typo, in a comment))", r.ok("trace", "invoicing"))

    def test_each_commit_shows_what_its_fixes_trailer_names(self):
        """docs/proposals/harness-independence.md §3.12: `Fixes: <commit | task id>`, read by `trace.log`
        beside the other trailers, in any case and spacing, several values and lines; a value that is
        neither a commit of the repository nor a task id is kept and flagged as unresolved."""
        r = self.repo
        task_commit = r.git("log", "-1", "--format=%H", "--grep", "^Task: invoicing/01").strip()
        self.assertEqual(self.trace("invoicing/01")["tasks"][0]["commits"][0]["fixes"], [])  # none: []
        r.write("src/billing/numbers.py", "seq = 6\n")
        r.commit(f"fix the numbers\n\nTask: invoicing/02\nfixes:  {task_commit[:9].upper()} ,  Invoicing/1\n"
                 "FIXES: no such thing, deadbeef0, invoicing/01")
        [c] = self.trace("invoicing/02")["tasks"][0]["commits"]
        self.assertEqual(c["fixes"], [
            {"ref": task_commit[:9].lower(), "kind": "commit", "commit": task_commit},
            {"ref": "invoicing/01", "kind": "task", "commit": ""},
            {"ref": "no such thing", "kind": "unresolved", "commit": ""},
            {"ref": "deadbeef0", "kind": "unresolved", "commit": ""}])  # hexadecimal, but no commit of this repository
        md = r.ok("trace", "invoicing/02")
        self.assertIn(f"Fixes: {task_commit[:9].lower()}, invoicing/01, no such thing (unresolved), deadbeef0 (unresolved))", md)
        f = self.trace("src/billing/numbers.py")
        self.assertEqual([[x["ref"] for x in c["fixes"]] for c in f["commits"]][0][:2], [task_commit[:9].lower(), "invoicing/01"])
        self.assertEqual([c["fixes"] for c in f["commits"]][1:], [[], []])
        self.assertIn("; Fixes: ", r.ok("trace", "src/billing/numbers.py"))

    def test_a_trailer_naming_the_proposal_by_path_is_listed(self):
        """`discipline trace` reads a `Proposal:` value the way `build plan` does (`trace.named`): the
        path form names the proposal too, and a path in a subfolder names none."""
        r = self.repo
        r.write("src/billing/numbers.py", "seq = 4\n")
        r.commit("by path\n\nProposal: docs/proposals/invoicing.md")
        r.write("src/billing/numbers.py", "seq = 5\n")
        r.commit("not ours\n\nProposal: docs/proposals/sub/invoicing.md")
        self.assertEqual([c["subject"] for c in self.trace("invoicing")["otherCommits"]], ["by path"])

    def test_an_unknown_reference_says_what_it_takes(self):
        out = self.repo.run("trace", "nothing-here")
        self.assertEqual(out.returncode, 2)
        self.assertIn("not a proposal", out.stderr)
        self.assertIn("no task invoicing/09", self.repo.run("trace", "invoicing/09").stderr)
        self.assertIn("no assumption invoicing#a9", self.repo.run("trace", "invoicing#a9").stderr)



class RequestHeadingTest(unittest.TestCase):
    """Proposals before 0.7 head the request "Request (verbatim)"; later ones summarise it under "Request"."""

    def test_both_headings_are_read_and_comments_dropped(self):
        with tempfile.TemporaryDirectory() as d:
            for heading in ("## Request (verbatim)", "## Request"):
                p = Path(d) / "p.md"
                p.write_text(f"---\ntitle: x\n---\n{heading}\n\n<!-- hint -->\nAnn asked for numbers.\n\n## Summary\n\n- y\n")
                self.assertEqual(trace.request_of(p), "Ann asked for numbers.")


class VerifiedLineTest(unittest.TestCase):
    """Reading a `Verified:` line's value (docs/proposals/gate-speed.md §3.8): case, spaces, `none` with
    and without a reason, reasons holding commas and parentheses, and what isn't a stamp."""

    def test_the_tricky_values(self):
        cases = {
            "gate, review": {"none": False, "reason": "", "checks": ["gate", "review"], "cached": False},
            "  GATE (Cached) ,review,  smoke ,affected ": {"none": False, "reason": "", "checks": ["gate", "review", "smoke", "affected"], "cached": True},
            "gate(cached)": {"none": False, "reason": "", "checks": ["gate"], "cached": True},
            "gate (slow)": {"none": False, "reason": "", "checks": ["gate"], "cached": False},
            "gate, gate, e2e": {"none": False, "reason": "", "checks": ["gate", "e2e"], "cached": False},  # a project's own
            "none": {"none": True, "reason": "", "checks": [], "cached": False},
            "None ()": {"none": True, "reason": "", "checks": [], "cached": False},
            "NONE (docs only, no code)": {"none": True, "reason": "docs only, no code", "checks": [], "cached": False},
            "none ( a (nested)   reason )": {"none": True, "reason": "a (nested) reason", "checks": [], "cached": False},
            "gate, none (forgot)": {"none": True, "reason": "forgot", "checks": [], "cached": False},
            "gate\x1dreview": {"none": False, "reason": "", "checks": ["gate", "review"], "cached": False},  # two lines
        }
        for value, want in cases.items():
            self.assertEqual(trace.parse_verified(value), want, value)
        for nothing in ("", "   ", ",", " , ,", "(cached)", None):
            self.assertIsNone(trace.parse_verified(nothing), nothing)
            self.assertEqual(trace.verified_value(nothing), "")

    def test_written_the_one_way_and_read_back(self):
        for value, text in (("gate (cached), review", "gate (cached), review"), (" Gate ,REVIEW", "gate, review"),
                            ("none", "none"), ("none(why, not)", "none (why, not)")):
            self.assertEqual(trace.verified_value(value), text)
            self.assertEqual(trace.verified_value(text), text)  # a fixed point
            self.assertEqual(trace.parse_verified(text), trace.parse_verified(value))


class FixesTrailerTest(unittest.TestCase):
    """Reading a `Fixes:` trailer's values (docs/proposals/harness-independence.md §3.12): case, spaces,
    several values and lines, commits, task ids, anything else kept, and none."""

    def test_the_tricky_values(self):
        cases = {
            "abc1234": ["abc1234"],
            "  ABC1234 ": ["abc1234"],
            "abc1234, invoicing/02": ["abc1234", "invoicing/02"],
            "Invoicing/2,invoicing/002 , INVOICING/02": ["invoicing/02"],  # one task in three spellings
            "abc1234\x1dinvoicing/3\nxyz": ["abc1234", "invoicing/03", "xyz"],  # several lines read as one
            "the  login   bug": ["the login bug"],  # kept as written, spaces collapsed
            "abc": ["abc"],  # too short for a commit name: kept, `resolve_fix` flags it
            ",, ,": [],
            "": [],
            None: [],
        }
        for value, want in cases.items():
            self.assertEqual(trace.parse_fixes(value), want, value)
            self.assertEqual(trace.parse_fixes(", ".join(want)), want, value)  # a fixed point: written back, read the same

    def test_what_is_neither_a_commit_nor_a_task_is_unresolved(self):
        with tempfile.TemporaryDirectory() as d:  # no repository: no commit resolves
            for value, kind in (("abc1234", "unresolved"), ("invoicing/02", "task"), ("the login bug", "unresolved"),
                                ("abc", "unresolved")):
                self.assertEqual(trace.resolve_fix(value, Path(d))["kind"], kind, value)
        self.assertEqual(trace.fixes_text([{"ref": "x/01", "kind": "task"}, {"ref": "y", "kind": "unresolved"}]),
                         "x/01, y (unresolved)")


class RewrittenCommitTest(unittest.TestCase):
    """A commit a rebase delivery rewrote (docs/SPEC.md §6.9, delivery by rebase), once it is gone, is looked up
    in the rewrite map by the readers of commit IDs: a task's `base`, a `Fixes:` value, `discipline trace`."""

    def setUp(self):
        self.repo = r = TaskRepo()
        r.ok("tasks", "new", "Numbers", "--proposal", "invoicing", "--owns", "src/billing/")
        r.commit("a task")
        path = Path(worktrees.create(r.root, "r1", "main")["path"])
        (path / "src" / "run.py").write_text("r = 1\n")
        subprocess.run(["git", "add", "-A"], cwd=path, check=True, env=clean_env())
        subprocess.run(["git", "commit", "-q", "-m", "run work"], cwd=path, check=True, env=clean_env())
        self.old = r.git("rev-parse", "discipline/run/r1").strip()
        r.write("src/main.py", "m = 1\n")
        r.commit("main moved")
        done = worktrees.deliver(r.root, "r1", "main", integrate="rebase")
        assert done["state"] == "delivered", done
        self.new = done["commit"]
        # The task started at the run's commit (a base may name a commit: an older record, a person's edit).
        rel = "docs/tasks/invoicing/01-numbers.md"
        frontmatter.update_fields(r.root / rel, base=self.old)
        r.git("add", "--", rel)
        r.git("commit", "-q", "-m", f"a fix\n\nFixes: {self.old[:10]}")
        worktrees.finish(r.root, "r1", "main")
        r.git("reflog", "expire", "--expire=now", "--all")
        r.git("gc", "-q", "--prune=now")
        assert r.try_git("cat-file", "-e", f"{self.old}^{{commit}}").returncode != 0, "the old commit is gone"

    def tearDown(self):
        self.repo.close()

    def test_trace_resolves_a_rewritten_base_through_the_map(self):
        v = json.loads(self.repo.ok("trace", "invoicing/01", "--json"))
        t = v["tasks"][0]
        self.assertEqual((t["base"], t["baseWas"]), (self.new, self.old))
        md = self.repo.ok("trace", "invoicing/01")
        self.assertIn(f"- Base: `{self.new[:12]}`, rebased from `{self.old[:12]}` (the rewrite map)", md)

    def test_a_fixes_value_naming_a_rewritten_commit_resolves(self):
        got = trace.resolve_fix(self.old[:10], self.repo.root)
        self.assertEqual(got, {"ref": self.old[:10], "kind": "commit", "commit": self.new, "rewritten": True})
        self.assertEqual(trace.fixes_text([got]), f"{self.old[:10]} (rebased as {self.new[:12]})")
        v = json.loads(self.repo.ok("trace", "docs/tasks/invoicing/01-numbers.md", "--json"))
        fix = next(c for c in v["commits"] if c["subject"] == "a fix")
        self.assertEqual(fix["fixes"], [got], "the file trace shows the commit it names as rebased")
        md = self.repo.ok("trace", "docs/tasks/invoicing/01-numbers.md")
        self.assertIn(f"Fixes: {self.old[:10]} (rebased as {self.new[:12]})", md)

    def test_a_base_that_still_exists_is_left_alone(self):
        r = self.repo
        rel = "docs/tasks/invoicing/01-numbers.md"
        head = r.git("rev-parse", "HEAD").strip()
        frontmatter.update_fields(r.root / rel, base=head)
        t = json.loads(r.ok("trace", "invoicing/01", "--json"))["tasks"][0]
        self.assertEqual(t["base"], head)
        self.assertNotIn("baseWas", t)


if __name__ == "__main__":
    unittest.main()
