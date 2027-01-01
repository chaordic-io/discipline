"""bench/report.py and `bench.py report` (docs/proposals/runner-benchmark.md §3.3 matching, §3.6 the report, task
runner-benchmark/04): the matcher's tricky inputs, the paired bootstrap's properties over random paired samples
(seeded, so every run draws the same ones), golden cases worked by hand, and the command over files in a
temporary folder."""

from __future__ import annotations

import io
import json
import random
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

BENCH = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BENCH))
import bench  # noqa: E402  (bench/bench.py, a script beside the tests' folder)
import prereg  # noqa: E402  (bench/prereg.py)
import report  # noqa: E402  (bench/report.py)
from test_prereg import valid as registered  # noqa: E402  (a pre-registration with every value set)

A, B = "runner", "workflow-0.8.1"
REGISTERED = registered(commits={A: "", B: ""}, cases=[])  # nothing registered yet refuses no commit or case


def target(id_, file="src/a.py", line=10, kind="missing-test", tree="t1", unit="core"):
    return {"id": id_, "file": file, "line": line, "kind": kind, "tree": tree, "unit": unit, "lens": "tests"}


def finding(file="src/a.py", line=10, kind="missing-test", title="x"):
    return {"file": file, "line": line, "kind": kind, "title": title}


class Classify(unittest.TestCase):
    def test_exact(self):
        self.assertEqual(report.classify(finding(), [target("c")]), ("matched", [0]))

    def test_line_drift_within_the_window_matches_beyond_it_does_not(self):
        for line in (5, 15, 12, 8):
            self.assertEqual(report.classify(finding(line=line), [target("c")])[0], "matched", line)
        for line in (4, 16, 100):
            self.assertEqual(report.classify(finding(line=line), [target("c")])[0], "unmatched", line)
        self.assertEqual(report.classify(finding(line=13), [target("c")], window=2)[0], "unmatched")
        self.assertEqual(report.classify(finding(line=10), [target("c")], window=0)[0], "matched")

    def test_kind_mismatch_is_near_not_a_match(self):
        self.assertEqual(report.classify(finding(kind="unvalidated-input"), [target("c")]), ("near", [0]))

    def test_kinds_compare_as_the_plugin_records_them(self):
        self.assertEqual(report.classify(finding(kind="Missing Test"), [target("c")])[0], "matched")

    def test_other_file_or_path_spelling(self):
        self.assertEqual(report.classify(finding(file="src/b.py"), [target("c")])[0], "unmatched")
        self.assertEqual(report.classify(finding(file="./src/a.py"), [target("c")])[0], "matched")
        self.assertEqual(report.classify(finding(file=None), [target("c")])[0], "unmatched")

    def test_two_targets_of_the_kind_nearby_are_ambiguous(self):
        targets = [target("c", line=10), target("n", line=13)]
        self.assertEqual(report.classify(finding(line=11), targets), ("ambiguous", [0, 1]))

    def test_the_one_target_of_its_kind_wins_over_another_kind(self):
        targets = [target("c", line=10), target("n", line=11, kind="dead-code")]
        self.assertEqual(report.classify(finding(line=11), targets), ("matched", [0]))

    def test_unknown_kinds_are_ambiguous(self):
        self.assertEqual(report.classify(finding(), [target("c", kind=None)])[0], "ambiguous")
        self.assertEqual(report.classify(finding(kind=None), [target("c")])[0], "ambiguous")
        self.assertEqual(report.classify(finding(kind=""), [target("c")])[0], "ambiguous")

    def test_no_line(self):
        self.assertEqual(report.classify(finding(line=None), [target("c")]), ("ambiguous", [0]))
        self.assertEqual(report.classify(finding(line=None, kind="dead-code"), [target("c")])[0], "unmatched")
        self.assertEqual(report.classify(finding(line=True), [target("c", line=1)])[0], "ambiguous")  # a boolean is no line
        self.assertEqual(report.classify(finding(), [target("c", line=None)])[0], "unmatched")


