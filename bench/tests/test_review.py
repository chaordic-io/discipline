"""bench/bench.py review (docs/proposals/runner-benchmark.md §3.1 review half, §3.3, task runner-benchmark/03): one
case reviewed by one arm in a clean checkout at its tree. Against real git repositories in temporary folders
(never this one, E5), with stub harnesses: no live arm runs here. The pinned discipline is a commit whose
`bin/discipline` runs the real CLI from this checkout for `review` (so the setup's ledger is the real one)
and a stub for `run`; the workflow arm's `claude` is a stub. Both stubs log what they saw while running (the
checkout's tree, its status, the pinned plugin, `review plan`'s pending units) and answer with recorded output."""

from __future__ import annotations

import json
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

BENCH = Path(__file__).resolve().parent.parent
REPO = BENCH.parent
sys.path.insert(0, str(BENCH))
sys.path.insert(0, str(BENCH / "tests"))  # test_harvest, however the tests are run (discover, or by module)
import bench  # noqa: E402  (bench/bench.py, a script beside the tests' folder)
import prereg  # noqa: E402  (bench/prereg.py)
from test_harvest import UNITS as HARVEST_UNITS, Repo, env  # noqa: E402  (the seeded repository of the harvest's tests)

PROJECT = "gate: make check\n"
UNITS = HARVEST_UNITS.replace("roots:", "globalExclude: []\nroots:")

# The stub harness: `claude` (the workflow arm) or `runner` (the pinned CLI's `run`). It logs what it saw to
# LOG, then answers with the output a live run records; with FAIL present it fails without a result.
STUB = r'''
import json, os, subprocess, sys
from pathlib import Path
LOG, FAIL, SRC = Path(%(log)r), Path(%(fail)r), %(src)r
mode, argv = sys.argv[1], sys.argv[2:]
cwd = Path.cwd()
def git(*a):
    return subprocess.run(["git", *a], capture_output=True, text=True).stdout.strip()
status = git("status", "--porcelain")  # before the plan below writes its run.json
plan = subprocess.run([sys.executable, "-m", "discipline", "review", "plan", "--max-units", "100"], capture_output=True,
                      text=True, env={**os.environ, "PYTHONPATH": SRC})
seen = {"mode": mode, "argv": argv, "cwd": str(cwd), "tree": git("rev-parse", "HEAD~1^{tree}"),
        "setup": git("log", "-1", "--format=%%s"), "commits": int(git("rev-list", "--count", "HEAD")),
        "status": status, "plan": json.loads(plan.stdout) if plan.returncode == 0 else plan.stderr,
        "json": sorted(p for p in (".claude/review/units.json", ".claude/review/project.json") if (cwd / p).is_file())}
if mode == "claude":
    plugin = Path(argv[argv.index("--plugin-dir") + 1])
    seen["marker"] = (plugin / "MARKER").read_text().strip() if (plugin / "MARKER").is_file() else None
LOG.write_text(json.dumps(seen))
if FAIL.exists():
    print("stub: failing on purpose", file=sys.stderr)
    sys.exit(1)
found = [{"unit": "core", "lens": "tests", "file": "src/a.py", "line": 1, "kind": "missing-test", "type": "defect",
          "severity": "medium", "title": "a is untested", "status": "open"},
         {"unit": "core", "lens": "tests", "file": "src/a.py", "line": 1, "kind": "missing-test", "type": "defect",
          "severity": "medium", "title": "a is untested", "status": "fixed"},
         {"unit": "core", "lens": "security", "file": "src/a.py", "line": 1, "kind": "unvalidated-input", "type": "defect",
          "severity": "high", "title": "a trusts its input", "status": "rejected", "verdict": "refuted"}]
if mode == "claude":
    with open(cwd / ".claude/review/history.jsonl", "a") as f:
        f.write("".join(json.dumps(r) + "\n" for r in found))
    with open(cwd / ".claude/review/runs.jsonl", "a") as f:
        f.write(json.dumps({"kind": "step", "role": "reviewer", "seconds": 30, "cost": 0.4}) + "\n")
        f.write(json.dumps({"kind": "run", "loop": "review"}) + "\n")
    print(json.dumps({"type": "system", "subtype": "init"}))
    print("not json")
    print(json.dumps({"type": "result", "subtype": "success", "is_error": False, "total_cost_usd": 1.25,
                      "duration_ms": 61000, "num_turns": 3}))
else:
    print(json.dumps({"runId": "review-1", "outcomes": found, "failedUnits": [],
                      "agentSteps": [{"kind": "step", "role": "reviewer", "seconds": 10, "cost": 0.5},
                                     {"kind": "step", "role": "skeptic", "seconds": 5.5, "cost": 0.25}]}))
'''


