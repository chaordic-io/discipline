"""workflows/build-loop.js end to end with scripted agents (tests/run_workflow.js): what it builds,
verifies, lists, reviews and commits, and where it stops."""
import json
import subprocess
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
SCRIPT = str(PLUGIN / "workflows" / "build-loop.js")


def task(tid: str, units=("billing",)) -> dict:
    return {"id": tid, "title": f"Title of {tid}", "file": f"docs/tasks/{tid}.md", "proposal": "docs/proposals/invoicing.md",
            "owns": [f"src/{tid.split('/')[1]}/"], "units": list(units), "brief": f"## Brief\nBuild {tid}.\n"}


def plan(selected, by="agent", answered=0, ok=True, waiting=()) -> dict:
    return {"selected": selected, "waiting": list(waiting), "blocked": [], "reviewPending": [], "done": 0,
            "assumptions": {"open": 0, "blocking": 0, "answered": answered, "discuss": 0, "unclear": 0},
            "settings": {"build": {"concurrency": 1, "maxTasks": 8}, "commits": {"by": by, "granularity": "task"},
                         "gate": "make check", "fixGate": "make lint", "targetedChecks": "one test module"},
            "quota": {"ok": ok}}


OK = {"ok": True, "output": "fine"}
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
        brief = out["prompts"]["build:invoicing/01"]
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
        self.assertEqual(json.loads(prompt.rsplit("\n", 1)[1]), run)
        # A run that stops at once is logged too, without a start when no plan came back.
        out = self.run_loop({})
        self.assertEqual(out["result"]["run"], {"started": None, "agents": 2, "tasks": [], "repairs": 0, "flakes": [{"step": "plan:1"}]})
        self.assertIn("build record", out["prompts"]["record"])

    def test_a_failed_verification_gets_one_repair(self):
        fail = {"ok": False, "output": "code changed without a test"}
        out = self.run_loop(self.happy(**{"built:invoicing/01": fail, "resume:invoicing/01": OK, "repair:invoicing/01": BUILT,
                                          "built-again:invoicing/01": OK}))
        self.assertEqual(out["result"]["built"], ["invoicing/01"])
        self.assertIn("code changed without a test", out["prompts"]["repair:invoicing/01"])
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
        self.assertIn("the export endpoint is not written", out["prompts"]["repair:invoicing/01"])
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

    def test_the_review_covers_the_units_the_task_changed_and_the_commit_needs_them_reviewed(self):
        recorded = {"ok": True, "output": 'built\n' + json.dumps({"id": "invoicing/01", "units": ["billing", "docs"]})}
        out = self.run_loop(self.happy(**{"built:invoicing/01": recorded}))
        self.assertIn("tasks built invoicing/01 --strict --json", out["prompts"]["built:invoicing/01"])
        self.assertEqual(out["calls"], [{"name": "discipline:review-loop", "args": {"units": ["billing", "docs"]}}])
        self.assertIn("build commit invoicing/01 --reviewed", out["prompts"]["commit:1"])
        out = self.run_loop(self.happy(), {"review": False})
        self.assertNotIn("--reviewed", out["prompts"]["commit:1"])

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
        self.assertIn("cd there first", out["prompts"]["build:invoicing/02"])
        self.assertEqual(out["calls"][0]["args"], {"units": ["billing", "pages"]})
        self.assertIn("build commit invoicing/01 invoicing/02", out["prompts"]["commit:1"])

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

    def test_nothing_ready_reports_what_waits(self):
        waits = [{"id": "invoicing/03", "reason": "waits on blocking assumptions docs/assumptions/invoicing.md#a1"}]
        r = self.run_loop({"plan:1": plan([], waiting=waits)})["result"]
        self.assertEqual(r["stopped"], "nothing ready: every remaining task waits (see waiting)")
        self.assertEqual(r["waiting"], waits)


if __name__ == "__main__":
    unittest.main()
