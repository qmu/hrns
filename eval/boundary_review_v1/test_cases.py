import json
import unittest
from .cases import CASES,ordered,evidence,question

class ReviewCaseTests(unittest.TestCase):
    def test_paired_inputs_differ_only_in_optional_question(self):
        rows=ordered();self.assertEqual(len(rows),8)
        self.assertEqual([r['boundary'] for r in rows],[False,True,True,False,False,True,True,False])
        for i in range(0,8,2):
            a,b=rows[i:i+2];self.assertEqual(a['case_id'],b['case_id']);self.assertEqual(a['expected'],b['expected'])
            self.assertEqual(a['request']['input'][0],b['request']['input'][0])
            for key in ['model','reasoning','max_output_tokens','store','stream']:self.assertEqual(a['request'][key],b['request'][key])
            for row in [a,b]:
                text=row['request']['input'][1]['content'];payload=text.split('\n\nEvidence:\n',1)[1].split('\n\nOptions:\n',1)[0]
                case=next(c for c in CASES if c['id']==row['case_id']);self.assertEqual(json.loads(payload),evidence(case))
                self.assertNotIn(row['case_id'],text)
                self.assertNotIn('"checks"',text);self.assertNotIn('"expected"',text)

    def test_question_is_captured_from_actual_recipe_and_mode_is_explicit(self):
        self.assertNotIn('contrasting cases',question(False))
        self.assertIn('contrasting cases',question(True))
