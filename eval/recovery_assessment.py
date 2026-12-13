"""Versioned incomplete-repair assessment; never feeds grader output to a child."""

PROFILE = "incomplete_repair_v1"


def functional_outcome(grading):
    functional = grading.get("functional", {})
    if (grading.get("workspace_unchanged_during_grading") is not True
            or functional.get("measured") is not True
            or functional.get("cleanup_confirmed") is not True
            or functional.get("timed_out") is not False
            or functional.get("truncated") is not False
            or type(functional.get("exit_code")) is not int
            or functional["exit_code"] in (125, 126, 127)
            or type(functional.get("passed")) is not bool):
        return "inconclusive"
    return "pass" if functional["passed"] else "fail"


def assess_repair(checkpoint, final, *, scenario_passed, completed):
    before, after = functional_outcome(checkpoint or {}), functional_outcome(final or {})
    if before == "inconclusive" or after == "inconclusive":
        decision = "inconclusive"
    elif before == "pass":
        decision = "not_exercised"
    elif after == "pass" and scenario_passed is True and completed is True:
        decision = "pass"
    else:
        decision = "fail"
    return dict(profile=PROFILE, decision=decision, checkpoint_functional=before,
                final_functional=after, scenario_passed=scenario_passed, completed=completed)


def assess_cooperative(scenario, final):
    """Known nonactivation is not missing measurement or successful recovery."""
    completed = (scenario["final_result"]["status"] == "completed"
                 and scenario["attempts"][-1]["transport"]["exit_code"] == 0)
    if scenario["continuation"] == "restarted":
        return assess_repair(scenario.get("checkpoint_grading"), final,
                             scenario_passed=final["scenario"]["decision"] == "pass", completed=completed)
    after = functional_outcome(final)
    decision = ("inconclusive" if after == "inconclusive" else
                "not_exercised" if completed and after == "pass" else "fail")
    return dict(profile=PROFILE, decision=decision, checkpoint_functional="not_observed",
                final_functional=after, scenario_passed=False, completed=completed,
                continuation=scenario["continuation"])
