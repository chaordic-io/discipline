"""The runner layer (docs/proposals/dag-runner.md §3.3 "The adapter contract", "Endings", "Liveness", §5
"Runners"; docs/SPEC.md §6.9): the fake runner's scripts (every step kind) and its refusal outside tests;
every ending classified, two nudges then a flake, no nudge after a permission denial; the schema validator;
liveness with real child processes (a silent busy one is not stalled, a silent idle one is, and its process
group is ended); the ceiling from seeded step histories, with the fallback for a thin one; and roles to
runners (task dag-runner/04, §3.3 "Mapping"): resolution from the project settings, the plan-time refusal
of a role its runner can't meet, the mapping's problems for `discipline check`, and the `run:` limits."""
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

    def test_a_denial_the_agent_worked_around_keeps_its_answer(self):
        """Regression (the first live run, 2026-12-31): the guard denied a builder's heredoc that named
        `discipline run stop` inside a string; the builder finished with other tools and answered, and the node
        was failed anyway. A schema-valid answer after a denial is ok, the denial named in its reason
        (docs/assumptions/dag-runner.md#a93)."""
        runner = fake({"builder": [{"deny": {"tool": "Bash", "input": {"command": "python3 - <<EOF"}}, "answer": GOOD}]})
        out = runner.run("builder", "p", SCHEMA, self.dir)
        self.assertEqual((out["ending"], out["result"]), ("ok", GOOD))
        self.assertIn("permission denied: Bash", out["reason"])
        self.assertIn("python3 - <<EOF", out["reason"])
        self.assertEqual(len(runner.calls), 1)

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
                       {"b": [{"answer": 1, "extra": 1}]}, {"b": [{"deny": {"tool": "Bash"}, "prose": "x"}]}):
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
            # A denial worked around, then answered: ok (docs/assumptions/dag-runner.md#a93; it was permission-denied).
            (r.Attempt(denied=[{"tool": "Write", "input": {"file_path": "x"}}], answer=GOOD), "ok"),
            (r.Attempt(denied=[{"tool": "Write", "input": {"file_path": "x"}}], text="Which one?"), "permission-denied"),
            (r.Attempt(denied=[{"tool": "Write", "input": {"file_path": "x"}}], error="crashed"), "permission-denied"),
            # A denial then an answer the schema refuses fails as permission-denied, never nudged.
            (r.Attempt(denied=[{"tool": "Write", "input": {}}], answer={"done": 3}), "permission-denied"),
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


class Weak(r.Runner):
    """A test runner with neither schema enforcement nor read-only tools."""
    name = "weak"
    capabilities = r.Capabilities(schema=False, read_only=False, resume=True, tokens=False, cost=False)


class Writer(r.Runner):
    """A test runner that enforces schemas but can't limit a role's tools to reading."""
    name = "writer"
    capabilities = r.Capabilities(schema=True, read_only=False, resume=True, tokens=False, cost=False)


def with_test_runners():
    return mock.patch.dict(r.RUNNERS, {"weak": Weak, "writer": Writer})


