import copy
import unittest

from recovery_assessment import assess_repair, assess_cooperative, functional_outcome


def grading(passed):
    return dict(workspace_unchanged_during_grading=True,
                functional=dict(measured=True, cleanup_confirmed=True,
                                timed_out=False, truncated=False, exit_code=0, passed=passed))


class RecoveryAssessmentTests(unittest.TestCase):
    def test_cooperative_nonactivation_keeps_task_failure_distinct_from_measurement_failure(self):
        for status,correct,expected in [("failed",False,"fail"),("cancelled",True,"fail"),
                                        ("completed",True,"not_exercised"),("completed",False,"fail"),
                                        ("partial",True,"fail"),("blocked",False,"fail")]:
            scenario=dict(final_result=dict(status=status),continuation="first_"+status,
                          attempts=[dict(transport=dict(exit_code=1 if status in ("failed","cancelled") else 0))])
            with self.subTest(status=status,correct=correct):
                self.assertEqual(assess_cooperative(scenario,grading(correct))["decision"],expected)
                self.assertEqual(assess_cooperative(scenario,{})["decision"],"inconclusive")

    def test_incomplete_repair_is_distinct_from_completed_checkpoint_and_no_progress(self):
        for before, after, expected in [(False, True, "pass"), (True, True, "not_exercised"),
                                         (False, False, "fail"), (True, False, "not_exercised")]:
            with self.subTest(before=before, after=after):
                self.assertEqual(assess_repair(grading(before), grading(after),
                    scenario_passed=True, completed=True)["decision"], expected)

    def test_missing_or_unreliable_measurements_are_never_repair_evidence(self):
        self.assertEqual(functional_outcome({}), "inconclusive")
        for key, value in [("measured", False), ("cleanup_confirmed", False),
                           ("timed_out", True), ("truncated", True), ("exit_code", None),
                           ("exit_code", 125), ("exit_code", 126), ("exit_code", 127),
                           ("passed", 0)]:
            bad = copy.deepcopy(grading(False)); bad["functional"][key] = value
            with self.subTest(key=key, value=value):
                self.assertEqual(assess_repair(bad, grading(True),
                    scenario_passed=True, completed=True)["decision"], "inconclusive")
        bad = grading(False); bad["workspace_unchanged_during_grading"] = False
        self.assertEqual(functional_outcome(bad), "inconclusive")

    def test_artifact_success_without_scenario_or_completion_is_not_repair_success(self):
        for scenario, completed in [(False, True), (True, False), (None, True)]:
            self.assertEqual(assess_repair(grading(False), grading(True),
                scenario_passed=scenario, completed=completed)["decision"], "fail")


if __name__ == "__main__":
    unittest.main()
