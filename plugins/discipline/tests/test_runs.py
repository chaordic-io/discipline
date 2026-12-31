"""A run's state (docs/proposals/dag-runner.md §3.2 "State", "Resume", §5 "The graph"; docs/SPEC.md §6.9):
`.discipline/runs/<run>/` of the primary worktree also from a linked one, `run.json`, `events.jsonl` that
round-trips, prompts by hash, a resume from the log cut after every event and in the middle of every line
that reruns only the unfinished nodes, input-hash reuse, and listing runs. Real git repositories in
temporary folders (`test_team.Repo`, E5)."""
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from discipline import graph as g, runs  # noqa: E402
from discipline.graph import Graph, Node  # noqa: E402
from discipline.prompt import prompt_hash  # noqa: E402
from test_team import Repo, clean_env  # noqa: E402

BOUNDS = {"repair": 1, "delta": 2}
CONCURRENCY = {"agent": 2, "command": 2, "commit": 1}
NOW = 1_798_761_600.0  # 2027-01-01 00:00:00 UTC


class RunRepoTest(unittest.TestCase):
    """One repository for the class: each test makes its own runs in it."""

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


class StateTest(RunRepoTest):
    def test_run_json_and_the_first_event(self):
        run = runs.Run.create(self.repo.root, NOW, scope={"proposals": ["p"]}, target="main",
                              branch="discipline/run/x", worktree=".discipline/worktrees/x", pid=4242,
                              settings={"batch": 3})
        self.assertEqual(run.folder, self.repo.root / ".discipline" / "runs" / run.id)
        info = run.info()
        self.assertEqual({k: info[k] for k in ("scope", "target", "branch", "worktree", "pid", "settings")},
                         {"scope": {"proposals": ["p"]}, "target": "main", "branch": "discipline/run/x",
                          "worktree": ".discipline/worktrees/x", "pid": 4242, "settings": {"batch": 3}})
        self.assertEqual(run.events(), [{"event": "run-started", "at": NOW}])
        self.assertEqual(run.update(pid=7)["pid"], 7)
        self.assertEqual(runs.Run.open(self.repo.root, run.id).info()["pid"], 7)

    def test_run_ids_are_unique_and_sort_by_time(self):
        ids = [runs.Run.create(self.repo.root, NOW).id for _ in range(5)]
        later = runs.Run.create(self.repo.root, NOW + 1).id
        self.assertEqual(len(set(ids)), 5)
        for i in ids:
            self.assertRegex(i, r"^20270101-000000-[0-9a-f]{4}$")
        self.assertTrue(all(i < later for i in ids))
        self.assertRegex(later, r"^20270101-000001-")

    def test_unknown_runs_and_folders_outside_git(self):
        for bad in ("nope", "", "../x", ".hidden"):
            with self.assertRaises(runs.RunError):
                runs.Run.open(self.repo.root, bad)
        plain = Path(tempfile.mkdtemp())
        try:
            with self.assertRaisesRegex(runs.RunError, "not in a git repository"):
                runs.Run.create(plain, NOW)
            self.assertFalse((plain / ".discipline").exists())
        finally:
            shutil.rmtree(plain, ignore_errors=True)

    def test_a_linked_worktree_writes_to_the_primary_worktree(self):
        outside = Path(tempfile.mkdtemp())
        linked = outside / "linked"
        try:
            self.repo.git("worktree", "add", "-q", "-b", "other", str(linked))
            self.assertEqual(runs.primary_worktree(linked).resolve(), self.repo.root.resolve())
            run = runs.Run.create(linked, NOW, branch="other")
            self.assertEqual(run.folder.resolve(), (self.repo.root / ".discipline" / "runs" / run.id).resolve())
            # The run state lives in the primary worktree only; the linked one has just the committed pipeline
            # files (.discipline/pipelines/, written by init: docs/SPEC.md §6.9, proposal dag-runner §3.7).
            self.assertFalse((linked / ".discipline" / "runs").exists())
            self.assertEqual([r["id"] for r in runs.list_runs(self.repo.root)], [run.id])
            self.assertEqual(runs.Run.open(self.repo.root, run.id).info()["branch"], "other")
            self.assertEqual(runs.Run.open(linked, run.id).id, run.id)
        finally:
            self.repo.try_git("worktree", "remove", "--force", str(linked))
            shutil.rmtree(outside, ignore_errors=True)

    def test_events_round_trip(self):
        run = runs.Run.create(self.repo.root, NOW)
        graph = Graph(BOUNDS)
        run.add(graph, Node("plan", "command", {"cmd": ["build", "plan"]}, idle_limit=600.0, ceiling=3600.0,
                            retry={"attempts": 1}), NOW)
        run.add(graph, Node("build", "agent", {"role": "builder", "prompt": "abc"}, resources=("src/a.py",),
                            task="p/01"), NOW, after=["plan"])
        run.start(graph, "plan", NOW + 1, snapshot="tree1")
        run.heartbeat(graph, "plan", NOW + 2)
        run.finish(graph, "plan", NOW + 3, result={"tasks": ["p/01"], "ünïcode": "✓"}, tokens={"input": 10},
                   cost=0.25)
        run.stop(NOW + 4, "a budget limit", "raise --budget and run `discipline run resume <run>`")
        events = run.events()
        self.assertEqual([e["event"] for e in events],
                         ["run-started", "added", "added", "started", "heartbeat", "finished", "run-stopped"])
        self.assertEqual(events[2]["nodes"], [{"id": "build", "kind": "agent", "inputs": {"role": "builder", "prompt": "abc"},
                                               "resources": ["src/a.py"], "task": "p/01", "parents": ["plan"]}])
        self.assertEqual(events[3]["snapshot"], "tree1")
        finished = events[5]
        self.assertEqual((finished["duration"], finished["tokens"], finished["cost"], finished["result"]["ünïcode"]),
                         (2.0, {"input": 10}, 0.25, "✓"))
        self.assertEqual(events[6]["next"], "raise --budget and run `discipline run resume <run>`")
        for line in run.events_file.read_text(encoding="utf-8").splitlines():
            self.assertIsInstance(json.loads(line), dict)
        again = runs.Run.open(self.repo.root, run.id).resume(BOUNDS)
        self.assertEqual(again["plan"].spec(), graph["plan"].spec())
        self.assertEqual(again["plan"].result, graph["plan"].result)
        self.assertEqual(again["build"].state, "ready")
        self.assertEqual(again.edges(), graph.edges())

    def test_a_refused_change_records_nothing(self):
        run = runs.Run.create(self.repo.root, NOW)
        graph = Graph(BOUNDS)
        run.add(graph, Node("a", "command"), NOW)
        with self.assertRaises(g.GraphError):
            run.add(graph, Node("b", "command"), NOW, after=["missing"])
        run.start(graph, "a", NOW)
        with self.assertRaises(g.GraphError):
            run.finish(graph, "a", NOW, "failed", expansion=("unbounded", [Node("x", "agent")], []))
        self.assertEqual(graph["a"].state, "running")
        self.assertEqual([e["event"] for e in run.events()], ["run-started", "added", "started"])

    def test_prompts_by_hash(self):
        run = runs.Run.create(self.repo.root, NOW)
        text = "You are building task p/01.\nÜnïcode ✓\n"
        h = run.save_prompt(text)
        self.assertEqual(h, prompt_hash(text))
        self.assertEqual(run.save_prompt(text), h)
        self.assertEqual((run.folder / "prompts" / f"{h}.txt").read_bytes(), text.encode("utf-8"))
        self.assertEqual(run.prompt(h), text)
        self.assertIsNone(run.prompt("0" * 64))
        self.assertIsNone(run.prompt("../run.json"))

    def test_listing_runs(self):
        self.assertEqual(runs.list_runs(self.repo.root), [])
        first = runs.Run.create(self.repo.root, NOW, target="main")
        second = runs.Run.create(self.repo.root, NOW + 60, target="dev")
        second.stop(NOW + 61, "an incomplete review", "run `discipline run resume`")
        (runs.runs_dir(self.repo.root) / "broken").mkdir()
        listed = runs.list_runs(self.repo.root)
        self.assertEqual([r["id"] for r in listed], [first.id, second.id, "broken"])
        self.assertEqual(listed[0]["run"]["target"], "main")
        self.assertEqual(listed[0]["last"]["event"], "run-started")
        self.assertEqual(listed[1]["last"]["reason"], "an incomplete review")
        self.assertEqual((listed[2]["run"], listed[2]["last"]), ({}, None))


