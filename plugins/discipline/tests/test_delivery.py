"""`discipline delivery detect` (docs/SPEC.md §6.9 "Detect, then ask"; node-worktrees-and-delivery §3.6, task 07):
the CI files it reads, what each kind says, the JSON shape, and the skills that run it naming only what exists."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
DISCIPLINE = str(PLUGIN / "bin" / "discipline")

from discipline import cli, delivery  # noqa: E402
from test_team import clean_env  # noqa: E402


class Tmp(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, True)

    def write(self, rel: str, text: str) -> None:
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def detect(self, target: str = "main", default: str | None = None) -> dict:
        return delivery.detect(self.root, target, default)


DEPLOY_ON_MAIN = """\
name: Deploy
on:
  push:
    branches: [main]
jobs:
  deploy:
    runs-on: ubuntu-latest
    environment: production
    steps:
      - uses: actions/checkout@v4
      - run: ./deploy.sh
"""

CHECK_ON_PUSH = """\
name: check
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: make check
"""

RELEASE_ON_TAGS = """\
name: build artefacts
on:
  push:
    tags:
      - "v*"      # versions only
jobs:
  draft:
    runs-on: ubuntu-latest
    steps:
      - name: Draft release
        run: |
          gh release create "$GITHUB_REF_NAME" --draft