class MatchReview(unittest.TestCase):
    def setUp(self):
        self.case = target("c", line=10)
        self.cases = [self.case, target("c2", file="src/b.py", line=3, kind="dead-code"), target("elsewhere", tree="t2")]
        self.non_issues = [target("n1", line=40, kind="style"), target("n2", file="src/b.py", line=30, kind="style"),
                           target("n-other-unit", line=40, kind="style", unit="lib")]

    def outcome(self, *findings):
        return report.match_review({"findings": list(findings)}, self.case, self.cases, self.non_issues)

    def test_two_findings_on_one_line_find_the_case_once(self):
        o = self.outcome(finding(title="one"), finding(title="two"))
        self.assertTrue(o["found"])
        self.assertEqual((o["matched"], o["findings"], o["nonIssues"]), (2, 2, 0))

    def test_non_issues_counted_distinct_and_only_on_the_case_s_tree_and_unit(self):
        o = self.outcome(finding(line=41, kind="style", title="a"), finding(line=39, kind="style", title="b"),
                         finding(file="src/b.py", line=30, kind="style"))
        self.assertFalse(o["found"])
        self.assertEqual(o["nonIssues"], 2)  # n1 twice counts once, n2 once; the other unit's never

    def test_another_case_is_neither_found_nor_a_non_issue(self):
        o = self.outcome(finding(file="src/b.py", line=3, kind="dead-code"))
        self.assertEqual((o["found"], o["nonIssues"], o["matched"]), (False, 0, 1))

    def test_a_case_on_another_tree_is_no_target(self):
        cases = [self.case, target("same-place-other-tree", tree="t2")]
        self.assertEqual(len(report.targets_of(self.case, cases, [])), 1)

    def test_ambiguous_is_counted_and_listed_not_found(self):
        self.non_issues.append(target("n3", line=12))
        o = self.outcome(finding(line=11))
        self.assertFalse(o["found"])
        self.assertEqual(o["ambiguous"], 1)
        self.assertEqual([c["id"] for c in o["ambiguousFindings"][0]["candidates"]], ["c", "n3"])

    def test_near_unmatched_and_junk(self):
        o = self.outcome(finding(kind="other"), finding(file="README.md"), "not a finding")
        self.assertEqual((o["near"], o["unmatched"], o["findings"], o["found"]), (1, 1, 2, False))


class Quantile(unittest.TestCase):
    def test_worked_by_hand(self):
        xs = [1.0, 2.0, 3.0, 4.0, 5.0]
        self.assertEqual(report.quantile(xs, 0), 1)
        self.assertEqual(report.quantile(xs, 1), 5)
        self.assertEqual(report.quantile(xs, 0.5), 3)
        self.assertAlmostEqual(report.quantile(xs, 0.05), 1.2)   # h = 4 * 0.05 = 0.2
        self.assertAlmostEqual(report.quantile(xs, 0.95), 4.8)
        self.assertEqual(report.quantile([7.0], 0.3), 7)
        with self.assertRaises(ValueError):
            report.quantile([], 0.5)


def sample(rng: random.Random, n: int, shift: float = 0.0, kind: str = "binary") -> tuple[list[float], list[float]]:
    """n paired cases: each case has a difficulty both arms share, as real cases do."""
    a, b = [], []
    for _ in range(n):
        if kind == "binary":
            p = rng.random()
            a.append(1.0 if rng.random() < min(1.0, p + shift) else 0.0)
            b.append(1.0 if rng.random() < p else 0.0)
        else:
            base = rng.expovariate(1.0) * 3
            a.append(base + shift + rng.gauss(0, 1))
            b.append(base + rng.gauss(0, 1))
    return a, b


