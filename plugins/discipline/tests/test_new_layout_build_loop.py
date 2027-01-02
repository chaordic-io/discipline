"""tests/test_build_loop.py's suites on the 0.9 layout (.discipline/review/, .discipline/build/, the configs at the top
of .discipline/, AGENTS.md): the same tests, with their repositories made there (tests/test_team.py
`NewLayout`), so both layouts keep working through 0.9.x (docs/proposals/agents-md-and-discipline-home.md §3.5,
§5)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_build_loop  # noqa: E402
from test_team import on_new_layout  # noqa: E402

# The tests that run a workflow script, which writes its input and record files at the pre-0.9 places itself.
WORKFLOWS = (
    "BuildLoopTest.test_a_failed_verification_gets_one_repair",
    "BuildLoopTest.test_a_failing_batch_gate_gets_one_repair_over_every_task_then_review_and_commit_again",
    "BuildLoopTest.test_a_repair_reporting_needs_paths_leads_to_a_widening_and_a_second_build",
    "BuildLoopTest.test_every_agent_step_is_recorded_with_its_role_model_hash_inputs_and_result",
    "BuildLoopTest.test_every_run_ends_by_logging_itself_with_build_record",
)
WHY = ("the workflow scripts (workflows/*.js) still name the pre-0.9 places until "
       "docs/proposals/agents-md-and-discipline-home.md §6 step 5")
globals().update(on_new_layout(test_build_loop, skip=WORKFLOWS, why=WHY))

if __name__ == "__main__":
    unittest.main()
