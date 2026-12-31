"""A run's ETA (`eta.py`; docs/proposals/dag-runner.md §3.8 "ETA"; docs/SPEC.md §6.9 "Run status and the
ETA"): seeded histories give the expected median and p90, grouped by role, runner and size with the coarser
fallbacks; a thin history is labelled; the critical path at concurrency 1 and 3 over a hand-built graph;
expected repairs and fixes from how often they appeared before; the lower-bound label early in a run. Pure:
no repository, no clock."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from discipline import eta  # noqa: E402
from discipline.graph import WHOLE_TREE, Graph, Node  # noqa: E402


def step(role, seconds, run="r1", **inputs):
    return {"kind": "step", "run": run, "role": role, "label": role, "seconds": seconds, "inputs": inputs}


def agent(node_id, role, resources=(WHOLE_TREE,), **refs):
    return Node(node_id, "agent", inputs={"role": role, "refs": refs}, resources=resources)


def steady(role, seconds, n=5, run="r1", **inputs):
    """`n` steps of `role` that each took `seconds`."""
    return [step(role, seconds, run=run, **inputs) for _ in range(n)]


class HistoryTest(unittest.TestCase):
    def test_median_and_p90_of_a_seeded_history(self):
        h = eta.History.from_records([step("builder", s) for s in range(10, 101, 10)])
        g = h.agent("builder")
        self.assertEqual((g.median, g.p90, g.n, g.thin), (55.0, 90.0, 10, False))

    def test_a_thin_history_is_labelled(self):
        h = eta.History.from_records([step("builder", 30), step("builder", 50), step("builder", 70)])
        g = h.agent("builder")
        self.assertEqual((g.median, g.n, g.thin), (50.0, 3, True))
        graph = Graph()
        graph.add(agent("build:t", "builder"))
        e = eta.estimate(graph, h, now=0)
        self.assertEqual(e.thin, ["builder"])
        self.assertIn("history thin for builder", eta.say(e))
        self.assertEqual(eta.MIN_HISTORY, 5, "the proposal's convention: fewer than 5 earlier steps is thin")

    def test_four_steps_are_thin_and_five_are_not(self):
        self.assertTrue(eta.History.from_records(steady("builder", 10, 4)).agent("builder").thin)
        self.assertFalse(eta.History.from_records(steady("builder", 10, 5)).agent("builder").thin)

    def test_no_history_at_all(self):
        g = eta.History().agent("builder")
        self.assertEqual((g.median, g.p90, g.n, g.thin), (None, None, 0, True))

    def test_grouped_by_size_with_the_coarser_group_as_fallback(self):
        rows = steady("builder", 10, lines=40) + steady("builder", 100, lines=900)
        h = eta.History.from_records(rows)
        self.assertEqual(h.agent("builder", size="lines<=100").median, 10.0)
        self.assertEqual(h.agent("builder", size="lines>500").median, 100.0)
        # No step of the middle size: the role and runner's steps, all ten.
        self.assertEqual(h.agent("builder", size="lines<=500").n, 10)

    def test_grouped_by_the_runner_of_the_steps_run(self):
        rows = [{"kind": "build", "run": "r2", "runners": {"builder": {"runner": "fake", "model": None}}},
                *steady("builder", 5, run="r2"), *steady("builder", 50, run="r1")]
        h = eta.History.from_records(rows)
        self.assertEqual(h.agent("builder", "fake").median, 5.0)
        self.assertEqual(h.agent("builder", "claude-code").median, 50.0, "a run line naming no runner: the default")
        self.assertEqual(h.agent("builder", "other").median, 27.5, "an unseen runner: the role's steps")

    def test_untimed_steps_count_for_rates_not_durations(self):
        h = eta.History.from_records([step("builder", None), step("builder", None)])
        self.assertEqual(h.agent("builder").n, 0)
        self.assertEqual(h.roles_per_run, {"r1": {"builder": 2}})

    def test_other_nodes_from_earlier_runs_events(self):
        log = [{"event": "added", "nodes": [{"id": "plan:1", "kind": "command"}, {"id": "commit:1", "kind": "commit"},
                                            {"id": "build:t", "kind": "agent"}]},
               {"event": "finished", "node": "plan:1", "state": "done", "duration": 4},
               {"event": "finished", "node": "commit:1", "state": "done", "duration": 60},
               {"event": "finished", "node": "build:t", "state": "done", "duration": 600},
               {"event": "finished", "node": "plan:1", "state": "done", "duration": 0, "reused": "plan:0"},
               "not an event", {"event": "finished", "node": "plan:1", "state": "done", "duration": "soon"}]
        h = eta.History.from_records([], [log, [{"event": "added", "nodes": [{"id": "plan:1", "kind": "command"}]},
                                                {"event": "finished", "node": "plan:1", "state": "done", "duration": 6}]])
        self.assertEqual(h.other("command", "plan").median, 5.0)
        self.assertEqual(h.other("commit", "commit").median, 60.0)
        self.assertEqual(h.other("command", "verify").median, 5.0, "an unseen stem: its kind's")
        self.assertNotIn(("agent", "build"), h.others, "agents come from their step lines")

    def test_sizes_from_inputs(self):
        self.assertEqual(eta.size_of({"refs": {"task": "t", "lines": 100}}), "lines<=100")
        self.assertEqual(eta.size_of({"lines": 101}), "lines<=500")
        self.assertEqual(eta.size_of({"lines": 501}), "lines>500")
        self.assertEqual(eta.size_of({"files": ["a", "b"]}), "files<=5")
        self.assertEqual(eta.size_of({"files": 21}), "files>20")
        for none in (None, [], {}, {"lines": True}, {"lines": -1}, {"files": "many"}, {"refs": "x"}):
            self.assertEqual(eta.size_of(none), "", none)


class CriticalPathTest(unittest.TestCase):
    """a, then b, c and d (disjoint paths), then e: 5 + three of 10 + 5 seconds."""

    def graph(self, resources=None):
        g = Graph()
        g.add(Node("plan:1", "command"))
        for x in "bcd":
            g.add(agent(f"build:{x}", "builder", resources or (f"src/{x}/**",)), after=["plan:1"])
        g.add(Node("commit:1", "commit"), after=["build:b", "build:c", "build:d"])
        return g

    def history(self):
        rows = steady("builder", 10)
        events = [[{"event": "added", "nodes": [{"id": "plan:1", "kind": "command"}, {"id": "commit:1", "kind": "commit"}]},
                   *[{"event": "finished", "node": n, "state": "done", "duration": 5} for n in ("plan:1", "commit:1")] * 5]]
        return eta.History.from_records(rows, events)

    def test_concurrency_one_and_three(self):
        g, h = self.graph(), self.history()
        self.assertEqual(eta.estimate(g, h, 0, {"agent": 1}).low, 40.0)
        self.assertEqual(eta.estimate(g, h, 0, {"agent": 3}).low, 20.0)
        self.assertEqual(eta.estimate(g, h, 0, {"agent": 2}).low, 30.0)
        self.assertEqual(eta.estimate(g, h, 0, {"agent": 0}).low, 20.0, "no limit: the critical path")
        self.assertEqual(eta.estimate(g, h, 0, {}).low, 40.0, "a kind not given runs one at a time")

    def test_overlapping_resources_run_one_at_a_time(self):
        g = self.graph(resources=(WHOLE_TREE,))
        self.assertEqual(eta.estimate(g, self.history(), 0, {"agent": 3}).low, 40.0)

    def test_finished_nodes_are_left_out_and_running_ones_count_what_is_left(self):
        g, h = self.graph(), self.history()
        g.start("plan:1", 0)
        g.finish("plan:1", 5)
        g.start("build:b", 5)
        e = eta.estimate(g, h, now=9, concurrency={"agent": 1}, running=["build:b"], started={"build:b": 5})
        self.assertEqual(e.low, 6 + 10 + 10 + 5)
        late = eta.estimate(g, h, now=50, concurrency={"agent": 1}, running=["build:b"], started={"build:b": 5})
        self.assertEqual(late.low, 0 + 10 + 10 + 5, "a node past its estimate counts as ending now")

    def test_the_range_is_median_to_p90(self):
        g = Graph()
        g.add(agent("build:t", "builder"))
        h = eta.History.from_records([step("builder", s) for s in range(10, 101, 10)])
        e = eta.estimate(g, h, 0)
        self.assertEqual((e.low, e.high), (55.0, 90.0))
        self.assertEqual(eta.say(e), "55 s–90 s")

    def test_a_node_with_no_history_counts_as_no_time_and_makes_a_lower_bound(self):
        g = Graph()
        g.add(Node("plan:1", "command"))
        e = eta.estimate(g, eta.History(), 0)
        self.assertEqual((e.low, e.high, e.unestimated, e.lower_bound), (0.0, 0.0, ["plan:1"], True))
        self.assertIn("command plan", e.thin)

    def test_makespan_directly(self):
        items = [eta.Item("a", "agent", ("x",), 5, 7), eta.Item("b", "agent", ("y",), 3, 4, after=("a",)),
                 eta.Item("c", "agent", ("z",), 4, 4, running=True)]
        self.assertEqual(eta.makespan(items, {"agent": 1}), 12.0)
        self.assertEqual(eta.makespan(items, {"agent": 2}), 8.0)
        self.assertEqual(eta.makespan(items, {"agent": 2}, high=True), 11.0)
        self.assertEqual(eta.makespan([], {}), 0.0)


class ExpectedNodesTest(unittest.TestCase):
    def test_repairs_from_their_past_frequency(self):
        # Four builders, two of them repaired; a repair takes 20 s.
        rows = steady("builder", 10, n=4) + steady("repairer", 20, n=2) + steady("builder", 10, n=1, run="r0")
        h = eta.History.from_records(rows)
        self.assertEqual(h.rate("builder", "repairer", "node", 1), 2 / 5)
        g = Graph()
        g.add(agent("build:t", "builder"))
        e = eta.estimate(g, h, 0)
        self.assertEqual(e.low, 10 + 0.4 * 20)
        self.assertIn({"role": "repairer", "after": "builder", "weight": 0.4}, e.expected)

    def test_the_rate_per_node_is_capped_at_its_bound(self):
        h = eta.History.from_records(steady("fixer", 10, n=1) + steady("delta-reviewer", 10, n=5))
        self.assertEqual(h.rate("fixer", "delta-reviewer", "node", 2), 2.0)

    def test_a_fix_after_a_review_from_the_share_of_runs_that_had_one(self):
        rows = (steady("reviewer", 10, run="r1") + steady("fixer", 30, run="r1")
                + steady("reviewer", 10, run="r2") + steady("reviewer", 10, run="r3") + steady("fixer", 30, run="r3"))
        h = eta.History.from_records(rows)
        self.assertEqual(h.rate("reviewer", "fixer", "run", 1), 2 / 3)
        g = Graph()
        g.add(agent("review:core", "reviewer"))
        e = eta.estimate(g, h, 0)
        self.assertAlmostEqual(e.low, 10 + 30 * 2 / 3)
        self.assertIn({"role": "fixer", "after": "reviewer", "weight": 0.667}, e.expected)
        g.start("review:core", 0)
        g.finish("review:core", 10)
        g.add(agent("fix", "fixer"), after=["review:core"])
        later = eta.estimate(g, h, 10)
        self.assertNotIn("fixer", [x["role"] for x in later.expected], "the fixer is in the graph: not expected again")

    def test_nothing_expected_without_history(self):
        g = Graph()
        g.add(agent("build:t", "builder"))
        self.assertEqual(eta.estimate(g, eta.History.from_records(steady("builder", 10)), 0).expected, [])


class LabelsTest(unittest.TestCase):
    def test_a_lower_bound_early_in_a_run(self):
        g = Graph()
        g.add(agent("build:t", "builder"))
        h = eta.History.from_records(steady("builder", 600))
        e = eta.estimate(g, h, 0, early=True)
        self.assertTrue(e.lower_bound)
        self.assertEqual(eta.say(e), "10 min (lower bound)")
        self.assertEqual(eta.estimate(g, h, 0).lower_bound, False)
        self.assertEqual(eta.say(eta.estimate(g, h, 0)), "10 min")

    def test_the_json_form(self):
        g = Graph()
        g.add(agent("build:t", "builder"))
        d = eta.estimate(g, eta.History.from_records(steady("builder", 12.345)), 0, early=True).as_dict()
        self.assertEqual(sorted(d), ["expected", "high", "low", "lowerBound", "thin", "unestimated", "why"])
        self.assertEqual((d["low"], d["high"]), (12.3, 12.3))
        self.assertEqual(eta.say(d), "12 s (lower bound)")
        self.assertEqual(eta.say(None), "–")

    def test_durations(self):
        self.assertEqual([eta.duration(s) for s in (None, -3, 0, 59.4, 90, 120, 3599, 3600, 7500)],
                         ["–", "0 s", "0 s", "59 s", "90 s", "2 min", "1 h 00 min", "1 h 00 min", "2 h 05 min"])


if __name__ == "__main__":
    unittest.main()