# ---- a deterministic run, for the crash tests -----------------------------------------------------

# Two tasks (p/02 depends on p/01), each built and verified; p/01's first verification fails and grows the
# one repair; two gates with the same inputs (the second reuses the first's result); a commit over the
# whole tree after all of them.
SETUP = [
    (Node("plan", "command", {"cmd": "build plan"}), []),
    (Node("build:01", "agent", {"role": "builder", "task": "p/01"}, resources=("src/a.py",), task="p/01"), ["plan"]),
    (Node("verify:01", "command", {"verify": "p/01"}, resources=("src/a.py",), task="p/01"), ["build:01"]),
    (Node("build:02", "agent", {"role": "builder", "task": "p/02"}, resources=("src/b.py",), task="p/02"), ["plan"]),
    (Node("verify:02", "command", {"verify": "p/02"}, resources=("src/b.py",), task="p/02"), ["build:02"]),
    (Node("gate1", "command", {"gate": "make check", "tree": "t"}), ["plan"]),
    (Node("gate2", "command", {"gate": "make check", "tree": "t"}), ["gate1"]),
]
COMMIT = (Node("commit", "commit", {"batch": 1}, resources=(g.WHOLE_TREE,)), ["verify:01", "verify:02", "gate2"])
DEPENDS = {"p/02": ["p/01"]}


