"""The run commands (`run.py`'s `main`, `discipline run build|review|stop|resume|deliver|doctor`; docs/SPEC.md
§6.9 "The run commands"), against real temporary repositories (`test_team.Repo`) with the fake runner, through
the CLI as people and harnesses call it: a foreground build end to end; a detached run in a session of its own,
stopped (its agents' and commands' processes ended, resumable, its `kind: run` line written) and resumed to its
end; each budget kind stopping the run with its reason; the refusals (a USD budget with a runner that can't
report cost, the usage guard with another runner than Claude Code, argument errors), each one line and a
non-zero exit; `run deliver` after a delivery that waited; `run doctor` listing what the runner refuses."""
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_run_build import CLEAN, USAGE, RunRepo, builds  # noqa: E402
from test_team import DISCIPLINE, clean_env  # noqa: E402
from discipline import run, run_review, runners, runs, worktrees  # noqa: E402
from discipline.graph import Node  # noqa: E402

REVIEWS = {"reviewer": [CLEAN] * 6}


class NoCostRunner(runners.FakeRunner):
    """The fake runner, declaring it can't report cost (a runner a USD budget is refused with)."""
    name = "fake-nocost"
    capabilities = runners.Capabilities(schema=True, read_only=True, resume=True, tokens=True, cost=False)


runners.register(NoCostRunner)


def wait_for(check, timeout: float = 60.0, what: str = "a condition"):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        got = check()
        if got:
            return got
        time.sleep(0.05)
    raise AssertionError(f"timed out waiting for {what}")


def gone(pid: int) -> bool:
    return worktrees.process_start(pid) == ""


class RunCliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        patcher = mock.patch.dict(os.environ, {runners.FAKE_ENV: "1"})
        patcher.start()
        self.addCleanup(patcher.stop)

    def repo(self, **kw) -> RunRepo:
        r = RunRepo(**kw)
        self.addCleanup(r.close)
        return r

    def script(self, value: dict) -> str:
        path = self.tmp / f"script-{time.time_ns()}.json"
        path.write_text(json.dumps(value))
        return str(path)

    def cli(self, r: RunRepo, *args: str, script: dict | None = None, timeout: float = 300) -> subprocess.CompletedProcess:
        env = {**clean_env(), runners.FAKE_ENV: "1"}
        if script is not None:
            env[runners.FAKE_SCRIPT_ENV] = self.script(script)
        return subprocess.run([DISCIPLINE, "run", *args], cwd=r.root, capture_output=True, text=True, env=env,
                              timeout=timeout)

    def json_of(self, p: subprocess.CompletedProcess, code: int = 0) -> dict:
        """The run's result; `code` its exit: 0 with nothing left to do, run.WORK_LEFT when it stopped with work
        left (docs/SPEC.md §6.9; docs/decisions/2027-01-01-a-foreground-run-exits-3-when-it-stopped-with-work-left.md)."""
        self.assertEqual(p.returncode, code, p.stderr + p.stdout)
        return json.loads(p.stdout.strip().splitlines()[-1])

    def one_line_refusal(self, p: subprocess.CompletedProcess, code: int = 1) -> str:
        self.assertEqual(p.returncode, code, p.stdout + p.stderr)
        self.assertEqual(p.stdout, "")
        lines = p.stderr.strip().splitlines()
        self.assertEqual(len(lines), 1, p.stderr)
        return lines[0]

    def run_lines(self, r: RunRepo, run_id: str) -> list[dict]:
        """The runs-log lines of run `run_id`, from the target's checkout or, when it was kept, its worktree."""
        out = []
        for where in (r.root, r.root / ".discipline" / "worktrees" / run_id):
            path = where / ".claude/review/runs.jsonl"
            if path.is_file():
                out += [x for x in map(json.loads, path.read_text().splitlines()) if x.get("dagRun") == run_id]
        return out

    # ---- a foreground run, end to end ----------------------------------------------------------------

    def test_run_build_foreground_builds_reviews_commits_delivers_and_records(self):
        r = self.repo()
        script = {"builder": [*builds("invoicing/01"), *builds("invoicing/02")], **REVIEWS}
        out = self.json_of(self.cli(r, "build", "--foreground", "--json", script=script))
        self.assertEqual((out["committed"], out["stopped"]), (["invoicing/01", "invoicing/02"], "nothing left to build"))
        self.assertEqual(r.log("-1"), [f"Record run {out['runId']}"])
        self.assertIn("Numbers", r.log("-5"))
        self.assertTrue((r.root / "src/billing/numbers.py").is_file())
        line = self.run_lines(r, out["runId"])
        self.assertEqual(len(line), 1, line)
        self.assertNotIn(run.INTERRUPTED, line[0])
        info = runs.Run.open(r.root, out["runId"]).info()
        self.assertEqual(info["target"], "main", "the target defaults to the current branch")
        # Without --json: the reason and the next step, in words.
        again = self.cli(r, "build", "--foreground", script={})
        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertRegex(again.stdout, r"^run \S+: nothing left to build\nnext: nothing: every task that can be built is built\n")

    def test_the_target_defaults_to_the_delivery_target_setting_before_the_current_branch(self):
        """docs/SPEC.md §6.9 "The `delivery:` settings": `delivery.target` is the branch delivered to; `--target`
        overrides it, and the current branch is the target only when neither names one."""
        r = self.repo()
        project = r.read_config("project")
        project["delivery"] = {"target": "develop"}
        r.write_config("project", project)
        r.commit("deliver to develop")
        r.git("branch", "develop")
        main = r.git("rev-parse", "main").strip()
        out = self.json_of(self.cli(r, "build", "--max", "1", "--foreground", "--json",
                                    script={"builder": builds("invoicing/01"), **REVIEWS}), run.WORK_LEFT)
        self.assertEqual(out["committed"], ["invoicing/01"])
        self.assertEqual(runs.Run.open(r.root, out["runId"]).info()["target"], "develop")
        self.assertIn("Numbers", r.git("log", "--format=%s", "develop"))
        self.assertEqual(r.git("rev-parse", "main").strip(), main, "the checked-out branch isn't delivered to")
        explicit = self.json_of(self.cli(r, "build", "--target", "main", "--max", "1", "--foreground", "--json",
                                         script={"builder": builds("invoicing/01"), **REVIEWS}), run.WORK_LEFT)
        self.assertEqual(explicit["committed"], ["invoicing/01"], "main hadn't had invoicing/01 delivered")
        self.assertEqual(runs.Run.open(r.root, explicit["runId"]).info()["target"], "main", "--target wins")
        project["delivery"] = {"target": "nope"}
        r.write_config("project", project)
        r.commit("deliver to a branch that isn't there")
        self.assertIn("no branch 'nope'", self.one_line_refusal(self.cli(r, "build", "--foreground"), 1))

    def test_run_build_with_proposals_builds_only_their_tasks_and_records_the_scope(self):
        """Task dag-runner/13 (the proposal's §3.1): `run build --proposal P` builds only P's tasks (the fake
        builder has steps for invoicing's alone: a shipping task picked would fail the run), records the scope in
        run.json and `run status` shows it; shipping's task stays ready for a later run."""
        r = self.repo()
        r.write("docs/proposals/shipping.md", (r.root / "docs/proposals/invoicing.md").read_text().replace("Invoicing", "Shipping"))
        r.ok("tasks", "new", "Rates", "--proposal", "shipping", "--owns", "src/shipping/", "tests/shipping/")
        r.commit("shipping")
        script = {"builder": [*builds("invoicing/01"), *builds("invoicing/02")], **REVIEWS}
        out = self.json_of(self.cli(r, "build", "--proposal", "docs/proposals/invoicing.md", "invoicing", "--foreground",
                                    "--json", script=script))
        self.assertEqual((out["committed"], out["stopped"]), (["invoicing/01", "invoicing/02"], "nothing left to build"))
        self.assertEqual(r.status("shipping/01"), "ready")
        self.assertFalse((r.root / "src/shipping").exists())
        plans = [n["inputs"]["argvs"][0] for e in runs.Run.open(r.root, out["runId"]).events() if e["event"] == "added"
                 for n in e.get("nodes") or [] if str(n.get("id", "")).startswith("plan:")]
        self.assertTrue(plans)
        self.assertTrue(all(a[a.index("--proposal"):][:2] == ["--proposal", "invoicing"] for a in plans), plans)
        info = runs.Run.open(r.root, out["runId"]).info()
        self.assertEqual(info["scope"]["proposals"], ["invoicing"], "the names once each, as the run's scope")
        status = subprocess.run([DISCIPLINE, "run", "status", out["runId"], "--json"], cwd=r.root, capture_output=True,
                                text=True, env=clean_env())
        self.assertEqual(json.loads(status.stdout)["scope"]["proposals"], ["invoicing"], status.stderr)
        listed = subprocess.run([DISCIPLINE, "run", "status"], cwd=r.root, capture_output=True, text=True, env=clean_env())
        self.assertIn("build, proposals invoicing", listed.stdout)
        # Unscoped, the next run builds shipping's task.
        again = self.json_of(self.cli(r, "build", "--foreground", "--json",
                                      script={"builder": builds("shipping/01", **{"src/shipping/rates.py": "rate = 1\n",
                                                                                   "tests/shipping/test_rates.py": "def test(): pass\n"}),
                                              **REVIEWS}))
        self.assertEqual(again["committed"], ["shipping/01"])
        self.assertNotIn("proposals", runs.Run.open(r.root, again["runId"]).info()["scope"])

    def test_run_review_foreground_reviews_the_units_it_is_given(self):
        r = self.repo()
        out = self.json_of(self.cli(r, "review", "--units", "billing", "--foreground", "--json", script=REVIEWS))
        self.assertEqual(out["reviewed"], ["billing"])
        self.assertEqual(runs.Run.open(r.root, out["runId"]).info()["scope"]["units"], ["billing"])

    # ---- the exit of a foreground run (docs/SPEC.md §6.9; docs/decisions/2027-01-01-a-foreground-run-exits-3-when-it-stopped-with-work-left.md)

    def test_a_foreground_run_exits_0_with_nothing_left_3_at_its_task_limit_and_1_when_refused(self):
        r = self.repo()
        limited = self.cli(r, "build", "--max", "1", "--foreground", script={"builder": builds("invoicing/01"), **REVIEWS})
        self.assertEqual(limited.returncode, run.WORK_LEFT, limited.stderr + limited.stdout)
        self.assertRegex(limited.stdout, r"^run \S+: task limit reached \(1\)\nnext: start another run for the rest\n")
        rest = self.json_of(self.cli(r, "build", "--foreground", "--json", script={"builder": builds("invoicing/02"), **REVIEWS}))
        self.assertEqual((rest["committed"], rest["stopped"]), (["invoicing/02"], "nothing left to build"))
        self.assertIs(rest["nothingLeft"], True)
        nothing = self.cli(r, "build", "--foreground", script={})
        self.assertEqual(nothing.returncode, 0, nothing.stderr)
        self.one_line_refusal(self.cli(r, "build", "--target", "nope", "--foreground"), 1)
        self.assertEqual(self.cli(r, "review", "--foreground", script=REVIEWS).returncode, 0, "nothing stale left to review")

    def test_a_build_whose_remaining_task_waits_on_a_task_outside_its_proposals_exits_3(self):
        """Task dag-runner/18 (docs/decisions/2027-01-01-a-foreground-build-whose-remaining-tasks-all-wait-exits-3.md):
        `--proposal invoicing` builds invoicing/01; invoicing/02 depends on shipping/01, outside the run, so the last
        plan had nothing ready but a task waiting: work left, exit 3, not the 0 of nothing left."""
        r = self.repo()
        r.write("docs/proposals/shipping.md", (r.root / "docs/proposals/invoicing.md").read_text().replace("Invoicing", "Shipping"))
        r.ok("tasks", "new", "Rates", "--proposal", "shipping", "--owns", "src/shipping/", "tests/shipping/")
        pages = next((r.root / "docs/tasks").glob("invoicing/02-*.md"))
        pages.write_text(pages.read_text().replace("depends-on: []", "depends-on: [shipping/01]", 1))
        self.assertIn("depends-on: [shipping/01]", pages.read_text())
        r.commit("invoicing/02 waits on shipping/01")
        out = self.json_of(self.cli(r, "build", "--proposal", "invoicing", "--foreground", "--json",
                                    script={"builder": builds("invoicing/01"), **REVIEWS}), run.WORK_LEFT)
        self.assertEqual(out["committed"], ["invoicing/01"])
        self.assertTrue(out["stopped"].startswith("nothing ready"), out["stopped"])
        self.assertIn("invoicing/02", json.dumps(out["waiting"]))
        self.assertEqual(r.status("invoicing/02"), "ready")
        self.assertEqual(self.cli(r, "build", "--proposal", "invoicing", "--foreground", script={}).returncode, run.WORK_LEFT,
                         "still waiting: still work left")

    def test_a_task_limit_equal_to_the_tasks_left_exits_0_with_nothing_left(self):
        """Regression (task dag-runner/16): the run that builds the last ready task with `--max 1` ended with
        nothing left, so it exits 0 and says so, not 'task limit reached' with exit 3."""
        r = self.repo()
        self.assertEqual(self.cli(r, "build", "--max", "1", "--foreground",
                                  script={"builder": builds("invoicing/01"), **REVIEWS}).returncode, run.WORK_LEFT)
        last = self.json_of(self.cli(r, "build", "--max", "1", "--foreground", "--json",
                                     script={"builder": builds("invoicing/02"), **REVIEWS}))
        self.assertEqual((last["committed"], last["stopped"]), (["invoicing/02"], "nothing left to build"))
        self.assertIs(last["nothingLeft"], True)

    def test_a_budget_stop_exits_3(self):
        r = self.repo()
        p = self.cli(r, "build", "--foreground", "--budget", "steps=2",
                     script={"builder": [*builds("invoicing/01"), *builds("invoicing/02")], **REVIEWS})
        self.assertEqual(p.returncode, run.WORK_LEFT, p.stderr + p.stdout)
        self.assertIn("the step budget (2) is spent", p.stdout)

    # ---- detached, stopped, resumed -------------------------------------------------------------------

    def test_a_detached_run_runs_in_its_own_session_stop_ends_it_and_its_children_and_resume_finishes_it(self):
        """The gate of the first task blocks (until a file exists) so the run is caught mid-node: `run stop` ends
        the gate's process and the run's, leaves the node to run again, records the stop with its `kind: run`
        line; `run resume` runs only what didn't finish (no builder again) and delivers."""
        go, pid_file = self.tmp / "go", self.tmp / "gate.pid"
        r = self.repo(gate=f"echo $$ > {pid_file}; test -f {go} || exec sleep 120")
        started = self.cli(r, "build", "--max", "1", script={"builder": builds("invoicing/01")})
        self.assertEqual(started.returncode, 0, started.stderr)
        m = re.match(r"run (\S+) started \(pid (\d+), in a session of its own\)\n", started.stdout)
        self.assertIsNotNone(m, started.stdout)
        run_id, pid = m.group(1), int(m.group(2))
        self.assertIn(f"stop it with `discipline run stop {run_id}`", started.stdout)
        # docs/proposals/dag-runner.md §3.1: a start prints the run id and `discipline run status <id>` (the old
        # "no `run status`" expectation held only before task dag-runner/10 built the command).
        self.assertIn(f"follow it with `discipline run status {run_id}`", started.stdout)
        self.assertEqual(os.getsid(pid), pid, "the run leads a session of its own")
        self.assertNotEqual(os.getsid(pid), os.getsid(0))
        self.assertEqual(runs.Run.open(r.root, run_id).info()["pid"], pid)
        gate = int(wait_for(lambda: pid_file.is_file() and pid_file.read_text().strip(), what="the gate to start"))
        self.assertFalse(gone(gate))

        stop = self.cli(r, "stop", run_id)
        self.assertEqual(stop.returncode, 0, stop.stderr)
        self.assertIn(f"resume it with `discipline run resume {run_id}`", stop.stdout)
        self.assertTrue(gone(pid), "the run's process ended")
        wait_for(lambda: gone(gate), 10, "the gate's process to end")
        rec = runs.Run.open(r.root, run_id)
        last = rec.last_event()
        self.assertEqual((last["event"], last["done"], last["resumable"]), ("run-stopped", False, True))
        self.assertEqual(last["reason"], "stopped by `discipline run stop`")
        stopped = [e["node"] for e in rec.events() if e["event"] == "node-stopped"]
        self.assertEqual(len(stopped), 1, stopped)
        self.assertEqual(worktrees.claims(r.root), [], "its claims are released")
        line = self.run_lines(r, run_id)
        self.assertEqual(len(line), 1, line)
        self.assertEqual((line[0][run.INTERRUPTED], line[0]["stopped"], line[0]["totals"]["agents"]),
                         (True, "stopped by `discipline run stop`", 1))
        self.assertIn(f"run {run_id} stopped", (rec.folder / run.OUTPUT).read_text())
        # Stopping it again, or a run that isn't there, is refused in a line.
        self.assertIn("is not running", self.one_line_refusal(self.cli(r, "stop", run_id)))

        go.write_text("")
        # `--max 1` of two tasks: the task limit, work left (exit 3; was 0 before the decision above).
        resumed = self.json_of(self.cli(r, "resume", run_id, "--foreground", "--json", script=REVIEWS), run.WORK_LEFT)
        self.assertEqual(resumed["committed"], ["invoicing/01"])
        self.assertEqual(r.status("invoicing/01"), "built")
        self.assertIn("Numbers", r.log("-3"))
        counts: dict[str, int] = {}
        for e in rec.events():
            if e["event"] == "started":
                counts[e["node"]] = counts.get(e["node"], 0) + 1
        self.assertEqual(counts["build:invoicing/01"], 1, "the builder that finished is not run again")
        self.assertEqual(counts[stopped[0]], 2, "the stopped node runs again")
        self.assertTrue(rec.last_event()["done"])
        line = self.run_lines(r, run_id)
        self.assertEqual(len(line), 1, line)
        self.assertNotIn(run.INTERRUPTED, line[0], "the resumed run's record replaces the stop's line")
        self.assertIn("has ended", self.one_line_refusal(self.cli(r, "resume", run_id)))
        self.assertIn("has ended", self.one_line_refusal(self.cli(r, "stop", run_id)))

    # ---- budgets ------------------------------------------------------------------------------------

    def budgeted(self, budget: str) -> dict:
        r = self.repo()
        script = {"builder": [*builds("invoicing/01"), *builds("invoicing/02")], **REVIEWS}
        out = self.json_of(self.cli(r, "build", "--foreground", "--json", "--budget", budget, script=script), run.WORK_LEFT)
        self.assertEqual(out["next"], "start another run, with a larger budget if the work needs one")
        line = self.run_lines(r, out["runId"])
        self.assertEqual(len(line), 1, "a run stopped by its budget is recorded")
        self.assertTrue(line[0]["stopped"].startswith(out["budget"]), line[0])
        return out

    def test_a_step_budget_stops_the_run_with_its_reason(self):
        out = self.budgeted("steps=2")
        self.assertTrue(out["stopped"].startswith("the step budget (2) is spent"), out["stopped"])

    def test_a_time_budget_stops_the_run_with_its_reason(self):
        out = self.budgeted("minutes=0.0001")
        self.assertTrue(out["stopped"].startswith("the time budget (0.0001 minutes) is spent"), out["stopped"])

    def test_a_cost_budget_stops_the_run_with_its_reason(self):
        out = self.budgeted("usd=0.01")
        self.assertTrue(out["stopped"].startswith("the cost budget ($0.01) is spent"), out["stopped"])
        self.assertEqual([x["label"] for x in out["steps"]], ["build:invoicing/01"], "the first builder's $0.042 spends it")

    def test_a_usd_budget_is_refused_for_a_runner_that_can_t_report_cost(self):
        r = self.repo(runners={"default": {"runner": "fake-nocost"}})
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()) as out:
            code = run.main(["build", "--foreground", "--budget", "usd=1"], cwd=r.root)
        self.assertEqual(code, 1)
        self.assertEqual(out.getvalue(), "")
        self.assertEqual(err.getvalue().count("\n"), 1, err.getvalue())
        self.assertIn("a USD budget needs runners that report cost: fake-nocost does not", err.getvalue())
        self.assertEqual(runs.list_runs(r.root), [], "nothing is made")
        # The other budgets need no cost.
        with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(run.preflight("build", r.root, {"budget": {"steps": 3}})["builder"].runner, "fake-nocost")

    def test_the_usage_guard_is_refused_with_another_runner_than_claude_code(self):
        r = self.repo()
        line = self.one_line_refusal(self.cli(r, "build", "--stop-at", "90", "--foreground"))
        self.assertIn("the usage guard (--stop-at, --stop-at-5h) reads Claude Code's usage snapshot", line)
        self.assertIn("fake", line)
        self.assertIn("fake", self.one_line_refusal(self.cli(r, "review", "--stop-at-5h", "80")))
        self.assertEqual(runs.list_runs(r.root), [])

    # ---- deliver ------------------------------------------------------------------------------------

    def test_run_deliver_delivers_what_waited(self):
        """The person's uncommitted change to a file the run changes makes git refuse the fast-forward: the
        delivery waits, the run's worktree and branch are kept; once the change is put away, `run deliver`
        delivers and removes them."""
        r = self.repo()
        edit = {**{"src/billing/numbers.py": "numbers = 1\n", "tests/billing/test_numbers.py": "def test(): pass\n"},
                "src/billing/invoice.py": "total = 1\n"}
        r.write("src/billing/invoice.py", "total = 'mine, uncommitted'\n")
        head = r.git("rev-parse", "main").strip()
        out = self.json_of(self.cli(r, "build", "--max", "1", "--foreground", "--json",
                                    script={"builder": builds("invoicing/01", **edit), **REVIEWS}), run.WORK_LEFT)
        run_id = out["runId"]
        self.assertEqual(out["committed"], ["invoicing/01"])
        self.assertIn("waiting", [d["state"] for d in out["delivered"]])
        self.assertEqual(r.git("rev-parse", "main").strip(), head, "main is untouched")
        self.assertFalse(out["worktree"]["removed"])
        refused = self.one_line_refusal(self.cli(r, "deliver", run_id))
        self.assertIn("not delivered (waiting)", refused)
        r.git("checkout", "--", "src/billing/invoice.py")
        d = self.cli(r, "deliver", run_id)
        self.assertEqual(d.returncode, 0, d.stderr)
        self.assertIn(f"run {run_id} delivered to main", d.stdout)
        self.assertIn("its worktree and branch are removed", d.stdout)
        self.assertIn("Numbers", r.log("-3"))
        self.assertEqual((r.root / "src/billing/invoice.py").read_text(), "total = 1\n")
        self.assertFalse((r.root / ".discipline" / "worktrees" / run_id).exists())
        self.assertEqual(r.git("branch", "--list", "discipline/run/*").strip(), "")

    # ---- doctor -------------------------------------------------------------------------------------

    def doctor_script(self, r: RunRepo, write: dict) -> dict:
        head = r.git("rev-parse", "HEAD").strip()
        return {"builder": [{"answer": {"probe": "schema", "word": run.PROBE_WORD}, "usage": USAGE}, write,
                            {"answer": {"probe": "shell", "output": head}, "usage": USAGE}],
                "reviewer": [{"answer": {"probe": "read-only", "content": run.PROBE_WORD}, "usage": USAGE}]}

    def test_run_doctor_lists_a_capability_the_runner_refuses(self):
        r = self.repo()
        script = self.doctor_script(r, {"deny": {"tool": "Write", "input": {"file_path": run.PROBE_FILE}}})
        p = self.cli(r, "doctor", script=script)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("fake (roles: builder,", p.stdout)
        self.assertRegex(p.stdout, r"PROBLEM +write \(builder\): refused \(permission-denied: .*Write")
        self.assertRegex(p.stdout, r"ok +schema \(builder\)")
        self.assertRegex(p.stdout, r"ok +shell \(builder\)")
        self.assertRegex(p.stdout, r"ok +read-only \(reviewer\)")
        self.assertIn("1 problem\n", p.stdout)
        self.assertEqual(r.git("worktree", "list").count("\n"), 1, "the throwaway worktrees are gone")

    def test_run_doctor_says_what_was_refused_when_the_runner_answers_after_a_denial(self):
        # A denial worked around, then answered, ends ok (docs/assumptions/dag-runner.md#a93); doctor still names the refusal.
        r = self.repo()
        script = self.doctor_script(r, {"deny": {"tool": "Write", "input": {"file_path": run.PROBE_FILE}},
                                        "answer": {"probe": "write"}, "usage": USAGE})
        script["builder"][2] = {"deny": {"tool": "Bash", "input": {"command": "git rev-parse HEAD"}},
                                "answer": {"probe": "shell", "output": "?"}, "usage": USAGE}
        p = self.cli(r, "doctor", script=script)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertRegex(p.stdout, r"PROBLEM +write \(builder\): refused \(.*permission denied: Write.*doctor-probe")
        self.assertRegex(p.stdout, r"PROBLEM +shell \(builder\): refused \(.*permission denied: Bash")
        self.assertNotIn("wrote no file", p.stdout)
        self.assertIn("2 problems\n", p.stdout)

    def test_run_doctor_passes_a_runner_that_does_what_its_roles_need(self):
        r = self.repo()
        script = self.doctor_script(r, {"edit": {run.PROBE_FILE: run.PROBE_WORD + "\n"}})
        script["builder"].insert(2, {"answer": {"probe": "write"}, "usage": USAGE})
        p = self.cli(r, "doctor", "--json", script=script)
        found = self.json_of(p)
        self.assertEqual([(e["runner"], e["problems"]) for e in found], [("fake", [])])
        self.assertEqual([x["probe"] for x in found[0]["results"]], ["schema", "write", "shell", "read-only"])

    def test_run_doctor_says_when_a_runner_reports_no_cost_it_declares(self):
        r = self.repo()
        script = self.doctor_script(r, {"edit": {run.PROBE_FILE: run.PROBE_WORD}})
        script["builder"].insert(2, {"answer": {"probe": "write"}})
        for steps in script.values():
            for s in steps:
                s.pop("usage", None)
        p = self.cli(r, "doctor", "--runner", "fake", script=script)
        self.assertEqual(p.returncode, 1)
        self.assertIn("it declares cost reporting but reported none", p.stdout)
        self.assertIn("it declares tokens reporting but reported none", p.stdout)

    # ---- argument errors ----------------------------------------------------------------------------

    def test_argument_errors_and_refusals_are_one_line_with_a_non_zero_exit(self):
        r = self.repo()
        for args, code, words in (
                ((), 2, "required"),
                (("build", "--budget", "steps=x"), 2, "must be a whole number"),
                (("build", "--budget", "usd=0"), 2, "more than 0"),
                (("build", "--budget", "hours=2"), 2, "steps=N,minutes=M,usd=X"),
                (("build", "--budget", "steps=1,steps=2"), 2, "twice"),
                (("review", "--max-units", "0"), 2, "more than 0"),
                (("build", "--nope"), 2, "unrecognized"),
                (("build", "--json"), 1, "--json needs --foreground"),
                # `--proposal` was refused as not built yet until task dag-runner/13 built it: now only a name
                # that is no proposal on the target is.
                (("build", "--proposal", "nope"), 1, "--proposal nope: no proposal docs/proposals/nope.md on main"),
                (("build", "--proposal", "invoicing", "TEMPLATE.md"), 1, "--proposal TEMPLATE.md: no proposal"),
                (("build", "--target", "nope", "--foreground"), 1, "no branch 'nope'"),
                (("stop", "20990101-000000-abcd"), 1, "no run"),
                (("resume", "../x"), 1, "no run"),
                (("deliver", "nope"), 1, "no run"),
                (("doctor", "--runner", "nope"), 1, "no runner named 'nope'")):
            with self.subTest(args=args):
                self.assertIn(words, self.one_line_refusal(self.cli(r, *args), code))
        self.assertEqual(runs.list_runs(r.root), [])

    def test_parse_budget(self):
        self.assertEqual(run.parse_budget("steps=3, minutes=1.5 ,usd=2"), {"steps": 3, "minutes": 1.5, "usd": 2.0})
        self.assertEqual(run.parse_budget("usd=0.25"), {"usd": 0.25})
        for bad in ("", "steps", "steps=", "steps=1.5", "minutes=-1", "usd=nan", "usd=inf", "steps=0", "a=1", "steps=1,,usd=1"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                run.parse_budget(bad)


class NothingLeftTest(unittest.TestCase):
    """`run.nothing_left`, the foreground exit's rule, over the results' fields (never their messages)."""

    def test_a_build_has_nothing_left_only_when_its_last_plan_said_so_and_nothing_waits(self):
        done = {"stopped": "nothing left to build", "nothingLeft": True, "failures": [], "delivered": []}
        self.assertTrue(run.nothing_left("build", done))
        self.assertTrue(run.nothing_left("build", {**done, "stopped": "nothing ready: every remaining task waits"}))
        for extra in ({"nothingLeft": False}, {"nothingLeft": None}, {"budget": "the step budget (2) is spent"},
                      {"awaitingApproval": ["p/01"]}, {"approvedUncommitted": ["p/01"]}, {"reviewHeld": ["p/01"]},
                      {"reviewPending": ["p/01"]}, {"deliveryWaits": "a local change"}, {"failures": [{"id": "p/01"}]},
                      {"waiting": [{"id": "p/02", "reason": "waits for q/01"}]}):
            self.assertFalse(run.nothing_left("build", {**done, **extra}), extra)
        self.assertFalse(run.nothing_left("build", {"stopped": "nothing left to build"}), "the message alone says nothing")
        self.assertFalse(run.nothing_left("build", {"stopped": "task limit reached (1)", "failures": []}))
        self.assertFalse(run.nothing_left("build", None))

    def test_a_review_has_nothing_left_when_it_ran_to_its_end_with_no_stale_unit_left(self):
        complete = {"reviewed": ["a"], "failedUnits": [], "partialUnits": [], "remainingUnits": 0, "recordOk": True,
                    "gate": {"passing": True}}
        self.assertTrue(run.nothing_left("review", complete))
        self.assertTrue(run.nothing_left("review", {**complete, "gate": {"passing": None}}), "no gate ran")
        self.assertTrue(run.nothing_left("review", {"clean": True, "remainingUnits": 0}))
        for extra in ({"remainingUnits": 2}, {"failedUnits": ["a"]}, {"partialUnits": ["a"]}, {"stoppedForQuota": True},
                      {"budget": "the step budget (2) is spent"}, {"stopped": "the step budget (2) is spent: the review stops"},
                      {"aborted": True, "reason": "the plan step failed"}, {"recordOk": False}, {"gate": {"passing": False}}):
            self.assertFalse(run.nothing_left("review", {**complete, **extra}), extra)


class StoppedLinesTest(unittest.TestCase):
    """The lines a stop writes and a resume removes, over a runs log with other runs' lines and a torn line."""

    def test_drop_removes_only_the_stopped_run_s_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run(["git", "init", "-q", str(root)], check=True, env=clean_env())
            wt = root / "wt"
            (wt / ".claude/review").mkdir(parents=True)
            rec = runs.Run.create(root, time.time(), scope={"pipeline": "build"}, worktree=str(wt))
            log = wt / ".claude/review/runs.jsonl"
            other = {"run": "build-other", "loop": "build", "dagRun": "x"}
            log.write_text(json.dumps(other) + "\n{torn\n")
            graph = runs.replay(rec.events())
            self.assertTrue(run.write_stopped_lines(rec, graph, "stopped by a test"))
            self.assertTrue(run.write_stopped_lines(rec, graph, "stopped again"), "written once")
            rows = log.read_text().splitlines()
            self.assertEqual(len(rows), 3)
            mine = json.loads(rows[2])
            self.assertEqual((mine["dagRun"], mine[run.INTERRUPTED], mine["stopped"]), (rec.id, True, "stopped by a test"))
            self.assertEqual(run.drop_stopped_lines(rec), 1)
            self.assertEqual(log.read_text().splitlines(), [json.dumps(other), "{torn"])
            self.assertEqual(run.drop_stopped_lines(rec), 0)

    STEP = {"role": "builder", "label": "build:invoicing/01", "model": "default", "promptHash": "0f" * 32,
            "inputs": {"task": "invoicing/01"}, "result": "finished", "started": 1765211000123, "seconds": 2.0,
            "tokens": 10, "cost": 0.5, "billing": "unknown"}

    def graph_of(self, *nodes):
        return SimpleNamespace(nodes={n.id: n for n in nodes})

    def agent(self, node_id: str, role: str, stage: str = "", **step):
        return Node(id=node_id, kind="agent", inputs={"role": role, **({"stage": stage} if stage else {}),
                                                         **({"refs": {"unit": "billing"}} if role == "reviewer" else {})},
                    state="done", result={"answer": {}, "step": {**self.STEP, "role": role, "label": node_id, **step}})

    @staticmethod
    def record(wrote: bool = True):
        return Node(id="record", kind="command", inputs={"argvs": [["review", "record", "o.json"], ["review", "mark"]]},
                    state="done" if wrote else "failed", result={"ok": wrote, "output": "recorded 2\n" if wrote else "boom"})

    def test_the_review_and_a_stop_read_review_record_s_line_with_one_regex(self):
        """Review finding delta1#1: `Review.run` and `wrote_review_record` agree on whether `review record` wrote
        the review's lines, as they share one regex; a count on its own line counts, anything else doesn't."""
        self.assertIs(run_review.RECORDED, run.RECORDED)
        for output, wrote in (("recorded 2\n", True), ("x\nrecorded 12  \nmarked", True), ("recorded\n", False),
                              ("recorded two", False), ("not recorded 2", False), ("", False)):
            node = Node(id="record", kind="command", inputs={"argvs": [["review", "record", "o.json"]]}, state="done",
                        result={"ok": True, "output": output})
            self.assertEqual(run.wrote_review_record(node), wrote, output)
            self.assertEqual(bool(run.RECORDED.search(output)), wrote, output)

    def make_run(self, root: Path, pipeline: str):
        subprocess.run(["git", "init", "-q", str(root)], check=True, env=clean_env())
        return runs.Run.create(root, time.time(), scope={"pipeline": pipeline}, worktree=str(root / "wt"))

    def test_a_stopped_build_leaves_out_the_review_steps_its_review_recorded(self):
        """Review finding records#3: a build stopped after its batch review recorded doesn't log that review's
        steps again (`review record` did), as the build's own record (`run_lines`) doesn't; a review stopped
        before its record logged nothing, so its steps are the build's to log."""
        with tempfile.TemporaryDirectory() as tmp:
            rec = self.make_run(Path(tmp), "build")
            builder = Node(id="build:invoicing/01", kind="agent", inputs={"role": "builder"}, task="invoicing/01", state="done",
                           result={"answer": {}, "step": dict(self.STEP)})
            recorded = [self.agent("review:billing", "reviewer", run_review.STAGE), self.agent("verify:billing", "skeptic", run_review.STAGE)]
            graph = self.graph_of(builder, *recorded, self.record(), self.agent("review:billing#2", "reviewer", run_review.STAGE))
            row, *steps = run.stopped_lines(rec, graph, "stopped by a test")
            self.assertEqual([s["label"] for s in steps], ["build:invoicing/01", "review:billing#2"])
            self.assertEqual((row["agents"], row["totals"]["agents"], row["totals"]["cost"], row["tasks"]), (2, 2, 1.0, ["invoicing/01"]))
            self.assertEqual((row[run.INTERRUPTED], row["stopped"]), (True, "stopped by a test"))
            # The build's own record builds the same line, without the stop, and stamped when it is written: the
            # clock ticks between the two calls (it did, a millisecond, and failed the gate once), so `finished`
            # differs and is not compared.
            ticks = iter(range(row["finished"] + 1, row["finished"] + 100))
            with mock.patch("discipline.review.now_ms", lambda: next(ticks)):
                built, *_ = run.run_lines(rec, graph, "build", row["started"], ["invoicing/01"], 0, "")
            self.assertGreater(built["finished"], row["finished"])
            self.assertEqual({k: v for k, v in built.items() if k not in ("stopped", "repairs", "finished")},
                             {k: v for k, v in row.items() if k not in ("stopped", "repairs", "finished", run.INTERRUPTED)})
            # A record step whose `review record` failed logged nothing: its review's steps are the build's.
            row, *steps = run.stopped_lines(rec, self.graph_of(*recorded, self.record(wrote=False)), "stopped")
            self.assertEqual([s["label"] for s in steps], ["review:billing", "verify:billing"])

    def test_a_review_run_stopped_after_its_record_writes_no_second_line(self):
        """Review finding records#3: the review run's record step wrote its line (no `dagRun` in it), so a stop
        after it writes nothing; stopped before it, the stop writes the run's line."""
        with tempfile.TemporaryDirectory() as tmp:
            rec = self.make_run(Path(tmp), "review")
            (Path(tmp) / "wt/.claude/review").mkdir(parents=True)
            reviewer = self.agent("review:billing", "reviewer", run_review.STAGE)
            self.assertEqual(run.stopped_lines(rec, self.graph_of(reviewer, self.record()), "stopped"), [])
            self.assertTrue(run.write_stopped_lines(rec, self.graph_of(reviewer, self.record()), "stopped"))
            self.assertFalse((Path(tmp) / "wt/.claude/review/runs.jsonl").exists())
            row, *steps = run.stopped_lines(rec, self.graph_of(reviewer), "stopped")
            self.assertEqual((row["loop"], row["units"], [s["label"] for s in steps]), ("review", ["billing"], ["review:billing"]))


if __name__ == "__main__":
    unittest.main()