class Bootstrap(unittest.TestCase):
    def test_an_interval_contains_its_estimate(self):
        rng = random.Random(1)
        for trial in range(40):
            n = rng.randint(1, 40)
            a, b = sample(rng, n, shift=rng.choice([0, 0.2, -0.3, 1.5]), kind=rng.choice(["binary", "cont"]))
            boot = report.paired_bootstrap(a, b, resamples=400, seed=trial)
            for part in ("a", "b", "difference"):
                iv = boot[part]
                self.assertLessEqual(iv["low"], iv["estimate"] + 1e-12, (trial, part, iv))
                self.assertGreaterEqual(iv["high"], iv["estimate"] - 1e-12, (trial, part, iv))
                self.assertAlmostEqual(iv["width"], iv["high"] - iv["low"])

    def test_identical_arms_give_a_difference_of_exactly_zero(self):
        rng = random.Random(2)
        for n in (1, 5, 50):
            a, _ = sample(rng, n, kind="cont")
            d = report.paired_bootstrap(a, list(a), resamples=200)["difference"]
            self.assertEqual((d["estimate"], d["low"], d["high"], d["width"]), (0, 0, 0, 0))

    def test_arms_alike_give_a_difference_interval_around_zero(self):
        rng = random.Random(3)
        contains = 0
        for trial in range(40):
            a, b = sample(rng, 60, kind=rng.choice(["binary", "cont"]))
            d = report.paired_bootstrap(a, b, resamples=400, seed=trial)["difference"]
            contains += d["low"] <= 0 <= d["high"]
        self.assertGreaterEqual(contains, 30)  # a 90% interval: about 36 of 40; far fewer is a broken interval

    def test_a_real_difference_is_seen_with_enough_cases(self):
        a, b = sample(random.Random(4), 300, shift=0.4)
        d = report.paired_bootstrap(a, b, resamples=500)["difference"]
        self.assertGreater(d["low"], 0)
        self.assertEqual(report.flags(d, [0.01])["excludesZero"], "higher")

    def test_widths_shrink_with_more_cases(self):
        rng = random.Random(5)
        for kind in ("binary", "cont"):
            widths = []
            for n in (15, 60, 240):
                ws = [report.paired_bootstrap(*sample(rng, n, kind=kind), resamples=300, seed=s)["difference"]["width"]
                      for s in range(5)]
                widths.append(report.mean(ws))
            self.assertGreater(widths[0], widths[1], (kind, widths))
            self.assertGreater(widths[1], widths[2], (kind, widths))

    def test_seeded(self):
        a, b = sample(random.Random(6), 30)
        self.assertEqual(report.paired_bootstrap(a, b, seed=9), report.paired_bootstrap(a, b, seed=9))

    def test_golden_two_cases(self):
        # Differences {0, 1}: a resample's mean is 0 (both cases 0; 1/4), 0.5 (1/2) or 1 (1/4); with enough
        # resamples the 5th percentile is 0 and the 95th is 1.
        d = report.paired_bootstrap([1.0, 1.0], [1.0, 0.0], resamples=4000, seed=0)["difference"]
        self.assertEqual((d["estimate"], d["low"], d["high"], d["width"]), (0.5, 0, 1, 1))

    def test_golden_one_case(self):
        boot = report.paired_bootstrap([3.0], [1.0], resamples=10)
        self.assertEqual(boot["difference"], {"estimate": 2, "low": 2, "high": 2, "width": 0})
        self.assertEqual(boot["a"]["estimate"], 3)

    def test_unpaired_refused(self):
        with self.assertRaises(ValueError):
            report.paired_bootstrap([1.0], [1.0, 2.0])
        with self.assertRaises(ValueError):
            report.paired_bootstrap([], [])


class SpreadAndFlags(unittest.TestCase):
    def test_spread_worked_by_hand(self):
        # attempt 1 finds 3 of 4 (0.75), attempt 2 finds 1 of 4 (0.25): a spread of 0.5
        self.assertEqual(report.spread({1: [1, 1, 1, 0], 2: [0, 1, 0, 0]}), 0.5)
        self.assertIsNone(report.spread({1: [1, 0]}))
        self.assertIsNone(report.spread({}))

    def test_flags(self):
        iv = lambda lo, hi: {"low": lo, "high": hi, "width": hi - lo}  # noqa: E731  (a one-line helper)
        self.assertEqual(report.flags(iv(0.1, 0.3), [0.5, None]), {"excludesZero": "higher", "tooWide": False})
        self.assertEqual(report.flags(iv(-0.3, -0.1), [0.1, 0.05]), {"excludesZero": "lower", "tooWide": True})
        self.assertEqual(report.flags(iv(-0.1, 0.0), [0.2]), {"excludesZero": None, "tooWide": False})  # touches 0
        self.assertEqual(report.flags(iv(-0.1, 0.1), [None, None]), {"excludesZero": None, "tooWide": None})


