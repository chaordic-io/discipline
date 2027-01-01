"""bench/bench.py harvest (docs/proposals/runner-benchmark.md §3.3, task runner-benchmark/02): review cases
and known non-issues from a review history, against real git repositories in temporary folders whose
histories are seeded through the plugin's own `discipline review record` (which pins the trees findings
were raised on), never this repository (E5)."""

from __future__ import annotations

import json
import os
import random
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

BENCH = Path(__file__).resolve().parent.parent
REPO = BENCH.parent
DISCIPLINE = str(REPO / "plugins/discipline/bin/discipline")
sys.path.insert(0, str(BENCH))
import bench  # noqa: E402  (bench/bench.py, a script beside the tests' folder)

# Whoever runs the tests must not leak into the temporary repositories: git's own variables (a hook
# running the gate exports GIT_DIR) and an identity set in the environment.
LEAKS = ("CLAUDE_PROJECT_DIR", "GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL",
         "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")
UNITS = """lenses: [behaviour, tests, security]
roots: [src/, lib/]
units:
  - id: core
    include: ['src/**']
    lenses: [behaviour, tests, security]
  - id: lib
    include: ['lib/**']
    lenses: [behaviour, tests]
"""


def env() -> dict:
    return {k: v for k, v in os.environ.items() if k not in LEAKS}


class Repo:
    """A repository with two units, `core` (src/**) and `lib` (lib/**), and a review history seeded by
    `discipline review record`."""

    def __init__(self) -> None:
        self.root = Path(tempfile.mkdtemp())
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "t@example.invalid")
        self.git("config", "user.name", "t")
        self.git("config", "commit.gpgsign", "false")
        self.write(".claude/review/units.yaml", UNITS)
        self.write("src/a.py", "a = 1\n")
        self.write("lib/b.py", "b = 1\n")
        self.commit("set up")

    def git(self, *args: str) -> str:
        return subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True, text=True, env=env()).stdout.strip()

    def write(self, rel: str, text: str) -> None:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def commit(self, msg: str) -> str:
        """Commits everything; the commit's tree."""
        self.git("add", "-A")
        self.git("commit", "-q", "-m", msg)
        return self.git("rev-parse", "HEAD^{tree}")

    def record(self, *rows: dict) -> None:
        out = self.root.parent / f"{self.root.name}-outcomes.json"
        out.write_text(json.dumps(list(rows)))
        try:
            r = subprocess.run([DISCIPLINE, "review", "record", str(out)], cwd=self.root, capture_output=True, text=True, env=env())
        finally:
            out.unlink()
        assert r.returncode == 0, r.stderr

    def harvest(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(BENCH / "bench.py"), "harvest", "--root", str(self.root), *args],
                              capture_output=True, text=True, env=env())

    def cleanup(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)


def finding(tree: str | None, title: str, status: str = "fixed", unit: str = "core", lens: str = "tests",
            file: str = "src/a.py", line: int | None = 1, **more) -> dict:
    row = {"unit": unit, "lens": lens, "file": file, "line": line, "title": title, "status": status,
           "type": "defect", "kind": "missing-test", "severity": "medium", **more}
    if tree is not None:
        row["run"] = tree
    return row


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text().splitlines() if l.strip()]


