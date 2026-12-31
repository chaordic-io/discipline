"""The DAG runner's graph (docs/proposals/dag-runner.md §3.2, §5 "The graph"; docs/SPEC.md §6.9): nodes
and edges, `depends-on` between task sub-graphs, growth within its bounds, cycles refused, and the
scheduler's locks and concurrency; property tests over random graphs with random growth and a simulated
execution."""
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from discipline import graph as g  # noqa: E402
from discipline.graph import Graph, GraphError, Node  # noqa: E402

BOUNDS = {"repair": 1, "delta": 2, "fix": 1, "slice": 1, "batch-repair": 1}


def run(graph: Graph, node_id: str, state: str = "done", at: float = 0.0, result=None):
    graph.start(node_id, at)
    return graph.finish(node_id, at + 1, state, result)


class ConstructionTest(unittest.TestCase):
    def test_nodes_and_edges(self):
        graph = Graph()
        graph.add(Node("plan", "command", {"cmd": "build plan"}))
        graph.add(Node("build", "agent", {"role": "builder"}, resources=("src/",)), after=["plan"])
        graph.add(Node("verify", "command"), after=["build"])
        self.assertEqual(graph.edges(), [("build", "verify"), ("plan", "build")])
        self.assertEqual([graph[i].state for i in ("plan", "build", "verify")], ["ready", "waiting", "waiting"])
        self.assertEqual(graph.order(), ["plan", "build", "verify"])
        run(graph, "plan")
        self.assertEqual(graph["build"].state, "ready")

    def test_every_kind_and_the_data_a_node_carries(self):
        graph = Graph()
        for i, kind in enumerate(g.KINDS):
            graph.add(Node(f"n{i}", kind, {"i": i}, idle_limit=600, ceiling=3600, retry={"attempts": 2}))
        self.assertEqual(len(graph.nodes), len(g.KINDS))
        spec = graph["n0"].spec()
        self.assertEqual(Node.from_spec(spec).spec(), spec)
        self.assertEqual(spec["retry"], {"attempts": 2})

    def test_refused_changes(self):
        graph = Graph()
        graph.add(Node("a", "command"))
        with self.assertRaisesRegex(GraphError, "unknown kind"):
            graph.add(Node("b", "shell"))
        with self.assertRaisesRegex(GraphError, "already in the graph"):
            graph.add(Node("a", "command"))
        with self.assertRaisesRegex(GraphError, "no node x"):
            graph.add(Node("b", "command"), after=["x"])
        self.assertNotIn("b", graph)
        with self.assertRaisesRegex(GraphError, "can't start"):
            graph.add(Node("c", "command"), after=["a"]) and graph.start("c", 0)
        with self.assertRaisesRegex(GraphError, "can't finish"):
            graph.finish("a", 0)

    def test_an_edge_into_a_started_node_is_refused(self):
        graph = Graph()
        graph.add(Node("a", "command"))
        graph.add(Node("b", "command"))
        graph.start("a", 0)
        with self.assertRaisesRegex(GraphError, "already started"):
            graph.link("b", "a")

    def test_a_failure_blocks_what_comes_after_with_the_reason(self):
        graph = Graph()
        graph.add(Node("a", "command"))
        graph.add(Node("b", "command"), after=["a"])
        graph.add(Node("c", "command"), after=["b"])
        run(graph, "a", "failed")
        self.assertEqual((graph["b"].state, graph["b"].reason), ("blocked", "after a, which failed"))
        self.assertEqual((graph["c"].state, graph["c"].reason), ("blocked", "after b, which is blocked"))
        self.assertTrue(graph.finished())

    def test_inputs_hash_is_canonical(self):
        self.assertEqual(g.inputs_hash("command", {"a": 1, "b": [1, 2]}), g.inputs_hash("command", {"b": [1, 2], "a": 1}))
        self.assertNotEqual(g.inputs_hash("command", {"a": 1}), g.inputs_hash("agent", {"a": 1}))
        self.assertNotEqual(g.inputs_hash("command", {"a": 1}), g.inputs_hash("command", {"a": "1"}))

    def test_a_done_node_with_the_same_inputs_is_reusable(self):
        graph = Graph()
        graph.add(Node("gate1", "command", {"gate": "make check", "tree": "t1"}))
        graph.add(Node("gate2", "command", {"tree": "t1", "gate": "make check"}))
        graph.add(Node("gate3", "command", {"gate": "make check", "tree": "t2"}))
        self.assertIsNone(graph.reusable("gate2"))
        run(graph, "gate1", result={"passed": True})
        self.assertEqual(graph.reusable("gate2").id, "gate1")
        self.assertIsNone(graph.reusable("gate3"))