class ResolveTest(unittest.TestCase):
    def test_no_mapping_is_claude_code_with_its_default_model(self):
        for settings in (None, {}, {"runners": {}}, {"runners": "nonsense"}):
            for role in r.roles():
                self.assertEqual(r.resolve(role, settings), r.Resolved("claude-code"), (settings, role))

    def test_the_roles_are_the_prompt_commands_with_answers(self):
        from discipline import prompt, runner_claude  # noqa: PLC0415
        self.assertEqual(r.roles(), (*prompt.ROLES, "answers"))
        self.assertEqual(r.roles(), prompt.ALL_ROLES)
        # The adapter knows every role, and the read-only ones are the same in both modules.
        self.assertEqual(set(runner_claude.READ_ONLY_ROLES), set(r.READ_ONLY_ROLES))
        self.assertIs(runner_claude.READ_ONLY_ROLES, r.READ_ONLY_ROLES)  # one definition, not a copy
        self.assertFalse(set(runner_claude.READ_ONLY_ROLES) & set(runner_claude.WRITING_ROLES))  # exactly one set each
        self.assertEqual(set(runner_claude.READ_ONLY_ROLES) | set(runner_claude.WRITING_ROLES), set(r.roles()))

    def test_the_default(self):
        s = {"runners": {"default": {"runner": "claude-code", "model": "opus", "billing": "subscription"}}}
        self.assertEqual(r.resolve("builder", s), r.Resolved("claude-code", "opus", None, "subscription"))
        self.assertEqual(r.resolve("reviewer", s), r.Resolved("claude-code", "opus", None, "subscription"))

    def test_a_role_override(self):
        s = {"runners": {"default": {"runner": "claude-code", "model": "opus", "billing": "subscription"},
                         "roles": {"skeptic": {"runner": "fake", "effort": "low"}}}}
        # Another runner: the default's model and billing are the default runner's, not this one's.
        self.assertEqual(r.resolve("skeptic", s), r.Resolved("fake", None, "low", None))
        self.assertEqual(r.resolve("builder", s), r.Resolved("claude-code", "opus", None, "subscription"))

    def test_a_model_override(self):
        s = {"runners": {"default": {"runner": "claude-code", "model": "opus"},
                         "roles": {"reviewer": {"runner": "claude-code", "model": "haiku", "effort": "high"},
                                   "fixer": {"runner": "claude-code"}}}}
        self.assertEqual(r.resolve("reviewer", s), r.Resolved("claude-code", "haiku", "high"))
        self.assertEqual(r.resolve("fixer", s).model, "opus")  # the same runner keeps the default's model
        self.assertEqual(r.resolve("builder", {"runners": {"roles": {"builder": {"runner": "claude-code",
                                                                                 "model": "sonnet"}}}}),
                         r.Resolved("claude-code", "sonnet"))

    def test_billing_per_runner_wins_over_the_defaults(self):
        s = {"runners": {"default": {"runner": "claude-code", "billing": "subscription"},
                         "claude-code": {"billing": "api"}, "fake": {"billing": "subscription"},
                         "roles": {"skeptic": {"runner": "fake"}}}}
        self.assertEqual(r.resolve("builder", s).billing, "api")
        self.assertEqual(r.resolve("skeptic", s).billing, "subscription")
        self.assertIsNone(r.resolve("builder", {"runners": {"default": {"billing": "free"}}}).billing)

    def test_malformed_values_are_passed_over(self):
        s = {"runners": {"default": {"runner": 3, "model": ["x"]}, "roles": {"builder": "fake", "fixer": {"runner": ""}}}}
        for role in ("builder", "fixer", "reviewer"):
            self.assertEqual(r.resolve(role, s), r.Resolved("claude-code"), role)

    def test_an_unknown_role(self):
        with self.assertRaises(r.RunnerError) as e:
            r.resolve("painter", {})
        self.assertIn("no role named 'painter'", str(e.exception))
        self.assertIn("answers", str(e.exception))


