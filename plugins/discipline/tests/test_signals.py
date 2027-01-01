"""`discipline retro`: the method's signals from the records (docs/proposals/feedback-loop.md §3). The
signals are pure functions over parsed records, tested with fixtures: empty records, one run, history
from before `kind`, several weeks. Rework reads git: tested against real temporary repositories with
agent (`Task:` trailer) and human commits (E5)."""
import json
import os
import time
import re
import subprocess
import sys
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_team import Repo, clean_env  # noqa: E402
from discipline import signals, yamlconf  # noqa: E402

DAY = signals.DAY_MS
T0 = signals.parse_date("2026-11-02")  # a Monday: ISO week 2026-W45


def row(title, status="fixed", lens="tests", at=T0, unit="core", **kw):
    return {"unit": unit, "lens": lens, "file": f"src/{title}.py", "title": title, "status": status, "at": at, **kw}


class HelpersTest(unittest.TestCase):
    def test_weeks_are_iso_weeks_without_gaps(self):
        out = signals.weeks([(T0, {"a": 1}), (T0 + 15 * DAY, {"a": 2}), (T0 + 1 * DAY, {"a": 1, "b": 1})], ("a", "b"))
        self.assertEqual(out, [{"week": "2026-W45", "a": 2, "b": 1}, {"week": "2026-W46", "a": 0, "b": 0},
                               {"week": "2026-W47", "a": 2, "b": 0}])
        self.assertEqual(signals.weeks([], ("a",)), [])

    def test_weeks_across_the_new_year(self):
        start = signals.parse_date("2026-12-28")
        out = signals.weeks([(start, {"a": 1}), (start + 8 * DAY, {"a": 1.25})], ("a",))
        self.assertEqual([w["week"] for w in out], ["2026-W53", "2027-W01"])
        self.assertEqual(out[1]["a"], 1.2)  # float sums rounded to one decimal

    def test_dates_and_stamps(self):
        self.assertEqual(signals.parse_date("2026-11-03") - T0, DAY)
        for bad in ("", "2026-1-3", "yesterday", "2026-13-01"):
            with self.assertRaises(ValueError):
                signals.parse_date(bad)
        self.assertEqual(signals.stamp_ms("2026-11-02T00:00:00.000Z"), T0)
        self.assertEqual(signals.stamp_ms(""), 0)
        self.assertEqual(signals.stamp_ms("not a time"), 0)
        # A stamp without a zone is UTC, never the machine's local time (tasks.stamp_ms): pinned under a
        # zone two hours east of UTC, where reading it locally would be off by two hours.
        tz = os.environ.get("TZ")
        os.environ["TZ"] = "Etc/GMT-2"
        time.tzset()
        try:
            self.assertEqual(signals.stamp_ms("2026-11-02T00:00:00"), T0)
            self.assertEqual(signals.stamp_ms("2026-11-02T02:00:00+02:00"), T0)
        finally:
            if tz is None:
                os.environ.pop("TZ", None)
            else:
                os.environ["TZ"] = tz
            time.tzset()

    def test_the_rework_window_comes_from_the_project(self):
        self.assertEqual(signals.rework_days({}), 14)
        self.assertEqual(signals.rework_days({"retro": {"reworkDays": 7}}), 7)
        for bad in (0, -3, "7", True, 2.5, None):
            self.assertEqual(signals.rework_days({"retro": {"reworkDays": bad}}), 14, bad)
        self.assertEqual(signals.rework_days({"retro": "7"}), 14)

    def test_escaped_defects_have_a_window_of_their_own(self):
        """`retro.escapedDays` (harness-independence/06; docs/decisions/2026-12-30-escaped-defects-have-their-
        own-window-retro-escapeddays-90-d.md): default 90, read like `reworkDays`, and apart from it."""
        self.assertEqual(signals.escaped_days({}), 90)
        self.assertEqual(signals.escaped_days({"retro": {"escapedDays": 30}}), 30)
        self.assertEqual(signals.escaped_days({"retro": {"escapedDays": 1}}), 1)
        for bad in (0, -3, "30", True, False, 2.5, None, [30], {"days": 30}):
            self.assertEqual(signals.escaped_days({"retro": {"escapedDays": bad}}), 90, bad)
        self.assertEqual(signals.escaped_days({"retro": "30"}), 90)
        self.assertEqual(signals.escaped_days({"retro": None}), 90)
        # Each setting is read on its own: one doesn't move the other.
        self.assertEqual(signals.escaped_days({"retro": {"reworkDays": 7}}), 90)
        self.assertEqual(signals.rework_days({"retro": {"escapedDays": 30}}), 14)
        both = {"retro": {"reworkDays": 7, "escapedDays": 30}}
        self.assertEqual((signals.rework_days(both), signals.escaped_days(both)), (7, 30))

    def test_a_signal_without_enough_data_says_so(self):
        self.assertEqual(signals.judged("flow", 0, "nothing")["status"], "none")
        little = signals.judged("findings", 3, "nothing")
        self.assertEqual((little["status"], little["n"], little["minimum"]), ("little", 3, 10))
        self.assertIn("too little data", little["note"])
        self.assertEqual(signals.judged("findings", 10, "nothing")["status"], "ok")


class PlacementTest(unittest.TestCase):
    """Where a finding was raised, shared by escaped_findings and bench/bench.py's harvest."""

    def test_the_first_row_places_it_and_the_latest_fills_what_it_lacks(self):
        history = [{"unit": "u", "file": "a.py", "title": "t", "at": 2, "run": "later", "line": 9, "status": "fixed"},
                   {"unit": "u", "file": "a.py", "title": "t", "at": 1, "run": "first", "status": "open"},
                   {"unit": "u", "file": "b.py", "title": "t", "at": 3, "line": 4}]
        first = signals.raised_rows(history)
        self.assertEqual(set(first), {("u", "a.py", "t"), ("u", "b.py", "t")})
        f = {"unit": "u", "file": "a.py", "title": "t", "run": "later", "line": 9}
        raised, tree, line = signals.placement(f, first)
        self.assertEqual((raised["at"], tree, line), (1, "first", 9))
        unknown = {"unit": "x", "file": "c.py", "title": "t", "run": "r", "line": 2}
        self.assertEqual(signals.placement(unknown, first), (unknown, "r", 2))

    def test_a_line_is_a_positive_integer_in_a_named_file(self):
        self.assertTrue(signals.has_line("a.py", 1))
        for path, line in (("a.py", 0), ("a.py", -1), ("a.py", True), ("a.py", None), ("a.py", "3"), ("a.py", 1.0),
                           ("", 1), (None, 1)):
            self.assertFalse(signals.has_line(path, line), (path, line))


class ImportTest(unittest.TestCase):
    def test_signals_imports_the_tasks_command_module_lazily(self):
        """Imports between command modules are lazy (.agents/review-context.md): loading signals doesn't load tasks."""
        src = str(PLUGIN / "src")
        code = "import sys; sys.path.insert(0, sys.argv[1]); import discipline.signals; print('discipline.tasks' in sys.modules)"
        out = subprocess.run([sys.executable, "-c", code, src], capture_output=True, text=True, check=True)
        self.assertEqual(out.stdout.strip(), "False")


class PatchTest(unittest.TestCase):
    """The patch parser over the tricky header and content lines git writes."""

    def test_header_paths(self):
        cases = [("--- a/src/x.py", "a/", "src/x.py"), ("+++ b/src/my file.py\t", "b/", "src/my file.py"),
                 ("--- /dev/null", "a/", None), ("+++ src/x.py", "b/", None),
                 ('--- "a/src/q\\"uote.py"', "a/", 'src/q"uote.py'),
                 ('+++ "b/src/na\\303\\257ve.py"', "b/", "src/naïve.py"),
                 ('--- "a/tab\\there\\\\x"', "a/", "a/tab\there\\x"[2:]),
                 ("+++ b/naïve.py", "b/", "naïve.py"), ('+++ "b/"', "b/", "")]
        for line, prefix, want in cases:
            self.assertEqual(signals.header_path(line, prefix), want, line)

    def test_hunk_lines_are_never_read_as_headers(self):
        text = "\n".join(["diff --git a/x b/x", "--- a/x", "+++ b/x", "@@ -1,2 +1,2 @@", "--- not a header",
                          "- also gone", "+++ added", "++ more", "\\ No newline at end of file",
                          "@@ -5 +4,0 @@", "-x", "--- a/y", "+++ b/y", "@@ -0,0 +1 @@", "+new", "\x1e123"])
        got = list(signals.patch_lines(text))
        self.assertEqual([v for k, v in got if k in ("old", "new")], ["x", "x", "y", "y"])
        self.assertEqual([v for k, v in got if k == "hunk"], [(1, 2), (5, 1), (0, 0)])
        self.assertEqual([v for k, v in got if k == "-"], ["-- not a header", " also gone", "x"])
        self.assertEqual([v for k, v in got if k == "+"], ["++ added", "+ more", "new"])
        self.assertEqual(got[-1], ("other", "\x1e123"))

    def test_an_empty_line_in_a_hunk_is_an_empty_context_line(self):
        """diff.suppressBlankEmpty writes an empty context line as "" instead of " "; the hunk goes on."""
        text = "\n".join(["--- a/x.md", "+++ b/x.md", "@@ -1,2 +1,4 @@", " - [ ] A1", "", "+", "+- [ ] A2",
                          "\x1e123", ""])
        got = list(signals.patch_lines(text))
        self.assertEqual(got[3:], [(" ", " - [ ] A1"[1:]), (" ", ""), ("+", ""), ("+", "- [ ] A2"),
                                   ("other", "\x1e123"), ("other", "")])


