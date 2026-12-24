"""Tests for `discipline board`: column routing, escaping, HTML well-formedness (no scripts or
external references), JSON output, and CLI execution inside a real temporary git repository (E5)."""
import datetime as dt
import json
import sys
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_report import FORBIDDEN, Page  # noqa: E402
from test_team import Repo  # noqa: E402
from discipline import assumptions, board, proposals, tasks  # noqa: E402

NOW = dt.datetime(2026, 12, 24, 12, 0, 0, tzinfo=dt.timezone.utc)


class BoardUnitTests(unittest.TestCase):
    def test_routes_items_into_expected_columns_and_escapes_html(self) -> None:
        props = [
            proposals.Proposal(name="new-idea", file="docs/proposals/new-idea.md",
                               title="<script>alert(1)</script> Idea", status="proposal"),
            proposals.Proposal(name="sliced", file="docs/proposals/sliced.md",
                               title="Already sliced", status="building", tasks=2),
            proposals.Proposal(name="done-prop", file="docs/proposals/done-prop.md",
                               title="Finished", status="built", tasks=1),
        ]
        found_tasks = [
            tasks.Task(id="sliced/01", path=Path("docs/tasks/sliced/01-a.md"),
                       title="Queued ready", proposal="sliced", status="ready", owns=["src/a.py"]),
            tasks.Task(id="sliced/02", path=Path("docs/tasks/sliced/02-b.md"),
                       title="Active WIP", proposal="sliced", status="building",
                       started="2026-12-20T12:00:00Z", owns=["src/b.py", "tests/test_b.py"]),
            tasks.Task(id="sliced/03", path=Path("docs/tasks/sliced/03-c.md"),
                       title="Blocked task", proposal="sliced", status="blocked", blocked_by="sliced/01"),
            tasks.Task(id="sliced/04", path=Path("docs/tasks/sliced/04-d.md"),
                       title="Old dropped", proposal="sliced", status="dropped"),
        ]
        found_assumptions = [
            assumptions.Item(file="sliced", n=1, question="Normal open <tag>?", ticked=False,
                             note="built (task sliced/02)"),
            assumptions.Item(file="sliced", n=2, question="Blocking choice?", ticked=False,
                             note="\u2014 **blocking** (task sliced/01)"),
            assumptions.Item(file="sliced", n=3, question="Already answered", ticked=True,
                             options=[assumptions.Option(text="Yes", ticked=True, built=True)]),
        ]

        data = board.snapshot(props, found_tasks, rows=[], found_assumptions=found_assumptions, now=NOW)
        self.assertEqual(data["counts"]["proposals"], 1)
        self.assertEqual(data["counts"]["queued"], 2)
        self.assertEqual(data["counts"]["building"], 1)
        self.assertEqual(data["counts"]["wait"], 2)
        self.assertEqual(data["counts"]["blocking"], 1)
        self.assertEqual(data["columns"]["wait"][0]["id"], "docs/assumptions/sliced.md#a2")
        self.assertEqual(data["columns"]["building"][0]["ageDays"], 4)

        page_html = board.render(data)
        self.assertNotIn("<script>alert(1)</script>", page_html)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", page_html)
        self.assertIn("&lt;tag&gt;", page_html)

        parser = Page()
        parser.feed(page_html)
        self.assertEqual(parser.errors, [])
        self.assertEqual(parser.stack, [])
        for tag, _ in parser.tags:
            self.assertNotIn(tag, FORBIDDEN)
        self.assertNotIn("http://", page_html)
        self.assertNotIn("https://", page_html)

    def test_empty_snapshot_renders_clean_empty_states(self) -> None:
        data = board.snapshot([], [], rows=[], found_assumptions=[], now=NOW)
        self.assertEqual(sum(data["counts"].values()), 0)
        page_html = board.render(data)
        parser = Page()
        parser.feed(page_html)
        self.assertEqual(parser.errors, [])
        self.assertEqual(parser.stack, [])
        self.assertGreaterEqual(page_html.count("None."), 6)

    def test_systems_thinking_signals_cycle_time_ageing_wip_and_hubs(self) -> None:
        done_tasks = [
            tasks.Task(id="p/01", path=Path("docs/tasks/p/01.md"), title="T1", proposal="p",
                       status="built", started="2026-12-24T10:00:00Z", built="2026-12-24T10:10:00Z"),
            tasks.Task(id="p/02", path=Path("docs/tasks/p/02.md"), title="T2", proposal="p",
                       status="built", started="2026-12-24T10:00:00Z", built="2026-12-24T10:20:00Z",
                       depends_on=["p/01"]),
            tasks.Task(id="p/03", path=Path("docs/tasks/p/03.md"), title="T3", proposal="p",
                       status="built", started="2026-12-24T10:00:00Z", built="2026-12-24T10:30:00Z",
                       depends_on=["p/01"]),
            tasks.Task(id="p/04", path=Path("docs/tasks/p/04.md"), title="Slow WIP", proposal="p",
                       status="building", started="2026-12-24T11:00:00Z", depends_on=["p/01"]),
            tasks.Task(id="p/05", path=Path("docs/tasks/p/05.md"), title="Extra WIP", proposal="p",
                       status="building", started="2026-12-24T11:55:00Z"),
        ]

        data = board.snapshot([], done_tasks, rows=[], found_assumptions=[], now=NOW, wip_limit=1)
        sys_info = data["systems"]
        self.assertEqual(sys_info["cycleTimeSampleSize"], 3)
        self.assertEqual(sys_info["cycleTimeMinutes"]["p50"], 20.0)
        self.assertEqual(sys_info["cycleTimeMinutes"]["p85"], 30.0)
        self.assertEqual(sys_info["ageingWip"], ["p/04"])
        self.assertTrue(sys_info["wipOverLimit"])
        self.assertEqual(sys_info["dependencyHubs"][0], {"id": "p/01", "dependents": 3})
        self.assertIn("ageing WIP", sys_info["leverage"]["text"])

        page_html = board.render(data)
        self.assertIn("ageing &gt; p85", page_html)
        self.assertIn("p/01", page_html)
        parser = Page()
        parser.feed(page_html)
        self.assertEqual(parser.errors, [])
        self.assertEqual(parser.stack, [])
        for tag, _ in parser.tags:
            self.assertNotIn(tag, FORBIDDEN)

    def test_wait_input_constraint_detected_when_assumptions_pile_up(self) -> None:
        items = [
            assumptions.Item(file="a", n=i, question=f"Q{i}?", ticked=False, note="built")
            for i in range(1, 7)
        ]
        data = board.snapshot([], [], rows=[], found_assumptions=items, now=NOW)
        self.assertEqual(data["systems"]["constraint"]["stage"], "wait")
        self.assertEqual(data["systems"]["constraint"]["sharePct"], 100)
        self.assertIn("Wait: Input", data["systems"]["leverage"]["text"])


class BoardCliTests(unittest.TestCase):
    def test_cli_writes_html_and_prints_json_in_temp_repo(self) -> None:
        r = Repo()
        self.addCleanup(r.close)

        prop_file = r.root / "docs" / "proposals" / "demo.md"
        prop_file.parent.mkdir(parents=True, exist_ok=True)
        prop_file.write_text(
            "---\ntitle: Demo Proposal\nstatus: proposal\n---\n\n## Request\n\nBuild a board.\n",
            encoding="utf-8",
        )

        out = r.root / ".claude" / "board.html"
        res = r.run("board")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertTrue(out.is_file())
        content = out.read_text(encoding="utf-8")
        self.assertIn("Demo Proposal", content)

        json_res = r.run("board", "--json")
        self.assertEqual(json_res.returncode, 0, json_res.stderr)
        payload = json.loads(json_res.stdout)
        self.assertEqual(payload["counts"]["proposals"], 1)


if __name__ == "__main__":
    unittest.main()