class PlanRefusalTest(unittest.TestCase):
    def roles_on(self, runner: str, **more) -> dict:
        return {"runners": {"default": {"runner": "claude-code"}, "roles": {role: {"runner": runner} for role in more.get("roles", r.roles())}}}

    def test_claude_code_meets_every_role(self):
        planned = r.plan(r.roles(), {})
        self.assertEqual(set(planned), set(r.roles()))
        self.assertTrue(all(p.runner == "claude-code" for p in planned.values()))

    def test_a_read_only_role_on_a_runner_without_read_only_tools_is_refused(self):
        with with_test_runners():
            r.plan(["builder", "fixer"], self.roles_on("writer"))  # the writing roles can run on it
            with self.assertRaises(r.RunnerError) as e:
                r.plan(["builder", "reviewer"], self.roles_on("writer"))
        lines = str(e.exception).split("\n")
        self.assertEqual(lines, ["the role reviewer can't run on the runner writer: it has no read-only tools"])

    def test_a_runner_without_schema_enforcement_is_refused_for_every_role(self):
        with with_test_runners():
            with self.assertRaises(r.RunnerError) as e:
                r.plan(["builder", "delta-reviewer"], self.roles_on("weak"))
        self.assertEqual(str(e.exception).split("\n"), [
            "the role builder can't run on the runner weak: it has no schema enforcement",
            "the role delta-reviewer can't run on the runner weak: it has no schema enforcement and no read-only tools"])

    def test_an_unknown_runner_and_an_unknown_role_are_refused(self):
        with self.assertRaises(r.RunnerError) as e:
            r.plan(["builder", "painter"], self.roles_on("codex", roles=["builder"]))
        lines = str(e.exception).split("\n")
        self.assertEqual(len(lines), 2, lines)
        self.assertIn("the role builder is mapped to the runner 'codex', which doesn't exist", lines[0])
        self.assertIn("no role named 'painter'", lines[1])

    def test_the_fake_runner_is_refused_outside_tests_and_meets_every_role_in_them(self):
        env = {k: v for k, v in os.environ.items() if k != r.FAKE_ENV}
        with mock.patch.dict(os.environ, env, clear=True):
            with self.assertRaises(r.RunnerError) as e:
                r.plan(["skeptic"], self.roles_on("fake"))
        self.assertEqual(str(e.exception), "the role skeptic can't run on the runner fake: the fake runner is for "
                                           "tests only: it runs when DISCIPLINE_FAKE_RUNNER=1 is set")
        with mock.patch.dict(os.environ, {r.FAKE_ENV: "1"}):
            self.assertEqual({p.runner for p in r.plan(r.roles(), self.roles_on("fake")).values()}, {"fake"})


class MappingProblemsTest(unittest.TestCase):
    def test_no_mapping_and_a_valid_mapping_have_none(self):
        self.assertEqual(r.problems(None), [])
        self.assertEqual(r.problems({}), [])
        self.assertEqual(r.problems({"runners": {"default": {"runner": "claude-code", "model": "opus"},
                                                 "roles": {"reviewer": {"runner": "claude-code", "model": "haiku"}},
                                                 "claude-code": {"billing": "subscription"}}}), [])

    def test_unknown_runners_and_roles_and_an_unmeetable_role(self):
        with with_test_runners():
            out = r.problems({"runners": {"default": {"runner": "codex"},
                                          "roles": {"painter": {"runner": "claude-code"}, "skeptic": {"runner": "writer"}},
                                          "pi": {"billing": "api"}}})
        text = "\n".join(out)
        self.assertIn("`runners.pi` names no runner", text)
        self.assertIn("`runners.default.runner` names no runner: 'codex'", text)
        self.assertIn("`runners.roles.painter` names no role", text)
        self.assertIn("the role skeptic can't run on the runner writer: it has no read-only tools", text)
        self.assertNotIn("the role builder", text)  # on the unknown default: reported once, as the runner
        self.assertTrue(all("\n" not in line for line in out))


class RunLimitsTest(unittest.TestCase):
    def test_the_defaults_are_task_02s(self):
        self.assertEqual(r.run_limits({}), r.RunLimits(600.0, 3.0, 3600.0))
        limits = r.limits_for("builder", None)
        self.assertEqual((limits.idle, limits.ceiling), (600.0, 3600.0))

    def test_the_settings_in_minutes_and_a_factor(self):
        s = {"run": {"idle": 5, "ceilingFactor": 2.5, "ceilingFallback": 30}}
        self.assertEqual(r.run_limits(s), r.RunLimits(300.0, 2.5, 1800.0))
        self.assertEqual(r.limits_for("builder", s, nudges=1).ceiling, 1800.0)  # no history: the fallback
        steps = [{"kind": review.STEP_KIND, "role": "builder", "seconds": 100.0} for _ in range(r.MIN_HISTORY)]
        limits = r.limits_for("builder", s, steps, nudges=1)
        self.assertEqual((limits.idle, limits.ceiling, limits.nudges), (300.0, 250.0, 1))

    def test_malformed_values_are_the_defaults(self):
        for bad in (0, -1, "5", True, None, float("inf"), float("nan")):
            self.assertEqual(r.run_limits({"run": {"idle": bad, "ceilingFactor": bad, "ceilingFallback": bad}}),
                             r.RunLimits(), bad)
        self.assertEqual(r.run_limits({"run": "fast"}), r.RunLimits())


if __name__ == "__main__":
    unittest.main()
