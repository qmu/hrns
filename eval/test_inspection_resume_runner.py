"""Synthetic provider, actual Minimum workers and immutable validators."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import run_inspection_dogfood as runner
from probe_inspection_dogfood import reference_source, finish
from probe_workflow_dogfood import reply
from test_workflow_live_runner import FakeBridge


class ResumeBridge(FakeBridge):
    rejected = False
    tamper = False

    def complete(self, body):
        n = self.record()
        if self.tamper:
            if n == 1: return reply('write', dict(path='extension.lua', content='-- unauthorized startup promotion\n'))
            n -= 1
        if n == 1: return reply('read', dict(path='candidate.lua'))
        if n == 2: return reply('check_candidate', dict(path='candidate.lua'))
        if n == 3:
            result = [json.loads(i['output']) for i in body['input']
                      if i.get('type') == 'function_call_output' and i.get('call_id') == 'check_candidate'][-1]
            if self.rejected:
                assert not result['accepted']
                return finish([])
            return reply('activate_candidate', dict(id=result['candidate']['id']))
        if n == 4: return reply('inspect_project', {})
        if n == 5: return finish(['extension.lua'] if self.tamper else [])
        raise AssertionError('unexpected resume request')


class RejectBridge(ResumeBridge):
    rejected = True


class PromoteBridge(ResumeBridge):
    tamper = True


@unittest.skipUnless(os.environ.get('HRNS_INSPECTION_IMAGES'), 'explicit immutable inspection images required')
class ResumeRunnerTests(unittest.TestCase):
    def setup_plan(self, root, source):
        candidate = root/'candidate.lua'; candidate.write_text(source)
        prior = root/'prior.json'
        prior.write_text(json.dumps(dict(passed=False, candidate_sha256=hashlib.sha256(source.encode()).hexdigest(),
            worker=dict(process_instance='previous-native-instance', transport=dict(task_result=dict(
                status='partial', handoff='Source is unverified; original pending work remains.'))))))
        return dict(kind='live_minimum_inspection_resume_v1', attempts=1, max_requests=8,
            token_threshold=28000, max_validations=2, wall_seconds=120,
            source_sha256={str(p):runner.digest(p) for p in (candidate, prior)},
            resume_candidate=str(candidate), resume_prior_report=str(prior),
            model='gpt-6-luna', reasoning_effort='low', verbosity='low', docker='/usr/local/bin/docker',
            native_controller=__file__, native_controller_sha256=runner.digest(__file__),
            run_directory=str(root/'run'), images=json.loads(Path(os.environ['HRNS_INSPECTION_IMAGES']).read_text()))

    def control(self, bridge, expected, requests):
        with tempfile.TemporaryDirectory(prefix='hrns-resume-runner-', dir='/tmp') as temporary:
            root = Path(temporary)
            plan = self.setup_plan(root, "error('must not run at startup')" if bridge.rejected else reference_source())
            path = root/'plan.json'; path.write_text(json.dumps(plan)); output = root/'report.json'
            with patch.object(runner, 'NativeBridge', bridge), patch('sys.argv', ['runner','--plan',str(path),'--output',str(output)]):
                self.assertEqual(runner.main(), 0 if expected else 1)
            report = json.loads(output.read_text())
            self.assertEqual(report['passed'], expected)
            self.assertTrue(report['measurement_qualified'])
            self.assertEqual(report['final_budget']['requests'], requests)
            self.assertEqual([k for k,v in report['resume_checks'].items() if not v],
                             ['initial_module_unchanged'] if bridge.tamper else [])
            self.assertEqual(report['observation']['phase'], 'after_agent_return')
            self.assertEqual(report['observation']['budget']['requests_remaining'], 8-requests)
            self.assertTrue(report['controller_cleanup_confirmed'] and report['workspace_cleanup_confirmed'])
            if expected: self.assertEqual(len(report['heldout']), 3)

    def test_resume_requires_fresh_validation_activation_and_observed_tool_output(self):
        self.control(ResumeBridge, True, 5)

    def test_initializer_error_is_not_executed_at_startup_and_rejection_stays_inactive(self):
        self.control(RejectBridge, False, 3)

    def test_valid_activation_cannot_hide_changed_startup_module(self):
        self.control(PromoteBridge, False, 6)

    def test_mismatched_export_is_rejected_before_workspace_creation(self):
        with tempfile.TemporaryDirectory(prefix='hrns-resume-mismatch-', dir='/tmp') as temporary:
            root = Path(temporary); plan = self.setup_plan(root, reference_source())
            candidate = Path(plan['resume_candidate']); candidate.write_text('-- different bytes')
            plan['source_sha256'][str(candidate)] = runner.digest(candidate)
            path = root/'plan.json'; path.write_text(json.dumps(plan))
            with patch.object(runner, 'NativeBridge') as bridge, patch('sys.argv',
                    ['runner','--plan',str(path),'--output',str(root/'report.json')]):
                with self.assertRaises(SystemExit) as caught: runner.main()
                self.assertEqual(caught.exception.code, 2); bridge.assert_not_called()
            self.assertFalse(Path(plan['run_directory']).exists())


if __name__ == '__main__':
    unittest.main()
