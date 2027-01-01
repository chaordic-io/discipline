""".github/run_tests.py (docs/proposals/parallel-tests.md §3.1, task parallel-tests/01): this repository's
test modules in parallel processes. Run against a temporary folder of small test modules, never against
this repository's own suite, and with the durations file in that folder too."""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
SCRIPT = REPO / ".github" / "run_tests.py"
_spec = importlib.util.spec_from_file_location("run_tests", SCRIPT)
run_tests = importlib.util.module_from_spec(_spec)
sys.modules["run_tests"] = run_tests  # dataclasses look their module up while the class is made
_spec.loader.exec_module(run_tests)

# Each module appends its name to the file named by RUN_TESTS_LOG when it starts running, so a test can
# see which modules ran and in what order.
LOGGED = """
import os, unittest
class T(unittest.TestCase):
    def test_a(self):
        with open(os.environ["RUN_TESTS_LOG"], "a") as f:
            f.write("{name}\\n")
{more}
"""


class RunTestsCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.tests = self.tmp / "tests"
        self.tests.mkdir()
        self.log = self.tmp / "log"
        self.durations = self.tmp / "durations.json"

    def module(self, name: str, more: str = "", source: str | None = None, folder: Path | None = None) -> Path:
        path = (folder or self.tests) / f"{name}.py"
        body = textwrap.indent(textwrap.dedent(more), "    ") if more else ""
        path.write_text(source if source is not None else LOGGED.format(name=name, more=body))
        return path

    def run_script(self, *args: str) -> subprocess.CompletedProcess:
        env = {**os.environ, "RUN_TESTS_LOG": str(self.log)}
        return subprocess.run([sys.executable, str(SCRIPT), "--durations", str(self.durations), *args],
                              capture_output=True, text=True, env=env, cwd=self.tmp, timeout=120)

    def logged(self) -> list[str]:
        return self.log.read_text().split() if self.log.exists() else []


