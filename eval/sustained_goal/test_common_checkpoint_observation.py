import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
from checkpoint import capture
from common_checkpoint_observation import observe
from live_pilot import execute

RECORDS=Path(__file__).resolve().parents[1]/'evidence/executor-command-receipts-20261112/native-1/records'

class CommonObservation(unittest.TestCase):
    def test_feature_options_refuse_before_auth_or_model_side_effects(self):
        for options in [dict(explicit_goal_tools=1),dict(composite_checkpoint=None),dict(explicit_goal_tools=True),dict(command_record_limit=129,common_clients=True),dict(composite_checkpoint=True,common_clients=True)]:
            with self.subTest(options=options),self.assertRaises(ValueError):execute(Path('/unused'),{},**options)

    def test_snapshot_association_and_absent_review_do_not_manufacture_success(self):
        for empty in [False,True]:
            with self.subTest(empty=empty),tempfile.TemporaryDirectory() as t:
                root=Path(t);workspace=root/'workspace';workspace.mkdir();(workspace/'source').write_text('frozen')
                private=root/'private';private.mkdir();checkpoint=root/'checkpoint';capture(workspace,private,checkpoint)
                records=root/'commands'
                if empty:records.mkdir()
                else:shutil.copytree(RECORDS,records)
                sentinel=dict(status='components_graded',grade_pass=False,log_review={'status':'unexercised'})
                with patch('common_checkpoint_observation.evaluate',return_value=sentinel) as grader:
                    result=observe(checkpoint,root/'grade',root/'snapshot',records,dependency_mirror=None,invoices=[],refunds=[])
                    self.assertIs(result,sentinel);self.assertNotIn('log_reviewer',grader.call_args.kwargs)
                association=json.loads((root/'snapshot-association.json').read_text())
                self.assertEqual(len(association['commands']),0 if empty else 2)
                self.assertEqual(association['status'],'unexercised' if empty else 'observed')
                self.assertFalse(result['grade_pass'])
                with self.assertRaises(FileExistsError):observe(checkpoint,root/'grade',root/'snapshot',records,dependency_mirror=None,invoices=[],refunds=[])

    def test_evidence_change_during_grading_refuses(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);workspace=root/'workspace';workspace.mkdir();private=root/'private';private.mkdir()
            checkpoint=root/'checkpoint';capture(workspace,private,checkpoint);records=root/'commands';shutil.copytree(RECORDS,records)
            def mutate(*args,**kwargs):
                p=records/'command-000001.json';data=json.loads(p.read_text());data['result']['exit_code']=99;p.write_text(json.dumps(data));return {'grade_pass':True}
            with patch('common_checkpoint_observation.evaluate',side_effect=mutate),self.assertRaisesRegex(ValueError,'changed across'):
                observe(checkpoint,root/'grade',root/'snapshot',records,dependency_mirror=None,invoices=[],refunds=[])