class TaskEdgesTest(unittest.TestCase):
    def test_depends_on_links_the_last_nodes_of_one_task_to_the_first_of_another(self):
        graph = Graph()
        for t in ("p/01", "p/02"):
            graph.add(Node(f"{t}:build", "agent", task=t))
            graph.add(Node(f"{t}:verify", "command", task=t), after=[f"{t}:build"])
        graph.add(Node("commit", "commit"), after=["p/01:verify", "p/02:verify"])
        edges = g.link_tasks(graph, {"p/02": ["p/01"], "p/01": [], "p/03": ["p/01"], "p/04": ["p/00"]})
        self.assertEqual(edges, [("p/01:verify", "p/02:build")])
        self.assertEqual(graph["p/02:build"].state, "waiting")
        run(graph, "p/01:build")
        self.assertNotIn(graph["p/02:build"], graph.ready())
        run(graph, "p/01:verify")
        self.assertIn(graph["p/02:build"], graph.ready())

    def test_depends_on_in_a_circle_is_refused(self):
        graph = Graph()
        graph.add(Node("a", "agent", task="p/01"))
        graph.add(Node("b", "agent", task="p/02"))
        with self.assertRaisesRegex(GraphError, "cycle"):
            g.link_tasks(graph, {"p/01": ["p/02"], "p/02": ["p/01"]})
        self.assertEqual(graph.edges(), [])


class GrowthTest(unittest.TestCase):
    def setUp(self):
        self.graph = Graph(BOUNDS)
        self.graph.add(Node("verify", "command"))
        self.graph.add(Node("commit", "commit"), after=["verify"])

    def test_growth_within_its_bound(self):
        graph = self.graph
        run(graph, "verify", "failed")
        graph.grow("verify", "repair", [Node("repair", "agent"), Node("verify2", "command")],
                   [("repair", "verify2"), ("verify2", "commit")])
        self.assertEqual(graph["repair"].grown_by, ("verify", "repair"))
        self.assertEqual(graph["repair"].state, "ready")

    def test_growth_beyond_its_bound_is_refused(self):
        graph = self.graph
        run(graph, "verify", "failed")
        graph.grow("verify", "repair", [Node("repair", "agent")])
        with self.assertRaisesRegex(GraphError, "past its bound of 1"):
            graph.grow("verify", "repair", [Node("repair2", "agent")])
        run(graph, "repair", "failed")
        with self.assertRaisesRegex(GraphError, "past its bound of 1"):  # a repair's own repair
            graph.grow("repair", "repair", [Node("repair2", "agent")])
        self.assertNotIn("repair2", graph)

    def test_delta_passes_up_to_max_delta(self):
        graph = Graph(BOUNDS)
        graph.add(Node("review", "review"))
        run(graph, "review")
        graph.grow("review", "delta", [Node("d1", "agent")])
        run(graph, "d1")
        graph.grow("d1", "delta", [Node("d2", "agent")])
        run(graph, "d2")
        with self.assertRaisesRegex(GraphError, "past its bound of 2"):
            graph.grow("d2", "delta", [Node("d3", "agent")])
        with self.assertRaisesRegex(GraphError, "past its bound of 2"):
            graph.grow("d1", "delta", [Node("d3", "agent")])

    def test_unbounded_kinds_and_unfinished_parents_are_refused(self):
        graph = self.graph
        with self.assertRaisesRegex(GraphError, "hasn't finished"):
            graph.grow("verify", "repair", [Node("repair", "agent")])
        run(graph, "verify")
        with self.assertRaisesRegex(GraphError, "no bound for retry"):
            graph.grow("verify", "retry", [Node("again", "command")])
        with self.assertRaisesRegex(GraphError, "adds no node"):
            graph.grow("verify", "repair", [])

    def test_finishing_and_growing_in_one_change(self):
        graph = self.graph
        graph.start("verify", 0)
        graph.finish("verify", 1, result={"passed": False},
                     expansion=("repair", [Node("repair", "agent")], [("repair", "commit")]))
        self.assertEqual((graph["verify"].state, graph["repair"].state, graph["commit"].state), ("done", "ready", "waiting"))
        graph.start("repair", 2)
        with self.assertRaisesRegex(GraphError, "past its bound"):
            graph.finish("repair", 3, "failed", expansion=("repair", [Node("again", "agent")], []))
        self.assertEqual((graph["repair"].state, graph["repair"].finished_at, graph["commit"].state), ("running", None, "waiting"))
        self.assertNotIn("again", graph)

    def test_a_stopped_node_is_left_to_run(self):
        graph = self.graph
        graph.start("verify", 0)
        graph.stop("verify", 1, "run stop")
        self.assertEqual((graph["verify"].state, graph["commit"].state), ("stopped", "waiting"))
        self.assertFalse(graph.finished())
        self.assertEqual(graph.ready(), [])
        graph.restart("verify")
        self.assertEqual([n.id for n in graph.ready()], ["verify"])

    def test_a_cycle_is_refused_and_changes_nothing(self):
        graph = self.graph
        run(graph, "verify", "failed")
        before = (dict(graph.nodes), graph.edges(), dict(graph.expansions))
        with self.assertRaisesRegex(GraphError, "would close a cycle"):
            graph.grow("verify", "repair", [Node("x", "agent"), Node("y", "agent")],
                       [("commit", "x"), ("x", "y"), ("y", "commit")])
        self.assertEqual((dict(graph.nodes), graph.edges(), dict(graph.expansions)), before)
        graph.grow("verify", "repair", [Node("x", "agent")], [("x", "commit")])  # the bound wasn't used up
        with self.assertRaisesRegex(GraphError, "cycle"):
            graph.link("commit", "commit")


