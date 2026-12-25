"""Tests for `discipline board`: column routing, systems-thinking flow metrics (flow efficiency,
lead time, Little's Law throughput, first-pass yield, feedback-loop diagnosis), longitudinal
snapshot history (`--record` JSONL round-trip, deltas, SVG charts), escaping, HTML
well-formedness (no scripts or external references), JSON output, and CLI execution inside a real
temporary git repository (E5)."""
import datetime as dt
import json
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_report import FORBIDDEN, Page  # noqa: E402
from test_team import Repo  # noqa: E402
from discipline import assumptions, board, proposals, tasks  # noqa: E402

NOW = dt.datetime(2026, 12, 24, 12, 0, 0, tzinfo=dt.timezone.utc)


def _ms(iso: str) -> int:
    return int(dt.datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp() * 1000)


class BoardUnitTests(unittest.TestCase):
    def _assert_safe_html(self, page_html: str) -> None:
        parser = Page()
        parser.feed(page_html)
        self.assertEqual(parser.errors, [])
        self.assertEqual(parser.stack, [])
        for tag, _ in parser.tags:
            self.assertNotIn(tag, FORBIDDEN)
        self.assertNotIn("http://", page_html)
        self.assertNotIn("https://", page_html)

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
        self.assertEqual(data["systems"]["systemLoop"]["id"], "human-feedback-delay")

        page_html = board.render(data)
        self.assertNotIn("<script>alert(1)</script>", page_html)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", page_html)
        self.assertIn("&lt;tag&gt;", page_html)
        self._assert_safe_html(page_html)

    def test_empty_snapshot_renders_clean_empty_states(self) -> None:
        data = board.snapshot([], [], rows=[], found_assumptions=[], now=NOW)
        self.assertEqual(sum(data["counts"].values()), 0)
        self.assertEqual(data["systems"]["systemLoop"]["id"], "balanced-pull")
        page_html = board.render(data)
        self._assert_safe_html(page_html)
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
        self._assert_safe_html(page_html)

    def test_flow_efficiency_improvement_trend_and_first_pass_yield(self) -> None:
        # 4 completed tasks: earlier pair slow (60m wait, 20m build, 20m review -> 100m lead, 20% eff)
        # recent pair faster (10m wait, 10m build, 5m review -> 25m lead, 40% eff)
        all_t = [
            tasks.Task(id="f/01", path=Path("docs/tasks/f/01.md"), title="Early 1", proposal="f",
                       status="built", started="2026-12-10T11:00:00Z", built="2026-12-10T11:20:00Z", units=["u1"]),
            tasks.Task(id="f/02", path=Path("docs/tasks/f/02.md"), title="Early 2", proposal="f",
                       status="built", started="2026-12-11T11:00:00Z", built="2026-12-11T11:20:00Z", units=["u1"]),
            tasks.Task(id="f/03", path=Path("docs/tasks/f/03.md"), title="Recent 1", proposal="f",
                       status="built", started="2026-12-20T10:10:00Z", built="2026-12-20T10:20:00Z", units=["u1"]),
            tasks.Task(id="f/04", path=Path("docs/tasks/f/04.md"), title="Recent 2", proposal="f",
                       status="built", started="2026-12-21T10:10:00Z", built="2026-12-21T10:20:00Z", units=["u1"]),
        ]
        accepted = {
            "f/01": _ms("2026-12-10T10:00:00Z"),
            "f/02": _ms("2026-12-11T10:00:00Z"),
            "f/03": _ms("2026-12-20T10:00:00Z"),
            "f/04": _ms("2026-12-21T10:00:00Z"),
        }
        ledger = [
            {"unit": "u1", "lens": "sec", "at": _ms("2026-12-10T11:40:00Z")},
            {"unit": "u1", "lens": "sec", "at": _ms("2026-12-11T11:40:00Z")},
            {"unit": "u1", "lens": "sec", "at": _ms("2026-12-20T10:25:00Z")},
            {"unit": "u1", "lens": "sec", "at": _ms("2026-12-21T10:25:00Z")},
        ]
        runs = [{"loop": "build", "tasks": ["f/01", "f/02", "f/03", "f/04"], "repairs": 1}]

        data = board.snapshot(
            [], all_t, rows=ledger, found_assumptions=[], now=NOW,
            accepted_by_rel=accepted, lenses_of={"u1": ["sec"]}, runs=runs,
        )
        flow = data["flow"]
        self.assertEqual(flow["leadTimeSampleSize"], 4)
        self.assertEqual(flow["flowEfficiencyPct"], 30.0)
        self.assertEqual(flow["quality"]["firstPassYieldPct"], 75.0)

        imp = flow["improvement"]
        self.assertTrue(imp["enough"])
        self.assertEqual(imp["direction"], "improving")
        self.assertEqual(imp["leadP50EarlierMin"], 100.0)
        self.assertEqual(imp["leadP50RecentMin"], 25.0)
        self.assertEqual(imp["leadP50ChangePct"], -75.0)
        self.assertEqual(imp["flowEffEarlierPct"], 20.0)
        self.assertEqual(imp["flowEffRecentPct"], 40.0)
        self.assertEqual(imp["flowEffDeltaPp"], 20.0)

        page_html = board.render(data)
        self.assertIn("improving", page_html)
        self.assertIn("<svg", page_html)
        self._assert_safe_html(page_html)

    def test_wait_input_constraint_detected_when_assumptions_pile_up(self) -> None:
        items = [
            assumptions.Item(file="a", n=i, question=f"Q{i}?", ticked=False, note="built")
            for i in range(1, 7)
        ]
        data = board.snapshot([], [], rows=[], found_assumptions=items, now=NOW)
        self.assertEqual(data["systems"]["constraint"]["stage"], "wait")
        self.assertEqual(data["systems"]["constraint"]["sharePct"], 100)
        self.assertIn("Wait: Input", data["systems"]["leverage"]["text"])
        self.assertEqual(data["systems"]["systemLoop"]["id"], "human-feedback-delay")

    def test_history_jsonl_roundtrip_deltas_and_corrupt_line_tolerance(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            hist_path = Path(tmp) / "flow.jsonl"
            t1 = dt.datetime(2026, 12, 10, 12, 0, 0, tzinfo=dt.timezone.utc)
            t2 = dt.datetime(2026, 12, 17, 12, 0, 0, tzinfo=dt.timezone.utc)

            items_t1 = [assumptions.Item(file="a", n=i, question=f"Q{i}?", ticked=False, note="built") for i in range(1, 7)]
            snap1 = board.snapshot([], [], rows=[], found_assumptions=items_t1, now=t1, history_path=hist_path)
            board.record_snapshot(snap1, hist_path)

            # Inject a malformed line to confirm parser skips corruption cleanly
            with hist_path.open("a", encoding="utf-8") as fh:
                fh.write("{not valid json\n")

            items_t2 = items_t1[:2]  # 4 assumptions settled!
            snap2 = board.snapshot([], [], rows=[], found_assumptions=items_t2, now=t2, history_path=hist_path)
            board.record_snapshot(snap2, hist_path)

            # Third snapshot reads both earlier entries and calculates deltas vs previous & baseline
            snap3 = board.snapshot([], [], rows=[], found_assumptions=[], now=NOW, history_path=hist_path)
            hist = snap3["history"]
            self.assertEqual(hist["count"], 2)
            self.assertEqual(hist["vsPrevious"]["wait"], -2)
            self.assertEqual(hist["vsBaseline"]["wait"], -6)
            self.assertEqual(hist["vsBaseline"]["totalActive"], -6)

            page_html = board.render(snap3)
            self.assertIn("Active queue depth across recorded snapshots", page_html)
            self._assert_safe_html(page_html)


class BoardCliTests(unittest.TestCase):
    def test_cli_writes_html_records_history_and_prints_json_in_temp_repo(self) -> None:
        r = Repo()
        self.addCleanup(r.close)

        prop_file = r.root / "docs" / "proposals" / "demo.md"
        prop_file.parent.mkdir(parents=True, exist_ok=True)
        prop_file.write_text(
            "---\ntitle: Demo Proposal\nstatus: proposal\n---\n\n## Request\n\nBuild a board.\n",
            encoding="utf-8",
        )

        out = r.root / ".claude" / "board.html"
        hist = r.root / ".claude" / "review" / "flow.jsonl"

        # Default run is strictly read-only with respect to flow.jsonl
        res = r.run("board")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertTrue(out.is_file())
        self.assertFalse(hist.exists())
        content = out.read_text(encoding="utf-8")
        self.assertIn("Demo Proposal", content)

        # `--record` appends a snapshot and reflects it in `--json`
        rec = r.run("board", "--record", "--json")
        self.assertEqual(rec.returncode, 0, rec.stderr)
        self.assertTrue(hist.is_file())
        payload = json.loads(rec.stdout)
        self.assertEqual(payload["counts"]["proposals"], 1)
        self.assertEqual(payload["history"]["count"], 1)
        self.assertIn("flow", payload)
        self.assertIn("systemLoop", payload["systems"])


if __name__ == "__main__":
    unittest.main()
