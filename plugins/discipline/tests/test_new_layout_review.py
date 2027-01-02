"""tests/test_review.py's suites on the 0.9 layout (.discipline/review/, .discipline/build/, the configs at the top
of .discipline/, AGENTS.md): the same tests, with their repositories made there (tests/test_team.py
`NewLayout`), so both layouts keep working through 0.9.x (docs/proposals/agents-md-and-discipline-home.md §3.5,
§5)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_review  # noqa: E402
from test_team import on_new_layout  # noqa: E402

# The tests that run a workflow script, which writes its input and record files at the pre-0.9 places itself.
WORKFLOWS = (
    "WorkflowBookkeepingTest.test_a_second_verifier_without_a_verdict_is_asked_again_and_then_the_finding_goes_to_the_fixer",
    "WorkflowBookkeepingTest.test_every_agent_gets_its_prompt_from_the_cli_with_the_inputs_only_the_loop_has",
    "WorkflowBookkeepingTest.test_every_agent_step_is_recorded_with_its_role_model_hash_inputs_and_result",
    "WorkflowBookkeepingTest.test_findings_keep_their_kind_and_type_and_the_run_is_passed_to_record",
)
WHY = ("the workflow scripts (workflows/*.js) still name the pre-0.9 places until "
       "docs/proposals/agents-md-and-discipline-home.md §6 step 5")
globals().update(on_new_layout(test_review, skip=WORKFLOWS, why=WHY))

if __name__ == "__main__":
    unittest.main()