def executable(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def scratch(case_id: str) -> list[Path]:
    """The bench's checkouts of a case in the temporary folder."""
    return sorted(Path(tempfile.gettempdir()).glob(f"bench-{case_id}-*"))


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text().splitlines() if l.strip()]


class ReviewTest(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = Repo()
        self.addCleanup(self.repo.cleanup)
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.log, self.failing = self.tmp / "seen.json", self.tmp / "fail"
        stub = self.tmp / "stub.py"
        stub.write_text(STUB % {"log": str(self.log), "fail": str(self.failing), "src": str(REPO / "plugins/discipline/src")})
        # The case: a tree with the units and the project's settings in YAML, as this repository has them now.
        self.repo.write(".claude/review/project.yaml", PROJECT)
        self.repo.write(".claude/review/units.yaml", UNITS)
        self.repo.write("src/a.py", "a = input()\n")
        self.tree = self.repo.commit("the case's tree")
        # The pinned discipline: a later commit with the plugin (the real CLI for `review`, the stub for `run`).
        py, src = sys.executable, REPO / "plugins/discipline/src"
        executable(self.repo.root / "plugins/discipline/bin/discipline",
                   f'#!/bin/sh\nif [ "$1" = run ]; then exec "{py}" "{stub}" runner "$@"; fi\n'
                   f'PYTHONPATH="{src}" exec "{py}" -m discipline "$@"\n')
        self.repo.write("plugins/discipline/MARKER", "pinned\n")
        self.repo.commit("the pinned discipline")
        self.pinned = self.repo.git("rev-parse", "HEAD")
        self.claude = self.tmp / "claude"
        executable(self.claude, f'#!/bin/sh\nexec "{py}" "{stub}" claude "$@"\n')
        self.cases, self.results = self.tmp / "cases.jsonl", self.tmp / "results" / "review.jsonl"
        self.case = {"id": "c0ffee000001", "tree": self.tree, "ref": "refs/review/trees/" + self.tree, "unit": "core",
                     "lens": "tests", "file": "src/a.py", "line": 1, "kind": "missing-test"}
        self.cases.write_text(json.dumps({"id": "other", **{k: v for k, v in self.case.items() if k != "id"}}) + "\n"
                              + json.dumps(self.case) + "\n")
        self.refs = self.repo.git("for-each-ref")
        self.worktrees = self.repo.git("worktree", "list")

    def review(self, arm: str, *more: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(BENCH / "bench.py"), "review", self.case["id"], "--arm", arm,
                               "--root", str(self.repo.root), "--cases", str(self.cases), "--results", str(self.results),
                               "--claude", str(self.claude), "--json", *more], capture_output=True, text=True, env=env())

    def seen(self) -> dict:
        return json.loads(self.log.read_text())

    def assert_clean_checkout_at_the_case(self, seen: dict) -> None:
        self.assertEqual(seen["tree"], self.tree, "the checkout's first commit is the case's tree")
        self.assertEqual(seen["commits"], 2)
        self.assertEqual(seen["setup"], "bench setup: only core pending")
        self.assertEqual(seen["status"], "", "the setup is committed: the arm starts from a clean checkout")
        plan = seen["plan"]
        self.assertIsInstance(plan, dict, plan)
        self.assertEqual([(s["unit"], s["lenses"], s["reason"]) for s in plan["selected"]],
                         [("core", ["behaviour", "tests", "security"], "changed")], "only the case's unit, every lens")
        self.assertNotIn("since", plan["selected"][0], "reviewed in full, not as a diff")
        self.assertEqual(plan["remainingUnits"], 0)

    def assert_removed_and_nothing_left_here(self, seen: dict) -> None:
        self.assertFalse(Path(seen["cwd"]).exists(), "the checkout is removed after")
        self.assertFalse(Path(seen["cwd"]).parent.exists(), "and the pinned discipline with it")
        self.assertEqual(self.repo.git("for-each-ref"), self.refs, "no ref added to the case's repository")
        self.assertEqual(self.repo.git("worktree", "list"), self.worktrees, "no worktree added to it")

    def test_the_workflow_arm_runs_0_8_1s_review_loop_under_claude_p_with_the_pinned_plugin(self) -> None:
        r = self.review(bench.WORKFLOW, "--commit", self.pinned)
        self.assertEqual(r.returncode, 0, r.stderr)
        seen = self.seen()
        self.assert_clean_checkout_at_the_case(seen)
        plugin = seen["argv"][seen["argv"].index("--plugin-dir") + 1]
        self.assertEqual(seen["argv"], ["-p", "--output-format", "stream-json", "--verbose", "--permission-mode",
                                        "bypassPermissions", "--no-session-persistence", "--plugin-dir", plugin, "--",
                                        "/discipline:review-loop"])
        self.assertTrue(plugin.endswith("/plugins/discipline"), plugin)
        self.assertEqual(seen["marker"], "pinned", "the plugin dir is a checkout of the pinned commit")
        self.assertEqual(seen["json"], [".claude/review/project.json", ".claude/review/units.json"],
                         "the JSON configs 0.8.1 reads are written, and committed (status clean)")
        line = json.loads(r.stdout)
        self.assertEqual(read_jsonl(self.results), [line])
        self.assertEqual((line["case"], line["arm"], line["commit"], line["tree"], line["unit"], line["lens"]),
                         (self.case["id"], bench.WORKFLOW, self.pinned, self.tree, "core", "tests"))
        self.assertEqual(line["configsWritten"], [".claude/review/project.json", ".claude/review/units.json"])
        self.assertEqual(sorted((f["title"], f["status"]) for f in line["findings"]),
                         [("a is untested", "fixed"), ("a trusts its input", "rejected")], "one per finding, its latest row")
        self.assertEqual(line["found"], 2)
        self.assertEqual((line["cost"], line["costSource"]), (1.25, "harness"), "claude -p's total, not the steps' sum")
        self.assertEqual((line["steps"], line["stepSeconds"], line["stepCost"], line["costComplete"]), (1, 30, 0.4, True))
        self.assertEqual(line["harness"], {"cost": 1.25, "seconds": 61.0, "turns": 3, "subtype": "success"})
        self.assertTrue(line["ok"])
        self.assertNotIn("error", line)
        self.assertIsInstance(line["seconds"], float)
        self.assertIn("total_cost_usd", (self.results.parent / line["raw"]).read_text(), "the arm's output kept")
        self.assert_removed_and_nothing_left_here(seen)

    def test_the_line_carries_the_pre_registrations_hash(self) -> None:
        registered = self.tmp / "prereg.toml"
        registered.write_text('# the pilot\n[commits]\nrunner = ""\n"workflow-0.8.1" = ""\n')
        r = self.review(bench.RUNNER, "--commit", self.pinned, "--preregistration", str(registered))
        self.assertEqual(r.returncode, 2, "a pre-registration missing its values is refused")
        self.assertIn("review.cases is missing", r.stderr)
        self.assertFalse(self.results.exists(), "nothing reviewed, no line")
        data = prereg.load(BENCH / "preregistration.toml")
        registered.write_text(prereg.dumps(data))
        r = self.review(bench.RUNNER, "--commit", self.pinned, "--preregistration", str(registered))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)["preregistration"], prereg.digest(data))
        self.assertEqual(read_jsonl(self.results)[0]["preregistration"], prereg.digest(data))
        r = self.review(bench.RUNNER, "--commit", self.pinned)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)["preregistration"], prereg.digest(data), "bench/preregistration.toml by default")

    def test_an_unreadable_pre_registration_writes_nothing(self) -> None:
        before = scratch(self.case["id"])
        r = self.review(bench.RUNNER, "--commit", self.pinned, "--preregistration", str(self.tmp / "none.toml"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("can't read", r.stderr)
        self.assertFalse(self.results.exists())
        self.assertEqual(scratch(self.case["id"]), before, "refused before anything is set up")

    def test_the_workflow_arm_pins_v0_8_1_by_default(self) -> None:
        r = self.review(bench.WORKFLOW)
        self.assertEqual(r.returncode, 2, "this repository has no v0.8.1 commit")
        self.assertIn(bench.V081, r.stderr)
        self.assertFalse(self.results.exists(), "nothing reviewed, no line")

    def test_the_runner_arm_runs_discipline_run_review_from_the_pinned_commit_on_the_case_unit(self) -> None:
        r = self.review(bench.RUNNER, "--commit", self.pinned, "--budget-usd", "5")
        self.assertEqual(r.returncode, 0, r.stderr)
        seen = self.seen()
        self.assert_clean_checkout_at_the_case(seen)
        line = json.loads(r.stdout)
        cli = line["command"][0]
        self.assertTrue(cli.endswith("/plugins/discipline/bin/discipline"), cli)
        self.assertEqual(Path(cli).parent.parent.parent.parent, Path(seen["cwd"]).parent / "discipline",
                         "the CLI is the pinned checkout's, beside the case's")
        self.assertEqual(line["command"][1:], ["run", "review", "--foreground", "--json", "--units", "core", "--budget", "usd=5"])
        self.assertEqual(seen["argv"], line["command"][1:])
        self.assertEqual(seen["json"], [], "the runner reads the YAML configs: none written")
        self.assertEqual(line["configsWritten"], [])
        self.assertEqual(line["commit"], self.pinned)
        self.assertEqual(sorted(f["title"] for f in line["findings"]), ["a is untested", "a trusts its input"])
        self.assertEqual((line["cost"], line["costSource"], line["costComplete"]), (0.75, "steps", True))
        self.assertEqual((line["steps"], line["stepSeconds"], line["runId"]), (2, 15.5, "review-1"))
        self.assertTrue(line["ok"])
        self.assert_removed_and_nothing_left_here(seen)

    def test_each_attempt_keeps_its_own_output(self) -> None:
        # Regression: every attempt of a case and arm wrote raw/<case>-<arm>.out, so each line's `raw` held the
        # last attempt's output and the earlier ones were lost.
        lines = []
        for _ in range(2):
            r = self.review(bench.RUNNER, "--commit", self.pinned)
            self.assertEqual(r.returncode, 0, r.stderr)
            lines.append(json.loads(r.stdout))
        self.assertEqual(read_jsonl(self.results), lines)
        first, second = (self.results.parent / line["raw"] for line in lines)
        self.assertNotEqual(first, second)
        self.assertTrue(first.is_file() and second.is_file(), "both attempts' outputs are kept")
        self.assertIn("review-1", first.read_text())

    def test_an_arm_that_fails_is_recorded_as_failed_and_its_checkout_removed(self) -> None:
        self.failing.write_text("")
        r = self.review(bench.WORKFLOW, "--commit", self.pinned)
        self.assertEqual(r.returncode, 1, r.stderr)
        line = json.loads(r.stdout)
        self.assertFalse(line["ok"])
        self.assertIn("without a result line", line["error"])
        self.assertEqual((line["exit"], line["found"], line["cost"]), (1, 0, None))
        self.assertIn("failing on purpose", (self.results.parent / line["raw"]).read_text())
        self.assert_removed_and_nothing_left_here(self.seen())

    def test_an_exported_git_dir_does_not_reach_the_checkouts_or_the_arm(self) -> None:
        other = Repo()
        self.addCleanup(other.cleanup)
        before = other.git("for-each-ref"), other.git("rev-parse", "HEAD")
        r = subprocess.run([sys.executable, str(BENCH / "bench.py"), "review", self.case["id"], "--arm", bench.RUNNER,
                            "--commit", self.pinned, "--root", str(self.repo.root), "--cases", str(self.cases),
                            "--results", str(self.results), "--json"], capture_output=True, text=True,
                           env={**env(), "GIT_DIR": str(other.root / ".git"), "GIT_WORK_TREE": str(other.root)})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assert_clean_checkout_at_the_case(self.seen())
        self.assertEqual((other.git("for-each-ref"), other.git("rev-parse", "HEAD")), before)

    def test_keep_leaves_the_checkout_for_a_person(self) -> None:
        r = self.review(bench.RUNNER, "--commit", self.pinned, "--keep")
        self.assertEqual(r.returncode, 0, r.stderr)
        kept = Path(r.stderr.split("kept: ", 1)[1].strip())
        self.addCleanup(shutil.rmtree, kept, True)
        self.assertTrue((kept / "case" / "src/a.py").is_file())

    def test_bad_usage_and_unknown_cases_write_nothing(self) -> None:
        for args, why in ((["--arm", bench.RUNNER], "--commit"),
                          (["--arm", bench.WORKFLOW, "--commit", self.pinned, "--budget-usd", "3"], "runner arm's"),
                          (["--arm", bench.RUNNER, "--commit", "no-such-commit"], "no commit")):
            r = subprocess.run([sys.executable, str(BENCH / "bench.py"), "review", self.case["id"], *args, "--root",
                                str(self.repo.root), "--cases", str(self.cases), "--results", str(self.results)],
                               capture_output=True, text=True, env=env())
            self.assertEqual(r.returncode, 2, args)
            self.assertIn(why, r.stderr)
        self.case["id"] = "nonesuch"
        r = self.review(bench.RUNNER, "--commit", self.pinned)
        self.assertEqual(r.returncode, 2)
        self.assertIn("no case nonesuch", r.stderr)
        self.assertFalse(self.results.exists())

    def test_a_case_whose_unit_the_tree_lacks_is_refused_and_removed(self) -> None:
        self.case["unit"] = "gone"
        before = scratch(self.case["id"])
        self.cases.write_text(json.dumps(self.case) + "\n")
        r = self.review(bench.RUNNER, "--commit", self.pinned)
        self.assertEqual(r.returncode, 2)
        self.assertIn("no unit gone", r.stderr)
        self.assertFalse(self.results.exists())
        self.assertEqual(scratch(self.case["id"]), before, "the checkout is removed after a failed setup too")


class KeepRawTest(unittest.TestCase):
    def test_a_taken_name_gets_the_next_number_and_nothing_is_replaced(self) -> None:
        folder = Path(tempfile.mkdtemp()) / "raw"
        self.addCleanup(shutil.rmtree, folder.parent, True)
        paths = [bench.keep_raw(folder, "c-runner-T", f"attempt {i}") for i in range(3)]
        self.assertEqual([p.name for p in paths], ["c-runner-T.out", "c-runner-T-2.out", "c-runner-T-3.out"])
        self.assertEqual([p.read_text() for p in paths], ["attempt 0", "attempt 1", "attempt 2"])


class CollectTest(unittest.TestCase):
    """The collection from recorded outputs, worked by hand."""

    def test_step_totals(self) -> None:
        self.assertEqual(bench.step_totals([]), {"steps": 0, "stepSeconds": None, "stepCost": None, "costComplete": False})
        self.assertEqual(bench.step_totals([{"seconds": 1.25, "cost": 0.1}, {"seconds": None, "cost": None}, {"cost": True}]),
                         {"steps": 3, "stepSeconds": 1.2, "stepCost": 0.1, "costComplete": False})

    def test_findings_keep_the_latest_row_of_each_and_only_the_matchers_fields(self) -> None:
        rows = [{"unit": "u", "file": "f", "title": "t", "status": "open", "scenario": "long"},
                {"unit": "u", "file": "f", "title": "t", "status": "fixed"}, {"unit": "u"}, "junk"]
        self.assertEqual(bench.findings_of(rows), [{**dict.fromkeys(bench.FINDING), "unit": "u", "file": "f", "title": "t",
                                                    "status": "fixed"}])

    def test_the_runner_result_is_found_among_other_lines_and_a_failed_unit_fails(self) -> None:
        out = "starting\n" + json.dumps({"runId": "r", "outcomes": [], "failedUnits": ["core"], "agentSteps": []})
        got = bench.collect_runner(out, 0)
        self.assertEqual((got["ok"], got["runId"]), (False, "r"))
        self.assertIn("core", got["error"])
        self.assertFalse(bench.collect_runner("refused: no branch", 2)["ok"])

    def test_the_cost_is_the_harness_total_else_the_steps(self) -> None:
        self.assertEqual(bench.cost_of({"harness": {"cost": 2}, "stepCost": 1.0}), (2.0, "harness"))
        self.assertEqual(bench.cost_of({"harness": {"cost": None}, "stepCost": 1.0}), (1.0, "steps"))
        self.assertEqual(bench.cost_of({"harness": None, "stepCost": None}), (None, None))

    def test_a_claude_error_result_is_a_failure(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            out = json.dumps({"type": "result", "subtype": "error_max_turns", "is_error": True, "total_cost_usd": 0.3})
            got = bench.collect_workflow(out, 0, Path(d), {"history": 0, "runs": 0})
        self.assertFalse(got["ok"])
        self.assertIn("error_max_turns", got["error"])
        self.assertEqual(got["harness"]["cost"], 0.3)


if __name__ == "__main__":
    unittest.main()