class SchedulerTest(unittest.TestCase):
    def test_never_before_its_predecessors(self):
        graph = Graph()
        graph.add(Node("a", "command"))
        graph.add(Node("b", "command"), after=["a"])
        self.assertEqual([n.id for n in graph.ready({"command": 5})], ["a"])
        graph.start("a", 0)
        self.assertEqual(graph.ready({"command": 5}), [])

    def test_equal_paths_never_run_at_once(self):
        graph = Graph()
        graph.add(Node("a", "agent", resources=("src/billing/",)))
        graph.add(Node("b", "agent", resources=("src/billing",)))
        graph.add(Node("c", "agent", resources=("docs/",)))
        self.assertEqual([n.id for n in graph.ready({"agent": 3})], ["a", "c"])

    def test_a_folder_and_a_file_in_it_never_run_at_once(self):
        graph = Graph()
        graph.add(Node("a", "agent", resources=("src/billing/invoice.py",)))
        graph.add(Node("b", "agent", resources=("src/",)))
        graph.add(Node("c", "agent", resources=("src/billing/other.py",)))
        graph.start("a", 0)
        self.assertEqual([n.id for n in graph.ready({"agent": 3})], ["c"])

    def test_the_whole_tree_overlaps_everything(self):
        graph = Graph()
        graph.add(Node("a", "agent", resources=("src/a.py",)))
        graph.add(Node("commit", "commit", resources=(g.WHOLE_TREE,)))
        graph.add(Node("free", "command"))
        self.assertEqual([n.id for n in graph.ready({"agent": 3, "commit": 1, "command": 1})], ["a", "free"])

    def test_concurrency_per_kind(self):
        graph = Graph()
        for i in range(4):
            graph.add(Node(f"a{i}", "agent"))
            graph.add(Node(f"c{i}", "command"))
        self.assertEqual([n.id for n in graph.ready({"agent": 2, "command": 3})], ["a0", "c0", "a1", "c1", "c2"])
        graph.start("a0", 0)
        self.assertEqual([n.id for n in graph.ready({"agent": 2})], ["c0", "a1"])  # command: the default, one

    def test_ready_changes_nothing(self):
        graph = Graph()
        graph.add(Node("a", "command"))
        graph.ready()
        self.assertEqual(graph["a"].state, "ready")


# ---- property tests ---------------------------------------------------------------------------------

PATHS = ["src/", "src/a.py", "src/b/", "src/b/c.py", "docs/", "docs/x.md", "tests/", g.WHOLE_TREE]


def random_node(rng: random.Random, name: str) -> Node:
    return Node(name, rng.choice(g.KINDS), {"n": rng.randrange(3)},
                resources=tuple(rng.sample(PATHS, rng.choice([0, 0, 1, 1, 2]))))


