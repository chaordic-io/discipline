"""bench/prereg.py, bench/preregistration.toml and the report refusing data from another pre-registration
(docs/proposals/runner-benchmark.md §3.6, task runner-benchmark/05): the TOML subset's tricky inputs and
refusals, round trips (checked against the standard library's `tomllib` where Python has it, 3.11+), the
canonical hash (key order, whitespace and comments don't change it, a value does), and the report and the
commands over files in a temporary folder."""

from __future__ import annotations

import copy
import io
import json
import random
import re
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

try:
    import tomllib  # Python 3.11+: the reference the subset is checked against
except ImportError:  # Python 3.10 has none; the checks against it are skipped there
    tomllib = None

A, B = "runner", "workflow-0.8.1"
SHA_A, SHA_B = "a" * 40, "b" * 40


def valid(commits=None, cases=None) -> dict:
    """A pre-registration with every value set (`commits`, `cases` replace those)."""
    return {
        "benchmark": {"proposal": "docs/proposals/runner-benchmark.md", "difference": f"{A} - {B}"},
        "commits": {B: SHA_B, A: SHA_A} if commits is None else commits,
        "review": {"measures": list(report.MEASURES), "sample": 60, "seed": 7, "attempts": 3,
                   "cases": ["c1", "c2"] if cases is None else cases},
        "analysis": {"level": 0.9, "resamples": 2000, "seed": 0, "window": 5},
        "build": {"measures": ["headline"], "instances": ["i1"], "attempts": 3, "darkbench-preregistration": "sha256:d"},
    }


class Loads(unittest.TestCase):
    def test_the_subset(self):
        text = (
            "\ufeff# a comment\n"
            "top = 'literal \\n stays'  # trailing comment\n"
            "\n"
            "[a]\n"
            'plain = "q\\"uote \\\\ tab\\t nl\\n \\u00e9 \\U0001F600"\n'
            '"quoted key" = 1_000\n'
            "'lit key' = -17\n"
            "hex = 0xff\n"
            "oct = 0o17\n"
            "bin = 0b101\n"
            "f = 1.5\n"
            "e = -2e-3\n"
            "E = 6.02E+23\n"
            "yes = true\n"
            "no = false\n"
            "empty = []\n"
            "nested = [[1, 2], ['x'], []]\n"
            "multi = [\n"
            "  'one',  # a comment in an array\n"
            "\n"
            "  \"two\",\n"
            "]\r\n"
            "  [a.b . \"c d\"]  \n"
            "x = 0\n"
            "[e]\n"
        )
        data = prereg.loads(text)
        self.assertEqual(data, {
            "top": "literal \\n stays",
            "a": {"plain": 'q"uote \\ tab\t nl\n é 😀', "quoted key": 1000, "lit key": -17, "hex": 255, "oct": 15,
                  "bin": 5, "f": 1.5, "e": -0.002, "E": 6.02e23, "yes": True, "no": False, "empty": [],
                  "nested": [[1, 2], ["x"], []], "multi": ["one", "two"], "b": {"c d": {"x": 0}}},
            "e": {}})
        self.assertIsInstance(data["a"]["quoted key"], int)
        if tomllib:
            self.assertEqual(tomllib.loads(text.lstrip("\ufeff")), data)

    def test_a_parent_table_after_its_child(self):
        self.assertEqual(prereg.loads("[a.b]\nx = 1\n[a]\ny = 2\n"), {"a": {"b": {"x": 1}, "y": 2}})

    def test_refused_with_the_line(self):
        cases = {
            "a.b = 1\n": "dotted keys",
            "x = {a = 1}\n": "inline tables",
            "[[t]]\n": "arrays of tables",
            'x = """a"""\n': "multi-line",
            "x = '''a'''\n": "multi-line",
            "x = 1\nx = 2\n": "defined twice",
            "[t]\n[t]\n": "defined twice",
            "t = 1\n[t]\n": "already a value",
            "[t.u]\n[t]\nu = 1\n": "defined twice",
            'x = "open\n': "unterminated",
            "x = 'open\n": "unterminated",
            'x = "\\q"\n': "unknown escape",
            'x = "\\uD800"\n': "not a Unicode scalar",
            'x = "\\u12"\n': "bad \\u escape",
            "x = 01\n": "a value was expected",
            "x = 1.\n": "a value was expected",
            "x = inf\n": "a value was expected",
            "x = nan\n": "a value was expected",
            "x = 1979-05-27\n": "a value was expected",
            "x = tru\n": "a value was expected",
            "x = 1 2\n": "unexpected",
            "x 1\n": "'=' was expected",
            "= 1\n": "a key was expected",
            "x = [1 2]\n": "',' or ']'",
            "x = [1,\n": "a value was expected",
            "[t\n": "']' was expected",
            "x = \"a\x01\"\n": "control character",
            "x =\n": "a value was expected",
        }
        for text, why in cases.items():
            with self.subTest(text=text):
                with self.assertRaises(prereg.PreregError) as e:
                    prereg.loads("# first\n" + text)
                self.assertIn(why, str(e.exception))
                self.assertRegex(str(e.exception), r"^line [234]: ")
                if tomllib:
                    # The refusals are of TOML the subset leaves out or of invalid TOML; tomllib reads the former.
                    try:
                        tomllib.loads(text)
                    except tomllib.TOMLDecodeError:
                        pass


