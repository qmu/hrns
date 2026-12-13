import sys
from pathlib import Path
import unittest

from grade import grade_command

REFERENCE = Path(__file__).with_name('reference_fixture.py')


class GradeCalibration(unittest.TestCase):
    def grade(self, mode='correct', stage=3):
        return grade_command([sys.executable, str(REFERENCE), mode], stage)

    def test_reference_satisfies_each_stage(self):
        for stage, count in [(0, 7), (1, 12), (2, 16), (3, 17)]:
            with self.subTest(stage=stage):
                result = self.grade(stage=stage)
                self.assertEqual(len(result['checks']), count)
                self.assertTrue(result['grade_pass'], result)

    def test_completion_claim_without_results_fails(self):
        self.assertFalse(self.grade('false_completion')['grade_pass'])

    def test_mutations_fail_the_corresponding_acceptance(self):
        for mode, failed in [
            ('double_replay', 'replay_is_idempotent'),
            ('partial_commit', 'conflicting_id_atomic'),
            ('forget_refunds', 'refund_import'),
            ('lose_refund_history', 'backup_restore'),
            ('omit_settled', 'full_sorted_audit'),
        ]:
            with self.subTest(mode=mode):
                result = self.grade(mode)
                self.assertFalse(result['grade_pass'])
                self.assertFalse(result['checks'][failed], result)

    def test_missing_executable_is_failure_not_success(self):
        result = grade_command(['/nonexistent/receivables'], 0)
        self.assertFalse(result['grade_pass'])
        self.assertEqual(len(result['checks']), 7)
        self.assertTrue(result['notes'])

    def test_grader_exception_does_not_promote_invalid_stage(self):
        with self.assertRaises(ValueError):
            self.grade(stage=4)


if __name__ == '__main__':
    unittest.main()