class HarvestTest(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = Repo()
        self.addCleanup(self.repo.cleanup)
        self.out = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.out, True)
        self.tree = self.repo.git("rev-parse", "HEAD^{tree}")

    def run_harvest(self, *args: str) -> dict:
        r = self.repo.harvest("--out", str(self.out), "--json", *args)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_a_fixed_finding_becomes_a_case_at_the_tree_before_the_fix(self) -> None:
        before = self.tree
        self.repo.record(finding(before, "a is untested", line=1, severity="high"))
        self.repo.write("src/a.py", "a = 1\nassert a == 1\n")
        self.repo.commit("the fix")
        summary = self.run_harvest()
        [case] = read_jsonl(self.out / "cases.jsonl")
        self.assertEqual(case["tree"], before)
        self.assertEqual(case["ref"], "refs/review/trees/" + before)
        self.assertEqual({k: case[k] for k in ("unit", "lens", "file", "line", "kind", "severity", "title")},
                         {"unit": "core", "lens": "tests", "file": "src/a.py", "line": 1, "kind": "missing-test",
                          "severity": "high", "title": "a is untested"})
        self.assertRegex(case["id"], r"^[0-9a-f]{12}$")
        # The pinned ref really holds the tree: a driver can check the code out from it.
        self.assertEqual(self.repo.git("rev-parse", case["ref"] + "^{tree}"), before)
        self.assertEqual(summary["cases"], 1)
        self.assertEqual(summary["nonIssues"], 0)
        self.assertEqual(read_jsonl(self.out / "non-issues.jsonl"), [])

    def test_the_tree_is_the_one_the_finding_was_raised_on_not_the_later_row(self) -> None:
        """A finding recorded open on one tree and fixed in a later run keeps the tree it was raised on."""
        raised = self.tree
        self.repo.record(finding(raised, "carried", status="open", line=1))
        self.repo.write("src/a.py", "a = 2\n")
        later = self.repo.commit("later")
        self.repo.record(finding(later, "carried", status="fixed", line=1))
        self.run_harvest()
        [case] = read_jsonl(self.out / "cases.jsonl")
        self.assertEqual(case["tree"], raised)

    def test_a_refuted_finding_is_a_known_non_issue_and_a_fixers_rejection_is_neither(self) -> None:
        self.repo.record(finding(self.tree, "not real", status="rejected", lens="behaviour", reason="the verifier refuted it"),
                         finding(self.tree, "declined", status="rejected", reason="fixer: not worth it"),
                         finding(self.tree, "which way?", status="assumed", type="question"),
                         finding(self.tree, "still open", status="open"))
        summary = self.run_harvest()
        [issue] = read_jsonl(self.out / "non-issues.jsonl")
        self.assertEqual((issue["title"], issue["lens"], issue["tree"]), ("not real", "behaviour", self.tree))
        self.assertEqual(read_jsonl(self.out / "cases.jsonl"), [])
        self.assertEqual(summary["other"], {"open": 1, "questions": 1, "rejected": 1})

    def test_unreachable_trees_are_skipped_and_counted(self) -> None:
        self.repo.write("src/a.py", "a = 3\n")
        unpinned = self.repo.commit("another")
        self.repo.record(finding(unpinned, "its pin was dropped"),
                         finding("0" * 40, "its tree is gone"),
                         finding(None, "no tree recorded"),
                         finding(self.tree, "no line", line=None),
                         finding(self.tree, "kept"))
        self.repo.git("update-ref", "-d", "refs/review/trees/" + unpinned)
        summary = self.run_harvest()
        self.assertEqual([c["title"] for c in read_jsonl(self.out / "cases.jsonl")], ["kept"])
        self.assertEqual(summary["skipped"]["cases"],
                         {"noTree": 1, "unreachable": 2, "noLine": 1, "missingUnit": 0, "missingLens": 0})

    def test_findings_of_a_unit_that_no_longer_exists_are_skipped_and_counted(self) -> None:
        self.repo.record(finding(self.tree, "in lib", unit="lib", file="lib/b.py"),
                         finding(self.tree, "lib non-issue", unit="lib", file="lib/b.py", status="rejected", reason="refuted"),
                         finding(self.tree, "security in core", lens="security"),
                         finding(self.tree, "tests in core"))
        # Later, the lib unit is removed and core no longer has the security lens.
        self.repo.write(".claude/review/units.yaml", "lenses: [behaviour, tests]\nroots: [src/]\nunits:\n"
                        "  - id: core\n    include: ['src/**']\n    lenses: [behaviour, tests]\n")
        summary = self.run_harvest()
        self.assertEqual([c["title"] for c in read_jsonl(self.out / "cases.jsonl")], ["tests in core"])
        self.assertEqual(summary["skipped"]["cases"]["missingUnit"], 1)
        self.assertEqual(summary["skipped"]["cases"]["missingLens"], 1)
        self.assertEqual(summary["skipped"]["nonIssues"]["missingUnit"], 1)
        self.assertEqual(read_jsonl(self.out / "non-issues.jsonl"), [])

    def test_a_case_has_the_same_id_in_every_harvest(self) -> None:
        self.repo.record(finding(self.tree, "stable"))
        self.run_harvest()
        first = read_jsonl(self.out / "cases.jsonl")
        self.run_harvest()
        self.assertEqual(read_jsonl(self.out / "cases.jsonl"), first)

    def test_the_sample_is_stratified_by_lens_and_fixed_by_its_seed(self) -> None:
        lenses = {"tests": 12, "behaviour": 6, "security": 2}
        self.repo.record(*(finding(self.tree, f"{lens} {i}", lens=lens, line=i + 1)
                           for lens, k in lenses.items() for i in range(k)))
        summary = self.run_harvest("--sample", "10", "--seed", "7")
        drawn = read_jsonl(self.out / "sample.jsonl")
        self.assertEqual(summary["sample"], {"asked": 10, "seed": 7, "drawn": 10,
                                             "strata": {"behaviour": 3, "security": 1, "tests": 6}})
        self.assertEqual({l: sum(1 for c in drawn if c["lens"] == l) for l in lenses}, {"tests": 6, "behaviour": 3, "security": 1})
        cases = {c["id"] for c in read_jsonl(self.out / "cases.jsonl")}
        self.assertLessEqual({c["id"] for c in drawn}, cases)
        self.assertEqual(len({c["id"] for c in drawn}), 10)
        self.run_harvest("--sample", "10", "--seed", "7")
        self.assertEqual(read_jsonl(self.out / "sample.jsonl"), drawn)
        others = set()
        for seed in range(8, 14):
            self.run_harvest("--sample", "10", "--seed", str(seed))
            others.add(tuple(c["id"] for c in read_jsonl(self.out / "sample.jsonl")))
        self.assertGreater(len(others - {tuple(c["id"] for c in drawn)}), 0)

    def test_a_harvest_without_a_sample_removes_an_earlier_sample(self) -> None:
        self.repo.record(finding(self.tree, "sampled"))
        self.run_harvest("--sample", "1", "--seed", "1")
        self.assertTrue((self.out / "sample.jsonl").exists())
        summary = self.run_harvest()
        self.assertNotIn("sample", summary)
        self.assertFalse((self.out / "sample.jsonl").exists())
        self.run_harvest()  # and none to remove is fine
        self.assertFalse((self.out / "sample.jsonl").exists())

    def test_an_exported_git_dir_does_not_point_the_harvest_at_another_repository(self) -> None:
        self.repo.record(finding(self.tree, "pinned here"))
        other = Repo()  # no review history, no pinned trees
        self.addCleanup(other.cleanup)
        r = subprocess.run([sys.executable, str(BENCH / "bench.py"), "harvest", "--root", str(self.repo.root),
                            "--out", str(self.out), "--json"], capture_output=True, text=True,
                           env={**env(), "GIT_DIR": str(other.root / ".git"), "GIT_WORK_TREE": str(other.root)})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual([c["title"] for c in read_jsonl(self.out / "cases.jsonl")], ["pinned here"])
        self.assertEqual(json.loads(r.stdout)["skipped"]["cases"]["unreachable"], 0)

    def test_sample_and_seed_go_together(self) -> None:
        for args in (("--sample", "5"), ("--seed", "1"), ("--sample", "0", "--seed", "1")):
            r = self.repo.harvest("--out", str(self.out), *args)
            self.assertEqual(r.returncode, 2, args)

    def test_a_folder_that_is_not_a_repository_is_refused(self) -> None:
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder, True)
        r = subprocess.run([sys.executable, str(BENCH / "bench.py"), "harvest", "--root", str(folder), "--out", str(self.out)],
                           capture_output=True, text=True, env=env(), cwd=folder)
        self.assertEqual(r.returncode, 2)
        self.assertIn("harvest:", r.stderr)