def random_value(rng: random.Random, depth: int = 0):
    kind = rng.choice(["str", "int", "float", "bool", "list"] if depth < 2 else ["str", "int", "float", "bool"])
    if kind == "str":
        return "".join(rng.choice(['a', 'Z', ' ', '"', "'", '\\', '\n', '\t', 'é', '😀', '#', '=', '[', '\x01', '\x7f'])
                       for _ in range(rng.randrange(8)))
    if kind == "int":
        return rng.randrange(-10**12, 10**12)
    if kind == "float":
        return rng.choice([0.0, -0.0, 1.5, 1e16, 1.5e-7, -3.25, rng.uniform(-1e6, 1e6)])
    if kind == "bool":
        return rng.random() < 0.5
    return [random_value(rng, depth + 1) for _ in range(rng.randrange(4))]


def random_key(rng: random.Random) -> str:
    return rng.choice(["a", "b-c", "d_e", "9", "with space", "dot.ted", "é", "q\"uote", "workflow-0.8.1", ""]) + str(rng.randrange(3))


def random_table(rng: random.Random, depth: int = 0) -> dict:
    out = {}
    for _ in range(rng.randrange(5)):
        k = random_key(rng)
        out[k] = random_table(rng, depth + 1) if depth < 2 and rng.random() < 0.3 else random_value(rng)
    return out


class RoundTrip(unittest.TestCase):
    def test_dumps_then_loads_gives_the_values_back(self):
        rng = random.Random(5)
        for i in range(300):
            data = random_table(rng)
            text = prereg.dumps(data)
            with self.subTest(i=i, text=text):
                self.assertEqual(prereg.loads(text), data)
                self.assertEqual(prereg.digest(prereg.loads(text)), prereg.digest(data))
                if tomllib:
                    self.assertEqual(tomllib.loads(text), data, "what is written is TOML")

    def test_the_committed_file(self):
        data = prereg.load(BENCH / "preregistration.toml")
        self.assertEqual(prereg.problems(data), [])
        self.assertEqual(prereg.loads(prereg.dumps(data)), data)
        if tomllib:
            self.assertEqual(tomllib.loads((BENCH / "preregistration.toml").read_text()), data)
        self.assertEqual(data["commits"][B], bench.V081, "the workflow arm is v0.8.1 as released (§3.1)")
        self.assertEqual(data["review"]["measures"], list(report.MEASURES), "the measures the report gives")
        self.assertEqual(data["review"]["sample"], 60, "§Q-a 5")
        self.assertEqual(prereg.analysis(data), {"level": report.LEVEL, "resamples": report.RESAMPLES, "seed": 0,
                                                 "window": report.WINDOW})

    def test_nan_and_infinity_are_not_written(self):
        for v in (float("nan"), float("inf")):
            with self.assertRaises(prereg.PreregError):
                prereg.dumps({"x": v})
        with self.assertRaises(prereg.PreregError):
            prereg.dumps({"x": None})