def fresh(node: Node) -> Node:
    return Node.from_spec(node.spec())


def drive(run: runs.Run, graph: Graph, clock: list[float]) -> list[str]:
    """Run the scenario to its end from wherever `graph` is (the setup made where it is missing), with the
    same outcome for each node every time. The nodes started, in order."""
    for node, after in SETUP:
        if node.id not in graph:
            run.add(graph, fresh(node), clock[0], after=after)
    if "verify:01" not in graph.preds["build:02"]:
        run.link_all(graph, g.task_edges(graph, DEPENDS), clock[0])
    if "commit" not in graph:
        run.add(graph, fresh(COMMIT[0]), clock[0], after=COMMIT[1])
    started = []
    while True:
        for n in graph.ready(CONCURRENCY):
            clock[0] += 1
            if run.reuse(graph, n.id, clock[0]) is not None:
                continue
            if n.kind == "agent":
                run.save_prompt(f"prompt of {n.id}")
            run.start(graph, n.id, clock[0], snapshot=f"snap-{n.id}")
            started.append(n.id)
        running = graph.in_state("running")
        if not running:
            return started
        n = running[0]
        clock[0] += 1
        run.heartbeat(graph, n.id, clock[0])
        clock[0] += 1
        if n.id == "verify:01":
            run.finish(graph, n.id, clock[0], result={"passed": False}, expansion=(
                "repair", [Node("repair:01", "agent", {"role": "repairer"}, resources=("src/a.py",), task="p/01"),
                           Node("verify:01b", "command", {"verify": "p/01", "after": "repair"}, resources=("src/a.py",))],
                [("verify:01", "repair:01"), ("repair:01", "verify:01b"), ("verify:01b", "commit")]))
        else:
            run.finish(graph, n.id, clock[0], result={"passed": True, "node": n.id}, tokens=5, cost=0.01)


