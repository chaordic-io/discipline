"""`discipline run status [RUN] [--watch] [--json]` (`runstatus.py`; docs/proposals/dag-runner.md §3.1, §3.8;
docs/SPEC.md §6.9 "Run status and the ETA"): the list and the one-run view from crafted run folders (running,
stopped with a reason, crashed, a waiting delivery, a stall), the `--json` shape, and `--watch` redrawing on
a new event. Real git repositories in temporary folders (`test_team.Repo`, E5); the run's process and its
CPU samples are passed in, so nothing waits."""
import io
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import unittest
from argparse import Namespace
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from discipline import run as runmod, runs, runstatus  # noqa: E402
from test_forge import FakeForge  # noqa: E402
from test_team import Repo, clean_env  # noqa: E402

NOW = 1_798_761_600.0  # 2027-01-01 00:00:00 UTC
NO_CPU = {"sampler": lambda pid: {pid: 1.0}, "sleep": lambda s: None}


def node(node_id, kind="command", role="", task="", idle=None):
    d = {"id": node_id, "kind": kind, "inputs": {"role": role} if role else {"argv": ["x"]}, "resources": ["**"],
         "parents": []}
    if task:
        d["task"] = task
    if idle is not None:
        d["idle"] = idle
    return d


class StatusTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = mock.patch.dict(os.environ, clean_env(), clear=True)
        cls.env.start()
        cls.repo = Repo()

    @classmethod
    def tearDownClass(cls):
        cls.repo.close()
        cls.env.stop()

    def setUp(self):
        shutil.rmtree(self.repo.root / runs.RUNS, ignore_errors=True)

    def make(self, events, created=NOW - 600, scope=None, **info):
        run = runs.Run.create(self.repo.root, created, scope=scope or {"pipeline": "build", "maxTasks": 2},
                              target="main", pid=os.getpid(),
                              settings={"runners": {"builder": {"runner": "fake", "model": None}}})
        run.update(branch=runstatus.worktrees.branch_of(run.id), **info)
        for e in events:
            run.append(e)
        return run

    def building(self, extra=()):
        """plan done, a builder running since NOW - 100 (last heartbeat NOW - 30), a commit waiting."""
        return [{"event": "added", "at": NOW - 590, "nodes": [node("plan:1")], "edges": []},
                {"event": "started", "at": NOW - 590, "node": "plan:1", "snapshot": ""},
                {"event": "finished", "at": NOW - 580, "node": "plan:1", "state": "done", "result": {"ok": True}, "duration": 10},
                {"event": "added", "at": NOW - 100, "nodes": [{**node("build:t/01", "agent", "builder", "t/01"), "parents": ["plan:1"]}],
                 "edges": []},
                {"event": "started", "at": NOW - 100, "node": "build:t/01", "snapshot": ""},
                {"event": "heartbeat", "at": NOW - 30, "node": "build:t/01"},
                {"event": "added", "at": NOW - 100, "nodes": [{**node("commit:1", "commit"), "parents": ["build:t/01"]}],
                 "edges": []},
                *extra]

    # ---- one run ----------------------------------------------------------------------------------------

    def test_a_running_run(self):
        run = self.make(self.building())
        v = runstatus.view(run, NOW, alive=True, **NO_CPU)
        self.assertEqual(v["state"], "running")
        self.assertEqual({n["id"]: n["state"] for n in v["nodes"]},
                         {"plan:1": "done", "build:t/01": "running", "commit:1": "waiting"})
        self.assertEqual(v["progress"], {"done": 1, "known": 3})
        self.assertEqual(v["elapsed"], 600.0)
        build = next(n for n in v["nodes"] if n["id"] == "build:t/01")
        self.assertEqual((build["started"], build["lastActivity"], build["idleFor"], build["seconds"]),
                         (NOW - 100, NOW - 30, 30.0, 100.0))
        self.assertEqual((build["role"], build["task"]), ("builder", "t/01"))
        self.assertEqual(v["stalls"], [])
        self.assertIsNone(v["stopped"])
        self.assertIsNone(v["delivery"])
        self.assertTrue(v["eta"]["lowerBound"], "no batch has closed: a lower bound")
        text = runstatus.run_text(v, NOW)
        self.assertIn(f"run {run.id}: running, build, maxTasks 2 -> main", text)
        self.assertIn("progress: 1 of 3 nodes done (1 done, 1 running, 1 waiting)", text)
        self.assertIn("ETA: ", text)
        self.assertIn("lower bound", text)
        self.assertRegex(text, r"running +build:t/01 +builder, started 100 s ago, last activity 30 s ago")

    def test_cost_so_far_from_the_finished_nodes(self):
        run = self.make(self.building([
            {"event": "finished", "at": NOW - 10, "node": "build:t/01", "state": "done", "result": {}, "duration": 90,
             "cost": 0.25, "tokens": {"input": 1000, "output": 200}}]))
        v = runstatus.view(run, NOW, alive=True, **NO_CPU)
        self.assertEqual((v["cost"], v["tokens"]), (0.25, 1200))
        self.assertIn("cost so far: $0.25 (1,200 tokens)", runstatus.run_text(v, NOW))
        bare = runstatus.view(self.make(self.building()), NOW, alive=True, **NO_CPU)
        self.assertEqual((bare["cost"], bare["tokens"]), (None, None))
        self.assertIn("cost so far: –", runstatus.run_text(bare, NOW))

    def test_a_run_stopped_with_a_reason(self):
        run = self.make(self.building([
            {"event": "node-stopped", "at": NOW - 5, "node": "build:t/01", "reason": "stopped by `discipline run stop`"},
            {"event": "run-stopped", "at": NOW - 5, "reason": "stopped by `discipline run stop`", "done": False,
             "resumable": True, "next": "resume it with `discipline run resume X`"}]))
        v = runstatus.view(run, NOW, alive=False, **NO_CPU)
        self.assertEqual(v["state"], "stopped")
        self.assertEqual(v["stopped"], {"reason": "stopped by `discipline run stop`", "next": "resume it with `discipline run resume X`",
                                        "at": NOW - 5, "resumable": True, "kept": ""})
        self.assertEqual(next(n["state"] for n in v["nodes"] if n["id"] == "build:t/01"), "stopped")
        self.assertEqual(v["elapsed"], 595.0, "a stopped run's time ends at its stop")
        self.assertIsNone(v["eta"], "no ETA for a run that isn't running")
        text = runstatus.run_text(v, NOW)
        self.assertIn("stopped: stopped by `discipline run stop`", text)
        self.assertIn("next: resume it with `discipline run resume X`", text)

    def test_a_run_whose_process_is_gone_without_a_stop(self):
        run = self.make(self.building())
        v = runstatus.view(run, NOW, alive=False, **NO_CPU)
        self.assertEqual(v["state"], "stopped")
        self.assertEqual(v["stopped"]["reason"], runstatus.CRASHED)
        self.assertEqual(v["stopped"]["next"], f"resume it with `discipline run resume {run.id}`")
        self.assertEqual(next(n["state"] for n in v["nodes"] if n["id"] == "build:t/01"), "stopped")
        # Without `alive`: the run's pid is this test's process, not a discipline command.
        run.update(pid=2 ** 22 + 12345)
        self.assertEqual(runstatus.view(run, NOW, **NO_CPU)["state"], "stopped")

    def test_a_finished_run(self):
        run = self.make(self.building([
            {"event": "finished", "at": NOW - 10, "node": "build:t/01", "state": "failed", "result": {}, "reason": "exit 1"},
            {"event": "run-stopped", "at": NOW - 1, "reason": "nothing left to build", "next": "nothing", "done": True,
             "kept": "it has uncommitted work"}]))
        v = runstatus.view(run, NOW, alive=False, **NO_CPU)
        self.assertEqual(v["state"], "finished")
        self.assertEqual(v["counts"], {"done": 1, "running": 0, "waiting": 0, "failed": 1, "blocked": 1, "stopped": 0})
        text = runstatus.run_text(v, NOW)
        self.assertIn("ended: nothing left to build", text)
        self.assertIn("its worktree is kept: it has uncommitted work", text)
        self.assertRegex(text, r"failed +build:t/01 +builder, 90 s, exit 1")
        self.assertRegex(text, r"blocked +commit:1 +after build:t/01, which failed")

    def test_a_waiting_delivery(self):
        deliver = [{"event": "added", "at": NOW - 9, "nodes": [{**node("deliver:commit:1", "deliver")}], "edges": []},
                   {"event": "started", "at": NOW - 9, "node": "deliver:commit:1", "snapshot": ""},
                   {"event": "finished", "at": NOW - 8, "node": "deliver:commit:1", "state": "done",
                    "result": {"state": "waiting", "reason": "main has uncommitted changes that the merge would overwrite"}}]
        run = self.make(deliver)
        v = runstatus.view(run, NOW, alive=True, **NO_CPU)
        self.assertEqual(v["delivery"], {"state": "waiting", "reason": "main has uncommitted changes that the merge would overwrite",
                                         "next": f"deliver with `discipline run deliver {run.id}`"})
        self.assertIn(f"deliver with `discipline run deliver {run.id}`", runstatus.run_text(v, NOW))
        self.assertIn(f"delivery waiting: deliver with `discipline run deliver {run.id}`", runstatus.list_text([v]))
        # Delivered by hand since: the target has the run's branch.
        self.repo.git("branch", runstatus.worktrees.branch_of(run.id), "main")
        try:
            self.assertIsNone(runstatus.view(run, NOW, alive=True, **NO_CPU)["delivery"])
        finally:
            self.repo.git("branch", "-D", runstatus.worktrees.branch_of(run.id))

    def test_a_waiting_delivery_delivered_by_hand_after_its_branch_went(self):
        """records#1: `run deliver` delivers, then `worktrees.finish` removes the run's branch; run.json's
        `delivery` (written by `worktrees.deliver`) says it delivered, so nothing waits any more."""
        now = time.time() - 5  # the deliver node waited a few seconds before `run deliver` (which notes the real time)
        run = self.make([{"event": "added", "at": now - 1, "nodes": [node("deliver:commit:1", "deliver")], "edges": []},
                         {"event": "started", "at": now - 1, "node": "deliver:commit:1", "snapshot": ""},
                         {"event": "finished", "at": now, "node": "deliver:commit:1", "state": "done",
                          "result": {"state": "waiting", "reason": "main has uncommitted changes"}}], created=now - 600)
        self.assertEqual(runstatus.view(run, now, alive=False, **NO_CPU)["delivery"]["state"], "waiting")
        branch = runstatus.worktrees.branch_of(run.id)
        self.repo.git("branch", branch, "main")
        self.assertEqual(runstatus.worktrees.deliver(self.repo.root, run.id, "main")["state"], "delivered")
        self.assertTrue(runstatus.worktrees.finish(self.repo.root, run.id, "main")["removed"])
        self.assertEqual(subprocess.run(["git", "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}"], cwd=self.repo.root,
                                        capture_output=True).returncode, 1, "the branch is gone")
        v = runstatus.view(run, time.time(), alive=False, **NO_CPU)
        self.assertIsNone(v["delivery"])
        self.assertNotIn("delivery waiting", runstatus.list_text([v]))

    def test_the_later_of_the_deliver_node_and_run_json_delivery(self):
        events = [{"event": "added", "at": NOW - 9, "nodes": [node("deliver:commit:1", "deliver")], "edges": []},
                  {"event": "started", "at": NOW - 9, "node": "deliver:commit:1", "snapshot": ""},
                  {"event": "finished", "at": NOW - 8, "node": "deliver:commit:1", "state": "done",
                   "result": {"state": "waiting", "reason": "the node's reason"}}]
        def iso(t):
            return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))
        # An older note (before the node's result) doesn't win; a later one does.
        run = self.make(events, delivery={"state": "delivered", "at": iso(NOW - 100)})
        self.assertEqual(runstatus.view(run, NOW, alive=False, **NO_CPU)["delivery"]["reason"], "the node's reason")
        run.update(delivery={"state": "waiting", "reason": "a later try by hand", "at": iso(NOW - 2)})
        self.assertEqual(runstatus.view(run, NOW, alive=False, **NO_CPU)["delivery"]["reason"], "a later try by hand")
        run.update(delivery={"state": "delivered", "at": "not a time"})
        self.assertEqual(runstatus.view(run, NOW, alive=False, **NO_CPU)["delivery"]["reason"], "the node's reason")

    def test_iso_seconds(self):
        self.assertEqual(runstatus.iso_seconds("1970-01-01T00:01:00Z"), 60.0)
        self.assertEqual(runstatus.iso_seconds("1970-01-01T00:01:00"), 60.0)
        self.assertEqual(runstatus.iso_seconds("1970-01-01T01:01:00+01:00"), 60.0)
        for bad in ("", "soon", None, 5, "2026-13-01T00:00:00Z"):
            self.assertIsNone(runstatus.iso_seconds(bad), bad)

    def test_a_delivery_that_stopped_names_what_conflicted(self):
        run = self.make([{"event": "added", "at": NOW - 9, "nodes": [node("deliver:commit:1", "deliver")], "edges": []},
                         {"event": "started", "at": NOW - 9, "node": "deliver:commit:1", "snapshot": ""},
                         {"event": "finished", "at": NOW - 8, "node": "deliver:commit:1", "state": "failed",
                          "result": {"state": "stopped", "reason": "the merge conflicts in src/a.py"}}])
        d = runstatus.view(run, NOW, alive=True, **NO_CPU)["delivery"]
        self.assertEqual((d["state"], d["reason"]), ("stopped", "the merge conflicts in src/a.py"))
        self.assertIn(f"`discipline run deliver {run.id}`", d["next"])

    def test_a_delivered_run_says_nothing_of_delivery(self):
        run = self.make([{"event": "added", "at": NOW - 9, "nodes": [node("deliver:commit:1", "deliver")], "edges": []},
                         {"event": "started", "at": NOW - 9, "node": "deliver:commit:1", "snapshot": ""},
                         {"event": "finished", "at": NOW - 8, "node": "deliver:commit:1", "state": "done",
                          "result": {"state": "delivered", "how": "fast-forward"}}])
        self.assertIsNone(runstatus.view(run, NOW, alive=True, **NO_CPU)["delivery"])

    def test_the_gates_of_a_delivery_by_rebase(self):
        """docs/SPEC.md §6.9, `integrate: rebase`: each rebased commit's gate time in `run status`, from the deliver
        nodes' results (a landing's too), one that stopped with its failing commit last, and run.json's `delivery`
        for a `run deliver` by hand; one already listed isn't listed twice, and a delivery without gates is left out."""
        gates = [{"commit": "a" * 40, "was": "1" * 40, "subject": "first", "seconds": 4.0, "verified": "gate"},
                 {"commit": "b" * 40, "was": "2" * 40, "subject": "second", "seconds": 0.5, "verified": "gate (cached)"}]
        delivered = {"state": "delivered", "how": "rebase", "commit": "b" * 40, "target": "main", "gates": gates,
                     "gateSeconds": 4.5, "rewrites": []}
        stopped = {"state": "stopped", "how": "rebase", "commit": "", "target": "main", "reason": "the gate fails",
                   "gates": [{**gates[0], "commit": "c" * 40, "seconds": 7.5, "verified": "failed"}]}
        events = []
        for i, (name, result) in enumerate([("deliver:commit:1", {"state": "delivered", "how": "fast-forward"}),
                                            ("deliver:commit:2", delivered), ("deliver:commit:3", stopped)]):
            events += [{"event": "added", "at": NOW - 50 + i, "nodes": [node(name, "deliver")], "edges": []},
                       {"event": "started", "at": NOW - 50 + i, "node": name, "snapshot": ""},
                       {"event": "finished", "at": NOW - 49 + i, "node": name,
                        "state": "done" if result["state"] == "delivered" else "failed", "result": result}]
        run = self.make(events, delivery={**stopped, "at": "2027-01-01T00:00:00Z"})
        v = runstatus.view(run, NOW, alive=False, **NO_CPU)
        self.assertEqual([(g["node"], g["state"], g["gateSeconds"]) for g in v["gates"]],
                         [("deliver:commit:2", "delivered", 4.5), ("deliver:commit:3", "stopped", 7.5)])
        self.assertEqual(v["gates"][0]["gates"][1], {"commit": "b" * 40, "subject": "second", "seconds": 0.5,
                                                     "verified": "gate (cached)"})
        text = runstatus.run_text(v, NOW)
        self.assertIn("gated delivery deliver:commit:2: delivered (rebase) to main: 2 commits gated in 4.5 s", text)
        self.assertIn("  aaaaaaaaaaaa  4 s  gate  first", text)
        self.assertIn("  bbbbbbbbbbbb  0.5 s  gate (cached)  second", text)
        self.assertIn("gated delivery deliver:commit:3: stopped (rebase) to main: 1 commit gated in 7.5 s", text)
        self.assertIn("    last gated delivery: stopped (rebase) to main: 1 commit gated in 7.5 s", runstatus.list_text([v]))
        self.assertEqual(runstatus.summary(v)["gates"], v["gates"])
        # a delivery by hand later: only run.json has it; its sum read from the gates when missing
        run.update(delivery={**delivered, "commit": "d" * 40, "gateSeconds": None, "at": "2027-01-01T00:00:00Z"})
        v = runstatus.view(run, NOW, alive=False, **NO_CPU)
        self.assertEqual([(g["node"], g["commit"][:1], g["gateSeconds"]) for g in v["gates"]],
                         [("deliver:commit:2", "b", 4.5), ("deliver:commit:3", "", 7.5), ("", "d", 4.5)])
        self.assertIn("gated delivery: delivered (rebase) to main: 2 commits gated in 4.5 s", runstatus.run_text(v, NOW))
        # torn or odd records: nothing raised, only gates that are objects listed
        bad = self.make([{"event": "added", "at": NOW - 9, "nodes": [node("deliver:commit:1", "deliver")], "edges": []},
                         {"event": "finished", "at": NOW - 8, "node": "deliver:commit:1", "state": "done",
                          "result": {"state": "delivered", "gates": [None, 5], "gateSeconds": "x"}}],
                        delivery={"gates": [{"seconds": "slow"}]})
        v = runstatus.view(bad, NOW, alive=False, **NO_CPU)
        self.assertEqual(len(v["gates"]), 1)
        self.assertEqual(v["gates"][0]["gateSeconds"], 0.0)
        self.assertIn("  ? s", runstatus.run_text(v, NOW))
        plain = runstatus.view(self.make(self.building()), NOW, alive=True, **NO_CPU)
        self.assertEqual(plain["gates"], [])
        self.assertNotIn("gated", runstatus.run_text(plain, NOW) + runstatus.list_text([plain]))

    def test_a_stall(self):
        events = self.building()
        events[3]["nodes"][0]["idle"] = 60  # the builder's idle limit: a minute; its last event was 30 s ago
        run = self.make(events)
        samples = iter([{1: 5.0}, {1: 5.0}])
        slept = []
        v = runstatus.view(run, NOW + 40, alive=True, sampler=lambda pid: next(samples), sleep=slept.append)
        self.assertEqual([s["node"] for s in v["stalls"]], ["build:t/01"])
        self.assertEqual((v["stalls"][0]["idleFor"], v["stalls"][0]["idleLimit"]), (70.0, 60.0))
        self.assertEqual(slept, [runstatus.SAMPLE_GAP])
        self.assertIn("stalled: build:t/01: no event for 70 s (its idle limit is 60 s) and the run's processes gained no CPU time",
                      runstatus.run_text(v, NOW + 40))
        self.assertIn("stalled: build:t/01", runstatus.list_text([v]))
        busy = iter([{1: 5.0}, {1: 6.0}])
        self.assertEqual(runstatus.view(run, NOW + 40, alive=True, sampler=lambda pid: next(busy), sleep=lambda s: None)["stalls"], [],
                         "quiet, but its processes are at work (a long gate): not a stall")
        never = runstatus.view(run, NOW, alive=True, sampler=lambda pid: self.fail("sampled"), sleep=lambda s: self.fail("slept"))
        self.assertEqual(never["stalls"], [], "within its idle limit: no samples taken")

    def test_the_concurrency_seen(self):
        g = runs.replay([{"event": "added", "at": 0, "nodes": [node("a", "agent", "builder"), node("b", "agent", "builder"),
                                                                node("c")], "edges": []}])
        events = [{"event": "started", "node": "a"}, {"event": "started", "node": "b"}, {"event": "finished", "node": "a"},
                  {"event": "started", "node": "c"}, {"event": "finished", "node": "b"}]
        self.assertEqual(runstatus.concurrency(events, g, {}), {"agent": 2, "command": 1})
        self.assertEqual(runstatus.concurrency(events, g, {"concurrency": 3})["agent"], 3)

    def test_the_eta_reads_earlier_runs(self):
        earlier = [{"kind": "step", "run": "r1", "role": "builder", "label": "b", "seconds": 400.0, "inputs": {}}] * 5
        log = self.repo.root / runmod.RUNS_LOG
        before = log.read_text() if log.is_file() else None
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text("".join(json.dumps(r) + "\n" for r in earlier) + "torn{\n")
        try:
            commit_history = self.make([{"event": "added", "at": 0, "nodes": [node("commit:1", "commit")], "edges": []},
                                        *[{"event": "finished", "node": "commit:1", "state": "done", "duration": 20}] * 5])
            commit_history.append({"event": "run-stopped", "at": NOW - 900, "reason": "x", "done": True})
            run = self.make(self.building())
            v = runstatus.view(run, NOW, alive=True, **NO_CPU)
        finally:
            if before is None:
                log.unlink()
            else:
                log.write_text(before)
        # The builder: 400 s, 100 s of it spent; the commit after it: 20 s.
        self.assertEqual((v["eta"]["low"], v["eta"]["high"]), (320.0, 320.0))
        self.assertEqual(v["eta"]["thin"], [], "the builder's runner (fake) has no steps of its own: the role's five count")
        self.assertTrue(v["eta"]["lowerBound"])

    def test_the_run_worktrees_log_adds_only_its_own_lines(self):
        """Regression: equal lines of one log are steps of their own (they were counted once); a line the run's
        worktree's log shares with the primary's (the target's history) is counted once."""
        line = json.dumps({"kind": "step", "run": "r1", "role": "builder", "label": "b", "seconds": 10.0, "inputs": {}})
        extra = json.dumps({"kind": "step", "run": "r2", "role": "builder", "label": "b", "seconds": 30.0, "inputs": {}})
        log = self.repo.root / runmod.RUNS_LOG
        before = log.read_text() if log.is_file() else None
        wt = Path(self.repo.root) / ".discipline" / "runs" / "wt"
        (wt / runmod.RUNS_LOG).parent.mkdir(parents=True, exist_ok=True)
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text(f"{line}\n{line}\n")
        (wt / runmod.RUNS_LOG).write_text(f"{line}\n{line}\n{extra}\n")
        try:
            run = self.make([], worktree=str(wt))
            h = runstatus.history_for(run, self.repo.root)
        finally:
            if before is None:
                log.unlink()
            else:
                log.write_text(before)
        self.assertEqual(sorted(h.agents[("builder", "claude-code", "")]), [10.0, 10.0, 30.0])

    # ---- every run --------------------------------------------------------------------------------------

    def test_the_list(self):
        running = self.make(self.building())
        stopped = self.make([{"event": "run-stopped", "at": NOW - 5 * 86400, "reason": "the cost budget ($1) is spent",
                              "next": "start another run", "done": False}], created=NOW - 6 * 86400)
        recent = self.make([{"event": "run-stopped", "at": NOW - 3600, "reason": "nothing left to build", "done": True}],
                           created=NOW - 7200)
        old = self.make([{"event": "run-stopped", "at": NOW - 2 * 86400, "reason": "nothing left to build", "done": True}],
                        created=NOW - 3 * 86400)
        alive = {running.id}
        views = runstatus.every_run(self.repo.root, NOW, alive=lambda info: info.get("id") in alive, **NO_CPU)
        self.assertEqual({v["id"] for v in views}, {running.id, stopped.id, recent.id}, "a run that ended over a day ago is left out")
        self.assertNotIn(old.id, [v["id"] for v in views])
        text = runstatus.list_text(views)
        self.assertRegex(text, rf"{running.id}  running  build, maxTasks 2 -> main  1/3 nodes done  elapsed 10 min  cost –  ETA ")
        self.assertIn("stopped: the cost budget ($1) is spent", text)
        self.assertIn("ended: nothing left to build", text)
        self.assertEqual(runstatus.list_text([]), "no runs (running, stopped, or finished in the last day)\n")
        everything = runstatus.every_run(self.repo.root, NOW, alive=lambda info: False, listed_only=False, **NO_CPU)
        self.assertEqual(len(everything), 4)

    def test_the_json_shape(self):
        run = self.make(self.building())
        out = io.StringIO()
        with mock.patch.object(runstatus.runmod, "running", return_value=True), \
                mock.patch.object(runstatus, "default_sampler", lambda pid: {}):
            self.assertEqual(runstatus.cmd_status(Namespace(run=run.id, watch=False, json=True), self.repo.root, out), 0)
            one = json.loads(out.getvalue())
            out = io.StringIO()
            self.assertEqual(runstatus.cmd_status(Namespace(run="", watch=False, json=True), self.repo.root, out), 0)
            every = json.loads(out.getvalue())
        self.assertEqual(sorted(one), sorted(["shape", "id", "pipeline", "scope", "state", "pid", "target", "branch", "worktree",
                                              "created", "elapsed", "progress", "counts", "cost", "tokens", "eta", "nodes",
                                              "stalls", "delivery", "gates", "request", "stopped"]))
        # `gates` added by docs/SPEC.md §6.9 (a rebase's per-commit gate time), `request` by §6.9 "Delivery as a
        # pull or merge request" (node-worktrees-and-delivery task 04); a new key keeps SHAPE
        self.assertEqual(one["shape"], runstatus.SHAPE)
        self.assertEqual(sorted(one["nodes"][0]), sorted(["id", "kind", "state", "role", "task", "started", "finished", "seconds",
                                                          "lastActivity", "idleFor", "idleLimit", "reason", "cost", "tokens"]))
        self.assertEqual(sorted(one["eta"]), ["expected", "high", "low", "lowerBound", "thin", "unestimated", "why"])
        self.assertEqual(sorted(every), ["runs", "shape"])
        self.assertEqual(sorted(every["runs"][0]), sorted(runstatus.SUMMARY_KEYS))
        self.assertEqual(every["runs"][0]["id"], run.id)

    # ---- a pull or merge request (`delivery.via: pr`; docs/SPEC.md §6.9 "Delivery as a pull or merge request") --

    REQUEST = {"state": "delivered", "how": "pull request", "forge": "github", "number": 3, "url": "https://github.com/o/r/pull/3",
               "branch": "discipline/run/x", "target": "main", "ready": True, "at": "2027-01-01T00:00:00Z",
               "request": {"forge": "github", "number": 3, "url": "https://github.com/o/r/pull/3", "state": "open", "draft": False,
                           "checks": "pending", "autoMerge": False, "mergeable": "blocked"}}

    def finished(self):
        return self.building([{"event": "run-stopped", "at": NOW - 10, "reason": "delivered as pull request #3", "done": True,
                               "next": "a person reviews and merges the request"}])

    def test_the_request_as_recorded_and_as_the_forge_has_it_now(self):
        run = self.make(self.finished(), request=self.REQUEST)
        v = runstatus.view(run, NOW, alive=False, **NO_CPU)
        self.assertEqual(v["request"], {"forge": "github", "number": 3, "url": "https://github.com/o/r/pull/3",
                                        "branch": "discipline/run/x", "target": "main", "state": "open", "draft": False,
                                        "checks": "pending", "autoMerge": False, "live": False, "reason": ""})
        self.assertIn("pull request #3 (open, checks pending) https://github.com/o/r/pull/3 (as recorded)", runstatus.run_text(v, NOW))
        self.assertIn("    pull request #3 (open, checks pending) https://github.com/o/r/pull/3 (as recorded)",
                      runstatus.list_text([v]))
        # Read now, through `gh pr view`: merged since.
        fake = FakeForge().start()
        self.addCleanup(fake.close)
        fake.set(requests=[{"number": 3, "head": "discipline/run/x", "base": "main", "title": "t", "body": "b", "draft": False,
                            "state": "merged", "url": "https://github.com/o/r/pull/3", "auto": ["--merge"]}])
        v = runstatus.view(run, NOW, alive=False, live=True, **NO_CPU)
        self.assertEqual((v["request"]["state"], v["request"]["live"], v["request"]["autoMerge"]), ("merged", True, True))
        self.assertEqual(fake.calls()[-1]["args"][:3], ["pr", "view", "3"])
        self.assertIn("pull request #3 (merged) https://github.com/o/r/pull/3\n", runstatus.run_text(v, NOW))
        out = io.StringIO()
        self.assertEqual(runstatus.cmd_status(Namespace(run=run.id, watch=False, json=True), self.repo.root, out), 0)
        self.assertEqual(json.loads(out.getvalue())["request"]["state"], "merged", "one run's status reads it live")
        # The list and the report read only what was recorded: no forge call per run.
        calls = len(fake.calls())
        runstatus.every_run(self.repo.root, NOW, alive=lambda info: False, **NO_CPU)
        [row] = runstatus.report_rows(self.repo.root, NOW)
        self.assertEqual(len(fake.calls()), calls)
        self.assertIn("; pull request #3 open", row["outcome"])

    def test_a_request_whose_state_can_t_be_read_keeps_the_recorded_one(self):
        run = self.make(self.finished(), request={**self.REQUEST, "forge": "gitlab", "how": "merge request",
                                                  "request": {**self.REQUEST["request"], "forge": "gitlab"}})
        fake = FakeForge().start()
        self.addCleanup(fake.close)
        fake.set(failOn=["mr view"])
        v = runstatus.view(run, NOW, alive=False, live=True, **NO_CPU)
        self.assertEqual((v["request"]["state"], v["request"]["live"]), ("open", False))
        self.assertIn("`glab mr view` failed: HTTP 401", v["request"]["reason"])
        self.assertIn("merge request !3 (open, checks pending) https://github.com/o/r/pull/3 (as recorded; its state now could "
                      "not be read", runstatus.run_text(v, NOW))

    def test_a_request_that_stopped_and_a_run_without_one(self):
        run = self.make(self.finished(), request={"state": "stopped", "forge": "github", "number": None,
                                                  "reason": "could not push discipline/run/x: rejected"})
        v = runstatus.view(run, NOW, alive=False, live=True, **NO_CPU)
        self.assertEqual(v["request"]["state"], "stopped")
        self.assertIn("request stopped: could not push discipline/run/x: rejected", runstatus.run_text(v, NOW))
        self.assertIn("; request stopped", runstatus.report_rows(self.repo.root, NOW)[0]["outcome"])
        plain = self.make(self.finished())
        self.assertIsNone(runstatus.view(plain, NOW, alive=False, **NO_CPU)["request"])
        text = runstatus.run_text(runstatus.view(plain, NOW, alive=False, **NO_CPU), NOW)
        self.assertNotIn("request stopped", text)
        self.assertNotIn("pull request #3 (", text)

    # ---- the command and --watch ------------------------------------------------------------------------

    def test_through_discipline_run(self):
        run = self.make(self.building())
        p = subprocess.run([sys.executable, "-m", "discipline", "run", "status"], cwd=self.repo.root, capture_output=True,
                           text=True, env={**clean_env(), "PYTHONPATH": str(Path(runmod.__file__).parents[1])})
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn(f"{run.id}  stopped", p.stdout, "its pid is no discipline command: its process is gone")
        one = subprocess.run([sys.executable, "-m", "discipline", "run", "status", run.id, "--json"], cwd=self.repo.root,
                             capture_output=True, text=True, env={**clean_env(), "PYTHONPATH": str(Path(runmod.__file__).parents[1])})
        self.assertEqual(json.loads(one.stdout)["id"], run.id)
        err = io.StringIO()
        with mock.patch("sys.stderr", err):
            self.assertEqual(runmod.main(["status", "no-such-run"], cwd=self.repo.root), 1)
        self.assertIn("no run no-such-run", err.getvalue())

    def test_watch_redraws_on_a_new_event(self):
        run = self.make(self.building())
        out = io.StringIO()
        done = threading.Event()
        code = []

        def go():
            code.append(runstatus.cmd_status(Namespace(run=run.id, watch=True, json=True), self.repo.root, out, poll=0.01,
                                             max_draws=2))
            done.set()
        with mock.patch.object(runstatus.runmod, "running", return_value=True):
            t = threading.Thread(target=go, daemon=True)
            t.start()
            deadline = time.monotonic() + 5
            while out.getvalue().count("\n") < 1 and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertEqual(out.getvalue().count("\n"), 1, "drawn once, then it waits")
            time.sleep(0.05)
            self.assertEqual(out.getvalue().count("\n"), 1, "no new event: no redraw")
            run.append({"event": "finished", "at": time.time(), "node": "build:t/01", "state": "done", "result": {}})
            self.assertTrue(done.wait(5), "redrawn on the new event")
        self.assertEqual(code, [0])
        first, second = [json.loads(x) for x in out.getvalue().splitlines()]
        self.assertEqual((first["progress"]["done"], second["progress"]["done"]), (1, 2))

    def test_a_one_run_watch_ends_when_the_run_is_not_running(self):
        run = self.make(self.building([{"event": "run-stopped", "at": NOW, "reason": "nothing left to build", "done": True}]))
        out = io.StringIO()
        self.assertEqual(runstatus.cmd_status(Namespace(run=run.id, watch=True, json=False), self.repo.root, out, poll=0.01), 0)
        self.assertIn("ended: nothing left to build", out.getvalue())

    def test_a_one_run_watch_sees_a_process_that_died(self):
        """records#2: no event and no run.json write when the process dies; the watch still redraws, shows
        the run stopped and ends."""
        run = self.make(self.building())
        out = io.StringIO()
        done = threading.Event()
        alive = [True]

        def go():
            runstatus.cmd_status(Namespace(run=run.id, watch=True, json=True), self.repo.root, out, poll=0.01, max_draws=5)
            done.set()
        with mock.patch.object(runstatus.runmod, "running", side_effect=lambda _info: alive[0]):
            t = threading.Thread(target=go, daemon=True)
            t.start()
            deadline = time.monotonic() + 5
            while out.getvalue().count("\n") < 1 and time.monotonic() < deadline:
                time.sleep(0.01)
            time.sleep(0.05)
            self.assertEqual(out.getvalue().count("\n"), 1, "alive, no new event: no redraw")
            alive[0] = False
            self.assertTrue(done.wait(5), "the watch ends once the process is gone")
        draws = [json.loads(x) for x in out.getvalue().splitlines()]
        self.assertEqual([d["state"] for d in draws], ["running", "stopped"])

    def test_the_list_watch_picks_up_a_new_run(self):
        """records#4: the list form redraws when a run is made after it started, from no runs folder at all."""
        out = io.StringIO()
        done = threading.Event()

        def go():
            runstatus.cmd_status(Namespace(run="", watch=True, json=True), self.repo.root, out, poll=0.01, max_draws=2)
            done.set()
        self.assertFalse((self.repo.root / runs.RUNS).exists())
        with mock.patch.object(runstatus.runmod, "running", return_value=True):
            t = threading.Thread(target=go, daemon=True)
            t.start()
            deadline = time.monotonic() + 5
            while out.getvalue().count("\n") < 1 and time.monotonic() < deadline:
                time.sleep(0.01)
            time.sleep(0.05)
            self.assertEqual(out.getvalue().count("\n"), 1, "no runs, nothing new: one draw")
            run = self.make(self.building(), created=time.time() - 60)
            self.assertTrue(done.wait(5), "redrawn on the new run")
        first, second = [json.loads(x) for x in out.getvalue().splitlines()]
        self.assertEqual(first["runs"], [])
        self.assertEqual([r["id"] for r in second["runs"]], [run.id])

    def test_the_list_watch_redraws_when_a_listed_run_dies(self):
        run = self.make(self.building(), created=time.time() - 60)
        out = io.StringIO()
        done = threading.Event()
        alive = [True]

        def go():
            runstatus.cmd_status(Namespace(run="", watch=True, json=True), self.repo.root, out, poll=0.01, max_draws=2)
            done.set()
        with mock.patch.object(runstatus.runmod, "running", side_effect=lambda _info: alive[0]):
            t = threading.Thread(target=go, daemon=True)
            t.start()
            deadline = time.monotonic() + 5
            while out.getvalue().count("\n") < 1 and time.monotonic() < deadline:
                time.sleep(0.01)
            alive[0] = False
            self.assertTrue(done.wait(5), "redrawn once the process is gone")
        first, second = [json.loads(x) for x in out.getvalue().splitlines()]
        self.assertEqual(([r["state"] for r in first["runs"]], [r["state"] for r in second["runs"]]),
                         (["running"], ["stopped"]))
        self.assertEqual(second["runs"][0]["id"], run.id)

    def test_watch_ends_on_ctrl_c(self):
        def sleep(_):
            raise KeyboardInterrupt
        out = io.StringIO()
        self.assertEqual(runstatus.watch(lambda: ("x\n", True), lambda: [], out, sleep=sleep), 0)
        self.assertEqual(out.getvalue(), "x\n")


if __name__ == "__main__":
    unittest.main()
