"""workflows/build-loop.js end to end with scripted agents (tests/run_workflow.js): what it builds,
verifies, lists, reviews and commits, and where it stops."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
SCRIPT = str(PLUGIN / "workflows" / "build-loop.js")
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_prompt import command_of, follow  # noqa: E402
from test_tasks import PROPOSAL, TaskRepo  # noqa: E402
from test_proposals import FILLED as PROPOSAL_TEXT  # noqa: E402
from test_team import Repo  # noqa: E402


class LoopRepo(TaskRepo):
    """The fixtures' tasks (`task`) and a plan's settings as a repository. The agents' prompts are built from
    it by `discipline prompt` (task harness-independence/01 moved them out of build-loop.js), so the
    assertions on their text follow it there (tests/test_prompt.py `follow`)."""

    TASKS = ("invoicing/01", "invoicing/02", "payments/01", "payments/02", "pages/01")

    def __init__(self, settings: dict) -> None:
        super().__init__()
        for name in ("payments", "pages"):
            self.write(f"docs/proposals/{name}.md", PROPOSAL.format(status="accepted").replace("Invoicing", name.title()))
        for tid in self.TASKS:
            name, n = tid.split("/")
            path = self.ok("tasks", "new", f"Title of {tid}", "--proposal", name, "--owns", f"src/{n}/").strip()
            self.write(path, (self.root / path).read_text() + f"\nBuild {tid}.\n")
        project = self.read_config("project")
        project.update({k: settings[k] for k in ("gate", "affectedGate", "smoke", "fixGate", "targetedChecks") if k in settings})
        self.write_config("project", project)


def rendered(out: dict, label: str, settings: dict | None = None) -> str:
    """The prompt the agent of step `label` acts on: its `discipline prompt` command, in a repository with the
    fixtures' tasks and `settings` (a plan's; `plan`'s by default)."""
    repo = LoopRepo(settings if settings is not None else plan([])["settings"])
    try:
        return follow(out["prompts"], label, repo)
    finally:
        repo.close()


def task(tid: str, units=("billing",)) -> dict:
    return {"id": tid, "title": f"Title of {tid}", "file": f"docs/tasks/{tid}.md", "proposal": "docs/proposals/invoicing.md",
            "owns": [f"src/{tid.split('/')[1]}/"], "units": list(units), "brief": f"## Brief\nBuild {tid}.\n"}


def plan(selected, by="agent", answered=0, ok=True, waiting=(), push=None) -> dict:
    commits = {"by": by, "granularity": "task", **({"push": push} if push else {})}
    return {"selected": selected, "waiting": list(waiting), "blocked": [], "reviewPending": [], "done": 0,
            "assumptions": {"open": 0, "blocking": 0, "answered": answered, "discuss": 0, "unclear": 0},
            "settings": {"build": {"concurrency": 1, "maxTasks": 8}, "commits": commits,
                         "gate": "make check", "fixGate": "make lint", "targetedChecks": "one test module"},
            "quota": {"ok": ok}}


OK = {"ok": True, "output": "fine"}


def built_json(tid: str, units: list, lines: int) -> dict:
    """A passing `tasks built --json` step: its last line is the task as JSON, with its units and changed lines."""
    return {"ok": True, "output": "the affected gate passed\n" + json.dumps({"id": tid, "units": units, "lines": lines})}
BUILT = {"finished": True, "assumptions": [], "summary": "built it, with tests", "problems": []}
CLEAN_REVIEW = {"reviewed": ["billing"], "failedUnits": [], "stoppedForQuota": False}


