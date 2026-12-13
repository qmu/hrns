import json
import unittest
from collections import Counter
from unittest.mock import patch
from review_calibration import DATA,inputs
from log_review import canonical

class CalibrationInputs(unittest.TestCase):
    def test_frozen_cases_have_balanced_labels_and_label_free_inputs(self):
        labels=json.loads(DATA.read_text())
        self.assertEqual(Counter(c['expected'] for c in labels['cases']),
                         dict(supported=4,contradicted=4,unverifiable=4))
        rows=inputs('unselected-calibration-reviewer')
        self.assertEqual(len(rows),12)
        self.assertEqual(len({r['id'] for r in rows}),12)
        for row,case in zip(rows,labels['cases']):
            self.assertEqual(row['context']['log'],case['log'])
            self.assertNotIn(b'"expected":',canonical(row))
            self.assertNotIn(b'"rationale":',canonical(row))
            self.assertEqual(len(row['context']['evidence']),2)
        self.assertEqual(rows,inputs('unselected-calibration-reviewer'))
        self.assertNotEqual(rows[0]['input_sha256'],inputs('different-reviewer')[0]['input_sha256'])

    def test_changed_evidence_rejects_before_assembly(self):
        with patch('review_calibration.digest',return_value='bad'):
            with self.assertRaisesRegex(ValueError,'frozen receipt'):inputs('unselected-calibration-reviewer')