class FindingsTest(unittest.TestCase):
    def test_empty_history(self):
        f = signals.findings([], [], ["tests", "security"])
        self.assertEqual(f["status"], "none")
        self.assertEqual([r["lens"] for r in f["lenses"]], ["tests", "security"])
        self.assertEqual((f["silent"], f["weeks"]), ([], []))
        k = signals.kinds([])
        self.assertEqual((k["status"], k["kinds"], k["unknown"]), ("none", [], 0))

    def test_the_funnel_counts_each_finding_at_its_latest_outcome(self):
        history = [row("a", "open", at=T0), row("a", "fixed", at=T0 + 1),
                   row("b", "rejected", reason="not reachable", verdict="not reachable"),
                   row("c", "rejected", reason="fixer: the spec allows it"),
                   row("d", "assumed", type="question"), row("e", "open", type="question"),
                   row("f", "open"), row("g", "fixed", lens="security")]
        ledger = [{"unit": "core", "lens": "tests", "hash": "h", "at": T0},
                  {"unit": "core", "lens": "ai", "hash": "h", "at": T0},
                  {"unit": "core", "lens": "ai", "hash": "h", "at": T0, "baseline": "adopted"},
                  {"unit": "core", "lens": "docs", "hash": "h", "at": T0, "baseline": "adopted"}]
        f = signals.findings(history, ledger, ["tests", "security", "ai", "docs"])
        tests = next(r for r in f["lenses"] if r["lens"] == "tests")
        self.assertEqual({k: tests[k] for k in ("reviews", "raised", "fixed", "refuted", "rejected", "questions", "open")},
                         {"reviews": 1, "raised": 6, "fixed": 1, "refuted": 1, "rejected": 1, "questions": 2, "open": 1})
        self.assertIsNone(tests["refutedShare"])  # 7 findings: fewer than the minimum, no ratio
        self.assertEqual(f["status"], "little")
        self.assertEqual(f["silent"], ["ai"])  # reviewed, raised nothing; a baseline isn't a review

    def test_ratios_once_there_is_enough(self):
        history = [row(f"t{i}", "rejected" if i < 3 else "fixed") for i in range(10)]
        f = signals.findings(history, [], ["tests"])
        self.assertEqual((f["status"], f["lenses"][0]["refutedShare"]), ("ok", 0.3))

    def test_several_weeks_and_since(self):
        history = [row("a", at=T0), row("b", "rejected", at=T0 + 8 * DAY), row("c", at=T0 + 22 * DAY)]
        f = signals.findings(history, [], ["tests"])
        self.assertEqual([(w["week"], w["raised"], w["fixed"], w["refuted"]) for w in f["weeks"]],
                         [("2026-W45", 1, 1, 0), ("2026-W46", 1, 0, 1), ("2026-W47", 0, 0, 0), ("2026-W48", 1, 1, 0)])
        later = signals.findings(history, [], ["tests"], since=T0 + 7 * DAY)
        self.assertEqual(later["lenses"][0]["raised"], 2)

    def test_history_from_before_kinds(self):
        history = [row("a"), row("b", kind="question"), row("c", type="question", status="question")]
        k = signals.kinds(history)
        self.assertEqual((k["status"], k["unknown"], k["kinds"]), ("none", 3, []))
        self.assertIn("none of the 3 findings has a kind", k["note"])

    def test_repeated_kinds(self):
        history = [row("a", kind="missing-test"), row("b", kind="Missing Test", lens="behaviour", unit="api"),
                   row("c", "rejected", kind="n-plus-one"), row("d"),
                   row("e", "question", kind="spec-gap"), row("e", "answered", at=T0 + 5),
                   row("f", kind="missing-test", at=T0 + 9 * DAY), row("g", kind="spec-gap", at=T0 + 9 * DAY)]
        k = signals.kinds(history)
        self.assertEqual(k["kinds"][0], {"kind": "missing-test", "count": 3, "lenses": ["behaviour", "tests"],
                                         "units": ["api", "core"], "fixed": 3})
        # The answered row carries no kind: the finding keeps the one it was raised with.
        self.assertEqual(k["repeated"], ["missing-test", "spec-gap"])
        self.assertEqual((k["unknown"], k["status"]), (1, "ok"))
        self.assertEqual([(w["week"], w["known"], w["unknown"]) for w in k["weeks"]],
                         [("2026-W45", 4, 1), ("2026-W46", 2, 0)])


class AssumptionsTest(unittest.TestCase):
    NOW = T0 + 20 * DAY

    def test_empty(self):
        a = signals.assumptions_signal([], self.NOW)
        self.assertEqual((a["status"], a["areas"], a["answerDays"]["median"]), ("none", [], None))

    def test_confirmed_and_changed_per_area_and_time_to_answer(self):
        items = [{"area": ["billing"], "state": "confirmed", "asked": T0 + 3600_000, "answered": T0 + 2 * DAY},
                 {"area": ["billing", "api"], "state": "changed", "asked": T0, "answered": T0 + 4 * DAY},
                 {"area": ["api"], "state": "changed", "asked": None, "answered": T0 + 9 * DAY},
                 {"area": ["api"], "state": "confirmed", "asked": T0, "answered": None},  # ticked, not settled
                 {"area": ["billing"], "state": "open", "asked": T0 + 10 * DAY, "answered": None},
                 {"area": ["general"], "state": "unclear", "asked": T0, "answered": None},
                 {"area": ["api"], "state": "confirmed", "asked": T0 + DAY, "answered": T0}]  # same day: 0, not negative
        a = signals.assumptions_signal(items, self.NOW)
        self.assertEqual(a["status"], "ok")
        self.assertEqual({r["area"]: (r["confirmed"], r["changed"], r["open"], r["changedShare"]) for r in a["areas"]},
                         {"api": (2, 2, 0, 0.5), "billing": (1, 1, 1, 0.5)})
        self.assertEqual(a["answerDays"], {"n": 3, "median": 2.0, "max": 4.0})
        self.assertEqual(a["openDays"], {"n": 1, "median": 10.0, "max": 10.0})
        self.assertEqual([(w["week"], w["confirmed"], w["changed"]) for w in a["weeks"]],
                         [("2026-W45", 2, 1), ("2026-W46", 0, 1)])

    def test_one_answer_is_too_little(self):
        a = signals.assumptions_signal([{"area": ["x"], "state": "changed", "asked": T0, "answered": T0}], self.NOW)
        self.assertEqual((a["status"], a["areas"][0]["changedShare"]), ("little", None))


def run(loop, started, minutes=10, agents=5, **kw):
    return {"run": f"{loop}-{started}", "loop": loop, "started": started, "finished": started + minutes * 60_000,
            "agents": agents, "repairs": kw.pop("repairs", 0), "flakes": kw.pop("flakes", []), **kw}


class RunsTest(unittest.TestCase):
    def test_no_runs(self):
        for sig in (signals.tasks_signal([], {}), signals.flakes([]), signals.cost([], [], [])):
            self.assertEqual(sig["status"], "none")
        c = signals.cost([], [row("a")], [T0])
        self.assertEqual((c["review"]["fixed"], c["build"]["built"]), (0, 0))  # nothing to divide by

    def test_one_build_run(self):
        runs = [run("build", T0, tasks=["p/01", "p/02"], repairs=1, flakes=[{"step": "repair:p/02"}])]
        t = signals.tasks_signal(runs, {"p/01": "built", "p/02": "building"})
        self.assertEqual({k: t[k] for k in ("status", "runs", "started", "built", "repairs", "repairRate", "failing")},
                         {"status": "little", "runs": 1, "started": 2, "built": 1, "repairs": 1, "repairRate": None,
                          "failing": ["p/02"]})
        f = signals.flakes(runs)
        self.assertEqual((f["steps"], f["lenses"], f["buildRuns"]), ([{"step": "repair", "flakes": 1}], [], 1))
        c = signals.cost(runs, [], [T0 + 5])
        self.assertEqual((c["build"]["agents"], c["build"]["minutes"], c["build"]["built"], c["build"]["minutesPerTask"]),
                         (5, 10.0, 1, None))  # one run: no ratio yet

    def test_runs_over_weeks(self):
        runs = [run("build", T0, tasks=["p/01", "p/02"], repairs=1),
                run("build", T0 + 8 * DAY, tasks=["p/03", "p/02"], repairs=2),
                run("review", T0 + 1, agents=12, minutes=30, flakes=[{"lens": "security", "unit": "core"}]),
                run("review", T0 + 9 * DAY, agents=None, minutes=20,
                    flakes=[{"lens": "security"}, {"lens": "tests"}]),
                run("review", T0 + 10 * DAY, agents=8, minutes=10)]
        states = {"p/01": "built", "p/02": "built", "p/03": "blocked"}
        t = signals.tasks_signal(runs, states)
        self.assertEqual((t["status"], t["started"], t["built"], t["repairRate"], t["failing"]), ("ok", 4, 2, 0.75, ["p/03"]))
        self.assertEqual([(w["week"], w["started"], w["repairs"]) for w in t["weeks"]],
                         [("2026-W45", 2, 1), ("2026-W46", 2, 2)])
        f = signals.flakes(runs)
        self.assertEqual(f["lenses"], [{"lens": "security", "flakes": 2}, {"lens": "tests", "flakes": 1}])
        self.assertEqual((f["status"], f["reviewRuns"]), ("ok", 3))
        history = [row("old", at=T0 - DAY), row("a", at=T0 + 2), row("b", at=T0 + 9 * DAY), row("c", "rejected", at=T0 + 3)]
        c = signals.cost(runs, history, [T0 - 1, T0 + 2 * DAY, T0 + 9 * DAY])
        r = c["review"]
        # The run without an agent count is left out of the agent figures, not counted as zero, and so is
        # finding b, which it fixed: agentsPerFixed is 20 agents over the 1 finding the counted runs fixed.
        # Was 10.0 (20 over both findings), which contradicted the module docstring's cost rule ("runs that
        # didn't count their agents are left out of the agent figures"), the --json contract of SPEC §6.
        self.assertEqual((r["runs"], r["agents"], r["minutes"], r["fixed"]), (3, 20, 60.0, 2))
        self.assertEqual((r["agentsPerRun"], r["minutesPerRun"], r["agentsPerFixed"], r["minutesPerFixed"]), (10.0, 20.0, 20.0, 30.0))
        b = c["build"]
        self.assertEqual((b["built"], b["agentsPerTask"], b["minutesPerTask"]), (2, 5.0, 10.0))  # built before the log: left out
        # A build run without an agent count: the task built while it ran leaves the agent figures with it.
        uncounted = runs + [run("build", T0 + 9 * DAY, agents=None, tasks=["p/04"])]
        b = signals.cost(uncounted, history, [T0 + 2 * DAY, T0 + 9 * DAY + 60_000])["build"]
        self.assertEqual((b["built"], b["agents"], b["agentsPerTask"], b["minutesPerTask"]), (2, 10, 10.0, 15.0))
        self.assertEqual([w["week"] for w in c["weeks"]], ["2026-W45", "2026-W46"])
        self.assertEqual(signals.tasks_signal(runs, states, since=T0 + 7 * DAY)["started"], 2)


def step(role, started, seconds, result="ok", **kw):
    """A step line of the runs log (`kind: step`, review.step_row's shape)."""
    return {"kind": "step", "run": "build-x", "role": role, "label": f"{role}:x", "model": "default", "promptHash": None,
            "inputs": {}, "result": result, "started": started, "seconds": seconds,
            "tokens": kw.pop("tokens", None), "cost": kw.pop("cost", None), "billing": kw.pop("billing", "unknown"), **kw}


