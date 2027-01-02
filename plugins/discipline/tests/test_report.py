"""`discipline report`: the signals of `discipline retro --json` as one self-contained HTML file
(docs/proposals/feedback-loop.md §3, §5). The HTML parses and is well formed; it carries no script and
no external reference; there is a section per signal, each saying what it is computed from and the action
it points at, with an empty state when there is no data; a golden test pins the rendering of a small
fixture; and the command runs on a fresh repository (a real temporary one, E5)."""
import json
import os
import re
import sys
import unittest
from unittest import mock
from html.parser import HTMLParser
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_team import Repo, L  # noqa: E402
from test_signals import gate, row, run, stamped  # noqa: E402
from test_team import clean_env  # noqa: E402
from discipline import report, runs as dag_runs, signals  # noqa: E402

DAY = signals.DAY_MS
T0 = signals.parse_date("2026-11-02")  # a Monday: ISO week 2026-W45
NOW = T0 + 20 * DAY

VOID = {"meta", "br", "hr", "img", "input", "link", "area", "base", "col", "embed", "source", "track", "wbr"}
# Elements that fetch, run or embed something: none belongs in the report.
FORBIDDEN = {"script", "link", "img", "iframe", "object", "embed", "image", "use", "foreignobject", "audio",
             "video", "source", "form", "base"}


