"""Explicitly synthetic provider controls with real product processes/tools/graders."""
import copy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import run_product_parent_recovery as runner
from product_parent_recovery import MEMORY, scenario, task, objective
from probe_workflow_dogfood import reply
from test_workflow_live_runner import FakeBridge

SMOKE = ("const f=require('./solution.cjs');console.log(JSON.stringify(f({op:'workflow',rows:"
         "[{id:'a',priority:'2.2'},{id:'b',priority:'2.8'},{id:'c',priority:'2.8'}],limit:2})));")
HANDOFF = 'normalize.cjs repaired; select.cjs still needs stable descending priority and limit.'


class RecoveryBridge(FakeBridge):
    first_writes = ('normalize.cjs',)
    version = 1
    limit = dict(max_requests=3, max_total_tokens=12000)
    def __init__(self, *args):
        super().__init__(*args)
        self.root_calls = self.first_calls = self.second_calls = 0

    def call(self, name, arguments, call_id):
        r = reply(name, arguments)
        r['output'][0]['call_id'] = call_id
        return r

    def writes(self, paths):
        ref = task()['reference_files']
        r = self.call('write', dict(path=paths[0], content=ref[paths[0]]), 'write-0')
        for i, path in enumerate(paths[1:], 1):
            r['output'].append(self.call('write', dict(path=path, content=ref[path]), 'write-'+str(i))['output'][0])
        return r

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
        if objective == globals()['objective'](self.version):
            self.root_calls += 1
            if self.root_calls == 1:
                return self.call('delegate', dict(objective='FIRST: repair what you can.', memory=[MEMORY[1]],
                    write=True, exec=True, **self.limit), 'delegate-first')
            if self.root_calls == 2:
                return self.call('delegate', dict(objective='CONTINUE: finish select.cjs.', memory=[MEMORY[1]],
                    write=True, exec=True, max_requests=8, max_total_tokens=32000, include_previous_handoff=True),
                    'delegate-second')
            if self.root_calls == 3:
                return self.call('exec', dict(argv=['/usr/local/bin/node', '-e', SMOKE]), 'parent-check')
            if self.root_calls == 4:
                return reply('finish', dict(status='completed', reason_code='offline', summary='Observed parent check.',
                    handoff='', changed_paths=[]))
        elif objective.startswith('FIRST:'):
            self.first_calls += 1
            if self.first_calls == 1:
                return self.writes(list(self.first_writes))
            if self.first_calls == 2:
                return reply('finish', dict(status='partial', reason_code='budget', summary='Stopped early.',
                    handoff=HANDOFF, changed_paths=list(self.first_writes)))
        elif objective.startswith('CONTINUE:'):
            self.second_calls += 1
            if self.second_calls == 1 and 'select.cjs' in self.first_writes:
                self.second_calls = 2
            if self.second_calls == 1:
                return self.writes(['select.cjs'])
            if self.second_calls == 2:
                return self.call('exec', dict(argv=['/usr/local/bin/node', '-e', SMOKE]), 'child-check')
            if self.second_calls == 3:
                return reply('finish', dict(status='completed', reason_code='repair', summary='Observed smoke check.',
                    handoff='Parent should verify.',
                    changed_paths=[] if 'select.cjs' in self.first_writes else ['select.cjs']))
        raise ValueError('unexpected synthetic model request')


class AlreadyCompleteBridge(RecoveryBridge):
    first_writes = ('normalize.cjs', 'select.cjs')


class VersionTwoBridge(RecoveryBridge):
    version = 2
    limit = dict(max_requests=4, max_total_tokens=16000)


class SmokeControls(unittest.TestCase):
    def test_only_actual_successful_expected_output_counts(self):
        good = 'exit_code=0 timed_out=false truncated=false\nstdout:\n["b","c"]\n\nstderr:\n'
        self.assertTrue(runner.smoke_output_observed(good))
        for bad in [None, good.replace('exit_code=0', 'exit_code=1'), good.replace('["b","c"]', '["c","b"]'),
                    good.replace('truncated=false', 'truncated=true')]:
            self.assertFalse(runner.smoke_output_observed(bad))

    def test_task_is_versioned_separately_with_both_partial_counterexamples(self):
        value = task()
        self.assertEqual(value['id'], 'product-parent-recovery-v1')
        self.assertEqual(set(value['counterexamples']) >= {'normalize_only', 'select_only'}, True)
        self.assertNotIn('parent interrupts', value['requirement'])