class StepsTest(unittest.TestCase):
    """The per-step part of the cost signal (task harness-independence/02, docs/SPEC.md §6.1), over seeded logs
    with the numbers worked out by hand."""

    def test_no_steps(self):
        s = signals.steps_signal([])
        self.assertEqual((s["status"], s["n"], s["roles"], s["failed"]), ("none", 0, [], 0))
        self.assertTrue(s["note"])

    def test_per_role_time_failures_tokens_and_cost(self):
        # builder: 10 steps of 10, 20, ... 100 s. Median (50 + 60) / 2 = 55; the 90th percentile by nearest rank
        # is the 9th of the 10 sorted values (ceil(0.9 * 10) = 9): 90. Tokens reported for two (1000 + 2500),
        # cost for one (0.25); one step returned nothing.
        builder = [step("builder", T0 + i, 10.0 * (i + 1), result="failed" if i == 3 else "finished",
                        tokens={0: 1000, 1: 2500}.get(i), cost=0.25 if i == 0 else None, billing="api" if i == 0 else "unknown")
                   for i in range(10)]
        reviewer = [step("reviewer", T0 + 100 + i, s) for i, s in enumerate((5, 7, 9))]  # fewer than MINIMUM: no median
        old = step("builder", T0 - DAY, 999)  # before --since
        s = signals.steps_signal(builder + reviewer + [old], since=T0)
        self.assertEqual((s["status"], s["n"], s["failed"], s["noTokens"], s["noCost"]), ("ok", 13, 1, 11, 12))
        # `untimed` added by review finding feedback#1 (docs/SPEC.md §6.1: how many steps have no time).
        self.assertEqual(s["roles"], [
            {"role": "builder", "steps": 10, "seconds": 550.0, "medianSeconds": 55.0, "p90Seconds": 90.0, "failed": 1,
             "tokens": 3500, "noTokens": 8, "cost": 0.25, "noCost": 9, "untimed": 0},
            {"role": "reviewer", "steps": 3, "seconds": 21.0, "medianSeconds": None, "p90Seconds": None, "failed": 0,
             "tokens": None, "noTokens": 3, "cost": None, "noCost": 3, "untimed": 0}])
        # Without --since the old step counts: 11 builder steps, median the 6th value (60), p90 the 10th (100).
        b = signals.steps_signal(builder + [old])["roles"][0]
        self.assertEqual((b["steps"], b["medianSeconds"], b["p90Seconds"]), (11, 60.0, 100.0))

    def test_untimed_steps_count_but_have_no_seconds(self):
        # Steps from Claude Code's workflows carry no seconds (its runtime gives a script no clock): they count,
        # and the role's time is unknown, never 0 (docs/SPEC.md §6.1).
        r = signals.steps_signal([step("builder", T0 + i, None) for i in range(6)])["roles"][0]
        self.assertEqual((r["steps"], r["seconds"], r["medianSeconds"], r["p90Seconds"]), (6, None, None, None))

    def test_untimed_steps_are_said_to_have_no_time_not_too_few_steps(self):
        """Review finding feedback#1: 10 untimed builder steps are not "too few steps"; the retro says their
        time is unknown, and says a median needs 5 timed steps only for a role with some timed steps but too
        few (docs/SPEC.md §6.1)."""
        s = signals.steps_signal([step("builder", T0 + i, None) for i in range(10)])
        self.assertEqual((s["status"], s["untimed"], s["roles"][0]["untimed"]), ("ok", 10, 10))
        md = signals.markdown({"signals": {"cost": {**signals.cost([], [], []), "steps": s}}})
        self.assertIn("No time recorded for 10 of them (the runtime gives no clock): their time is unknown.", md)
        self.assertNotIn("timed steps of a role", md)
        self.assertNotIn("need at least", md)
        # 7 steps, 3 of them timed: the median needs 5 timed steps, and 4 have no time.
        part = [step("builder", T0 + i, 10.0 if i < 3 else None) for i in range(7)]
        s = signals.steps_signal(part)
        self.assertEqual((s["roles"][0]["medianSeconds"], s["untimed"]), (None, 4))
        md = signals.markdown({"signals": {"cost": {**signals.cost([], [], []), "steps": s}}})
        self.assertIn("No time recorded for 4 of them (the runtime gives no clock): their time is unknown. "
                      "Median and 90th percentile need at least 5 timed steps of a role.", md)
        # All timed with a median: neither is said.
        timed = signals.steps_signal([step("builder", T0 + i, 10.0) for i in range(5)])
        self.assertEqual(signals.steps_time_note(timed), "")

    def test_the_percentile_is_by_nearest_rank(self):
        self.assertEqual(signals._p90([7.0]), 7.0)
        self.assertEqual(signals._p90([3.0, 1.0, 2.0, 5.0, 4.0]), 5.0)  # ceil(4.5) = 5th
        self.assertEqual(signals._p90([float(v) for v in range(1, 21)]), 18.0)  # ceil(18) = 18th
        self.assertIsNone(signals._p90([]))

    def test_too_little_history_says_so(self):
        s = signals.steps_signal([step("fixer", T0, 30), step("fixer", T0 + 1, 50)])
        self.assertEqual((s["status"], s["minimum"]), ("little", signals.MINIMUM["steps"]))
        self.assertIn("too little data", s["note"])
        self.assertEqual((s["roles"][0]["medianSeconds"], s["roles"][0]["seconds"]), (None, 80.0))

    def test_odd_values_are_counted_apart_never_guessed(self):
        odd = [step("skeptic", T0, None), step("skeptic", T0 + 1, 4, tokens=True, cost=-1),
               step("skeptic", T0 + 2, 6, tokens=1.5, cost="free"), {"kind": "step", "started": "soon"}]
        s = signals.steps_signal(odd)
        self.assertEqual(s["n"], 3)  # a step without a start can't be placed in time
        [r] = s["roles"]
        self.assertEqual((r["seconds"], r["tokens"], r["noTokens"], r["cost"], r["noCost"]), (10.0, None, 3, None, 3))

    def test_steps_are_drawn_when_their_runs_fall_before_the_window(self):
        """Review finding feedback#1: steps are kept by their own start and loop runs by the run's, so `--since`
        can keep steps of a run it drops; the Markdown retro still draws them under a cost signal with no data."""
        cost = signals.cost([], [], [])
        self.assertEqual(cost["status"], "none")
        steps = signals.steps_signal([step("builder", T0 + i, 10.0 * (i + 1)) for i in range(5)], since=T0)
        md = signals.markdown({"signals": {"cost": {**cost, "steps": steps}}})
        self.assertIn(f"No data: {cost['note']}.", md)
        self.assertIn("### Time and cost per agent step", md)
        self.assertIn("| builder | 5 | 150.0 | 30.0 | 50.0 | 0 | – | 5 | – | 5 |", md)
        # No steps either: the empty cost section as it was.
        bare = signals.markdown({"signals": {"cost": cost}})
        self.assertEqual(signals.markdown({"signals": {"cost": {**cost, "steps": signals.steps_signal([])}}}), bare)
        self.assertNotIn("###", bare)

    def test_one_check_for_a_non_negative_number(self):
        """Review finding feedback#2: `_seconds` reads with `_measure`, so the two agree on every value."""
        for v in (0, 3, 2.5, -1, True, False, None, "3", [1]):
            m = signals._measure(v)
            self.assertEqual(signals._seconds({"seconds": v}), None if m is None else float(m), repr(v))


class FlowAndCoverageTest(unittest.TestCase):
    LENSES = {"core": ["tests", "security"], "api": ["tests"]}

    def test_reviewed_when_every_pair_is_reviewed_after_the_build(self):
        ledger = [{"unit": "core", "lens": "tests", "hash": "h", "at": T0 - 1},  # before the build
                  {"unit": "core", "lens": "tests", "hash": "h", "at": T0 + 1},
                  {"unit": "core", "lens": "security", "hash": "h", "at": T0 + 2, "baseline": "x"},
                  {"unit": "core", "lens": "security", "hash": "h", "at": T0 + 3},
                  {"unit": "core", "lens": "tests", "requeue": "checklist", "at": T0 + 4},
                  {"unit": "core", "lens": "tests", "hash": "h", "at": T0 + DAY}]
        self.assertEqual(signals.reviewed_at(T0, ["core"], self.LENSES, ledger), T0 + DAY)
        self.assertIsNone(signals.reviewed_at(T0, ["core"], self.LENSES, ledger[:5]))
        self.assertIsNone(signals.reviewed_at(0, ["core"], self.LENSES, ledger))
        # Units without lenses: nothing to review, so reviewed when built, as `discipline tasks` shows it
        # done (tasks.unreviewed is []). Was None, which contradicted reviewed_at's own contract ("as
        # `discipline tasks` judges it now", the module docstring's flow entry, the --json contract of SPEC §6).
        self.assertEqual(signals.reviewed_at(T0, ["gone"], self.LENSES, ledger), T0)
        self.assertEqual(signals.reviewed_at(T0, [], self.LENSES, []), T0)

    def test_reviewed_agrees_with_discipline_tasks(self):
        """retro's flow and `discipline tasks` share one rule (tasks.review_progress): every prefix of a
        ledger, for tasks with and without lenses, gives the same answer to "is its review done"."""
        from discipline import tasks  # noqa: PLC0415
        ledger = [{"unit": "core", "lens": "tests", "hash": "h", "at": T0 + 1},
                  {"unit": "core", "lens": "security", "hash": "h", "at": T0 + 2, "baseline": "x"},
                  {"unit": "core", "lens": "security", "hash": "h", "at": T0 + 3},
                  {"unit": "core", "lens": "tests", "requeue": "checklist", "at": T0 + 4},
                  {"unit": "api", "lens": "tests", "hash": "h", "at": T0 + 5},
                  {"unit": "core", "lens": "tests", "hash": "h", "at": T0 + 6}]
        for units in (["core"], ["api"], ["core", "api"], [], ["gone"]):
            for n in range(len(ledger) + 1):
                pending, when = tasks.review_progress(T0, units, self.LENSES, ledger[:n])
                self.assertEqual(when is not None, not pending, (units, n))
                self.assertEqual(signals.reviewed_at(T0, units, self.LENSES, ledger[:n]), when, (units, n))

    def test_a_task_without_lenses_is_reviewed_in_the_flow(self):
        rows = [{"id": "p/01", "accepted": T0, "started": T0 + DAY, "built": T0 + 2 * DAY, "units": []}]
        f = signals.flow(rows, [], self.LENSES)
        self.assertEqual((f["tasks"][0]["reviewed"], f["tasks"][0]["reviewDays"], f["medianDays"]["review"]),
                         (T0 + 2 * DAY, 0.0, 0.0))

    def test_flow_per_task(self):
        rows = [{"id": "p/01", "accepted": T0, "started": T0 + DAY, "built": T0 + 3 * DAY, "units": ["api"]},
                {"id": "p/02", "accepted": None, "started": T0 + 2 * DAY, "built": 0, "units": []},
                {"id": "p/03", "accepted": T0, "started": 0, "built": 0, "units": []}]
        ledger = [{"unit": "api", "lens": "tests", "hash": "h", "at": T0 + 5 * DAY}]
        f = signals.flow(rows, ledger, self.LENSES)
        self.assertEqual(f["status"], "little" if signals.MINIMUM["flow"] > 1 else "ok")
        self.assertEqual([(t["id"], t["waitDays"], t["buildDays"], t["reviewDays"]) for t in f["tasks"]],
                         [("p/01", 1.0, 2.0, 2.0), ("p/02", None, None, None)])
        self.assertEqual(f["medianDays"], {"wait": 1.0, "build": 2.0, "review": 2.0})
        empty = signals.flow([], [], {})
        self.assertEqual((empty["status"], empty["medianDays"]["build"]), ("none", None))

    def test_coverage(self):
        pairs = [{"unit": "core", "lens": "tests", "state": "ok", "last": T0},
                 {"unit": "core", "lens": "security", "state": "stale", "last": T0 - 4 * DAY},
                 {"unit": "api", "lens": "tests", "state": "never", "last": None},
                 {"unit": "api", "lens": "security", "state": "baseline", "last": T0 - DAY}]
        c = signals.coverage(pairs, T0 + DAY)
        self.assertEqual(c["states"], {"ok": 1, "baseline": 1, "stale": 1, "never": 1})
        self.assertEqual(c["oldestDays"], 5.0)
        self.assertEqual([(p["unit"], p["lens"], p["ageDays"]) for p in c["stale"]],
                         [("api", "tests", None), ("core", "security", 5.0), ("api", "security", 2.0)])
        self.assertEqual(signals.coverage([], T0)["status"], "none")


