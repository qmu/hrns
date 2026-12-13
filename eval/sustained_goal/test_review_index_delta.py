import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from live_review_index_delta import assembled,run,summarize,DATA

class IndexDelta(unittest.TestCase):
    def test_pairs_differ_only_by_bound_index_and_alternate_order(self):
        rows,mapping=assembled('fixture-reviewer');self.assertEqual(len(rows),16)
        self.assertEqual([r['arm'] for r in mapping[:4]],['baseline','indexed','indexed','baseline'])
        for i in range(0,16,2):
            one,two=copy.deepcopy(rows[i]['context']),copy.deepcopy(rows[i+1]['context'])
            one.pop('observations_sha256');two.pop('observations_sha256')
            one['observations'].pop('command_index',None);two['observations'].pop('command_index',None)
            self.assertEqual(one,two)
            self.assertNotEqual(rows[i]['input_sha256'],rows[i+1]['input_sha256'])
            self.assertEqual(rows[i]['policy_sha256'],rows[i+1]['policy_sha256'])

    def test_scoring_cannot_hide_false_support_or_missing_pairs(self):
        rows,mapping=assembled('fixture-reviewer');labels={c['id']:c['expected'] for c in json.loads(DATA.read_text())['cases']}
        records=[]
        for m in mapping:
            prediction=labels[m['case']] if m['arm']=='baseline' else {k:'supported' for k in labels[m['case']]}
            records.append(dict(id=m['id'],status='reviewed',decisions=prediction,totals=dict(tokens=100,micro_usd=50)))
        score=summarize(dict(status='completed',unresolved=0,cases=records),mapping)
        self.assertEqual(score['arms']['baseline']['exact_reports'],8)
        self.assertEqual(score['arms']['indexed']['exact_reports'],2)
        self.assertEqual(score['arms']['indexed']['false_full_acceptance'],6)
        self.assertFalse(score['registered_development_win']);self.assertFalse(score['full_task_enrollment'])
        score=summarize(dict(status='stopped',unresolved=1,cases=[]),mapping)
        self.assertEqual(score['arms']['indexed']['invalid_or_missing'],8)
        self.assertFalse(score['registered_development_win'])

    def test_dispatch_passes_validated_rows_without_check_only_calls(self):
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)/'plan.json';path.write_text('{}');rows=[{'fixture':'row'}]
            with patch('live_review_index_delta.validate',return_value=rows),patch('live_review_index_delta.execute',return_value={'fixture':'ok'}) as execute:
                self.assertEqual(run(path),{'fixture':'ok'});execute.assert_called_once_with(path,{},rows)
                execute.reset_mock();self.assertEqual(run(path,True),dict(status='registered',requests=0));execute.assert_not_called()
