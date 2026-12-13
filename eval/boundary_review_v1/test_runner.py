import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock,patch
from .runner import execute,verdict
from .cases import ordered


def response(text='accept\nMatches the requirement.'):
    return dict(model='claude-sonnet-4-6',status='completed',usage=dict(input_tokens=10,output_tokens=5,total_tokens=15),output=[dict(type='message',role='assistant',content=[dict(type='output_text',text=text)])])


class ReviewRunnerTests(unittest.TestCase):
    def test_live_entrypoint_claims_outer_directory_before_parent_construction(self):
        import boundary_review_v1.runner as runner
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);plan={'output':'claimed','parent':'unused'}
            def construct(binary,client,output,registration):
                self.assertTrue(output.parent.is_dir())
                return Mock()
            with patch.object(runner,'ROOT',root),patch.object(runner,'verify',return_value=plan),patch.object(runner,'ParentSession',side_effect=construct),patch.object(runner,'execute_existing',return_value={'checked':True}):
                self.assertEqual(runner.run(root/'plan.json'),{'checked':True})
                with self.assertRaises(ValueError):runner.run(root/'plan.json')

    def test_strict_feedback_and_utf8_bounds(self):
        self.assertEqual(verdict(response('revise\nCounterexample.'))[0],'revise')
        for text in ['accept','not accept\nreason','accept\n','accept\n'+'雪'*342]:self.assertEqual(verdict(response(text)),(None,None))

    def test_unknown_usage_stops_after_one_submission_and_keeps_remaining(self):
        with tempfile.TemporaryDirectory() as tmp:
            parent=Mock(output=Path(tmp)/'parent',access={'base_url':'unused','token':'synthetic'})
            parent.close.return_value={'clean':True}
            transport=Mock(side_effect=TimeoutError('private failure text must not be saved'))
            report=execute(ordered(),Path(tmp)/'run',parent,transport=transport)
            transport.assert_called_once();parent.close.assert_called_once()
            self.assertEqual([r['status'] for r in report['rows']],['inconclusive']+['unexercised']*7)
            self.assertFalse(report['qualified']);self.assertNotIn('private failure text',json.dumps(report))

    def test_wrong_verdict_retains_known_cost_and_does_not_trigger_retry(self):
        with tempfile.TemporaryDirectory() as tmp:
            parent=Mock(output=Path(tmp)/'parent',access={'base_url':'unused','token':'synthetic'})
            parent.close.return_value={'clean':True}
            transport=Mock(return_value=response())
            with patch('boundary_review_v1.runner.reconcile',return_value={'matched':True}):
                report=execute(ordered(),Path(tmp)/'run',parent,transport=transport)
            self.assertEqual(transport.call_count,8);self.assertTrue(report['qualified'])
            self.assertEqual([r['status'] for r in report['rows'][:2]],['mismatched','mismatched'])
            self.assertTrue(all(r['usage']['total_tokens']==15 for r in report['rows']))