class AllocateTest(unittest.TestCase):
    """The split of a sample over the lenses: golden cases worked by hand, then properties over random sizes."""

    def test_golden(self) -> None:
        allocate = bench.allocate
        # 10 over 12/6/2: one each, 7 left over room 11/5/1 (17): 4.53, 2.06, 0.41 -> 4, 2, 0 and one more to tests.
        self.assertEqual(allocate({"tests": 12, "behaviour": 6, "security": 2}, 10), {"behaviour": 3, "security": 1, "tests": 6})
        self.assertEqual(allocate({"a": 3, "b": 3}, 100), {"a": 3, "b": 3})
        self.assertEqual(allocate({"a": 5, "b": 2, "c": 2}, 2), {"a": 1, "b": 1})  # ties by name
        self.assertEqual(allocate({"a": 5, "b": 0}, 3), {"a": 3})
        self.assertEqual(allocate({}, 5), {})
        self.assertEqual(allocate({"a": 1, "b": 1, "c": 1}, 3), {"a": 1, "b": 1, "c": 1})

    def test_properties(self) -> None:
        rng = random.Random(0)
        for _ in range(2000):
            sizes = {f"l{i}": rng.randint(0, 30) for i in range(rng.randint(0, 9))}
            n = rng.randint(0, 120)
            got = bench.allocate(sizes, n)
            nonempty = [s for s, k in sizes.items() if k]
            self.assertEqual(sum(got.values()), min(n, sum(sizes.values())), (sizes, n))
            self.assertTrue(all(0 < got[s] <= sizes[s] for s in got), (sizes, n, got))
            if n >= len(nonempty):
                self.assertEqual(set(got), set(nonempty), (sizes, n, got))
            self.assertEqual(bench.allocate(dict(reversed(list(sizes.items()))), n), got)

    def test_sample_is_deterministic_for_one_seed(self) -> None:
        cases = [{"id": f"{i:012x}", "lens": ("a", "b", "c")[i % 3]} for i in range(60)]
        one, strata = bench.sample(cases, 20, 3)
        self.assertEqual(bench.sample(list(reversed(cases)), 20, 3), (one, strata))
        self.assertEqual(strata, {"a": 7, "b": 7, "c": 6})
        self.assertEqual(len(one), 20)