def line(case, arm, findings=(), ok=True, cost=1.0, seconds=60.0, commit="abc"):
    return {"case": case, "arm": arm, "ok": ok, "findings": list(findings), "cost": cost, "seconds": seconds, "commit": commit}


class Report(unittest.TestCase):
    """A golden report worked by hand: cases c1 and c2 (core, tree t1, lines 10 and 50) and a known non-issue
    n1 (line 30), two attempts of each arm per case."""

    cases = [target("c1", line=10), target("c2", line=50, kind="dead-code")]
    non_issues = [target("n1", line=30, kind="style")]
    hit1, hit2, noise = finding(line=11), finding(line=50, kind="dead-code"), finding(line=30, kind="style")
    results = [
        line("c1", A, [hit1], cost=2.0, seconds=100), line("c1", B, [hit1, noise], cost=1.0, seconds=50),
        line("c2", A, [hit2], cost=2.0, seconds=100), line("c2", B, [], cost=1.0, seconds=50),
        line("c1", A, [hit1], cost=4.0, seconds=100), line("c1", B, [], cost=1.0, seconds=50),
        line("c2", A, [], cost=2.0, seconds=100), line("c2", B, [hit2, noise], cost=None, seconds=70),
        line("c2", B, ok=False), line("gone", A), line("c1", "other-arm"),
    ]

    def test_golden(self):
        r = report.report(self.results, self.cases, self.non_issues, (A, B), resamples=4000)
        m = r["measures"]
        # recall: runner c1 (1+1)/2 = 1, c2 (1+0)/2 = 0.5 -> 0.75; workflow c1 0.5, c2 0.5 -> 0.5; difference
        # per case 0.5 and 0 -> 0.25, the two-case bootstrap's interval [0, 0.5]. Per attempt: runner 1 (c1 1,
        # c2 1) and 0.5, spread 0.5; workflow 0.5 and 0.5, spread 0.
        rec = m["recall"]
        self.assertEqual((rec[A]["estimate"], rec[B]["estimate"]), (0.75, 0.5))
        self.assertEqual(rec["difference"], {"estimate": 0.25, "low": 0, "high": 0.5, "width": 0.5})
        self.assertEqual(rec["spread"], {A: 0.5, B: 0})
        self.assertEqual((rec["excludesZero"], rec["tooWide"]), (None, False))
        # known non-issues: runner 0; workflow c1 (1+0)/2, c2 (0+1)/2 -> 0.5
        self.assertEqual(m["nonIssues"]["difference"]["estimate"], -0.5)
        self.assertEqual(m["nonIssues"]["difference"]["high"], -0.5)
        self.assertEqual(m["nonIssues"]["excludesZero"], "lower")
        # cost: runner c1 3, c2 2; workflow c1 1, c2 1 (its None left out) -> difference 1.5, interval [1, 2];
        # spreads: runner attempts 2 (c1 2, c2 2) and 3 (c1 4, c2 2) -> 1; workflow attempt 1 only... c1 has
        # two attempts (1, 1), c2 one (1): attempts 1 and 2 -> 0
        cost = m["cost"]
        self.assertEqual(cost["difference"], {"estimate": 1.5, "low": 1, "high": 2, "width": 1})
        self.assertEqual(cost["spread"], {A: 1, B: 0})
        self.assertEqual((cost["excludesZero"], cost["tooWide"]), ("higher", False))
        # time: runner 100; workflow c1 50, c2 60 -> 55; difference c1 50, c2 40 -> 45 in [40, 50], width 10;
        # spreads runner 0, workflow 50 vs 60 -> 10: not wider
        t = m["seconds"]
        self.assertEqual(t["difference"], {"estimate": 45, "low": 40, "high": 50, "width": 10})
        self.assertEqual(t["spread"], {A: 0, B: 10})
        self.assertFalse(t["tooWide"])
        self.assertEqual(r["matcher"][A], {"reviews": 4, "matched": 3, "ambiguous": 0, "near": 0, "unmatched": 0})
        self.assertEqual(r["matcher"][B]["matched"], 4)
        self.assertEqual(r["skipped"], {"unknownCase": 1, "otherArm": 1, "failed": {A: 0, B: 1}})
        self.assertEqual(r["commits"], {A: ["abc"], B: ["abc"]})
        text = report.render(r)
        self.assertIn("runner - workflow-0.8.1, 90% paired bootstrap", text)
        self.assertIn("excludes 0: runner lower", text)
        self.assertIn("No margin and no verdict", text)

    def test_one_attempt_gives_no_spread(self):
        r = report.report(self.results[:4], self.cases, self.non_issues, (A, B), resamples=100)
        self.assertIsNone(r["measures"]["recall"]["tooWide"])
        self.assertIn("no spread", report.render(r))

    def test_no_paired_case(self):
        r = report.report([line("c1", A, [self.hit1])], self.cases, self.non_issues, (A, B), resamples=100)
        self.assertEqual(r["measures"]["recall"]["cases"], 0)
        self.assertNotIn("difference", r["measures"]["recall"])
        self.assertIn("no case reviewed by both arms", report.render(r))