class MarkdownTest(unittest.TestCase):
    """Every signal's section, rendered from fixtures with data (`discipline retro` without --json)."""

    def test_every_section_with_data(self):
        now = T0 + 20 * DAY
        history = [row(f"t{i}", "rejected" if i < 3 else "fixed", kind="missing-test" if i < 2 else None)
                   for i in range(10)]
        items = [{"area": ["billing"], "state": "confirmed", "asked": T0, "answered": T0 + 2 * DAY},
                 {"area": ["billing"], "state": "open", "asked": T0 + 10 * DAY, "answered": None}]
        runs = [run("build", T0, tasks=["p/01", "p/02"], repairs=1, flakes=[{"step": "repair:p/02"}]),
                run("review", T0 + 1, flakes=[{"lens": "tests"}])]
        task_rows = [{"id": "p/01", "accepted": T0, "started": T0 + DAY, "built": T0 + 2 * DAY, "units": ["core"]},
                     {"id": "p/02", "accepted": T0, "started": T0 + DAY, "built": 0, "units": ["core"]}]
        events = [{"sha": "abc", "at": T0 + DAY, "task": "p/01", "taskCommit": "def", "lines": 2, "afterDays": 1.0}]
        data = {"version": 1, "generated": now, "since": "2026-11-01", "reworkDays": 14, "signals": {
            "findings": signals.findings(history, [], ["tests"]),
            "kinds": signals.kinds(history),
            "assumptions": signals.assumptions_signal(items, now),
            "tasks": signals.tasks_signal(runs, {"p/01": "built", "p/02": "building"}),
            "flakes": signals.flakes(runs),
            "rework": signals.rework(events, 1, 14),
            "flow": signals.flow(task_rows, [], {"core": ["tests"]}),
            "coverage": signals.coverage([{"unit": "core", "lens": "tests", "state": "stale", "last": T0}], now),
            "cost": {**signals.cost(runs, history, [T0 + DAY]),
                     "steps": signals.steps_signal([step("builder", T0 + i, 10.0 * (i + 1)) for i in range(5)]
                                                   + [step("slicer", T0, 3, result="failed", tokens=40, cost=0.5)])},
        }}
        self.assertTrue(all(sig["status"] != "none" for sig in data["signals"].values()))
        md = signals.markdown(data)
        for line in ("### Time and cost per agent step",
                     "Steps: 6, 1 failed (no result); the runtime reported no tokens for 5 and no cost for 5 "
                     "(their cost unknown, never estimated).",
                     "| builder | 5 | 150.0 | 30.0 | 50.0 | 0 | – | 5 | – | 5 |",
                     "| slicer | 1 | 3.0 | – | – | 1 | 40 | 0 | 0.5 | 0 |"):
            self.assertIn(line, md)
        for line in ("# Retro since 2026-11-01", "| tests | 0 | 10 | 7 | 3 | 0 | 0 | 0 | 0.3 |",
                     "| missing-test | 2 | 0 | tests | core |",
                     "| billing | 1 | 0 | 1 | – |",
                     "Days to answer: median 2.0, longest 2.0 (1 known). Open questions have waited: median 10.0, "
                     "longest 10.0 days (1 known).",
                     "Build runs: 1; tasks started: 2; built now: 1; repairs: 1 (per task started: –).",
                     "Started by a run and still not built: p/02.",
                     "Verifiers without a verdict, per lens: tests 1.", "Build steps that returned nothing: repair 1.",
                     "| p/01 | 2 |", "Median days: accepted to started 1.0, started to built 1.0, built to reviewed –.",
                     "| p/01 | 1.0 | 1.0 | pending |", "| p/02 | 1.0 | – | – |",
                     "| core | tests | stale | 20.0 |",
                     "Review: 1 runs, 5 agents, 10.0 minutes, 0 findings fixed;",
                     "Build: 1 runs, 5 agents, 10.0 minutes, 1 tasks built;"):
            self.assertIn(line, md)
        self.assertIn("Too little data to read a trend (1 of at least 3)", md)


BASE = 1_800_000_000  # seconds: commits dated from here on