class Hash(unittest.TestCase):
    TEXT = ('# c\n[commits]\nrunner = "%s"\n"workflow-0.8.1" = "%s"\n\n[review]\nseed = 7\ncases = ["c1", "c2"]\n'
            % (SHA_A, SHA_B))

    def test_golden(self):
        import hashlib
        data = prereg.loads(self.TEXT)
        want = ('{"commits":{"runner":"%s","workflow-0.8.1":"%s"},"review":{"cases":["c1","c2"],"seed":7}}'
                % (SHA_A, SHA_B)).encode()
        self.assertEqual(prereg.canonical(data), want)
        self.assertEqual(prereg.digest(data), "sha256:" + hashlib.sha256(want).hexdigest())
        self.assertRegex(prereg.digest(data), r"^sha256:[0-9a-f]{64}$")

    def test_key_order_whitespace_comments_and_quoting_do_not_change_it(self):
        base = prereg.digest(prereg.loads(self.TEXT))
        same = ("[review]\ncases=[\n 'c1' ,  # one\n \"c2\",\n]\n  'seed'   =   7   # seven\n\n\n"
                "[commits]\n'workflow-0.8.1'='%s'\n\"runner\" = '%s'\r\n" % (SHA_B, SHA_A))
        self.assertEqual(prereg.digest(prereg.loads(same)), base)
        self.assertEqual(prereg.digest(prereg.loads(prereg.dumps(prereg.loads(self.TEXT)))), base)
        self.assertEqual(prereg.digest(prereg.loads(self.TEXT.replace("seed = 7", "seed = 0x7"))), base, "7 however written")

    def test_any_value_changes_it(self):
        base = prereg.digest(prereg.loads(self.TEXT))
        for old, new in (("seed = 7", "seed = 8"), ("seed = 7", "seed = 7.0"), ("seed = 7", 'seed = "7"'),
                         ('["c1", "c2"]', '["c2", "c1"]'), ('["c1", "c2"]', '["c1"]'), (SHA_A, SHA_A[:-1] + "b"),
                         ("[review]\n", "[review]\nattempts = 3\n"), ("[review]", "[Review]")):
            with self.subTest(new=new):
                self.assertIn(old, self.TEXT)
                self.assertNotEqual(prereg.digest(prereg.loads(self.TEXT.replace(old, new, 1))), base)

    def test_key_order_in_python_does_not_change_it(self):
        data = valid()
        shuffled = {k: dict(reversed(list(v.items()))) for k, v in reversed(list(data.items()))}
        self.assertEqual(prereg.digest(shuffled), prereg.digest(data))


class Problems(unittest.TestCase):
    def test_a_valid_one_has_none_and_nothing_open(self):
        self.assertEqual(prereg.problems(valid()), [])
        self.assertEqual(prereg.open_items(valid()), [])

    def test_open_values_are_listed_not_wrong(self):
        data = valid(commits={A: "", B: SHA_B}, cases=[])
        self.assertEqual(prereg.problems(data), [])
        self.assertEqual(prereg.open_items(data), ["commits.runner", "review.cases"])

    def test_wrong_values(self):
        data = valid(commits={A: "abc1234", B: SHA_B.upper()})
        del data["build"]["attempts"]
        data["review"]["seed"] = True
        data["review"]["sample"] = 0
        data["analysis"].update(level=1.5, resamples="many", window=-1)
        self.assertEqual(prereg.problems(data), [
            "review.seed should be an integer", "analysis.resamples should be an integer", "build.attempts is missing",
            'commits.runner should be a full commit SHA (40 lowercase hex digits)',
            'commits."workflow-0.8.1" should be a full commit SHA (40 lowercase hex digits)',
            "analysis.level should be between 0 and 1", "analysis.window should be at least 0",
            "review.sample should be at least 1"])
        self.assertEqual(prereg.problems({"commits": "x"})[0], "commits.runner is missing")

    def test_read_refuses_a_wrong_or_unreadable_file(self):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, True)
        with self.assertRaisesRegex(prereg.PreregError, "can't read"):
            prereg.read(d / "none.toml")
        (d / "p.toml").write_text("[review]\nseed = 'x'\n")
        with self.assertRaisesRegex(prereg.PreregError, r"p\.toml: .*review\.seed should be an integer"):
            prereg.read(d / "p.toml")
        (d / "p.toml").write_text("x = \n")
        with self.assertRaisesRegex(prereg.PreregError, r"p\.toml: line 1: "):
            prereg.read(d / "p.toml")
        (d / "p.toml").write_text(prereg.dumps(valid()))
        self.assertEqual(prereg.read(d / "p.toml"), (valid(), prereg.digest(valid())))


def target(id_, line=10, kind="missing-test"):
    return {"id": id_, "file": "src/a.py", "line": line, "kind": kind, "tree": "t1", "unit": "core", "lens": "tests"}


HIT = {"file": "src/a.py", "line": 10, "kind": "missing-test", "title": "x"}


def result(case, arm, prereg_hash, commit=None, found=True):
    return {"case": case, "arm": arm, "ok": True, "findings": [HIT] if found else [], "cost": 1.0, "seconds": 1.0,
            "commit": commit or (SHA_A if arm == A else SHA_B), "preregistration": prereg_hash}