class AffectedTest(unittest.TestCase):
    """.github/affected.py runs bench/'s tests when bench/ or a CLI module it imports changes."""

    def setUp(self) -> None:
        self.affected = runpy.run_path(str(REPO / ".github/affected.py"))
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        src = self.root / "plugins/discipline/src/discipline"
        src.mkdir(parents=True)
        (self.root / "plugins/discipline/tests").mkdir(parents=True)
        (self.root / "bench/tests").mkdir(parents=True)
        (src / "base.py").write_text("X = 1\n")
        (src / "signals.py").write_text("from . import base\n")
        (src / "alone.py").write_text("Y = 2\n")
        (self.root / "bench/bench.py").write_text("from discipline import signals  # noqa: E402\n")
        (self.root / "plugins/discipline/tests/test_plugin.py").write_text("README = 'README.md'\n")

    def test_bench_and_what_it_imports_run_its_tests(self) -> None:
        bench_affected = self.affected["bench_affected"]
        self.assertTrue(bench_affected(["bench/bench.py"], self.root))
        self.assertTrue(bench_affected(["bench/tests/test_harvest.py"], self.root))
        self.assertTrue(bench_affected(["plugins/discipline/src/discipline/base.py"], self.root))
        self.assertFalse(bench_affected(["plugins/discipline/src/discipline/alone.py"], self.root))
        self.assertFalse(bench_affected(["README.md"], self.root))

    def test_a_bench_file_does_not_run_the_plugins_claims(self) -> None:
        self.assertEqual(self.affected["select"](["bench/bench.py"], self.root), [])
        self.assertEqual(self.affected["select"](["bench/bench.py", "README.md"], self.root), ["tests.test_plugin"])


if __name__ == "__main__":
    unittest.main()