class ResumeTest(RunRepoTest):
    def full_run(self) -> tuple[runs.Run, Graph, list[str]]:
        run = runs.Run.create(self.repo.root, NOW)
        graph = Graph(BOUNDS)
        drive(run, graph, [NOW])
        return run, graph, run.events_file.read_text(encoding="utf-8").splitlines(keepends=True)

    def test_the_scenario(self):
        run, graph, _ = self.full_run()
        self.assertTrue(graph.finished())
        self.assertEqual({n.id: n.state for n in graph.nodes.values()},
                         {i: "done" for i in ["plan", "build:01", "verify:01", "build:02", "verify:02", "gate1",
                                              "gate2", "commit", "repair:01", "verify:01b"]})
        reused = [e for e in run.events() if e.get("reused")]
        self.assertEqual([(e["node"], e["reused"]) for e in reused], [("gate2", "gate1")])
        self.assertEqual(graph["gate2"].result, graph["gate1"].result)
        self.assertEqual(graph["build:02"].started_at > graph["verify:01"].finished_at, True)
        self.assertGreater(graph["commit"].started_at, graph["verify:01b"].finished_at)
        self.assertEqual(sorted(p.name for p in (run.folder / "prompts").iterdir()),
                         sorted(f"{prompt_hash(f'prompt of {i}')}.txt" for i in ("build:01", "build:02", "repair:01")))

    def test_a_crash_at_every_event(self):
        _, final, lines = self.full_run()
        cuts = [(k, "") for k in range(len(lines) + 1)] + [(k, lines[k][: len(lines[k]) // 2]) for k in range(len(lines))]
        for k, torn in cuts:
            with self.subTest(after_line=k, torn=bool(torn)):
                self.check_resume(lines[:k], torn, final)

    def check_resume(self, kept: list[str], torn: str, final: Graph) -> None:
        run = runs.Run.create(self.repo.root, NOW)
        run.events_file.write_text("".join(kept) + torn, encoding="utf-8")
        events = runs.read_events(run.events_file)
        self.assertEqual(len(events), len(kept), "a torn line is skipped")
        finished = {e["node"] for e in events if e["event"] == "finished"}
        unfinished = {e["node"]: e["snapshot"] for e in events if e["event"] == "started" and e["node"] not in finished}

        graph = run.resume(BOUNDS)
        self.assertEqual(len(graph.order()), len(graph.nodes))
        for node_id in finished:
            self.assertEqual((graph[node_id].state, graph[node_id].result), (final[node_id].state, final[node_id].result))
        for node_id, snapshot in unfinished.items():
            self.assertEqual((graph[node_id].state, graph[node_id].snapshot), ("ready", snapshot))
        self.assertEqual(graph.in_state("running", "stopped"), [])

        started = drive(run, graph, [NOW + 10_000])
        self.assertFalse(set(started) & finished, f"finished nodes ran again: {set(started) & finished}")
        self.assertEqual({n.id: (n.state, n.result) for n in graph.nodes.values()},
                         {n.id: (n.state, n.result) for n in final.nodes.values()})
        again = run.resume(BOUNDS)  # the log written after the resume reads back to the same end
        self.assertEqual({n.id: (n.state, n.result) for n in again.nodes.values()},
                         {n.id: (n.state, n.result) for n in final.nodes.values()})
        shutil.rmtree(run.folder)

    def test_a_stopped_node_runs_again(self):
        run = runs.Run.create(self.repo.root, NOW)
        graph = Graph(BOUNDS)
        run.add(graph, Node("a", "agent"), NOW)
        run.start(graph, "a", NOW, snapshot="s1")
        run.stop_node(graph, "a", NOW + 1, "run stop")
        run.stop(NOW + 1, "stopped by a person", "run `discipline run resume`")
        self.assertEqual(graph["a"].state, "stopped")
        again = run.resume(BOUNDS)
        self.assertEqual((again["a"].state, again["a"].snapshot), ("ready", "s1"))
        run.start(again, "a", NOW + 2, snapshot="s1")
        run.finish(again, "a", NOW + 3)
        resumed = run.resume(BOUNDS)
        self.assertEqual((resumed["a"].state, resumed["a"].attempts), ("done", 2))

    def test_recorded_growth_survives_other_bounds_or_none(self):
        # Regression (records#1): replay re-checked recorded growth against the bounds it was given, so
        # resuming with none or smaller ones dropped the repair and ran the failed verification again.
        run = runs.Run.create(self.repo.root, NOW)
        graph = Graph({"repair": 1})
        run.add(graph, Node("v", "command"), NOW)
        run.start(graph, "v", NOW)
        run.finish(graph, "v", NOW + 1, "failed", {"exit": 1}, expansion=("repair", [Node("fix", "agent")], []))
        run.start(graph, "fix", NOW + 2)
        run.finish(graph, "fix", NOW + 3, "done", {"ok": True})
        for bounds in ({"repair": 1}, None, {"repair": 0}, {}):
            with self.subTest(bounds=bounds):
                again = run.resume(bounds)
                self.assertEqual({n.id: n.state for n in again.nodes.values()}, {"v": "failed", "fix": "done"})
                self.assertEqual(again["fix"].result, {"ok": True})
                self.assertTrue(again.check_bounds)
        later = run.resume(None)  # the bounds given limit the growth after the resume
        with self.assertRaises(g.GraphError):
            later.grow("fix", "repair", [Node("fix2", "agent")])

    def test_lines_that_do_not_apply_are_skipped(self):
        run = runs.Run.create(self.repo.root, NOW)
        graph = Graph(BOUNDS)
        run.add(graph, Node("a", "command"), NOW)
        with open(run.events_file, "a", encoding="utf-8") as fh:
            fh.write('[1, 2]\n{"no": "event"}\n{"event": "finished", "node": "ghost"}\n{"event": "started", "node": "a"\n')
        run.append({"event": "heartbeat", "at": NOW, "node": "a"})
        self.assertEqual(run.events_file.read_text(encoding="utf-8").splitlines()[-1],
                         '{"at": %r, "event": "heartbeat", "node": "a"}' % NOW)
        self.assertEqual(run.resume(BOUNDS)["a"].state, "ready")


class ReuseTest(RunRepoTest):
    def test_a_node_with_a_finished_nodes_inputs_reuses_its_result(self):
        run = runs.Run.create(self.repo.root, NOW)
        graph = Graph()
        run.add(graph, Node("g1", "command", {"gate": "make check", "tree": "abc"}), NOW)
        run.add(graph, Node("g2", "command", {"tree": "abc", "gate": "make check"}), NOW)
        run.add(graph, Node("g3", "command", {"gate": "make check", "tree": "def"}), NOW)
        self.assertIsNone(run.reuse(graph, "g2", NOW))
        run.start(graph, "g1", NOW)
        run.finish(graph, "g1", NOW + 240, result={"passed": True})
        self.assertEqual(run.reuse(graph, "g2", NOW + 241).result, {"passed": True})
        self.assertIsNone(run.reuse(graph, "g3", NOW + 241))
        self.assertEqual(graph["g3"].state, "ready")
        last = run.events()[-1]
        self.assertEqual((last["node"], last["reused"], last["duration"]), ("g2", "g1", 0))
        self.assertEqual(run.resume()["g2"].result, {"passed": True})

    def test_a_failed_node_is_never_reused(self):
        run = runs.Run.create(self.repo.root, NOW)
        graph = Graph()
        run.add(graph, Node("g1", "command", {"tree": "abc"}), NOW)
        run.add(graph, Node("g2", "command", {"tree": "abc"}), NOW)
        run.start(graph, "g1", NOW)
        run.finish(graph, "g1", NOW + 1, "failed", result={"passed": False})
        self.assertIsNone(run.reuse(graph, "g2", NOW + 2))


if __name__ == "__main__":
    unittest.main()