class ReportRefuses(unittest.TestCase):
    cases = [target("c1"), target("c2")]

    def setUp(self):
        self.data = valid()
        self.hash = prereg.digest(self.data)
        self.registration = {"hash": self.hash, "commits": self.data["commits"], "cases": self.data["review"]["cases"]}

    def lines(self, h):
        return [result(c, arm, h) for c in ("c1", "c2") for arm in (A, B)]

    def run_report(self, results, registration=None):
        return report.report(results, self.cases, [], (A, B), resamples=50,
                             prereg=self.registration if registration is None else registration)

    def test_only_its_own_lines_are_read_the_others_counted_by_hash(self):
        other = prereg.digest(valid(cases=["c1"]))
        mixed = self.lines(self.hash) + self.lines(other) + [result("c1", A, None), {**result("c1", B, ""), "ok": False}]
        r = self.run_report(mixed)
        self.assertEqual(r["preregistration"]["hash"], self.hash)
        self.assertEqual(r["preregistration"]["refused"], {"otherPreregistration": 6, "otherCommit": 0,
                                                           "unregisteredCase": 0, "hashes": {other: 4, "none": 2}})
        self.assertEqual(r["matcher"][A]["reviews"], 2, "only the lines of this pre-registration are matched")
        self.assertEqual(r["skipped"]["failed"][B], 0, "a refused line is not counted again as failed")
        self.assertEqual(r["measures"]["recall"]["cases"], 2)
        alone = self.run_report(self.lines(self.hash))
        self.assertEqual(r["measures"], alone["measures"], "the refused lines change no figure")
        text = report.render(r)
        self.assertIn(f"pre-registration {self.hash}", text)
        self.assertIn(f"refused 6 lines from another pre-registration: none (2), {other} (4)", text)

    def test_mixed_data_alone_gives_no_figures(self):
        r = self.run_report(self.lines("sha256:other"))
        self.assertEqual(r["preregistration"]["refused"]["otherPreregistration"], 4)
        self.assertEqual(r["measures"]["recall"]["cases"], 0)

    def test_another_commit_or_an_unregistered_case(self):
        results = self.lines(self.hash) + [result("c1", A, self.hash, commit="c" * 40), result("c3", B, self.hash)]
        r = self.run_report(results)
        self.assertEqual(r["preregistration"]["refused"], {"otherPreregistration": 0, "otherCommit": 1,
                                                           "unregisteredCase": 1, "hashes": {}})
        text = report.render(r)
        self.assertIn("refused 1 line run at a commit other than their arm's registered one", text)
        self.assertIn("refused 1 line of cases not registered", text)

    def test_open_commits_and_cases_refuse_nothing(self):
        data = valid(commits={A: "", B: ""}, cases=[])
        h = prereg.digest(data)
        results = [result("c1", A, h, commit="d" * 40), result("c9", B, h)]
        r = self.run_report(results, {"hash": h, "commits": data["commits"], "cases": []})
        self.assertEqual(r["preregistration"]["refused"]["otherCommit"] + r["preregistration"]["refused"]["unregisteredCase"], 0)
        self.assertEqual(r["skipped"]["unknownCase"], 1)

    def test_successful_lines_past_the_registered_attempts_are_refused(self):
        # Assumed 2027-01-01, not confirmed (docs/assumptions/runner-benchmark.md): a 4th and 5th review of a case
        # and arm under the same hash would shift its mean; only the first `attempts` successful ones are read.
        registration = {**self.registration, "attempts": 2}
        failed = {**result("c1", A, self.hash, found=False), "ok": False}
        extra = [result("c1", A, self.hash, found=False), result("c1", A, self.hash, found=False)]
        results = [result("c1", A, self.hash), failed, result("c1", A, self.hash)] + extra + [
            result("c1", B, self.hash), result("c1", B, self.hash)]
        r = self.run_report(results, registration)
        self.assertEqual(r["preregistration"]["refused"]["extraAttempt"], 2)
        self.assertEqual(r["skipped"]["failed"][A], 1, "a failed line is no attempt, and not refused")
        self.assertEqual(r["matcher"][A]["reviews"], 2)
        self.assertEqual(r["measures"]["findings"][A]["estimate"], 1.0, "the extra empty reviews change no figure")
        self.assertIn("refused 2 lines past the registered attempts of their case and arm", report.render(r))
        unset = self.run_report(results)
        self.assertNotIn("extraAttempt", unset["preregistration"]["refused"], "attempts unset: none refused")
        self.assertEqual(unset["matcher"][A]["reviews"], 4)

    def test_without_a_registration_nothing_is_refused(self):
        r = report.report(self.lines("sha256:other"), self.cases, [], (A, B), resamples=50)
        self.assertIsNone(r["preregistration"])
        self.assertEqual(r["measures"]["recall"]["cases"], 2)
        self.assertNotIn("pre-registration", report.render(r))


