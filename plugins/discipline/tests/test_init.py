"""`discipline init` and what the DAG runner needs (docs/proposals/dag-runner.md §3.6, §3.7; docs/SPEC.md
§6.9 "Pipeline files"): the pipeline files written into `.discipline/pipelines/` from the project's
settings and never overwritten, and `.discipline/runs/` and `.discipline/worktrees/` ignored under a
heading of their own, a person's `.gitignore` kept line for line; and the layout init writes
(docs/proposals/agents-md-and-discipline-home.md §3.2, §3.3; docs/SPEC.md §5 "What `discipline init`
copies"): AGENTS.md and a CLAUDE.md that imports it, the configs in .discipline/ and the lines for
.discipline/review/ and .discipline/build/ in a new repository, the pre-0.9 places in a repository already
on them, and the handover budget of the two instruction files. In temporary git repositories."""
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

from discipline import config, handover, init, paths, pipelines, yamlconf  # noqa: E402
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
        # A new repository: the 0.9 layout's lines (docs/proposals/agents-md-and-discipline-home.md §3.3).
        self.assertEqual(result["gitignore"], init.GITIGNORE_NEW[1:] + [".discipline/worktrees/"])
        text = (self.repo / ".gitignore").read_text()
        self.assertTrue(text.startswith(mine + "\n"), text)
        self.assertEqual(text.count(".discipline/runs/"), 1)
        self.assertEqual(text.count(init.GITIGNORE_RUNS[0]), 1)
        self.assertTrue(text.endswith(init.GITIGNORE_RUNS[0] + "\n.discipline/worktrees/\n"), text)

    def test_a_dry_run_writes_no_pipeline(self) -> None:
        result = init.install(self.repo, dry_run=True)
        self.assertEqual(result["pipelines"], PIPELINES)
        self.assertFalse((self.repo / ".discipline").exists())
        self.assertEqual(result["gitignore"], init.GITIGNORE_NEW[1:] + init.GITIGNORE_RUNS[1:])  # the 0.9 layout's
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


