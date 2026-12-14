"""The gate cache (docs/proposals/gate-speed.md §3.2, §5): a passing gate is remembered in the local
.claude/review/gate.jsonl against the code it ran on (the working tree with the records under docs/,
.agents/, .claude/review/ and .claude/build/ left out) and the command, so `tasks built` and `build
commit` don't run it again on the same code; only passes are kept, `--no-cache` runs it anyway, and a
missing or corrupt cache means a run. Real git repositories in temporary folders, through the
`discipline` command."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

PLUGIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from discipline import gate, review, tasks  # noqa: E402
from test_tasks import TaskRepo  # noqa: E402

REUSED = "the gate passed on this code at "
CACHE = ".claude/review/gate.jsonl"


class GateCacheTest(unittest.TestCase):
    def setUp(self):
        self.repo = TaskRepo()
        r = self.repo
        r.ok("tasks", "new", "Numbers", "--proposal", "invoicing", "--owns", "src/billing/", "tests/billing/")
        r.commit("a task")

    def tearDown(self):
        self.repo.close()

    def gates(self) -> list[dict]:
        """The gate runs logged: a gate the cache skipped isn't one."""
        path = self.repo.root / ".claude/review/runs.jsonl"
        rows = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
        return [g for g in rows if g.get("kind") == "gate"]

    def cache_rows(self) -> list[dict]:
        path = self.repo.root / CACHE
        return [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.exists() else []

    def set_gate(self, command: str) -> None:
        r = self.repo
        project = json.loads((r.root / ".claude/review/project.json").read_text())
        project["gate"] = command
        r.write(".claude/review/project.json", json.dumps(project))

    def build(self, *args: str) -> str:
        """Start the task, write its code and test, and verify it (`tasks built`)."""
        r = self.repo
        r.ok("build", "prepare", "invoicing/01")
        r.write("src/billing/numbers.py", "seq = 1\n")
        r.write("tests/billing/test_numbers.py", "def test(): pass\n")
        r.ok("build", "integrate", "invoicing/01")
        return r.ok("tasks", "built", "invoicing/01", *args)

    def test_a_pass_is_reused_on_the_same_code(self):
        r = self.repo
        out = self.build()
        self.assertNotIn(REUSED, out)
        self.assertEqual(len(self.gates()), 1)
        rows = self.cache_rows()
        self.assertEqual([(row["command"], len(row["tree"])) for row in rows], [("true", 64)])
        self.assertTrue(rows[0]["at"].endswith("Z"))
        out = r.ok("build", "commit", "invoicing/01")
        self.assertIn(REUSED + rows[0]["at"], out)
        self.assertIn("committed", out)
        self.assertEqual(len(self.gates()), 1, "the commit reused the verification's pass")
        self.assertIn("src/billing/numbers.py", r.git("show", "--name-only", "--format=", "HEAD"))

    def test_not_reused_after_a_code_change(self):
        r = self.repo
        self.build()
        r.write("src/billing/numbers.py", "seq = 2\n")  # the review's fixer changed code
        out = r.ok("build", "commit", "invoicing/01")
        self.assertNotIn(REUSED, out)
        self.assertEqual([g["step"] for g in self.gates()], ["verify", "commit"])
        self.assertEqual(len({row["tree"] for row in self.cache_rows()}), 2)

    def test_a_new_untracked_code_file_is_a_code_change(self):
        r = self.repo
        self.build()
        r.write("src/billing/extra.py", "x = 1\n")
        self.assertNotIn(REUSED, r.ok("build", "commit", "invoicing/01"))
        self.assertEqual(len(self.gates()), 2)

    def test_reused_after_a_change_to_the_records_only(self):
        r = self.repo
        self.build()
        r.review_all()  # the review loop's ledger and trees under .claude/review/
        r.write("docs/assumptions/invoicing.md", "# Assumptions\n")
        r.write(".agents/work/main.md", "continuation point\n")
        r.write(".claude/build/scratch.json", "{}\n")
        out = r.ok("build", "commit", "invoicing/01", "--reviewed")
        self.assertIn(REUSED, out)
        self.assertEqual(len(self.gates()), 1)

    def test_not_reused_for_another_command(self):
        r = self.repo
        self.build()
        self.set_gate("true && true")
        out = r.ok("build", "commit", "invoicing/01")
        self.assertNotIn(REUSED, out)
        self.assertEqual(len(self.gates()), 2)
        self.assertEqual(sorted(row["command"] for row in self.cache_rows()), ["true", "true && true"])

    def test_no_cache_runs_the_gate(self):
        r = self.repo
        self.build()
        out = r.ok("build", "commit", "invoicing/01", "--no-cache")
        self.assertNotIn(REUSED, out)
        self.assertEqual([g["step"] for g in self.gates()], ["verify", "commit"])

    def test_no_cache_on_tasks_built_runs_the_gate(self):
        r = self.repo
        r.write("src/billing/numbers.py", "seq = 1\n")
        r.write("tests/billing/test_numbers.py", "def test(): pass\n")
        r.ok("build", "prepare", "invoicing/01")
        r.ok("build", "integrate", "invoicing/01")
        r.write(CACHE, json.dumps({"tree": tasks_code_tree(r), "command": "true", "at": "2026-12-01T00:00:00Z"}) + "\n")
        out = json.loads(r.ok("tasks", "built", "invoicing/01", "--json", "--no-cache"))
        self.assertEqual(out["gateReused"], "")
        self.assertEqual(len(self.gates()), 1)

    def test_tasks_built_reuses_a_pass_and_says_so(self):
        r = self.repo
        r.write("src/billing/numbers.py", "seq = 1\n")
        r.write("tests/billing/test_numbers.py", "def test(): pass\n")
        r.ok("build", "prepare", "invoicing/01")
        r.ok("build", "integrate", "invoicing/01")
        r.write(CACHE, json.dumps({"tree": tasks_code_tree(r), "command": "true", "at": "2026-12-01T00:00:00Z"}) + "\n")
        out = json.loads(r.ok("tasks", "built", "invoicing/01", "--json"))
        self.assertEqual(out["gateReused"], "2026-12-01T00:00:00Z")
        self.assertEqual(out["status"], "built")
        self.assertEqual(self.gates(), [])

    def test_a_missing_cache_means_a_run(self):
        r = self.repo
        self.build()
        (r.root / CACHE).unlink()
        self.assertNotIn(REUSED, r.ok("build", "commit", "invoicing/01"))
        self.assertEqual(len(self.gates()), 2)

    def test_a_corrupt_cache_means_a_run_and_works_again_after_it(self):
        r = self.repo
        self.build()
        r.write(CACHE, '{"tree": "trunc')  # a write cut short, without its newline
        self.assertNotIn(REUSED, r.ok("build", "commit", "invoicing/01"))
        self.assertEqual(len(self.gates()), 2)
        rows = (r.root / CACHE).read_text().splitlines()
        self.assertEqual(rows[0], '{"tree": "trunc')
        self.assertEqual(json.loads(rows[1])["command"], "true", "the new pass got a line of its own")
        self.assertEqual(json.loads(rows[1])["tree"], tasks_code_tree(r), "and is found again on this code")

    def test_only_passes_are_cached(self):
        r = self.repo
        self.set_gate("exit 1")
        r.commit("a failing gate")
        r.ok("build", "prepare", "invoicing/01")
        r.write("src/billing/numbers.py", "seq = 1\n")
        r.write("tests/billing/test_numbers.py", "def test(): pass\n")
        r.ok("build", "integrate", "invoicing/01")
        for _ in range(2):
            out = r.run("tasks", "built", "invoicing/01")
            self.assertEqual(out.returncode, 2)
            self.assertIn("the gate (`exit 1`) fails", out.stderr)
        self.assertEqual([g["passed"] for g in self.gates()], [False, False])
        self.assertEqual(self.cache_rows(), [])

    def test_the_cache_is_ignored_and_never_a_tasks_change_or_committed(self):
        r = self.repo
        self.assertEqual(r.try_git("check-ignore", "-q", CACHE).returncode, 0, "discipline init ignores it")
        # A repository set up before the cache existed doesn't ignore it yet.
        r.write(".gitignore", (r.root / ".gitignore").read_text().replace(CACHE + "\n", ""))
        r.commit("an older setup")
        r.ok("build", "prepare", "invoicing/01")
        r.write(CACHE, json.dumps({"tree": "0" * 64, "command": "true", "at": "2026-12-01T00:00:00Z"}) + "\n")
        r.write("src/billing/numbers.py", "seq = 1\n")
        r.write("tests/billing/test_numbers.py", "def test(): pass\n")
        r.ok("build", "integrate", "invoicing/01")
        r.ok("tasks", "built", "invoicing/01", "--strict")  # the cache changed since the task started
        out = r.ok("build", "commit", "invoicing/01")
        self.assertNotIn(CACHE, out)  # not named as left out either: it is nobody's work
        self.assertNotIn(CACHE, r.git("show", "--name-only", "--format=", "HEAD"))
        self.assertIn(CACHE, r.git("status", "--porcelain", "--untracked-files=all"))

    def test_a_cache_git_tracks_is_neither_trusted_nor_committed(self):
        # records#1: committed before .gitignore listed it, its rows come from other clones (the code
        # tree is the same on every clone), so they must not skip this machine's gate.
        r = self.repo
        r.write(".gitignore", (r.root / ".gitignore").read_text().replace(CACHE + "\n", ""))
        r.write(CACHE, json.dumps({"tree": "0" * 64, "command": "true", "at": "2026-11-01T00:00:00Z"}) + "\n")
        r.commit("an older setup, cache committed")
        committed = (r.root / CACHE).read_text()
        r.ok("build", "prepare", "invoicing/01")
        r.write("src/billing/numbers.py", "seq = 1\n")
        r.write("tests/billing/test_numbers.py", "def test(): pass\n")
        r.ok("build", "integrate", "invoicing/01")
        with (r.root / CACHE).open("a") as fh:  # a teammate's pass on this very code, pulled in
            fh.write(json.dumps({"tree": tasks_code_tree(r), "command": "true", "at": "2026-12-01T00:00:00Z"}) + "\n")
        out = json.loads(r.ok("tasks", "built", "invoicing/01", "--json", "--strict"))
        self.assertEqual(out["gateReused"], "")
        self.assertEqual(len(self.gates()), 1)
        self.assertNotIn(REUSED, r.ok("build", "commit", "invoicing/01"))
        self.assertEqual(len(self.gates()), 2)
        self.assertNotIn(CACHE, r.git("show", "--name-only", "--format=", "HEAD"))
        self.assertEqual(r.git("show", f"HEAD:{CACHE}"), committed, "the commit carries none of its rows")

    def test_the_cache_file_name_is_the_cache_and_the_ignored_line(self):
        from discipline import init
        self.assertEqual(gate.GATE_CACHE_FILE, CACHE)
        self.assertEqual(review.ROOT / gate.GATE_CACHE_FILE, review.GATE_CACHE)
        self.assertIn(gate.GATE_CACHE_FILE, init.GITIGNORE)

    def test_code_records_are_the_records_and_the_build_folder(self):
        self.assertEqual(gate.CODE_RECORDS, tasks.RECORDS + (".claude/build/",))


def tasks_code_tree(repo: TaskRepo) -> str:
    """The code tree of the repository's working tree as the CLI computes it, in this process."""
    with mock.patch.object(review, "ROOT", repo.root), mock.patch.object(review, "INDEX", repo.root / ".claude/review/snapshot.index"):
        return gate.code_tree(review.snapshot_tree())


class CodeTreeTest(unittest.TestCase):
    """`gate.code_tree` over real trees: what counts as a change to the code."""

    def setUp(self):
        self.repo = TaskRepo()
        self.patches = [mock.patch.object(review, "ROOT", self.repo.root)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.repo.close()

    def tree(self) -> str:
        self.repo.git("add", "-A")
        self.repo.git("commit", "-q", "--allow-empty", "-m", "x")  # .claude/build/ is ignored: nothing to commit
        return gate.code_tree(self.repo.git("rev-parse", "HEAD^{tree}").strip())

    def test_records_dont_count_and_code_does(self):
        r = self.repo
        r.write("README.md", "readme\n")
        before = self.tree()
        self.assertEqual(len(before), 64)
        for rel in ("docs/x.md", ".agents/y.md", ".claude/review/ledger.jsonl", ".claude/build/z.json"):
            r.write(rel, "changed\n")
            self.assertEqual(self.tree(), before, rel)
        r.write("README.md", "readme, changed\n")  # Markdown outside the records is code to the gate
        after = self.tree()
        self.assertNotEqual(after, before)
        r.git("mv", "src/a.py", "src/c.py")
        self.assertNotEqual(self.tree(), after, "a rename changes the code")
        renamed = self.tree()
        (r.root / "src/c.py").chmod(0o755)
        self.assertNotEqual(self.tree(), renamed, "a mode change changes the code")

    def test_a_path_that_only_starts_like_a_record_is_code(self):
        r = self.repo
        before = self.tree()
        r.write("docsite/index.html", "x\n")
        self.assertNotEqual(self.tree(), before)

    def test_unknown_or_no_tree_gives_nothing(self):
        self.assertEqual(gate.code_tree(""), "")
        self.assertEqual(gate.code_tree("0" * 40), "")


class CacheFileTest(unittest.TestCase):
    """Reading and writing gate.jsonl, over the tricky contents."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.path = self.dir / "review" / "gate.jsonl"
        self.patch = mock.patch.object(review, "GATE_CACHE", self.path)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_round_trip_and_the_latest_pass(self):
        self.assertEqual(gate.gate_passed_at("make check", "a" * 64), "")  # no file yet
        gate.record_pass("make check", "a" * 64)
        at = gate.gate_passed_at("make check", "a" * 64)
        self.assertRegex(at, r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertEqual(gate.gate_passed_at("make test", "a" * 64), "")
        self.assertEqual(gate.gate_passed_at("make check", "b" * 64), "")
        with self.path.open("a") as fh:
            fh.write(json.dumps({"tree": "a" * 64, "command": "make check", "at": "2999-01-01T00:00:00Z"}) + "\n")
        self.assertEqual(gate.gate_passed_at("make check", "a" * 64), "2999-01-01T00:00:00Z")

    def test_lines_that_arent_rows_are_skipped(self):
        self.path.parent.mkdir(parents=True)
        good = json.dumps({"tree": "t", "command": "c", "at": "2026-12-01T00:00:00Z"})
        self.path.write_text("\n".join(["not json", "[1, 2]", '"text"', "null", '{"tree": "t"}', "", good]) + "\n")
        self.assertEqual(gate.gate_passed_at("c", "t"), "2026-12-01T00:00:00Z")

    def test_unreadable_bytes_mean_no_pass(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_bytes(b"\xff\xfe\x00 not utf-8")
        self.assertEqual(gate.gate_passed_at("c", "t"), "")

    def test_nothing_is_recorded_or_found_without_a_command_or_code(self):
        gate.record_pass("", "t")
        gate.record_pass("c", "")
        self.assertFalse(self.path.exists())
        self.assertEqual(gate.gate_passed_at("", "t"), "")
        self.assertEqual(gate.gate_passed_at("c", ""), "")

    def test_a_cache_that_cant_be_written_loses_only_time(self):
        self.path.parent.mkdir(parents=True)
        self.path.mkdir()  # a directory where the file should be
        gate.record_pass("c", "t")  # no error
        self.assertEqual(gate.gate_passed_at("c", "t"), "")

    def test_passes_are_keyed_by_scope_and_older_rows_are_the_full_gates(self):
        """gate-speed §3.3: the cache applies to both scopes, keyed by scope."""
        gate.record_pass("c", "t", "affected")
        self.assertEqual(json.loads(self.path.read_text())["scope"], "affected")
        self.assertNotEqual(gate.gate_passed_at("c", "t", "affected"), "")
        self.assertEqual(gate.gate_passed_at("c", "t"), "", "an affected pass is not the full gate's")
        with self.path.open("a") as fh:  # a row from before scopes were recorded
            fh.write(json.dumps({"tree": "u", "command": "c", "at": "2026-12-01T00:00:00Z"}) + "\n")
        self.assertEqual(gate.gate_passed_at("c", "u"), "2026-12-01T00:00:00Z")
        self.assertEqual(gate.gate_passed_at("c", "u", "affected"), "")

    def test_no_command_matches_a_pass_of_any_command_in_the_scope(self):
        """`discipline build stamp` asks whether any affected run passed on the code: the affected
        command varies with the files (review finding records#1). A row without a scope is the full
        gate's here too, and the code must still match."""
        gate.record_pass("true a.py", "t", "affected")
        gate.record_pass("true b.py", "t", "affected")
        with self.path.open("a") as fh:
            fh.write(json.dumps({"tree": "v", "command": "make", "at": "2026-12-01T00:00:00Z"}) + "\n")
        self.assertNotEqual(gate.gate_passed_at(None, "t", "affected"), "")
        self.assertEqual(gate.gate_passed_at(None, "t"), "")
        self.assertEqual(gate.gate_passed_at(None, "v"), "2026-12-01T00:00:00Z")
        self.assertEqual(gate.gate_passed_at(None, "v", "affected"), "")
        self.assertEqual(gate.gate_passed_at(None, "u", "affected"), "")
        self.assertEqual(gate.gate_passed_at(None, "", "affected"), "")


class AffectedGateCacheTest(unittest.TestCase):
    """The affected gate through the cache: reused on the same code and the same files, not after a code
    change, not for the full gate, and run with --no-cache. Real git repositories in temporary folders."""

    def setUp(self):
        self.repo = TaskRepo()
        r = self.repo
        project = json.loads((r.root / ".claude/review/project.json").read_text())
        project["affectedGate"] = "true {files}"
        r.write(".claude/review/project.json", json.dumps(project))
        r.commit("an affected gate")

    def tearDown(self):
        self.repo.close()

    def gate(self, *args: str) -> dict:
        return json.loads(self.repo.ok("gate", *args, "--json"))

    def gates(self) -> list[dict]:
        path = self.repo.root / ".claude/review/runs.jsonl"
        rows = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
        return [g for g in rows if g.get("kind") == "gate"]

    def test_reused_on_the_same_code_by_scope(self):
        r = self.repo
        r.write("src/billing/numbers.py", "seq = 1\n")
        first = self.gate("--affected")
        self.assertEqual((first["scope"], first["reused"]), ("affected", ""))
        again = self.gate("--affected")
        self.assertNotEqual(again["reused"], "")
        self.assertIn("the affected gate passed on this code at", again["tail"])
        r.write("docs/SPEC.md", "a record changed\n")
        self.assertNotEqual(self.gate("--affected")["reused"], "", "a records-only change is no code change")
        self.assertEqual(self.gate()["reused"], "", "the full gate is keyed apart")
        self.assertEqual(self.gate("--affected", "--no-cache")["reused"], "")
        r.write("src/billing/numbers.py", "seq = 2\n")
        self.assertEqual(self.gate("--affected")["reused"], "")
        self.assertEqual([g["scope"] for g in self.gates()], ["affected", "full", "affected", "affected"])
        rows = [json.loads(line) for line in (r.root / CACHE).read_text().splitlines()]
        self.assertEqual({row["scope"] for row in rows}, {"full", "affected"})
        self.assertIn("true src/billing/numbers.py", {row["command"] for row in rows})

    def test_the_same_code_with_other_files_is_another_run(self):
        r = self.repo
        r.write("src/one.py", "a = 1\n")
        r.commit("one")
        r.write("src/two.py", "b = 1\n")
        self.assertEqual(self.gate("--affected")["files"], ["src/two.py"])
        wider = self.gate("--affected", "--since", "HEAD~1")
        self.assertEqual((wider["files"], wider["reused"]), (["src/one.py", "src/two.py"], ""))
        self.assertNotEqual(self.gate("--affected", "--since", "HEAD~1")["reused"], "")
        for stdin in (False, True):  # without {files} the list given on standard input is part of the key
            if stdin:
                project = json.loads((r.root / ".claude/review/project.json").read_text())
                project["affectedGate"] = "cat >/dev/null"
                r.write(".claude/review/project.json", json.dumps(project))
            self.assertEqual(self.gate("--affected", "--since", "HEAD~1")["reused"] != "", not stdin)
            self.assertEqual(self.gate("--affected", "--since", "HEAD")["reused"] != "", not stdin)
            self.assertNotEqual(self.gate("--affected", "--since", "HEAD")["reused"], "")
        self.assertEqual(len(self.gates()), 4)


if __name__ == "__main__":
    unittest.main()