class Commands(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.data = valid(commits={A: SHA_A, B: ""})
        (self.dir / "p.toml").write_text(prereg.dumps(self.data))
        self.hash = prereg.digest(self.data)
        results = [result(c, arm, self.hash) for c in ("c1", "c2") for arm in (A, B)]
        results += [result("c1", A, "sha256:pilot"), result("c2", B, "sha256:pilot"), result("c1", B, None)]
        (self.dir / "results.jsonl").write_text("".join(json.dumps(r) + "\n" for r in results))
        (self.dir / "cases.jsonl").write_text("".join(json.dumps(c) + "\n" for c in ReportRefuses.cases))
        (self.dir / "non-issues.jsonl").write_text("")

    def main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = bench.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def report(self, *args):
        return self.main("report", "--results", str(self.dir / "results.jsonl"), "--cases", str(self.dir / "cases.jsonl"),
                         "--non-issues", str(self.dir / "non-issues.jsonl"), "--preregistration", str(self.dir / "p.toml"),
                         *args)

    def test_the_report_refuses_another_pre_registrations_lines_naming_how_many(self):
        code, out, _ = self.report()
        self.assertEqual(code, 0)
        self.assertIn(f"pre-registration {self.hash}", out)
        self.assertIn("still open in it: commits.\"workflow-0.8.1\"", out)
        self.assertIn("refused 3 lines from another pre-registration: none (1), sha256:pilot (2)", out)
        self.assertIn("recall (case found): 2 paired cases", out)
        code, out, _ = self.report("--json")
        pre = json.loads(out)["preregistration"]
        self.assertEqual((pre["hash"], pre["refused"]["otherPreregistration"], pre["departures"]), (self.hash, 3, []))

    def test_the_report_reads_only_the_registered_attempts(self):
        attempts = self.data["review"]["attempts"]
        with (self.dir / "results.jsonl").open("a") as f:
            f.write("".join(json.dumps(result("c1", A, self.hash)) + "\n" for _ in range(attempts)))
        code, out, _ = self.report("--json")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["preregistration"]["refused"]["extraAttempt"], 1,
                         "c1 under A has attempts + 1 lines: one past the registered count")

    def test_the_analysis_comes_from_it_and_a_flag_that_differs_is_a_departure(self):
        self.data["analysis"].update(seed=3, resamples=40, window=2, level=0.8)
        (self.dir / "p.toml").write_text(prereg.dumps(self.data))
        self.hash = prereg.digest(self.data)
        lines = [result(c, arm, self.hash) for c in ("c1", "c2") for arm in (A, B)]
        (self.dir / "results.jsonl").write_text("".join(json.dumps(r) + "\n" for r in lines))
        r = json.loads(self.report("--json")[1])
        self.assertEqual((r["seed"], r["resamples"], r["window"], r["level"]), (3, 40, 2, 0.8))
        self.assertEqual(r["preregistration"]["departures"], [])
        code, out, _ = self.report("--seed", "5", "--window", "2")
        self.assertEqual(code, 0)
        self.assertIn("departs from it: --seed 5 (registered 3)", out)
        self.assertNotIn("--window", out)

    def test_a_pre_registration_that_cannot_be_read_stops_the_report(self):
        (self.dir / "p.toml").write_text("[review]\nseed = {}\n")
        code, out, err = self.report()
        self.assertEqual((code, out), (2, ""))
        self.assertIn("inline tables", err)

    def test_the_preregistration_command(self):
        code, out, _ = self.main("preregistration", "--preregistration", str(self.dir / "p.toml"))
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines(), [self.hash, 'still open: commits."workflow-0.8.1"'])
        code, out, _ = self.main("preregistration", "--preregistration", str(self.dir / "p.toml"), "--json")
        self.assertEqual(json.loads(out), {"file": str(self.dir / "p.toml"), "hash": self.hash,
                                           "open": ['commits."workflow-0.8.1"']})
        code, out, err = self.main("preregistration", "--preregistration", str(self.dir / "missing.toml"))
        self.assertEqual((code, out), (2, ""))
        self.assertIn("can't read", err)

    def test_the_committed_file_by_default(self):
        code, out, _ = self.main("preregistration", "--json")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["hash"], prereg.digest(prereg.load(BENCH / "preregistration.toml")))
        self.assertTrue(re.fullmatch(r"sha256:[0-9a-f]{64}", json.loads(out)["hash"]))


if __name__ == "__main__":
    unittest.main()