class BuildLoopTest(unittest.TestCase):
    def run_loop(self, responses: dict, args=None, workflows=None) -> dict:
        stdin = json.dumps({"script": SCRIPT, "args": args or {}, "responses": responses,
                            "workflows": workflows if workflows is not None else {"discipline:review-loop": CLEAN_REVIEW}})
        out = subprocess.run(["node", str(PLUGIN / "tests" / "run_workflow.js")], input=stdin, capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def happy(self, t="invoicing/01", **over) -> dict:
        base = {"plan:1": plan([task(t)]), f"prepare:{t}": {"ok": True, "path": "/repo"}, f"build:{t}": BUILT,
                f"integrate:{t}": OK, f"built:{t}": OK, "commit:1": OK, "plan:2": plan([])}
        base.update(over)
        return base

    def test_a_task_is_built_verified_listed_reviewed_and_committed(self):
        a = {"question": "Gaps in numbers?", "options": ["Allow", "No gaps"], "where": "src/01/n.py", "context": "spec silent"}
        out = self.run_loop(self.happy(**{"build:invoicing/01": {**BUILT, "assumptions": [a]},
                                          "assumptions:invoicing/01": OK}))
        r = out["result"]
        self.assertEqual((r["built"], r["committed"], r["assumptions"], r["stopped"]),
                         (["invoicing/01"], ["invoicing/01"], 1, "nothing left to build"))
        self.assertEqual(out["types"]["build:invoicing/01"], "discipline:builder")
        # The builder runs `discipline prompt builder` first and follows what it prints (task harness-independence/01):
        # its brief, its paths and its fast gate are in that.
        self.assertEqual(command_of(out["prompts"]["build:invoicing/01"]), ["builder", "invoicing/01"])
        brief = rendered(out, "build:invoicing/01")
        self.assertIn("Build invoicing/01.", brief)
        self.assertIn("It owns: src/01/", brief)
        self.assertIn("make lint", brief)
        self.assertIn("discipline build prepare invoicing/01`", out["prompts"]["prepare:invoicing/01"])
        self.assertNotIn("--worktree", out["prompts"]["prepare:invoicing/01"])
        listed = out["prompts"]["assumptions:invoicing/01"]
        self.assertIn('"task":"invoicing/01"', listed)
        self.assertIn('"proposal":"docs/proposals/invoicing.md"', listed)
        self.assertIn("tasks built invoicing/01 --strict", out["prompts"]["built:invoicing/01"])
        # Regression: the gate outlasted the runner's default shell timeout, the command went to the
        # background, and a passed verification was reported as failed.
        for label in ("built:invoicing/01", "commit:1"):
            self.assertIn("600000 ms), never in the background", out["prompts"][label], label)
        self.assertEqual(out["calls"], [{"name": "discipline:review-loop", "args": {"units": ["billing"]}}])
        self.assertIn("build commit invoicing/01", out["prompts"]["commit:1"])

    def test_new_files_the_commit_left_out_are_logged_and_in_the_results(self):
        line = "left out, new files outside the tasks' paths and the records: notes/inbox.md"
        out = self.run_loop(self.happy(**{"commit:1": {"ok": True, "output": f"committed abc123: invoicing/01\n{line}\n"}}))
        self.assertEqual(out["result"]["committed"], ["invoicing/01"])
        self.assertEqual(out["result"]["leftOut"], [line])
        self.assertIn(line, out["logs"])
        self.assertNotIn("leftOut", self.run_loop(self.happy())["result"])  # nothing left out: nothing said

    def test_when_agents_push_each_commit_is_pushed(self):
        """docs/proposals/gate-speed.md §3.6: `commits.push` agent runs `build push` after each commit."""
        out = self.run_loop(self.happy(**{"plan:1": plan([task("invoicing/01")], push="agent"), "push:1": OK}))
        r = out["result"]
        self.assertEqual((r["committed"], r["pushed"], r["stopped"]), (["invoicing/01"], ["invoicing/01"], "nothing left to build"))
        self.assertIn("run exactly `discipline build push`", out["prompts"]["push:1"])
        for settings in ({}, {"push": "user"}):  # the user pushes (the default): the loop never does
            out = self.run_loop(self.happy(**{"plan:1": plan([task("invoicing/01")], **settings)}))
            self.assertNotIn("push:1", out["prompts"])
            self.assertNotIn("pushed", out["result"])

    def test_a_failed_push_is_reported_and_stops_the_loop_and_the_commit_stays(self):
        refused = {"ok": False, "output": "not pushed: main is the default branch, and `commits.pushDefault` is not true"}
        out = self.run_loop(self.happy(**{"plan:1": plan([task("invoicing/01")], push="agent"), "push:1": refused,
                                          "plan:2": plan([task("invoicing/02")], push="agent")}))
        r = out["result"]
        self.assertEqual(r["committed"], ["invoicing/01"])
        self.assertNotIn("pushed", r)
        self.assertIn("the push failed after committing invoicing/01: the commit stays", r["stopped"])
        # Review finding review-loop#1: no advice to push by hand around a refusal the tool made on purpose (§3.6).
        self.assertIn("see failures for why. A person decides whether to push it: never with --force, and not to "
                      "the default branch unless commits.pushDefault allows it", r["stopped"])
        self.assertNotIn("push it by hand", r["stopped"])
        self.assertIn("committed, not pushed: not pushed: main is the default branch", r["failures"][0]["why"])
        self.assertNotIn("plan:2", out["prompts"])  # nothing more is built
        out = self.run_loop(self.happy(**{"plan:1": plan([task("invoicing/01")], push="agent"), "push:1": None}))
        self.assertIn("the push failed", out["result"]["stopped"])  # a step that returned nothing is a failure too

    def test_every_run_ends_by_logging_itself_with_build_record(self):
        fail = {"ok": False, "output": "code changed without a test"}
        responses = self.happy(**{"plan:1": {**plan([task("invoicing/01")]), "now": 1765211000123},
                                  "built:invoicing/01": fail, "resume:invoicing/01": OK, "repair:invoicing/01": BUILT,
                                  "built-again:invoicing/01": OK, "commit:1": None})
        out = self.run_loop(responses)
        run = out["result"]["run"]
        self.assertEqual({k: run[k] for k in ("started", "tasks", "repairs")}, {"started": 1765211000123, "tasks": ["invoicing/01"], "repairs": 1})
        self.assertEqual(run["agents"], len(out["prompts"]))  # every agent the run spawned, the record step included
        self.assertEqual(run["flakes"], [{"step": "commit:1"}])  # a step whose agent returned nothing
        prompt = out["prompts"]["record"]
        self.assertIn("discipline build record .claude/build/run.json && rm .claude/build/run.json", prompt)
        # The record gets the run and its agent steps (docs/SPEC.md §6.1, task harness-independence/02).
        self.assertEqual(json.loads(prompt.rsplit("\n", 1)[1]), {**run, "steps": out["result"]["steps"]})
        # A run that stops at once is logged too, without a start when no plan came back.
        out = self.run_loop({})
        self.assertEqual(out["result"]["run"], {"started": None, "agents": 2, "tasks": [], "repairs": 0, "flakes": [{"step": "plan:1"}]})
        self.assertIn("build record", out["prompts"]["record"])

    def test_every_agent_step_is_recorded_with_its_role_model_hash_inputs_and_result(self):
        """Task harness-independence/02 (docs/SPEC.md §6.1): one step per spawned agent, the record step aside,
        with what it was given, what ran it, what it returned and how long it took; tokens and cost unknown."""
        digest = "ab" * 32
        fail = {"ok": False, "output": "code changed without a test"}
        out = self.run_loop(self.happy(**{"plan:1": {**plan([task("invoicing/01")]), "now": 1765211000123},
                                          "build:invoicing/01": {**BUILT, "promptHash": f'"hash": "{digest}"'},
                                          "built:invoicing/01": fail, "resume:invoicing/01": OK,
                                          "repair:invoicing/01": {**BUILT, "finished": False, "promptHash": "not one"},
                                          "release:invoicing/01": None}))
        steps, run = out["result"]["steps"], out["result"]["run"]
        self.assertEqual(sorted(s["label"] for s in steps), sorted(p for p in out["prompts"] if p != "record"))
        self.assertEqual(len(steps), run["agents"] - 1)  # the record step writes the others
        by = {s["label"]: s for s in steps}
        self.assertEqual({k: by["build:invoicing/01"][k] for k in ("role", "model", "promptHash", "inputs", "result")},
                         {"role": "builder", "model": "default", "promptHash": digest, "inputs": {"task": "invoicing/01"},
                          "result": "finished"})
        repair = by["repair:invoicing/01"]
        self.assertEqual((repair["role"], repair["result"], repair["promptHash"]), ("repairer", "unfinished", None))
        self.assertEqual(repair["inputs"], {"task": "invoicing/01", "input": ".claude/build/prompts/repair-invoicing-01.json"})
        self.assertEqual({k: by["plan:1"][k] for k in ("role", "promptHash", "inputs", "result")},
                         {"role": "command", "promptHash": None, "inputs": {}, "result": "ok"})
        self.assertEqual(by["built:invoicing/01"]["result"], "not-ok")
        # A step whose agent returned nothing is `failed`, and still a flake.
        self.assertEqual((by["release:invoicing/01"]["role"], by["release:invoicing/01"]["result"]), ("command", "failed"))
        self.assertEqual(run["flakes"], [{"step": "release:invoicing/01"}])
        for s in steps:
            self.assertEqual((s["tokens"], s["cost"], s["billing"]), (None, None, "unknown"), s["label"])
            # The workflow runtime gives a script no clock (Date throws there, and in tests/run_workflow.js), so
            # the workflow leaves times to the CLI: the run's start, and seconds unknown (docs/SPEC.md §6.1,
            # docs/assumptions/harness-independence.md; this replaced a Date.now() timing that crashed the loop).
            self.assertEqual((s["started"], s["seconds"]), (None, None), s["label"])
        # What the workflow sends, the real record command takes: each step a line of its own (round trip).
        repo = LoopRepo(plan([])["settings"])
        try:
            repo.write(".claude/build/run.json", out["prompts"]["record"].rsplit("\n", 1)[1])
            logged = json.loads(repo.ok("build", "record", ".claude/build/run.json"))
            self.assertEqual((logged["logged"], logged["stepsLogged"]), (True, len(steps)))
            lines = [json.loads(x) for x in (repo.root / ".claude/review/runs.jsonl").read_text().splitlines()]
            self.assertEqual([x["label"] for x in lines if x.get("kind") == "step"], [s["label"] for s in steps])
            self.assertEqual({x["run"] for x in lines}, {logged["run"]})
        finally:
            repo.close()

    def test_the_hash_an_agent_is_told_to_return_is_its_prompt_s(self):
        """The command the builder is given for `promptHash` prints the `hash` of `discipline prompt --json`, the
        SHA-256 of the very prompt it follows, and nothing of the prompt itself."""
        import hashlib
        import re
        import shlex
        from test_team import DISCIPLINE, clean_env
        out = self.run_loop(self.happy())
        text = out["prompts"]["build:invoicing/01"]
        command = re.search(r"`(discipline prompt [^`]+ --json \| grep -o '[^']+')`", text).group(1)
        repo = LoopRepo(plan([])["settings"])
        try:
            plain = follow(out["prompts"], "build:invoicing/01", repo)
            shell = subprocess.run(shlex.quote(DISCIPLINE) + command[len("discipline"):], shell=True, cwd=repo.root,
                                   capture_output=True, text=True, env=clean_env())
            self.assertEqual(shell.returncode, 0, shell.stderr)
            self.assertEqual(shell.stdout.strip(), f'"hash": "{hashlib.sha256(plain.rstrip(chr(10)).encode()).hexdigest()}"')
        finally:
            repo.close()

    def test_the_hash_is_taken_before_the_builder_changes_the_task_file_its_brief_holds(self):
        """Review finding review-loop#1 (docs/decisions/2026-12-28-each-agent-returns-the-hash-of-its-own-prompt.md):
        the builder's brief holds its task file, which it then edits (its Built section), so the prompt tells it
        to take the hash right after reading the brief, before changing any file. Followed in that order, the
        hash is the prompt's it was given; taken after the edit, it is not."""
        import hashlib
        import re
        import shlex
        from test_team import DISCIPLINE, clean_env
        out = self.run_loop(self.happy())
        text = out["prompts"]["build:invoicing/01"]
        m = re.search(r"Right after you read the brief, before you change any file, run `(discipline prompt [^`]+ --json \| grep -o '[^']+')`", text)
        self.assertIsNotNone(m, text)
        command = shlex.quote(DISCIPLINE) + m.group(1)[len("discipline"):]
        repo = LoopRepo(plan([])["settings"])
        try:
            plain = follow(out["prompts"], "build:invoicing/01", repo)
            given = f'"hash": "{hashlib.sha256(plain.rstrip(chr(10)).encode()).hexdigest()}"'
            hashed = lambda: subprocess.run(command, shell=True, cwd=repo.root, capture_output=True, text=True, env=clean_env()).stdout.strip()
            self.assertEqual(hashed(), given)  # taken when the brief is read
            task = next((repo.root / "docs/tasks/invoicing").glob("01-*.md"))
            task.write_text(task.read_text() + "\n## Built\n\nThe numbers.\n")
            self.assertNotEqual(hashed(), given)  # taken after the work: a prompt nobody was given
        finally:
            repo.close()

    def test_a_failed_verification_gets_one_repair(self):
        fail = {"ok": False, "output": "code changed without a test"}
        out = self.run_loop(self.happy(**{"built:invoicing/01": fail, "resume:invoicing/01": OK, "repair:invoicing/01": BUILT,
                                          "built-again:invoicing/01": OK}))
        self.assertEqual(out["result"]["built"], ["invoicing/01"])
        # What failed reaches the repairer's prompt through the file the resume step writes (harness-independence/01).
        self.assertEqual(command_of(out["prompts"]["repair:invoicing/01"]),
                         ["repairer", "invoicing/01", "--input", ".claude/build/prompts/repair-invoicing-01.json"])
        self.assertEqual(json.loads(out["prompts"]["resume:invoicing/01"].rsplit("\n", 1)[1]), {"fixing": "code changed without a test"})
        self.assertIn("code changed without a test", rendered(out, "repair:invoicing/01"))
        self.assertEqual(out["types"]["repair:invoicing/01"], "discipline:builder")
        # integrate removed the task file: the repair is confined to the task again, and it is cleared after
        self.assertIn("discipline build prepare invoicing/01 --resume`", out["prompts"]["resume:invoicing/01"])
        self.assertIn("build integrate invoicing/01 && discipline tasks built invoicing/01 --strict", out["prompts"]["built-again:invoicing/01"])

    def test_a_repair_that_cannot_be_confined_does_not_run(self):
        fail = {"ok": False, "output": "code changed without a test"}
        out = self.run_loop(self.happy(**{"built:invoicing/01": fail, "resume:invoicing/01": {"ok": False, "output": "not building"}}))
        self.assertNotIn("repair:invoicing/01", out["prompts"])
        self.assertIn("could not confine the repair", out["result"]["failures"][0]["why"])

    def test_a_builder_that_did_not_finish_goes_to_the_repair_with_its_problems(self):
        unfinished = {**BUILT, "finished": False, "problems": ["the export endpoint is not written"]}
        out = self.run_loop(self.happy(**{"build:invoicing/01": unfinished, "resume:invoicing/01": OK,
                                          "repair:invoicing/01": BUILT, "built-again:invoicing/01": OK}))
        self.assertNotIn("built:invoicing/01", out["prompts"])  # not verified as if it were finished
        self.assertIn("the export endpoint is not written", rendered(out, "repair:invoicing/01"))
        r = out["result"]
        self.assertEqual((r["built"], r["committed"]), (["invoicing/01"], ["invoicing/01"]))
        self.assertEqual(r["problems"], [{"id": "invoicing/01", "finished": False, "problems": ["the export endpoint is not written"]}])
        out = self.run_loop(self.happy(**{"build:invoicing/01": unfinished, "resume:invoicing/01": OK,
                                          "repair:invoicing/01": {**unfinished, "problems": ["still not written"]}}))
        r = out["result"]
        self.assertEqual((r["built"], r["committed"]), ([], []))
        self.assertNotIn("built-again:invoicing/01", out["prompts"])
        self.assertIn("still not written", r["failures"][0]["why"])
        self.assertIn("failed verification and stays building", r["stopped"])
        # the task file the resume wrote is cleared, so a builder used by hand later isn't confined to the task
        self.assertIn("discipline build integrate invoicing/01`", out["prompts"]["release:invoicing/01"])

    def test_a_repair_that_returns_nothing_clears_the_task_file_too(self):
        fail = {"ok": False, "output": "code changed without a test"}
        out = self.run_loop(self.happy(**{"built:invoicing/01": fail, "resume:invoicing/01": OK, "repair:invoicing/01": None}))
        self.assertNotIn("built-again:invoicing/01", out["prompts"])
        self.assertIn("discipline build integrate invoicing/01`", out["prompts"]["release:invoicing/01"])
        self.assertIn("code changed without a test", out["result"]["failures"][0]["why"])
        # a repair that could not be confined wrote no task file: nothing to clear
        out = self.run_loop(self.happy(**{"built:invoicing/01": fail, "resume:invoicing/01": {"ok": False, "output": "x"}}))
        self.assertNotIn("release:invoicing/01", out["prompts"])

    # docs/proposals/tasks-cover-their-files.md §3.6 (task 04): a builder or repairer that can't finish inside the
    # task's paths names them (`needsPaths`); the loop widens them once and builds the task once more.
    NEEDS = [{"path": "tests/test_init.py", "why": "pins the old template"}, {"path": "README.md", "why": "links the renamed file"}]
    FAIL = {"ok": False, "output": "tests/test_init.py fails: it pins the old template"}

    def test_a_repair_reporting_needs_paths_leads_to_a_widening_and_a_second_build(self):
        stuck = {**BUILT, "finished": False, "problems": ["tests/test_init.py pins the old template"], "needsPaths": self.NEEDS}
        out = self.run_loop(self.happy(**{"built:invoicing/01": self.FAIL, "resume:invoicing/01": OK, "repair:invoicing/01": stuck,
                                          "widen:invoicing/01": OK, "resume-widened:invoicing/01": OK,
                                          "rebuild:invoicing/01": BUILT, "built-widened:invoicing/01": OK}))
        r, p = out["result"], out["prompts"]
        self.assertEqual((r["built"], r["committed"], r["stopped"]), (["invoicing/01"], ["invoicing/01"], "nothing left to build"))
        self.assertEqual(r["widened"], [{"id": "invoicing/01", "paths": ["tests/test_init.py", "README.md"]}])
        self.assertEqual(r["run"]["repairs"], 2)  # the repair, and the build after the widening
        self.assertIn("run exactly `discipline build widen invoicing/01 --why='tests/test_init.py: pins the old template; "
                      "README.md: links the renamed file' -- tests/test_init.py README.md`", p["widen:invoicing/01"])
        self.assertIn("discipline build prepare invoicing/01 --resume`", p["resume-widened:invoicing/01"])
        self.assertEqual(json.loads(p["resume-widened:invoicing/01"].rsplit("\n", 1)[1]),
                         {"fixing": "- tests/test_init.py pins the old template", "widened": self.NEEDS})
        self.assertEqual(command_of(p["rebuild:invoicing/01"]),
                         ["repairer", "invoicing/01", "--input", ".claude/build/prompts/rebuild-invoicing-01.json"])
        self.assertEqual(out["types"]["rebuild:invoicing/01"], "discipline:builder")
        self.assertIn("The loop widened the task's paths for what could not be done inside them: tests/test_init.py (pins the "
                      "old template); README.md (links the renamed file).", rendered(out, "rebuild:invoicing/01"))
        self.assertIn("build integrate invoicing/01 && discipline tasks built invoicing/01 --strict", p["built-widened:invoicing/01"])
        self.assertNotIn("built-again:invoicing/01", p)  # the repair asked for paths: it isn't verified as if finished
        self.assertNotIn("release:invoicing/01", p)  # the resume after the widening writes the task file again
        self.assertTrue(any("widened by tests/test_init.py, README.md" in line for line in out["logs"]))
        by = {s["label"]: s for s in r["steps"]}
        self.assertEqual((by["rebuild:invoicing/01"]["role"], by["rebuild:invoicing/01"]["result"]), ("repairer", "finished"))

    def test_a_builder_reporting_needs_paths_is_widened_and_built_once_more(self):
        stuck = {**BUILT, "finished": False, "problems": [], "needsPaths": self.NEEDS[:1]}
        out = self.run_loop(self.happy(**{"build:invoicing/01": stuck, "widen:invoicing/01": OK, "resume-widened:invoicing/01": OK,
                                          "rebuild:invoicing/01": BUILT, "built-widened:invoicing/01": OK}))
        r, p = out["result"], out["prompts"]
        self.assertEqual((r["built"], r["committed"]), (["invoicing/01"], ["invoicing/01"]))
        self.assertNotIn("built:invoicing/01", p)  # not verified as if it were finished
        self.assertNotIn("repair:invoicing/01", p)
        self.assertEqual(json.loads(p["resume-widened:invoicing/01"].rsplit("\n", 1)[1]),
                         {"fixing": "- (nothing else reported)", "widened": self.NEEDS[:1]})
        # the build after the widening fails verification: it still gets the one repair
        out = self.run_loop(self.happy(**{"build:invoicing/01": stuck, "widen:invoicing/01": OK, "resume-widened:invoicing/01": OK,
                                          "rebuild:invoicing/01": BUILT, "built-widened:invoicing/01": self.FAIL,
                                          "resume:invoicing/01": OK, "repair:invoicing/01": BUILT, "built-again:invoicing/01": OK}))
        self.assertEqual(out["result"]["committed"], ["invoicing/01"])
        self.assertIn("pins the old template", rendered(out, "repair:invoicing/01"))

    def test_paths_that_look_like_options_are_passed_after_a_double_dash(self):
        # a reported path such as `--help` would otherwise be read as `build widen`'s own flag (usage, exit 0)
        stuck = {**BUILT, "finished": False, "needsPaths": [{"path": "--help", "why": "x"}, {"path": "-h", "why": "y"}]}
        out = self.run_loop(self.happy(**{"build:invoicing/01": stuck, "widen:invoicing/01": {"ok": False, "output": "not a repository path"}}))
        self.assertIn("run exactly `discipline build widen invoicing/01 --why='--help: x; -h: y' -- --help -h`",
                      out["prompts"]["widen:invoicing/01"])
        self.assertIn("could not widen its paths", out["result"]["stopped"])

    def test_a_reason_starting_with_dash_h_is_one_token(self):
        # the reason starts with the first path: `--why '-h: y'` would read `-h: y` as the help option (exit 2)
        stuck = {**BUILT, "finished": False, "needsPaths": [{"path": "-h", "why": "y"}, {"path": "--help", "why": "x"}]}
        out = self.run_loop(self.happy(**{"build:invoicing/01": stuck, "widen:invoicing/01": {"ok": False, "output": "not a repository path"}}))
        self.assertIn("run exactly `discipline build widen invoicing/01 --why='-h: y; --help: x' -- -h --help`",
                      out["prompts"]["widen:invoicing/01"])
        self.assertIn("could not widen its paths", out["result"]["stopped"])

    def test_a_failed_resume_after_the_widening_stops_without_a_rebuild(self):
        stuck = {**BUILT, "finished": False, "needsPaths": self.NEEDS[:1]}
        out = self.run_loop(self.happy(**{"build:invoicing/01": stuck, "widen:invoicing/01": OK,
                                          "resume-widened:invoicing/01": {"ok": False, "output": "another task file is in place"}}))
        r, p = out["result"], out["prompts"]
        self.assertEqual((r["built"], r["committed"]), ([], []))
        self.assertNotIn("rebuild:invoicing/01", p)
        self.assertNotIn("release-widened:invoicing/01", p)  # the resume wrote no task file: nothing to clear
        self.assertIn("could not confine the build after widening to the task: another task file is in place", r["failures"][0]["why"])
        self.assertIn("failed verification and stays building", r["stopped"])

    def test_a_rebuild_that_returns_nothing_clears_its_task_file_and_stops(self):
        stuck = {**BUILT, "finished": False, "needsPaths": self.NEEDS[:1]}
        out = self.run_loop(self.happy(**{"build:invoicing/01": stuck, "widen:invoicing/01": OK, "resume-widened:invoicing/01": OK,
                                          "rebuild:invoicing/01": None, "release-widened:invoicing/01": OK}))
        r, p = out["result"], out["prompts"]
        self.assertEqual((r["built"], r["committed"]), ([], []))
        self.assertIn("discipline build integrate invoicing/01`", p["release-widened:invoicing/01"])
        self.assertNotIn("built-widened:invoicing/01", p)
        self.assertNotIn("repair:invoicing/01", p)
        self.assertIn("the build after widening its paths failed", r["failures"][0]["why"])
        self.assertIn("failed verification and stays building", r["stopped"])

    def test_an_unfinished_rebuild_gets_the_one_repair(self):
        stuck = {**BUILT, "finished": False, "needsPaths": self.NEEDS[:1]}
        unfinished = {**BUILT, "finished": False, "problems": ["the README link is still broken"]}
        out = self.run_loop(self.happy(**{"build:invoicing/01": stuck, "widen:invoicing/01": OK, "resume-widened:invoicing/01": OK,
                                          "rebuild:invoicing/01": unfinished, "resume:invoicing/01": OK,
                                          "repair:invoicing/01": BUILT, "built-again:invoicing/01": OK}))
        r, p = out["result"], out["prompts"]
        self.assertEqual((r["built"], r["committed"]), (["invoicing/01"], ["invoicing/01"]))
        self.assertNotIn("built-widened:invoicing/01", p)  # not verified as if it were finished
        self.assertNotIn("release-widened:invoicing/01", p)  # the repair's resume writes the task file again
        self.assertIn("The build after widening its paths stopped before finishing", rendered(out, "repair:invoicing/01"))
        self.assertIn("the README link is still broken", rendered(out, "repair:invoicing/01"))
        self.assertIn("built-again:invoicing/01", p)
        self.assertEqual(r["run"]["repairs"], 2)

    def test_a_second_request_for_paths_stops_the_loop(self):
        stuck = {**BUILT, "finished": False, "needsPaths": self.NEEDS[:1]}
        again = {**BUILT, "finished": False, "needsPaths": [{"path": "src/other.py", "why": "imports it too"}]}
        out = self.run_loop(self.happy(**{"build:invoicing/01": stuck, "widen:invoicing/01": OK, "resume-widened:invoicing/01": OK,
                                          "rebuild:invoicing/01": again, "release-widened:invoicing/01": OK,
                                          "plan:2": plan([task("invoicing/02")])}))
        r, p = out["result"], out["prompts"]
        self.assertEqual((r["built"], r["committed"]), ([], []))
        self.assertIn("invoicing/01 asked to widen its paths a second time (src/other.py): one widening per task; a person "
                      "decides", r["stopped"])
        self.assertIn("asked to widen its paths a second time", r["failures"][0]["why"])
        self.assertEqual(sum(1 for label in p if label.startswith("widen:")), 1)  # the command runs once
        self.assertIn("discipline build integrate invoicing/01`", p["release-widened:invoicing/01"])
        self.assertNotIn("built-widened:invoicing/01", p)
        self.assertNotIn("prepare:invoicing/02", p)  # the loop stopped
        self.assertNotIn("commit:1", p)

    def test_a_refused_widening_stops_the_loop_with_the_reason(self):
        refused = {"ok": False, "output": "invoicing/01's paths are not widened: tests/test_init.py: invoicing/02, which is building, owns tests/"}
        stuck = {**BUILT, "finished": False, "needsPaths": self.NEEDS[:1]}
        out = self.run_loop(self.happy(**{"built:invoicing/01": self.FAIL, "resume:invoicing/01": OK, "repair:invoicing/01": stuck,
                                          "widen:invoicing/01": refused, "release:invoicing/01": OK}))
        r, p = out["result"], out["prompts"]
        self.assertEqual((r["built"], r["committed"]), ([], []))
        self.assertIn("invoicing/01 could not widen its paths", r["stopped"])
        self.assertIn("invoicing/02, which is building, owns tests/", r["stopped"])
        self.assertIn("its paths could not be widened by tests/test_init.py", r["failures"][0]["why"])
        self.assertNotIn("resume-widened:invoicing/01", p)
        self.assertNotIn("widened", r)
        # the repair's task file is cleared: nothing integrates after it
        self.assertIn("discipline build integrate invoicing/01`", p["release:invoicing/01"])
        # a builder's refused request: its work was integrated already, no task file to clear
        out = self.run_loop(self.happy(**{"build:invoicing/01": stuck, "widen:invoicing/01": refused}))
        self.assertNotIn("release:invoicing/01", out["prompts"])
        self.assertIn("could not widen its paths", out["result"]["stopped"])

    def test_the_builder_and_repairer_results_have_needs_paths_and_the_batch_repairer_s_not(self):
        out = self.run_loop(self.happy(**{"built:invoicing/01": self.FAIL, "resume:invoicing/01": OK, "repair:invoicing/01": BUILT,
                                          "built-again:invoicing/01": OK}))
        for label in ("build:invoicing/01", "repair:invoicing/01"):
            needs = out["schemas"][label]["properties"]["needsPaths"]
            self.assertEqual((needs["type"], needs["items"]["required"]), ("array", ["path", "why"]), label)
            self.assertNotIn("needsPaths", out["schemas"][label]["required"])  # optional: most builds need none
        fixed = {**BUILT, "assumptions": []}
        out = self.run_loop(self.batch_of_two(**{"commit:3": self.GATE_FAILED, "confine:3": OK, "batch-repair:3": fixed,
                                                 "unconfine:3": OK, "commit-again:3": OK}))
        self.assertNotIn("needsPaths", out["schemas"]["batch-repair:3"]["properties"])

    def test_the_review_covers_the_units_the_task_changed_and_the_commit_needs_them_reviewed(self):
        recorded = {"ok": True, "output": 'built\n' + json.dumps({"id": "invoicing/01", "units": ["billing", "docs"]})}
        out = self.run_loop(self.happy(**{"built:invoicing/01": recorded}))
        self.assertIn("tasks built invoicing/01 --strict --json", out["prompts"]["built:invoicing/01"])
        self.assertEqual(out["calls"], [{"name": "discipline:review-loop", "args": {"units": ["billing", "docs"]}}])
        self.assertIn("build commit invoicing/01 --reviewed", out["prompts"]["commit:1"])
        out = self.run_loop(self.happy(), {"review": False})
        self.assertNotIn("--reviewed", out["prompts"]["commit:1"])

    def test_a_task_that_changed_no_reviewed_unit_starts_no_review_and_is_committed(self):
        # 0.7.1: a task that changed only files no unit reviews (generated code globalExclude leaves out,
        # docs) has no units; a review loop without units would review every stale unit of the repository.
        recorded = {"ok": True, "output": 'built\n' + json.dumps({"id": "invoicing/01", "units": []})}
        out = self.run_loop(self.happy(**{"built:invoicing/01": recorded}))
        self.assertEqual(out["calls"], [])
        self.assertIn("build commit invoicing/01 --reviewed", out["prompts"]["commit:1"])
        self.assertEqual(out["result"]["committed"], ["invoicing/01"])

    def test_a_task_that_fails_twice_stays_building_and_the_loop_stops(self):
        fail = {"ok": False, "output": "the gate fails"}
        out = self.run_loop(self.happy(**{"built:invoicing/01": fail, "resume:invoicing/01": OK, "repair:invoicing/01": BUILT,
                                          "built-again:invoicing/01": fail}))
        r = out["result"]
        self.assertEqual((r["built"], r["committed"]), ([], []))
        self.assertIn("failed verification and stays building", r["stopped"])
        self.assertEqual(out["calls"], [])  # nothing to review
        self.assertNotIn("commit:1", out["prompts"])

    def test_a_blocking_question_builds_nothing_and_lists_it(self):
        q = {"question": "Delete sent invoices?", "options": ["Void only", "Delete"]}
        out = self.run_loop(self.happy(**{"build:invoicing/01": {**BUILT, "finished": False, "blocking": q},
                                          "assumptions:invoicing/01": OK}))
        self.assertIn('"blocking":true', out["prompts"]["assumptions:invoicing/01"])
        self.assertIn("tasks set invoicing/01 ready", out["prompts"]["integrate:invoicing/01"])
        self.assertEqual(out["result"]["built"], [])
        self.assertNotIn("built:invoicing/01", out["prompts"])

    def test_when_the_user_commits_the_loop_does_not(self):
        out = self.run_loop(self.happy(**{"plan:1": plan([task("invoicing/01")], by="user")}))
        self.assertEqual(out["result"]["committed"], [])
        self.assertNotIn("commit:1", out["prompts"])

    def test_an_incomplete_review_means_no_commit(self):
        out = self.run_loop(self.happy(), workflows={"discipline:review-loop": {**CLEAN_REVIEW, "failedUnits": ["billing"]}})
        self.assertEqual((out["result"]["built"], out["result"]["committed"]), (["invoicing/01"], []))
        out = self.run_loop(self.happy(), workflows={})  # the review loop can't run here
        self.assertEqual(out["result"]["committed"], [])

    def test_parallel_tasks_are_built_in_worktrees(self):
        two = [task("invoicing/01"), task("invoicing/02", ("pages",))]
        responses = {"plan:1": plan(two), "plan:2": plan([]), "commit:1": OK}
        for t in ("invoicing/01", "invoicing/02"):
            responses.update({f"prepare:{t}": {"ok": True, "path": f"/repo/.claude/build/worktrees/{t}"}, f"build:{t}": BUILT,
                              f"integrate:{t}": OK, f"built:{t}": OK})
        out = self.run_loop(responses, {"concurrency": 2})
        self.assertIn("--max 2", out["prompts"]["plan:1"])
        self.assertIn("prepare invoicing/02 --worktree", out["prompts"]["prepare:invoicing/02"])
        self.assertEqual(command_of(out["prompts"]["build:invoicing/02"]),
                         ["builder", "invoicing/02", "--where", "/repo/.claude/build/worktrees/invoicing/02"])
        self.assertIn("Work in /repo/.claude/build/worktrees/invoicing/02 (a", rendered(out, "build:invoicing/02"))
        self.assertIn("cd there first", rendered(out, "build:invoicing/02"))
        self.assertEqual(out["calls"][0]["args"], {"units": ["billing", "pages"]})
        self.assertIn("build commit invoicing/01 invoicing/02", out["prompts"]["commit:1"])

    def test_a_worktree_path_reaches_the_builders_prompt_command_as_one_shell_word(self):
        """Task harness-independence/01: the builder's command carries the worktree as `--where`, quoted when it
        needs it (a repository path with a space, or a quote)."""
        two = [task("invoicing/01"), task("invoicing/02", ("pages",))]
        responses = {"plan:1": plan(two), "plan:2": plan([]), "commit:1": OK}
        where = {"invoicing/01": "/home/a b/repo/.claude/build/worktrees/invoicing/01", "invoicing/02": "/home/o'neil/w"}
        for t in where:
            responses.update({f"prepare:{t}": {"ok": True, "path": where[t]}, f"build:{t}": BUILT, f"integrate:{t}": OK, f"built:{t}": OK})
        out = self.run_loop(responses, {"concurrency": 2})
        for t, path in where.items():
            self.assertEqual(command_of(out["prompts"][f"build:{t}"]), ["builder", t, "--where", path])
        self.assertIn(f"Work in {where['invoicing/02']} (a", rendered(out, "build:invoicing/02"))

    def test_a_failed_builder_beside_a_good_one_still_lets_the_good_one_through(self):
        two = [task("invoicing/01"), task("invoicing/02", ("pages",))]
        responses = {"plan:1": plan(two), "commit:1": OK,
                     "prepare:invoicing/01": {"ok": True, "path": "/w1"}, "build:invoicing/01": BUILT,
                     "integrate:invoicing/01": OK, "built:invoicing/01": OK,
                     "prepare:invoicing/02": {"ok": True, "path": "/w2"}}  # its builder fails
        r = self.run_loop(responses, {"concurrency": 2})["result"]
        self.assertEqual((r["built"], r["committed"]), (["invoicing/01"], ["invoicing/01"]))
        self.assertIn("invoicing/02 could not be built (its worktree is kept", r["stopped"])

    def test_a_task_that_fails_verification_after_integrating_holds_back_the_commit(self):
        two = [task("invoicing/01"), task("invoicing/02", ("pages",))]
        fail = {"ok": False, "output": "code changed without a test"}
        responses = {"plan:1": plan(two), "commit:1": OK,
                     "prepare:invoicing/01": {"ok": True, "path": "/w1"}, "build:invoicing/01": BUILT,
                     "integrate:invoicing/01": OK, "built:invoicing/01": OK,
                     "prepare:invoicing/02": {"ok": True, "path": "/w2"}, "build:invoicing/02": BUILT,
                     "integrate:invoicing/02": OK, "built:invoicing/02": fail, "resume:invoicing/02": OK,
                     "repair:invoicing/02": BUILT, "built-again:invoicing/02": fail}
        out = self.run_loop(responses, {"concurrency": 2})
        r = out["result"]
        self.assertEqual((r["built"], r["committed"], r["uncommitted"]), (["invoicing/01"], [], ["invoicing/01"]))
        self.assertNotIn("commit:1", out["prompts"])  # invoicing/02's integrated, unverified code would go in with it
        self.assertIn("invoicing/02 failed verification and stays building", r["stopped"])
        self.assertTrue(any("not committed: invoicing/02 failed verification" in line for line in out["logs"]))

    def test_answers_are_processed_before_planning_and_only_retried_when_they_change(self):
        out = self.run_loop({"plan:1": plan([], answered=2), "answers:1": OK, "plan:2": plan([], answered=2)})
        self.assertIn("discipline doc answers", out["prompts"]["answers:1"])
        self.assertNotIn("answers:2", out["prompts"])
        self.assertEqual(out["result"]["stopped"], "nothing left to build")

    def test_it_stops_at_the_usage_limit_and_at_the_task_limit(self):
        out = self.run_loop({"plan:1": plan([task("invoicing/01")], ok=False)}, {"stopAt": 80})
        self.assertEqual(out["result"]["stopped"], "usage limit reached")
        self.assertIn("--stop-at 80", out["prompts"]["plan:1"])
        out = self.run_loop({**self.happy(), "plan:2": plan([task("invoicing/02")])}, {"maxTasks": 1})
        self.assertEqual(out["result"]["stopped"], "task limit reached (1)")

    # ---------------------------------------------------------------- batches (docs/proposals/gate-speed.md §3.4)

    BATCHED = {**plan([])["settings"], "affectedGate": "go test {files}"}

    def batched(self, selected, limits=None, open_=(), lines=0, close="", **kw) -> dict:
        p = plan(selected, **kw)
        p["settings"] = {**p["settings"], **self.BATCHED}
        p["batch"] = {"limits": limits or {"tasks": 3, "lines": None}, "open": list(open_), "lines": lines, "close": close}
        return p

    def batch_of_two(self, **over) -> dict:
        """invoicing/01, then invoicing/02 (which depends on it) joining its batch; then nothing more is ready."""
        one, two = task("invoicing/01"), {**task("invoicing/02", ("pages",)), "dependsOn": ["invoicing/01"]}
        r = {"plan:1": self.batched([one]), "prepare:invoicing/01": {"ok": True, "path": "/repo"}, "build:invoicing/01": BUILT,
             "integrate:invoicing/01": OK, "built:invoicing/01": built_json("invoicing/01", ["billing"], 10),
             "plan:2": self.batched([two], open_=["invoicing/01"], lines=10),
             "prepare:invoicing/02": {"ok": True, "path": "/repo"}, "build:invoicing/02": BUILT,
             "integrate:invoicing/02": OK, "built:invoicing/02": built_json("invoicing/02", ["pages"], 5),
             "plan:3": self.batched([], open_=["invoicing/01", "invoicing/02"], lines=15, close="nothing more is ready"),
             "commit:3": OK, "plan:4": self.batched([])}
        r.update(over)
        return r

    def test_a_batch_builds_its_tasks_then_reviews_them_once_and_makes_one_commit(self):
        out = self.run_loop(self.batch_of_two())
        r, p = out["result"], out["prompts"]
        self.assertEqual((r["built"], r["committed"], r["stopped"]),
                         (["invoicing/01", "invoicing/02"], ["invoicing/01", "invoicing/02"], "nothing left to build"))
        # Each task verified with the affected gate; the full gate runs once, at the batch's commit.
        self.assertIn("tasks built invoicing/01 --strict --affected --json", p["built:invoicing/01"])
        self.assertIn("tasks built invoicing/02 --strict --affected --json", p["built:invoicing/02"])
        self.assertNotIn("commit:1", p)
        self.assertNotIn("commit:2", p)
        self.assertIn("`discipline build commit invoicing/01 invoicing/02 --reviewed`", p["commit:3"])
        # The dependent joins the open batch, in place; the plan is told what the batch holds.
        self.assertIn("`discipline build plan --batch invoicing/01`", p["plan:2"])
        self.assertIn("`discipline build prepare invoicing/02 --batch invoicing/01`", p["prepare:invoicing/02"])
        self.assertIn("--batch invoicing/01 invoicing/02`", p["plan:3"])
        self.assertIn("`discipline build plan`", p["plan:4"])  # committed: no batch open any more
        self.assertEqual(out["calls"], [{"name": "discipline:review-loop", "args": {"units": ["billing", "pages"]}}])
        self.assertTrue(any("closes: nothing more is ready" in line for line in out["logs"]), out["logs"])

    def test_a_batch_closes_by_itself_when_it_is_full(self):
        # build-loop.js `full`, the first three rules of build.py `batch_closes` (tests/test_build.py BatchRulesTest)
        one = task("invoicing/01")
        table = [
            # (limits, lines the task changed, alone, closes at once)
            ({"tasks": 1, "lines": None}, 10, False, True),
            ({"tasks": 3, "lines": None}, 10, False, False),
            ({"tasks": 3, "lines": 100}, 99, False, False),
            ({"tasks": 3, "lines": 100}, 100, False, True),
            ({"tasks": 3, "lines": None}, 10, True, True),
        ]
        for limits, lines, alone, closes in table:
            with self.subTest(limits=limits, lines=lines, alone=alone):
                responses = {"plan:1": self.batched([{**one, "alone": alone}], limits), "prepare:invoicing/01": {"ok": True, "path": "/repo"},
                             "build:invoicing/01": BUILT, "integrate:invoicing/01": OK,
                             "built:invoicing/01": built_json("invoicing/01", ["billing"], lines), "commit:1": OK,
                             "plan:2": self.batched([], limits, open_=[] if closes else ["invoicing/01"],
                                                    close="" if closes else "nothing more is ready"),
                             "commit:2": OK, "plan:3": self.batched([], limits)}
                out = self.run_loop(responses)
                self.assertEqual("commit:1" in out["prompts"], closes)
                self.assertEqual(out["result"]["committed"], ["invoicing/01"])
                self.assertEqual(len(out["calls"]), 1)  # one review either way

    def test_the_open_batch_is_closed_at_the_usage_limit_without_review_or_commit_and_committed_at_the_task_limit(self):
        # At the usage limit the closing review would run under the same usage guard and stop at once
        # (review-loop.js stoppedForQuota), so the batch is reported uncommitted instead of being committed.
        # The old expectation (reviewed and committed) is changed by an assumption built 2026-12-14
        # (review finding review-loop#3, listed in docs/assumptions/gate-speed.md), not confirmed yet.
        out = self.run_loop(self.batch_of_two(**{"plan:2": {**self.batched([task("invoicing/02")], open_=["invoicing/01"]), "quota": {"ok": False}},
                                                 "commit:2": OK}))
        r = out["result"]
        self.assertEqual((r["committed"], r["uncommitted"], r["stopped"]),
                         ([], ["invoicing/01"], "usage limit reached: invoicing/01 verified, not reviewed or committed"))
        self.assertNotIn("prepare:invoicing/02", out["prompts"])
        self.assertNotIn("commit:2", out["prompts"])
        self.assertEqual(out["calls"], [])
        out = self.run_loop(self.batch_of_two(**{"commit:2": OK}), {"maxTasks": 1})
        r = out["result"]
        self.assertEqual((r["committed"], r["stopped"]), (["invoicing/01"], "task limit reached (1)"))
        self.assertIn("build commit invoicing/01 --reviewed", out["prompts"]["commit:2"])

    def test_a_failing_task_closes_the_batch_without_committing_its_changes(self):
        fail = {"ok": False, "output": "code changed without a test"}
        out = self.run_loop(self.batch_of_two(**{"built:invoicing/02": fail, "resume:invoicing/02": OK, "repair:invoicing/02": BUILT,
                                                 "built-again:invoicing/02": fail}))
        r = out["result"]
        self.assertEqual((r["built"], r["committed"], r["uncommitted"]), (["invoicing/01"], [], ["invoicing/01"]))
        self.assertIn("--strict --affected --json", out["prompts"]["built-again:invoicing/02"])
        self.assertIn("invoicing/02 failed verification and stays building", r["stopped"])
        self.assertEqual(out["calls"], [{"name": "discipline:review-loop", "args": {"units": ["billing"]}}])

    GATE_FAILED = {"ok": False, "output": "nothing committed: the gate (`make check`) fails:\nFAIL test_totals"}

    def test_a_failing_batch_gate_gets_one_repair_over_every_task_then_review_and_commit_again(self):
        fixed = {**BUILT, "assumptions": [{"question": "Round totals?", "options": ["Half up", "Banker's"]}]}
        out = self.run_loop(self.batch_of_two(**{"commit:3": self.GATE_FAILED, "confine:3": OK, "batch-repair:3": fixed,
                                                 "unconfine:3": OK, "assumptions:batch-repair:3": OK, "commit-again:3": OK}))
        r, p = out["result"], out["prompts"]
        self.assertEqual((r["committed"], r["stopped"], r["run"]["repairs"]), (["invoicing/01", "invoicing/02"], "nothing left to build", 1))
        self.assertIn("`discipline build repair invoicing/01 invoicing/02`", p["confine:3"])
        # The gate's output reaches the repairer's prompt through the file the confine step writes (harness-independence/01).
        self.assertEqual(command_of(p["batch-repair:3"]),
                         ["batch-repairer", "invoicing/01", "invoicing/02", "--input", ".claude/build/prompts/batch-repair-3.json"])
        self.assertEqual(json.loads(p["confine:3"].rsplit("\n", 1)[1]), {"output": self.GATE_FAILED["output"]})
        repair = rendered(out, "batch-repair:3", self.BATCHED)
        self.assertEqual(out["types"]["batch-repair:3"], "discipline:builder")
        for text in ("Build invoicing/01.", "Build invoicing/02.", "Together they own: src/01/, src/02/", "FAIL test_totals",
                     "fix the code, not the tests", "`discipline gate --affected`"):
            self.assertIn(text, repair)
        self.assertIn("`discipline build repair --end`", p["unconfine:3"])
        self.assertIn('"task":"invoicing/01"', p["assumptions:batch-repair:3"])
        self.assertIn("build commit invoicing/01 invoicing/02 --reviewed", p["commit-again:3"])
        self.assertEqual(len(out["calls"]), 2)  # the repair is reviewed before it is committed
        self.assertNotIn("reopen:3", p)

    def test_a_batch_gate_that_still_fails_commits_nothing_and_puts_the_tasks_back_to_building(self):
        for over in ({"confine:3": OK, "batch-repair:3": BUILT, "unconfine:3": OK, "commit-again:3": self.GATE_FAILED},
                     {"confine:3": OK, "batch-repair:3": {**BUILT, "finished": False, "problems": ["can't see why"]}, "unconfine:3": OK},
                     {"confine:3": {"ok": False, "output": "only built tasks"}}):
            with self.subTest(over=sorted(over)):
                out = self.run_loop(self.batch_of_two(**{"commit:3": self.GATE_FAILED, "reopen:3": OK, **over}))
                r = out["result"]
                self.assertEqual(r["committed"], [])
                self.assertIn("`discipline build reopen invoicing/01 invoicing/02`", out["prompts"]["reopen:3"])
                self.assertIn("after one repair: nothing committed, the tasks are building again", r["stopped"])
                self.assertNotIn("plan:4", out["prompts"])

    SMOKE = "curl --fail localhost:8080/health"
    SMOKE_FAILED = {"ok": False, "output": "nothing committed: the smoke command (`curl --fail localhost:8080/health`) fails:\n503"}

    def with_smoke(self, responses: dict) -> dict:
        """The responses, with the project's smoke command in every plan's settings."""
        for key, value in responses.items():
            if key.startswith("plan:"):
                responses[key] = {**value, "settings": {**value["settings"], "smoke": self.SMOKE}}
        return responses

    def test_a_commit_refused_by_the_smoke_command_gets_the_batch_repair_told_to_run_the_smoke_command(self):
        # Built on assumption gate-speed#a74: a failing smoke command starts the batch repair, as the gate does.
        out = self.run_loop(self.with_smoke(self.batch_of_two(**{"commit:3": self.SMOKE_FAILED, "confine:3": OK, "batch-repair:3": BUILT,
                                                                 "unconfine:3": OK, "commit-again:3": OK})))
        r, p = out["result"], out["prompts"]
        self.assertEqual((r["committed"], r["run"]["repairs"]), (["invoicing/01", "invoicing/02"], 1))
        self.assertIn("build commit invoicing/01 invoicing/02 --reviewed", p["commit-again:3"])
        repair = rendered(out, "batch-repair:3", {**self.BATCHED, "smoke": self.SMOKE})
        for text in ("The full gate passed; the smoke command (curl --fail localhost:8080/health) fails. Its output:", "503",
                     "Find why the smoke command fails", "and then the smoke command itself (curl --fail localhost:8080/health)",
                     "the smoke command passes too"):
            self.assertIn(text, repair)
        self.assertNotIn("Find why the gate fails", repair)
        self.assertIn("the smoke command fails for invoicing/01, invoicing/02: one repair over the batch", out["logs"])
        self.assertIn("the project's smoke command (curl --fail localhost:8080/health)",
                      rendered(out, "build:invoicing/01", {**self.BATCHED, "smoke": self.SMOKE}))

    def test_a_gate_failure_with_a_smoke_command_set_keeps_the_gate_wording(self):
        out = self.run_loop(self.with_smoke(self.batch_of_two(**{"commit:3": self.GATE_FAILED, "confine:3": OK, "batch-repair:3": BUILT,
                                                                 "unconfine:3": OK, "commit-again:3": OK})))
        repair = rendered(out, "batch-repair:3", {**self.BATCHED, "smoke": self.SMOKE})
        self.assertIn("Find why the gate fails", repair)
        self.assertNotIn("the smoke command passes too", repair)
        self.assertIn("the full gate fails for invoicing/01, invoicing/02: one repair over the batch", out["logs"])

    def test_a_gate_failure_whose_output_quotes_the_smoke_refusal_keeps_the_gate_wording(self):
        # Regression: a failing test of the smoke refusal prints its needle in the gate's tail, and the
        # loop took the gate failure for a smoke failure (in the repair prompt, the log and the stop reason).
        quoted = {"ok": False, "output": "nothing committed: the gate (`make check`) fails:\nAssertionError: "
                                         "'nothing committed: the smoke command (`sleep 30`) didn't finish within 1 s' not found"}
        for smoke in (True, False):
            with self.subTest(smoke=smoke):
                loop = self.batch_of_two(**{"commit:3": quoted, "confine:3": OK, "batch-repair:3": BUILT,
                                            "unconfine:3": OK, "commit-again:3": quoted, "reopen:3": OK})
                out = self.run_loop(self.with_smoke(loop) if smoke else loop)
                r = out["result"]
                repair = rendered(out, "batch-repair:3", {**self.BATCHED, **({"smoke": self.SMOKE} if smoke else {})})
                self.assertIn("Find why the gate fails", repair)
                self.assertNotIn("Find why the smoke command fails", repair)
                self.assertIn("the full gate fails for invoicing/01, invoicing/02: one repair over the batch", out["logs"])
                self.assertTrue(r["stopped"].startswith("the full gate fails for invoicing/01, invoicing/02 after one repair"), r["stopped"])
                self.assertTrue(r["failures"][-1]["why"].startswith("the full gate still fails after one repair"), r["failures"])

    def test_a_smoke_command_that_still_fails_after_the_repair_is_named_in_the_stop_reason(self):
        out = self.run_loop(self.with_smoke(self.batch_of_two(**{"commit:3": self.SMOKE_FAILED, "confine:3": OK, "batch-repair:3": BUILT,
                                                                 "unconfine:3": OK, "commit-again:3": self.SMOKE_FAILED, "reopen:3": OK})))
        r = out["result"]
        self.assertEqual(r["committed"], [])
        self.assertTrue(r["stopped"].startswith("the smoke command fails for invoicing/01, invoicing/02 after one repair"), r["stopped"])
        self.assertTrue(r["failures"][-1]["why"].startswith("the smoke command still fails after one repair"), r["failures"])

    def test_the_review_after_a_batch_repair_covers_the_units_the_repair_changed(self):
        # Regression: the repair changed a shared helper in a unit no task of the batch had changed, and
        # that unit was never handed to the review before the commit.
        ended = {"ok": True, "output": "the repair's task file is removed\n" + json.dumps({"units": ["shared", "billing"], "tasks": ["invoicing/01", "invoicing/02"]})}
        out = self.run_loop(self.batch_of_two(**{"commit:3": self.GATE_FAILED, "confine:3": OK, "batch-repair:3": BUILT,
                                                 "unconfine:3": ended, "commit-again:3": OK}))
        self.assertEqual(out["result"]["committed"], ["invoicing/01", "invoicing/02"])
        self.assertEqual([c["args"] for c in out["calls"]], [{"units": ["billing", "pages"]}, {"units": ["billing", "pages", "shared"]}])

    def test_a_batch_repair_whose_review_does_not_complete_commits_nothing_and_reopens_nothing(self):
        out = self.run_loop(self.batch_of_two(**{"commit:3": self.GATE_FAILED, "confine:3": OK, "batch-repair:3": BUILT,
                                                 "unconfine:3": OK, "commit-again:3": OK, "reopen:3": OK}),
                            workflows={"discipline:review-loop": [CLEAN_REVIEW, {**CLEAN_REVIEW, "failedUnits": ["billing"]}]})
        r, p = out["result"], out["prompts"]
        self.assertEqual(len(out["calls"]), 2)
        self.assertNotIn("commit-again:3", p)
        self.assertNotIn("reopen:3", p)
        self.assertNotIn("plan:4", p)
        self.assertEqual((r["committed"], r["stopped"]), ([], "the review of the batch repair did not complete; nothing committed"))

    def test_an_incomplete_review_of_a_batch_stops_the_loop_so_no_later_commit_takes_it_in(self):
        # Regression: the loop planned again, and the next task's commit (`git add -u`) took in the batch's
        # unreviewed work under its own trailers.
        out = self.run_loop(self.batch_of_two(), workflows={"discipline:review-loop": {**CLEAN_REVIEW, "failedUnits": ["pages"]}})
        r = out["result"]
        self.assertEqual((r["built"], r["committed"], r["uncommitted"]), (["invoicing/01", "invoicing/02"], [], ["invoicing/01", "invoicing/02"]))
        self.assertEqual(r["stopped"], "the review of invoicing/01, invoicing/02 did not complete; nothing committed")
        self.assertNotIn("commit:3", out["prompts"])
        self.assertNotIn("plan:4", out["prompts"])
        out = self.run_loop(self.happy(**{"plan:2": plan([task("invoicing/02")])}), workflows={})  # the review loop can't run here
        self.assertEqual((out["result"]["committed"], out["result"]["uncommitted"]), ([], ["invoicing/01"]))
        self.assertNotIn("plan:2", out["prompts"])

    def test_a_failed_plan_step_closes_the_open_batch(self):
        out = self.run_loop(self.batch_of_two(**{"plan:2": None, "commit:2": OK}))
        r = out["result"]
        self.assertEqual((r["committed"], r["stopped"]), (["invoicing/01"], "the plan step failed"))
        self.assertEqual(out["calls"], [{"name": "discipline:review-loop", "args": {"units": ["billing"]}}])
        self.assertIn("build commit invoicing/01 --reviewed", out["prompts"]["commit:2"])

    def test_a_batch_repairs_assumptions_go_to_the_proposal_of_the_task_they_name(self):
        other = {**task("payments/02", ("pages",)), "proposal": "docs/proposals/payments.md", "owns": ["src/payments/"]}
        a = [{"question": "Round totals?", "options": ["Half up", "Banker's"], "task": "payments/02"},
             {"question": "Currency?", "options": ["EUR", "USD"]},
             {"question": "Gaps?", "options": ["No", "Yes"], "task": "nobody/09"}]
        responses = self.batch_of_two(**{"plan:2": self.batched([other], open_=["invoicing/01"], lines=10),
                                         "prepare:payments/02": {"ok": True, "path": "/repo"}, "build:payments/02": BUILT,
                                         "integrate:payments/02": OK, "built:payments/02": built_json("payments/02", ["pages"], 5),
                                         "plan:3": self.batched([], open_=["invoicing/01", "payments/02"], close="nothing more is ready"),
                                         "commit:3": self.GATE_FAILED, "confine:3": OK, "batch-repair:3": {**BUILT, "assumptions": a},
                                         "unconfine:3": OK, "assumptions:batch-repair:3": OK, "commit-again:3": OK})
        out = self.run_loop(responses)
        self.assertIn("in `task` the id of the task above it belongs to", rendered(out, "batch-repair:3", self.BATCHED))
        listed = json.loads(out["prompts"]["assumptions:batch-repair:3"].rsplit("\n", 1)[1])
        self.assertEqual([(x["task"], x["proposal"]) for x in listed],
                         [("payments/02", "docs/proposals/payments.md"), ("invoicing/01", "docs/proposals/invoicing.md"),
                          ("invoicing/01", "docs/proposals/invoicing.md")])  # unnamed or unknown: the batch's first task

    def test_a_commit_that_fails_for_another_reason_gets_no_repair(self):
        out = self.run_loop(self.happy(**{"commit:1": {"ok": False, "output": "nothing to commit"}}))
        self.assertNotIn("confine:1", out["prompts"])
        self.assertEqual(out["result"]["stopped"], "commit failed")

    # Review-pending tasks first (docs/proposals/gate-speed.md §3.7, task gate-speed/08). Regression: the loop
    # stopped at once ("nothing ready") when an earlier run left tasks built but not reviewed.
    @staticmethod
    def pending(tid="invoicing/01", units=("billing",)) -> dict:
        """A `reviewPending` entry as `discipline build plan` gives it: the task with its recorded units."""
        return {**task(tid, units), "pairs": [f"{u}:correctness" for u in units]}

    def with_pending(self, pending, selected=(), **kw) -> dict:
        return {**plan(list(selected), **kw), "reviewPending": list(pending)}

    def test_review_pending_tasks_are_reviewed_committed_and_pushed_before_anything_new_is_built(self):
        waits = [{"id": "invoicing/02", "reason": "depends on invoicing/01 (built, review pending)"}]
        responses = self.happy("invoicing/02", **{
            "plan:1": self.with_pending([self.pending()], waiting=waits, push="agent"), "commit:1": OK, "push:1": OK,
            "plan:2": plan([task("invoicing/02", ("pages",))], push="agent"), "commit:2": OK, "push:2": OK, "plan:3": plan([])})
        out = self.run_loop(responses)
        r, p = out["result"], out["prompts"]
        self.assertEqual((r["committed"], r["pushed"], r["built"], r["stopped"]),
                         (["invoicing/01", "invoicing/02"], ["invoicing/01", "invoicing/02"], ["invoicing/02"], "nothing left to build"))
        self.assertIn("`discipline build commit invoicing/01 --reviewed`", p["commit:1"])
        labels = list(p)
        self.assertLess(labels.index("push:1"), labels.index("plan:2"))  # committed and pushed before the next plan
        self.assertEqual(out["calls"][0], {"name": "discipline:review-loop", "args": {"units": ["billing"]}})
        self.assertEqual(r["run"]["tasks"], ["invoicing/02"])  # the task limit counts what this run started
        self.assertTrue(any("invoicing/01 built earlier and awaiting review" in line for line in out["logs"]), out["logs"])

    def test_review_pending_tasks_go_first_even_when_another_task_is_ready(self):
        responses = self.happy("invoicing/02", **{
            "plan:1": self.with_pending([self.pending()], [task("invoicing/02", ("pages",))]), "commit:1": OK,
            "plan:2": plan([task("invoicing/02", ("pages",))]), "commit:2": OK, "plan:3": plan([])})
        out = self.run_loop(responses)
        labels = list(out["prompts"])
        self.assertLess(labels.index("commit:1"), labels.index("prepare:invoicing/02"))
        self.assertEqual(out["result"]["committed"], ["invoicing/01", "invoicing/02"])
        self.assertIn("build commit invoicing/02 --reviewed", out["prompts"]["commit:2"])

    def test_a_review_of_pending_tasks_that_does_not_complete_stops_the_loop_without_building(self):
        responses = {"plan:1": self.with_pending([self.pending()], [task("invoicing/02", ("pages",))]), "plan:2": plan([])}
        for workflows in ({"discipline:review-loop": {**CLEAN_REVIEW, "failedUnits": ["billing"]}}, {}):  # failed; can't run
            out = self.run_loop(responses, workflows=workflows)
            r, p = out["result"], out["prompts"]
            self.assertEqual(r["stopped"], "the review of invoicing/01 did not complete; nothing committed")
            self.assertEqual((r["built"], r["committed"], r["uncommitted"]), ([], [], ["invoicing/01"]))
            for label in ("prepare:invoicing/02", "build:invoicing/02", "commit:1", "plan:2"):
                self.assertNotIn(label, p)
        stopped = self.run_loop(responses, workflows={"discipline:review-loop": {**CLEAN_REVIEW, "stoppedForQuota": True}})["result"]
        self.assertEqual(stopped["stopped"], "usage limit reached during the review")
        self.assertEqual(stopped["built"], [])

    def test_when_the_user_commits_review_pending_tasks_are_reviewed_and_not_committed(self):
        responses = self.happy("invoicing/02", **{
            "plan:1": self.with_pending([self.pending()], by="user"), "plan:2": plan([task("invoicing/02", ("pages",))], by="user")})
        out = self.run_loop(responses)
        self.assertEqual([c["args"] for c in out["calls"]], [{"units": ["billing"]}, {"units": ["pages"]}])
        self.assertEqual((out["result"]["committed"], out["result"]["built"]), ([], ["invoicing/02"]))
        self.assertNotIn("commit:1", out["prompts"])

    def test_units_come_from_the_pending_pairs_when_none_are_recorded(self):
        entry = {**self.pending(units=("billing", "pages")), "units": []}
        out = self.run_loop({"plan:1": self.with_pending([entry]), "commit:1": OK, "plan:2": plan([])})
        self.assertEqual(out["calls"], [{"name": "discipline:review-loop", "args": {"units": ["billing", "pages"]}}])
        self.assertEqual(out["result"]["committed"], ["invoicing/01"])

    def test_a_task_still_pending_after_its_review_stops_the_loop_instead_of_reviewing_again(self):
        out = self.run_loop({"plan:1": self.with_pending([self.pending()], by="user"),
                             "plan:2": self.with_pending([self.pending()], [task("invoicing/02")], by="user")})
        r = out["result"]
        self.assertEqual(len(out["calls"]), 1)
        self.assertEqual(r["reviewPending"], ["invoicing/01"])
        self.assertIn("invoicing/01 still awaits review after this run reviewed it", r["stopped"])
        self.assertNotIn("prepare:invoicing/02", out["prompts"])

    def test_a_task_still_pending_after_a_clean_review_names_the_requeue_of_its_pairs(self):
        """Regression (review-loop#2): reviewed before it was marked built, its pairs are current, so the
        review loop finds nothing to do and running it again changes nothing: the stop names the requeue."""
        entry = {**self.pending(units=("billing", "pages")), "pairs": ["billing:correctness", "billing:security", "pages:correctness"]}
        out = self.run_loop({"plan:1": self.with_pending([entry], by="user"), "plan:2": self.with_pending([entry], by="user")})
        stopped = out["result"]["stopped"]
        self.assertIn('`discipline review requeue --unit billing --lens correctness --lens security --reason "<why>"`', stopped)
        self.assertIn('`discipline review requeue --unit pages --lens correctness --reason "<why>"`', stopped)

    def test_a_pending_task_whose_units_a_live_review_run_holds_is_not_reviewed(self):
        """Regression (review-loop#1): the loop started a second review loop over units a live run held."""
        held = {**self.pending(), "reviewing": ["billing"]}
        out = self.run_loop(self.happy("invoicing/02", **{
            "plan:1": self.with_pending([held], [task("invoicing/02", ("pages",))]), "commit:1": OK, "plan:2": plan([])}))
        self.assertEqual(out["calls"], [{"name": "discipline:review-loop", "args": {"units": ["pages"]}}])
        self.assertEqual(out["result"]["committed"], ["invoicing/02"])
        self.assertTrue(any("invoicing/01 (billing) awaiting review, left to the review run" in line for line in out["logs"]), out["logs"])

    def test_a_held_pending_task_is_named_in_the_result_when_nothing_else_is_ready(self):
        """Regression (delta1#1): the loop stopped with "nothing left to build" and a result that never named
        the held task, still built and uncommitted."""
        held = {**self.pending(), "reviewing": ["billing"]}
        out = self.run_loop({"plan:1": self.with_pending([held])})
        r = out["result"]
        self.assertEqual(out["calls"], [])
        self.assertEqual(r["reviewHeld"], ["invoicing/01"])
        self.assertEqual(r["stopped"], "nothing left to build; invoicing/01 awaits the review run on billing")
        self.assertNotIn("reviewPending", r)

    def test_a_held_pending_task_is_named_whatever_stops_the_loop_in_its_round(self):
        """Regression (open#1): `reviewHeld` was set only when nothing was left to pick, not when the review
        of the other pending tasks, or a build, stopped the round (docs/SPEC.md, review-pending tasks)."""
        held = {**self.pending(), "reviewing": ["billing"]}
        other = self.pending("invoicing/03", ("pages",))
        out = self.run_loop({"plan:1": self.with_pending([held, other])},
                            workflows={"discipline:review-loop": {**CLEAN_REVIEW, "failedUnits": ["pages"]}})
        r = out["result"]
        self.assertEqual(r["reviewHeld"], ["invoicing/01"])
        self.assertEqual(r["stopped"], "the review of invoicing/03 did not complete; nothing committed; "
                                       "invoicing/01 awaits the review run on billing")
        # A build that fails in the round that held it.
        out = self.run_loop({"plan:1": self.with_pending([held], [task("invoicing/02", ("pages",))]),
                             "prepare:invoicing/02": {"ok": False, "error": "no"}})
        r = out["result"]
        self.assertEqual(r["reviewHeld"], ["invoicing/01"])
        self.assertTrue(r["stopped"].endswith("; invoicing/01 awaits the review run on billing"), r["stopped"])
        # Not named when the round that stops held nothing: a later round planned it as reviewed.
        out = self.run_loop(self.happy("invoicing/02", **{
            "plan:1": self.with_pending([held], [task("invoicing/02", ("pages",))]), "commit:1": OK, "plan:2": plan([])}))
        self.assertNotIn("reviewHeld", out["result"])
        self.assertEqual(out["result"]["stopped"], "nothing left to build")

    def test_with_the_review_off_or_a_batch_open_pending_tasks_are_left_alone(self):
        out = self.run_loop(self.happy("invoicing/02", **{"plan:1": self.with_pending([self.pending()], [task("invoicing/02")])}),
                            args={"review": False})
        self.assertEqual(out["result"]["committed"], ["invoicing/02"])
        self.assertEqual(out["calls"], [])
        self.assertNotIn("--reviewed", out["prompts"]["commit:1"])
        # The open batch's own tasks are built and unreviewed, so the plan lists them too: not reviewed twice.
        batch = self.batch_of_two()
        batch["plan:2"] = {**batch["plan:2"], "reviewPending": [self.pending()]}
        out = self.run_loop(batch)
        self.assertEqual(out["result"]["committed"], ["invoicing/01", "invoicing/02"])
        self.assertEqual(out["calls"], [{"name": "discipline:review-loop", "args": {"units": ["billing", "pages"]}}])

    # Units that always need a person (docs/proposals/gate-speed.md §3.8, build step 13).
    def needs_person(self, tid: str = "invoicing/01") -> dict:
        """A passing `tasks built --json` step for a task in the billing unit, which needs a person."""
        return {"ok": True, "output": "the gate passed\n" + json.dumps({"id": tid, "units": ["billing"], "lines": 3,
                                                                         "approval": ["billing"]})}

    def test_a_task_that_needs_a_person_is_reviewed_not_committed_and_the_loop_goes_on(self):
        waits = [{"id": "invoicing/03", "reason": "depends on invoicing/01, which waits for a person's approval of billing"}]
        responses = self.happy(**{"built:invoicing/01": self.needs_person(),
                                  "plan:2": {**plan([task("invoicing/02", ("pages",))], waiting=waits),
                                             "approval": [{"id": "invoicing/01", "approval": ["billing"], "approved": False}]},
                                  "prepare:invoicing/02": {"ok": True, "path": "/repo"}, "build:invoicing/02": BUILT,
                                  "integrate:invoicing/02": OK, "built:invoicing/02": OK, "commit:2": OK,
                                  "plan:3": {**plan([], waiting=waits),
                                             "approval": [{"id": "invoicing/01", "approval": ["billing"], "approved": False}]}})
        out = self.run_loop(responses)
        r, p = out["result"], out["prompts"]
        self.assertEqual((r["built"], r["committed"]), (["invoicing/01", "invoicing/02"], ["invoicing/02"]))
        self.assertNotIn("commit:1", p)  # reviewed, then left uncommitted
        self.assertEqual(out["calls"][0], {"name": "discipline:review-loop", "args": {"units": ["billing"]}})
        self.assertEqual(r["awaitingApproval"], ["invoicing/01"])
        self.assertEqual(r["stopped"], "nothing ready: every remaining task waits (see waiting); invoicing/01 waits for a "
                                       "person's approval (`discipline build approve <task>`)")
        said = [line for line in out["logs"] if "needs a person's approval" in line]
        self.assertEqual(len(said), 1, out["logs"])  # logged once, though every plan lists it
        self.assertIn("invoicing/01 changes billing, which needs a person's approval before it is committed: it waits "
                      "(`discipline build approve invoicing/01`", said[0])
        self.assertEqual(r["failures"], [])  # waiting for a person is not a failure

    def test_in_a_batch_the_others_are_committed_and_the_one_that_needs_a_person_waits(self):
        batch = self.batch_of_two(**{"built:invoicing/01": self.needs_person()})
        out = self.run_loop(batch)
        r = out["result"]
        self.assertEqual(r["committed"], ["invoicing/02"])
        self.assertIn("`discipline build commit invoicing/02 --reviewed`", out["prompts"]["commit:3"])
        self.assertEqual(out["calls"], [{"name": "discipline:review-loop", "args": {"units": ["billing", "pages"]}}])
        self.assertEqual(r["awaitingApproval"], ["invoicing/01"])

    def test_an_approved_task_is_committed_without_another_review_before_anything_new_is_built(self):
        approved = {**task("invoicing/01"), "approval": ["billing"], "approved": True, "approvedBy": "Pat"}
        responses = self.happy("invoicing/02", **{
            "plan:1": {**plan([task("invoicing/02", ("pages",))]), "approval": [approved]}, "commit:1": OK,
            "plan:2": plan([task("invoicing/02", ("pages",))]), "commit:2": OK, "plan:3": plan([])})
        out = self.run_loop(responses)
        r, p = out["result"], out["prompts"]
        self.assertEqual(r["committed"], ["invoicing/01", "invoicing/02"])
        self.assertIn("`discipline build commit invoicing/01 --reviewed`", p["commit:1"])
        self.assertEqual(out["calls"], [{"name": "discipline:review-loop", "args": {"units": ["pages"]}}])  # invoicing/02's only
        self.assertTrue(any("invoicing/01 (approved by Pat)" in line for line in out["logs"]), out["logs"])
        self.assertNotIn("awaitingApproval", r)
        self.assertEqual(r["stopped"], "nothing left to build")
        # Tried once a run: a plan that still lists it (its commit refused) is not committed again.
        responses["commit:1"] = {"ok": False, "output": "nothing committed: waiting for a person: invoicing/01 changes billing"}
        responses["plan:2"] = {**plan([]), "approval": [approved]}
        out = self.run_loop(responses)
        self.assertNotIn("commit:2", out["prompts"])
        self.assertEqual(out["result"]["stopped"], "commit failed")

    def test_a_review_pending_task_that_needs_a_person_is_reviewed_and_waits_and_the_loop_goes_on(self):
        """Review finding review-loop#4: a task built in an earlier run that needs a person."""
        waiting = {**self.pending(), "approval": ["billing"], "approved": False}
        responses = self.happy("invoicing/02", **{
            "plan:1": self.with_pending([waiting]),
            "plan:2": {**plan([task("invoicing/02", ("pages",))]), "approval": [waiting]}, "commit:2": OK, "plan:3": plan([])})
        out = self.run_loop(responses)
        r, p = out["result"], out["prompts"]
        self.assertEqual(out["calls"][0], {"name": "discipline:review-loop", "args": {"units": ["billing"]}})
        self.assertNotIn("commit:1", p)
        self.assertEqual((r["committed"], r["awaitingApproval"], r["failures"]), (["invoicing/02"], ["invoicing/01"], []))

    def test_a_task_approved_before_its_review_is_left_to_a_later_round_and_the_others_are_committed(self):
        """Regression (review-loop#1): its `approved` came from before the review, whose fixer may void it
        (gate-speed#a79, a80): committing it with the batch was refused and stopped the loop."""
        approved = {**self.pending(), "approval": ["billing"], "approved": True, "approvedBy": "Pat"}
        other = self.pending("invoicing/02", ("pages",))
        stale = {**approved, "approved": False}
        responses = {"plan:1": self.with_pending([approved, other]), "commit:1": OK,
                     "plan:2": {**plan([]), "approval": [stale]}}
        out = self.run_loop(responses)
        r, p = out["result"], out["prompts"]
        self.assertIn("`discipline build commit invoicing/02 --reviewed`", p["commit:1"])
        self.assertNotIn("invoicing/01", p["commit:1"])
        self.assertEqual((r["committed"], r["awaitingApproval"], r["failures"]), (["invoicing/02"], ["invoicing/01"], []))
        self.assertNotEqual(r["stopped"], "commit failed")
        # The approval still holds after the review: the next round commits it.
        responses["plan:2"] = {**plan([]), "approval": [approved]}
        responses["commit:2"] = OK
        responses["plan:3"] = plan([])
        out = self.run_loop(responses)
        self.assertEqual(out["result"]["committed"], ["invoicing/02", "invoicing/01"])
        self.assertIn("`discipline build commit invoicing/01 --reviewed`", out["prompts"]["commit:2"])

    def test_a_task_approved_before_its_review_is_named_when_the_loop_stops_in_the_same_round(self):
        """Regression (delta1#1): held back for a recheck, then the others' commit failed and the loop stopped:
        the result named neither as committed nor as waiting, though it is built, reviewed and approved."""
        approved = {**self.pending(), "approval": ["billing"], "approved": True, "approvedBy": "Pat"}
        other = self.pending("invoicing/02", ("pages",))
        refused = {"ok": False, "output": "nothing committed: the tree changed"}
        out = self.run_loop({"plan:1": self.with_pending([approved, other]), "commit:1": refused})
        r = out["result"]
        self.assertNotIn("plan:2", out["prompts"])
        self.assertEqual((r["committed"], r["approvedUncommitted"]), ([], ["invoicing/01"]))
        self.assertEqual(r["failures"][0]["id"], "invoicing/02")
        self.assertEqual(r["stopped"], "commit failed; invoicing/01 was approved before its review and is not committed: if "
                                       "the approval still holds, `discipline build commit <task> --reviewed` or the next "
                                       "build-loop run commits it")
        # The next plan step fails: named too.
        out = self.run_loop({"plan:1": self.with_pending([approved, other]), "commit:1": OK, "plan:2": None})
        self.assertEqual(out["result"]["approvedUncommitted"], ["invoicing/01"])
        # Committed by a later round, or waiting again: not named.
        out = self.run_loop({"plan:1": self.with_pending([approved, other]), "commit:1": OK,
                             "plan:2": {**plan([]), "approval": [approved]}, "commit:2": OK, "plan:3": plan([])})
        self.assertNotIn("approvedUncommitted", out["result"])
        out = self.run_loop({"plan:1": self.with_pending([approved, other]), "commit:1": OK,
                             "plan:2": {**plan([]), "approval": [{**approved, "approved": False}]}})
        self.assertNotIn("approvedUncommitted", out["result"])

    def test_an_approved_task_whose_commit_gate_fails_is_not_repaired_by_an_agent(self):
        """Regression (review-loop#2, assumed in docs/assumptions/gate-speed.md#a83): a repair voided the approval,
        the task was reopened, and the stop blamed the gate."""
        approved = {**task("invoicing/01"), "approval": ["billing"], "approved": True, "approvedBy": "Pat"}
        failing = {"ok": False, "output": "nothing committed: the gate `make check` fails: 1 test failed"}
        out = self.run_loop({"plan:1": {**plan([task("invoicing/02", ("pages",))]), "approval": [approved]}, "commit:1": failing})
        r, p = out["result"], out["prompts"]
        for label in ("confine:1", "batch-repair:1", "reopen:1", "plan:2"):
            self.assertNotIn(label, p)
        self.assertEqual(r["committed"], [])
        self.assertIn("which a person approved: nothing committed and nothing repaired", r["stopped"])
        self.assertIn("1 test failed", r["failures"][0]["why"])

    def test_when_the_user_commits_a_task_that_needs_a_person_is_named_and_not_committed(self):
        out = self.run_loop(self.happy(**{"plan:1": plan([task("invoicing/01")], by="user"),
                                          "built:invoicing/01": self.needs_person(), "plan:2": plan([], by="user")}))
        self.assertNotIn("commit:1", out["prompts"])
        self.assertEqual(out["result"]["awaitingApproval"], ["invoicing/01"])

    def test_nothing_ready_reports_what_waits(self):
        waits = [{"id": "invoicing/03", "reason": "waits on blocking assumptions docs/assumptions/invoicing.md#a1"}]
        r = self.run_loop({"plan:1": plan([], waiting=waits)})["result"]
        self.assertEqual(r["stopped"], "nothing ready: every remaining task waits (see waiting)")
        self.assertEqual(r["waiting"], waits)


def to_slice(*names: str) -> list:
    return [{"proposal": n, "file": f"docs/proposals/{n}.md", "acceptedBy": ["maintainer"]} for n in names]


def sliced(name: str, outcome: str = "tasks", tasks=("01",), drafts=(), reasons=(), questions=0, committed="abc1234") -> dict:
    """A passing `discipline build integrate --slice` step: its last line is what the slicing left, as JSON."""
    done = {"proposal": name, "outcome": outcome, "tasks": [f"{name}/{t}" for t in tasks] if outcome == "tasks" else [],
            "drafts": [f"{name}/{d}" for d in drafts], "reasons": list(reasons), "questions": questions, "committed": committed}
    return {"ok": True, "output": f"{name}: done\n" + json.dumps(done)}


SLICE_DONE = {"finished": True, "outcome": "tasks", "tasks": ["x/01"], "summary": "wrote the tasks"}


class SlicingTest(unittest.TestCase):
    """docs/proposals/accept-to-build.md §3.3, §3.5, build step 4: the loop writes the tasks of accepted
    proposals without them (`toSlice`), one slicing agent each, commits them on their own, and plans again."""
    run_loop = BuildLoopTest.run_loop

    def slicing(self, *names: str, plan1=None, **over) -> dict:
        """Plan 1 lists `names` to slice; each is confined, sliced and committed; plan 2 builds a task of the
        first; plan 3 has nothing left."""
        first = plan1 or {**plan([]), "toSlice": to_slice(*names)}
        base = {"plan:1": first, "plan:2": plan([task(f"{names[0]}/01")]), f"prepare:{names[0]}/01": {"ok": True, "path": "/repo"},
                f"build:{names[0]}/01": BUILT, f"integrate:{names[0]}/01": OK, f"built:{names[0]}/01": OK, "commit:2": OK,
                "plan:3": plan([])}
        for n in names:
            base.update({f"confine-slice:{n}": OK, f"slice:{n}": SLICE_DONE, f"sliced:{n}": sliced(n)})
        base.update(over)
        return base

    def test_each_proposal_to_slice_gets_one_slicing_agent_then_the_plan_runs_again(self):
        out = self.run_loop(self.slicing("invoicing", "pages"))
        p, labels, r = out["prompts"], list(out["prompts"]), out["result"]
        for n in ("invoicing", "pages"):
            self.assertIn(f"run exactly `discipline build prepare --slice {n}`", p[f"confine-slice:{n}"])
            self.assertEqual(out["types"][f"slice:{n}"], "discipline:builder")
            # The slicing agent runs `discipline prompt slicer` and follows it (task harness-independence/01).
            self.assertEqual(command_of(p[f"slice:{n}"]), ["slicer", n])
            sliced_prompt = rendered(out, f"slice:{n}")
            self.assertIn("`discipline doc tasks`", sliced_prompt)
            self.assertIn(f"Change only docs/tasks/{n}/ and, for a return, docs/proposals/{n}.md", sliced_prompt)
            self.assertIn(f"discipline proposals return {n}", sliced_prompt)
            self.assertIn(f"run exactly `discipline build integrate --slice {n} --commit`", p[f"sliced:{n}"])  # agents commit
            # confined, sliced, then committed, in that order, one proposal after the other
            self.assertLess(labels.index(f"confine-slice:{n}"), labels.index(f"slice:{n}"))
            self.assertLess(labels.index(f"slice:{n}"), labels.index(f"sliced:{n}"))
        self.assertLess(labels.index("sliced:invoicing"), labels.index("confine-slice:pages"))
        # the plan again, before anything is built: the tasks' commit precedes the first build
        self.assertLess(labels.index("sliced:pages"), labels.index("plan:2"))
        self.assertLess(labels.index("plan:2"), labels.index("prepare:invoicing/01"))
        self.assertEqual(r["sliced"], [{"proposal": "invoicing", "tasks": ["invoicing/01"], "drafts": []},
                                       {"proposal": "pages", "tasks": ["pages/01"], "drafts": []}])
        self.assertEqual((r["built"], r["committed"], r["stopped"]), (["invoicing/01"], ["invoicing/01"], "nothing left to build"))
        self.assertIn("wrote 1 task for invoicing (committed abc1234)", out["logs"])
        # the run's record counts the slicing agents with every other agent it spawned
        self.assertEqual(out["result"]["run"]["agents"], len(p))

    def test_a_proposal_is_sliced_once_per_run(self):
        out = self.run_loop(self.slicing("invoicing", **{"plan:2": {**plan([]), "toSlice": to_slice("invoicing")}}))
        self.assertEqual([l for l in out["prompts"] if l.startswith("slice:")], ["slice:invoicing"])
        self.assertEqual(out["result"]["stopped"], "nothing left to build")

    def test_when_the_user_commits_the_tasks_are_written_and_not_committed(self):
        first = {**plan([], by="user"), "toSlice": to_slice("invoicing")}
        out = self.run_loop(self.slicing("invoicing", plan1=first, **{"sliced:invoicing": sliced("invoicing", committed=""),
                                                                      "plan:2": plan([], by="user")}))
        self.assertIn("run exactly `discipline build integrate --slice invoicing`", out["prompts"]["sliced:invoicing"])
        self.assertNotIn("--commit", out["prompts"]["sliced:invoicing"])
        self.assertIn("wrote 1 task for invoicing", out["logs"])

    def test_drafts_are_named_as_waiting_for_a_session(self):
        out = self.run_loop(self.slicing("invoicing", **{"sliced:invoicing": sliced("invoicing", tasks=("01", "02"), drafts=("02",))}))
        self.assertIn("wrote 2 tasks for invoicing (1 draft, waiting for a session: invoicing/02) (committed abc1234)", out["logs"])
        self.assertEqual(out["result"]["sliced"][0]["drafts"], ["invoicing/02"])

    def test_a_returned_proposal_is_committed_logged_with_its_reasons_and_the_loop_goes_on(self):
        back = sliced("invoicing", outcome="returned", reasons=["Build step 2: what done looks like"], questions=1)
        out = self.run_loop(self.slicing("invoicing", "pages", **{
            "slice:invoicing": {"finished": True, "outcome": "returned", "reasons": ["Build step 2"], "summary": "returned"},
            "sliced:invoicing": back, "plan:2": plan([task("pages/01")]), "prepare:pages/01": {"ok": True, "path": "/repo"},
            "build:pages/01": BUILT, "integrate:pages/01": OK, "built:pages/01": OK}))
        r, labels = out["result"], list(out["prompts"])
        self.assertIn("discipline build integrate --slice invoicing --commit", out["prompts"]["sliced:invoicing"])  # its "Return" commit
        self.assertEqual(r["returned"], [{"proposal": "invoicing", "reasons": ["Build step 2: what done looks like"], "questions": 1}])
        self.assertIn("invoicing is returned to its author (committed abc1234): Build step 2: what done looks like", out["logs"])
        self.assertIn("slice:pages", labels)  # the next proposal is sliced
        self.assertEqual((r["committed"], r["stopped"]), (["pages/01"], "nothing left to build"))  # and built

    def test_a_failed_slicing_agent_stops_the_loop_with_nothing_built(self):
        for failed in (None, {"finished": False, "summary": "", "problems": ["the build steps name no paths"]}):
            with self.subTest(failed=failed):
                out = self.run_loop(self.slicing("invoicing", "pages", **{"slice:invoicing": failed,
                                                                          "sliced:invoicing": {"ok": False, "output": "held back as drafts: invoicing/01"}}))
                p, r = out["prompts"], out["result"]
                # released, and what it wrote held back as drafts
                self.assertIn("run exactly `discipline build integrate --slice invoicing --failed`", p["sliced:invoicing"])
                for label in ("slice:pages", "plan:2", "prepare:invoicing/01"):
                    self.assertNotIn(label, p)
                self.assertIn("the tasks of invoicing are not written", r["stopped"])
                self.assertIn("nothing of it is built", r["stopped"])
                if failed:
                    self.assertIn("the build steps name no paths", r["stopped"])
                self.assertEqual((r["built"], r["sliced"]), ([], []))
                self.assertIn("held back as drafts", r["failures"][0]["why"])

    def test_a_slicing_that_leaves_neither_tasks_nor_a_return_stops_the_loop(self):
        refused = {"ok": False, "output": "the tasks of invoicing are not written: it left neither tasks under docs/tasks/invoicing/ nor a return"}
        for step in (refused, None, {"ok": True, "output": "no JSON"}):
            with self.subTest(step=step):
                out = self.run_loop(self.slicing("invoicing", **{"sliced:invoicing": step}))
                r = out["result"]
                self.assertNotIn("plan:2", out["prompts"])
                self.assertIn("the tasks of invoicing are not written", r["stopped"])
                self.assertEqual(r["built"], [])
        self.assertIn("left neither tasks", self.run_loop(self.slicing("invoicing", **{"sliced:invoicing": refused}))["result"]["stopped"])

    def test_a_slicing_that_cannot_be_confined_does_not_run(self):
        out = self.run_loop(self.slicing("invoicing", **{"confine-slice:invoicing": {"ok": False, "output": "acceptance not committed"}}))
        self.assertNotIn("slice:invoicing", out["prompts"])
        self.assertIn("could not confine the slicing: acceptance not committed", out["result"]["stopped"])

    def test_skipped_proposals_are_logged_once_per_run(self):
        skipped = [{"proposal": "billing", "why": "no accepted-by"}]
        out = self.run_loop(self.slicing("invoicing", plan1={**plan([]), "toSlice": to_slice("invoicing"), "skipped": skipped},
                                         **{"plan:2": {**plan([task("invoicing/01")]), "skipped": skipped},
                                            "plan:3": {**plan([]), "skipped": skipped}}))
        line = "billing is accepted without tasks, and the loop doesn't write them: no accepted-by"
        self.assertEqual(out["logs"].count(line), 1)
        self.assertEqual(out["result"]["skipped"], skipped)
        self.assertNotIn("confine-slice:billing", out["prompts"])



class OverlappingSliceTest(unittest.TestCase):
    """docs/proposals/tasks-cover-their-files.md §3.7, task 03: the loop's `build integrate --slice` refuses a
    slicing whose tasks share a path with no order between them, and holds them back as drafts; ordered,
    it is accepted. Real git repositories (the step the loop runs after its slicing agent)."""

    def setUp(self):
        self.repo = Repo()
        self.repo.write("docs/proposals/invoicing.md", PROPOSAL_TEXT)
        self.repo.commit("propose invoicing")
        self.assertEqual(self.repo.run("proposals", "accept", "invoicing", "--by", "maintainer").returncode, 0)
        self.repo.git("add", "-A")
        self.repo.git("commit", "-q", "-m", "Accept invoicing\n\nProposal: invoicing\nAccepted-by: maintainer")

    def tearDown(self):
        self.repo.close()

    def ok(self, *args: str) -> str:
        r = self.repo.run(*args)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def status_of(self, rel: str) -> str:
        line = next(l for l in (self.repo.root / rel).read_text().splitlines() if l.startswith("status:"))
        return line.split(":", 1)[1].split("#")[0].strip()

    def test_two_overlapping_unordered_tasks_are_refused_and_held_back_as_drafts(self):
        before = self.repo.git("rev-parse", "HEAD")
        self.ok("build", "prepare", "--slice", "invoicing")
        a = self.ok("tasks", "new", "Numbers", "--proposal", "invoicing", "--owns", "src/billing/", "tests/test_billing.py").strip()
        b = self.ok("tasks", "new", "Pages", "--proposal", "invoicing", "--owns", "src/pages/", "tests/test_billing.py").strip()
        r = self.repo.run("build", "integrate", "--slice", "invoicing", "--commit")
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn("the tasks of invoicing are not written: tasks that share a path must be ordered: tasks invoicing/01 "
                      "and invoicing/02 of one proposal both own tests/test_billing.py with no order between them: "
                      f"add `depends-on: [invoicing/01]` to {b}", r.stderr)
        self.assertIn("held back as drafts: invoicing/01, invoicing/02", r.stderr)
        self.assertEqual((self.status_of(a), self.status_of(b)), ("draft", "draft"))
        self.assertEqual(self.repo.git("rev-parse", "HEAD"), before)  # nothing committed
        self.assertFalse((self.repo.root / ".claude/build/task.json").exists())  # the guard is released

    def test_ordered_they_are_accepted_and_committed(self):
        self.ok("build", "prepare", "--slice", "invoicing")
        self.ok("tasks", "new", "Numbers", "--proposal", "invoicing", "--owns", "src/billing/", "tests/test_billing.py")
        self.ok("tasks", "new", "Totals", "--proposal", "invoicing", "--owns", "src/billing/totals.py")  # under 01's folder
        self.ok("tasks", "new", "Pages", "--proposal", "invoicing", "--owns", "tests/test_billing.py", "--depends-on", "invoicing/02")
        self.repo.write("docs/tasks/invoicing/02-totals.md", (self.repo.root / "docs/tasks/invoicing/02-totals.md").read_text()
                        .replace("depends-on: []", "depends-on: [invoicing/01]"))
        done = json.loads(self.ok("build", "integrate", "--slice", "invoicing", "--commit").strip().splitlines()[-1])
        self.assertEqual((done["outcome"], done["tasks"], done["drafts"]), ("tasks", ["invoicing/01", "invoicing/02", "invoicing/03"], []))
        self.assertTrue(done["committed"])
        self.assertEqual(self.status_of("docs/tasks/invoicing/03-pages.md"), "ready")

    def test_the_slicer_is_told_to_order_them(self):
        r = LoopRepo(plan([])["settings"])
        try:
            text = r.ok("prompt", "slicer", "invoicing")
        finally:
            r.close()
        self.assertIn("tasks that own the same path, or one a folder of the other's path, must be ordered with "
                      "`--depends-on`, or the loop refuses the slicing", text)

if __name__ == "__main__":
    unittest.main()