class Outcomes(RunTestsCase):
    def test_passing_modules_print_only_the_summary(self):
        self.module("test_one")
        self.module("test_two", more="""
            def test_b(self):
                pass""")
        done = self.run_script(str(self.tests), "-j", "2")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(done.stdout.strip().splitlines(), [done.stdout.strip()])
        self.assertRegex(done.stdout, r"^3 tests in 2 modules, 2 processes, \d+ s$")
        self.assertEqual(sorted(self.logged()), ["test_one", "test_two"])

    def test_a_failing_module_fails_the_run_and_its_output_is_printed_in_full(self):
        self.module("test_good")
        self.module("test_bad", more="""
            def test_b(self):
                print("stdout of the failing test")
                self.assertEqual(1, 2, "the failure message")""")
        done = self.run_script(str(self.tests))
        self.assertEqual(done.returncode, 1)
        self.assertIn("test_bad.py (exit 1", done.stdout)
        for shown in ("stdout of the failing test", "the failure message", "Traceback", "FAILED (failures=1)"):
            self.assertIn(shown, done.stdout)
        self.assertNotIn("test_good.py (exit", done.stdout)
        self.assertIn("1 failed: ", done.stdout.splitlines()[-1])

    def test_every_module_runs_after_a_failure(self):
        self.module("test_a_fails", more="""
            def test_b(self):
                self.fail("first")""")
        self.module("test_b_errors", more="""
            def test_b(self):
                raise RuntimeError("second")""")
        for name in ("test_c", "test_d", "test_e"):
            self.module(name)
        done = self.run_script(str(self.tests), "-j", "1")
        self.assertEqual(done.returncode, 1)
        self.assertEqual(sorted(self.logged()), ["test_a_fails", "test_b_errors", "test_c", "test_d", "test_e"])
        self.assertIn("first", done.stdout)
        self.assertIn("RuntimeError: second", done.stdout)
        self.assertIn("2 failed: ", done.stdout.splitlines()[-1])

    def test_an_import_error_fails_the_run(self):
        self.module("test_fine")
        self.module("test_broken", source="import no_such_module_anywhere\n")
        done = self.run_script(str(self.tests))
        self.assertEqual(done.returncode, 1)
        self.assertIn("test_broken.py (exit 1", done.stdout)
        self.assertIn("no_such_module_anywhere", done.stdout)
        self.assertEqual(self.logged(), ["test_fine"])

    def test_fewer_tests_than_loading_collects_fails_the_run(self):
        # A module that ends its process with status 0 in the middle of its tests: every module "passed",
        # but one test never ran, which only the count shows.
        self.module("test_fine")
        self.module("test_quits", more="""
            def test_b(self):
                os._exit(0)
            def test_c(self):
                pass""")
        done = self.run_script(str(self.tests))
        self.assertEqual(done.returncode, 1, done.stdout)
        self.assertIn("test_quits.py: ran 0 tests, loading it collects 3", done.stdout)
        self.assertIn("1 tests ran, loading the suites collects 4", done.stdout.splitlines()[-1])

    def test_a_module_without_tests_passes_as_under_discover(self):
        self.module("test_fine")
        self.module("test_helpers", source="VALUE = 1\n")
        done = self.run_script(str(self.tests))
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertRegex(done.stdout, r"^1 tests in 2 modules")

    def test_modules_run_from_their_folders_parent_as_under_discover(self):
        # cwd is the folder's parent and the folder is on sys.path, so a module imports its neighbours by
        # name, as `cd <parent> && python -m unittest discover -s <folder>` has them.
        self.module("helper", source="VALUE = 7\n")
        self.module("test_where", source=textwrap.dedent("""
            import os, unittest
            import helper
            class T(unittest.TestCase):
                def test_cwd(self):
                    self.assertEqual(os.path.basename(os.getcwd()), os.environ["EXPECTED_CWD"])
                    self.assertEqual(helper.VALUE, 7)
            """))
        env_cwd = self.tmp.name
        done = subprocess.run([sys.executable, str(SCRIPT), "--durations", str(self.durations), str(self.tests)],
                              capture_output=True, text=True, cwd=self.tests,
                              env={**os.environ, "EXPECTED_CWD": env_cwd}, timeout=120)
        self.assertEqual(done.returncode, 0, done.stdout)

    def test_two_folders_with_the_same_module_names(self):
        # plugins/discipline/tests and bench/tests both have a test_report.py: each runs and counts on its own.
        other = self.tmp / "bench" / "tests"
        other.mkdir(parents=True)
        self.module("test_report")
        self.module("test_report", folder=other, source=LOGGED.format(name="bench_report", more=""))
        done = self.run_script(str(self.tests), str(other))
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertEqual(sorted(self.logged()), ["bench_report", "test_report"])
        self.assertRegex(done.stdout, r"^2 tests in 2 modules")

    def test_a_missing_path_or_no_modules_is_a_usage_error(self):
        # Each case names its own reason, so each assertion fails only if its own check is gone.
        missing = self.run_script(str(self.tmp / "nowhere"))
        self.assertEqual(missing.returncode, 2)
        self.assertIn("no such test folder or file", missing.stderr)
        empty = self.run_script(str(self.tests))  # the folder has no test_*.py yet
        self.assertEqual(empty.returncode, 2)
        self.assertIn("no test modules", empty.stderr)
        self.module("test_one")  # with a module present, only the -j check can refuse -j 0
        zero = self.run_script(str(self.tests), "-j", "0")
        self.assertEqual(zero.returncode, 2)
        self.assertIn("-j must be at least 1", zero.stderr)
        self.assertNotIn("Traceback", zero.stderr)

    def test_a_module_that_kills_the_counting_process_fails_the_run(self):
        # os._exit at import ends the loader that counts the folder; the module's own run exits 0 and
        # runs nothing, so only the counting failure can fail the run.
        self.module("test_one")
        self.module("test_exit", source="import os\nos._exit(0)\n")
        done = self.run_script(str(self.tests), "-j", "2")
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn(f"FAIL counting the tests in {self.tests} failed", done.stdout)
        last = done.stdout.splitlines()[-1]
        self.assertTrue(last.endswith("the tests could not be counted"), last)
        self.assertNotIn("tests ran, loading the suites collects", last)


