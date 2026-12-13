"""Explicitly synthetic provider control with real product processes/tools/grader."""
import copy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import run_product_parent as runner
from product_parent_case import OBJECTIVE, OBJECTIVE_V2, MEMORY, scenario
from probe_workflow_dogfood import reply
from test_workflow_live_runner import FakeBridge

SMOKE = "const f=require('./solution.cjs');console.log(JSON.stringify(f([{id:'low',priority:1},{id:'high',priority:3},{id:'tie',priority:3}],2)));"
HANDOFF = 'Implement priority ordering and limit; verify stability and nonmutation.'


class ParentBridge(FakeBridge):
    root_objective = OBJECTIVE
    use_opt_in = False
    def __init__(self, *args):
        super().__init__(*args)
        self.root_calls = self.diagnosis_calls = self.repair_calls = 0

    def complete(self, body):
        self.record()
        values = []
        for i in body.get('input', []):
            if i.get('role') == 'user' and isinstance(i.get('content'), str):
                try:
                    values.append(json.loads(i['content']))
                except ValueError:
                    pass
        objective = next(v['objective'] for v in values if isinstance(v, dict) and 'objective' in v)
        if objective == self.root_objective:
            self.root_calls += 1
            if self.root_calls == 1:
                r = reply('delegate', dict(objective='DIAGNOSIS: inspect modules and return partial.',
                    memory=[MEMORY[1]], write=False, exec=False, max_requests=3, max_total_tokens=8000))
                r['output'][0]['call_id'] = 'delegate-first'
                return r
            if self.root_calls == 2:
                actual = next(json.loads(i['output']) for i in body['input']
                    if i.get('type') == 'function_call_output' and i.get('call_id') == 'delegate-first')
                assert actual['result']['handoff'] == HANDOFF
                choice = dict(objective='REPAIR: implement and verify queue selection.', memory=[MEMORY[1]],
                    write=True, exec=True, max_requests=8, max_total_tokens=32000)
                if self.use_opt_in:
                    choice['include_previous_handoff'] = True
                else:
                    choice['memory'].append('Unverified child handoff: '+actual['result']['handoff'])
                r = reply('delegate', choice)
                r['output'][0]['call_id'] = 'delegate-second'
                return r
            if self.root_calls == 3:
                r = reply('exec', dict(argv=['/usr/local/bin/node', '-e', SMOKE]))
                r['output'][0]['call_id'] = 'parent-check'
                return r
            if self.root_calls == 4:
                return reply('finish', dict(status='completed', reason_code='offline', summary='Observed parent check.',
                    handoff='', changed_paths=[]))
        elif objective.startswith('DIAGNOSIS:'):
            self.diagnosis_calls += 1
            if self.diagnosis_calls == 1:
                r = reply('read', dict(path='order.cjs'))
                other = reply('read', dict(path='take.cjs'))['output'][0]
                other['call_id'] = 'read-take'
                r['output'].append(other)
                return r
            if self.diagnosis_calls == 2:
                return reply('finish', dict(status='partial', reason_code='diagnosis',
                    summary='Read the two modules; ordering and limiting need repair.', handoff=HANDOFF, changed_paths=[]))
        elif objective.startswith('REPAIR:'):
            self.repair_calls += 1
            if self.repair_calls == 1:
                ref = runner.task()['reference_files']
                r = reply('write', dict(path='order.cjs', content=ref['order.cjs']))
                other = reply('write', dict(path='take.cjs', content=ref['take.cjs']))['output'][0]
                other['call_id'] = 'write-take'
                r['output'].append(other)
                return r
            if self.repair_calls == 2:
                r = reply('exec', dict(argv=['/usr/local/bin/node', '-e', SMOKE]))
                r['output'][0]['call_id'] = 'child-check'
                return r
            if self.repair_calls == 3:
                return reply('finish', dict(status='completed', reason_code='repair', summary='Observed child smoke check.',
                    handoff='Parent should independently verify.', changed_paths=['order.cjs', 'take.cjs']))
        raise ValueError('unexpected synthetic model request')


class OptInParentBridge(ParentBridge):
    root_objective = OBJECTIVE_V2
    use_opt_in = True


class SmokeReceiptControls(unittest.TestCase):
    def test_only_actual_successful_unclipped_expected_output_counts(self):
        good='exit_code=0 timed_out=false truncated=false\nstdout:\n["high","tie"]\n\nstderr:\n'
        self.assertTrue(runner.smoke_output_observed(good))
        for bad in [None,'claimed passed',good.replace('exit_code=0','exit_code=1'),
                    good.replace('timed_out=false','timed_out=true'),good.replace('truncated=false','truncated=true'),
                    good.replace('["high","tie"]','["low","high"]')]:
            self.assertFalse(runner.smoke_output_observed(bad))


@unittest.skipUnless(os.environ.get('HRNS_PRODUCT_PARENT_IMAGES'), 'explicit prepared image descriptor required')
class ParentRunnerControl(unittest.TestCase):
    def test_real_parent_two_children_shared_receipts_and_external_grade_with_fake_provider(self):
        self.run_control(1, ParentBridge)

    def test_opt_in_transports_exact_handoff_and_captures_actual_successful_selection(self):
        self.run_control(2, OptInParentBridge)

    def run_control(self, version, bridge):
        with tempfile.TemporaryDirectory(prefix='hrns-parent-runner-offline-', dir='/tmp') as temporary:
            root = Path(temporary)
            plan = dict(source_sha256={}, task_version=version, task_sha256=runner.fingerprint(runner.task(version)), native_controller=__file__,
                native_controller_sha256=runner.digest(__file__), attempts=1, max_requests=20, token_threshold=64000,
                wall_seconds=240, images=json.loads(Path(os.environ['HRNS_PRODUCT_PARENT_IMAGES']).read_text()),
                run_directory=str(root/'run'), docker='/usr/local/bin/docker', model='offline-fixture')
            path = root/'plan.json'
            path.write_text(json.dumps(plan))
            output = root/'report.json'
            with patch.object(runner, 'NativeBridge', bridge), patch('sys.argv', ['runner', '--plan', str(path), '--output', str(output)]):
                code = runner.main()
            r = json.loads(output.read_text())
            self.assertEqual(code, 0, {k:r.get(k) for k in ('scenario','functional','error','observation')})
            self.assertTrue(r['passed'], r)
            self.assertEqual(r['final_budget']['requests'], 9)
            self.assertEqual(r['functional']['case_count'], 5)
            self.assertTrue(r['root_successful_command_result_observed'])
            observed = r['observation']
            selections = r['observed_delegate_selections']
            if version == 2:
                self.assertIs(selections['child-2']['include_previous_handoff'], True)
                bad = copy.deepcopy(selections)
                bad['child-2']['include_previous_handoff'] = False
                self.assertFalse(scenario(observed,r['payload_counts'],9,True,version=2,selections=bad)['passed'])
            for name in ('authority', 'handoff', 'accounting', 'verification', 'final_snapshot'):
                with self.subTest(name=name):
                    bad = copy.deepcopy(observed)
                    counts = dict(r['payload_counts'])
                    verification = True
                    if name == 'authority':
                        bad['delegations'][0]['task']['capabilities']['write'] = True
                    elif name == 'handoff':
                        bad['delegations'][1]['task']['memory'] = [MEMORY[1]]
                    elif name == 'accounting':
                        counts = {}
                    elif name == 'verification':
                        verification = False
                    else:
                        bad['phase'] = 'after_delegate'
                    self.assertFalse(scenario(bad, counts, 9, verification,version=version,selections=selections)['passed'])


if __name__ == '__main__':
    unittest.main()