def random_graph(rng: random.Random) -> Graph:
    graph = Graph(BOUNDS)
    for i in range(rng.randrange(1, 15)):
        ids = list(graph.nodes)
        graph.add(random_node(rng, f"n{i}"), after=rng.sample(ids, min(len(ids), rng.randrange(3))))
    return graph


def acyclic(graph: Graph) -> bool:
    return len(graph.order()) == len(graph.nodes)


def try_growth(rng: random.Random, graph: Graph, parent: str, counter: list[int]) -> None:
    """A random expansion by `parent`, some of them closing a cycle or past their bound: refused whole."""
    kind = rng.choice(list(BOUNDS) + ["unbounded"])
    new = []
    for _ in range(rng.randrange(1, 4)):
        counter[0] += 1
        new.append(random_node(rng, f"g{counter[0]}"))
    edges = [(parent, new[0].id)] + [(a.id, b.id) for a, b in zip(new, new[1:])]
    pending = [n.id for n in graph.in_state("waiting", "ready", "blocked")]
    if pending and rng.random() < 0.6:
        edges.append((new[-1].id, rng.choice(pending)))
    if pending and rng.random() < 0.3:
        edges.append((rng.choice(pending), new[0].id))
    before = (set(graph.nodes), graph.edges())
    try:
        graph.grow(parent, kind, new, edges)
    except GraphError:
        assert (set(graph.nodes), graph.edges()) == before, "a refused expansion changed the graph"


class PropertyTest(unittest.TestCase):
    def test_random_execution_with_growth(self):
        for seed in range(300):
            rng = random.Random(seed)
            with self.subTest(seed=seed):
                self.simulate(rng, seed)

    def simulate(self, rng: random.Random, seed: int) -> None:
        graph = random_graph(rng)
        concurrency = {k: rng.randrange(1, 4) for k in g.KINDS}
        counter, now, steps = [0], 0.0, 0
        while True:
            steps += 1
            self.assertLess(steps, 2000, f"seed {seed}: the execution didn't end")
            for n in graph.ready(concurrency):
                for p in graph.preds[n.id]:
                    self.assertEqual(graph[p].state, "done", f"seed {seed}: {n.id} ready before {p}")
                graph.start(n.id, now)
            running = graph.in_state("running")
            for i, a in enumerate(running):
                for b in running[i + 1:]:
                    self.assertFalse(g.overlaps(list(a.resources), list(b.resources)),
                                     f"seed {seed}: {a.id} {a.resources} and {b.id} {b.resources} run at once")
            for kind in g.KINDS:
                self.assertLessEqual(sum(1 for n in running if n.kind == kind), concurrency[kind], f"seed {seed}: {kind}")
            if not running:
                break
            done = rng.choice(running)
            now += 1
            graph.finish(done.id, now, "failed" if rng.random() < 0.15 else "done")
            if rng.random() < 0.5:
                try_growth(rng, graph, done.id, counter)
            self.assertTrue(acyclic(graph), f"seed {seed}: a cycle")
        self.assertLess(len(graph.nodes), 15 + 3 * 15 * (1 + sum(BOUNDS.values())) ** 2, f"seed {seed}: unbounded growth")
        for n in graph.nodes.values():
            self.assertIn(n.state, ("done", "failed", "blocked"), f"seed {seed}: {n.id} ended {n.state}")
            if n.state == "blocked":
                self.assertTrue(n.reason, f"seed {seed}: {n.id} blocked with no reason")

    def test_random_growth_stays_acyclic_and_finite(self):
        for seed in range(300):
            rng = random.Random(10_000 + seed)
            graph = random_graph(rng)
            for n in list(graph.nodes):
                graph[n].state = "done"  # every node finished: any of them may grow
            counter = [0]
            for _ in range(60):
                parent = rng.choice(list(graph.nodes))
                if graph[parent].state in ("waiting", "ready", "blocked"):
                    graph[parent].state = "done"
                try_growth(rng, graph, parent, counter)
                self.assertTrue(acyclic(graph), f"seed {seed}: a cycle")
            for (parent, kind), made in graph.expansions.items():
                self.assertLessEqual(made + sum(1 for _, k in graph.chain(parent) if k == kind), BOUNDS[kind],
                                     f"seed {seed}: {parent} grew {kind} past its bound")
            for node_id in graph.nodes:
                chain = graph.chain(node_id)
                self.assertLessEqual(len(chain), sum(BOUNDS.values()), f"seed {seed}: {node_id} {chain}")


if __name__ == "__main__":
    unittest.main()