class Order(RunTestsCase):
    def test_the_slowest_first_from_recorded_durations_and_unknown_modules_before_them(self):
        for name in ("test_fast", "test_slow", "test_middle", "test_new"):
            self.module(name)
        self.durations.write_text(json.dumps({str(self.tests / "test_fast.py"): 1.0,
                                              str(self.tests / "test_slow.py"): 30.0,
                                              str(self.tests / "test_middle.py"): 5.0}))
        done = self.run_script(str(self.tests), "-j", "1")
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertEqual(self.logged(), ["test_new", "test_slow", "test_middle", "test_fast"])

    def test_the_durations_are_rewritten_after_each_run(self):
        self.module("test_quick")
        self.module("test_sleepy", more="""
            def test_b(self):
                import time
                time.sleep(0.6)""")
        gone = str(self.tmp / "tests" / "test_deleted.py")
        self.durations.write_text(json.dumps({gone: 99.0}))
        self.run_script(str(self.tests), "-j", "1")
        recorded = json.loads(self.durations.read_text())
        self.assertEqual(set(recorded), {str(self.tests / "test_quick.py"), str(self.tests / "test_sleepy.py")})
        self.assertGreater(recorded[str(self.tests / "test_sleepy.py")], recorded[str(self.tests / "test_quick.py")])
        # the next run starts with the slower one
        self.log.unlink()
        self.run_script(str(self.tests), "-j", "1")
        self.assertEqual(self.logged(), ["test_sleepy", "test_quick"])

    def test_a_partial_run_keeps_the_other_modules_durations(self):
        kept = self.module("test_kept")
        ran = self.module("test_ran")
        self.durations.write_text(json.dumps({str(kept): 12.5}))
        self.run_script(str(ran))
        self.assertEqual(set(json.loads(self.durations.read_text())), {str(kept), str(ran)})
        self.assertEqual(json.loads(self.durations.read_text())[str(kept)], 12.5)

    def test_an_unreadable_durations_file_is_ignored(self):
        self.module("test_one")
        for broken in ("not json", "[1, 2]", '{"x": "slow", "y": true}'):
            self.durations.write_text(broken)
            self.assertEqual(self.run_script(str(self.tests)).returncode, 0, broken)

    def test_order_unit(self):
        modules = [run_tests.Module(Path(p)) for p in ("/t/test_b.py", "/t/test_a.py", "/t/test_c.py", "/t/test_d.py")]
        durations = {"/t/test_b.py": 2.0, "/t/test_c.py": 9.0, "/t/test_d.py": 2.0}
        ordered = [m.name for m in run_tests.order(modules, durations)]
        self.assertEqual(ordered, ["test_a", "test_c", "test_b", "test_d"])
        self.assertEqual(run_tests.load_durations(self.tmp / "missing.json"), {})


class Serial(RunTestsCase):
    def test_one_process_gives_the_serial_result(self):
        self.module("test_pass")
        self.module("test_fail", more="""
            def test_b(self):
                self.fail("no")""")
        self.module("test_skip", more="""
            @unittest.skip("later")
            def test_b(self):
                pass""")
        serial = self.run_script(str(self.tests), "-j", "1")
        parallel = self.run_script(str(self.tests), "-j", "3")
        discover = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], cwd=self.tmp,
                                  capture_output=True, text=True, env={**os.environ,
                                                                       "RUN_TESTS_LOG": str(self.log)}, timeout=120)
        self.assertEqual((serial.returncode, parallel.returncode), (1, 1))
        self.assertNotEqual(discover.returncode, 0)
        last = [r.stdout.splitlines()[-1] for r in (serial, parallel)]
        self.assertEqual([line.split(",")[0] for line in last], ["5 tests in 3 modules"] * 2)
        failed = "1 failed: " + str(self.tests / "test_fail.py")
        self.assertEqual([line.split("; ", 1)[1] for line in last], [failed] * 2)
        for r in (serial, parallel):
            self.assertEqual(r.stdout.count("FAIL "), 1)
            self.assertIn(f"FAIL {self.tests / 'test_fail.py'} (exit 1", r.stdout)
        self.assertIn("Ran 5 tests", discover.stderr)
        self.assertIn("1 processes", last[0])


if __name__ == "__main__":
    unittest.main()
