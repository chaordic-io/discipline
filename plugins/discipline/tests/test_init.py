"""`discipline init` and what the DAG runner needs (docs/proposals/dag-runner.md §3.6, §3.7; docs/SPEC.md
§6.9 "Pipeline files"): the pipeline files written into `.discipline/pipelines/` from the project's
settings and never overwritten, and `.discipline/runs/` and `.discipline/worktrees/` ignored under a
heading of their own, a person's `.gitignore` kept line for line. In temporary git repositories."""
from __future__ import annotations

import contextlib
import io
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from discipline import init, pipelines, yamlconf  # noqa: E402
from test_team import clean_env, read_config, write_config  # noqa: E402

PIPELINES = [".discipline/pipelines/build.yaml", ".discipline/pipelines/review.yaml"]


class InitPipelinesTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        self.git("init", "-q")

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def git(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(["git", *args], cwd=self.repo, capture_output=True, text=True, env=clean_env())

    def ignored(self, *paths: str) -> list[str]:
        return self.git("check-ignore", *paths).stdout.split()

    def test_init_writes_both_pipeline_files_from_the_settings_and_the_ignore_lines(self) -> None:
        result = init.install(self.repo)
        self.assertEqual(result["pipelines"], PIPELINES)
        self.assertEqual(result["pipelines-kept"], [])
        settings = read_config(self.repo, "project")  # the template project.yaml init just copied
        for rel, name in zip(PIPELINES, pipelines.NAMES):
            self.assertEqual((self.repo / rel).read_text(encoding="utf-8"), pipelines.default_text(name, settings), rel)
        self.assertEqual(pipelines.problems(self.repo)[0], [], "the written pipelines keep the fixed rules")
        text = (self.repo / ".gitignore").read_text()
        self.assertIn("\n\n" + "\n".join(init.GITIGNORE_RUNS) + "\n", text)
        self.assertEqual(self.ignored(".discipline/runs/r1/run.json", ".discipline/worktrees/r1/x", *PIPELINES),
                         [".discipline/runs/r1/run.json", ".discipline/worktrees/r1/x"],
                         "run state and worktrees are ignored; the pipeline files are committed")

    def test_the_pipelines_take_the_projects_own_settings(self) -> None:
        write_config(self.repo, "project", {"build": {"concurrency": 2, "maxTasks": 5, "batch": {"tasks": 3}}})
        init.install(self.repo)
        build = yamlconf.loads((self.repo / PIPELINES[0]).read_text(encoding="utf-8"), PIPELINES[0])
        stages = {s["kind"]: s for s in build["stages"]}
        self.assertEqual(stages["plan"]["maxTasks"], 5)
        self.assertEqual(stages["plan"]["batch"]["tasks"], 3)
        self.assertEqual([stages[k]["concurrency"] for k in ("build", "verify", "repair")], [2, 2, 2])

    def test_a_second_init_adds_nothing_and_keeps_an_edited_pipeline(self) -> None:
        init.install(self.repo)
        edited = (self.repo / PIPELINES[0]).read_text(encoding="utf-8") + "# tuned by a person\n"
        (self.repo / PIPELINES[0]).write_text(edited, encoding="utf-8")
        (self.repo / PIPELINES[1]).unlink()  # a missing one is written again
        before = (self.repo / ".gitignore").read_text()
        result = init.install(self.repo)
        self.assertEqual(result["gitignore"], [])
        self.assertEqual(result["pipelines"], [PIPELINES[1]])
        self.assertEqual(result["pipelines-kept"], [PIPELINES[0]])
        self.assertEqual((self.repo / PIPELINES[0]).read_text(encoding="utf-8"), edited)
        self.assertEqual((self.repo / ".gitignore").read_text(), before)
        again = init.install(self.repo)
        self.assertEqual((again["pipelines"], again["pipelines-kept"]), ([], PIPELINES))

    def test_an_existing_gitignore_keeps_every_line_a_person_wrote(self) -> None:
        mine = "# mine\nnode_modules/\n\n!keep.me\n.discipline/runs/\n*.log"  # one runner line there already, no final newline
        (self.repo / ".gitignore").write_text(mine)
        result = init.install(self.repo)
        self.assertEqual(result["gitignore"], init.GITIGNORE[1:] + [".discipline/worktrees/"])
        text = (self.repo / ".gitignore").read_text()
        self.assertTrue(text.startswith(mine + "\n"), text)
        self.assertEqual(text.count(".discipline/runs/"), 1)
        self.assertEqual(text.count(init.GITIGNORE_RUNS[0]), 1)
        self.assertTrue(text.endswith(init.GITIGNORE_RUNS[0] + "\n.discipline/worktrees/\n"), text)

    def test_a_dry_run_writes_no_pipeline(self) -> None:
        result = init.install(self.repo, dry_run=True)
        self.assertEqual(result["pipelines"], PIPELINES)
        self.assertFalse((self.repo / ".discipline").exists())
        self.assertEqual(result["gitignore"], init.GITIGNORE[1:] + init.GITIGNORE_RUNS[1:])
        self.assertFalse((self.repo / ".gitignore").exists())

    def test_the_command_says_what_it_wrote_and_kept(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(init.main([str(self.repo)]), 0)
        self.assertIn(f"wrote: {PIPELINES[0]}", out.getvalue())
        self.assertIn("added to .gitignore: .discipline/worktrees/", out.getvalue())
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            init.main([str(self.repo)])
        self.assertIn(f"`discipline pipelines diff --default build` shows how it differs): {PIPELINES[0]}", out.getvalue())
        self.assertNotIn("added to .gitignore", out.getvalue())


if __name__ == "__main__":
    unittest.main()