"""


class GitHubTest(Tmp):
    def test_push_to_deploy_on_the_target(self):
        self.write(".github/workflows/cd.yml", DEPLOY_ON_MAIN)
        r = self.detect()
        self.assertEqual(r["verdict"], "push")
        self.assertEqual(r["says"], "deploys on every push to main")
        self.assertEqual(r["delivery"], {"unit": "proposal", "via": "pr"})
        self.assertEqual(r["question"], "")
        [f] = r["findings"]
        self.assertEqual((f["kind"], f["file"], f["line"]), ("push", ".github/workflows/cd.yml", 3))
        self.assertIn("environment production (line 8)", f["what"])

    def test_push_to_another_branch_is_not_the_target(self):
        self.write(".github/workflows/cd.yml", DEPLOY_ON_MAIN)
        r = self.detect("develop")
        self.assertEqual(r["verdict"], "unknown")
        self.assertEqual(r["delivery"], None)
        self.assertEqual(r["question"], "Does every commit on develop reach users?")

    def test_branch_patterns_negation_and_ignore(self):
        self.write(".github/workflows/a.yml", "on:\n  push:\n    branches: ['release/**', '!release/old']\n"
                   "jobs:\n  ship:\n    steps:\n      - run: echo\n")
        self.assertEqual(self.detect("release/2")["verdict"], "push")
        self.assertEqual(self.detect("release/old")["verdict"], "unknown")
        self.write(".github/workflows/a.yml", "on:\n  push:\n    branches-ignore: [main]\n"
                   "jobs:\n  x:\n    environment: prod\n")
        self.assertEqual(self.detect("main")["verdict"], "unknown")
        self.assertEqual(self.detect("dev")["verdict"], "push")

    def test_a_bare_push_trigger_deploying_is_every_push(self):
        self.write(".github/workflows/pages.yml", "on: push\njobs:\n  build:\n    steps:\n"
                   "      - uses: actions/deploy-pages@v4\n")
        r = self.detect()
        self.assertEqual(r["verdict"], "push")
        self.assertIn("uses actions/deploy-pages (line 5)", r["findings"][0]["what"])

    def test_a_deploy_command_in_a_multi_line_run(self):
        self.write(".github/workflows/ci.yml", "on:\n  push:\n    branches:\n      - main\njobs:\n  build:\n"
                   "    steps:\n      - name: up\n        run: |\n          make\n          npm publish\n")
        r = self.detect()
        self.assertEqual(r["verdict"], "push")
        self.assertIn("runs `npm publish` (line 9)", r["findings"][0]["what"])

    def test_tag_releases(self):
        self.write(".github/workflows/check.yml", CHECK_ON_PUSH)
        self.write(".github/workflows/dist.yaml", RELEASE_ON_TAGS)
        r = self.detect()
        self.assertEqual(r["verdict"], "tags")
        self.assertEqual(r["says"], "releases on tags")
        self.assertEqual(r["delivery"], {"unit": "run", "via": "merge"})
        kinds = [(f["kind"], f["file"], f["line"]) for f in r["findings"]]
        self.assertEqual(kinds, [("ci", ".github/workflows/check.yml", 2), ("tags", ".github/workflows/dist.yaml", 4)])
        self.assertIn("v*", r["findings"][1]["what"])
        self.assertEqual(r["read"], [".github/workflows/check.yml", ".github/workflows/dist.yaml"])

    def test_a_release_event(self):
        self.write(".github/workflows/pub.yml", "on:\n  release:\n    types: [published]\njobs:\n  up:\n"
                   "    steps:\n      - uses: pypa/gh-action-pypi-publish@release/v1\n")
        r = self.detect()
        self.assertEqual((r["verdict"], r["findings"][0]["line"]), ("tags", 2))

    def test_push_beats_tags(self):
        self.write(".github/workflows/dist.yml", RELEASE_ON_TAGS)
        self.write(".github/workflows/cd.yml", DEPLOY_ON_MAIN)
        self.assertEqual(self.detect()["verdict"], "push")

    def test_neither(self):
        self.write(".github/workflows/check.yml", CHECK_ON_PUSH)
        self.write(".github/workflows/manual.yml", "on: workflow_dispatch\njobs:\n  deploy:\n    environment: prod\n")
        r = self.detect()
        self.assertEqual(r["verdict"], "unknown")
        self.assertEqual(r["says"], "can't tell")
        self.assertEqual([f["kind"] for f in r["findings"]], ["ci"])
        self.assertIn("no workflow or job it read", r["reason"])

    def test_no_ci_at_all(self):
        r = self.detect()
        self.assertEqual((r["verdict"], r["reason"], r["read"]), ("unknown", "no CI file it knows", []))

    def test_tags_with_a_ci_it_does_not_read_is_cant_tell(self):
        self.write(".github/workflows/dist.yml", RELEASE_ON_TAGS)
        self.write(".circleci/config.yml", "version: 2.1\n")
        r = self.detect()
        self.assertEqual((r["verdict"], r["unread"]), ("unknown", [".circleci/config.yml"]))
        self.assertIn(".circleci/config.yml", r["reason"])

    def test_the_workflow_run_after_ci_on_the_target(self):
        self.write(".github/workflows/deploy.yml", "on:\n  workflow_run:\n    workflows: [CI]\n    types: [completed]\n"
                   "    branches: [main]\njobs:\n  go:\n    steps:\n      - run: echo\n")
        r = self.detect()
        self.assertEqual(r["verdict"], "push")
        self.assertIn("after CI on main", r["findings"][0]["what"])


class GitLabTest(Tmp):
    def test_default_branch_rule(self):
        self.write(".gitlab-ci.yml", "stages: [test, deploy]\n\ntest:\n  stage: test\n  script: make check\n\n"
                   "deploy:\n  stage: deploy\n  script:\n    - ./ship\n  rules:\n"
                   "    - if: '$CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH'\n")
        r = self.detect("main", "main")
        self.assertEqual(r["verdict"], "push")
        self.assertEqual([(f["kind"], f["line"]) for f in r["findings"]],
                         [("ci", 3), ("ci", 3), ("push", 12)])
        self.assertIn("job deploy", r["findings"][-1]["what"])
        self.assertEqual(self.detect("develop", "main")["verdict"], "unknown")

    def test_a_named_branch_and_a_regex(self):
        self.write(".gitlab-ci.yml", 'release:\n  environment: production\n  script: [echo]\n  rules:\n'
                   '    - if: $CI_COMMIT_REF_NAME == "trunk"\n')
        self.assertEqual(self.detect("trunk")["verdict"], "push")
        self.write(".gitlab-ci.yml", "up:\n  environment: prod\n  rules:\n    - if: $CI_COMMIT_BRANCH =~ /^rel-/\n")
        self.assertEqual(self.detect("rel-1")["verdict"], "push")
        self.assertEqual(self.detect("main")["verdict"], "unknown")

    def test_tags_by_rule_and_by_only(self):
        self.write(".gitlab-ci.yml", "publish:\n  stage: deploy\n  script: [twine upload dist/*]\n  rules:\n"
                   "    - if: $CI_COMMIT_TAG\n")
        r = self.detect()
        self.assertEqual((r["verdict"], r["findings"][0]["line"]), ("tags", 5))
        self.write(".gitlab-ci.yml", "pages:\n  script: [make site]\n  only:\n    - tags\n")
        self.assertEqual(self.detect()["verdict"], "tags")

    def test_only_refs_and_except(self):
        self.write(".gitlab-ci.yml", "deploy_prod:\n  script: [kubectl apply -f k8s/]\n  only:\n    refs:\n      - main\n")
        self.assertEqual(self.detect()["verdict"], "push")
        self.write(".gitlab-ci.yml", "deploy_prod:\n  script: [x]\n  except: [main]\n")
        r = self.detect()
        self.assertEqual(r["verdict"], "tags")             # no only: every pipeline but main's, tags included

    def test_manual_never_and_hidden_jobs_do_not_count(self):
        self.write(".gitlab-ci.yml", ".template: &t\n  environment: prod\n\ndeploy:\n  stage: deploy\n  when: manual\n"
                   "  script: [x]\n\nrollout:\n  environment: prod\n  rules:\n"
                   "    - if: $CI_COMMIT_BRANCH == \"main\"\n      when: never\n"
                   "    - if: $CI_PIPELINE_SOURCE == \"merge_request_event\"\n")
        r = self.detect()
        self.assertEqual((r["verdict"], r["findings"]), ("unknown", []))

    def test_a_job_without_rules_runs_on_every_pipeline(self):
        self.write(".gitlab-ci.yml", "variables:\n  A: b\ndeploy:\n  script:\n    - echo\n")
        self.assertEqual(self.detect()["verdict"], "push")


class OutlineTest(unittest.TestCase):
    """The tolerant YAML outline over the inputs CI files have that discipline's own YAML refuses."""

    def test_comments_quotes_and_flow_lists(self):
        n = delivery.outline("# top\n'on':   # why\n  push:\n    branches: [ main, \"a b\" , 'c#d' ]  # x\n")
        self.assertEqual(n.get("on").get("push").get("branches").strings(), ["main", "a b", "c#d"])
        self.assertEqual(n.get("on").line, 2)

    def test_a_flow_list_over_several_lines(self):
        n = delivery.outline("branches: [\n  main,\n  dev\n]\nnext: 1\n")
        self.assertEqual(n.get("branches").strings(), ["main", "dev"])
        self.assertEqual(n.get("next").line, 5)

    def test_block_scalars_and_list_items_with_mappings(self):
        n = delivery.outline("steps:\n  - name: a\n    run: |\n      one: two\n      - three\n  - >-\n    folded\n"
                             "  - uses: x@v1\n    with:\n      k: v\nafter: yes\n")
        items = n.get("steps").items
        self.assertEqual(items[0].get("run").value, "one: two\n- three")
        self.assertEqual(items[0].get("run").line, 3)
        self.assertEqual(items[1].value, "folded")
        self.assertEqual(items[2].get("with").get("k").value, "v")
        self.assertEqual((n.get("after").value, n.get("after").line), ("yes", 11))

    def test_a_list_at_its_keys_indentation_and_odd_lines(self):
        n = delivery.outline("---\nbranches:\n- main\n- 'dev'\nx: {a: 1}\n\tbad: tab\n   stray\n")
        self.assertEqual(n.get("branches").strings(), ["main", "dev"])
        self.assertEqual(n.get("x").value, "{a: 1}")

    def test_anything_it_is_given_gives_an_outline(self):
        # Fuzz: detection never raises on text it can't read (random lines of YAML punctuation).
        import random  # noqa: PLC0415
        rnd = random.Random(7)
        parts = ["a:", " b: c", "- ", "- d: e", "  ", "|", ">", "[", "]", "#", "'", '"', "\t", "on:", "push:", "{", ":"]
        for _ in range(400):
            text = "\n".join(" " * rnd.randrange(6) + "".join(rnd.choice(parts) for _ in range(rnd.randrange(5)))
                             for _ in range(rnd.randrange(12)))
            delivery.outline(text)
            delivery._github("w.yml", text, "main")
            delivery._gitlab(".gitlab-ci.yml", text, "main", "main")