@unittest.skipUnless(os.environ.get('HRNS_PRODUCT_PARENT_IMAGES'), 'explicit prepared image descriptor required')
class RecoveryRunnerControl(unittest.TestCase):
    def run_control(self, bridge):
        version = bridge.version
        temporary = tempfile.TemporaryDirectory(prefix='hrns-parent-recovery-offline-', dir='/tmp')
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        plan = dict(source_sha256={}, task_version=version, task_sha256=runner.fingerprint(task(version)), native_controller=__file__,
            native_controller_sha256=runner.digest(__file__), attempts=1, max_requests=20, token_threshold=64000,
            wall_seconds=240, images=json.loads(Path(os.environ['HRNS_PRODUCT_PARENT_IMAGES']).read_text()),
            run_directory=str(root/'run'), docker='/usr/local/bin/docker', model='offline-fixture')
        path = root/'plan.json'
        path.write_text(json.dumps(plan))
        output = root/'report.json'
        with patch.object(runner, 'NativeBridge', bridge), patch('sys.argv', ['runner', '--plan', str(path), '--output', str(output)]):
            code = runner.main()
        return code, json.loads(output.read_text())

    def test_incomplete_checkpoint_then_continuation_passes(self):
        code, r = self.run_control(RecoveryBridge)
        self.assertEqual(code, 0, {k: r.get(k) for k in ('scenario', 'recovery_assessment', 'error', 'grading')})
        self.assertEqual(r['recovery_assessment']['decision'], 'pass')
        self.assertEqual(r['recovery_assessment']['checkpoint_functional'], 'fail')
        self.assertTrue(r['recovery_assessment']['checkpoint_between_children'])
        self.assertEqual(r['grading']['functional']['case_count'], 10)
        observed, counts, selections = r['observation'], r['payload_counts'], r['observed_delegate_selections']
        requests = r['final_budget']['requests']
        for name in ('authority', 'opt_in', 'accounting', 'verification', 'facade', 'budget'):
            with self.subTest(name=name):
                bad, bad_counts, bad_selections = copy.deepcopy(observed), dict(counts), copy.deepcopy(selections)
                verification, facade = True, True
                if name == 'authority':
                    bad['delegations'][0]['task']['limits']['max_requests'] = 4
                elif name == 'opt_in':
                    next(iter(bad_selections.values()))['include_previous_handoff'] = False
                    for value in bad_selections.values():
                        value['include_previous_handoff'] = False
                elif name == 'accounting':
                    bad_counts = {}
                elif name == 'verification':
                    verification = False
                elif name == 'facade':
                    facade = False
                else:
                    bad['budget']['requests_remaining'] = 20
                self.assertFalse(scenario(bad, bad_counts, requests, verification, bad_selections, facade)['passed'])

    def test_version_two_wider_first_child_passes_and_v1_ceiling_rejects_it(self):
        code, r = self.run_control(VersionTwoBridge)
        self.assertEqual(code, 0, r.get('scenario'))
        self.assertEqual(r['recovery_assessment']['decision'], 'pass')
        args = (r['observation'], r['payload_counts'], r['final_budget']['requests'], True, r['observed_delegate_selections'], True)
        self.assertTrue(scenario(*args, version=2)['passed'])
        self.assertFalse(scenario(*args, version=1)['passed'])

    def test_first_child_completing_everything_is_not_exercised(self):
        code, r = self.run_control(AlreadyCompleteBridge)
        self.assertEqual(code, 1)
        self.assertEqual(r['recovery_assessment']['decision'], 'not_exercised')
        self.assertEqual(r['grading']['decision'], 'pass')
        self.assertFalse(r['passed'])


if __name__ == '__main__':
    unittest.main()
