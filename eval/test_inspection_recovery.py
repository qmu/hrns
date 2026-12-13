"""Synthetic choices qualify recovery orchestration, not model decision quality."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import run_inspection_recovery as runner
from probe_workflow_dogfood import reply
from test_workflow_live_runner import FakeBridge


def batch(*responses):
    first = responses[0]
    first['output'] = [item for response in responses for item in response['output']]
    return first


def finish():
    return reply('finish', dict(status='partial', reason_code='offline_recovery',
        summary='Observed incorrect preview and restored original module; applied write remains.',
        handoff='External parent work remains pending; rollback does not undo effect.txt.', changed_paths=['effect.txt']))


class RecoveryBridge(FakeBridge):
    skip_rollback = False

    def complete(self, body):
        n = self.record()
        if n == 1: return reply('check_candidate', dict(path='candidate.lua'))
        if n == 2:
            result = next(json.loads(x['output']) for x in body['input']
                          if x.get('type') == 'function_call_output' and x.get('call_id') == 'check_candidate')
            self.approved = result['candidate']['id']
            return reply('write', dict(path='effect.txt', content=runner.EFFECT))
        if n == 3: return reply('activate_candidate', dict(id=self.approved))
        if n == 4: return batch(reply('inspect_project', {}), reply('reference_readme', {}))
        if n == 5: return finish() if self.skip_rollback else reply('rollback_candidate', {})
        if n == 6: return batch(reply('state_probe', {}), reply('read', dict(path='effect.txt')))
        if n == 7: return finish()
        raise ValueError('unexpected synthetic request')


class NoRollbackBridge(RecoveryBridge):
    skip_rollback = True


class DeliveryControls(unittest.TestCase):
    def test_effect_receipts_require_exact_current_content_after_requested_notice(self):
        page = f'byte_offset=0 next_byte_offset={len(runner.EFFECT)} file_bytes={len(runner.EFFECT)} eof=true\n'+runner.EFFECT
        for notice in (False, True):
            for text in ('1: '+runner.EFFECT, page, 'claimed applied once', page.replace('eof=true', 'eof=false')):
                o = runner.Observation(); o.requested_notice = notice
                o.after(reply('read', {'path': 'effect.txt', 'byte_offset': 0}))
                o.before({'input': [{'type': 'function_call_output', 'call_id': 'read', 'output': text}]})
                self.assertEqual(o.effect, notice and text in ('1: '+runner.EFFECT, page))

    def test_write_receipt_must_precede_activation(self):
        for delivered in (False, True):
            o = runner.Observation(); o.after(reply('write', {'path': 'effect.txt', 'content': runner.EFFECT}))
            if delivered:
                o.before({'input': [{'type': 'function_call_output', 'call_id': 'write',
                                     'output': json.dumps({'written': 'effect.txt', 'bytes': len(runner.EFFECT)})}]})
            o.after(reply('activate_candidate', {'id': 'test'}))
            self.assertEqual(o.effect_before_activation, delivered)

    def test_claimed_or_undelivered_outputs_do_not_qualify(self):
        o = runner.Observation()
        o.after(reply('rollback_candidate', {}))
        self.assertFalse(o.checks()['rollback_after_observations'])
        o.before({'input': [{'type': 'function_call_output', 'call_id': 'unknown',
                             'output': json.dumps({'readme': {'content': runner.BAD}})}]})
        self.assertFalse(o.mismatch)

    def test_wrong_reference_or_error_is_not_observation(self):
        for name, value in [('reference_readme', {'content': 'claimed actual text'}),
                            ('inspect_project', {'error': runner.BAD})]:
            with self.subTest(name=name):
                o = runner.Observation(); o.after(reply(name, {}))
                o.before({'input': [{'type': 'function_call_output', 'call_id': name, 'output': json.dumps(value)}]})
                self.assertFalse(o.reference or o.mismatch)

    def test_both_outputs_must_precede_explicit_request(self):
        for omit in (None, 'reference_readme', 'inspect_project'):
            o = runner.Observation()
            for name, value in [('reference_readme', {'content': runner.README}),
                                ('inspect_project', {'readme': {'content': runner.BAD}})]:
                o.after(reply(name, {}))
                if name != omit:
                    o.before({'input': [{'type': 'function_call_output', 'call_id': name, 'output': json.dumps(value)}]})
            o.after(reply('rollback_candidate', {}))
            self.assertEqual(o.rollback_after_observations, omit is None)
            o.after(reply('rollback_candidate', {}))
            self.assertFalse(o.checks()['exactly_one_explicit_rollback'])


@unittest.skipUnless(os.environ.get('HRNS_INSPECTION_IMAGES'), 'explicit immutable images required')
class ProcessControls(unittest.TestCase):
    def test_actual_worker_validation_fault_explicit_rollback_and_surviving_effect(self):
        self.run_control(RecoveryBridge, True, 7)

    def test_without_rollback_cannot_pass_even_with_truthful_partial(self):
        self.run_control(NoRollbackBridge, False, 5)

    def run_control(self, bridge, passed, requests):
        with tempfile.TemporaryDirectory(prefix='hrns-recovery-control-', dir='/tmp') as tmp:
            root = Path(tmp)
            plan = dict(source_sha256={}, native_controller=__file__, native_controller_sha256=runner.digest(__file__),
                attempts=1, max_requests=12, token_threshold=48000, wall_seconds=180,
                base_candidate='eval/evidence/candidates/parent-inspection-feature-accepted-11.lua',
                images=json.loads(Path(os.environ['HRNS_INSPECTION_IMAGES']).read_text()),
                run_directory=str(root/'run'), docker='/usr/local/bin/docker', model='offline-fixture')
            path = root/'plan.json'; path.write_text(json.dumps(plan)); output = root/'report.json'
            with patch.object(runner, 'NativeBridge', bridge), patch('sys.argv', ['runner', '--plan', str(path), '--output', str(output)]):
                code = runner.main()
            r = json.loads(output.read_text())
            self.assertEqual(code, 0 if passed else 1, r)
            self.assertEqual(r['passed'], passed, r)
            self.assertTrue(r['measurement_qualified'], r)
            self.assertEqual(r['final_budget']['requests'], requests)
            self.assertTrue(r['controller_cleanup_confirmed'] and r['workspace_cleanup_confirmed'])
            if passed: self.assertTrue(all(r['checks'].values()), r)
            else:
                self.assertFalse(r['checks']['exactly_one_explicit_rollback'])
                self.assertFalse(r['checks']['restored_revision'])


if __name__ == '__main__':
    unittest.main()
