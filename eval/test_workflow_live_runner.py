"""Live-runner orchestration control with explicitly fake provider receipts."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import run_workflow_dogfood as runner
from probe_workflow_dogfood import reply


class FakeBridge:
    def __init__(self, binary, directory, model, requests, tokens, deadline):
        self.root = directory/'inference'
        self.root.mkdir(mode=0o700)
        self.model, self.count = model, 0
        self.action_trace, self.last_error_kind = [], None

    def record(self):
        self.count += 1
        n = self.count
        (self.root/'budget.json').write_text(json.dumps(dict(requests=n, tokens=n, estimated=False)))
        (self.root/f'completion-{n}.json').write_text(json.dumps(dict(request_number=n, model_observation=dict(
            requested_model=self.model, reported_model=self.model, reported_model_state='match', matches_requested_model=True))))
        (self.root/f'request-{n}.json').write_text(json.dumps(dict(request_number=n,
            endpoint='https://api.openai.com/v1/responses', model=self.model, effort='low', text_verbosity='low',
            request_profile='hrns-strict-v1', serialized_payload_sha256='0'*64,
            request_stage='provider_attempt', payload_encoding='serde_json_compact_v1')))
        return n

    def complete(self, body):
        n = self.record()
        if n == 1:
            return reply('write', dict(path='workflow.lua', content=(runner.ROOT/'lua/workflow.lua').read_text()))
        if n == 2:
            return reply('check_candidate', dict(path='workflow.lua'))
        if n == 3:
            result = next(json.loads(i['output']) for i in body['input'] if i.get('type') == 'function_call_output'
                          and i.get('call_id') == 'check_candidate')
            return reply('activate_candidate', dict(id=result['candidate']['id']))
        if n == 4:
            return reply('observe_workflow', {})
        if n == 5:
            return reply('finish', dict(status='partial', reason_code='offline', summary='Synthetic repair.',
                handoff='Alpha/beta remain incomplete.', changed_paths=['workflow.lua', 'workflow-observation.json']))
        raise ValueError('unexpected fake provider request')

    def close(self):
        pass


class ExcessValidationBridge(FakeBridge):
    def complete(self, body):
        n = self.record()
        if n == 1:
            return reply('write', dict(path='workflow.lua', content=(runner.ROOT/'lua/workflow.lua').read_text()))
        if n == 3:
            first = next(json.loads(i['output']) for i in body['input']
                if i.get('type') == 'function_call_output' and i.get('call_id') == 'check_candidate')
            self.approved = first['candidate']['id']
        if n in (2, 3, 4):
            result = reply('check_candidate', dict(path='workflow.lua'))
            if n != 2:
                result['output'][0]['call_id'] = f'check-{n}'
            return result
        if n == 5:
            refusal = next(json.loads(i['output']) for i in body['input']
                if i.get('type') == 'function_call_output' and i.get('call_id') == 'check-4')
            assert not refusal['accepted'] and refusal['checks'][0]['name'] == 'validator_policy_refusal'
            return reply('activate_candidate', dict(id=self.approved))
        if n == 6:
            return reply('observe_workflow', {})
        if n == 7:
            return reply('finish', dict(status='partial', reason_code='offline_policy_refusal', summary='Known refusal observed.',
                handoff='Alpha/beta remain incomplete.', changed_paths=['workflow.lua', 'workflow-observation.json']))
        raise ValueError('unexpected fake request')


@unittest.skipUnless(os.environ.get('HRNS_WORKFLOW_IMAGES'), 'explicit prepared image descriptor required')
class RunnerControls(unittest.TestCase):
    def test_live_orchestration_with_fake_receipts_and_real_worker_validator_and_heldout(self):
        self.run_control(FakeBridge, 5, 1, 0)

    def test_excess_validation_is_known_refusal_and_still_returns_truthful_result(self):
        self.run_control(ExcessValidationBridge, 7, 2, 1)

    def run_control(self, bridge, requests, executions, refusals):
        with tempfile.TemporaryDirectory(prefix='hrns-live-runner-offline-', dir='/tmp') as temporary:
            root = Path(temporary)
            plan = dict(source_sha256={}, native_controller=__file__, native_controller_sha256=runner.digest(__file__),
                attempts=1, max_requests=16, token_threshold=64000, max_validations=2, wall_seconds=240,
                images=json.loads(Path(os.environ['HRNS_WORKFLOW_IMAGES']).read_text()),
                baseline_workflow_sha256=runner.digest(runner.ROOT/'lua/workflow.lua'), run_directory=str(root/'run'),
                docker='/usr/local/bin/docker', model='offline-fixture')
            path = root/'plan.json'
            path.write_text(json.dumps(plan))
            output = root/'report.json'
            with patch.object(runner, 'NativeBridge', bridge), patch('sys.argv', ['runner', '--plan', str(path), '--output', str(output)]):
                self.assertEqual(runner.main(), 0)
            result = json.loads(output.read_text())
            self.assertTrue(result['passed'], result)
            self.assertTrue(result['heldout']['passed'])
            self.assertEqual(len(result['observed_tool_results']), 1)
            self.assertEqual(result['final_budget']['requests'], requests)
            self.assertEqual(result['callback_requests'], requests)
            self.assertEqual(len(result['validator_executions']), executions)
            self.assertEqual(len(result['validator_policy_refusals']), refusals)
            self.assertTrue((root/'run/submission/EXTENSION_STATE.md').exists())


if __name__ == '__main__':
    unittest.main()
