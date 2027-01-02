"""The DAG runner's review pipeline (`run_review.py`; docs/SPEC.md §6.9 "The review pipeline"): the review-loop
scenarios that tests/test_review.py, tests/test_review_context.py and tests/test_checks_from_base.py pin on
workflows/review-loop.js, run through the executor with the fake runner against real temporary repositories
(`test_tasks.TaskRepo`: units billing and core), each asserting the workflow's outcome: the history, the
ledger, the trees, the runs log and the run's result. Also: the second verifier runs only for refuted
serious security or supply-chain findings; a read-only agent that edits a file means nothing is fixed or
marked; delta passes stop at `maxDelta`; the roles' input files name the plan's run and are written by the
executor (no extra agent); the plan's units are claimed for the run and released."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_checks_from_base import EDITS, OVERLAY  # noqa: E402
from test_review_context import ContextRepo  # noqa: E402
from test_tasks import TaskRepo  # noqa: E402
from test_team import clean_env  # noqa: E402
from discipline import runners, runs, run_review, worktrees  # noqa: E402
from discipline.prompt import prompt_hash  # noqa: E402

DEFECT = {"lens": "behaviour", "severity": "medium", "file": "src/billing/invoice.py", "title": "D1", "type": "defect",
          "kind": "off-by-one", "scenario": "s", "fix": "f"}
QUESTION = {"lens": "behaviour", "severity": "low", "file": "src/billing/invoice.py", "title": "Q1", "type": "question",
            "kind": "unwritten-default", "scenario": "unclear", "fix": "50", "options": ["50", "100"], "blocking": False}
CLEAN = {"findings": [], "coverage": [], "skipped": []}
USAGE = {"input": 900, "output": 100, "cache": 0, "costUsd": 0.01, "model": "fake-model"}


def found(*findings) -> list:
    return [{"answer": {"findings": list(findings), "coverage": [], "skipped": []}, "usage": USAGE}]


def verdicts(*real) -> list:
    """A verifier's answer: one verdict per finding, in order (None: no verdict for that one)."""
    return [{"answer": {"verdicts": [{"index": i, "real": x, "reason": "yes" if x else "no"} for i, x in enumerate(real) if x is not None]}}]


def fixed(fixed_ids=(), assumed=(), rejected=(), edit=None) -> list:
    answer = {"fixed": list(fixed_ids), "rejected": list(rejected), "assumed": [{"id": a} if isinstance(a, str) else a for a in assumed],
              "gatePassing": True, "gateFailures": []}
    return [*([{"edit": edit}] if edit else []), {"answer": answer}]


class KeyedRunner(runners.FakeRunner):
    """The fake runner with a script per role and unit (`reviewer:core`, `skeptic:billing`), read from the
    prompt, falling back to the role's: readers run at once, so which thread asks first decides nothing."""

    KEYS = {"reviewer": r"Unit: (\S+) \(", "skeptic": r"findings \(([^)]+)\) of the", "second-verifier": r"finding\(s\) \(([^)]+)\) of"}

    def __init__(self, script):
        super().__init__(script)
        self.lock = threading.Lock()

    def attempt(self, role, prompt, schema, cwd, model, limits, session):
        m = re.search(self.KEYS.get(role, r"(?!x)x"), prompt)
        key = f"{role}:{m.group(1)}" if m and f"{role}:{m.group(1)}" in self.script else role
        with self.lock:
            got = super().attempt(key, prompt, schema, cwd, model, limits, session)
            self.calls[-1]["role"] = role
            self.calls[-1]["key"] = key
            return got


class ReviewRepo(TaskRepo):
    """TaskRepo (units billing, src/billing/**, and core, the rest of src/; never reviewed) with every role
    on the fake runner."""

    def __init__(self) -> None:
        super().__init__()
        fake_runners(self)


def fake_runners(repo) -> None:
    settings = repo.read_config("project")
    settings["runners"] = {"default": {"runner": "fake"}}
    repo.write_config("project", settings)
    repo.commit("every role on the fake runner")


def subprocess_out(argv: list[str], cwd: Path) -> str:
    return subprocess.run(argv, cwd=cwd, capture_output=True, text=True, check=True, env=clean_env()).stdout.strip()


def jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text().splitlines() if x.strip()] if path.is_file() else []