class InitLayoutTest(unittest.TestCase):
    """The layout init writes: the 0.9 one in a new repository, the pre-0.9 one where the repository is on
    it (never a migration as a side effect), and a person's AGENTS.md or CLAUDE.md kept."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        self.git("init", "-q")
        self.templates = init.templates()

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def git(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(["git", *args], cwd=self.repo, capture_output=True, text=True, env=clean_env())

    def text(self, rel: str) -> str:
        return (self.repo / rel).read_text(encoding="utf-8")

    def template(self, rel: str) -> str:
        return (self.templates / rel).read_text(encoding="utf-8")

    def main(self, *args: str) -> str:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(init.main([*args, str(self.repo)]), 0)
        return out.getvalue()

    def assert_union(self, rel: str) -> None:
        self.assertIn("merge: union", self.git("check-attr", "merge", rel).stdout, rel)

    def test_a_new_repository_gets_agents_md_the_importing_claude_md_and_the_discipline_folder(self) -> None:
        self.assertEqual(init.layout(self.repo), init.NEW)
        result = init.install(self.repo)
        self.assertEqual(self.text("AGENTS.md"), self.template("AGENTS.template.md"))
        self.assertEqual(self.text("CLAUDE.md"), self.template("CLAUDE.template.md"))
        self.assertEqual(self.text("CLAUDE.md").splitlines()[0], init.IMPORT, "Claude Code reads the rules by the import")
        for rel in (".discipline/project.yaml", ".discipline/units.yaml"):
            self.assertIn(rel, result["new"])
            self.assertEqual(self.text(rel), self.template("discipline-folder/" + Path(rel).name), rel)
        self.assertTrue((self.repo / ".discipline/review").is_dir())
        self.assertFalse((self.repo / ".claude/review").exists(), "nothing in the pre-0.9 places")
        self.assertEqual({n: paths.rel(n, self.repo) for n in paths.MOVED},
                         {n: paths.LOCATIONS[n].new for n in paths.MOVED})
        self.assertEqual((paths.pre09(self.repo), paths.both_places(self.repo)), ([], []))
        self.assertEqual(config.rel("units", self.repo), ".discipline/units.yaml")
        self.assertIn("AGENTS.md", result["adapt"])
        self.assertEqual(result["no-import"], [])
        # The ignore and attributes lines name the new places, and git applies them.
        self.assertEqual(result["gitignore"], init.GITIGNORE_NEW[1:] + init.GITIGNORE_RUNS[1:])
        self.assertEqual(result["gitattributes"], init.GITATTRIBUTES_NEW[1:])
        self.assertNotIn(".claude/review", self.text(".gitignore") + self.text(".gitattributes"))
        scratch = paths.LOCATIONS["build"].new + "/task.json"
        self.assertEqual(self.git("check-ignore", ".discipline/review/run.json", ".discipline/review/gate.jsonl",
                                  scratch, ".discipline/review/ledger.jsonl", ".discipline/units.yaml").stdout.split(),
                         [".discipline/review/run.json", ".discipline/review/gate.jsonl", scratch])
        for name in ("ledger", "history", "trees", "runs"):
            self.assert_union(f".discipline/review/{name}.jsonl")
        self.assertEqual(paths.rel("build", self.repo), paths.LOCATIONS["build"].new, "the scratch follows the records")
        for rel in ("AGENTS.md", ".discipline/units.yaml", ".discipline/project.yaml"):
            for old in (paths.LOCATIONS["review"].old, paths.LOCATIONS["build"].old):
                self.assertNotIn(old, self.text(rel), f"{rel} names a pre-0.9 place")

    def test_a_second_init_on_the_new_layout_adds_nothing(self) -> None:
        init.install(self.repo)
        again = init.install(self.repo)
        self.assertEqual((again["new"], again["gitignore"], again["gitattributes"], again["no-import"]), ([], [], [], []))
        self.assertIn("AGENTS.md", again["kept"])
        self.assertIn("CLAUDE.md", again["kept"])

    def test_a_repository_on_the_old_layout_keeps_it(self) -> None:
        # A pre-0.9 repository: its records in .claude/review/. init writes there, the rules into CLAUDE.md
        # with the Claude Code section after them, and creates nothing of the new layout.
        (self.repo / ".claude/review").mkdir(parents=True)
        (self.repo / ".claude/review/ledger.jsonl").write_text("")
        self.assertEqual(init.layout(self.repo), init.OLD)
        out = self.main()
        self.assertIn("The pre-0.9 layout", out)
        for new in ("AGENTS.md", ".discipline/project.yaml", ".discipline/units.yaml", ".discipline/review"):
            self.assertFalse((self.repo / new).exists(), new)
        self.assertEqual(config.rel("units", self.repo), ".claude/review/units.yaml")
        self.assertEqual(self.text(".claude/review/units.yaml"),
                         init.render(self.template("discipline-folder/units.yaml"), init.OLD))
        self.assertIn("  - .claude/review/**\n", self.text(".claude/review/units.yaml"))
        rules = self.text("CLAUDE.md")
        self.assertTrue(rules.startswith("# <PROJECT>\n"), "the rules, not the import")
        self.assertNotIn("AGENTS.md", rules)
        self.assertIn("\n## Claude Code\n- `.claude/settings.json` enables the discipline plugin", rules)
        for new in (".discipline/project.yaml", ".discipline/units.yaml", ".discipline/review", paths.LOCATIONS["build"].new):
            self.assertNotIn(new, rules, new)
        self.assertIn("`.claude/review/units.yaml` splits the repo into units", rules)
        self.assertIn("The ledger, history, trees and runs log in `.claude/review/` are committed", rules)
        self.assertLessEqual(len(rules.splitlines()), handover.budgets({}, self.repo)["CLAUDE.md"]["lines"])
        self.assertEqual(paths.rel("instructions", self.repo), "CLAUDE.md")
        self.assertEqual(paths.both_places(self.repo), [])
        self.assertIn("\n".join(init.GITATTRIBUTES[1:]), self.text(".gitattributes"))
        self.assertNotIn(".discipline/review", self.text(".gitignore") + self.text(".gitattributes"))
        self.assert_union(".claude/review/ledger.jsonl")
        scratch = paths.LOCATIONS["build"].old + "/task.json"
        self.assertEqual(self.git("check-ignore", ".claude/review/run.json", scratch).stdout.split(),
                         [".claude/review/run.json", scratch])

    def test_an_older_json_config_keeps_the_old_layout(self) -> None:
        (self.repo / ".claude/review").mkdir(parents=True)
        (self.repo / ".claude/review/units.json").write_text('{"lenses": [], "roots": [], "units": []}')
        self.assertEqual(init.layout(self.repo), init.OLD)
        result = init.install(self.repo)
        self.assertEqual(result["old"], [".claude/review/units.json"])
        self.assertIn(".claude/review/project.yaml", result["new"])
        self.assertFalse((self.repo / ".discipline/units.yaml").exists(), "never a second file for a config")

    def test_a_persons_claude_md_alone_is_not_the_old_layout(self) -> None:
        # A CLAUDE.md may be a person's own, from before discipline: it is kept, AGENTS.md written beside it,
        # and init names the import line to add.
        (self.repo / "CLAUDE.md").write_text("our own notes\n")
        self.assertEqual(init.layout(self.repo), init.NEW)
        out = self.main()
        self.assertEqual(self.text("CLAUDE.md"), "our own notes\n")
        self.assertTrue((self.repo / "AGENTS.md").is_file())
        self.assertIn("kept (exists, merge by hand): CLAUDE.md", out)
        self.assertIn("CLAUDE.md doesn't import the rules: add a line `@AGENTS.md` to it", out)
        (self.repo / "CLAUDE.md").write_text("our own notes\n  @AGENTS.md\n")
        self.assertNotIn("doesn't import", self.main())

    def test_an_existing_agents_md_is_kept_and_imported(self) -> None:
        (self.repo / "AGENTS.md").write_text("# ours\nour rules\n")
        result = init.install(self.repo)
        self.assertIn("AGENTS.md", result["kept"])
        self.assertEqual(self.text("AGENTS.md"), "# ours\nour rules\n")
        self.assertIn("CLAUDE.md", result["new"])
        self.assertEqual(self.text("CLAUDE.md").splitlines()[0], init.IMPORT)
        self.assertEqual(result["no-import"], [])
        self.assertTrue((self.repo / ".discipline/project.yaml").is_file())

    def test_a_dry_run_on_either_layout_writes_nothing(self) -> None:
        result = init.install(self.repo, dry_run=True)
        self.assertIn("AGENTS.md", result["adapt"])
        self.assertEqual(list(self.repo.iterdir()), [self.repo / ".git"])
        (self.repo / ".claude/review").mkdir(parents=True)
        result = init.install(self.repo, dry_run=True)
        self.assertIn("CLAUDE.md", result["adapt"])
        self.assertNotIn("AGENTS.md", result["new"])
        self.assertEqual(list((self.repo / ".claude/review").iterdir()), [])

    def test_the_templates_map_to_each_layout(self) -> None:
        targets = {rel: (init.target_of(rel), init.target_of(rel, init.OLD)) for rel in init.template_files()
                   if rel not in init.HOME_FILES}
        self.assertEqual(targets["AGENTS.template.md"], ("AGENTS.md", "CLAUDE.md"))
        self.assertEqual(targets["CLAUDE.template.md"], ("CLAUDE.md", None))
        self.assertEqual(targets["discipline-folder/units.yaml"], (".discipline/units.yaml", ".claude/review/units.yaml"))
        self.assertEqual(init.source_of("CLAUDE.md", init.OLD), "AGENTS.template.md")
        for name in ("project", "units"):
            self.assertEqual(config.template_file(name), self.templates / f"discipline-folder/{name}.yaml")
        claude = self.template("CLAUDE.template.md")
        self.assertLessEqual(len(claude.splitlines()), handover.IMPORTING["lines"], "within its own budget")
        self.assertNotIn("ADAPT", claude)

    def test_render_rewrites_only_the_moved_places(self) -> None:
        scratch_new, scratch_old = paths.LOCATIONS["build"].new, paths.LOCATIONS["build"].old
        text = ("`.discipline/project.yaml` `.discipline/units.yaml` `.discipline/review/ledger.jsonl` "
                f"`{scratch_new}/` `.discipline/pipelines/build.yaml` `.discipline/runs/` `.agents/profile.yaml`")
        self.assertEqual(init.render(text, init.NEW), text)
        self.assertEqual(init.render(text, init.OLD),
                         "`.claude/review/project.yaml` `.claude/review/units.yaml` `.claude/review/ledger.jsonl` "
                         f"`{scratch_old}/` `.discipline/pipelines/build.yaml` `.discipline/runs/` `.agents/profile.yaml`")
        self.assertEqual(init.GITIGNORE_NEW[0], init.GITIGNORE[0], "the same heading: a second init adds no other")
        self.assertEqual(init.gitattributes(init.OLD), init.GITATTRIBUTES)
        self.assertEqual(init.gitignore(init.NEW), [init.GITIGNORE[0], *(
            line.replace(".claude/review/", ".discipline/review/").replace(scratch_old + "/", scratch_new + "/")
            for line in init.GITIGNORE[1:])])


class HandoverBudgetTest(unittest.TestCase):
    """The instruction files' budgets (docs/proposals/agents-md-and-discipline-home.md §3.2): AGENTS.md 200
    lines; CLAUDE.md 20 once AGENTS.md holds the rules, 200 while it is still them."""

    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp())

    def tearDown(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)

    def test_claude_md_is_budgeted_as_the_import_once_agents_md_exists(self) -> None:
        # CLAUDE.md is the import only when it imports AGENTS.md (proposal §3.2, "once migrated"; docs/SPEC.md
        # §5, the instruction files' handover budget): the fixture carries the `@AGENTS.md` line.
        (self.root / "CLAUDE.md").write_text("@AGENTS.md\n" + "x\n" * 20)
        self.assertEqual(handover.over_budget_lines(self.root, {}), [])
        (self.root / "AGENTS.md").write_text("y\n" * 201)
        self.assertEqual(handover.over_budget_lines(self.root, {}),
                         ["AGENTS.md: 201 lines (budget 200)", "CLAUDE.md: 21 lines (budget 20)"])
        self.assertEqual(handover.over_budget_lines(self.root, {"handoverBudgets": {
            "CLAUDE.md": {"lines": 30}, "AGENTS.md": {"lines": 250}}}), [], "the project's own budgets win")
        self.assertEqual(handover.budgets({})["CLAUDE.md"], {"lines": 200}, "without a repository: the defaults")

    def test_claude_md_that_is_still_the_rules_keeps_200_beside_an_agents_md(self) -> None:
        # The pre-0.9 layout with a person's own AGENTS.md (one written for another tool): init writes the rules
        # into CLAUDE.md there, so it is budgeted as the rules, not as the import (regression: gate#1, cli#2).
        (self.root / ".claude" / "review").mkdir(parents=True)
        (self.root / ".claude" / "review" / "units.yaml").write_text("units: {}\n")
        (self.root / "AGENTS.md").write_text("# For another tool\n")
        (self.root / "CLAUDE.md").write_text("rule\n" * 100)
        self.assertEqual(handover.over_budget_lines(self.root, {}), [])
        self.assertEqual(handover.budgets({}, self.root)["CLAUDE.md"], {"lines": 200})
        # A merge `discipline migrate` left to do (new layout, CLAUDE.md not importing AGENTS.md): still the rules.
        shutil.rmtree(self.root / ".claude")
        (self.root / ".discipline").mkdir()
        (self.root / ".discipline" / "units.yaml").write_text("units: {}\n")
        self.assertEqual(handover.over_budget_lines(self.root, {}), [])
        # Migrated: CLAUDE.md imports AGENTS.md, so it gets the import's 20 lines.
        (self.root / "CLAUDE.md").write_text("@AGENTS.md\n" + "rule\n" * 99)
        self.assertEqual(handover.over_budget_lines(self.root, {}), ["CLAUDE.md: 100 lines (budget 20)"])


if __name__ == "__main__":
    unittest.main()