class Page(HTMLParser):
    """Reads the report the way a browser's tokenizer does, and records what the tests check: whether
    every element is closed in order, the tags and attributes, the sections and the ids."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[str] = []
        self.errors: list[str] = []
        self.tags: list[tuple[str, dict]] = []
        self.ids: list[str] = []
        self.text: list[str] = []
        self.doctype = ""

    def handle_decl(self, decl):
        self.doctype = decl

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.tags.append((tag, a))
        if "id" in a:
            self.ids.append(a["id"])
        if tag not in VOID:
            self.stack.append(tag)

    def handle_startendtag(self, tag, attrs):
        a = dict(attrs)
        self.tags.append((tag, a))
        if "id" in a:
            self.ids.append(a["id"])

    def handle_endtag(self, tag):
        if not self.stack or self.stack[-1] != tag:
            self.errors.append(f"</{tag}> closes {self.stack[-1:] or 'nothing'}")
            return
        self.stack.pop()

    def handle_data(self, data):
        self.text.append(data)


def parse(text: str) -> Page:
    p = Page()
    p.feed(text)
    p.close()
    return p


def fixture() -> tuple[dict, list[dict]]:
    """Every signal with data (the fixtures of test_signals' Markdown test), and the coverage pairs."""
    history = [row(f"t{i}", "rejected" if i < 3 else "fixed", kind="missing-test" if i < 2 else None,
                   at=T0 + (i % 3) * 7 * DAY) for i in range(10)]
    items = [{"area": ["billing"], "state": "confirmed", "asked": T0, "answered": T0 + 2 * DAY},
             {"area": ["billing"], "state": "open", "asked": T0 + 10 * DAY, "answered": None}]
    runs = [run("build", T0, tasks=["p/01", "p/02"], repairs=1, flakes=[{"step": "repair:p/02"}]),
            run("review", T0 + 1, flakes=[{"lens": "tests"}]), run("review", T0 + 8 * DAY, agents=7)]
    task_rows = [{"id": "p/01", "accepted": T0, "started": T0 + DAY, "built": T0 + 2 * DAY, "units": ["core"]},
                 {"id": "p/02", "accepted": T0, "started": T0 + DAY, "built": 0, "units": ["core"]}]
    events = [{"sha": "abc", "at": T0 + DAY, "task": "p/01", "taskCommit": "def", "lines": 2, "afterDays": 1.0}]
    # Gate runs: p/01..p/03 verified and committed one at a time (p/02 failed its first verification), the
    # full gate growing from about a minute to a minute and a half over three weeks.
    gates = [gate(T0 + i * 3 * DAY, s, tasks=["p/01", "p/02", "p/03"][i % 3:i % 3 + 1],
                  step="commit" if i >= 3 else "verify") for i, s in enumerate((60, 62, 61, 80, 82, 90))]
    gates += [gate(T0 + 3 * DAY - 1, 30, passed=False, tasks=["p/02"]), gate(T0 + DAY, 12, scope="affected")]
    pairs = [{"unit": "core", "lens": "tests", "state": "stale", "last": T0},
             {"unit": "core", "lens": "security", "state": "ok", "last": NOW - DAY},
             {"unit": "docs", "lens": "tests", "state": "never", "last": None}]
    data = {"version": 1, "generated": NOW, "since": "2026-11-01", "reworkDays": 14, "escapedDays": 90, "signals": {
        "findings": signals.findings(history, [], ["tests"]),
        "kinds": signals.kinds(history),
        "assumptions": signals.assumptions_signal(items, NOW),
        "tasks": signals.tasks_signal(runs, {"p/01": "built", "p/02": "building"}),
        "flakes": signals.flakes(runs),
        "rework": signals.rework(events, 1, 14),
        "flow": signals.flow(task_rows, [], {"core": ["tests"]}),
        "coverage": signals.coverage(pairs, NOW),
        "cost": signals.cost(runs, history, [T0 + DAY]),
        "gates": signals.gate_time(gates),
        "quality": signals.quality(gates, task_rows + [{"id": "p/03", "built": T0 + 3 * DAY, "units": ["core"]}],
                                   history, events),
        "verified": signals.verified(VERIFIED_COMMITS),
        "escaped": signals.escaped(ESCAPED_FIXES, 4, ESCAPED_FINDINGS, 3, {"noLine": 1, "noTree": 0, "noPassTree": 1}, 90),
    }}
    return data, pairs


# Commits by their `Verified:` line (docs/proposals/gate-speed.md §3.8): 4 verified, 1 `none`, 1 without.
VERIFIED_COMMITS = [stamped(T0 + i * DAY, v) for i, v in enumerate(
    ("gate, review", "gate (cached), review", "none (a typo)", None, "gate, review, affected", "gate, review"))]


# Escaped defects (docs/proposals/harness-independence.md §3.12): a fix of reviewed lines, and a finding in
# code the same lens passed before, on a tree no commit has.
ESCAPED_FIXES = [{"kind": "fix", "fix": "abc1234567", "subject": "Fix the totals", "fixes": ["p/01"], "fixTask": "",
                  "escapedFrom": "def4567890", "task": "p/01", "how": "verified", "lens": None, "lines": 2,
                  "at": T0 + 3 * DAY, "afterDays": 2.0}]
ESCAPED_FINDINGS = [{"kind": "finding", "fix": "No <b>bound</b> check", "unit": "core", "lens": "security", "file": "src/a.py",
                     "line": 4, "status": "fixed", "escapedFrom": None, "passedTree": "0123456789", "passedAt": T0,
                     "at": T0 + 9 * DAY, "afterDays": 9.0}]


def empty() -> dict:
    """Every signal from no records at all."""
    return {"version": 1, "generated": NOW, "since": None, "reworkDays": 14, "signals": {
        "findings": signals.findings([], [], []), "kinds": signals.kinds([]),
        "assumptions": signals.assumptions_signal([], NOW), "tasks": signals.tasks_signal([], {}),
        "flakes": signals.flakes([]), "rework": signals.rework([], 0, 14), "flow": signals.flow([], [], {}),
        "coverage": signals.coverage([], NOW), "cost": signals.cost([], [], []), "gates": signals.gate_time([]),
        "quality": signals.quality([], [], [], []), "verified": signals.verified([]),
        "escaped": signals.escaped([], 0, [], 0, {"noLine": 0, "noTree": 0, "noPassTree": 0}, 14)}}


def sections(text: str) -> dict[str, str]:
    return dict(re.findall(r'<section id="sig-([a-z]+)".*?>(.*?)</section>', text, re.S))


def check_page(self: unittest.TestCase, text: str) -> Page:
    """What holds for every report, with or without data."""
    page = parse(text)
    self.assertEqual(page.doctype.lower(), "doctype html")
    self.assertEqual(page.errors, [])
    self.assertEqual(page.stack, [], "every element is closed")
    self.assertEqual(len(page.ids), len(set(page.ids)), "ids are unique")
    lower = text.lower()
    for needle in ("<script", "http://", "https://", "url(", "@import", "javascript:"):
        self.assertNotIn(needle, lower)
    for tag, attrs in page.tags:
        self.assertNotIn(tag, FORBIDDEN)
        for name, value in attrs.items():
            self.assertFalse(name.startswith("on"), f"<{tag} {name}>: an event handler")
            self.assertNotIn(name, ("src", "xlink:href", "srcset", "action"), tag)
            if name == "href":
                self.assertTrue((value or "").startswith("#"), f"<{tag} href={value!r}>: not a link inside the page")
            self.assertNotIn("://", value or "", f"<{tag} {name}>")
    # Accessible charts: each SVG is an image named by a <title> it carries.
    svgs = [a for t, a in page.tags if t == "svg"]
    for a in svgs:
        self.assertEqual(a.get("role"), "img")
        self.assertIn(a.get("aria-labelledby"), page.ids)
    self.assertIn("prefers-color-scheme: dark", text)
    self.assertIn("@media print", text)
    return page


class SelfContainedTest(unittest.TestCase):
    check_page = check_page

    def test_a_report_with_every_signal(self):
        data, pairs = fixture()
        text = report.render(data, pairs)
        page = self.check_page(text)
        found = sections(text)
        self.assertEqual(list(found), list(data["signals"]), "a section per signal, in the signals' order")
        for name, sig in data["signals"].items():
            body = found[name]
            self.assertIn(f">{sig['title']}</h2>", body.replace("&#x27;", "'"))
            self.assertIn(f'<p class="from">Computed from: ', body)
            self.assertIn(f'<p class="action">Points at: ', body)
            self.assertNotIn('class="empty"', body, name)
            self.assertIn("<svg", body, f"{name}: a chart")
            self.assertIn(f'href="#sig-{name}"', text, f"{name}: in the contents")
        self.assertGreaterEqual(sum(1 for t, _ in page.tags if t == "svg"), 9)
        self.assertIn("discipline report since 2026-11-01", text)
        self.assertIn("Generated 2026-11-22", text)

    def test_text_values_sit_next_to_the_bars(self):
        data, pairs = fixture()
        found = sections(report.render(data, pairs))
        # The funnel: tests raised 10, 7 fixed and 3 refuted, written in the segments and as the total.
        self.assertIn('<title>tests: fixed 7</title></rect><text class="on"', found["findings"])
        self.assertRegex(found["findings"], r'>7</text>.*>3</text>.*>10</text></svg>')
        # Weekly trends carry their values as a table too.
        self.assertIn("<tr><th>Week</th><th>raised</th><th>fixed</th><th>refuted</th><th>rejected</th></tr>",
                      found["findings"])
        self.assertIn("<tr><td>2026-W45</td>", found["findings"])
        self.assertIn("Days to answer: median 2, longest 2 (1 known).", found["assumptions"])
        self.assertIn("Started by a run and still not built: p/02.", found["tasks"])
        self.assertIn("<title>p/01: lines 2</title>", found["rework"])
        self.assertIn("Review: 2 runs, 12 agents, 20 minutes", found["cost"])

    def test_the_coverage_grid(self):
        data, pairs = fixture()
        cov = sections(report.render(data, pairs))["coverage"]
        self.assertIn("<title>core × tests: stale, reviewed 20 days ago</title>", cov)
        self.assertIn("<title>core × security: ok, reviewed 1 day ago</title>", cov)
        self.assertIn("<title>docs × tests: never, never reviewed</title>", cov)
        self.assertIn("<title>docs × security: does not apply</title>", cov)
        self.assertIn(">stale 20d</text>", cov)
        # Without the pairs (a caller with only the JSON), the section still has its summary chart.
        without = sections(report.render(data))["coverage"]
        self.assertNotIn("Units by lenses", without)
        self.assertIn("Pairs by state", without)

    def test_an_empty_repository_renders_every_empty_state(self):
        data = empty()
        text = report.render(data, [])
        self.check_page(text)
        found = sections(text)
        self.assertEqual(list(found), list(data["signals"]))
        for name, sig in data["signals"].items():
            self.assertIn(f'<p class="empty">No data: {sig["note"]}.</p>', found[name].replace("&#x27;", "'"))
            self.assertNotIn("<svg", found[name], name)
            self.assertIn("Computed from: ", found[name])
            self.assertIn("Points at: ", found[name])
        bare = report.render({"signals": {}})
        self.check_page(bare)
        self.assertIn("No signals.", bare)

    def test_time_and_cost_per_agent_step_beside_the_cost(self):
        """Task harness-independence/02: the per-step part of the cost signal, drawn in its section; the cost's
        own figures as they were."""
        from test_signals import step  # noqa: PLC0415
        data, pairs = fixture()
        before = sections(report.render(data, pairs))["cost"]
        seeded = [step("builder", T0 + i, 10.0 * (i + 1)) for i in range(5)] + [step("slicer", T0, 3, result="failed", tokens=40, cost=0.5)]
        data["signals"]["cost"] = {**data["signals"]["cost"], "steps": signals.steps_signal(seeded)}
        text = report.render(data, pairs)
        self.check_page(text)
        cost = sections(text)["cost"]
        self.assertTrue(cost.startswith(before.split("</section>", 1)[0].rsplit('<p class="from">', 1)[0]))
        self.assertIn("<h3>Time and cost per agent step</h3>", cost)
        self.assertIn("Steps: 6, 1 failed (no result). The runtime reported no tokens for 5 and no cost for 5 of them: "
                      "their cost is unknown, never estimated.", cost)
        # builder: median 30 s, 90th percentile 50 s, drawn as 30 then 20 more; the slicer has too few steps for either.
        self.assertIn("<title>builder: median 30</title>", cost)
        self.assertIn("<title>builder: to the 90th percentile 20</title>", cost)
        self.assertNotIn("<title>slicer: median", cost)
        self.assertIn("<tr><td>builder</td><td>5</td><td>150</td><td>30</td><td>50</td><td>0</td><td>–</td><td>5</td>"
                      "<td>–</td><td>5</td></tr>", cost)
        self.assertIn("<tr><td>slicer</td><td>1</td><td>3</td><td>–</td><td>–</td><td>1</td><td>40</td><td>0</td>"
                      "<td>0.5</td><td>0</td></tr>", cost)
        # Too few steps says so; none says why; a cost signal from before steps renders as it did.
        data["signals"]["cost"]["steps"] = signals.steps_signal(seeded[:2])
        self.assertIn('<p class="little">Too little data to read a trend (2 of at least 5)', sections(report.render(data, pairs))["cost"])
        data["signals"]["cost"]["steps"] = signals.steps_signal([])
        none = sections(report.render(data, pairs))["cost"]
        self.assertIn('<p class="empty">No data: no agent step logged yet', none)
        del data["signals"]["cost"]["steps"]
        self.assertEqual(sections(report.render(data, pairs))["cost"], before)

    def test_untimed_steps_are_said_to_have_no_time(self):
        """Review finding feedback#1: with every step untimed (Claude Code's workflows) no chart is drawn, and the
        section says why: their time is unknown, not too few steps (docs/SPEC.md §6.1)."""
        from test_signals import step  # noqa: PLC0415
        cost = signals.cost([], [], [])
        steps = signals.steps_signal([step("builder", T0 + i, None) for i in range(10)])
        text = report.render({"signals": {"cost": {**cost, "steps": steps}}})
        self.check_page(text)
        section = sections(text)["cost"]
        self.assertIn("No time recorded for 10 of them (the runtime gives no clock): their time is unknown.", section)
        self.assertNotIn("timed steps of a role", section)
        self.assertNotIn("<title>builder: median", section)

    def test_step_figures_are_drawn_when_the_cost_has_no_run_in_the_window(self):
        """Review finding feedback#1: steps are kept by their own start, runs by the run's, so the cost signal can
        have no data while its steps have some; the section draws them after the empty state."""
        from test_signals import step  # noqa: PLC0415
        cost = signals.cost([], [], [])
        steps = signals.steps_signal([step("builder", T0 + i, 10.0 * (i + 1)) for i in range(5)])
        text = report.render({"signals": {"cost": {**cost, "steps": steps}}})
        self.check_page(text)
        section = sections(text)["cost"]
        self.assertIn('<p class="empty">No data: ', section)
        self.assertIn("<h3>Time and cost per agent step</h3>", section)
        self.assertIn("<tr><td>builder</td><td>5</td><td>150</td>", section)
        # No steps either: the empty state alone, as before.
        empty = sections(report.render({"signals": {"cost": {**cost, "steps": signals.steps_signal([])}}}))["cost"]
        self.assertEqual(empty, sections(report.render({"signals": {"cost": cost}}))["cost"])

    def test_too_little_data_is_said(self):
        data, pairs = fixture()
        tasks = sections(report.render(data, pairs))["tasks"]
        self.assertIn('<p class="little">Too little data to read a trend (2 of at least 3); ratios are left out.</p>', tasks)

    def test_what_the_records_hold_is_escaped(self):
        """Lens names, kinds, task ids and areas come from files people and agents write: they are text,
        never markup or a reference."""
        hostile = '<script>alert(1)</script>"https://example.invalid/x\' onload="y'
        history = [row(f"t{i}", lens=hostile, unit=hostile, kind=hostile) for i in range(3)]
        pairs = [{"unit": hostile, "lens": hostile, "state": "never", "last": None}]
        data = {"generated": NOW, "since": None, "reworkDays": 14, "signals": {
            "findings": signals.findings(history, [], [hostile]), "kinds": signals.kinds(history),
            "flow": signals.flow([{"id": hostile, "accepted": T0, "started": T0, "built": T0 + DAY, "units": []}], [], {}),
            "coverage": signals.coverage(pairs, NOW)}}
        text = report.render(data, pairs)
        page = parse(text)
        self.assertEqual((page.errors, page.stack), ([], []))
        self.assertNotIn("<script", text.lower())
        for tag, attrs in page.tags:
            self.assertNotIn(tag, FORBIDDEN)
            self.assertFalse(any(name.startswith("on") for name in attrs), tag)
            for name, value in attrs.items():
                self.assertNotIn("://", value or "", f"<{tag} {name}>")
        self.assertIn(hostile, "".join(page.text), "shown as text")

    def test_long_labels_are_shortened_with_the_whole_in_the_title(self):
        long = "a-very-long-kind-of-finding-name-indeed"
        out = report.bars(report.Ids(), "x", [(long, [3])], ["n"])
        self.assertIn(f">a-very-long-kind-of-findi…<title>{long}</title></text>", out)
        self.assertIn('>3</text></svg>', out)
        self.assertEqual(report.bars(report.Ids(), "x", [], ["n"]), "")
        self.assertEqual(report.lines(report.Ids(), "x", [], ["a"], ["a"]), "")
        self.assertEqual(report.grid(report.Ids(), [], NOW), "")

    def test_a_share_chart_is_scaled_to_one_not_to_its_largest_share(self):
        # Review finding feedback#2: a 5% refuted share drew as a full bar.
        out = report.bars(report.Ids(), "x", [("tests", [0.05])], ["share"], scale=1.0)
        area = report.WIDTH - 170 - 8 - 60
        self.assertIn(f'width="{round(0.05 * area, 1)}"', out)
        self.assertIn(f'width="{float(area)}"', report.bars(report.Ids(), "x", [("tests", [0.05])], ["share"]))
        history = [row(str(i), "rejected" if i == 0 else "fixed", at=T0) for i in range(20)]
        section = report.section("findings", signals.findings(history, [], ["tests"]), report.Ids())
        self.assertIn(f'width="{round(0.05 * area, 1)}" height="16"><title>tests: refuted share 0.05', section)

    def test_a_cut_chart_says_how_many_rows_it_shows(self):
        rows = [(f"k{i}", [i + 1]) for i in range(report.ROWS_SHOWN + 5)]
        out = report.bars(report.Ids(), "x", rows, ["n"])
        self.assertIn(f"Showing the first {report.ROWS_SHOWN} of {report.ROWS_SHOWN + 5} rows.", out)
        self.assertIn(">k0<", out)
        self.assertNotIn(f">k{report.ROWS_SHOWN}<", out)
        latest = report.bars(report.Ids(), "x", rows, ["n"], latest=True)
        self.assertIn(f"Showing the latest {report.ROWS_SHOWN} of {report.ROWS_SHOWN + 5} rows.", latest)
        self.assertNotIn(">k0<", latest)
        self.assertNotIn("Showing", report.bars(report.Ids(), "x", rows[:report.ROWS_SHOWN], ["n"]))

    def test_flow_lists_every_unreviewed_task_even_past_the_chart(self):
        # Review finding feedback#1: the oldest unreviewed tasks fell out with the chart's rows.
        n = report.ROWS_SHOWN + 5
        tasks = [{"id": f"p/{i:02}", "accepted": T0, "started": T0 + i * DAY, "built": T0 + (i + 1) * DAY,
                  "units": ["core"]} for i in range(n)]
        tasks[0]["built"] = 0
        reviews = [{"unit": "core", "lens": "tests", "at": T0 + 2 * n * DAY}]
        sig = signals.flow(tasks, reviews, {"core": ["tests"]})
        self.assertTrue(sig["tasks"][0]["id"] == "p/00" and not sig["tasks"][0]["reviewed"])
        out = report.section("flow", sig, report.Ids())
        self.assertIn("Not yet built or reviewed: p/00.", out)
        self.assertIn(f"Showing the latest {report.ROWS_SHOWN} of {n} rows.", out)

    def test_one_week_and_many_weeks(self):
        one = report.lines(report.Ids(), "x", [{"week": "2026-W45", "a": 2}], ["a"], ["a"])
        self.assertNotIn("<polyline", one)
        self.assertIn('<circle class="s0" cx="334.0" cy="10.0" r="3"><title>2026-W45: a 2</title></circle>', one)
        many = [{"week": f"w{i}", "a": i} for i in range(40)]
        out = report.lines(report.Ids(), "x", many, ["a"], ["a"])
        self.assertEqual(out.count("<circle"), report.WEEKS_SHOWN)
        self.assertNotIn(">w13<", out.split("</svg>")[1])  # the latest half year only
        self.assertIn("<td>w39</td>", out)

    def test_gate_time_as_a_trend(self):
        """docs/proposals/gate-speed.md §3.1: the report draws the full gate's time as a trend."""
        data, pairs = fixture()
        out = sections(report.render(data, pairs))["gates"]
        self.assertIn("Full gate runs: 7, 6 passed, 1 failed. Median of the passing runs: 71 s; earlier half 61 s, "
                      "later half 82 s (x1.34). Affected-only runs passing: 1, median 12 s.", out)
        self.assertIn("Act: the full gate&#x27;s median grew from 61.0 s to 82.0 s", out)
        self.assertIn("<title id=", out)
        self.assertIn("Median seconds of the passing full gate per week", out)
        self.assertIn("<polyline", out)  # three weeks: a line
        self.assertIn("<tr><td>2026-W46</td><td>81</td></tr>", out)  # the weeks' medians, in a table too

    def test_a_week_without_a_gate_median_is_no_point_and_breaks_the_line(self):
        # Regression: drawn at 0, a week with no passing full gate run would read as a gate that got fast.
        day = 24 * 3600 * 1000
        t0 = 1762732800000  # 2025-11-10, a Monday
        g = signals.gate_time([gate(t0, 60), gate(t0 + 7 * day, 60), gate(t0 + 21 * day, 70), gate(t0 + 28 * day, 70)])
        svg = report.lines(report.Ids(), "Median", g["weeks"], ["median"], ["median seconds"])
        self.assertEqual(svg.count("<circle"), 4)
        self.assertNotIn(": median seconds –</title>", svg)
        polylines = re.findall(r'<polyline[^>]*points="([^"]*)"', svg)
        self.assertEqual(len(polylines), 2)  # broken at the gap week
        baseline = re.search(r'<line class="axis" x1="\d+" y1="([\d.]+)"', svg).group(1)
        ys = [y for pts in polylines for y in re.findall(r",([\d.]+)", pts)]
        ys += re.findall(r'<circle[^>]*cy="([\d.]+)"', svg)
        self.assertNotIn(float(baseline), [float(y) for y in ys])
        self.assertIn("<td>–</td>", svg)  # the table still lists the week, without a value
        # Counts are 0 in a quiet week, not missing: they stay on the line.
        runs = report.lines(report.Ids(), "Runs", g["weeks"], ["runs"], ["runs"])
        self.assertEqual((runs.count("<circle"), runs.count("<polyline")), (5, 1))

    def test_first_time_quality_by_batch_size(self):
        """docs/proposals/gate-speed.md §3.1: first-time quality by batch size, shares scaled to 1."""
        data, pairs = fixture()
        out = sections(report.render(data, pairs))["quality"]
        self.assertIn("Tasks per batch now: 1. No change to the batch size: 3 of 10 batches at this size", out)
        self.assertIn("<title>1 task per batch: share 0.67</title>", out)  # p/02 failed its first verification
        self.assertIn("<title>1 task per batch: share 1</title>", out)    # every commit gate passed first time
        self.assertIn("<tr><td>1</td><td>3</td><td>2</td>", out)
        # A batch size with too few tasks draws no share, only its counts.
        few = signals.quality([gate(T0, tasks=["a/01"]), gate(T0 + 1, tasks=["a/01"], step="commit")], [], [], [])
        section = report.section("quality", few, report.Ids())
        self.assertIn('class="little"', section)
        self.assertNotIn("<svg", section)
        self.assertIn("<tr><td>1</td><td>1</td><td>1</td>", section)

    def test_the_share_of_commits_verified(self):
        """docs/proposals/gate-speed.md §3.8: the report shows the share verified, the commits per line and
        why nothing ran; a stamp is record text, escaped."""
        data, pairs = fixture()
        out = sections(report.render(data, pairs))["verified"]
        self.assertIn("Commits since the first <code>Verified:</code> line: 6: 4 verified, 1 <code>none</code>, "
                      "1 without a line. Share verified: 0.67.", out)
        self.assertIn("<title>verified: share 0.67</title>", out)
        self.assertIn("<title>commits: verified 4</title>", out)
        self.assertIn("<title>gate, review: commits 2</title>", out)
        self.assertIn("Why nothing ran: a typo (1).", out)
        self.assertIn("<tr><th>Week</th><th>verified</th><th>none</th><th>without a line</th></tr>", out)
        hostile = signals.verified([stamped(T0, "none (<b>x</b>)"), *[stamped(T0 + i, "<i>gate</i>") for i in range(1, 6)]])
        text = report.section("verified", hostile, report.Ids())
        self.assertNotIn("<b>", text)
        self.assertNotIn("<i>", text)
        self.assertIn("&lt;b&gt;x&lt;/b&gt;", text)
        few = report.section("verified", signals.verified([stamped(T0, "gate")]), report.Ids())
        self.assertIn('class="little"', few)
        self.assertNotIn("share 1</title>", few)  # no share drawn from one commit

    def test_the_defects_that_escaped_review(self):
        """docs/proposals/harness-independence.md §3.12: the report draws what was looked at and what escaped,
        per lens, each event in a table (the fix, the commit or tree it escaped from, the lens, the days),
        what the records can't place, and the weeks; record text is escaped; without data it says so."""
        data, pairs = fixture()
        html = report.render(data, pairs)
        out = sections(html)["escaped"]
        # Its own window (harness-independence/06, docs/decisions/2026-12-30-escaped-defects-have-their-own-window-
        # retro-escapeddays-90-d.md), named in the chart and in the header beside the rework window.
        self.assertIn("Window: 90 days after the review (<code>retro.escapedDays</code>).", out)
        self.assertIn("Rework window: 14 days; escaped-defect window: 90 days.", html)
        older = report.render({k: v for k, v in data.items() if k != "escapedDays"}, pairs)  # retro data from before
        self.assertIn("Rework window: 14 days. Nothing in this file", older)
        self.assertNotIn("escaped-defect window", older)
        self.assertIn("Fixes looked at: 4; confirmed findings placed: 3. Escaped: 2 (1 fixes of reviewed lines, 1 findings "
                      "in code the same lens passed before). Share: 0.29.", out)
        self.assertIn("<title>fixes: escaped 1</title>", out)
        self.assertIn("<title>findings: not escaped 2</title>", out)
        self.assertIn("<title>escaped: share 0.29</title>", out)
        self.assertIn("<title>security: escaped 1</title>", out)
        self.assertIn("The records can't place 2 findings: 1 without a file and line", out)
        self.assertIn("<tr><td>fix</td><td>abc1234567 Fix the totals</td><td>def4567890</td><td>–</td><td>2</td></tr>", out)
        self.assertIn("<td>No &lt;b&gt;bound&lt;/b&gt; check</td><td>tree 0123456789</td><td>security</td><td>9</td>", out)
        self.assertNotIn("<b>", out)
        self.assertIn("<tr><th>Week</th><th>fixes of reviewed lines</th><th>findings in code passed before</th></tr>", out)
        none = report.section("escaped", signals.escaped([], 0, [], 0, {"noLine": 3, "noTree": 0, "noPassTree": 0}, 14),
                              report.Ids())
        self.assertIn('class="empty"', none)
        self.assertIn("3 findings they can&#x27;t place", none)
        self.assertNotIn("<svg", none)
        few = report.section("escaped", signals.escaped(ESCAPED_FIXES, 1, [], 0, {"noLine": 0, "noTree": 0, "noPassTree": 0},
                                                        14), report.Ids())
        self.assertIn('class="little"', few)
        self.assertNotIn("share", few.split("</svg>", 1)[1].split("<h3>", 1)[0])  # no share drawn from one fix

    def test_the_runs_section_is_drawn_only_when_runs_are_given(self):
        data, pairs = fixture()
        self.assertNotIn("sig-runs", report.render(data, pairs))
        rows = [{"id": "r<1>", "scope": "build", "target": "", "created": None, "seconds": None, "cost": 0.004,
                 "state": "running", "outcome": "running"}]
        text = report.render(data, pairs, rows)
        check_page(self, text)
        found = sections(text)["runs"]
        self.assertIn("<tr><td>r&lt;1&gt;</td><td>build</td><td>–</td><td>–</td><td>$0.00</td><td>running</td></tr>", found)
        self.assertIn('<p class="from">Computed from: ', found)
        self.assertIn('<p class="action">Points at: ', found)
        self.assertIn('class="empty"', sections(report.render(data, pairs, []))["runs"])

    def test_the_same_data_renders_the_same_file(self):
        data, pairs = fixture()
        self.assertEqual(report.render(data, pairs), report.render(json.loads(json.dumps(data)), pairs))


GOLDEN_FINDINGS = (
    '<section id="sig-findings" aria-labelledby="h-findings">\n'
    '<h2 id="h-findings">Findings funnel per lens</h2>\n'
    '<p class="little">Too little data to read a trend (2 of at least 10); ratios are left out.</p>\n'
    '<h3>The funnel per lens: how each raised finding ended</h3>\n'
    '<svg viewBox="0 0 640 26" width="640" height="26" role="img" aria-labelledby="t-1">'
    '<title id="t-1">Findings per lens, by outcome</title>'
    '<text x="170" y="17" text-anchor="end">tests<title>tests</title></text>'
    '<rect class="s0" x="178" y="5" width="201.0" height="16"><title>tests: fixed 1</title></rect>'
    '<text class="on" x="278.5" y="17" text-anchor="middle">1</text>'
    '<rect class="s1" x="379.0" y="5" width="201.0" height="16"><title>tests: refuted 1</title></rect>'
    '<text class="on" x="479.5" y="17" text-anchor="middle">1</text><text x="586.0" y="17">2</text></svg>'
    '<ul class="legend"><li><span class="sw s0"></span>fixed</li><li><span class="sw s1">'
    '</span>refuted</li><li><span class="sw s2"></span>rejected</li><li><span class="sw s3">'
    '</span>questions</li><li><span class="sw s4"></span>open</li></ul>\n'
    '<p>Reviewed but raised nothing: none.</p>\n'
    '<h3>Over weeks</h3>\n'
    '<svg viewBox="0 0 640 170" width="640" height="170" role="img" aria-labelledby="t-2">'
    '<title id="t-2">Findings per week</title><line class="axis" x1="44" y1="142" x2="624" y2="142"/>'
    '<line class="axis" x1="44" y1="10" x2="624" y2="10"/><text x="38" y="146" text-anchor="end">0</text>'
    '<text x="38" y="14" text-anchor="end">1</text>'
    '<text x="44.0" y="162" text-anchor="middle">2026-W45</text>'
    '<text x="624.0" y="162" text-anchor="middle">2026-W46</text>'
    '<polyline class="l0" points="44.0,10.0 624.0,10.0"/><circle class="s0" cx="44.0" cy="10.0" r="3">'
    '<title>2026-W45: raised 1</title></circle><circle class="s0" cx="624.0" cy="10.0" r="3">'
    '<title>2026-W46: raised 1</title></circle><polyline class="l1" points="44.0,10.0 624.0,142.0"/>'
    '<circle class="s1" cx="44.0" cy="10.0" r="3"><title>2026-W45: fixed 1</title></circle>'
    '<circle class="s1" cx="624.0" cy="142.0" r="3"><title>2026-W46: fixed 0</title></circle>'
    '<polyline class="l2" points="44.0,142.0 624.0,10.0"/><circle class="s2" cx="44.0" cy="142.0" r="3">'
    '<title>2026-W45: refuted 0</title></circle><circle class="s2" cx="624.0" cy="10.0" r="3">'
    '<title>2026-W46: refuted 1</title></circle><polyline class="l3" points="44.0,142.0 624.0,142.0"/>'
    '<circle class="s3" cx="44.0" cy="142.0" r="3"><title>2026-W45: rejected 0</title></circle>'
    '<circle class="s3" cx="624.0" cy="142.0" r="3"><title>2026-W46: rejected 0</title></circle></svg>'
    '<ul class="legend"><li><span class="sw s0"></span>raised</li><li><span class="sw s1">'
    '</span>fixed</li><li><span class="sw s2"></span>refuted</li><li><span class="sw s3">'
    '</span>rejected</li></ul><table><caption class="meta">Findings per week: the values</caption><tr>'
    '<th>Week</th><th>raised</th><th>fixed</th><th>refuted</th><th>rejected</th></tr><tr>'
    '<td>2026-W45</td><td>1</td><td>1</td><td>0</td><td>0</td></tr><tr><td>2026-W46</td><td>1</td>'
    '<td>0</td><td>1</td><td>0</td></tr></table>\n'
    '<p class="from">Computed from: review history and ledger.</p>\n'
    '<p class="action">Points at: A noisy lens (many refuted); one that never finds anything.</p>\n'
    '</section>'
)
GOLDEN_COVERAGE = (
    '<section id="sig-coverage" aria-labelledby="h-coverage">\n'
    '<h2 id="h-coverage">Review coverage</h2>\n'
    '<p>Pairs (unit × lens): 3: 1 ok, 0 baseline, 1 stale, 1 never reviewed. Oldest review: 5 days.</p>\n'
    '<svg viewBox="0 0 640 26" width="640" height="26" role="img" aria-labelledby="t-1">'
    '<title id="t-1">Pairs by state</title>'
    '<text x="170" y="17" text-anchor="end">pairs<title>pairs</title></text>'
    '<rect class="ok" x="178" y="5" width="134.0" height="16"><title>pairs: ok 1</title></rect>'
    '<text class="on" x="245.0" y="17" text-anchor="middle">1</text>'
    '<rect class="stale" x="312.0" y="5" width="134.0" height="16"><title>pairs: stale 1</title></rect>'
    '<text class="on" x="379.0" y="17" text-anchor="middle">1</text>'
    '<rect class="never" x="446.0" y="5" width="134.0" height="16"><title>pairs: never 1</title></rect>'
    '<text class="on" x="513.0" y="17" text-anchor="middle">1</text><text x="586.0" y="17">3</text></svg>'
    '<ul class="legend"><li><span class="sw ok"></span>ok</li><li><span class="sw baseline">'
    '</span>baseline</li><li><span class="sw stale"></span>stale</li><li><span class="sw never">'
    '</span>never</li></ul>\n'
    '<h3>Units by lenses</h3>\n'
    '<svg viewBox="0 0 348 138" width="348" height="138" role="img" aria-labelledby="t-2">'
    '<title id="t-2">Review coverage: units by lenses</title>'
    '<text transform="translate(186.0,84) rotate(-50)">tests</text>'
    '<text transform="translate(250.0,84) rotate(-50)">security</text>'
    '<text x="144" y="105" text-anchor="end">core</text>'
    '<rect class="ok" x="151" y="91" width="62" height="20">'
    '<title>core × tests: ok, reviewed 2 days ago</title></rect>'
    '<text class="on" x="182.0" y="105" text-anchor="middle">ok 2d</text>'
    '<rect class="never" x="215" y="91" width="62" height="20">'
    '<title>core × security: never, never reviewed</title></rect>'
    '<text class="on" x="246.0" y="105" text-anchor="middle">never</text>'
    '<text x="144" y="127" text-anchor="end">docs</text>'
    '<rect class="stale" x="151" y="113" width="62" height="20">'
    '<title>docs × tests: stale, reviewed 5 days ago</title></rect>'
    '<text class="on" x="182.0" y="127" text-anchor="middle">stale 5d</text>'
    '<rect class="na" x="215" y="113" width="62" height="20">'
    '<title>docs × security: does not apply</title></rect></svg><ul class="legend"><li>'
    '<span class="sw ok"></span>ok</li><li><span class="sw baseline"></span>baseline</li><li>'
    '<span class="sw stale"></span>stale</li><li><span class="sw never"></span>never</li></ul>'
    '<p class="meta">Each cell: the pair\'s state and the days since it was last reviewed.</p>\n'
    '<p class="from">Computed from: review ledger, units.</p>\n'
    '<p class="action">Points at: Where the risk is now.</p>\n'
    '</section>'
)


class GoldenTest(unittest.TestCase):
    """A small fixture, rendered exactly: a change to the drawing shows here as a diff to read."""

    maxDiff = None

    def test_the_funnel_section(self):
        history = [row("a", at=T0, kind="missing-test"), row("b", "rejected", reason="not a bug", at=T0 + 8 * DAY)]
        out = report.section("findings", signals.findings(history, [], ["tests"]), report.Ids())
        self.assertEqual(out, GOLDEN_FINDINGS)

    def test_the_coverage_section(self):
        pairs = [{"unit": "core", "lens": "tests", "state": "ok", "last": T0},
                 {"unit": "core", "lens": "security", "state": "never", "last": None},
                 {"unit": "docs", "lens": "tests", "state": "stale", "last": T0 - 3 * DAY}]
        out = report.section("coverage", signals.coverage(pairs, T0 + 2 * DAY), report.Ids(), pairs, T0 + 2 * DAY)
        self.assertEqual(out, GOLDEN_COVERAGE)


class CommandTest(unittest.TestCase):
    """`discipline report` on a real, freshly set-up repository."""

    def setUp(self):
        self.repo = Repo()

    def tearDown(self):
        self.repo.close()

    def test_a_fresh_repository(self):
        r = self.repo
        out = r.run("report")
        self.assertEqual(out.returncode, 0, out.stderr)
        path = r.root / ".claude" / "report.html"
        self.assertEqual(Path(out.stdout.strip()).resolve(), path.resolve())
        text = path.read_text(encoding="utf-8")
        page = check_page(self, text)
        self.assertEqual(page.errors, [])
        found = sections(text)
        # gates and quality were added by docs/proposals/gate-speed.md §3.1, verified by §3.8, escaped by
        # docs/proposals/harness-independence.md §3.12 (build step 4), runs by docs/proposals/dag-runner.md §3.8
        # ("`discipline report` shows the runs", build step 10).
        self.assertEqual(list(found), ["findings", "kinds", "assumptions", "tasks", "flakes", "rework", "flow",
                                       "coverage", "cost", "gates", "quality", "verified", "escaped", "runs"])
        self.assertIn('<p class="empty">No data: no run of <code>discipline run</code> in this checkout.</p>', found["runs"])
        self.assertIn('class="empty"', found["escaped"])
        self.assertIn('class="empty"', found["findings"])
        # The repository has a unit with lenses, never reviewed: the grid shows it.
        self.assertIn("<title>core × ", found["coverage"])
        self.assertIn(": never, never reviewed</title>", found["coverage"])

    def test_out_and_since(self):
        r = self.repo
        now = 1_800_000_000_000
        r.write(f"{L.review}/history.jsonl", "".join(json.dumps(x) + "\n" for x in
                                                        [row("a", at=now, kind="missing-test"), row("b", at=now + 1, kind="missing-test")]))
        out = r.run("report", "--out", "sub/dir/r.html")
        self.assertEqual(out.returncode, 0, out.stderr)
        text = (r.root / "sub/dir/r.html").read_text(encoding="utf-8")
        self.assertIn("<title>missing-test: fixed 2</title>", text)
        self.assertFalse((r.root / ".claude/report.html").exists())
        later = r.run("report", "--since", "2099-01-01", "--out", "later.html")
        self.assertEqual(later.returncode, 0, later.stderr)
        self.assertIn("discipline report since 2099-01-01", (r.root / "later.html").read_text(encoding="utf-8"))
        self.assertIn('<p class="empty">No data: no findings recorded yet',
                      sections((r.root / "later.html").read_text(encoding="utf-8"))["findings"])
        bad = r.run("report", "--since", "last week")
        self.assertEqual(bad.returncode, 2)
        self.assertIn("not a date", bad.stderr)

    def test_an_output_that_cannot_be_written(self):
        r = self.repo
        r.write("taken", "a file, not a directory\n")
        out = r.run("report", "--out", "taken/r.html")
        self.assertEqual(out.returncode, 1)
        self.assertIn("can't write", out.stderr)

    def test_runs_appear_in_the_report(self):
        r = self.repo
        made = 1_798_761_600.0  # 2027-01-01
        with mock.patch.dict(os.environ, clean_env(), clear=True):
            done = dag_runs.Run.create(r.root, made, scope={"pipeline": "build", "maxTasks": 2}, target="main", pid=2 ** 22 + 1)
            done.append({"event": "added", "at": made, "nodes": [{"id": "build:t/01", "kind": "agent", "inputs": {"role": "builder"},
                                                                  "resources": ["**"], "parents": []}], "edges": []})
            done.append({"event": "started", "at": made, "node": "build:t/01", "snapshot": ""})
            done.append({"event": "finished", "at": made + 300, "node": "build:t/01", "state": "done", "result": {},
                         "duration": 300, "cost": 1.5})
            done.append({"event": "run-stopped", "at": made + 750, "reason": "nothing left to build", "done": True})
            stopped = dag_runs.Run.create(r.root, made + 86400, scope={"pipeline": "review", "units": ["core"]},
                                          target="main", pid=2 ** 22 + 2)
            stopped.append({"event": "run-stopped", "at": made + 86400 + 60, "reason": "the step budget (2) is spent",
                            "done": False})
        out = r.run("report")
        self.assertEqual(out.returncode, 0, out.stderr)
        text = (r.root / ".claude" / "report.html").read_text(encoding="utf-8")
        check_page(self, text)
        found = sections(text)["runs"]
        self.assertIn(f"<tr><td>{done.id}</td><td>build, maxTasks 2 → main</td><td>2027-01-01</td><td>12 min</td>"
                      "<td>$1.50</td><td>ended: nothing left to build</td></tr>", found)
        self.assertIn(f"<tr><td>{stopped.id}</td><td>review, units core → main</td><td>2027-01-02</td><td>60 s</td>"
                      "<td>–</td><td>stopped: the step budget (2) is spent</td></tr>", found)
        self.assertLess(found.index(done.id), found.index(stopped.id), "oldest first")
        self.assertIn('href="#sig-runs"', text)
        later = r.run("report", "--since", "2027-01-02", "--out", "later.html")
        self.assertEqual(later.returncode, 0, later.stderr)
        found = sections((r.root / "later.html").read_text(encoding="utf-8"))["runs"]
        self.assertIn(stopped.id, found)
        self.assertNotIn(done.id, found, "--since leaves out the runs made before it")

    def test_listed_in_the_help(self):
        out = self.repo.run("--help")
        self.assertIn("discipline report [--since D] [--out PATH]", out.stdout)


if __name__ == "__main__":
    unittest.main()