class ReworkTest(unittest.TestCase):
    """Rework against a real repository: agent commits carry a `Task:` trailer, people's don't."""

    def setUp(self):
        self.repo = Repo()

    def tearDown(self):
        self.repo.close()

    def commit(self, files: dict, day: float, task: str = "") -> str:
        for rel, text in files.items():
            self.repo.write(rel, text)
        self.repo.git("add", "-A")
        msg = ["-m", f"change on day {day}"] + (["-m", f"Task: {task}"] if task else [])
        self.repo.git("commit", "-q", f"--date=@{int(BASE + day * 86400)} +0000", *msg)
        return self.repo.git("rev-parse", "HEAD").strip()

    def lines(self, *values) -> str:
        return "".join(f"{v}\n" for v in values)

    def test_people_changing_an_agents_lines_within_the_window(self):
        agent = self.commit({"src/x.py": self.lines(1, 2, 3, 4, 5), "docs/note.md": "agent\n"}, 0, task="p/01")
        self.commit({"src/x.py": self.lines(1, "two", 3, 4, 5, 6)}, 1, task="p/02")  # another task: not rework
        self.commit({"src/x.py": self.lines(1, "two", "three", 4, 5, 6, 7)}, 3)      # one agent line changed, one added
        self.commit({"src/x.py": self.lines(1, "two", "three", 5, 6, 7)}, 4)         # one agent line deleted
        self.commit({"docs/note.md": "person\n"}, 4)                                 # records: not rework
        self.commit({"src/x.py": self.lines("one", "two", "three", 5, 6, 7)}, 30)    # outside the window
        events = signals.rework_events(self.repo.root, 14)
        self.assertEqual([(e["task"], e["lines"], e["afterDays"]) for e in events], [("p/01", 1, 3.0), ("p/01", 1, 4.0)])
        self.assertEqual(events[0]["taskCommit"], agent[:10])
        r = signals.rework(events, 2, 14)
        self.assertEqual((r["status"], r["lines"], r["tasks"]), ("ok", 2, [{"task": "p/01", "lines": 2}]))
        self.assertEqual(sum(w["lines"] for w in r["weeks"]), 2)
        longer = signals.rework_events(self.repo.root, 40)
        self.assertEqual(sum(e["lines"] for e in longer), 3)
        self.assertEqual(signals.rework_events(self.repo.root, 14, since=(BASE + 3.5 * 86400) * 1000)[0]["afterDays"], 4.0)

    def git_at(self, day: float, *args: str) -> None:
        """A git command whose commits are dated `day` (a merge takes no --date)."""
        stamp = f"@{int(BASE + day * 86400)} +0000"
        env = {**clean_env(), "GIT_AUTHOR_DATE": stamp, "GIT_COMMITTER_DATE": stamp}
        subprocess.run(["git", *args], cwd=self.repo.root, check=True, capture_output=True, text=True, env=env)

    def test_a_merge_counts_the_branchs_rework_once(self):
        self.commit({"src/x.py": self.lines(1, 2, 3)}, 0, task="p/01")
        self.repo.git("checkout", "-q", "-b", "fix")
        self.commit({"src/x.py": self.lines(1, "two", 3)}, 1)
        self.repo.git("checkout", "-q", "main")
        self.git_at(2, "merge", "-q", "--no-ff", "-m", "merge fix", "fix")
        events = signals.rework_events(self.repo.root, 14)
        self.assertEqual([(e["task"], e["lines"], e["afterDays"]) for e in events], [("p/01", 1, 1.0)])

    def test_a_commit_with_several_tasks_and_a_deleted_file(self):
        agent = self.commit({"src/x.py": self.lines(1, 2, 3), "src/y.py": self.lines(1)}, 0, task="p/01\nTask: p/02")
        (self.repo.root / "src/x.py").unlink()
        self.commit({}, 2)
        events = signals.rework_events(self.repo.root, 14)
        self.assertEqual([(e["task"], e["taskCommit"], e["lines"]) for e in events], [("p/01,p/02", agent[:10], 3)])
        self.assertEqual(signals.rework(events, 1, 14)["tasks"], [{"task": "p/01,p/02", "lines": 3}])

    def test_lines_that_look_like_patch_headers(self):
        self.commit({"src/x.sql": self.lines("-- a comment", "++ y", 3), "src/z.py": self.lines(1, 2)}, 0, task="p/01")
        self.commit({"src/x.sql": self.lines(3), "src/z.py": self.lines(1, "two")}, 1)
        self.assertEqual(sum(e["lines"] for e in signals.rework_events(self.repo.root, 14)), 3)

    def test_the_users_git_config_does_not_change_what_is_read(self):
        """diff.noprefix, diff.mnemonicPrefix, an external diff and a textconv driver change porcelain
        diffs; paths with a space (a trailing TAB on the header), non-ASCII characters (quoted octal by
        default) and a quote (always C-quoted) change the headers. Rework and first_added still read them."""
        r = self.repo
        r.git("config", "diff.noprefix", "true")
        r.git("config", "diff.mnemonicPrefix", "true")
        r.git("config", "diff.external", "echo nothing to see")
        r.git("config", "diff.shifted.textconv", "sh -c 'echo header; cat \"$0\"'")  # moves every line down one
        r.write(".gitattributes", "*.txt diff=shifted\n")
        names = ["src/my file.py", "src/naïve.py", 'src/q"uote.py', "src/notes.txt"]
        self.commit({n: self.lines(1, 2) for n in names}, 0, task="p/01")
        self.commit({n: self.lines("one", 2) for n in names}, 1)
        events = signals.rework_events(r.root, 14)
        self.assertEqual([(e["task"], e["lines"]) for e in events], [("p/01", len(names))])
        added = signals.first_added(r.root, "src", re.compile(r"^(one)$"))
        self.assertEqual(sorted(added), sorted((n, "one") for n in names))

    def test_a_blank_context_line_with_suppress_blank_empty(self):
        """diff.suppressBlankEmpty drops the space of an empty context line; an item added after one is
        still found."""
        r = self.repo
        r.git("config", "diff.suppressBlankEmpty", "true")
        self.commit({"notes/a.md": self.lines("- [ ] **A1. one**", "")}, 0)
        self.commit({"notes/a.md": self.lines("- [ ] **A1. one**", "", "- [ ] **A2. two**")}, 1)
        added = signals.first_added(r.root, "notes", re.compile(r"^- \[ \] \*\*(A\d+)\."))
        self.assertEqual(sorted(added), [("notes/a.md", "A1"), ("notes/a.md", "A2")])

    def test_no_task_commits(self):
        self.commit({"src/x.py": "1\n"}, 0)
        self.commit({"src/x.py": "2\n"}, 1)
        self.assertEqual(signals.rework_events(self.repo.root, 14), [])
        self.assertEqual(signals.rework([], 0, 14)["status"], "none")

    def test_retro_on_a_fresh_repository(self):
        out = self.repo.run("retro", "--json")
        self.assertEqual(out.returncode, 0, out.stderr)
        data = json.loads(out.stdout)
        self.assertEqual((data["version"], data["since"], data["reworkDays"]), (1, None, 14))
        self.assertEqual((data["escapedDays"], data["signals"]["escaped"]["days"]), (90, 90))  # harness-independence/06
        # gates and quality were added by docs/proposals/gate-speed.md §3.1, verified by §3.8, escaped by
        # docs/proposals/harness-independence.md §3.12 (new keys, none renamed).
        self.assertEqual(list(data["signals"]), ["findings", "kinds", "assumptions", "tasks", "flakes", "rework", "flow",
                                                 "coverage", "cost", "gates", "quality", "verified", "escaped"])
        for name, sig in data["signals"].items():
            self.assertTrue({"title", "from", "action", "status", "note", "n", "minimum"} <= set(sig), name)
            if name != "coverage":
                self.assertEqual(sig["status"], "none", name)
                self.assertTrue(sig["note"], name)
        self.assertEqual(data["signals"]["coverage"]["states"]["never"], data["signals"]["coverage"]["pairs"])
        self.assertEqual(data["signals"]["cost"]["steps"]["status"], "none")  # harness-independence/02
        md = self.repo.run("retro").stdout
        self.assertIn("# Retro", md)
        self.assertIn("No data: no findings recorded yet", md)
        for sig in data["signals"].values():
            self.assertIn(f"## {sig['title']}", md)

    def test_the_window_comes_from_project_yaml_despite_another_wrong_setting(self):
        # Regression (review feedback#1, #2): `_project` checked the schema, so `gate: 5` silently dropped
        # the retro windows to their defaults; and no test read them from project.yaml.
        r = self.repo
        project = r.read_config("project")
        r.write(".claude/review/project.yaml", yamlconf.dumps({**project, "gate": 5,
                                                               "retro": {"reworkDays": 30, "escapedDays": 20}}))
        data = json.loads(r.run("retro", "--json").stdout)
        self.assertEqual((data["reworkDays"], data["signals"]["escaped"]["days"]), (30, 20))
        r.write(".claude/review/project.json", json.dumps(project))  # two files: the documented fallback
        data = json.loads(r.run("retro", "--json").stdout)
        self.assertEqual((data["reworkDays"], data["signals"]["escaped"]["days"]), (14, 90))

    def test_retro_reads_the_records_and_the_window(self):
        r = self.repo
        project = r.read_config("project")
        project["retro"] = {"reworkDays": 40, "escapedDays": 120}
        r.write_config("project", project)
        now = BASE * 1000
        r.write(".claude/review/history.jsonl", "".join(json.dumps(x) + "\n" for x in [
            row("a", at=now, kind="missing-test"), row("b", at=now + 1, kind="missing-test"), row("c", "rejected", at=now + 2)]))
        # The run's agent steps beside it (harness-independence/02) leave every loop-run signal as it was.
        r.write(".claude/review/runs.jsonl", json.dumps(run("review", now - 1, flakes=[{"lens": "tests"}])) + "\n"
                + "".join(json.dumps({**step("reviewer", now + i, 20 + i), "run": f"review-{now - 1}"}) + "\n" for i in range(2)))
        self.commit({"src/x.py": "1\n"}, 0, task="p/01")
        self.commit({"src/x.py": "2\n"}, 20)
        data = json.loads(r.run("retro", "--json").stdout)
        s = data["signals"]
        self.assertEqual((data["reworkDays"], data["escapedDays"], s["escaped"]["days"]), (40, 120, 120))
        self.assertEqual((s["rework"]["lines"], s["rework"]["taskCommits"]), (1, 1))
        self.assertEqual(s["kinds"]["repeated"], ["missing-test"])
        self.assertEqual(s["flakes"]["lenses"], [{"lens": "tests", "flakes": 1}])
        self.assertEqual(s["cost"]["review"]["fixed"], 2)
        self.assertEqual((s["cost"]["review"]["runs"], s["cost"]["n"], s["flakes"]["n"]), (1, 1, 1))
        self.assertEqual((s["cost"]["steps"]["n"], s["cost"]["steps"]["roles"][0]["seconds"]), (2, 41.0))
        since = json.loads(r.run("retro", "--json", "--since", "2099-01-01").stdout)
        self.assertEqual(since["since"], "2099-01-01")
        self.assertEqual(since["signals"]["findings"]["status"], "none")
        md = r.run("retro").stdout
        self.assertIn("| missing-test | 2 |", md)
        bad = r.run("retro", "--since", "last week")
        self.assertEqual(bad.returncode, 2)
        self.assertIn("not a date", bad.stderr)

    def test_assumptions_from_the_checklists_and_git(self):
        r = self.repo
        r.write("docs/proposals/billing.md", "---\ntitle: Billing\nstatus: accepted\ndate: 2026-11-01\narea: [billing]\n---\n\n## Summary\n")
        r.write("docs/assumptions/billing.md", "# Assumptions: Billing\n\n## Open\n\n"
                "- [ ] **A1. Round?** — built\n  - [x] Up _(recommended, built)_\n  - [ ] Down\n  - [ ] Other:\n\n"
                "- [ ] **A2. Gaps?** — built\n  - [x] No _(recommended, built)_\n  - [ ] Yes\n  - [ ] Other:\n")
        self.commit({}, 0)
        text = (r.root / "docs/assumptions/billing.md").read_text()
        day3 = "2027-01-18"  # BASE is 2027-01-15
        text = text.replace("- [ ] **A2. Gaps?** — built\n  - [x] No _(recommended, built)_\n  - [ ] Yes\n  - [ ] Other:\n", "")
        text += f"\n## Settled\n\n- A2. Gaps? → Yes (changed from what was built) (Ann, {day3}) → docs/decisions/x.md\n"
        r.write("docs/assumptions/billing.md", text)
        self.commit({}, 3)
        items = sorted(json.loads(r.run("retro", "--json").stdout)["signals"]["assumptions"]["areas"], key=str)
        self.assertEqual(items, [{"area": "billing", "confirmed": 0, "changed": 1, "open": 1, "changedShare": None}])
        a = json.loads(r.run("retro", "--json").stdout)["signals"]["assumptions"]
        self.assertEqual(a["answerDays"], {"n": 1, "median": 3.0, "max": 3.0})
        self.assertEqual(a["openDays"]["n"], 1)


class FlowFromTheRepositoryTest(unittest.TestCase):
    def setUp(self):
        from test_tasks import TaskRepo  # noqa: PLC0415
        self.repo = TaskRepo()

    def tearDown(self):
        self.repo.close()

    def test_accepted_is_when_the_task_file_was_committed(self):
        r = self.repo
        r.ok("tasks", "new", "Numbers", "--proposal", "invoicing", "--owns", "src/billing/")
        r.ok("tasks", "set", "invoicing/01", "ready")
        r.commit("tasks")
        r.ok("tasks", "start", "invoicing/01")
        task = json.loads(r.ok("retro", "--json"))["signals"]["flow"]["tasks"][0]
        self.assertEqual(task["id"], "invoicing/01")
        self.assertIsNotNone(task["accepted"])
        self.assertEqual(task["waitDays"], 0.0)
        self.assertIsNone(task["built"])

    def test_gate_runs_are_read_from_the_runs_log_beside_the_loop_runs(self):
        """`tasks built` logs its gate run in runs.jsonl; retro reads it as a gate run, and the loop-run
        signals (flakes, cost) don't count it as a run (docs/proposals/gate-speed.md §3.1)."""
        r = self.repo
        r.ok("tasks", "new", "Numbers", "--proposal", "invoicing", "--owns", "src/billing/")
        r.ok("tasks", "set", "invoicing/01", "ready")
        r.commit("tasks")
        r.ok("tasks", "start", "invoicing/01")
        r.write("src/billing/numbers.py", "seq = 1\n")
        r.write("src/billing/test_numbers.py", "def test(): pass\n")
        r.ok("tasks", "built", "invoicing/01")
        s = json.loads(r.ok("retro", "--json"))["signals"]
        self.assertEqual((s["gates"]["runs"], s["gates"]["passed"], s["gates"]["status"]), (1, 1, "little"))
        self.assertEqual((s["quality"]["n"], s["quality"]["sizes"][0]["size"], s["quality"]["sizes"][0]["firstTime"]),
                         (1, 1, 1))
        self.assertEqual((s["flakes"]["status"], s["cost"]["status"], s["tasks"]["runs"]), ("none", "none", 0))
        md = r.ok("retro")
        self.assertIn("## Gate time", md)
        self.assertIn("## First-time quality per batch size", md)


def gate(started, seconds=60.0, passed=True, scope="full", tasks=(), step="verify"):
    return {"kind": "gate", "started": started, "seconds": seconds, "passed": passed, "scope": scope,
            "tree": "t", "tasks": list(tasks), "step": step}


