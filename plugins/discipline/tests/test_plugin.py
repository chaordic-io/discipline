"""The plugin as a whole: `discipline init` into empty repositories, the end-to-end profile flows, and
the texts (no names from the project the method came from, paths and links that resolve, principle
numbering), the workflow's read-only wiring, the manifests and the skills."""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
REPO = PLUGIN.parents[1]
sys.path.insert(0, str(PLUGIN / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from discipline import __version__, init, lenses, plugin, tasks  # noqa: E402
from test_team import clean_env  # noqa: E402

DISCIPLINE = str(PLUGIN / "bin" / "discipline")

# Names that would tie the generic parts to the project the method was extracted from. Worked examples
# in the stack skill's reference/examples/ may name it; nothing else may.
SOURCE_NAMES = re.compile(r"Hourmark|hourmark|gethourmark|api/internal|web/src/i18n")
# Paths in backticks that point into a set-up repository.
INSTALLED_PATH = re.compile(r"`((?:\.agents|\.claude|docs)/[\w./-]+\.[a-z]+)`")
# Paths in a set-up repository that the texts mention but that are created later, not by `discipline init`.
CREATED_LATER = {"docs/history.md", ".claude/settings.json"}


def texts(*suffixes: str) -> list[Path]:
    return [p for p in sorted(PLUGIN.rglob("*")) if p.is_file() and p.suffix in suffixes
            and "__pycache__" not in p.parts and ".pytest_cache" not in p.parts]


def git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, env=clean_env())


class InitTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q")

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_cmd(self, *args: str) -> subprocess.CompletedProcess:
        env = clean_env()
        return subprocess.run([DISCIPLINE, *args], cwd=self.repo, capture_output=True, text=True, env=env)

    def test_every_template_has_a_destination(self) -> None:
        for rel in init.template_files():
            if rel not in init.HOME_FILES:
                self.assertIsNotNone(init.target_of(rel), rel)

    def test_init_then_check_passes_with_only_the_template_warning(self) -> None:
        r = self.run_cmd("init")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("copied: CLAUDE.md", r.stdout)
        self.assertTrue((self.repo / ".claude/review/units.json").exists())
        (self.repo / "src").mkdir()
        (self.repo / "src/main.txt").write_text("hello\n")
        check = self.run_cmd("check")
        self.assertEqual(check.returncode, 0, check.stdout + check.stderr)
        self.assertIn("still the template", check.stdout)
        self.assertEqual(self.run_cmd("review", "status").returncode, 0)

    def test_init_enables_the_plugin_without_touching_existing_settings(self) -> None:
        (self.repo / ".claude").mkdir()
        (self.repo / ".claude/settings.json").write_text(json.dumps({"enabledPlugins": {"discipline@chaordic": False}, "x": 1}))
        init.install(self.repo)
        settings = json.loads((self.repo / ".claude/settings.json").read_text())
        self.assertEqual(settings["enabledPlugins"]["discipline@chaordic"], False)  # the user's choice stands
        self.assertEqual(settings["x"], 1)
        self.assertEqual(settings["extraKnownMarketplaces"]["chaordic"]["source"]["repo"], "chaordic-io/discipline")

    def test_per_run_files_are_ignored_once_and_existing_lines_kept(self) -> None:
        (self.repo / ".gitignore").write_text("node_modules/\n.claude/review/run.json")  # no final newline
        init.install(self.repo)
        init.install(self.repo)  # idempotent
        text = (self.repo / ".gitignore").read_text()
        self.assertTrue(text.startswith("node_modules/\n.claude/review/run.json\n"))
        for line in init.GITIGNORE:
            self.assertEqual(text.count(line), 1, line)
        r = subprocess.run(["git", "check-ignore", ".claude/review/snapshot.index", ".claude/review/ledger.json"],
                           cwd=self.repo, capture_output=True, text=True, env=clean_env())
        self.assertEqual(r.stdout.split(), [".claude/review/snapshot.index"])  # the ledger is committed

    def test_profile_is_stamped_with_the_version(self) -> None:
        init.install(self.repo)
        profile = json.loads((self.repo / ".agents/profile.json").read_text())
        self.assertEqual(profile["discipline"], __version__)
        self.assertEqual(list(profile)[:2], ["_comment", "discipline"])

    def test_never_overwrites(self) -> None:
        (self.repo / "CLAUDE.md").write_text("mine\n")
        result = init.install(self.repo)
        self.assertIn("CLAUDE.md", result["kept"])
        self.assertEqual((self.repo / "CLAUDE.md").read_text(), "mine\n")

    def test_dry_run_copies_nothing(self) -> None:
        result = init.install(self.repo, dry_run=True)
        self.assertTrue(result["new"])
        self.assertIn("CLAUDE.md", result["adapt"])
        self.assertFalse((self.repo / "CLAUDE.md").exists())
        self.assertFalse((self.repo / ".claude/settings.json").exists())

    def test_statusline_goes_to_home_only_on_request(self) -> None:
        home = self.tmp / "home"
        init.install(self.repo, home=home)
        self.assertFalse((home / ".claude/statusline-usage.sh").exists())
        init.install(self.repo, statusline=True, home=home)
        self.assertTrue((home / ".claude/statusline-usage.sh").exists())

    def test_a_filled_profile_selects_the_lenses_and_check_holds_it(self) -> None:
        init.install(self.repo)
        (self.repo / "src").mkdir()
        (self.repo / "src/main.txt").write_text("hello\n")
        self.assertEqual(self.run_cmd("lenses", "check").returncode, 2, "the template profile must be refused")
        profile = json.loads((self.repo / ".agents/profile.json").read_text())
        profile.update({"product": "A static marketing site", "kinds": ["static-site"], "languages": ["en"],
                        "interfaces": [], "performance": "minor", "data": "none"})
        (self.repo / ".agents/profile.json").write_text(json.dumps(profile))
        failing = self.run_cmd("check")
        self.assertNotEqual(failing.returncode, 0)
        self.assertIn("discipline lenses apply", failing.stdout)
        self.assertEqual(self.run_cmd("lenses", "apply").returncode, 0)
        units = json.loads((self.repo / ".claude/review/units.json").read_text())
        self.assertEqual(units["lenses"], ["security", "behaviour", "tests", "architecture", "duplication", "simplicity", "supply-chain"])
        passing = self.run_cmd("check")
        self.assertEqual(passing.returncode, 0, passing.stdout)

    def test_every_installed_path_the_texts_mention_exists(self) -> None:
        init.install(self.repo)
        for text in texts(".md"):
            for m in INSTALLED_PATH.finditer(text.read_text()):
                path = m.group(1)
                # Overlays are the project's own, written when it wants one (tests/test_overlays.py).
                if ("<" in path or "*" in path or path.startswith(".claude/review/") and not path.endswith(("units.json", "project.json"))
                        or path in CREATED_LATER or path.startswith(".agents/overlays/")):
                    continue
                self.assertTrue((self.repo / path).exists(), f"{text.relative_to(PLUGIN)} mentions {path}, which init does not create")


class TextTest(unittest.TestCase):
    def test_generic_parts_do_not_name_the_source_project(self) -> None:
        examples = PLUGIN / "skills" / "stack" / "reference" / "examples"
        for text in texts(".md", ".json", ".js", ".py", ".sh"):
            if examples in text.parents or text.parent.name == "tests":
                continue
            for n, line in enumerate(text.read_text().splitlines(), 1):
                self.assertIsNone(SOURCE_NAMES.search(line), f"{text.relative_to(PLUGIN)}:{n}: {line.strip()}")

    def test_relative_links_resolve(self) -> None:
        for doc in texts(".md"):
            for target in re.findall(r"\]\(([^)#:]+)\)", doc.read_text()):
                self.assertTrue((doc.parent / target).exists(), f"{doc.relative_to(PLUGIN)} links to {target}")
        readme = REPO / "README.md"
        if readme.exists():
            for target in re.findall(r"\]\(([^)#:]+)\)", readme.read_text()):
                self.assertTrue((REPO / target).exists(), f"README.md links to {target}")

    def test_principles_and_criteria_are_numbered_and_every_citation_exists(self) -> None:
        """E1..En (/discipline:engineering) and S1..Sn (/discipline:stack): numbered without gaps; every
        E- or S-number cited anywhere exists."""
        series = {
            "E": set(re.findall(r"\*\*(E\d+)\. ", plugin.skill_file("engineering").read_text())),
            "S": set(re.findall(r"\*\*(S\d+)\. ", (PLUGIN / "skills/stack/reference/choosing-a-stack.md").read_text())),
        }
        for prefix, ids in series.items():
            self.assertTrue(ids, prefix)
            self.assertEqual(ids, {f"{prefix}{n}" for n in range(1, len(ids) + 1)}, f"{prefix} numbered without gaps")
        docs = texts(".md", ".js", ".py") + ([REPO / "README.md"] if (REPO / "README.md").exists() else [])
        for doc in docs:
            if doc.parent.name == "tests":
                continue
            text = re.sub(r"noqa:[^\n]*", "", doc.read_text())  # linter codes such as E402 are not citations
            text = text.replace("E11 onwards", "")  # where a project's own principles start
            for prefix, ids in series.items():
                for cited in re.findall(rf"\b{prefix}(\d+)\b", text):
                    self.assertIn(f"{prefix}{cited}", ids, f"{doc} cites {prefix}{cited}")

    def test_checklists_and_workflow_are_generic(self) -> None:
        for path in [*(PLUGIN / "agents").glob("*.md"), PLUGIN / "workflows" / "review-loop.js"]:
            text = path.read_text()
            self.assertNotIn("ADAPT", text, path.name)
            self.assertNotIn("<PROJECT>", text, path.name)

    def test_checklists_are_numbered_from_one_without_gaps(self) -> None:
        for path in sorted((PLUGIN / "agents").glob("*.md")):
            nums = [int(n) for n in re.findall(r"^(\d+)\.", path.read_text(), re.M)]
            if nums:
                self.assertEqual(nums, list(range(1, len(nums) + 1)), path.name)

    def test_every_lens_checklist_suggests_kinds_for_its_findings(self) -> None:
        # Findings carry a `kind` (workflows/review-loop.js), so repeats can be counted; each checklist
        # suggests a few, as kebab-case slugs the schema accepts.
        for lens, name in lenses.CATALOGUE.items():
            text = plugin.agent_file(name).read_text()
            lines = [l for l in text.splitlines() if l.startswith("**Kinds:**")]
            self.assertEqual(len(lines), 1, lens)
            kinds = re.findall(r"`([^`]+)`", lines[0].split("wherever it fits:", 1)[1])
            self.assertGreaterEqual(len(kinds), 3, lens)
            self.assertEqual(len(kinds), len(set(kinds)), lens)
            for k in kinds:
                self.assertRegex(k, r"^[a-z0-9]+(-[a-z0-9]+)*$", f"{lens}: {k}")
                self.assertLessEqual(len(k), 40, f"{lens}: {k}")

    def test_every_lens_has_its_checklist_and_the_example_units_use_them_all(self) -> None:
        for lens, name in lenses.CATALOGUE.items():
            path = plugin.agent_file(name)
            self.assertTrue(path.exists(), lens)
            self.assertIn(f"`{lens}` section of `.agents/review-context.md`", path.read_text(), lens)
        units = json.loads((init.templates() / "claude/review/units.json").read_text())
        self.assertEqual(units["lenses"], list(lenses.CATALOGUE))
        self.assertEqual({l for u in units["units"] for l in u["lenses"]}, set(lenses.CATALOGUE))
        context = (init.templates() / "agents-folder/review-context.md").read_text()
        for lens in lenses.CATALOGUE:
            self.assertIn(f"\n## {lens}\n", context, lens)

    def test_the_custom_lens_template_is_written_like_the_built_in_checklists(self) -> None:
        text = (PLUGIN / "skills" / "bootstrap" / "reference" / "lens-checklist.md").read_text()
        self.assertIn("`{name}` section of `.agents/review-context.md`", text)
        self.assertIn("READ-ONLY", text)
        self.assertIn("tools: Read, Grep, Glob, Bash\n", text)
        self.assertEqual([int(n) for n in re.findall(r"^(\d+)\.", text, re.M)], [1, 2])

    def test_workflow_takes_its_lenses_from_the_plan_and_runs_reviewers_read_only(self) -> None:
        workflow = (PLUGIN / "workflows" / "review-loop.js").read_text()
        self.assertIn("const LENSES = Array.isArray(plan.lenses)", workflow)
        self.assertIn("SECOND_OPINION = plan.secondOpinion", workflow)
        self.assertIn("const READER = 'discipline:review-reader'", workflow)
        self.assertIn("const RP = 'discipline review'", workflow)
        self.assertTrue((PLUGIN / "agents" / "review-reader.md").exists())
        for label in ("review:", "verify2:", "delta:"):
            call = workflow[workflow.index(f"label: `{label}"):]
            self.assertIn("agentType: READER", call[: call.index("\n")], label)
        # Every verifier (the first and the retry of a silent one) goes through askVerifier, which runs read-only.
        self.assertIn("{ label, phase: 'Verify', schema: VERDICTS, agentType: READER }", workflow)
        for label in ("verify:", "verify-again:"):
            self.assertIn(f"askVerifier(", workflow[: workflow.index(f"`{label}")].rsplit("\n", 1)[-1] + workflow[workflow.index(f"`{label}") - 40: workflow.index(f"`{label}")], label)
        self.assertIn("name: 'review-loop'", workflow)


class ProjectTemplateTest(unittest.TestCase):
    """The project settings `discipline init` copies keep the generic test globs its comment and the
    CHANGELOG promise: a repository set up fresh and one upgraded count the same files as tests."""

    def test_test_globs_are_left_to_the_defaults(self) -> None:
        template = json.loads((PLUGIN / "skills/bootstrap/templates/claude/review/project.json").read_text())
        self.assertEqual(template.get("testGlobs", tasks.DEFAULT_TEST_GLOBS), tasks.DEFAULT_TEST_GLOBS)
        for glob in tasks.DEFAULT_TEST_GLOBS:  # the comment names each default
            self.assertIn(glob.removeprefix("**/").replace("/**", "/"), template["_comment"])


class AnswersSkillTest(unittest.TestCase):
    """The answers skill uses only commands and flags that exist (prompts are code: E10)."""

    def test_every_command_it_names_exists(self) -> None:
        text = (PLUGIN / "skills" / "answers" / "SKILL.md").read_text()
        for needle in ("discipline assumptions settle", "--decision", "--owns", "--proposal", "discipline decisions new",
                       "--kind product", "--by people", "--people", "discipline check"):
            self.assertIn(needle, text)
        assumptions = subprocess.run([str(PLUGIN / "bin" / "discipline"), "assumptions", "settle", "--help"],
                                     capture_output=True, text=True).stdout
        for flag in ("--decision", "--owns", "--proposal", "--people"):
            self.assertIn(flag, assumptions)
        build_loop = (PLUGIN / "workflows" / "build-loop.js").read_text()
        self.assertIn("discipline doc answers", build_loop)

    def help_of(self, *command: str) -> str:
        out = subprocess.run([str(PLUGIN / "bin" / "discipline"), *command, "--help"], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, (command, out.stderr))
        return out.stdout

    def test_the_flags_it_gives_each_command_are_that_commands_own(self) -> None:
        text = (PLUGIN / "skills" / "answers" / "SKILL.md").read_text()
        decisions_new = self.help_of("decisions", "new")
        # The skill passes `--kind product`, `--by people` or `--by together`, and `--people`, to `decisions new`.
        self.assertIn("--kind {product,technical}", decisions_new)
        self.assertIn("--by {agent,together,people}", decisions_new)
        self.assertIn("--people PEOPLE", decisions_new)
        self.assertIn("--by together", text)
        self.assertIn("(or `--json`)", text)
        self.assertIn("--json", self.help_of("assumptions"))
        self.assertIn("settle <proposal>#aN --decision <file>", text)
        self.assertIn("--people <who answered>", text.split("**Settle it:**", 1)[1])  # an uncommitted tick names them

    def test_an_unattended_run_tests_ticks_against_head_including_untracked_checklists(self) -> None:
        # `git diff` alone compares with the index: it misses staged ticks and checklists never committed.
        text = " ".join((PLUGIN / "skills" / "answers" / "SKILL.md").read_text().split())
        rule = text.split("**Unattended runs take committed answers only.**", 1)[1].split("**Read the answer.**", 1)[0]
        self.assertIn("`git status --porcelain -- docs/assumptions/<file>`", rule)
        self.assertIn("`git diff HEAD -- docs/assumptions/<file>`", rule)
        self.assertIn("`??`", rule)
        self.assertNotIn("`git diff -- docs/assumptions/`", rule)


class RetroSkillTest(unittest.TestCase):
    """The retro skill (docs/proposals/feedback-loop.md §3, build step 4): it names only commands and flags
    that exist (prompts are code: E10), and it keeps to what the proposal allows it."""

    TEXT = (PLUGIN / "skills" / "retro" / "SKILL.md").read_text()

    @staticmethod
    def subcommands(usage_help: str) -> set[str] | None:
        """The subcommand choices a command's usage lists (`{plan,show,...}`), or None when it has none."""
        usage = usage_help.split("\n\n", 1)[0].split()
        for before, token in zip(["", *usage], usage):
            choices = re.fullmatch(r"\{([a-z][a-z,-]*)\}", token)
            if choices and not before.startswith("-"):  # a required `--kind {a,b}` is a flag's choices
                return set(choices.group(1).split(","))
        return None

    def span_error(self, span: str) -> str | None:
        """Why a `discipline ...` span names a command or flag that doesn't exist, or None when it all does."""
        words = span.split()
        command = [w for w in words[1:3] if re.fullmatch(r"[a-z][a-z-]*", w)]
        top = subprocess.run([DISCIPLINE, *command[:1], "--help"], capture_output=True, text=True)
        if top.returncode != 0:
            return f"{span}: no command {command[:1]}: {top.stderr}"
        choices = self.subcommands(top.stdout)
        out = top
        if len(command) == 2 and choices is not None:  # the second word must be one of its subcommands
            if command[1] not in choices:
                return f"{span}: {command[1]!r} is not a subcommand of {command[0]!r} ({sorted(choices)})"
            out = subprocess.run([DISCIPLINE, *command, "--help"], capture_output=True, text=True)
            if out.returncode != 0:
                return f"{span}: {out.stderr}"
        missing = [flag for flag in re.findall(r"--[a-z][a-z-]*", span) if flag not in out.stdout]
        return f"{span}: unknown flags {missing}" if missing else None

    def test_every_command_and_flag_it_names_exists(self) -> None:
        spans = re.findall(r"`(discipline [^`]+)`", self.TEXT)
        self.assertTrue(spans)
        for span in spans:
            self.assertIsNone(self.span_error(span))

    def test_the_command_check_catches_a_misspelled_subcommand_or_flag(self) -> None:
        # A second word is an argument only where the command has no subcommands (`discipline trace <ref>`).
        self.assertIsNone(self.span_error("discipline trace <proposal>/<NN>"))
        self.assertIsNone(self.span_error("discipline review show <unit>"))
        for wrong in ("discipline review shwo <unit>", "discipline decisions lsit --area method",
                      "discipline decisions list --araa method", "discipline retrro --json",
                      "discipline review evidence --json-only"):
            self.assertIsNotNone(self.span_error(wrong), wrong)

    def test_retro_proposals_and_their_decisions_carry_the_area_the_retro_looks_up(self) -> None:
        # Step 3 looks earlier retro decisions up under `method`, so step 6 must tag them with it (generic:
        # a user's spec areas are product areas, never `method`).
        text = " ".join(self.TEXT.split())
        self.assertIn("`discipline decisions list --area method`", text)
        step6 = text.split("6. **Write the proposal**", 1)[1]
        self.assertIn("`area:` always `method`", step6)
        self.assertIn("take `--area method`", step6)

    def test_it_reads_the_signals_the_retro_command_gives(self) -> None:
        self.assertIn("discipline retro --json", self.TEXT)
        names = set(re.findall(r"^\s*\| `(\w+)` \|", self.TEXT, re.M))
        retro_help = subprocess.run([DISCIPLINE, "retro", "--help"], capture_output=True, text=True).stdout
        documented = set(re.findall(r"^  (\w+) {2,}", retro_help, re.M))
        self.assertEqual(names, documented)
        for key in ("refutedShare", "silent", "repeated", "changedShare", "openDays", "repairRate", "failing"):
            self.assertIn(key, retro_help, key)

    def test_it_proposes_and_never_loosens_the_fixed_rules_or_sends_lessons(self) -> None:
        text = " ".join(self.TEXT.split())
        self.assertIn("docs/proposals/retro-<YYYY-MM-DD>.md", text)
        self.assertIn("`docs/proposals/TEMPLATE.md`", text)
        self.assertIn("each citing its signal", text)
        self.assertIn("Never the plugin's files", text)
        rules = text.split("**Never loosen the fixed rules,**", 1)[1]
        for rule in ("the gate rule", "tests for everything", "the bar for blocking questions"):
            self.assertIn(rule, rules)
        self.assertIn("review finds, the gate enforces", text)
        self.assertIn("The skill never sends it", text)


class CliTest(unittest.TestCase):
    """The dispatcher: every command it names exists, and its help text names every command and subcommand."""

    def help_block(self, name: str) -> str:
        from discipline import cli  # noqa: PLC0415
        lines = cli.__doc__.splitlines()
        start = next(i for i, l in enumerate(lines) if l.strip().startswith(f"discipline {name}"))
        end = next((i for i in range(start + 1, len(lines)) if lines[i].strip().startswith("discipline ")), len(lines))
        return "\n".join(lines[start:end])

    def test_every_command_resolves_and_is_in_the_help(self):
        import importlib  # noqa: PLC0415
        from discipline import cli  # noqa: PLC0415
        for name, (module, func) in cli.COMMANDS.items():
            self.assertTrue(callable(getattr(importlib.import_module(f"discipline.{module}"), func)), name)
            self.assertIn(f"discipline {name}", cli.__doc__, name)

    def test_the_help_names_every_subcommand(self):
        from discipline import cli  # noqa: PLC0415
        for name in cli.COMMANDS:
            out = subprocess.run([DISCIPLINE, name, "--help"], capture_output=True, text=True).stdout
            m = re.search(r"\{([\w,-]+)\}", out)
            if not m:
                continue
            block = self.help_block(name)
            for sub in m.group(1).split(","):
                self.assertRegex(block, rf"\b{re.escape(sub)}\b", f"`discipline --help` doesn't name `discipline {name} {sub}`")

    def test_dispatch_and_version(self):
        manifest = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text())
        out = subprocess.run([DISCIPLINE, "--version"], capture_output=True, text=True).stdout.strip()
        self.assertEqual(out, f"discipline {manifest['version']}")
        r = subprocess.run([DISCIPLINE, "tasks", "--help"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)
        self.assertIn("discipline tasks", r.stdout)
        r = subprocess.run([DISCIPLINE, "no-such-command"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)


class ManifestTest(unittest.TestCase):
    def test_plugin_and_marketplace_agree(self) -> None:
        manifest = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text())
        self.assertEqual(manifest["name"], "discipline")
        self.assertEqual(manifest["version"], __version__)
        market = json.loads((REPO / ".claude-plugin" / "marketplace.json").read_text())
        self.assertEqual(market["name"], init.MARKETPLACE)
        entry = next(p for p in market["plugins"] if p["name"] == manifest["name"])
        self.assertEqual((REPO / entry["source"]).resolve(), PLUGIN)

    def test_changelog_has_this_version(self) -> None:
        changelog = REPO / "CHANGELOG.md"
        self.assertTrue(changelog.exists())
        self.assertIn(f"## {__version__}", changelog.read_text())

    def test_skills_have_frontmatter_and_stay_small(self) -> None:
        for skill in sorted((PLUGIN / "skills").iterdir()):
            text = (skill / "SKILL.md").read_text()
            front = re.match(r"\A---\n(.*?)\n---\n", text, re.S)
            self.assertIsNotNone(front, skill.name)
            self.assertIn(f"name: {skill.name}\n", front.group(1) + "\n", skill.name)
            self.assertRegex(front.group(1), r"description: \S", skill.name)
            self.assertLess(len(text.splitlines()), 500, skill.name)

    def test_agents_have_frontmatter_with_read_only_tools(self) -> None:
        for agent in sorted((PLUGIN / "agents").glob("*.md")):
            front = re.match(r"\A---\n(.*?)\n---\n", agent.read_text(), re.S).group(1)
            self.assertIn(f"name: {agent.stem}\n", front + "\n")
            tools = {t.strip() for t in re.search(r"^tools: (.*)$", front, re.M).group(1).split(",")}
            if agent.stem == "builder":
                # The one agent that writes (docs/proposals/build-workflow.md): the guard confines it to its
                # task, so it must be one the hook knows.
                self.assertTrue({"Edit", "Write"} <= tools, agent.name)
                self.assertIn("discipline:builder", (PLUGIN / "hooks" / "readonly_guard.py").read_text())
                continue
            self.assertEqual(tools, {"Read", "Grep", "Glob", "Bash"}, agent.name)

    def test_doc_and_checklist_commands_print_every_guide(self) -> None:
        for name in ("engineering", "working", "stack", "bootstrap", "upgrade", "answers", "retro"):
            r = subprocess.run([DISCIPLINE, "doc", name], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, (name, r.stderr))
            self.assertNotIn("\n---\n", r.stdout[:20], name)  # frontmatter stripped
        for lens in lenses.CATALOGUE:
            r = subprocess.run([DISCIPLINE, "review", "checklist", lens], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, (lens, r.stderr))
            self.assertIn("READ-ONLY", r.stdout, lens)


if __name__ == "__main__":
    unittest.main()
