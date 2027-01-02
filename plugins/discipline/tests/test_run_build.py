"""The DAG runner's executor and build pipeline (`run.py`, `run_build.py`; docs/SPEC.md §6.9 "The executor",
"The build pipeline"): the build-loop scenarios of tests/test_build_loop.py run through the executor with the
fake runner against real temporary repositories (`test_team.Repo`), each asserting the workflow's outcome:
the tasks' statuses, the commits and their trailers, the runs log and the stop reason. Also: the agents'
prompts are `discipline prompt`'s (by hash), the step lines carry seconds and the runner's usage, a crash
and resume mid-batch runs only the unfinished node again, and the person's checkout is untouched.

The review stage is the review pipeline (`run_review.py`, its own scenarios in tests/test_run_review.py): the
scenarios about the review run it with scripted reviewers; the others run with the review off (`review:
False`, the workflow's `review: false`), or change no reviewed unit."""
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_tasks import TaskRepo  # noqa: E402
from test_team import DISCIPLINE, clean_env  # noqa: E402
from test_forge import FakeForge, heads, with_remote  # noqa: E402
from discipline import frontmatter, pipelines, run as runmod, runners, runs, run_build, worktrees  # noqa: E402
from discipline.prompt import prompt_hash  # noqa: E402

BUILT = {"finished": True, "assumptions": [], "summary": "built it, with tests", "problems": []}
CLEAN = {"answer": {"findings": [], "coverage": [], "skipped": []}}
DEFECT = {"lens": "behaviour", "severity": "medium", "file": "src/billing/numbers.py", "title": "D1", "type": "defect",
          "kind": "off-by-one", "scenario": "s", "fix": "f"}
USAGE = {"input": 1200, "output": 340, "cache": 50, "costUsd": 0.042, "model": "fake-model"}


def code(task: str, name: str = "numbers") -> dict:
    """A builder's edit: a code file and its test, inside the task's paths (src/<area>/, tests/<area>/)."""
    area = {"invoicing/01": "billing", "invoicing/02": "pages"}[task]
    return {f"src/{area}/{name}.py": f"{name} = 1\n", f"tests/{area}/test_{name}.py": "def test(): pass\n"}


def builds(task: str, answer: dict | None = None, **files) -> list:
    """The fake builder's steps for one task: its edit, then its answer."""
    return [{"edit": files or code(task)}, {"answer": answer or BUILT, "usage": USAGE}]


class Crash(BaseException):
    """A crash of the runner's process mid-node (not an exception any step catches)."""


class CrashingRunner(runners.FakeRunner):
    """The fake runner, crashing at its `crash_at`-th attempt (before it does anything)."""

    def __init__(self, script, crash_at: int):
        super().__init__(script)
        self.crash_at = crash_at

    def attempt(self, role, prompt, schema, cwd, model, limits, session):
        if len(self.calls) + 1 == self.crash_at:
            self.calls.append({"role": role, "prompt": prompt, "cwd": str(cwd), "crashed": True})
            raise Crash()
        return super().attempt(role, prompt, schema, cwd, model, limits, session)


class ByTaskRunner(runners.FakeRunner):
    """The fake runner for parallel builders: each task's builder plays its own script (`builder:<task>`, the
    task its prompt names), so which thread asks first doesn't decide which edit a task gets."""

    def __init__(self, script):
        super().__init__(script)
        self.lock = threading.Lock()

    def attempt(self, role, prompt, schema, cwd, model, limits, session):
        tid = re.search(r"You are building task (\S+) ", prompt).group(1)
        with self.lock:
            return super().attempt(f"{role}:{tid}", prompt, schema, cwd, model, limits, session)


class RunRepo(TaskRepo):
    """Two tasks of the accepted proposal invoicing: 01 owns src/billing/ and tests/billing/ (unit billing),
    02 owns src/pages/ and tests/pages/ (unit core). Every role runs on the fake runner."""

    def __init__(self, by: str = "agent", push: str = "user", **project) -> None:
        super().__init__()
        self.ok("tasks", "new", "Numbers", "--proposal", "invoicing", "--owns", "src/billing/", "tests/billing/")
        self.ok("tasks", "new", "Pages", "--proposal", "invoicing", "--owns", "src/pages/", "tests/pages/")
        settings = self.read_config("project")
        settings.update({"commits": {"by": by, "push": push, "granularity": "task"},
                         "runners": {"default": {"runner": "fake"}}, **project})
        self.write_config("project", settings)
        # init wrote the pipeline files from the settings it saw (proposal dag-runner §3.7); write them again
        # from these settings, as the pipelines' init would on a new repository, so the settings a test
        # passes (build.concurrency) are the ones the pipeline runs with.
        shutil.rmtree(self.root / ".discipline" / "pipelines", ignore_errors=True)
        pipelines.init(self.root, show=lambda line: None)
        working = self.root / ".agents" / "WORKING.md"
        if working.is_file():  # `discipline check` compares the policy in words with the settings
            working.write_text(working.read_text())
        self.commit("tasks and settings")

    def status(self, tid: str) -> str:
        return self.meta(next(str(p.relative_to(self.root)) for p in (self.root / "docs/tasks").glob(f"{tid}-*.md")))["status"]

    def log(self, *args: str) -> list[str]:
        return self.git("log", "--format=%s", *args).splitlines()