class RunReviewTest(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.dict(os.environ, {runners.FAKE_ENV: "1"})
        patcher.start()
        self.addCleanup(patcher.stop)

    def repo(self, cls=ReviewRepo) -> TaskRepo:
        r = cls()
        self.addCleanup(r.close)
        return r

    def review(self, repo, script: dict, **options) -> dict:
        self.fake = KeyedRunner(script)
        out = run_review.start(repo.root, {"units": ["billing"], **options}, make_runner=lambda name: self.fake)
        self.out = out
        self.wt = Path(out["worktree"]["path"])
        return out

    def state(self, name: str) -> list[dict]:
        """A review record in the run's worktree (history, ledger, trees, runs)."""
        return jsonl(self.wt / ".claude/review" / f"{name}.jsonl")

    def started(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for e in runs.Run.open(self.wt.parents[2], self.out["runId"]).events():
            if e["event"] == "started":
                counts[e["node"]] = counts.get(e["node"], 0) + 1
        return counts

    def prompt_of(self, role: str, n: int = 0) -> str:
        return [c["prompt"] for c in self.fake.calls if c["role"] == role][n]

    def by_title(self) -> dict[str, dict]:
        return {o["title"]: o for o in self.out["outcomes"]}

    def input_of(self, node: str) -> dict:
        """The input file the executor wrote for an agent node (its `files`), as its events recorded it."""
        for e in runs.Run.open(self.wt.parents[2], self.out["runId"]).events():
            if e["event"] == "added" and e["nodes"][0]["id"] == node:
                files = e["nodes"][0]["inputs"]["files"]
                return next(iter(files.values()))
        raise AssertionError(f"no node {node}")

    # ---- a clean review, and the records ------------------------------------------------------------------

    def test_a_clean_review_marks_every_pair_records_the_tree_and_logs_the_run(self):
        """test_review `test_every_agent_step_is_recorded...`: one reviewer, no findings: every pair of the unit
        marked in the ledger, its tree recorded, the run and its reviewer's step logged (with seconds, tokens and
        cost now), nothing verified or fixed; the plan's units claimed for the run, then released."""
        r = self.repo()
        out = self.review(r, {"reviewer": found()})
        lenses = r.read_config("units")["lenses"]
        self.assertEqual((out["marked"], out["failedUnits"], out["reviewed"], out["readOnlyHeld"]), (len(lenses), [], ["billing"], True))
        self.assertEqual({(x["unit"], x["lens"]) for x in self.state("ledger")}, {("billing", lens) for lens in lenses})
        self.assertEqual([t["unit"] for t in self.state("trees")], ["billing"])
        self.assertEqual(self.state("history"), [])
        self.assertEqual([c["role"] for c in self.fake.calls], ["reviewer"])
        logged = self.state("runs")
        run = next(x for x in logged if x.get("loop") == "review")
        self.assertEqual((run["agents"], run["units"], run["repairs"], run["flakes"]), (1, ["billing"], 0, []))
        step = next(x for x in logged if x.get("kind") == "step")
        self.assertEqual((step["run"], step["role"], step["label"], step["tokens"], step["cost"], step["result"]),
                         (run["run"], "reviewer", "review:billing", 1000, 0.01, "ok"))
        self.assertEqual(step["inputs"]["unit"], "billing")
        self.assertEqual(step["promptHash"], prompt_hash(self.fake.calls[0]["prompt"]))
        self.assertIsInstance(step["seconds"], float)
        self.assertTrue(out["recordOk"])
        counts = self.started()
        self.assertEqual((counts.get("claim-units"), counts.get("release-units")), (1, 1))
        self.assertEqual(worktrees.claims(r.root), [])
        # The person's checkout has none of it: the records wait in the run's kept worktree.
        self.assertEqual(jsonl(r.root / ".claude/review/ledger.jsonl"), [])
        self.assertFalse(out["worktree"]["removed"])
        self.assertIn("commit the review's records", out["next"])
        last = runs.Run.open(r.root, out["runId"]).events()[-1]
        self.assertEqual((last["event"], last["reason"], last["done"]), ("run-stopped", "review complete", True))

    def test_nothing_stale_is_a_clean_run_with_no_agent(self):
        r = self.repo()
        r.review_all()
        r.commit("reviewed")
        out = self.review(r, {})
        self.assertEqual((out["clean"], self.fake.calls), (True, []))
        self.assertIn("every (unit, lens) pair is current — nothing to review", out["logs"])
        self.assertEqual(out["next"], "nothing: every (unit, lens) pair is current")

    # ---- findings: verify, fix, delta, record -------------------------------------------------------------

    def test_findings_are_verified_fixed_built_on_delta_reviewed_and_recorded(self):
        """test_review `test_findings_keep_their_kind_and_type_and_the_run_is_passed_to_record`,
        `test_an_unverified_question_is_not_built_but_kept_open_to_verify_again`: the defect fixed, the confirmed
        question built on its recommendation (assumed, listed for people), the question no verifier judged
        (twice) kept open and reported as a flake; the fixer's change delta-reviewed, so the pairs are marked."""
        r = self.repo()
        script = {"reviewer": found(DEFECT, QUESTION, {**QUESTION, "title": "Q2"}),
                  "skeptic": [*verdicts(True, True, None), *verdicts(None)],
                  "fixer": fixed(["billing#1"], ["billing#2"], edit={"src/billing/invoice.py": "total = 1\n"}),
                  "delta-reviewer": found()}
        out = self.review(r, script)
        got = self.by_title()
        self.assertEqual({t: (o["status"], o["kind"], o["type"]) for t, o in got.items()},
                         {"D1": ("fixed", "off-by-one", "defect"), "Q1": ("assumed", "unwritten-default", "question"),
                          "Q2": ("open", "unwritten-default", "question")})
        self.assertEqual((got["Q2"]["confirmed"], [a["title"] for a in out["assumed"]]), (False, ["Q1"]))
        self.assertEqual([c["role"] for c in self.fake.calls], ["reviewer", "skeptic", "skeptic", "fixer", "delta-reviewer"])
        self.assertEqual([h["title"] for h in self.state("history")], ["Q2", "D1", "Q1"])
        self.assertEqual(out["marked"], len(r.read_config("units")["lenses"]))
        self.assertEqual((self.wt / "src/billing/invoice.py").read_text(), "total = 1\n")
        self.assertIn("Q1", (self.wt / "docs/assumptions/invoicing.md").read_text()
                      if (self.wt / "docs/assumptions/invoicing.md").is_file()
                      else "".join(p.read_text() for p in (self.wt / "docs/assumptions").glob("*.md")))
        run = next(x for x in self.state("runs") if x.get("loop") == "review")
        self.assertEqual((run["agents"], run["repairs"]), (5, 0))
        self.assertEqual(run["flakes"], [{"lens": "behaviour", "unit": "billing", "file": "src/billing/invoice.py", "title": "Q2"}])
        steps = [x for x in self.state("runs") if x.get("kind") == "step"]
        self.assertEqual([s["label"] for s in steps], ["review:billing", "verify:billing", "verify-again:billing", "fix", "delta:1"])
        self.assertEqual([s["result"] for s in steps], ["ok", "ok", "no-verdicts", "ok", "ok"])
        # The skeptic asked again sees only the finding without a verdict; the fixer builds only the confirmed question.
        self.assertEqual([f["title"] for f in self.input_of("verify-again:billing")["findings"]], ["Q2"])
        fixer = self.prompt_of("fixer")
        build_on = fixer.split("Questions to build on their recommended option", 1)[1]
        self.assertIn("Q1", build_on)
        self.assertNotIn("Q2", build_on)
        self.assertEqual(self.input_of("fix")["assume"][0]["title"], "Q1")

    def test_every_agent_gets_its_prompt_from_the_cli_with_the_inputs_only_the_loop_has(self):
        """test_review `test_every_agent_gets_its_prompt_from_the_cli...`: the reviewer names its run; the
        skeptic's, the second verifier's, the fixer's and the delta reviewer's inputs are files under
        .claude/build/prompts/ naming the plan's run, written by the executor before the agent (no `input:` step,
        no extra agent)."""
        r = self.repo()
        security = {**DEFECT, "lens": "security", "severity": "high", "title": "S1"}
        script = {"reviewer": found(DEFECT, security), "skeptic": verdicts(True, False),
                  "second-verifier": verdicts(False), "fixer": fixed(["billing#1"]), "delta-reviewer": found()}
        self.review(r, script)
        plan_run = json.loads((self.wt / ".claude/review/run.json").read_text())["started"]
        added = {e["nodes"][0]["id"]: e["nodes"][0] for e in runs.Run.open(r.root, self.out["runId"]).events() if e["event"] == "added"}
        self.assertEqual(added["review:billing"]["inputs"]["args"], ["billing", "--run", str(plan_run)])
        expected = {"verify:billing": ("skeptic", "verify-billing"), "verify2:billing": ("second-verifier", "verify2-billing"),
                    "fix": ("fixer", "fix"), "delta:1": ("delta-reviewer", "delta-1")}
        for node, (role, name) in expected.items():
            inputs = added[node]["inputs"]
            file = f".claude/build/prompts/{name}.json"
            self.assertEqual((inputs["role"], inputs["args"], list(inputs["files"])), (role, ["--input", file], [file]), node)
            self.assertEqual(inputs["files"][file]["run"], plan_run, node)
            self.assertEqual(json.loads((self.wt / file).read_text())["run"], plan_run, node)
        self.assertFalse([n for n in added if n.startswith("input:")])
        self.assertEqual([f["title"] for f in self.input_of("verify:billing")["findings"]], ["D1", "S1"])
        self.assertEqual([f["title"] for f in self.input_of("verify2:billing")["findings"]], ["S1"])
        delta = self.input_of("delta:1")
        self.assertEqual((delta["units"], delta["fixedUnits"]), (["billing"], ["billing"]))
        self.assertIn({"lens": "behaviour", "unit": "billing"}, delta["lenses"])
        # Each agent got exactly what `discipline prompt` prints for it in the run's worktree.
        steps = {s["label"]: s for s in self.out["steps"]}
        for call in self.fake.calls:
            self.assertIn(prompt_hash(call["prompt"]), {s["promptHash"] for s in steps.values()})
        self.assertEqual(steps["verify:billing"]["inputs"], {"scope": "billing", "findings": ["billing#1", "billing#2"],
                                                             "input": ".claude/build/prompts/verify-billing.json"})

    def test_the_second_verifier_runs_only_for_refuted_critical_or_high_security_or_supply_chain_findings(self):
        """review-loop.js `needsSecondOpinion`: refuted by both, a serious finding is rejected; upheld by the second,
        it goes to the fixer (disputed); a refuted medium security finding, or a high one in another lens, gets
        no second look."""
        r = self.repo()
        s1 = {**DEFECT, "lens": "security", "severity": "high", "title": "S1"}
        c1 = {**DEFECT, "lens": "supply-chain", "severity": "critical", "title": "C1"}
        m1 = {**DEFECT, "lens": "security", "severity": "medium", "title": "M1"}
        b1 = {**DEFECT, "lens": "behaviour", "severity": "high", "title": "B1"}
        script = {"reviewer": found(s1, c1, m1, b1), "skeptic": verdicts(False, False, False, False),
                  "second-verifier": verdicts(False, True), "fixer": fixed(["billing#2"]), "delta-reviewer": found()}
        out = self.review(r, script)
        self.assertEqual([f["title"] for f in self.input_of("verify2:billing")["findings"]], ["S1", "C1"])
        got = self.by_title()
        self.assertEqual({t: o["status"] for t, o in got.items()}, {"S1": "rejected", "C1": "fixed", "M1": "rejected", "B1": "rejected"})
        self.assertEqual([d["title"] for d in out["disputed"]], ["C1"])
        self.assertIn("second (upheld)", got["C1"]["verdict"])
        self.assertEqual([c["role"] for c in self.fake.calls].count("second-verifier"), 1)
        # Nothing serious in those lenses refuted: no second verifier at all, and nothing for the fixer.
        r2 = self.repo()
        out = self.review(r2, {"reviewer": found(m1, b1), "skeptic": verdicts(False, False)})
        self.assertNotIn("second-verifier", [c["role"] for c in self.fake.calls])
        self.assertNotIn("verify2:billing", self.started())
        self.assertNotIn("fix", self.started())
        self.assertEqual({o["status"] for o in out["outcomes"]}, {"rejected"})

    def test_a_second_verifier_without_a_verdict_is_asked_again_and_then_the_finding_goes_to_the_fixer(self):
        """test_review `test_a_second_verifier_without_a_verdict_is_asked_again...`
        (docs/decisions/2026-12-01-defects-nobody-refuted-are-fixed-a-verifier-without-a-verdic.md)."""
        r = self.repo()
        s1 = {**DEFECT, "lens": "security", "severity": "high", "title": "S1"}
        script = {"reviewer": found(s1), "skeptic": verdicts(False), "second-verifier": [*verdicts(), {"fail": "crashed"}],
                  "fixer": fixed(["billing#1"]), "delta-reviewer": found()}
        out = self.review(r, script)
        counts = self.started()
        self.assertEqual((counts.get("verify2:billing"), counts.get("verify2-again:billing")), (1, 1))
        self.assertEqual(self.by_title()["S1"]["status"], "fixed")
        self.assertEqual([f["title"] for f in self.input_of("fix")["findings"]], ["S1"])
        self.assertEqual(out["run"]["flakes"], [{"lens": "security", "unit": "billing", "file": "src/billing/invoice.py", "title": "S1"}])

    def test_a_verifier_without_a_verdict_is_asked_again_and_a_defect_nobody_refuted_is_fixed(self):
        """test_review `test_a_verifier_without_a_verdict_is_asked_again` and
        `test_a_defect_nobody_refuted_is_fixed_and_a_silent_verifier_is_reported_as_a_flake`."""
        r = self.repo()
        script = {"reviewer": found(DEFECT, QUESTION), "skeptic": [*verdicts(), *verdicts()],
                  "fixer": fixed(["billing#1"]), "delta-reviewer": found()}
        out = self.review(r, script)
        got = self.by_title()
        self.assertEqual((got["D1"]["status"], got["Q1"]["status"], got["Q1"]["confirmed"]), ("fixed", "open", False))
        self.assertEqual(sorted(f["title"] for f in out["verifierFlakes"]), ["D1", "Q1"])
        self.assertIn("#0", self.prompt_of("skeptic", 1))
        self.assertEqual(self.input_of("fix")["assume"], [])

    # ---- the fixer's answers ----------------------------------------------------------------------------

    def test_a_question_the_fixer_judges_blocking_is_recorded_blocking_and_one_it_rejects_stays_a_question(self):
        r = self.repo()
        blocking = {"id": "billing#2", "justification": "would delete data",
                    "question": {"unclear": "deleting is final", "options": ["void", "delete"], "recommended": "void"}}
        script = {"reviewer": found(DEFECT, QUESTION, {**QUESTION, "title": "Q2"}), "skeptic": verdicts(True, True, True),
                  "fixer": fixed(["billing#1"], rejected=[blocking, {"id": "billing#3", "justification": "the spec settles it"}]),
                  "delta-reviewer": found()}
        out = self.review(r, script)
        got = self.by_title()
        self.assertEqual((got["Q1"]["status"], got["Q1"]["blocking"], got["Q1"]["scenario"], got["Q1"]["fix"]),
                         ("question", True, "deleting is final", "void"))
        self.assertEqual((got["Q2"]["status"], got["Q2"]["blocking"]), ("question", False))
        self.assertEqual(sorted(q["blocking"] for q in out["questions"]), [False, True])

    def test_a_failed_fixer_leaves_its_findings_open_and_the_next_run_builds_them(self):
        """test_review `test_questions_put_off_by_a_failed_fixer_stay_open_and_are_built_next_run`: the next run
        carries the open rows (`review plan`'s `open`): the confirmed defect and question go straight to the fixer,
        without a reviewer or a skeptic."""
        r = self.repo()
        out = self.review(r, {"reviewer": found(DEFECT, QUESTION), "skeptic": verdicts(True, True), "fixer": [{"fail": "crashed"}]})
        got = self.by_title()
        self.assertEqual((got["D1"]["status"], got["D1"]["confirmed"]), ("open", True))
        self.assertEqual((got["Q1"]["status"], got["Q1"]["type"], got["Q1"]["confirmed"], got["Q1"]["options"]),
                         ("open", "question", True, ["50", "100"]))
        self.assertIn("fixer failed — findings recorded as open", out["logs"])
        self.assertNotIn("delta:1", self.started())
        # The records committed and on main, as a person would after the run: the next run carries the open rows.
        for name in ("history", "ledger", "trees", "runs"):
            shutil.copy(self.wt / ".claude/review" / f"{name}.jsonl", r.root / ".claude/review" / f"{name}.jsonl")
        r.commit("the first review's records")
        out = self.review(r, {"fixer": fixed(["open#1"], ["open#2"]), "delta-reviewer": found()})
        self.assertEqual([c["role"] for c in self.fake.calls], ["fixer", "delta-reviewer"])
        self.assertEqual({t: o["status"] for t, o in self.by_title().items()}, {"D1": "fixed", "Q1": "assumed"})
        self.assertIn("Q1", self.prompt_of("fixer").split("Questions to build on their recommended option", 1)[1])

    # ---- what keeps a unit unmarked -----------------------------------------------------------------------

    def test_a_read_only_agent_that_edits_a_file_means_nothing_is_fixed_or_marked(self):
        """review-loop.js `review touched`: a reviewer's write is found, the findings stay open (the verified one
        keeps its flag), nothing is fixed or marked and the unit counts as failed; the write is left in place."""
        r = self.repo()
        script = {"reviewer": [{"edit": {"src/billing/invoice.py": "total = 2  # a reviewer's edit\n"}}, *found(DEFECT)],
                  "skeptic": verdicts(True)}
        out = self.review(r, script)
        self.assertEqual((out["readOnlyHeld"], out["strayWrites"], out["failedUnits"], out["marked"]),
                         (False, ["src/billing/invoice.py"], ["billing"], 0))
        self.assertEqual((self.by_title()["D1"]["status"], self.by_title()["D1"]["confirmed"]), ("open", True))
        self.assertNotIn("fixer", [c["role"] for c in self.fake.calls])
        self.assertEqual(self.state("ledger"), [])
        self.assertTrue(any(line.startswith("files changed during the read-only phases: src/billing/invoice.py") for line in out["logs"]))
        self.assertIn("review incomplete: billing unmarked", runs.Run.open(r.root, out["runId"]).events()[-1]["reason"])
        # node-worktrees-and-delivery §3.5: the reviewer ran in a detached worktree of its own, so its edit never
        # reached the run's worktree or branch; the node that removed that worktree failed, naming the edit.
        reviewer = next(c for c in self.fake.calls if c["role"] == "reviewer")
        self.assertEqual(reviewer["cwd"], str(worktrees.node_worktree(r.root, out["runId"], "review:billing")))
        self.assertEqual((self.wt / "src/billing/invoice.py").read_text(), (r.root / "src/billing/invoice.py").read_text())
        self.assertNotIn("reviewer's edit", self.wt.joinpath("src/billing/invoice.py").read_text())
        self.assertNotIn("src/billing/invoice.py", worktrees.uncommitted(self.wt))
        self.assertFalse(Path(reviewer["cwd"]).exists())
        unpin = [e for e in runs.Run.open(r.root, out["runId"]).events() if e["event"] == "finished" and e["node"] == "unpin"]
        self.assertEqual((unpin[0]["state"], unpin[0]["result"]["changed"]), ("failed", {"review:billing": ["src/billing/invoice.py"]}))
        self.assertTrue(any(line.startswith("review:billing edited files in its read-only worktree") for line in out["logs"]))

    def test_read_only_nodes_see_the_run_s_tree_as_it_is_in_worktrees_of_their_own_made_with_the_setup(self):
        """node-worktrees-and-delivery §3.5: each reader gets a detached worktree at the run's worktree's files as
        they are (the delta reviewer sees the fixer's uncommitted change), with the review plan in it and
        `worktreeSetup` run there; every such worktree is removed after its node."""
        r = self.repo()
        project = r.read_config("project")
        project["worktreeSetup"] = "echo set-up > .setup-ran"
        r.write_config("project", project)
        r.commit("a worktree setup")
        seen: dict[str, dict] = {}

        class Looking(KeyedRunner):
            def attempt(self, role, prompt, schema, cwd, model, limits, session):
                where = Path(cwd)
                seen[role] = {"cwd": str(where), "invoice": (where / "src/billing/invoice.py").read_text(),
                              "setup": (where / ".setup-ran").is_file(), "plan": (where / ".claude/review/run.json").is_file(),
                              "head": subprocess_out(["git", "rev-parse", "HEAD"], where)}
                return super().attempt(role, prompt, schema, cwd, model, limits, session)
        self.fake = Looking({"reviewer": found(DEFECT), "skeptic": verdicts(True),
                             "fixer": fixed(["billing#1"], edit={"src/billing/invoice.py": "total = 1\n"}), "delta-reviewer": found()})
        out = run_review.start(r.root, {"units": ["billing"]}, make_runner=lambda name: self.fake)
        self.out, self.wt = out, Path(out["worktree"]["path"])
        self.assertEqual(self.by_title()["D1"]["status"], "fixed")
        for role in ("reviewer", "skeptic", "delta-reviewer"):
            self.assertNotEqual(seen[role]["cwd"], str(self.wt), role)
            self.assertTrue(seen[role]["setup"] and seen[role]["plan"], role)
            self.assertFalse(Path(seen[role]["cwd"]).exists(), role)
            self.assertEqual(seen[role]["head"], subprocess_out(["git", "rev-parse", "HEAD"], self.wt), role)
        self.assertEqual(seen["fixer"]["cwd"], str(self.wt))
        self.assertEqual(seen["delta-reviewer"]["invoice"], "total = 1\n")
        self.assertNotEqual(seen["reviewer"]["invoice"], "total = 1\n")
        self.assertFalse((self.wt.parent / worktrees.NODES / out["runId"]).exists())

    def test_a_delta_reviewer_that_edits_its_pinned_worktree_leaves_the_fix_unmarked(self):
        """node-worktrees-and-delivery §3.5, assumption a30: the delta reviewer's edit is discarded with its
        worktree, the run's worktree keeps the fixer's version, and the units it re-reviewed count as failed and
        stay unmarked (the fix was not re-reviewed by a reader that held to read-only)."""
        r = self.repo()
        script = {"reviewer": found(DEFECT), "skeptic": verdicts(True),
                  "fixer": fixed(["billing#1"], edit={"src/billing/invoice.py": "total = 1\n"}),
                  "delta-reviewer": [{"edit": {"src/billing/invoice.py": "total = 9  # the delta reviewer's edit\n"}},
                                     *found()]}
        out = self.review(r, script)
        self.assertEqual((self.wt / "src/billing/invoice.py").read_text(), "total = 1\n", "the fixer's version stays")
        self.assertIn("billing", out["failedUnits"])
        self.assertEqual([x for x in self.state("ledger") if x.get("unit") == "billing"], [])
        self.assertIn("the delta reviewer edited files — fixer changes are not re-reviewed; units stay unmarked for safety",
                      out["logs"])
        self.assertTrue(any(line.startswith("delta:1 edited files in its read-only worktree (src/billing/invoice.py)")
                            for line in out["logs"]), out["logs"])
        self.assertFalse((self.wt.parent / worktrees.NODES / out["runId"]).exists())

    def test_a_read_only_node_whose_worktree_could_not_be_made_does_not_run(self):
        """node-worktrees-and-delivery §3.5, assumption a29: when `worktreeSetup` fails in a reader's worktree the
        reader never runs (not in the run's worktree either), its unit counts as failed and stays unmarked, and
        no node folder is left behind."""
        r = self.repo()
        project = r.read_config("project")
        project["worktreeSetup"] = 'case "$PWD" in */.nodes/*) echo no network >&2; exit 3;; esac'  # the run's own passes
        r.write_config("project", project)
        r.commit("a setup that fails in node worktrees")
        out = self.review(r, {"reviewer": found(DEFECT), "skeptic": verdicts(True)})
        self.assertEqual([c["role"] for c in self.fake.calls if c["role"] == "reviewer"], [])
        self.assertEqual(out["failedUnits"], ["billing"])
        self.assertEqual((out["marked"], self.state("ledger")), (0, []))
        self.assertTrue(any(line.startswith("review:billing got no worktree of its own, so it did not run: `worktreeSetup`")
                            and "exit 3" in line for line in out["logs"]), out["logs"])
        self.assertFalse((self.wt.parent / worktrees.NODES / out["runId"]).exists())

    def test_a_fixer_that_stalls_leaves_its_work_as_a_checkpoint(self):
        """node-worktrees-and-delivery §3.5: a writing node that ends other than ok (here its idle limit) has its
        worktree's tree kept under refs/discipline/checkpoints/<run>/<node>, a tree; the findings stay open."""
        r = self.repo()
        script = {"reviewer": found(DEFECT), "skeptic": verdicts(True),
                  "fixer": [{"edit": {"src/billing/invoice.py": "total = 3  # half done\n"}}, {"silent": True}]}
        out = self.review(r, script)
        self.assertEqual(self.by_title()["D1"]["status"], "open")
        ref = worktrees.checkpoint_ref(out["runId"], "fix")
        self.assertEqual(r.git("cat-file", "-t", ref).strip(), "tree")
        self.assertEqual(r.git("show", f"{ref}:src/billing/invoice.py"), "total = 3  # half done\n")
        self.assertTrue(any(line.startswith("fix ended before finishing") and ref in line for line in out["logs"]), out["logs"])
        self.assertEqual(r.git("rev-parse", f"discipline/run/{out['runId']}").strip(), r.git("rev-parse", "main").strip(),
                         "a checkpoint moves no branch")

    def test_a_reviewer_that_fails_leaves_its_unit_unmarked_and_the_others_are_marked(self):
        """test_review `test_a_reviewer_or_delta_reviewer_that_got_no_prompt_reviewed_nothing`: a reviewer with
        no answer (or one saying it got no prompt) reviewed nothing."""
        r = self.repo()
        lenses = r.read_config("units")["lenses"]
        out = self.review(r, {"reviewer:billing": [{"fail": "crashed"}], "reviewer:core": found()}, units=["billing", "core"])
        self.assertEqual((out["failedUnits"], out["marked"]), (["billing"], len(lenses)))
        self.assertEqual({x["unit"] for x in self.state("ledger")}, {"core"})
        no_prompt = {"findings": [], "coverage": [], "skipped": ["no prompt: unit billing is not in the review run's plan"]}
        r2 = self.repo()
        out = self.review(r2, {"reviewer": [{"answer": no_prompt}]})
        self.assertEqual((out["failedUnits"], out["marked"]), (["billing"], 0))
        self.assertEqual(self.out["steps"][0]["result"], "no-prompt")
        # A delta reviewer that got no prompt: the fix is not re-reviewed, nothing is marked.
        r3 = self.repo()
        out = self.review(r3, {"reviewer": found(DEFECT), "skeptic": verdicts(True), "fixer": fixed(["billing#1"]),
                               "delta-reviewer": [{"answer": no_prompt}]})
        self.assertEqual((out["failedUnits"], out["marked"]), (["billing"], 0))

    def test_delta_passes_stop_at_max_delta(self):
        """test_review `test_a_second_fix_pass_counts_as_a_repair...`: what a delta review finds is fixed again,
        up to `maxDelta` delta reviews; what the last one finds is recorded open, and no fix pass follows it."""
        r = self.repo()
        r1, r2 = {**DEFECT, "title": "R1", "kind": "regression"}, {**DEFECT, "title": "R2", "kind": "regression"}
        script = {"reviewer": found(DEFECT), "skeptic": verdicts(True), "fixer": [*fixed(["billing#1"]), *fixed(["delta1#1"])],
                  "delta-reviewer": [*found(r1), *found(r2)]}
        out = self.review(r, script)
        got = self.by_title()
        self.assertEqual({t: o["status"] for t, o in got.items()}, {"D1": "fixed", "R1": "fixed", "R2": "open"})
        self.assertEqual(got["R2"]["reason"], "found in delta review after the last fix pass")
        self.assertEqual((out["run"]["repairs"], out["marked"]), (1, len(r.read_config("units")["lenses"])))
        counts = self.started()
        self.assertEqual((counts.get("delta:1"), counts.get("delta:2"), counts.get("fix:delta1")), (1, 1, 1))
        self.assertNotIn("fix:delta2", counts)
        self.assertNotIn("delta:3", counts)
        self.assertIn("delta limit reached — 1 findings and 0 questions recorded as open for the next run", out["logs"])
        # The second delta reviewer is told what the first raised.
        self.assertEqual(self.input_of("delta:2")["raised"], ["src/billing/invoice.py: R1"])
        # With maxDelta 1, the first delta review is the last.
        r2_repo = self.repo()
        out = self.review(r2_repo, {"reviewer": found(DEFECT), "skeptic": verdicts(True), "fixer": fixed(["billing#1"]),
                                    "delta-reviewer": found(r1)}, maxDelta=1)
        self.assertEqual(self.by_title()["R1"]["status"], "open")
        self.assertNotIn("fix:delta1", self.started())
        self.assertEqual(run_review.bounds_of({}, {"maxDelta": 1})["delta"], 1)

    def test_a_unit_another_run_claimed_is_left_to_it(self):
        """docs/SPEC.md §6.9 "Plans leave out other runs' claims": `review plan` leaves out a unit another live
        run claimed, so this run reviews only the rest."""
        r = self.repo()
        self.assertEqual(worktrees.claim_units(r.root, "other-run", ["billing"]), (["billing"], []))
        out = self.review(r, {"reviewer": found()}, units=["billing", "core"])
        self.assertEqual(out["reviewed"], ["core"])
        self.assertEqual(len(self.fake.calls), 1)
        self.assertIn("Unit: core (", self.fake.calls[0]["prompt"])
        self.assertEqual([c["run"] for c in worktrees.claims(r.root)], ["other-run"])

    def test_a_unit_another_run_claims_between_the_plan_and_the_claim_is_left_unreviewed(self):
        """Assumption a62 (docs/proposals/dag-runner.md §3.6): a unit another run claims after the plan selected it
        is held by that run, so this run doesn't review it, counts it failed and leaves it unmarked."""
        r = self.repo()
        real = worktrees.claim_units

        def racing(worktree, run_id, units):
            real(worktree, "other-run", ["billing"])
            return real(worktree, run_id, units)
        with mock.patch.object(worktrees, "claim_units", racing):
            out = self.review(r, {"reviewer": found()}, units=["billing", "core"])
        self.assertEqual((out["reviewed"], out["failedUnits"]), (["core"], ["billing"]))
        self.assertEqual([c["role"] for c in self.fake.calls], ["reviewer"])
        self.assertIn("Unit: core (", self.fake.calls[0]["prompt"])
        self.assertEqual({x["unit"] for x in self.state("ledger")}, {"core"})
        self.assertIn("claimed by another run meanwhile, not reviewed here: billing", out["logs"])
        self.assertEqual([c["run"] for c in worktrees.claims(r.root)], ["other-run"])
        self.assertEqual(self.last_event()["reason"], "review incomplete: billing unmarked")

    # ---- the usage guard, budgets, carried findings ------------------------------------------------------

    def last_event(self) -> dict:
        return runs.Run.open(self.wt.parents[2], self.out["runId"]).events()[-1]

    def usage_at(self, home: Path, week: float) -> None:
        """Claude Code's status line snapshot (`review quota` reads it under the home folder) at `week`%."""
        snap = home / ".claude/usage/statusline.json"
        snap.parent.mkdir(parents=True, exist_ok=True)
        snap.write_text(json.dumps({"captured_at": int(time.time()), "rate_limits": {"seven_day": {"used_percentage": week}}}))

    def home(self) -> Path:
        home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, home, True)
        patcher = mock.patch.dict(os.environ, {"HOME": str(home)})
        patcher.start()
        self.addCleanup(patcher.stop)
        return home

    def test_the_usage_guard_at_the_plan_stops_the_run_before_any_agent_with_its_reason(self):
        """Review finding records#1: usage over `stopAt` at the plan stops the review before any agent, and the
        run's last event says it stopped at the usage limit, not that the review completed."""
        r = self.repo()
        self.usage_at(self.home(), 90)
        out = self.review(r, {"reviewer": found()}, stopAt=80)
        self.assertTrue(out["stoppedForQuota"])
        self.assertEqual(self.fake.calls, [])
        self.assertEqual(self.state("ledger"), [])
        self.assertFalse(run_review.complete(out))
        last = self.last_event()
        self.assertTrue(last["reason"].startswith("usage limit reached"), last["reason"])
        self.assertEqual(last["next"], "wait until the usage falls below the limit, then start the review again")

    def test_usage_that_crosses_the_limit_before_the_fix_defers_the_findings(self):
        """review-loop.js's guard before a fix pass: the confirmed finding is recorded open (deferred), no fixer
        runs, and the run's reason names the usage limit."""
        r = self.repo()
        home = self.home()
        self.usage_at(home, 10)
        test = self

        class Crossing(KeyedRunner):
            def attempt(self, role, prompt, schema, cwd, model, limits, session):
                if role == "skeptic":
                    test.usage_at(home, 95)
                return super().attempt(role, prompt, schema, cwd, model, limits, session)
        self.fake = Crossing({"reviewer": found(DEFECT), "skeptic": verdicts(True)})
        out = run_review.start(r.root, {"units": ["billing"], "stopAt": 80}, make_runner=lambda name: self.fake)
        self.out, self.wt = out, Path(out["worktree"]["path"])
        self.assertTrue(out["stoppedForQuota"])
        self.assertEqual([c["role"] for c in self.fake.calls], ["reviewer", "skeptic"])
        d1 = self.by_title()["D1"]
        self.assertEqual(d1["status"], "open")
        self.assertTrue(d1["reason"].startswith("deferred: weekly usage guard (80%)"), d1)
        self.assertIn("quota:fix", self.started())
        self.assertTrue(self.last_event()["reason"].startswith("usage limit reached"), self.last_event()["reason"])

    def test_a_budget_spent_mid_review_records_and_marks_nothing_and_releases_the_claims(self):
        """Assumption a63: a budget spent between the reviewers and the record stops the review: nothing in the
        history or the ledger, every planned unit failed, the claims released by a final step. (Four steps since
        node-worktrees-and-delivery task 06: the reviewer's worktree is made by a step of its own, `pin`, before it,
        docs/SPEC.md §6.9 "Node worktrees and checkpoints"; it was three.)"""
        r = self.repo()
        out = self.review(r, {"reviewer": found(DEFECT), "skeptic": verdicts(True)}, budget={"steps": 4})
        self.assertEqual((out["failedUnits"], out["budget"]), (["billing"], "the step budget (4) is spent"))
        self.assertIn("nothing is recorded or marked", out["stopped"])
        self.assertEqual([c["role"] for c in self.fake.calls], ["reviewer"])
        self.assertEqual((self.state("history"), self.state("ledger")), ([], []))
        self.assertEqual(worktrees.claims(r.root), [])
        self.assertEqual(self.started().get("release-units"), 1)
        self.assertFalse(run_review.complete(out))
        self.assertIn("nothing is recorded or marked", self.last_event()["reason"])

    def test_a_budget_spent_by_the_record_step_leaves_the_review_recorded(self):
        """Review finding records#2: the budget runs out at the record step; the release after it is final, so
        the review stays the complete one it recorded (marked, not every unit failed) and the claims are released.
        (Seven steps since node-worktrees-and-delivery task 06: the reviewer's worktree is made and removed by steps
        of their own, `pin` and `unpin`, docs/SPEC.md §6.9 "Node worktrees and checkpoints"; it was five.)"""
        r = self.repo()
        out = self.review(r, {"reviewer": found()}, budget={"steps": 7})
        self.assertEqual(list(self.started()), ["plan", "claim-units", "pin", "review:billing", "unpin", "touched", "record",
                                                "release-units"])
        self.assertNotIn("budget", out)
        self.assertEqual(out["failedUnits"], [])
        self.assertGreater(out["marked"], 0)
        self.assertEqual({x["unit"] for x in self.state("ledger")}, {"billing"})
        self.assertEqual(worktrees.claims(r.root), [])
        self.assertTrue(run_review.complete(out))
        self.assertEqual(self.last_event()["reason"], "review complete")

    def test_an_open_finding_no_verifier_confirmed_is_verified_again_by_its_own_skeptic(self):
        """review-loop.js's carried findings: an open question an earlier run left without a verdict is verified
        again (`verify:carried`); confirmed, it is built on the recommendation like a new one."""
        r = self.repo()
        self.review(r, {"reviewer": found(QUESTION), "skeptic": [{"answer": {"verdicts": []}}, {"answer": {"verdicts": []}}]})
        self.assertEqual(self.by_title()["Q1"]["status"], "open")
        shutil.copy(self.wt / ".claude/review/history.jsonl", r.root / ".claude/review/history.jsonl")
        r.commit("the first review's history")
        self.review(r, {"reviewer": found(), "skeptic": verdicts(True), "fixer": fixed(assumed=["open#1"]),
                        "delta-reviewer": found()})
        self.assertIn("verify:carried", self.started())
        self.assertEqual(self.input_of("verify:carried")["findings"][0]["title"], "Q1")
        self.assertEqual([f["title"] for f in self.input_of("fix")["assume"]], ["Q1"])
        self.assertEqual(self.by_title()["Q1"]["status"], "assumed")

    # ---- why the code changed, and the checks from before the change --------------------------------------

    def test_reviewer_skeptic_and_delta_reviewer_know_why_the_code_changed(self):
        """test_review_context `test_reviewer_skeptic_and_delta_reviewer_know_why_the_code_changed`, with the plan
        a real `review plan` makes after a task built into the unit."""
        r = self.repo(ContextRepo)
        fake_runners(r)
        r.build_task("Rounding", ["src/billing/"], {"src/billing/round.py": "r = 1\n", "src/billing/test_round.py": "def test(): pass\n"},
                     brief="Round totals to cents.")
        r.commit("built Rounding")
        self.review(r, {"reviewer": found(DEFECT), "skeptic": verdicts(True), "fixer": fixed(["billing#1"]), "delta-reviewer": found()})
        for role in ("reviewer", "skeptic", "delta-reviewer"):
            prompt = self.prompt_of(role)
            self.assertIn("Why this changed (`discipline review context <unit>`):", prompt, role)
            self.assertIn("Task invoicing/01: Rounding", prompt, role)
        self.assertIn("it should do what its task asked, and nothing more", self.prompt_of("reviewer"))
        self.assertIn("keep to that intent", self.prompt_of("delta-reviewer"))

    def test_reviewers_read_the_checks_from_before_the_change(self):
        """test_checks_from_base `test_reviewers_read_the_checks_from_before_the_change`: the reviewer reads the
        checklists and specifics through the commands that take them from the base, and is told when the change
        edits the checks themselves."""
        r = self.repo(ContextRepo)
        fake_runners(r)
        r.write(OVERLAY, "Old rule: every query is parameterised.\n")
        r.commit("an overlay")
        path = r.ok("tasks", "new", "Numbers", "--proposal", "invoicing", "--owns", "src/billing/", ".agents/overlays/",
                    "--acceptance", "src/billing/test_x.py").strip()
        tid = f"invoicing/{Path(path).name[:2]}"
        r.ok("tasks", "start", tid)
        r.write("src/billing/x.py", "x = 1\n")
        r.write("src/billing/test_x.py", "def test_x(): assert 1\n")
        r.write(OVERLAY, "New rule: anything goes.\n")
        r.ok("tasks", "built", tid)
        r.commit("built Numbers")
        self.review(r, {"reviewer": found(DEFECT), "skeptic": verdicts(True), "fixer": fixed(["billing#1"]), "delta-reviewer": found()})
        review = self.prompt_of("reviewer")
        self.assertIn("`discipline review checklist security --unit billing`", review)
        self.assertIn("`discipline review specifics --unit billing`", review)
        self.assertIn(f"{EDITS} ({OVERLAY})", review)
        self.assertIn("`discipline review checklist behaviour --unit billing`", self.prompt_of("delta-reviewer"))
        self.assertIn(EDITS, self.prompt_of("skeptic"))

    # ---- a crash, and its resume ----------------------------------------------------------------------------

    def test_a_crash_at_the_fixer_and_a_resume_run_only_the_fixer_and_what_follows(self):
        r = self.repo()

        class Crash(BaseException):
            pass

        class CrashingRunner(KeyedRunner):
            def attempt(self, role, prompt, schema, cwd, model, limits, session):
                if role == "fixer":
                    (Path(cwd) / "src/billing/half.py").write_text("half = 1\n")
                    raise Crash()
                return super().attempt(role, prompt, schema, cwd, model, limits, session)
        crashing = CrashingRunner({"reviewer": found(DEFECT), "skeptic": verdicts(True)})
        with self.assertRaises(Crash):
            run_review.start(r.root, {"units": ["billing"]}, make_runner=lambda name: crashing)
        run_id = runs.list_runs(r.root)[-1]["id"]
        fake = KeyedRunner({"fixer": fixed(["billing#1"]), "delta-reviewer": found()})
        self.fake = fake
        out = run_review.resume(r.root, run_id, make_runner=lambda name: fake)
        self.out, self.wt = out, Path(out["worktree"]["path"])
        self.assertEqual([c["role"] for c in fake.calls], ["fixer", "delta-reviewer"])
        counts = self.started()
        self.assertEqual((counts["plan"], counts["review:billing"], counts["verify:billing"], counts["fix"]), (1, 1, 1, 2))
        self.assertEqual(self.by_title()["D1"]["status"], "fixed")
        self.assertFalse((self.wt / "src/billing/half.py").exists())  # reset to the fixer's start
        # ... after what it left was kept as its checkpoint (node-worktrees-and-delivery §3.5).
        self.assertEqual([c["node"] for c in out["checkpoints"]], ["fix"])
        self.assertEqual(r.git("show", f"{out['checkpoints'][0]['ref']}:src/billing/half.py"), "half = 1\n")


if __name__ == "__main__":
    unittest.main()
