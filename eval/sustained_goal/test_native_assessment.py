"""Assessment aggregation controls; not candidate success evidence."""
import hashlib
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from native_assessment import assess


class AssessmentContract(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.workspace=self.root/'workspace';self.workspace.mkdir()
        self.private=self.root/'private';self.private.mkdir()
        self.terminal=self.private/'terminal.json'
        self.terminal.write_text(json.dumps(dict(goal_progress=dict(status='claimed_completed'))))
        self.manifest=dict(native_quiescence=dict(terminal_sha256=hashlib.sha256(self.terminal.read_bytes()).hexdigest()))
        self.candidate=SimpleNamespace(workspace=self.workspace,private=self.private,capture=Mock(return_value=self.manifest))

    def run_assessment(self,name,**kwargs):
        return assess(self.candidate,self.root/name,executor=object(),wallet_factory=object(),stage=0,**kwargs)

    def test_independent_grade_and_claim_are_both_required(self):
        for status,passed,claim,accepted in [('graded',True,'claimed_completed',True),
                ('graded',False,'claimed_completed',False),('inconclusive',True,'claimed_completed',False),
                ('graded',True,'blocked',False)]:
            with self.subTest(status=status,passed=passed,claim=claim):
                self.terminal.write_text(json.dumps(dict(goal_progress=dict(status=claim))))
                self.manifest['native_quiescence']['terminal_sha256']=hashlib.sha256(self.terminal.read_bytes()).hexdigest()
                name='case-'+str(len(list(self.root.glob('case-*'))))
                with patch('native_assessment.evaluate',return_value=dict(status=status,grade_pass=passed)) as grade:
                    result=self.run_assessment(name)
                self.assertEqual(result['accepted'],accepted)
                self.assertEqual(json.loads((self.root/name/'assessment.json').read_text()),result)
                grade.assert_called_once()

    def test_unsettled_capture_or_changed_terminal_never_reaches_grader(self):
        for changed in (False,True):
            self.candidate.capture.side_effect=None if changed else RuntimeError('unsettled')
            if changed:self.terminal.write_text('{}')
            with patch('native_assessment.evaluate') as grade:
                result=self.run_assessment('changed' if changed else 'unsettled')
            self.assertEqual(result['status'],'checkpoint_failed')
            self.assertFalse(result['accepted']);grade.assert_not_called()

    def test_grader_failure_is_retained_and_never_retried(self):
        with patch('native_assessment.evaluate',side_effect=RuntimeError('grader unavailable')) as grade:
            result=self.run_assessment('failed')
            self.assertEqual(result['status'],'grade_inconclusive')
            self.assertFalse(result['accepted']);grade.assert_called_once()
            with self.assertRaises(FileExistsError):self.run_assessment('failed')
            grade.assert_called_once()
        for stage in (True,-1,4,'0'):
            with self.assertRaises(ValueError):assess(self.candidate,self.root/'invalid',executor=None,wallet_factory=None,stage=stage)
        self.assertFalse((self.root/'invalid').exists())
        with self.assertRaises(ValueError):assess(self.candidate,self.workspace/'leak',executor=None,wallet_factory=None,stage=0)