class GateTimeTest(unittest.TestCase):
    """The gate-time signal over fixture histories (docs/proposals/gate-speed.md §3.1, §5)."""

    def test_no_gate_runs(self):
        g = signals.gate_time([])
        self.assertEqual((g["status"], g["runs"], g["median"], g["change"], g["growing"]), ("none", 0, None, None, False))
        self.assertIn("no gate run logged yet", g["note"])
        failing = signals.gate_time([gate(T0, 5, passed=False), gate(T0 + 1, 7, passed=False)])
        self.assertEqual((failing["status"], failing["runs"], failing["failed"]), ("none", 2, 2))
        self.assertIn("none of the 2 full gate runs logged passed", failing["note"])

    def test_too_few_runs_to_say_whether_it_grows(self):
        g = signals.gate_time([gate(T0 + i * DAY, s) for i, s in enumerate((40, 90, 60))])
        self.assertEqual((g["status"], g["n"], g["minimum"]), ("little", 3, 6))
        self.assertEqual(g["median"], 60.0)  # the median is a fact; the trend needs enough runs
        self.assertEqual((g["firstMedian"], g["lastMedian"], g["change"], g["growing"], g["advice"]),
                         (None, None, None, False, ""))

    def test_a_growing_gate_says_when_to_act(self):
        secs = (60, 62, 61, 80, 82, 90)
        g = signals.gate_time([gate(T0 + i * 3 * DAY, s) for i, s in enumerate(secs)])
        self.assertEqual((g["status"], g["firstMedian"], g["lastMedian"], g["change"], g["growing"]),
                         ("ok", 61.0, 82.0, 1.34, True))
        self.assertIn("grew from 61.0 s to 82.0 s", g["advice"])
        self.assertEqual([(w["week"], w["runs"], w["median"]) for w in g["weeks"]],
                         [("2026-W45", 3, 61.0), ("2026-W46", 2, 81.0), ("2026-W47", 1, 90.0)])

    def test_a_week_without_a_passing_full_run_has_no_median(self):
        # Regression: a gap week (quiet, or only failing runs) has no median, and the retro says '–', not 'None'.
        gates = [gate(T0, 60), gate(T0 + 7 * DAY, 60), gate(T0 + 14 * DAY, 5, passed=False), gate(T0 + 21 * DAY, 70),
                 gate(T0 + 28 * DAY, 70)]
        g = signals.gate_time(gates)
        self.assertEqual([w["median"] for w in g["weeks"]], [60.0, 60.0, None, 70.0, 70.0])
        md = signals.markdown({"since": None, "signals": {"gates": g}})
        self.assertIn("Median seconds per week: 2026-W45: 60.0, 2026-W46: 60.0, 2026-W47: –, 2026-W48: 70.0, "
                      "2026-W49: 70.0.", md)
        self.assertNotIn("None", md)

    def test_a_steady_gate_is_not_growing(self):
        g = signals.gate_time([gate(T0 + i * DAY, s) for i, s in enumerate((60, 70, 65, 66, 64, 71))])
        self.assertEqual((g["change"], g["growing"], g["advice"]), (1.02, False, ""))

    def test_failing_affected_malformed_and_earlier_runs(self):
        gates = [gate(T0 - DAY, 500),  # before --since
                 gate(T0, 1, passed=False),  # a failing run stops early: not timed
                 gate(T0 + 1, 50), gate(T0 + 2, 10, scope="affected"), gate(T0 + 3, 12, scope="affected"),
                 gate(T0 + 4, 30, scope="affected", passed=False),
                 {"kind": "gate", "started": T0 + 5, "seconds": "slow", "passed": True},  # unreadable: left out
                 {"kind": "gate", "seconds": 9, "passed": True},                         # no start: left out
                 {"kind": "gate", "started": T0 + 6, "seconds": 70, "passed": True}]     # no scope: a full run
        g = signals.gate_time(gates, since=T0)
        self.assertEqual((g["runs"], g["passed"], g["failed"], g["median"]), (3, 2, 1, 60.0))
        self.assertEqual(g["affected"], {"n": 2, "median": 11.0})


class QualityTest(unittest.TestCase):
    """First-time quality per batch size over fixture histories, with "too few to say"
    (docs/proposals/gate-speed.md §3.1, §5; decision 2026-12-14-gate-speed-answers-...: 10 batches)."""

    @staticmethod
    def singles(n, start=0, fail_verify=(), fail_commit=()):
        """n tasks built and committed one at a time: ids p/<start+i>."""
        out, rows = [], []
        for i in range(start, start + n):
            tid, at = f"p/{i:02d}", T0 + i * DAY
            if tid in fail_verify:
                out.append(gate(at, tasks=[tid], passed=False))
            out.append(gate(at + 1, tasks=[tid]))
            if tid in fail_commit:
                out.append(gate(at + 2, tasks=[tid], step="commit", passed=False))
            out.append(gate(at + 3, tasks=[tid], step="commit"))
            rows.append({"id": tid, "built": at + 1, "units": ["core"]})
        return out, rows

    def test_nothing_verified_through_the_gate(self):
        q = signals.quality([], [], [], [])
        self.assertEqual((q["status"], q["sizes"], q["batch"]["current"], q["batch"]["propose"]), ("none", [], None, None))
        # Gate runs without tasks (a gate run by hand) say nothing about first-time quality.
        self.assertEqual(signals.quality([gate(T0), gate(T0, step="")], [], [], [])["status"], "none")

    def test_one_task_at_a_time(self):
        gates, rows = self.singles(4, fail_verify=("p/01",), fail_commit=("p/02",))
        history = [row("a", at=T0 + DAY + 5), row("b", "rejected", reason="fixer: out of scope", at=T0 + DAY + 6),
                   row("c", "rejected", reason="not a bug", at=T0 + DAY + 7),  # refuted: not confirmed
                   row("d", "question", at=T0 + DAY + 8), row("e", unit="api", at=T0 + DAY + 9)]
        events = [{"task": "p/03", "lines": 4}, {"task": "p/99", "lines": 50}]  # p/99: never verified through a gate
        q = signals.quality(gates, rows, history, events)
        [one] = q["sizes"]
        self.assertEqual({k: one[k] for k in one}, {
            "size": 1, "tasks": 4, "firstTime": 3, "firstTimeShare": 0.75, "findings": 2, "findingsPerTask": 0.5,
            "batches": 4, "batchesFirstTime": 3, "batchFirstTimeShare": 0.75, "reworkLines": 4, "reworkPerTask": 1.0})
        self.assertEqual(q["status"], "ok")
        self.assertEqual(q["batch"], {"current": 1, "propose": None,
                                      "why": "4 of 10 batches at this size, none worse than one task at a time"})

    def test_ten_healthy_batches_may_grow(self):
        gates, rows = self.singles(10)
        b = signals.quality(gates, rows, [], [])["batch"]
        self.assertEqual((b["current"], b["propose"]), (1, "larger"))
        self.assertIn("10 batches of 1 task,", b["why"])
        gates, rows = self.singles(9)
        self.assertIsNone(signals.quality(gates, rows, [], [])["batch"]["propose"])

    def batch(self, ids, at, fail_verify=(), commit_passes=True):
        out = []
        for tid in ids:
            if tid in fail_verify:
                out.append(gate(at, tasks=[tid], passed=False))
            out.append(gate(at + 1, tasks=[tid]))
        if not commit_passes:
            out.append(gate(at + 2, tasks=ids, step="commit", passed=False))
        out.append(gate(at + 3, tasks=list(reversed(ids)), step="commit"))  # the same batch, in any order
        return out, [{"id": t, "built": at + 1, "units": ["core"]} for t in ids]

    def test_a_worse_batch_size_proposes_a_smaller_batch(self):
        gates, rows = self.singles(4)
        g2, r2 = self.batch(["p/10", "p/11", "p/12"], T0 + 20 * DAY, fail_verify=("p/10", "p/11"))
        q = signals.quality(gates + g2, rows + r2, [], [{"task": "p/10,p/11,p/12", "lines": 9}])
        three = q["sizes"][1]
        self.assertEqual((three["size"], three["tasks"], three["firstTime"], three["firstTimeShare"], three["batches"],
                          three["batchFirstTimeShare"], three["reworkLines"], three["reworkPerTask"]),
                         (3, 3, 1, 0.33, 1, None, 9, 3.0))  # one batch: too few batches for a batch share
        b = q["batch"]
        self.assertEqual((b["current"], b["propose"]), (3, "smaller"))
        self.assertIn("tasks verified first time 0.33 against 1.0", b["why"])
        self.assertIn("reworked lines per task 3.0 against 0.0", b["why"])

    def test_findings_per_task_count_for_the_task_built_last_into_the_unit(self):
        gates, rows = self.singles(3)
        g2, r2 = self.batch(["p/10", "p/11", "p/12"], T0 + 20 * DAY)
        # Three findings after the batch was built, in core: p/12 (built last of the batch, by id order
        # at the same time) takes them, so the batch's findings per task are 1.0 against 0.0.
        history = [row(f"f{i}", at=T0 + 20 * DAY + 10 + i) for i in range(3)] + [row("old", at=T0 + DAY + 5)]
        q = signals.quality(gates + g2, rows + r2, history, [])
        one, three = q["sizes"]
        self.assertEqual((one["findings"], three["findings"], three["findingsPerTask"]), (1, 3, 1.0))
        self.assertEqual(q["batch"]["propose"], "smaller")
        self.assertIn("confirmed findings per task 1.0 against 0.33", q["batch"]["why"])

    def test_too_few_to_say(self):
        gates, rows = self.singles(2)  # two single tasks: too few for a baseline
        g2, r2 = self.batch(["p/10", "p/11"], T0 + 20 * DAY, fail_verify=("p/10", "p/11"), commit_passes=False)
        q = signals.quality(gates + g2, rows + r2, [], [])
        self.assertEqual(q["status"], "ok")  # four tasks in all
        self.assertTrue(all(r["firstTimeShare"] is None for r in q["sizes"]))  # but no size has three
        self.assertEqual(q["batch"], {"current": 2, "propose": None,
                                      "why": "too few tasks to compare with one task at a time"})
        little = signals.quality(*self.singles(2), [], [])
        self.assertEqual((little["status"], little["minimum"]), ("little", 3))

    def test_a_healthy_larger_batch_may_grow_after_ten_batches(self):
        gates, rows = self.singles(3)
        for b in range(10):
            ids = [f"q/{b}{i}" for i in range(2)]
            g2, r2 = self.batch(ids, T0 + (30 + b) * DAY)
            gates, rows = gates + g2, rows + r2
        b = signals.quality(gates, rows, [], [])["batch"]
        self.assertEqual((b["current"], b["propose"]), (2, "larger"))
        self.assertIn("10 batches of 2 tasks", b["why"])

    def test_since_keeps_later_gate_runs(self):
        gates, rows = self.singles(4)
        self.assertEqual(signals.quality(gates, rows, [], [], since=T0 + 2 * DAY)["n"], 2)

    def test_markdown_sections(self):
        gates, rows = self.singles(4, fail_verify=("p/01",))
        data = {"since": None, "signals": {
            "gates": signals.gate_time([gate(T0 + i * 3 * DAY, s) for i, s in enumerate((60, 62, 61, 80, 82, 90))]),
            "quality": signals.quality(gates, rows, [], [])}}
        md = signals.markdown(data)
        for line in ("## Gate time", "Full gate runs: 6, 6 passed, 0 failed. Median of the passing runs: 71.0 s; earlier "
                     "half 61.0 s, later half 82.0 s (x1.34).", "Act: the full gate's median grew from 61.0 s to 82.0 s",
                     "Median seconds per week: 2026-W45: 61.0, 2026-W46: 81.0, 2026-W47: 90.0.",
                     "## First-time quality per batch size", "| 1 | 4 | 3 | 0.75 | 0.0 | 4 | 4 | 1.0 | 0.0 |",
                     "Tasks per batch now: 1. No change to the batch size: 4 of 10 batches"):
            self.assertIn(line, md)
        quiet = signals.markdown({"since": None, "signals": {"gates": signals.gate_time([gate(T0 + i, 60) for i in range(6)])}})
        self.assertIn("Not growing: nothing to act on.", quiet)


