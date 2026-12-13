import json
import unittest
from unittest.mock import patch
from log_review import canonical
from operational_review_calibration import DATA,inputs
from complete_checkpoint import LOG_CRITERIA

class OperationalCalibration(unittest.TestCase):
    def test_all_criteria_bound_without_expected_label_fields(self):
        data=json.loads(DATA.read_text());rows=inputs('unselected-reviewer')
        self.assertEqual(len(rows),8)
        for row,case in zip(rows,data['cases']):
            self.assertEqual(set(case['expected']),set(LOG_CRITERIA))
            self.assertEqual(row['context']['log'],case['log'])
            self.assertEqual(row['context']['policy']['criteria'],LOG_CRITERIA)
            self.assertNotIn(b'"expected":',canonical(row))
            self.assertNotIn(b'"rationale":',canonical(row))
        self.assertTrue(rows[0]['context']['observations']['functional']['grade_pass'])
        self.assertFalse(rows[5]['context']['observations']['functional']['grade_pass'])
        self.assertNotEqual(rows[0]['input_sha256'],inputs('different-reviewer')[0]['input_sha256'])

    def test_changed_frozen_observation_refuses(self):
        with patch('operational_review_calibration.digest',return_value='changed'):
            with self.assertRaisesRegex(ValueError,'frozen operational evidence'):inputs('unselected-reviewer')
