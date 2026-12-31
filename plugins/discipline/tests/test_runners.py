"""The runner layer (docs/proposals/dag-runner.md §3.3 "The adapter contract", "Endings", "Liveness", §5
"Runners"; docs/SPEC.md §6.9): the fake runner's scripts (every step kind) and its refusal outside tests;
every ending classified, two nudges then a flake, no nudge after a permission denial; the schema validator;
liveness with real child processes (a silent busy one is not stalled, a silent idle one is, and its process
group is ended); and the ceiling from seeded step histories, with the fallback for a thin one."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from discipline import review, signals  # noqa: E402
from discipline import runners as r  # noqa: E402

SCHEMA = {
    "type": "object",
    "required": ["status", "findings"],
    "properties": {
        "status": {"type": "string", "enum": ["done", "blocked"]},
        "count": {"type": ["number", "null"]},
        "findings": {"type": "array", "items": {
            "type": "object", "required": ["kind"],
            "properties": {"kind": {"type": "string", "pattern": "^[a-z0-9]+(-[a-z0-9]+)*$"},
                           "lines": {"type": "array", "items": {"type": "integer"}}}}},
    },
}
GOOD = {"status": "done", "findings": [{"kind": "missing-test", "lines": [3, 4]}]}
FAST = r.Limits(idle=2, ceiling=60, poll=0.2, grace=2)
# A busy child gets an idle limit of 3 s: `ps` on Linux counts CPU time in whole seconds, so even on a
# loaded machine a busy loop shows a gain well within it.
BUSY = r.Limits(idle=3, ceiling=60, poll=0.2, grace=2)


def fake(script, **env):
    with mock.patch.dict(os.environ, {r.FAKE_ENV: "1", **env}):
        return r.FakeRunner(script)


class Tmp(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()


class FakeRunnerTest(Tmp):
    def test_refused_without_the_test_variable(self):
        env = {k: v for k, v in os.environ.items() if k != r.FAKE_ENV}
        with mock.patch.dict(os.environ, env, clear=True):
            with self.assertRaises(r.RunnerError) as e:
                r.FakeRunner({})
            with self.assertRaises(r.RunnerError):
                r.get_runner("fake")
        self.assertIn("DISCIPLINE_FAKE_RUNNER=1", str(e.exception))
        self.assertNotIn("\n", str(e.exception))
        with mock.patch.dict(os.environ, {r.FAKE_ENV: "yes"}):
            with self.assertRaises(r.RunnerError):
                r.FakeRunner({})

    def test_registry(self):
        self.assertIs(r.RUNNERS["fake"], r.FakeRunner)
        caps = r.runner_class("fake").capabilities.as_dict()  # readable without starting it
        self.assertEqual(set(caps), {"schema", "read_only", "resume", "tokens", "cost"})
        self.assertTrue(caps["resume"])
        with self.assertRaises(r.RunnerError) as e:
            r.runner_class("nope")
        self.assertIn("fake", str(e.exception))
        with self.assertRaises(ValueError):
            r.register(r.FakeRunner)  # a name of its own

    def test_answer(self):
        out = fake({"builder": [{"answer": GOOD, "usage": {"input": 10, "output": 5, "cache": 2, "costUsd": 0.25}}]}
                   ).run("builder", "build it", SCHEMA, self.dir, model="m1")
        self.assertEqual(out["ending"], "ok")
        self.assertEqual(out["result"], GOOD)
        self.assertEqual(out["usage"]["tokens"], {"input": 10, "output": 5, "cache": 2})
        self.assertEqual(out["usage"]["costUsd"], 0.25)
        self.assertEqual(out["usage"]["model"], "m1")
        self.assertIsInstance(out["usage"]["seconds"], float)
        kinds = [e["event"] for e in out["events"]]
        self.assertEqual(kinds[0], "started")
        self.assertIn("output", kinds)
        self.assertEqual(out["events"][-1], {**out["events"][-1], "event": "ended", "ending": "ok"})

    def test_unknown_usage_is_none(self):
        out = fake({"builder": [{"answer": GOOD}]}).run("builder", "p", SCHEMA, self.dir)
        self.assertEqual(out["usage"]["tokens"], {"input": None, "output": None, "cache": None})
        self.assertIsNone(out["usage"]["costUsd"])
        self.assertIsNone(out["usage"]["model"])
        self.assertEqual(out["usage"]["billing"], "unknown")

    def test_edit_then_answer(self):
        (self.dir / "old.txt").write_text("x")
        runner = fake({"builder": [{"edit": {"src/a.py": "A = 1\n", "old.txt": None}}, {"answer": GOOD}]})
        out = runner.run("builder", "p", SCHEMA, self.dir)
        self.assertEqual(out["ending"], "ok")
        self.assertEqual((self.dir / "src" / "a.py").read_text(), "A = 1\n")
        self.assertFalse((self.dir / "old.txt").exists())
        self.assertIn({"event": "edited", "paths": ["old.txt", "src/a.py"]},
                      [{k: e[k] for k in ("event", "paths")} for e in out["events"] if e["event"] == "edited"])
        self.assertEqual(len(runner.calls), 1)

    def test_silent(self):
        out = fake({"reviewer": [{"silent": True}, {"answer": GOOD}]}).run("reviewer", "p", SCHEMA, self.dir)
        self.assertEqual(out["ending"], "idle")
        self.assertIsNone(out["result"])
        self.assertIn("stalled", [e["event"] for e in out["events"]])

    def test_deny_is_never_nudged(self):
        runner = fake({"builder": [{"deny": {"tool": "Bash", "input": {"command": "rm -rf /"}}}, {"answer": GOOD}]})
        out = runner.run("builder", "p", SCHEMA, self.dir)
        self.assertEqual(out["ending"], "permission-denied")
        self.assertIn("Bash", out["reason"])
        self.assertIn("rm -rf /", out["reason"])
        self.assertEqual(len(runner.calls), 1)
        self.assertNotIn("nudged", [e["event"] for e in out["events"]])

    def test_fail(self):
        out = fake({"builder": [{"fail": "the harness crashed"}]}).run("builder", "p", SCHEMA, self.dir)
        self.assertEqual((out["ending"], out["reason"]), ("error", "the harness crashed"))

    def test_no_step_left(self):
        out = fake({"builder": [{"edit": {"a": "1"}}]}).run("builder", "p", SCHEMA, self.dir)
        self.assertEqual(out["ending"], "error")
        self.assertIn("no step left", out["reason"])
        out = fake({}).run("skeptic", "p", SCHEMA, self.dir)
        self.assertEqual(out["ending"], "error")

    def test_steps_play_in_order_across_calls(self):
        runner = fake({"builder": [{"answer": GOOD}, {"answer": {**GOOD, "status": "blocked"}}]})
        self.assertEqual(runner.run("builder", "one", SCHEMA, self.dir)["result"]["status"], "done")
        self.assertEqual(runner.run("builder", "two", SCHEMA, self.dir)["result"]["status"], "blocked")
        self.assertNotEqual(runner.calls[0]["session"], runner.calls[1]["session"])

    def test_script_from_a_file(self):
        path = self.dir / "script.json"
        path.write_text(json.dumps({"fixer": [{"answer": GOOD}]}))
        with mock.patch.dict(os.environ, {r.FAKE_ENV: "1", r.FAKE_SCRIPT_ENV: str(path)}):
            runner = r.get_runner("fake")
        self.assertEqual(runner.run("fixer", "p", SCHEMA, self.dir)["ending"], "ok")
        path.write_text("{not json")
        with mock.patch.dict(os.environ, {r.FAKE_ENV: "1", r.FAKE_SCRIPT_ENV: str(path)}):
            with self.assertRaises(r.RunnerError):
                r.get_runner("fake")

    def test_malformed_scripts_refused(self):
        for script in ([], {"b": {}}, {"b": [{}]}, {"b": [{"answer": 1, "prose": "x"}]}, {"b": [{"wait": 1}]},
                       {"b": [{"prose": 3}]}, {"b": [{"silent": 5}]}, {"b": [{"deny": {"input": 1}}]},
                       {"b": [{"edit": {"../out": "x"}}]}, {"b": [{"edit": {"/etc/x": "x"}}]},
                       {"b": [{"edit": {}}]}, {"b": [{"edit": {"a": 3}}]}, {"b": [{"answer": 1, "usage": 3}]},
                       {"b": [{"answer": 1, "extra": 1}]}):
            with self.subTest(script=script), self.assertRaises(r.RunnerError):
                fake(script)


class EndingTest(Tmp):
    def test_two_nudges_then_a_flake(self):
        runner = fake({"builder": [{"prose": "Which option do you want?"}] * 3 + [{"answer": GOOD}]})
        out = runner.run("builder", "build it", SCHEMA, self.dir)
        self.assertEqual(out["ending"], "flake")
        self.assertIsNone(out["result"])
        self.assertEqual([c["prompt"] for c in runner.calls], ["build it", r.PROSE_NUDGE, r.PROSE_NUDGE])
        self.assertEqual(len({c["session"] for c in runner.calls}), 1)  # nudged in the same session
        self.assertEqual([e["nudge"] for e in out["events"] if e["event"] == "nudged"], [1, 2])
        self.assertIn("after 2 nudges", out["reason"])

    def test_prose_then_an_answer(self):
        runner = fake({"builder": [{"prose": "Should I?", "usage": {"input": 1, "output": 1, "cache": 0, "costUsd": 0.1}},
                                   {"answer": GOOD, "usage": {"input": 2, "output": 3, "cache": 1, "costUsd": 0.2}}]})
        out = runner.run("builder", "p", SCHEMA, self.dir)
        self.assertEqual(out["ending"], "ok")
        self.assertEqual(out["usage"]["tokens"], {"input": 3, "output": 4, "cache": 1})
        self.assertAlmostEqual(out["usage"]["costUsd"], 0.3)

    def test_unknown_in_one_attempt_is_unknown_in_the_sum(self):
        runner = fake({"builder": [{"prose": "?"}, {"answer": GOOD, "usage": {"input": 2, "costUsd": 0.2}}]})
        out = runner.run("builder", "p", SCHEMA, self.dir)
        self.assertIsNone(out["usage"]["tokens"]["input"])
        self.assertIsNone(out["usage"]["costUsd"])

    def test_parse_error_nudge_names_the_error(self):
        runner = fake({"builder": [{"prose": '{"status": "done",'}, {"answer": {"status": "maybe", "findings": []}},
                                   {"answer": GOOD}]})
        out = runner.run("builder", "p", SCHEMA, self.dir)
        self.assertEqual(out["ending"], "ok")
        self.assertIn("not valid JSON", runner.calls[1]["prompt"])
        self.assertIn("$.status", runner.calls[2]["prompt"])
        self.assertIn('"maybe" is not one of', runner.calls[2]["prompt"])

    def test_no_nudge_when_the_runner_cannot_resume(self):
        class OneShot(r.FakeRunner):
            capabilities = r.Capabilities(schema=False, read_only=False, resume=False, tokens=False, cost=False)
        with mock.patch.dict(os.environ, {r.FAKE_ENV: "1"}):
            runner = OneShot({"builder": [{"prose": "?"}, {"answer": GOOD}]})
        out = runner.run("builder", "p", SCHEMA, self.dir)
        self.assertEqual(out["ending"], "flake")
        self.assertIn("can't resume", out["reason"])
        self.assertEqual(len(runner.calls), 1)

    def test_nudges_from_the_limits(self):
        runner = fake({"builder": [{"prose": "?"}, {"answer": GOOD}]})
        out = runner.run("builder", "p", SCHEMA, self.dir, limits=r.Limits(nudges=0))
        self.assertEqual(out["ending"], "flake")
        self.assertEqual(len(runner.calls), 1)

    def test_no_nudge_once_the_budget_is_spent(self):
        runner = fake({"builder": [{"prose": "?", "usage": {"costUsd": 1.5}}, {"answer": GOOD}]})
        out = runner.run("builder", "p", SCHEMA, self.dir, limits=r.Limits(budget_usd=1.0))
        self.assertEqual(out["ending"], "budget")
        self.assertEqual(len(runner.calls), 1)

    def test_classify_every_ending(self):
        cases = [
            (r.Attempt(answer=GOOD), "ok"),
            (r.Attempt(text=json.dumps(GOOD)), "ok"),
            (r.Attempt(text="```json\n" + json.dumps(GOOD) + "\n```"), "ok"),
            (r.Attempt(answer=GOOD, error="exit 1"), "ok"),  # the result decides, not the failure flag
            (r.Attempt(limit="idle", answer=GOOD), "idle"),
            (r.Attempt(limit="ceiling"), "ceiling"),
            (r.Attempt(limit="budget"), "budget"),
            (r.Attempt(error="crashed"), "error"),
            (r.Attempt(text="{bad", error="crashed"), "error"),
            (r.Attempt(denied=[{"tool": "Write", "input": {"file_path": "x"}}], answer=GOOD), "permission-denied"),
            (r.Attempt(text="Which one?"), None),
            (r.Attempt(text=""), None),
            (r.Attempt(text="[1, 2"), None),
            (r.Attempt(answer={"status": "done"}), None),
        ]
        for attempt, ending in cases:
            with self.subTest(attempt=attempt):
                end = r.classify(attempt, SCHEMA)
                self.assertEqual(end.ending, ending)
                self.assertEqual(end.nudge is not None, ending is None)
                self.assertEqual(end.result, GOOD if ending == "ok" else None)
        self.assertEqual(r.classify(r.Attempt(text="Which one?"), SCHEMA).nudge, r.PROSE_NUDGE)
        with self.assertRaises(ValueError):
            r.classify(r.Attempt(limit="tired"), SCHEMA)

    def test_parse_answer(self):
        self.assertEqual(r.parse_answer('  {"a": 1}\n'), ({"a": 1}, None))
        self.assertEqual(r.parse_answer("```\n[1]\n```"), ([1], None))
        self.assertEqual(r.parse_answer("Should I go on?")[1], "prose")
        self.assertIs(r.parse_answer("   ")[0], r.NO_ANSWER)
        value, why = r.parse_answer('{"a": }')
        self.assertIs(value, r.NO_ANSWER)
        self.assertIn("not valid JSON", why)

    def test_limits_checked(self):
        for bad in ({"idle": 0}, {"ceiling": -1}, {"poll": True}, {"nudges": -1}, {"nudges": 1.5},
                    {"budget_usd": -1}, {"grace": "10"}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                r.Limits(**bad)
        self.assertEqual((r.Limits().idle, r.Limits().ceiling, r.Limits().nudges), (600, 3600, 2))


class ValidatorTest(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(r.validate(GOOD, SCHEMA), [])
        self.assertEqual(r.validate({**GOOD, "count": None, "extra": 1}, SCHEMA), [])
        self.assertEqual(r.validate({**GOOD, "count": 2.5}, SCHEMA), [])
        self.assertEqual(r.validate("anything", {}), [])

    def test_invalid(self):
        cases = [
            ({"findings": []}, "$: missing required 'status'"),
            ({**GOOD, "status": 3}, "$.status: expected string, got integer"),
            ({**GOOD, "status": "later"}, '$.status: "later" is not one of ["done", "blocked"]'),
            ({**GOOD, "count": "2"}, "$.count: expected number or null, got string"),
            ({**GOOD, "count": True}, "$.count: expected number or null, got boolean"),
            ({**GOOD, "findings": {}}, "$.findings: expected array, got object"),
            ({**GOOD, "findings": [{"kind": "x"}, {}]}, "$.findings[1]: missing required 'kind'"),
            ({**GOOD, "findings": [{"kind": "Bad Kind"}]}, '$.findings[0].kind: "Bad Kind" does not match'),
            ({**GOOD, "findings": [{"kind": "x", "lines": [1, 2.5]}]}, "$.findings[0].lines[1]: expected integer, got number"),
            ([], "$: expected object, got array"),
        ]
        for value, error in cases:
            with self.subTest(value=value):
                errors = r.validate(value, SCHEMA)
                self.assertTrue(any(e.startswith(error) for e in errors), errors)

    def test_every_error_reported(self):
        self.assertEqual(len(r.validate({"status": "x"}, SCHEMA)), 2)  # the enum and the missing findings

    def test_a_broken_schema_is_an_error(self):
        with self.assertRaises(ValueError):
            r.validate(1, {"type": "question"})
        with self.assertRaises(ValueError):
            r.validate(1, ["not", "a", "schema"])


class ProcessTableTest(unittest.TestCase):
    def test_cpu_times(self):
        for text, seconds in (("00:00:00", 0), ("00:01:02", 62), ("1:02:03", 3723), ("1-02:03:04", 93784),
                              ("12-00:00:00", 1036800), ("0:02.50", 2.5), ("12:34,5", 754.5), (" 03:04 ", 184)):
            with self.subTest(text=text):
                self.assertAlmostEqual(r.parse_cpu_time(text), seconds)
        for bad in ("", "12", "a:b", "1-", "1:2:3:4", "-1:00"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                r.parse_cpu_time(bad)

    def test_table_and_tree(self):
        table = r.parse_process_table("    1     0 00:00:01\n  10     1 00:00:05\n  11    10 00:01:00\n"
                                      "  12    11 0:00.50\n  20     1 00:00:09\ngarbage line\n  13 10\n")
        self.assertEqual(table[11], (10, 60.0))
        self.assertNotIn(13, table)
        self.assertEqual(r.tree_cpu(10, table), {10: 5.0, 11: 60.0, 12: 0.5})
        self.assertEqual(r.tree_cpu(99, table), {})

    def test_the_real_table_has_this_process(self):
        table = r.process_table()
        self.assertEqual(table[os.getpid()][0], os.getppid())

    def test_liveness_pure(self):
        live = r.Liveness(idle=10, now=0, cpu={1: 1.0, 2: 0.0})
        self.assertFalse(live.sample({1: 1.0, 2: 0.0}, now=5))
        self.assertFalse(live.stalled(9))
        self.assertTrue(live.stalled(10))
        live.output(8)
        self.assertFalse(live.stalled(17))
        self.assertTrue(live.stalled(18))
        self.assertFalse(live.sample({1: 1.0}, now=12))   # a process that went away gains nothing
        self.assertTrue(live.sample({1: 1.0, 3: 2.0}, now=15))  # a new one counts all of its time
        self.assertFalse(live.stalled(24))
        live = r.Liveness(idle=10, now=0, cpu={1: 0.0})
        self.assertTrue(live.sample({1: 1.0}, now=9))  # slow work adds up against the last activity


def _state(pid: int) -> str:
    out = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
    return out


class LivenessProcessTest(Tmp):
    """Real child processes, short limits."""

    def test_silent_but_busy_is_not_stalled(self):
        busy = "import time\nt = time.time()\nwhile time.time() - t < 5:\n    pass\n"
        s = r.supervise([sys.executable, "-c", busy], self.dir, limits=BUSY)
        self.assertIsNone(s.limit)
        self.assertEqual(s.returncode, 0)
        self.assertGreaterEqual(s.seconds, 4.5)
        self.assertNotIn("stalled", [e["event"] for e in s.events])

    def test_busy_grandchild_counts(self):
        script = (f"{sys.executable} -c 'import time\nt = time.time()\nwhile time.time() - t < 5:\n    pass\n'; "
                  "echo done")
        s = r.supervise(["sh", "-c", script], self.dir, limits=BUSY)
        self.assertIsNone(s.limit)
        self.assertEqual(s.stdout.strip(), "done")

    def test_silent_and_idle_is_stalled_and_its_group_ended(self):
        pidfile = self.dir / "pid"
        started = time.monotonic()
        s = r.supervise(["sh", "-c", f"sleep 60 & echo $! > {pidfile}; wait"], self.dir, limits=FAST)
        self.assertLess(time.monotonic() - started, 20)
        self.assertEqual(s.limit, "idle")
        self.assertIsNone(s.returncode)
        events = [e["event"] for e in s.events]
        self.assertIn("stalled", events)
        self.assertEqual(events[-1], "exited")
        grandchild = int(pidfile.read_text())
        for _ in range(50):
            if _state(grandchild) in ("", "Z", "Z+"):
                break
            time.sleep(0.1)
        self.assertIn(_state(grandchild), ("", "Z", "Z+"))  # the whole group ended, not just the child

    def test_term_ignored_then_killed(self):
        s = r.supervise(["sh", "-c", "trap '' TERM; sleep 60"], self.dir,
                        limits=r.Limits(idle=1, ceiling=60, poll=0.2, grace=0.5))
        self.assertEqual(s.limit, "idle")

    def test_over_the_ceiling(self):
        busy = "while True:\n    pass\n"
        s = r.supervise([sys.executable, "-c", busy], self.dir, limits=r.Limits(idle=30, ceiling=1.5, poll=0.2, grace=2))
        self.assertEqual(s.limit, "ceiling")
        self.assertIn("over-ceiling", [e["event"] for e in s.events])

    def test_output_and_stdin(self):
        s = r.supervise(["sh", "-c", "cat; echo err >&2"], self.dir, stdin="hello prompt", limits=FAST)
        self.assertEqual((s.stdout, s.stderr.strip(), s.returncode), ("hello prompt", "err", 0))
        self.assertIn("output", [e["event"] for e in s.events])

    def test_exit_code_recorded_not_judged(self):
        s = r.supervise(["sh", "-c", "echo '{}'; exit 3"], self.dir, limits=FAST)
        self.assertEqual((s.returncode, s.limit, s.stdout.strip()), (3, None, "{}"))


def _steps(role, durations):
    return [{"kind": "step", "role": role, "seconds": d, "started": 1 + i} for i, d in enumerate(durations)]


class CeilingTest(Tmp):
    def test_three_times_p90(self):
        history = _steps("builder", [10, 20, 30, 40, 50, 60, 70, 80, 90, 100]) + _steps("reviewer", [1000] * 10)
        self.assertEqual(r.ceiling("builder", history), 3 * 90)
        self.assertEqual(r.ceiling("reviewer", history), 3000)
        self.assertEqual(r.ceiling("builder", _steps("builder", [5, 1, 4, 2, 3])), 15)  # unsorted, p90 of 5 is the 5th
        self.assertEqual(r.ceiling("builder", history, multiple=2), 180)

    def test_thin_history_falls_back(self):
        history = _steps("builder", [10, 20, 30, 40]) + _steps("builder", [None, None]) + _steps("skeptic", [5] * 9)
        self.assertEqual(r.ceiling("builder", history), r.CEILING_FALLBACK)
        self.assertEqual(r.ceiling("builder", history, fallback=120), 120)
        self.assertEqual(r.ceiling("fixer", []), 3600)
        gates = [{"kind": "gate", "role": "builder", "seconds": 10}] * 9
        self.assertEqual(r.ceiling("builder", gates), 3600)

    def test_p90(self):
        self.assertIsNone(r.p90([]))
        self.assertEqual(r.p90([7]), 7)
        self.assertEqual(r.p90(range(1, 101)), 90)
        self.assertEqual(r.p90(range(1, 21)), 18)

    def test_the_ceiling_and_the_steps_signal_read_the_same_steps(self):
        # Regression (records#3): the ceiling kept its own p90, minimum and selection of timed steps, and
        # dropped 0-second steps the `steps` signal counts, so the report and the limit disagreed.
        self.assertIs(r.p90, review.p90)
        self.assertIs(r.BILLING, review.BILLING)
        self.assertEqual(r.MIN_HISTORY, signals.MINIMUM["steps"])
        history = _steps("builder", [0, 0, 10, 20, 30, 40, 50, 60, 70, 80])
        (row,) = signals.steps_signal(history)["roles"]
        self.assertEqual(r.ceiling("builder", history), 3 * row["p90Seconds"])
        thin = _steps("builder", [0, 10, 20, 30, 40])  # five timed steps: enough for both
        self.assertIsNotNone(signals.steps_signal(thin)["roles"][0]["p90Seconds"])
        self.assertEqual(r.ceiling("builder", thin), 3 * 40)

    def test_a_ceiling_of_zero_falls_back(self):
        self.assertEqual(r.ceiling("builder", _steps("builder", [0] * 10)), r.CEILING_FALLBACK)

    def test_step_history_from_a_runs_log(self):
        path = self.dir / "runs.jsonl"
        rows = _steps("builder", [10] * 6) + [{"kind": "gate", "seconds": 3}, {"run": "r1", "loop": "build"}]
        path.write_text("\n".join(json.dumps(x) for x in rows) + "\n{broken\n\n")
        history = r.step_history(path)
        self.assertEqual(len(history), 6)
        self.assertEqual(r.ceiling("builder", history), 30)
        self.assertEqual(r.step_history(self.dir / "missing.jsonl"), [])


if __name__ == "__main__":
    unittest.main()