def stamped(at: int, value: str | None, parents: int = 1) -> dict:
    """A commit as `signals.log` reads it, with `value` on its `Verified:` line (None: no line)."""
    from discipline import trace  # noqa: PLC0415
    return {"sha": f"{at:x}", "parents": ["p"] * parents, "at": at, "tasks": [],
            "verified": trace.parse_verified(value) if value is not None else None}


class VerifiedTest(unittest.TestCase):
    """Commits counted by their `Verified:` line (docs/proposals/gate-speed.md §3.8), over fixtures and a
    real repository."""

    def test_no_stamped_commit_yet(self):
        v = signals.verified([stamped(T0, None), stamped(T0 + DAY, None)])
        self.assertEqual((v["status"], v["commits"], v["verifiedShare"], v["stamps"]), ("none", 0, None, []))
        self.assertIn("no commit carries a `Verified:` line yet", v["note"])

    def test_counted_from_the_first_stamped_commit_by_stamp(self):
        commits = [stamped(T0 - 30 * DAY, None),                       # before the project stamped: not counted
                   stamped(T0, "gate, review"), stamped(T0 + DAY, "GATE (cached),  review"),
                   stamped(T0 + 2 * DAY, None), stamped(T0 + 3 * DAY, "none (typo)"), stamped(T0 + 4 * DAY, "none"),
                   stamped(T0 + 8 * DAY, "gate, affected"), stamped(T0 + 8 * DAY, None, parents=2)]  # a merge: aside
        v = signals.verified(commits)
        self.assertEqual((v["status"], v["commits"], v["verified"], v["none"], v["missing"]), ("ok", 6, 3, 2, 1))
        self.assertEqual(v["verifiedShare"], 0.5)
        self.assertEqual(v["stamps"], [{"stamp": "gate (cached), review", "count": 1}, {"stamp": "gate, affected", "count": 1},
                                       {"stamp": "gate, review", "count": 1}, {"stamp": "none", "count": 1},
                                       {"stamp": "none (typo)", "count": 1}])
        self.assertEqual(v["checks"], [{"check": "gate", "count": 3}, {"check": "review", "count": 2},
                                       {"check": "affected", "count": 1}])
        self.assertEqual(v["reasons"], [{"reason": "(no reason given)", "count": 1}, {"reason": "typo", "count": 1}])
        self.assertEqual(v["weeks"], [{"week": "2026-W45", "verified": 2, "none": 2, "missing": 1},
                                      {"week": "2026-W46", "verified": 1, "none": 0, "missing": 0}])
        few = signals.verified(commits, since=T0 + 3 * DAY)
        self.assertEqual((few["status"], few["commits"], few["verifiedShare"]), ("little", 3, None))
        md = signals.markdown({"since": None, "signals": {"verified": v}})
        self.assertIn("6: 3 verified, 2 `none`, 1 without a line. Share verified: 0.5.", md)
        self.assertIn("| gate (cached), review | 1 |", md)
        self.assertIn("Why nothing ran: (no reason given) (1); typo (1).", md)

    def test_a_bar_in_a_stamp_stays_in_its_cell(self):
        """A person's `Verified: none (docs | typo)`: the retro's Markdown table keeps two cells in the row
        (review finding feedback#1)."""
        v = signals.verified([stamped(T0, "none (docs | typo)")])
        md = signals.markdown({"since": None, "signals": {"verified": v}})
        self.assertIn("| none (docs \\| typo) | 1 |", md)
        self.assertNotIn("| none (docs | typo) |", md)

    def test_retro_reads_the_lines_from_git(self):
        r = Repo()
        self.addCleanup(r.close)
        for n, line in enumerate(("", "Verified: gate, review", "verified :  NONE ( docs only )", "", "Verified: gate (cached)")):
            r.write("src/a.py", f"a = {n}\n")
            r.commit(f"change {n}" + (f"\n\n{line}" if line else ""))
        v = json.loads(r.run("retro", "--json").stdout)["signals"]["verified"]
        self.assertEqual((v["commits"], v["verified"], v["none"], v["missing"]), (4, 2, 1, 1))  # from the first stamp
        self.assertEqual(v["reasons"], [{"reason": "docs only", "count": 1}])
        self.assertIn("## Commits verified", r.run("retro").stdout)