class Command(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        # The report reads only the data of a pre-registration (task runner-benchmark/05): the lines carry its
        # hash, as `bench.py review` writes them.
        (self.dir / "prereg.toml").write_text(prereg.dumps(REGISTERED))
        self.hash = prereg.digest(REGISTERED)
        results = [{**r, "preregistration": self.hash} for r in Report.results]
        rows = {"results.jsonl": results, "cases.jsonl": Report.cases, "non-issues.jsonl": Report.non_issues}
        for name, data in rows.items():
            (self.dir / name).write_text("".join(json.dumps(r) + "\n" for r in data))

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = bench.main(["report", "--results", str(self.dir / "results.jsonl"), "--cases", str(self.dir / "cases.jsonl"),
                               "--non-issues", str(self.dir / "non-issues.jsonl"),
                               "--preregistration", str(self.dir / "prereg.toml"), *args])
        return code, out.getvalue(), err.getvalue()

    def test_json(self):
        code, out, _ = self.run_cli("--json", "--resamples", "4000")
        self.assertEqual(code, 0)
        r = json.loads(out)
        self.assertEqual(r["difference"], "runner - workflow-0.8.1")
        self.assertEqual(r["measures"]["recall"]["difference"]["estimate"], 0.25)

    def test_arms_reversed_flip_the_difference(self):
        _, out, _ = self.run_cli("--json", "--arms", B, A)
        self.assertEqual(json.loads(out)["measures"]["recall"]["difference"]["estimate"], -0.25)

    def test_text(self):
        code, out, _ = self.run_cli()
        self.assertEqual(code, 0)
        self.assertIn("recall (case found): 2 paired cases", out)

    def test_bad_usage_and_missing_files(self):
        self.assertEqual(self.run_cli("--window", "-1")[0], 2)
        self.assertEqual(self.run_cli("--resamples", "0")[0], 2)
        self.assertEqual(self.run_cli("--arms", A, A)[0], 2)
        (self.dir / "non-issues.jsonl").unlink()
        code, _, err = self.run_cli()
        self.assertEqual(code, 2)
        self.assertIn("non-issues.jsonl", err)
        (self.dir / "cases.jsonl").write_text("{torn\n")
        self.assertEqual(self.run_cli()[0], 2)


if __name__ == "__main__":
    unittest.main()