class CommandTest(unittest.TestCase):
    """The command in a real git repository (E5): the target it picks and the JSON shape."""

    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, True)
        self.git("init", "-q", "-b", "trunk")
        (self.root / ".github" / "workflows").mkdir(parents=True)
        (self.root / ".github" / "workflows" / "cd.yml").write_text(DEPLOY_ON_MAIN.replace("[main]", "[trunk]"))

    def git(self, *args: str) -> None:
        subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True, env=clean_env())

    def run_cli(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([DISCIPLINE, "delivery", *args], cwd=self.root, capture_output=True, text=True, env=clean_env())

    def test_the_json_shape(self):
        r = self.run_cli("detect", "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        self.assertEqual(set(out), {"target", "verdict", "says", "reason", "findings", "read", "unread", "delivery", "question"})
        self.assertEqual(out["target"], "trunk")                     # the branch checked out
        self.assertEqual(out["verdict"], "push")
        self.assertEqual(set(out["findings"][0]), {"kind", "file", "line", "what"})
        self.assertIsInstance(out["findings"][0]["line"], int)

    def test_the_settings_target_then_the_flag(self):
        (self.root / ".claude" / "review").mkdir(parents=True)
        (self.root / ".claude" / "review" / "project.yaml").write_text("delivery:\n  target: prod\n")
        self.assertEqual(json.loads(self.run_cli("detect", "--json").stdout)["target"], "prod")
        out = json.loads(self.run_cli("detect", "--target", "trunk", "--json").stdout)
        self.assertEqual((out["target"], out["verdict"]), ("trunk", "push"))

    def test_the_text_names_file_and_line_and_the_question(self):
        out = self.run_cli("detect").stdout
        self.assertIn(".github/workflows/cd.yml:3: push:", out)
        self.assertIn("delivery: unit: proposal, via: pr", out)
        out = self.run_cli("detect", "--target", "other").stdout
        self.assertIn("can't tell", out)
        self.assertIn("ask: Does every commit on other reach users?", out)

    def test_a_bad_argument(self):
        self.assertEqual(self.run_cli("nope").returncode, 2)


class SkillsTest(unittest.TestCase):
    """Bootstrap and upgrade run the command, ask only when it can't tell, and name only what exists (E10)."""

    SKILLS = ("bootstrap", "upgrade")

    def text(self, name: str) -> str:
        return " ".join((PLUGIN / "skills" / name / "SKILL.md").read_text().split())

    def test_they_name_only_commands_subcommands_and_flags_that_exist(self):
        helps = {name: subprocess.run([DISCIPLINE, name, "--help"], capture_output=True, text=True).stdout
                 for name in cli.COMMANDS}
        detect_help = subprocess.run([DISCIPLINE, "delivery", "detect", "--help"], capture_output=True, text=True).stdout
        for name in self.SKILLS:
            text = self.text(name)
            for cmd in set(re.findall(r"`discipline ([a-z][\w-]*)", text)):
                self.assertIn(cmd, cli.COMMANDS, f"{name} names `discipline {cmd}`")
            for call in re.findall(r"`discipline delivery ([^`]*)`", text):
                words = call.split()
                self.assertEqual(words[0], "detect", call)
                for flag in (w for w in words if w.startswith("--")):
                    self.assertIn(flag, detect_help, f"{name}: `discipline delivery {call}`")
            self.assertIn("discipline delivery detect", text, name)
        self.assertIn("detect", helps["delivery"])

    def test_they_ask_the_question_and_give_each_answer_its_block(self):
        for name in self.SKILLS:
            text = self.text(name)
            self.assertIn('"Does every commit on <target> reach users?"', text, name)
            self.assertIn("can't tell", text, name)
            self.assertRegex(text, r"every commit ships: `unit: proposal`, `via: pr`", name)
            self.assertRegex(text, r"tags ship[^:]*: `unit: run`, `via: merge`", name)
            self.assertRegex(text, r"no answer: `unit: proposal`, `via: pr`, with a YAML comment", name)
            self.assertIn("only with the user's answer", text, name)

    def test_the_skills_blocks_are_the_commands(self):
        self.assertEqual(delivery.BLOCKS["push"], {"unit": "proposal", "via": "pr"})
        self.assertEqual(delivery.BLOCKS["tags"], {"unit": "run", "via": "merge"})
        self.assertEqual(delivery.NO_ANSWER, delivery.BLOCKS["push"])

    def test_upgrade_keeps_an_existing_block_and_phase_2_until_it_asks(self):
        text = self.text("upgrade")
        self.assertIn("has no `delivery:` block keeps phase 2's behaviour", text)
        self.assertIn("never change it unasked", text)


if __name__ == "__main__":
    unittest.main()