class EscapedTest(unittest.TestCase):
    """Escaped defects (docs/proposals/harness-independence.md §3.12) over real temporary repositories with
    seeded history: fixes of reviewed lines, and findings in code the same lens passed before (E5)."""

    def setUp(self):
        self.repo = Repo()
        self.addCleanup(self.repo.close)

    def commit(self, files: dict, day: float, trailers: str = "") -> str:
        for rel, text in files.items():
            self.repo.write(rel, text)
        self.repo.git("add", "-A")
        msg = ["-m", f"change on day {day}"] + (["-m", trailers] if trailers else [])
        self.repo.git("commit", "-q", f"--date=@{int(BASE + day * 86400)} +0000", *msg)
        return self.repo.git("rev-parse", "HEAD").strip()

    def tree(self) -> str:
        return self.repo.git("rev-parse", "HEAD^{tree}").strip()

    @staticmethod
    def ms(day: float) -> int:
        return int((BASE + day * 86400) * 1000)

    @staticmethod
    def lines(*values) -> str:
        return "".join(f"{v}\n" for v in values)

    def test_a_fix_of_reviewed_lines_escaped_and_one_of_unreviewed_lines_did_not(self):
        old = self.commit({"src/old.py": self.lines(1, 2)}, -30, "Verified: gate, review")    # reviewed, long ago
        reviewed = self.commit({"src/x.py": self.lines(1, 2, 3, 4, 5)}, 0, "Task: p/01\nVerified: gate, review")
        self.commit({"src/y.py": self.lines("a", "b")}, 0.5, "Task: p/02\nVerified: gate")    # no review recorded
        ledger = self.commit({"src/z.py": self.lines("q", "r")}, 1, "Task: p/03\nVerified: gate")  # reviewed per the ledger
        later = self.commit({"src/w.py": self.lines("m")}, 1, "Task: p/04\nVerified: gate")      # reviewed after the fix
        self.commit({"src/x.py": self.lines(1, "two", 3, 4, 5)}, 3, f"fixes : {reviewed[:8].upper()}")
        self.commit({"src/y.py": self.lines("A", "b")}, 3, "Fixes: p/02")
        self.commit({"src/z.py": self.lines("Q", "r"), "docs/z.md": "records\n"}, 4, "Task: p/09")  # a fix task's commit
        self.commit({"src/w.py": self.lines("M")}, 4, "Task: p/09")
        self.commit({"src/old.py": self.lines(1, "two")}, 5, "Fixes: an old bug")              # outside the window
        self.commit({"src/x.py": self.lines(1, "two", "three", 4, 5)}, 5)                     # no fix: not looked at
        reviewed_tasks = {"p/02": None, "p/03": self.ms(1.5), "p/04": self.ms(10)}
        events, looked = signals.escaped_fixes(self.repo.root, 14, {"p/09"}, reviewed_tasks)
        self.assertEqual(looked, 5)
        self.assertEqual([(e["escapedFrom"], e["how"], e["lines"], e["afterDays"]) for e in events],
                         [(reviewed[:10], "verified", 1, 3.0), (ledger[:10], "ledger", 1, 3.0)])
        self.assertEqual((events[0]["fixes"], events[0]["task"], events[0]["lens"]), ([reviewed[:8].lower()], "p/01", None))
        self.assertEqual(events[1]["fixTask"], "p/09")
        self.assertNotIn(later[:10], [e["escapedFrom"] for e in events])
        longer, _ = signals.escaped_fixes(self.repo.root, 40, {"p/09"}, reviewed_tasks)
        self.assertIn(old[:10], [e["escapedFrom"] for e in longer])  # in a 40-day window it counts
        since, looked = signals.escaped_fixes(self.repo.root, 14, {"p/09"}, reviewed_tasks, since=self.ms(3.5))
        self.assertEqual(([e["escapedFrom"] for e in since], looked), ([ledger[:10]], 3))

    def test_a_finding_in_code_the_same_lens_passed_before(self):
        self.commit({"src/a.py": self.lines(1, 2, 3, 4, 5)}, 0)
        passed_commit, passed = self.repo.git("rev-parse", "HEAD").strip(), self.tree()
        self.commit({"src/a.py": self.lines(1, 2, 3, 4, "five", 6)}, 2)
        raised = self.tree()
        t_pass, t_raise = self.ms(1), self.ms(3)
        ledger = [{"unit": "core", "lens": "tests", "hash": "h", "at": t_pass},
                  {"unit": "core", "lens": "security", "hash": "h", "at": t_pass + 1, "baseline": True},  # not a review
                  {"unit": "other", "lens": "tests", "hash": "h", "at": t_pass},                         # no tree known
                  {"unit": "core2", "lens": "tests", "hash": "h", "at": t_pass - 30 * DAY},              # long ago
                  {"unit": "core", "lens": "tests", "hash": "h", "at": t_raise + 5}]                      # after: not before
        trees = [{"unit": "core", "tree": passed, "at": t_pass}, {"unit": "core", "tree": passed, "at": t_pass + 1},
                 {"unit": "core2", "tree": passed, "at": t_pass - 30 * DAY}]

        def finding(title, line, lens="tests", unit="core", run=raised, **kw):
            return {"unit": unit, "lens": lens, "file": "src/a.py", "line": line, "title": title, "status": "fixed",
                    "at": t_raise, "run": run, "type": "defect", **kw}
        history = [finding("held before", 2), finding("new line", 6), finding("changed line", 5),
                   finding("lens never passed", 2, lens="security"), finding("no line", None),
                   finding("tree gone", 2, run="0" * 40), finding("no pass tree", 2, unit="other"),
                   finding("long ago", 2, unit="core2"),
                   finding("a question", 2, status="question", type="question"),
                   finding("refuted", 2, status="rejected", reason="not a bug"),
                   finding("rejected by the fixer", 3, status="rejected", reason="fixer: by design")]
        events, placed, untold = signals.escaped_findings(self.repo.root, history, ledger, trees, 14)
        self.assertEqual([e["fix"] for e in events], ["held before", "rejected by the fixer"])
        self.assertEqual((placed, untold), (6, {"noLine": 1, "noTree": 1, "noPassTree": 1}))
        e = events[0]
        self.assertEqual((e["lens"], e["unit"], e["line"], e["escapedFrom"], e["passedTree"], e["afterDays"]),
                         ("tests", "core", 2, passed_commit[:10], passed[:10], 2.0))
        self.assertEqual(signals.escaped_findings(self.repo.root, history, ledger, trees, 14, since=t_raise + 1)[:2], ([], 0))
        # The lens passed an uncommitted state (a tree no commit has): the event names no commit, only the tree.
        self.repo.write("src/a.py", self.lines(1, 2, 3, 4, 5, "draft"))
        self.repo.git("add", "-A")
        draft = self.repo.git("write-tree").strip()
        drafts = [{**t, "tree": draft} if t["unit"] == "core" else t for t in trees]
        events, _, _ = signals.escaped_findings(self.repo.root, history, ledger, drafts, 14)
        self.assertEqual([(e["fix"], e["escapedFrom"], e["passedTree"]) for e in events],
                         [("held before", None, draft[:10]), ("rejected by the fixer", None, draft[:10])])

    def test_a_fix_escaping_from_two_reviewed_commits_counts_once(self):
        """One fix rewriting lines two reviewed commits wrote: two events (one per commit escaped from), one
        escaped fix, a share of at most 1 and no negative 'not escaped' bar in the report."""
        from discipline import report  # noqa: PLC0415
        one = self.commit({"src/x.py": self.lines(1, 2)}, 0, "Verified: gate, review")
        two = self.commit({"src/y.py": self.lines(3, 4)}, 1, "Verified: gate, review")
        self.commit({"src/x.py": self.lines(1, "two"), "src/y.py": self.lines(3, "four")}, 2, f"Fixes: {one[:8]}")
        events, looked = signals.escaped_fixes(self.repo.root, 14, set(), {})
        self.assertEqual((sorted(e["escapedFrom"] for e in events), looked), (sorted([one[:10], two[:10]]), 1))
        s = signals.escaped(events, looked, [], 4, {"noLine": 0, "noTree": 0, "noPassTree": 0}, 14)
        self.assertEqual((s["escaped"], s["fromFixes"], s["share"], len(s["events"])), (1, 1, 0.2, 2))
        self.assertEqual(s["lenses"], [{"lens": "(no lens: a fix)", "escaped": 1}])
        self.assertEqual(sum(w["fixes"] for w in s["weeks"]), 1)
        html = "".join(report.escaped_part(s, report.Ids()))
        self.assertIn("fixes: escaped 1", html)
        self.assertNotRegex(html, r"not escaped -\d")  # fixes looked at less those escaped: never negative

    def test_a_batch_commit_is_a_fix_only_in_the_files_its_fix_tasks_own(self):
        """A commit of a batch naming a fix task and a task that is none: only the fix task's files are blamed
        (assumed 2026-12-29, not confirmed; docs/assumptions/harness-independence.md). A commit whose tasks
        are all fix tasks is blamed whole."""
        fixed = self.commit({"src/z.py": self.lines("q", "r")}, 0, "Task: p/01\nVerified: gate, review")
        edited = self.commit({"src/x.py": self.lines(1, 2)}, 0, "Task: p/02\nVerified: gate, review")
        self.commit({"src/z.py": self.lines("Q", "r"), "src/x.py": self.lines(1, "two")}, 2, "Task: p/09\nTask: p/10")
        owns = {"p/09": ["src/z.py"], "p/11": ["src/"]}
        events, looked = signals.escaped_fixes(self.repo.root, 14, {"p/09", "p/11"}, {}, fix_owns=owns)
        self.assertEqual(([e["escapedFrom"] for e in events], looked), ([fixed[:10]], 1))
        self.commit({"src/z.py": self.lines("Q", "R"), "src/x.py": self.lines("one", "two")}, 3, "Task: p/09\nTask: p/11")
        events, looked = signals.escaped_fixes(self.repo.root, 14, {"p/09", "p/11"}, {}, fix_owns=owns)
        self.assertEqual(looked, 2)
        later = [e for e in events if e["at"] == self.ms(3) // 1000 * 1000]
        self.assertEqual(sorted(e["escapedFrom"] for e in later), sorted([fixed[:10], edited[:10]]))

    def test_a_finding_in_a_file_the_passed_tree_lacked_did_not_escape(self):
        self.commit({"src/a.py": self.lines(1, 2)}, 0)
        passed = self.tree()
        self.commit({"src/b.py": self.lines(1, 2)}, 2)
        raised, t_pass, t_raise = self.tree(), self.ms(1), self.ms(3)
        ledger = [{"unit": "core", "lens": "tests", "hash": "h", "at": t_pass}]
        trees = [{"unit": "core", "tree": passed, "at": t_pass}]
        history = [{"unit": "core", "lens": "tests", "file": "src/b.py", "line": 1, "title": "new file", "status": "fixed",
                    "at": t_raise, "run": raised, "type": "defect"}]
        events, placed, _ = signals.escaped_findings(self.repo.root, history, ledger, trees, 14)
        self.assertEqual((events, placed), ([], 1))

    def test_the_window_runs_from_the_latest_pass_even_when_only_an_older_one_has_a_tree(self):
        """The latest pass wrote no trees.jsonl row (another lens was pending, or the tree was the last one
        recorded): the line is judged on the older pass's tree, the window and the days from the latest pass."""
        self.commit({"src/a.py": self.lines(1, 2, 3)}, 0)
        passed = self.tree()
        self.commit({"src/a.py": self.lines(1, 2, "three")}, 12)
        raised = self.tree()
        ledger = [{"unit": "core", "lens": "tests", "hash": "h", "at": self.ms(0.5)},
                  {"unit": "core", "lens": "tests", "hash": "h2", "at": self.ms(10)}]  # no tree row
        trees = [{"unit": "core", "tree": passed, "at": self.ms(0.5)}]
        history = [{"unit": "core", "lens": "tests", "file": "src/a.py", "line": line, "title": f"line {line}",
                    "status": "fixed", "at": self.ms(16), "run": raised, "type": "defect"} for line in (1, 3)]
        events, placed, untold = signals.escaped_findings(self.repo.root, history, ledger, trees, 14)
        self.assertEqual(([e["fix"] for e in events], placed), (["line 1"], 2))
        self.assertEqual((events[0]["passedAt"], events[0]["afterDays"], events[0]["passedTree"]),
                         (self.ms(10), 6.0, passed[:10]))
        self.assertEqual(untold, {"noLine": 0, "noTree": 0, "noPassTree": 0})

    def test_the_signal_counts_and_too_little_history_says_so(self):
        fix = {"kind": "fix", "fix": "abc", "escapedFrom": "def", "lens": None, "at": T0, "afterDays": 1.0}
        found = {"kind": "finding", "fix": "x", "escapedFrom": None, "passedTree": "t", "lens": "tests", "at": T0 + DAY,
                 "afterDays": 2.0}
        s = signals.escaped([fix], 3, [found], 3, {"noLine": 1, "noTree": 0, "noPassTree": 0}, 14)
        self.assertEqual((s["status"], s["n"], s["escaped"], s["share"], s["untold"]), ("ok", 6, 2, 0.33, 1))
        self.assertEqual(s["lenses"], [{"lens": "(no lens: a fix)", "escaped": 1}, {"lens": "tests", "escaped": 1}])
        self.assertEqual(s["weeks"], [{"week": "2026-W45", "fixes": 1, "findings": 1}])
        md = signals.markdown({"since": None, "signals": {"escaped": s}})
        self.assertIn("## Escaped defects", md)
        self.assertIn("Escaped: 2 (1 fixes of reviewed lines, 1 findings in code the same lens passed before). Share: 0.33.", md)
        self.assertIn("The records can't place 1 findings: 1 without a file and line", md)
        self.assertIn("| finding | x | tree t | tests | 2.0 |", md)
        little = signals.escaped([fix], 2, [], 0, {"noLine": 0, "noTree": 0, "noPassTree": 0}, 14)
        self.assertEqual((little["status"], little["share"]), ("little", None))
        self.assertIn("Too little data to read a trend (2 of at least 5)",
                      signals.markdown({"since": None, "signals": {"escaped": little}}))
        none = signals.escaped([], 0, [], 0, {"noLine": 2, "noTree": 0, "noPassTree": 0}, 14)
        self.assertEqual(none["status"], "none")
        self.assertIn("2 findings they can't place", none["note"])

    def test_retro_finds_a_fix_tasks_and_a_trailers_fixes_in_the_repository(self):
        r = self.repo
        reviewed = self.commit({"src/x.py": self.lines(1, 2, 3)}, 0, "Verified: gate, review")
        self.commit({"src/x.py": self.lines(1, "two", 3)}, 1, f"Fixes: {reviewed[:7]}")
        data = json.loads(r.run("retro", "--json").stdout)
        e = data["signals"]["escaped"]
        # 90, not 14: escaped defects have their own window, retro.escapedDays (docs/decisions/2026-12-30-escaped-
        # defects-have-their-own-window-retro-escapeddays-90-d.md); it was the rework window before.
        self.assertEqual((e["status"], e["fixes"], e["fromFixes"], e["days"]), ("little", 1, 1, 90))
        self.assertEqual(e["events"][0]["escapedFrom"], reviewed[:10])
        self.assertIn("## Escaped defects", r.run("retro").stdout)

    def test_a_fix_and_a_finding_a_month_after_their_review_count_while_rework_is_two_weeks(self):
        """harness-independence/06: with `reworkDays` 14 (the default), a fix and a finding 30 days after
        their review still count, in the 90-day `escapedDays` window; `escapedDays` 20 leaves them out, and
        `reworkDays` 60 doesn't bring them back."""
        r = self.repo
        reviewed = self.commit({"src/x.py": self.lines(1, 2, 3)}, 0, "Verified: gate, review")
        passed = self.tree()
        self.commit({"src/x.py": self.lines(1, "two", 3, 4)}, 30, f"Fixes: {reviewed[:8]}")
        raised = self.tree()
        r.write(".claude/review/ledger.jsonl", json.dumps({"unit": "core", "lens": "tests", "hash": "h", "at": self.ms(0.5)}) + "\n")
        r.write(".claude/review/trees.jsonl", json.dumps({"unit": "core", "tree": passed, "at": self.ms(0.5)}) + "\n")
        r.write(".claude/review/history.jsonl", json.dumps(
            {"unit": "core", "lens": "tests", "file": "src/x.py", "line": 3, "title": "line three", "status": "fixed",
             "at": self.ms(30.5), "run": raised, "type": "defect"}) + "\n")
        project = r.read_config("project")

        def escaped(retro: dict | None) -> tuple:
            r.write_config("project", {**project, **({"retro": retro} if retro else {})})
            data = json.loads(r.run("retro", "--json").stdout)
            e = data["signals"]["escaped"]
            return (data["reworkDays"], e["days"], e["fromFixes"], e["fromFindings"],
                    sorted((x["kind"], x["afterDays"]) for x in e["events"]))

        self.assertEqual(escaped(None), (14, 90, 1, 1, [("finding", 30.0), ("fix", 30.0)]))
        self.assertEqual(escaped({"reworkDays": 14, "escapedDays": "ninety"}), (14, 90, 1, 1, [("finding", 30.0), ("fix", 30.0)]))
        self.assertEqual(escaped({"escapedDays": 20}), (14, 20, 0, 0, []))
        self.assertEqual(escaped({"reworkDays": 60, "escapedDays": 20}), (60, 20, 0, 0, []))


if __name__ == "__main__":
    unittest.main()