class RunBuildTest(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.dict(os.environ, {runners.FAKE_ENV: "1"})
        patcher.start()
        self.addCleanup(patcher.stop)

    def repo(self, **kw) -> RunRepo:
        r = RunRepo(**kw)
        self.addCleanup(r.close)
        return r

    def run_build(self, repo: RunRepo, script: dict, runner: runners.FakeRunner | None = None, **options) -> dict:
        fake = runner or runners.FakeRunner(script)
        self.fake = fake
        out = run_build.start(repo.root, options, make_runner=lambda name: fake)
        self.out = out
        return out

    def events(self, root: Path, run_id: str) -> list[dict]:
        return runs.Run.open(root, run_id).events()

    def started(self, root: Path, run_id: str) -> dict[str, int]:
        """How often each node started."""
        counts: dict[str, int] = {}
        for e in self.events(root, run_id):
            if e["event"] == "started":
                counts[e["node"]] = counts.get(e["node"], 0) + 1
        return counts

    def runs_log(self, root: Path) -> list[dict]:
        path = root / ".claude/review/runs.jsonl"
        return [json.loads(x) for x in path.read_text().splitlines()] if path.is_file() else []

    # ---- the happy path --------------------------------------------------------------------------------

    def test_a_task_is_built_verified_listed_committed_delivered_and_recorded(self):
        """test_build_loop `test_a_task_is_built_verified_listed_reviewed_and_committed`, with the review off
        until dag-runner/08: built in the run's worktree, its assumption listed, one commit with its trailers on
        the run branch, delivered to main by fast-forward, and the run recorded."""
        r = self.repo()
        a = {"question": "Gaps in numbers?", "options": ["Allow", "No gaps"], "where": "src/billing/numbers.py",
             "context": "spec silent"}
        script = {"builder": [*builds("invoicing/01", {**BUILT, "assumptions": [a]}), *builds("invoicing/02")]}
        out = self.run_build(r, script, review=False)
        self.assertEqual((out["built"], out["committed"], out["assumptions"], out["stopped"]),
                         (["invoicing/01", "invoicing/02"], ["invoicing/01", "invoicing/02"], 1, "nothing left to build"))
        self.assertEqual(out["next"], "nothing: every task that can be built is built")
        # Delivered: main has the commits, each with its trailers, and the run's record after them.
        self.assertEqual(r.log("-4"), [f"Record run {out['runId']}", "Pages", "Numbers", "tasks and settings"])
        trailers = r.git("log", "-3", "--format=%(trailers:key=Task,valueonly)%(trailers:key=Verified,valueonly)").split("\n")
        self.assertIn("invoicing/01", trailers)
        self.assertTrue((r.root / "src/billing/numbers.py").is_file())
        self.assertEqual(r.status("invoicing/01"), "built")
        self.assertIn("Gaps in numbers?", (r.root / "docs/assumptions/invoicing.md").read_text())
        self.assertEqual([d["state"] for d in out["delivered"]], ["delivered"] * 3)
        # The run's worktree and branch are gone once delivered; its claims too.
        self.assertTrue(out["worktree"]["removed"], out["worktree"])
        self.assertEqual(r.git("branch", "--list", "discipline/run/*").strip(), "")
        self.assertEqual(worktrees.claims(r.root), [])
        last = self.events(r.root, out["runId"])[-1]
        self.assertEqual((last["event"], last["reason"], last["done"]), ("run-stopped", "nothing left to build", True))
        # The builders worked in the run's worktree, never in the person's checkout.
        wt = str(r.root / ".discipline" / "worktrees" / out["runId"])
        self.assertTrue(all(c["cwd"] == wt for c in self.fake.calls), self.fake.calls)

    def test_the_target_branch_s_work_file_doesn_t_hold_back_the_run_s_tasks(self):
        """Regression (found by the first live run, 2026-12-31): the run's worktree is on its own branch, so the
        target branch's work file counted as another branch in flight, and its `owns` held back every task under
        it ("its paths overlap those of main"). A run's work is its target branch's work (dag-runner §3.6):
        the target's work file claims nothing against it; another branch's still does."""
        r = self.repo()
        work = r.root / ".agents" / "work"
        work.mkdir(parents=True, exist_ok=True)
        (work / "main.md").write_text("---\nbranch: main\nowns: [src/billing/, tests/billing/]\n---\n\n# Work on `main`\n")
        r.commit("main's work file owns src/billing/")
        out = self.run_build(r, {"builder": builds("invoicing/01")}, review=False, maxTasks=1)
        self.assertEqual(out["built"], ["invoicing/01"], out)

        r.git("branch", "other")
        r.git("checkout", "-q", "other")
        (work / "other.md").write_text("---\nbranch: other\nowns: [src/pages/, tests/pages/]\n---\n\n# Work on `other`\n")
        r.commit("other's work file owns src/pages/")
        r.git("checkout", "-q", "main")
        out = self.run_build(r, {"builder": []}, review=False)
        self.assertEqual(out["waiting"], [{"id": "invoicing/02", "title": "Pages",
                                           "reason": "its paths overlap those of other"}], out)

    def test_the_runs_log_has_the_run_and_a_step_per_agent_with_seconds_and_the_runner_s_usage(self):
        """docs/proposals/dag-runner.md §3.9: a `kind: step` line per agent node in phase 1's format, now with
        seconds, tokens, cost and billing; the `kind: run` line with the pipeline's hash, the runner mapping and
        the totals."""
        r = self.repo()
        out = self.run_build(r, {"builder": [*builds("invoicing/01"), *builds("invoicing/02")]}, review=False)
        lines = self.runs_log(r.root)
        run = next(x for x in lines if x.get("dagRun") == out["runId"])
        steps = [x for x in lines if x.get("kind") == "step" and x["run"] == run["run"]]
        self.assertEqual([s["label"] for s in steps], ["build:invoicing/01", "build:invoicing/02"])
        for s in steps:
            self.assertEqual((s["role"], s["tokens"], s["cost"], s["model"], s["result"]),
                             ("builder", 1540, 0.042, "fake-model", "finished"))
            self.assertIsInstance(s["seconds"], float)
            self.assertGreaterEqual(s["seconds"], 0)
            self.assertRegex(s["promptHash"], "^[0-9a-f]{64}$")
        self.assertEqual(steps[0]["inputs"], {"task": "invoicing/01"})
        info = runs.Run.open(r.root, out["runId"]).info()
        self.assertEqual(run["pipeline"], info["settings"]["pipelineHash"])
        self.assertRegex(run["pipeline"], "^[0-9a-f]{64}$")
        self.assertEqual(run["runners"]["builder"], {"runner": "fake", "model": None})
        self.assertEqual((run["totals"]["agents"], run["totals"]["tokens"], run["totals"]["cost"]), (2, 3080, 0.084))
        self.assertEqual((run["agents"], run["tasks"], run["flakes"]), (2, ["invoicing/01", "invoicing/02"], []))
        # `discipline retro` reads them unchanged.
        retro = subprocess.run([DISCIPLINE, "retro", "--json"], cwd=r.root, capture_output=True, text=True, env=clean_env())
        self.assertEqual(retro.returncode, 0, retro.stderr)

    def test_the_agents_prompts_are_discipline_prompt_s_by_hash(self):
        """Every agent node's prompt is the text `discipline prompt <role>` prints in the run's worktree: the
        runner gets it, the run keeps it under prompts/<hash>.txt, the step line names its hash. A crash
        right as the builder starts leaves the worktree as the prompt saw it, so the command gives it again."""
        r = self.repo()
        crashing = CrashingRunner({"builder": builds("invoicing/01")}, crash_at=1)
        with self.assertRaises(Crash):
            self.run_build(r, {}, runner=crashing, review=False)
        run_id = runs.list_runs(r.root)[-1]["id"]
        wt = r.root / ".discipline" / "worktrees" / run_id
        given = crashing.calls[0]["prompt"]
        shown = subprocess.run([DISCIPLINE, "prompt", "builder", "invoicing/01", "--json"], cwd=wt, capture_output=True,
                               text=True, env=clean_env())
        self.assertEqual(shown.returncode, 0, shown.stderr)
        self.assertEqual(json.loads(shown.stdout)["hash"], prompt_hash(given))
        self.assertEqual(runs.Run.open(r.root, run_id).prompt(prompt_hash(given)), given)

    # ---- the review stage -------------------------------------------------------------------------------

    def test_a_batch_s_units_are_reviewed_then_committed_with_reviewed_and_delivered(self):
        """test_build_loop `test_the_review_covers_the_units_the_task_changed_and_the_commit_needs_them_reviewed`:
        the review pipeline over the batch's units (its plan, reviewer, skeptic, fixer, delta reviewer and record,
        grown from the batch's `review` node), then `build commit --reviewed` and the delivery: main has the
        commit with the review's records in it, the units' pairs current."""
        r = self.repo()
        script = {"builder": builds("invoicing/01"), "reviewer": [{"answer": {"findings": [DEFECT], "coverage": [], "skipped": []}}],
                  "skeptic": [{"answer": {"verdicts": [{"index": 0, "real": True, "reason": "yes"}]}}],
                  "fixer": [{"edit": {"src/billing/numbers.py": "numbers = 2\n"}},
                            {"answer": {"fixed": ["billing#1"], "rejected": [], "gatePassing": True, "gateFailures": []}}],
                  "delta-reviewer": [CLEAN]}
        out = self.run_build(r, script, maxTasks=1)
        self.assertEqual((out["committed"], out["stopped"], out["failures"]), (["invoicing/01"], "task limit reached (1)", []))
        self.assertEqual([c["role"] for c in self.fake.calls], ["builder", "reviewer", "skeptic", "fixer", "delta-reviewer"])
        self.assertEqual(out["reviews"][0]["units"], ["billing"])
        self.assertEqual((out["reviews"][0]["failedUnits"], out["reviews"][0]["counts"]["fixed"]), ([], 1))
        # Delivered: the fixer's change, the history and the ledger are in the commit on main.
        self.assertEqual(r.log("-3")[1:], ["Numbers", "tasks and settings"])
        self.assertEqual((r.root / "src/billing/numbers.py").read_text(), "numbers = 2\n")
        history = [json.loads(x) for x in (r.root / ".claude/review/history.jsonl").read_text().splitlines()]
        self.assertEqual([(h["title"], h["status"]) for h in history], [("D1", "fixed")])
        ledger = [json.loads(x) for x in (r.root / ".claude/review/ledger.jsonl").read_text().splitlines()]
        self.assertEqual({x["unit"] for x in ledger}, {"billing"})
        self.assertIn("review", r.git("log", "-1", "--skip=1", "--format=%(trailers:key=Verified,valueonly)"))
        counts = self.started(r.root, out["runId"])
        for label in ("review:1", "plan", "claim-units", "review:billing", "verify:billing", "touched", "fix", "delta:1", "record",
                      "release-units", "commit:1"):
            self.assertEqual(counts.get(label), 1, label)
        # The runs log: the review's run with its four agents, and the build's with its one (the build loop's
        # `agents` leave out the review loop it calls).
        lines = self.runs_log(r.root)
        review_run = next(x for x in lines if x.get("loop") == "review")
        build_run = next(x for x in lines if x.get("dagRun") == out["runId"])
        self.assertEqual((review_run["agents"], review_run["units"], build_run["agents"]), (4, ["billing"], 1))
        self.assertEqual(sorted(x["label"] for x in lines if x.get("kind") == "step" and x["run"] == review_run["run"]),
                         ["delta:1", "fix", "review:billing", "verify:billing"])
        self.assertEqual([x["label"] for x in lines if x.get("kind") == "step" and x["run"] == build_run["run"]], ["build:invoicing/01"])
        self.assertEqual(worktrees.claims(r.root), [])

    def test_an_incomplete_review_means_no_commit_and_the_run_stops(self):
        """test_build_loop `test_an_incomplete_review_means_no_commit` and
        `test_an_incomplete_review_of_a_batch_stops_the_loop_so_no_later_commit_takes_it_in`: a reviewer that fails
        leaves its unit unmarked; the batch is not committed, and the run stops before building anything else."""
        r = self.repo()
        head = r.git("rev-parse", "HEAD")
        out = self.run_build(r, {"builder": builds("invoicing/01"), "reviewer": [{"fail": "crashed"}]})
        self.assertEqual(out["stopped"], "the review of invoicing/01 did not complete; nothing committed")
        self.assertEqual((out["built"], out["committed"], out["uncommitted"]), (["invoicing/01"], [], ["invoicing/01"]))
        self.assertEqual(out["reviews"][0]["failedUnits"], ["billing"])
        self.assertIn("the review did not complete; the built tasks stay review-pending and are not committed", out["logs"])
        self.assertIn("/discipline:review-loop", out["next"])
        self.assertEqual(r.git("rev-parse", "HEAD"), head)  # nothing delivered
        counts = self.started(r.root, out["runId"])
        self.assertNotIn("commit:1", counts)
        self.assertNotIn("plan:2", counts)
        wt = Path(out["worktree"]["path"])
        self.assertFalse(out["worktree"]["removed"])  # kept: the work waits in it, with the reason
        self.assertEqual(frontmatter.read((wt / "docs/tasks/invoicing/01-numbers.md").read_text())["status"], "built")

    def test_a_read_only_agent_that_edits_during_the_review_stops_the_run_uncommitted(self):
        """docs/SPEC.md §6.1: `review touched` finds the reviewer's write; nothing is fixed or marked, so the
        review is incomplete and nothing is committed."""
        r = self.repo()
        script = {"builder": builds("invoicing/01"),
                  "reviewer": [{"edit": {"src/billing/numbers.py": "numbers = 3  # the reviewer's\n"}}, CLEAN]}
        out = self.run_build(r, script)
        self.assertEqual(out["stopped"], "the review of invoicing/01 did not complete; nothing committed")
        self.assertEqual((out["reviews"][0]["readOnlyHeld"], out["committed"]), (False, []))
        self.assertTrue(any("files changed during the read-only phases: src/billing/numbers.py" in line for line in out["logs"]), out["logs"])
        self.assertNotIn("fixer", [c["role"] for c in self.fake.calls])

    def test_a_task_that_changed_no_reviewed_unit_starts_no_review_and_is_committed(self):
        r = self.repo()
        out = self.run_build(r, {"builder": [{"edit": {"tests/billing/test_more.py": "def test(): pass\n"}},
                                             {"answer": BUILT}]}, maxTasks=1)
        self.assertEqual((out["committed"], out["stopped"]), (["invoicing/01"], "task limit reached (1)"))
        self.assertIn("review", r.git("log", "-2", "--format=%(trailers:key=Verified,valueonly)"))
        self.assertNotIn("review:1", self.started(r.root, out["runId"]))
        self.assertEqual(out["next"], "start another run for the rest")

    # ---- verification, repair and widening -------------------------------------------------------------

    def test_a_failed_verification_gets_one_repair(self):
        """Code without a test fails `tasks built --strict`; the one repairer adds the test, and the task is
        verified again (`build integrate` and `tasks built`) and committed."""
        r = self.repo()
        script = {"builder": [{"edit": {"src/billing/numbers.py": "n = 1\n"}}, {"answer": BUILT}],
                  "repairer": [{"edit": {"tests/billing/test_numbers.py": "def test(): pass\n"}}, {"answer": BUILT}]}
        out = self.run_build(r, script, review=False, maxTasks=1)
        self.assertEqual((out["committed"], out["run"]["repairs"], out["failures"]), (["invoicing/01"], 1, []))
        counts = self.started(r.root, out["runId"])
        for label in ("built:invoicing/01", "resume:invoicing/01", "repair:invoicing/01", "built-again:invoicing/01"):
            self.assertEqual(counts.get(label), 1, label)
        # The repairer's prompt has the failed check's output (`discipline prompt repairer --input`).
        self.assertIn("code changed without a test", self.fake.calls[1]["prompt"].lower())
        self.assertEqual(r.log("-2")[1], "Numbers")

    def test_a_task_that_fails_twice_stays_building_and_the_run_stops(self):
        r = self.repo()
        script = {"builder": [{"edit": {"src/billing/numbers.py": "n = 1\n"}}, {"answer": BUILT}],
                  "repairer": [{"answer": BUILT}]}
        head = r.git("rev-parse", "HEAD")
        out = self.run_build(r, script, review=False)
        self.assertEqual(out["stopped"], "invoicing/01 failed verification and stays building")
        self.assertEqual((out["built"], out["committed"]), ([], []))
        self.assertIn("verification failed", out["failures"][0]["why"])
        self.assertEqual(r.git("rev-parse", "HEAD"), head)
        wt = Path(out["worktree"]["path"])
        self.assertEqual(frontmatter.read((wt / "docs/tasks/invoicing/01-numbers.md").read_text())["status"], "building")
        self.assertNotIn("repair:invoicing/01#2", self.started(r.root, out["runId"]))  # one repair, bounded

    def test_a_builder_that_did_not_finish_goes_to_the_repair_with_its_problems(self):
        r = self.repo()
        script = {"builder": [{"answer": {**BUILT, "finished": False, "problems": ["the PDF part is not done"]}}],
                  "repairer": [{"edit": code("invoicing/01")}, {"answer": BUILT}]}
        out = self.run_build(r, script, review=False, maxTasks=1)
        self.assertEqual(out["committed"], ["invoicing/01"])
        self.assertIn("the PDF part is not done", self.fake.calls[1]["prompt"])
        self.assertNotIn("built:invoicing/01", self.started(r.root, out["runId"]))  # not checked: it said it wasn't done

    def test_a_builder_reporting_needs_paths_is_widened_and_built_once_more(self):
        """docs/proposals/tasks-cover-their-files.md §3.6: `build widen` adds the paths to the task (listed as an
        assumption), and the repairer builds it again with the widened paths."""
        r = self.repo()
        needs = [{"path": "src/shared/", "why": "the numbering helper lives there"}]
        script = {"builder": [{"answer": {**BUILT, "finished": False, "needsPaths": needs}}],
                  "repairer": [{"edit": {**code("invoicing/01"), "src/shared/seq.py": "seq = 1\n"}}, {"answer": BUILT}]}
        out = self.run_build(r, script, review=False, maxTasks=1)
        self.assertEqual((out["committed"], out["widened"]), (["invoicing/01"], [{"id": "invoicing/01", "paths": ["src/shared/"]}]))
        self.assertIn("src/shared/", r.meta("docs/tasks/invoicing/01-numbers.md")["owns"])
        self.assertIn("src/shared/seq.py", r.git("show", "--name-only", "--format=", "HEAD~1"))
        self.assertIn("src/shared/", self.fake.calls[1]["prompt"])

    def test_a_second_request_for_paths_stops_the_run(self):
        r = self.repo()
        needs = [{"path": "src/shared/", "why": "helper"}]
        again = [{"path": "src/other/", "why": "and another"}]
        script = {"builder": [{"answer": {**BUILT, "finished": False, "needsPaths": needs}}],
                  "repairer": [{"answer": {**BUILT, "finished": False, "needsPaths": again}}]}
        out = self.run_build(r, script, review=False)
        self.assertIn("invoicing/01 asked to widen its paths a second time (src/other/): one widening per task", out["stopped"])
        self.assertEqual(out["committed"], [])

    def test_a_refused_widening_stops_the_run_with_the_reason(self):
        """`build widen` refuses the loop's own state (.claude/review/): the run stops, the task building."""
        r = self.repo()
        needs = [{"path": ".claude/review/units.yaml", "why": "a unit for the new folder"}]
        out = self.run_build(r, {"builder": [{"answer": {**BUILT, "finished": False, "needsPaths": needs}}]}, review=False)
        self.assertTrue(out["stopped"].startswith("invoicing/01 could not widen its paths ("), out["stopped"])
        self.assertIn("its paths could not be widened by .claude/review/units.yaml", out["failures"][0]["why"])
        self.assertNotIn("resume-widened:invoicing/01", self.started(r.root, out["runId"]))

    def test_a_rebuild_that_returns_nothing_clears_its_task_file_and_stops(self):
        r = self.repo()
        needs = [{"path": "src/shared/", "why": "helper"}]
        script = {"builder": [{"answer": {**BUILT, "finished": False, "needsPaths": needs}}], "repairer": [{"fail": "crashed"}]}
        out = self.run_build(r, script, review=False)
        self.assertEqual(out["stopped"], "invoicing/01 failed verification and stays building")
        self.assertEqual(out["failures"][0]["why"], "verification failed: the build after widening its paths failed")
        self.assertEqual(self.started(r.root, out["runId"]).get("release-widened:invoicing/01"), 1)
        self.assertFalse((Path(out["worktree"]["path"]) / ".claude/build/task.json").exists())

    def test_a_blocking_question_builds_nothing_and_lists_it(self):
        r = self.repo()
        q = {"question": "Delete sent invoices?", "options": ["Void only", "Delete"]}
        script = {"builder": [{"answer": {**BUILT, "finished": False, "blocking": q}}, *builds("invoicing/02")]}
        out = self.run_build(r, script, review=False)
        self.assertNotIn("invoicing/01", out["built"])
        self.assertIn("invoicing/01 waits on a blocking question; nothing built", out["logs"])
        self.assertIn("Delete sent invoices?", (r.root / "docs/assumptions/invoicing.md").read_text())
        self.assertNotIn("built:invoicing/01", self.started(r.root, out["runId"]))
        self.assertEqual(r.status("invoicing/01"), "ready")

    def test_a_silent_builder_is_ended_at_its_idle_limit_and_the_run_stops(self):
        """A builder ended at its idle limit: its work is kept as a checkpoint and the one repair starts from it
        (node-worktrees-and-delivery §3.5, task 06; before it the run stopped at once, "could not be built");
        with the repairer failing too, the task fails verification and the run stops."""
        r = self.repo()
        out = self.run_build(r, {"builder": [{"silent": True}]}, review=False)
        self.assertEqual(out["stopped"], "invoicing/01 failed verification and stays building")
        self.assertEqual([f["id"] for f in out["failures"]], ["invoicing/01"])
        self.assertIn("The builder stopped before finishing", out["failures"][0]["why"])
        finished = [e for e in self.events(r.root, out["runId"]) if e["event"] == "finished" and e["node"] == "build:invoicing/01"]
        self.assertEqual((finished[0]["state"], finished[0]["result"]["ending"]), ("failed", "idle"))
        step = next(x for x in self.runs_log(Path(out["worktree"]["path"])) if x.get("kind") == "step")
        self.assertEqual(step["result"], "failed")
        self.assertEqual([c["node"] for c in out["checkpoints"]], ["build:invoicing/01", "repair:invoicing/01"])

    def test_a_stalled_builder_s_work_is_checkpointed_and_the_repair_starts_from_it(self):
        """node-worktrees-and-delivery §3.5: the builder writes its code, then stalls. Its worktree's tree is kept
        as refs/discipline/checkpoints/<run>/<node> (a tree, not a commit: no branch moved), the repair's
        directory is restored to it, and the repairer, adding only the test, finishes the task."""
        r = self.repo()
        script = {"builder": [{"edit": {"src/billing/numbers.py": "numbers = 1\n"}}, {"silent": True}, *builds("invoicing/02")],
                  "repairer": [{"edit": {"tests/billing/test_numbers.py": "def test(): pass\n"}}, {"answer": BUILT}]}
        out = self.run_build(r, script, review=False)
        self.assertEqual((out["built"], out["committed"]), (["invoicing/01", "invoicing/02"],) * 2, out)
        self.assertEqual(len(out["checkpoints"]), 1, "only the stalled node's")
        cp = out["checkpoints"][0]
        self.assertEqual((cp["node"], cp["task"]), ("build:invoicing/01", "invoicing/01"))
        ref = worktrees.checkpoint_ref(out["runId"], "build:invoicing/01")
        self.assertEqual(cp["ref"], ref)
        self.assertEqual(r.git("cat-file", "-t", ref).strip(), "tree")
        self.assertEqual(r.git("show", f"{ref}:src/billing/numbers.py"), "numbers = 1\n")
        self.assertIn("the repair of invoicing/01 starts from the checkpoint of build:invoicing/01", out["logs"])
        restored = [e for e in self.events(r.root, out["runId"]) if e["event"] == "finished" and e["node"] == "restore:invoicing/01"]
        self.assertEqual(restored[0]["result"]["state"], "restored")
        repairer = next(c for c in self.fake.calls if c["role"] == "repairer")
        self.assertIn("The builder stopped before finishing", repairer["prompt"])
        self.assertEqual((r.root / "src/billing/numbers.py").read_text(), "numbers = 1\n")
        self.assertIn("Numbers", r.log("-3"))
        self.assertEqual(json.loads((runs.Run.open(r.root, out["runId"]).folder / "run.json").read_text())["checkpoints"],
                         {"build:invoicing/01": ref})

    # ---- commits, batches, delivery and push ----------------------------------------------------------

    def test_when_the_user_commits_the_run_does_not_and_keeps_its_worktree(self):
        r = self.repo(by="user")
        head = r.git("rev-parse", "HEAD")
        out = self.run_build(r, {"builder": builds("invoicing/01")}, review=False, maxTasks=1)
        self.assertEqual((out["built"], out["committed"], out["delivered"]), (["invoicing/01"], [], []))
        self.assertEqual(r.git("rev-parse", "HEAD"), head)
        self.assertFalse(out["worktree"]["removed"])
        self.assertIn("uncommitted", out["worktree"]["reason"])
        self.assertNotIn("commit:1", self.started(r.root, out["runId"]))

    def test_the_person_s_checkout_is_untouched(self):
        """The run works in its own worktree: the person's files, uncommitted ones included, their index and
        their HEAD stay as they were (the run's own folder, .discipline/, aside)."""
        r = self.repo(by="user")
        r.write("src/billing/invoice.py", "total = 1  # a person's edit\n")
        r.write("notes.md", "mine\n")
        before = (r.git("status", "--porcelain"), r.git("rev-parse", "HEAD"), r.git("diff"))
        out = self.run_build(r, {"builder": [*builds("invoicing/01"), *builds("invoicing/02")]}, review=False)
        self.assertEqual(out["built"], ["invoicing/01", "invoicing/02"])
        status = "\n".join(x for x in r.git("status", "--porcelain").splitlines() if ".discipline/" not in x)
        self.assertEqual((status + "\n" if status else "", r.git("rev-parse", "HEAD"), r.git("diff")), before)
        self.assertFalse((r.root / "src/billing/numbers.py").exists())
        self.assertEqual(r.status("invoicing/01"), "ready")

    def test_a_batch_builds_its_tasks_then_makes_one_commit(self):
        """docs/proposals/gate-speed.md §3.4: with `build.batch` 2 and an affected gate, both tasks are verified
        with `--affected` and committed together through the full gate."""
        r = self.repo(build={"concurrency": 1, "maxTasks": 8, "batch": {"tasks": 2}}, affectedGate="true")
        out = self.run_build(r, {"builder": [*builds("invoicing/01"), *builds("invoicing/02")]}, review=False)
        self.assertEqual(out["committed"], ["invoicing/01", "invoicing/02"])
        commit = r.git("log", "-1", "--skip=1", "--format=%B")
        self.assertIn("Task: invoicing/01", commit)
        self.assertIn("Task: invoicing/02", commit)
        self.assertIn("affected", commit)
        # set up, units and a proposal, tasks and settings; then one commit of the batch, and the run's record
        self.assertEqual(len(r.log("-10")), 5)
        events = self.events(r.root, out["runId"])
        built = [e for e in events if e["event"] == "added" and e["nodes"][0]["id"].startswith("built:")]
        self.assertTrue(all("--affected" in e["nodes"][0]["inputs"]["argvs"][0] for e in built))

    def test_a_failing_batch_gate_gets_one_repair_over_every_task_then_the_commit_again(self):
        r = self.repo(gate="test ! -e src/billing/bad.py", affectedGate="true",
                      build={"concurrency": 1, "maxTasks": 8, "batch": {"tasks": 2}})
        script = {"builder": [*builds("invoicing/01", **{**code("invoicing/01"), "src/billing/bad.py": "x = 1\n"}),
                              *builds("invoicing/02")],
                  "batch-repairer": [{"edit": {"src/billing/bad.py": None}}, {"answer": BUILT}]}
        out = self.run_build(r, script, review=False)
        self.assertEqual((out["committed"], out["run"]["repairs"]), (["invoicing/01", "invoicing/02"], 1))
        counts = self.started(r.root, out["runId"])
        for label in ("commit:2", "confine:2", "batch-repair:2", "unconfine:2", "commit-again:2"):
            self.assertEqual(counts.get(label), 1, label)
        self.assertFalse((r.root / "src/billing/bad.py").exists())

    def test_a_batch_gate_that_still_fails_commits_nothing_and_puts_the_tasks_back_to_building(self):
        r = self.repo(gate="test ! -e src/billing/bad.py", affectedGate="true",
                      build={"concurrency": 1, "maxTasks": 8, "batch": {"tasks": 2}})
        script = {"builder": [*builds("invoicing/01", **{**code("invoicing/01"), "src/billing/bad.py": "x = 1\n"}),
                              *builds("invoicing/02")],
                  "batch-repairer": [{"answer": BUILT}]}
        head = r.git("rev-parse", "HEAD")
        out = self.run_build(r, script, review=False)
        self.assertEqual(out["stopped"], "the full gate fails for invoicing/01, invoicing/02 after one repair: nothing "
                                         "committed, the tasks are building again")
        self.assertEqual((out["committed"], r.git("rev-parse", "HEAD")), ([], head))
        wt = Path(out["worktree"]["path"])
        self.assertEqual(frontmatter.read((wt / "docs/tasks/invoicing/02-pages.md").read_text())["status"], "building")
        self.assertNotIn("confine:2#2", self.started(r.root, out["runId"]))

    def test_parallel_tasks_are_built_in_task_worktrees_of_the_run_s_worktree(self):
        r = self.repo(build={"concurrency": 2, "maxTasks": 8, "batch": {"tasks": 1}})
        fake = ByTaskRunner({"builder:invoicing/01": builds("invoicing/01"), "builder:invoicing/02": builds("invoicing/02")})
        out = self.run_build(r, {}, runner=fake, review=False)
        self.assertEqual(sorted(out["committed"]), ["invoicing/01", "invoicing/02"])
        wt = r.root / ".discipline" / "worktrees" / out["runId"]
        cwds = sorted(c["cwd"] for c in self.fake.calls)
        self.assertTrue(all(c.startswith(str(wt / ".claude" / "build" / "worktrees")) for c in cwds), cwds)
        self.assertEqual(len(set(cwds)), 2)
        self.assertTrue((r.root / "src/pages/numbers.py").is_file() and (r.root / "src/billing/numbers.py").is_file())
        # Both builders started before either finished: their paths don't overlap, and agents run 2 at once.
        order = [(e["event"], e.get("node")) for e in self.events(r.root, out["runId"]) if e["event"] in ("started", "finished")]
        self.assertLess(order.index(("started", "build:invoicing/02")), order.index(("finished", "build:invoicing/01")))

    def test_when_agents_push_the_delivered_commit_is_pushed(self):
        """docs/proposals/gate-speed.md §3.6: `build push` after the delivery, from the target's checkout."""
        r = self.repo(push="agent")
        remote = Path(r.root.parent / (r.root.name + "-remote.git"))
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remote)], check=True, env=clean_env())
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", str(remote)]))
        r.git("remote", "add", "origin", str(remote))
        r.git("push", "-q", "-u", "origin", "main")
        project = r.read_config("project")
        project["commits"]["pushDefault"] = True
        r.write_config("project", project)
        r.commit("agents push to main")
        r.git("push", "-q")
        out = self.run_build(r, {"builder": builds("invoicing/01")}, review=False, maxTasks=1)
        self.assertEqual((out["committed"], out["pushed"]), (["invoicing/01"], ["invoicing/01"]))
        self.assertIn("Numbers", subprocess.run(["git", "log", "--format=%s", "main"], cwd=remote, capture_output=True,
                                                text=True, env=clean_env()).stdout)

    def test_a_failed_push_is_reported_and_stops_the_run_and_the_commit_stays(self):
        r = self.repo(push="agent")  # no upstream: `build push` refuses
        out = self.run_build(r, {"builder": [*builds("invoicing/01"), *builds("invoicing/02")]}, review=False)
        self.assertIn("the push failed after committing invoicing/01: the commit stays", out["stopped"])
        self.assertIn("committed, not pushed", out["failures"][0]["why"])
        self.assertEqual(out["committed"], ["invoicing/01"])
        self.assertIn("Numbers", r.log("-3"))
        self.assertNotIn("plan:2", self.started(r.root, out["runId"]))

    def test_a_delivery_that_conflicts_stops_the_run_and_leaves_the_target_untouched(self):
        r = self.repo()
        # Meanwhile, on main, someone commits the same file differently: the run's commit can't be merged.
        real = run_build.call_deliver

        moved = []

        def moved_then_deliver(x, node):
            # main moves once: the run's state is ignored (.discipline/runs/, proposal dag-runner §3.6), so
            # a second identical commit would have nothing in it.
            if not moved:
                r.write("src/billing/numbers.py", "numbers = 2  # theirs\n")
                r.commit("theirs")
                moved.append(True)
            return real(x, node)
        with mock.patch.dict(run_build.CALLS, {"deliver": moved_then_deliver}):
            out = self.run_build(r, {"builder": builds("invoicing/01")}, review=False, maxTasks=1)
        self.assertIn("the delivery stopped: merging main into the run's work: conflicts in src/billing/numbers.py", out["stopped"])
        self.assertEqual(r.log("-1"), ["theirs"])
        self.assertIn("discipline run deliver", out["next"])
        self.assertFalse(out["worktree"]["removed"])

    # ---- delivery per proposal (docs/proposals/node-worktrees-and-delivery.md §3.2) ----------------------

    SQUASH = {"unit": "proposal", "integrate": "squash"}
    PB = "discipline/proposal/invoicing"

    def test_a_proposal_of_two_tasks_lands_as_one_squash_commit_with_both_trailers(self):
        r = self.repo(delivery=self.SQUASH)
        before = r.git("rev-parse", "main").strip()
        out = self.run_build(r, {"builder": [*builds("invoicing/01"), *builds("invoicing/02")]}, review=False,
                             proposals=["invoicing"])
        self.assertEqual((out["committed"], out["stopped"]), (["invoicing/01", "invoicing/02"], "nothing left to build"))
        self.assertEqual([d["state"] for d in out["delivered"]], ["delivered"] * 3, "each batch and the record to the branch")
        self.assertEqual((out["landed"]["state"], out["landed"]["how"]), ("delivered", "squash"), out["landed"])
        # One commit on main, titled with the proposal's, carrying both tasks' trailers and the gate that ran.
        self.assertEqual(r.log("-2"), ["Invoicing", "tasks and settings"])
        self.assertEqual(r.git("rev-parse", "main^").strip(), before)
        trailers = r.git("log", "-1", "--format=%(trailers:only,unfold)", "main").strip().splitlines()
        # The gate ran on the squashed tree; its pass on the same code earlier (the batches') may be reused.
        self.assertIn(trailers.pop(), ["Verified: gate", "Verified: gate (cached)"])
        self.assertEqual(trailers, ["Task: invoicing/01", "Task: invoicing/02", "Proposal: invoicing"])
        self.assertTrue((r.root / "src/billing/numbers.py").is_file())
        self.assertTrue((r.root / "src/pages/numbers.py").is_file())
        # Each task's committed tree pinned, and its built-tree pointing at it.
        for tid in ("invoicing/01", "invoicing/02"):
            tree = r.git("rev-parse", f"refs/discipline/tasks/{tid}").strip()
            self.assertEqual(out["landed"]["pinned"][tid], tree)
            rel = next(str(p.relative_to(r.root)) for p in (r.root / "docs/tasks").glob(f"{tid}-*.md"))
            self.assertEqual(r.meta(rel)["built-tree"], tree)
            self.assertEqual(r.meta(rel)["status"], "built")
        # The proposal branch and the run's worktree and branch are gone.
        self.assertEqual(r.git("branch", "--list", "discipline/*").strip(), "")
        self.assertTrue(out["worktree"]["removed"], out["worktree"])
        self.assertIn("invoicing landed on main (squash)", out["logs"])

    def test_a_proposal_not_done_stays_on_its_branch_and_a_later_run_builds_on_it(self):
        r = self.repo(delivery=self.SQUASH)
        before = r.git("rev-parse", "main").strip()
        first = self.run_build(r, {"builder": builds("invoicing/01")}, review=False, proposals=["invoicing"], maxTasks=1)
        self.assertEqual(first["committed"], ["invoicing/01"])
        self.assertNotIn("landed", first)
        self.assertEqual(r.git("rev-parse", "main").strip(), before, "nothing of an unfinished proposal reaches main")
        self.assertIn("Numbers", r.log(self.PB))
        self.assertTrue(first["worktree"]["removed"], "its work is safe on the proposal's branch")
        self.assertTrue(any("stays on its branch" in line and "invoicing/02 is ready" in line for line in first["logs"]),
                        first["logs"])
        # The next run starts on the proposal's branch: task 01 is built there, so only 02 is built, then it lands.
        second = self.run_build(r, {"builder": builds("invoicing/02")}, review=False, proposals=["invoicing"])
        self.assertEqual((second["built"], second["landed"]["state"]), (["invoicing/02"], "delivered"), second)
        self.assertEqual(r.log("-2"), ["Invoicing", "tasks and settings"])
        self.assertIn("Task: invoicing/01", r.git("log", "-1", "--format=%B", "main"))

    def test_a_failing_gate_on_the_squash_stops_the_run_and_leaves_main(self):
        r = self.repo(delivery=self.SQUASH)
        before = r.git("rev-parse", "main").strip()
        real = run_build.call_land

        def failing_gate_then_land(x, node):
            # The gate fails only on the squashed tree: the proposal branch's tip is given a failing gate.
            project = x.worktree / ".claude/review/project.yaml"
            text = project.read_text()
            self.assertIn("gate: 'true'\n", text)
            project.write_text(text.replace("gate: 'true'\n", "gate: echo squash fails; exit 1\n"))
            subprocess.run(["git", "commit", "-q", "-am", "the gate fails from here"], cwd=x.worktree, check=True, env=clean_env())
            worktrees.deliver(x.worktree, x.run.id, "main")
            return real(x, node)
        with mock.patch.dict(run_build.CALLS, {"land": failing_gate_then_land}):
            out = self.run_build(r, {"builder": [*builds("invoicing/01"), *builds("invoicing/02")]}, review=False,
                                 proposals=["invoicing"])
        self.assertIn("the landing of invoicing stopped: the gate fails", out["stopped"])
        self.assertIn("start a run for the proposal again", out["next"])
        self.assertEqual(r.git("rev-parse", "main").strip(), before)
        self.assertIn("the gate fails from here", r.log(self.PB))

    def test_when_agents_push_only_the_landed_proposal_is_pushed(self):
        r = self.repo(push="agent", delivery=self.SQUASH)
        remote = Path(r.root.parent / (r.root.name + "-remote.git"))
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remote)], check=True, env=clean_env())
        self.addCleanup(lambda: shutil.rmtree(remote, ignore_errors=True))
        r.git("remote", "add", "origin", str(remote))
        project = r.read_config("project")
        project["commits"]["pushDefault"] = True
        r.write_config("project", project)
        r.commit("agents push to main")
        r.git("push", "-q", "-u", "origin", "main")
        out = self.run_build(r, {"builder": [*builds("invoicing/01"), *builds("invoicing/02")]}, review=False,
                             proposals=["invoicing"])
        self.assertEqual((out["landed"]["state"], out["pushed"]), ("delivered", ["invoicing/01", "invoicing/02"]), out)
        self.assertTrue(any("went to the branch of invoicing" in line for line in out["logs"]), "no push per batch")
        log = subprocess.run(["git", "log", "--format=%s", "main"], cwd=remote, capture_output=True, text=True,
                             env=clean_env()).stdout.splitlines()
        self.assertEqual(log[:2], ["Invoicing", "agents push to main"])
        heads = subprocess.run(["git", "for-each-ref", "--format=%(refname)"], cwd=remote, capture_output=True,
                               text=True, env=clean_env()).stdout.split()
        self.assertEqual(heads, ["refs/heads/main"], "the proposal branch never reaches the remote")

    def test_a_run_with_unit_proposal_builds_one_proposal_named(self):
        r = self.repo(delivery=self.SQUASH)
        out = self.run_build(r, {}, review=False)
        self.assertIn("`delivery.unit` is proposal", out["stopped"])
        self.assertEqual((out["built"], self.fake.calls), ([], []))
        self.assertEqual(out["next"], "start the run with `--proposal <name>`")
        self.assertEqual(r.git("branch", "--list", "discipline/*").strip(), "", "no proposal branch, and the run's is gone")
        self.assertTrue(out["worktree"]["removed"], out["worktree"])

    def test_without_a_delivery_block_the_run_delivers_as_in_phase_2(self):
        """Regression for §Q-a 1: no `delivery:` block, no proposal branch and no landing step."""
        r = self.repo()
        out = self.run_build(r, {"builder": builds("invoicing/01")}, review=False, proposals=["invoicing"], maxTasks=1)
        self.assertEqual(r.log("-1", "--skip=1"), ["Numbers"])
        self.assertNotIn("landed", out)
        nodes = self.started(r.root, out["runId"])
        self.assertFalse([n for n in nodes if n.startswith(("land", "proposal-branch"))], nodes)
        self.assertEqual(r.git("branch", "--list", "discipline/proposal/*").strip(), "")

    # ---- delivery as a pull or merge request (docs/proposals/node-worktrees-and-delivery.md §3.4) --------

    def forge(self) -> FakeForge:
        fake = FakeForge().start()
        self.addCleanup(fake.close)
        return fake

    def test_via_pr_pushes_the_run_s_branch_and_opens_one_pull_request_main_untouched(self):
        r = self.repo(push="agent", delivery={"via": "pr", "autoMerge": True})
        bare = with_remote(self, r.root)
        fake = self.forge()
        before = r.git("rev-parse", "main").strip()
        out = self.run_build(r, {"builder": [*builds("invoicing/01"), *builds("invoicing/02")]}, review=False)
        run_id = out["runId"]
        branch = f"discipline/run/{run_id}"
        self.assertEqual(out["committed"], ["invoicing/01", "invoicing/02"])
        self.assertEqual(r.git("rev-parse", "main").strip(), before, "the target never moves here: a person merges")
        self.assertEqual(out["delivered"], [], "no local delivery")
        self.assertEqual(heads(bare), [f"refs/heads/{branch}", "refs/heads/main"], "only the run's branch is pushed")
        self.assertIn(f"Record run {run_id}", subprocess.run(["git", "log", "--format=%s", branch], cwd=bare, capture_output=True,
                                                             text=True, env=clean_env()).stdout)
        # Created after the first batch, edited after the second and after the record; set to merge itself each time.
        self.assertEqual([v for v in fake.verbs() if v not in ("gh pr list", "gh pr view")],
                         ["gh pr create", "gh pr merge", "gh pr edit", "gh pr merge", "gh pr edit", "gh pr merge"])
        merges = [c["args"] for c in fake.calls() if c["args"][:2] == ["pr", "merge"]]
        self.assertEqual(merges[0], ["pr", "merge", "1", "--auto", "--merge"])
        [pr] = fake.requests()
        self.assertEqual((pr["head"], pr["base"], pr["title"]), (branch, "main", f"Run {run_id}: invoicing/01, invoicing/02"))
        for line in ("- **invoicing/01** Numbers", "- **invoicing/02** Pages", "Verified: gate", f"(run `{run_id}`)"):
            self.assertIn(line, pr["body"])
        self.assertEqual(out["stopped"], "delivered as pull request #1 (open, checks none, merges itself) https://github.com/o/r/pull/1")
        self.assertIn("a person reviews and merges the request", out["next"])
        self.assertTrue(runmod.nothing_left("build", out), "it doesn't wait for CI: nothing is left")
        self.assertEqual((out["request"]["state"], out["request"]["number"]), ("delivered", 1))
        noted = runs.Run.open(r.root, run_id).info()["request"]
        self.assertEqual((noted["forge"], noted["number"], noted["branch"], noted["request"]["state"]), ("github", 1, branch, "open"))
        self.assertFalse(out["worktree"]["removed"], "its branch isn't in main until the pull request merges")

    def test_via_pr_without_agents_pushing_is_refused_and_builds_nothing(self):
        r = self.repo(delivery={"via": "pr"})
        with_remote(self, r.root)
        fake = self.forge()
        out = self.run_build(r, {"builder": builds("invoicing/01")}, review=False)
        self.assertIn("`delivery.via` is pr, which pushes the run's branch: it needs `commits.push: agent`", out["stopped"])
        self.assertEqual((out["built"], self.fake.calls, fake.calls()), ([], [], []))
        self.assertIn("commits.push: agent", out["next"])
        self.assertNotIn("request", out)

    def test_a_request_that_fails_stops_the_run_with_the_commit_on_its_branch(self):
        r = self.repo(push="agent", delivery={"via": "pr"})
        with_remote(self, r.root)
        fake = self.forge()
        fake.set(failOn=["pr create"])
        out = self.run_build(r, {"builder": [*builds("invoicing/01"), *builds("invoicing/02")]}, review=False)
        self.assertEqual(out["committed"], ["invoicing/01"])
        self.assertIn("the request stopped: `gh pr create` failed: HTTP 401", out["stopped"])
        self.assertIn("no request", out["failures"][0]["why"])
        self.assertFalse(runmod.nothing_left("build", out))
        self.assertIn("then start the run again", out["next"])

    def test_a_remote_on_a_host_of_one_s_own_takes_its_forge_from_delivery_forge(self):
        """`delivery.forge` (docs/SPEC.md §6.9): a GitLab of one's own is reached through glab when the settings say
        so; without it the request stops, saying which setting to write, and nothing is created."""
        r = self.repo(push="agent", delivery={"via": "pr", "forge": "gitlab"})
        with_remote(self, r.root, "https://git.example.com/o/r.git")
        fake = self.forge()
        out = self.run_build(r, {"builder": builds("invoicing/01")}, review=False)
        self.assertEqual(out["committed"], ["invoicing/01"])
        self.assertIn("glab mr create", fake.verbs())
        self.assertFalse([v for v in fake.verbs() if v.startswith("gh ")], fake.verbs())
        self.assertIn("delivered as merge request !1", out["stopped"])

        r = self.repo(push="agent", delivery={"via": "pr"})
        with_remote(self, r.root, "https://git.example.com/o/r.git")
        fake = self.forge()
        out = self.run_build(r, {"builder": builds("invoicing/01")}, review=False)
        self.assertIn("is neither github.com nor gitlab.com: set `delivery.forge` to github or gitlab", out["stopped"])
        self.assertEqual(fake.requests(), [])

    def test_a_proposal_s_merge_request_is_a_draft_until_its_last_task_then_merges_itself_by_squash(self):
        r = self.repo(push="agent", delivery={"unit": "proposal", "via": "pr", "integrate": "squash", "autoMerge": True})
        bare = with_remote(self, r.root, "git@gitlab.com:o/r.git")
        fake = self.forge()
        before = r.git("rev-parse", "main").strip()
        first = self.run_build(r, {"builder": builds("invoicing/01")}, review=False, proposals=["invoicing"], maxTasks=1)
        self.assertEqual(first["committed"], ["invoicing/01"])
        [mr] = fake.requests()
        self.assertEqual((mr["head"], mr["draft"], mr["auto"], mr["title"]), (self.PB, True, None, "Invoicing"))
        self.assertIn("**Not ready yet:**", mr["body"])
        self.assertIn("refs/heads/" + self.PB, heads(bare))
        self.assertIn("task limit reached (1); delivered as merge request !1 (open, draft, checks none)", first["stopped"])
        second = self.run_build(r, {"builder": builds("invoicing/02")}, review=False, proposals=["invoicing"])
        self.assertEqual(second["built"], ["invoicing/02"])
        [mr] = fake.requests()
        self.assertEqual((mr["draft"], mr["auto"]), (False, ["--squash"]))
        self.assertNotIn("Not ready yet", mr["body"])
        for tid in ("invoicing/01", "invoicing/02"):
            self.assertIn(f"**{tid}**", mr["body"])
        self.assertNotIn("landed", second, "the forge lands it, not the run")
        self.assertEqual(r.git("rev-parse", "main").strip(), before)
        self.assertEqual(r.git("rev-parse", self.PB).strip(),
                         subprocess.run(["git", "rev-parse", self.PB], cwd=bare, capture_output=True, text=True,
                                        env=clean_env()).stdout.strip(), "the proposal branch pushed with its record")
        self.assertIn("glab mr update", fake.verbs())
        self.assertNotIn("glab mr create", fake.verbs()[fake.verbs().index("glab mr update"):], "found, not created again")

    # ---- delivery by rebase (docs/proposals/node-worktrees-and-delivery.md §3.3) ---------------------------

    def moving_main(self, r, call: str):
        """The real `call`, after main moves once (a file of its own, so nothing conflicts)."""
        real, moved = run_build.CALLS[call], []

        def moved_then(x, node):
            if not moved:
                r.write("src/theirs.py", "theirs = 1\n")
                r.commit("theirs")
                moved.append(True)
            return real(x, node)
        return mock.patch.dict(run_build.CALLS, {call: moved_then})

    def test_a_rebase_delivery_gates_each_commit_and_reports_the_time(self):
        r = self.repo(delivery={"integrate": "rebase"})
        with self.moving_main(r, "deliver"):
            out = self.run_build(r, {"builder": builds("invoicing/01")}, review=False, maxTasks=1)
        first = out["delivered"][0]
        self.assertEqual((first["state"], first["how"]), ("delivered", "rebase"), out["delivered"])
        self.assertEqual([g["subject"] for g in first["gates"]], ["Numbers"])
        self.assertIsInstance(first["gateSeconds"], float)
        self.assertTrue(any(line.startswith("delivered to main (rebase), 1 commit gated in ") for line in out["logs"]),
                        out["logs"])
        self.assertEqual(r.log("-3")[1:], ["Numbers", "theirs"], "the run's commit rebased onto main, then its record")
        self.assertEqual(r.git("rev-list", "--merges", "--count", "main").strip(), "0", "no merge commit")
        self.assertEqual(runs.Run.open(r.root, out["runId"]).info()["integrate"], "rebase")
        self.assertTrue(out["worktree"]["removed"], out["worktree"])

    def test_a_proposal_lands_by_rebase(self):
        """docs/assumptions/node-worktrees-and-delivery.md#a9 refused this until task 03 built it."""
        r = self.repo(delivery={"unit": "proposal", "integrate": "rebase"})
        before = r.git("rev-parse", "main").strip()
        with self.moving_main(r, "land"):
            out = self.run_build(r, {"builder": [*builds("invoicing/01"), *builds("invoicing/02")]}, review=False,
                                 proposals=["invoicing"])
        self.assertEqual((out["landed"]["state"], out["landed"]["how"]), ("delivered", "rebase"), out)
        self.assertEqual([d["how"] for d in out["delivered"]][:2], ["fast-forward"] * 2, "batches go to the branch by merge")
        self.assertEqual(len(out["landed"]["gates"]), 3, "two tasks and the record, each gated on main")
        self.assertIn("theirs", r.log("-4"))
        self.assertEqual(r.git("rev-list", "--count", f"{before}..main").strip(), "4")
        self.assertTrue(any("invoicing landed on main (rebase), 3 commits gated in" in line for line in out["logs"]))
        self.assertEqual(r.git("branch", "--list", "discipline/*").strip(), "")

    def test_the_gate_times_in_the_log(self):
        self.assertEqual(run_build.gates_text({"how": "merge"}), "")
        d = {"gates": [{"commit": "a" * 40, "seconds": 4.0, "verified": "gate"},
                       {"commit": "b" * 40, "seconds": 0.2, "verified": "gate (cached)"}], "gateSeconds": 4.2}
        self.assertEqual(run_build.gates_text(d), ", 2 commits gated in 4.2 s (aaaaaaa 4.0 s, bbbbbbb 0.2 s cached)")
        row = run_build.delivered_row("commit:1", {"state": "delivered", "how": "rebase", **d,
                                                   "rewrites": [{"old": "c", "new": "d"}]})
        self.assertEqual(row["gateSeconds"], 4.2)
        self.assertNotIn("rewrites", row, "the map is in run.json and rewrites.jsonl, not in the result")
        self.assertNotIn("gates", run_build.delivered_row("x", {"state": "delivered", "how": "merge"}))

    # ---- answers, limits, waiting, pending ------------------------------------------------------------

    def test_nothing_ready_reports_what_waits(self):
        r = self.repo()
        from test_tasks import PROPOSAL  # noqa: PLC0415
        r.write("docs/proposals/invoicing.md", PROPOSAL.format(status="proposal"))
        r.commit("not accepted after all")
        out = self.run_build(r, {}, review=False)
        self.assertEqual(out["stopped"], "nothing ready: every remaining task waits (see waiting)")
        self.assertEqual([w["id"] for w in out["waiting"]], ["invoicing/01", "invoicing/02"])
        self.assertIn("not accepted", out["waiting"][0]["reason"])
        self.assertEqual(self.fake.calls, [])

    def test_answers_are_processed_before_planning_and_only_retried_when_they_change(self):
        r = self.repo()
        r.ok("assumptions", "add", "Gaps in numbers?", "--option", "Allow", "--option", "No gaps", "--proposal", "invoicing")
        path = r.root / "docs/assumptions/invoicing.md"
        path.write_text(path.read_text().replace("- [ ] **A1.", "- [x] **A1.", 1))
        r.commit("an answer")
        script = {"answers": [{"answer": {"ok": False, "output": "could not settle it"}}],
                  "builder": builds("invoicing/01")}
        out = self.run_build(r, script, review=False, maxTasks=1)
        self.assertIn("could not process the answered assumptions; building on", out["logs"])
        self.assertEqual([c["role"] for c in self.fake.calls], ["answers", "builder"])  # once, then building on
        self.assertEqual(out["committed"], ["invoicing/01"])

    def test_review_pending_tasks_are_reviewed_and_committed_before_anything_new_is_built(self):
        """test_build_loop `test_review_pending_tasks_go_first_even_when_another_task_is_ready` and
        `test_review_pending_tasks_are_reviewed_committed_and_pushed_before_anything_new_is_built`: a task built
        earlier and awaiting review is reviewed and committed first, then the next task is built, reviewed and
        committed."""
        r = self.repo()
        r.ok("tasks", "start", "invoicing/01")
        for rel, text in code("invoicing/01").items():
            r.write(rel, text)
        r.ok("tasks", "built", "invoicing/01")
        r.commit("built by a person, not reviewed")
        out = self.run_build(r, {"reviewer": [CLEAN, CLEAN], "builder": builds("invoicing/02")})
        self.assertIn("invoicing/01 built earlier and awaiting review", " ".join(out["logs"]))
        self.assertEqual((out["committed"], out["built"], out["stopped"]), (["invoicing/01", "invoicing/02"], ["invoicing/02"],
                                                                            "nothing left to build"))
        self.assertEqual(out["run"]["tasks"], ["invoicing/02"])  # the task limit counts what this run started
        self.assertEqual([rv["units"] for rv in out["reviews"]], [["billing"], ["core"]])
        events = [e["node"] for e in self.events(r.root, out["runId"]) if e["event"] == "started"]
        self.assertLess(events.index("commit:1"), events.index("prepare:invoicing/02"))
        self.assertEqual(r.log("-4")[1:], ["Pages", "Numbers", "built by a person, not reviewed"])

    def test_the_review_after_a_batch_repair_covers_the_units_the_repair_changed(self):
        """test_build_loop `test_a_failing_batch_gate_gets_one_repair_over_every_task_then_review_and_commit_again`
        and `test_the_review_after_a_batch_repair_covers_the_units_the_repair_changed`: the repair's change in a
        unit already reviewed makes it stale again, so the second review reviews it before the commit."""
        r = self.repo(gate="test ! -e src/billing/bad.py", affectedGate="true",
                      build={"concurrency": 1, "maxTasks": 8, "batch": {"tasks": 2}})
        script = {"builder": [*builds("invoicing/01", **{**code("invoicing/01"), "src/billing/bad.py": "x = 1\n"}),
                              *builds("invoicing/02")],
                  "batch-repairer": [{"edit": {"src/billing/bad.py": None}}, {"answer": BUILT}],
                  "reviewer": [CLEAN, CLEAN, CLEAN]}
        out = self.run_build(r, script)
        self.assertEqual((out["committed"], out["run"]["repairs"]), (["invoicing/01", "invoicing/02"], 1))
        self.assertEqual([rv["units"] for rv in out["reviews"]], [["billing", "core"], ["billing", "core"]])
        self.assertEqual([rv.get("reviewed") for rv in out["reviews"]], [["billing", "core"], ["billing"]])
        counts = self.started(r.root, out["runId"])
        for label in ("review:2", "commit:2", "confine:2", "batch-repair:2", "unconfine:2", "review:2#2", "commit-again:2"):
            self.assertEqual(counts.get(label), 1, label)
        self.assertFalse((r.root / "src/billing/bad.py").exists())

    def test_a_batch_repair_whose_review_does_not_complete_commits_nothing(self):
        r = self.repo(gate="test ! -e src/billing/bad.py", affectedGate="true",
                      build={"concurrency": 1, "maxTasks": 8, "batch": {"tasks": 2}})
        script = {"builder": [*builds("invoicing/01", **{**code("invoicing/01"), "src/billing/bad.py": "x = 1\n"}),
                              *builds("invoicing/02")],
                  "batch-repairer": [{"edit": {"src/billing/bad.py": None}}, {"answer": BUILT}],
                  "reviewer": [CLEAN, CLEAN, {"fail": "crashed"}]}
        head = r.git("rev-parse", "HEAD")
        out = self.run_build(r, script)
        self.assertEqual((out["committed"], out["stopped"]), ([], "the review of the batch repair did not complete; nothing committed"))
        counts = self.started(r.root, out["runId"])
        self.assertNotIn("commit-again:2", counts)
        self.assertNotIn("reopen:2", counts)
        self.assertEqual(r.git("rev-parse", "HEAD"), head)

    def test_a_failed_slicing_agent_stops_the_run_with_nothing_built(self):
        r = self.repo()
        from test_proposals import FILLED  # noqa: PLC0415
        r.write("docs/proposals/catalogue.md", FILLED.replace("title: Invoicing", "title: Catalogue"))
        r.commit("a proposal")
        r.ok("proposals", "accept", "catalogue", "--by", "maintainer")
        r.commit("accept catalogue")
        out = self.run_build(r, {"slicer": [{"fail": "no tasks"}]}, review=False)
        self.assertEqual(out["stopped"], "the tasks of catalogue are not written: the slicing agent failed; nothing of it is built")
        counts = self.started(r.root, out["runId"])
        self.assertEqual((counts.get("confine-slice:catalogue"), counts.get("sliced:catalogue")), (1, 1))
        self.assertNotIn("prepare:invoicing/01", counts)

    def test_a_budget_stops_the_run_and_it_is_still_recorded(self):
        r = self.repo()
        out = self.run_build(r, {"builder": builds("invoicing/01")}, review=False, budget={"steps": 2})
        self.assertTrue(out["stopped"].startswith("the step budget (2) is spent"), out["stopped"])
        self.assertEqual(out["next"], "start another run, with a larger budget if the work needs one")
        self.assertIn("record", self.started(r.root, out["runId"]))

    def test_a_run_whose_roles_no_runner_can_do_is_refused_before_anything_is_made(self):
        r = self.repo()
        project = r.read_config("project")
        project["runners"] = {"default": {"runner": "fake"}, "roles": {"builder": {"runner": "nope"}}}
        r.write_config("project", project)
        r.commit("a runner that doesn't exist")
        with self.assertRaises(run_build.Refused) as caught:
            run_build.start(r.root, {"review": False}, make_runner=lambda name: runners.FakeRunner({}))
        self.assertIn("nope", str(caught.exception))
        self.assertEqual(runs.list_runs(r.root), [])
        self.assertFalse((r.root / ".discipline" / "worktrees").exists())

    # ---- crash and resume ------------------------------------------------------------------------------

    def test_a_crash_mid_batch_and_a_resume_run_only_the_unfinished_node_again(self):
        """A batch of two: the runner's process dies as the second builder starts (its edit half made). The
        resume rebuilds the graph from the events, answers every finished step from its record, resets the
        worktree to the node's start, and runs the second builder again; nothing before it runs twice."""
        r = self.repo(build={"concurrency": 1, "maxTasks": 8, "batch": {"tasks": 2}}, affectedGate="true")
        script = {"builder": [*builds("invoicing/01"), *builds("invoicing/02")]}
        crashing = CrashingRunner(script, crash_at=2)
        with self.assertRaises(Crash):
            self.run_build(r, {}, runner=crashing, review=False)
        run_id = runs.list_runs(r.root)[-1]["id"]
        wt = r.root / ".discipline" / "worktrees" / run_id
        (wt / "src/pages").mkdir(parents=True, exist_ok=True)
        (wt / "src/pages/half.py").write_text("half = 1\n")  # what the crashed builder left
        before = self.started(r.root, run_id)
        self.assertEqual(before.get("build:invoicing/02"), 1)
        fake = runners.FakeRunner({"builder": builds("invoicing/02")})
        out = run_build.resume(r.root, run_id, make_runner=lambda name: fake)
        after = self.started(r.root, run_id)
        self.assertEqual(out["committed"], ["invoicing/01", "invoicing/02"])
        self.assertEqual(after["build:invoicing/02"], 2)
        for node, n in before.items():
            if node != "build:invoicing/02":
                self.assertEqual(after[node], n, node)
        self.assertEqual([c["role"] for c in fake.calls], ["builder"])
        self.assertNotIn("src/pages/half.py", r.git("ls-files", "src/pages"))  # reset to the node's start
        self.assertFalse((r.root / "src/pages/half.py").exists())
        # What the crashed builder left is its checkpoint, written before the resume reset it (§3.5).
        self.assertEqual([c["node"] for c in out["checkpoints"]], ["build:invoicing/02"])
        self.assertEqual(r.git("show", f"{out['checkpoints'][0]['ref']}:src/pages/half.py"), "half = 1\n")


if __name__ == "__main__":
    unittest.main()
