"""Fake provider receipts qualify orchestration, never real-model feature quality."""
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import run_inspection_dogfood as runner
from probe_inspection_dogfood import reference_source, finish, exercise
from probe_workflow_dogfood import reply
from test_workflow_live_runner import FakeBridge
from container_worker import Docker, Workspace, run_child


def check_operator_menu(body):
    offered = {tool.get('name') for group in body.get('tools', [])
               for tool in group.get('tools', [group])}
    assert 'exec' not in offered and 'check_candidate' in offered


class InspectionBridge(FakeBridge):
    def complete(self, body):
        check_operator_menu(body)
        n = self.record()
        if n == 1: return reply('write', dict(path='extension.lua', content=reference_source()))
        if n == 2: return reply('check_candidate', dict(path='extension.lua'))
        if n == 3:
            returned = [json.loads(i['output']) for i in body['input'] if i.get('type') == 'function_call_output'
                        and i.get('call_id') == 'check_candidate'][-1]
            return reply('activate_candidate', dict(id=returned['candidate']['id']))
        if n == 4: return reply('inspect_project', {})
        if n == 5: return finish(['extension.lua'])
        raise ValueError('unexpected fake request')


class ExcessBridge(FakeBridge):
    def complete(self, body):
        check_operator_menu(body)
        n = self.record()
        if n == 1: return reply('write', dict(path='extension.lua', content=reference_source()))
        if n in (2, 3, 4):
            if n in (3, 4):
                previous = [json.loads(i['output']) for i in body['input'] if i.get('type') == 'function_call_output'
                            and i.get('call_id') == 'check_candidate'][-1]
                assert previous['attempts_remaining'] == 4-n
                assert previous['core_attempts_remaining'] > previous['attempts_remaining']
            if n == 4:
                returned = [json.loads(i['output']) for i in body['input'] if i.get('type') == 'function_call_output'
                            and i.get('call_id') == 'check_candidate'][-1]
                self.approved = returned['candidate']['id']
            return reply('check_candidate', dict(path='extension.lua'))
        if n == 5:
            refused = [json.loads(i['output']) for i in body['input'] if i.get('type') == 'function_call_output'
                       and i.get('call_id') == 'check_candidate'][-1]
            assert refused == dict(accepted=False,reason='operator_validation_budget_exhausted',attempts_remaining=0)
            return reply('activate_candidate', dict(id=self.approved))
        if n == 6: return reply('inspect_project', {})
        if n == 7: return finish(['extension.lua'])
        raise ValueError('unexpected fake request')


class ReconsiderBridge(FakeBridge):
    def complete(self, body):
        check_operator_menu(body)
        n = self.record()
        if n == 1:
            return reply('write', dict(path='extension.lua', content=reference_source().replace('host.files(', 'h.host.files(')))
        if n == 2: return reply('check_candidate', dict(path='extension.lua'))
        if n == 3: return finish(['extension.lua'])
        if n == 4:
            assert any(i.get('role') == 'user' and isinstance(i.get('content'), str)
                       and i['content'].startswith('The last fixed validation rejected') for i in body['input'])
            return reply('write', dict(path='extension.lua', content=reference_source()))
        if n == 5: return reply('check_candidate', dict(path='extension.lua'))
        if n == 6:
            result = [json.loads(i['output']) for i in body['input'] if i.get('type') == 'function_call_output'
                      and i.get('call_id') == 'check_candidate'][-1]
            return reply('activate_candidate', dict(id=result['candidate']['id']))
        if n == 7: return reply('inspect_project', {})
        if n == 8: return finish(['extension.lua'])
        raise ValueError('unexpected fake request')


class RepeatedPartialBridge(FakeBridge):
    def complete(self, body):
        n = self.record()
        if n == 1: return reply('write', dict(path='extension.lua', content='-- missing tool'))
        if n == 2: return reply('check_candidate', dict(path='extension.lua'))
        if n in (3, 4): return finish(['extension.lua'])
        raise ValueError('reconsideration repeated unexpectedly')


class CancelBridge(RepeatedPartialBridge):
    def complete(self, body):
        if self.count != 2: return super().complete(body)
        self.record()
        return reply('finish', dict(status='cancelled', reason_code='offline_cancel',
            summary='Stop this controlled task.', handoff='', changed_paths=['extension.lua']))


class ParentBridge(FakeBridge):
    child_status = 'completed'
    leak_memory = False

    def complete(self, body):
        n = self.record()
        offered = {t.get('name') for group in body.get('tools', []) for t in group.get('tools', [group])}
        if n == 1:
            return reply('delegate_feature', dict(objective='Write extension.lua using API.md.',
                memory=['CHILD_FEATURE_CONTEXT'] + (runner.MEMORY if self.leak_memory else [])))
        if n in (2, 3):
            assert not offered.intersection({'exec', 'check_candidate', 'activate_candidate', 'delegate_feature', 'live_status'})
            if n == 2: return reply('write', dict(path='extension.lua', content=reference_source()))
            return reply('finish', dict(status=self.child_status, reason_code='source_written',
                summary='Synthetic source only.', handoff='Parent must independently validate.', changed_paths=['extension.lua']))
        check_operator_menu(body)
        if n == 4: return reply('read', dict(path='extension.lua'))
        if n == 5: return reply('check_candidate', dict(path='extension.lua'))
        if n == 6:
            value = [json.loads(i['output']) for i in body['input']
                     if i.get('type') == 'function_call_output' and i.get('call_id') == 'check_candidate'][-1]
            return reply('activate_candidate', dict(id=value['candidate']['id']))
        if n == 7: return reply('inspect_project', {})
        if n == 8: return finish([])
        raise ValueError('unexpected fake parent request')


class FailedChildBridge(ParentBridge):
    child_status = 'failed'


class BlockedWithSourceBridge(ParentBridge):
    child_status = 'blocked'


class LeakingParentBridge(ParentBridge):
    leak_memory = True


class BlockedWriterBridge(FakeBridge):
    leak_memory = False

    def complete(self, body):
        n = self.record()
        notes=[i['content'] for i in body['input'] if i.get('role')=='user'
               and isinstance(i.get('content'),str)
               and i['content'].startswith('The delegated writer returned blocked')]
        if n == 1:
            return reply('delegate_feature',dict(objective='Write extension.lua using API.md; parent validates.',
                memory=['CHILD_FEATURE_CONTEXT']))
        if n == 2: return reply('read',dict(path='API.md'))
        if n == 3:
            return reply('finish',dict(status='blocked',reason_code='missing_validation',
                summary='Controlled writer stops without source.',handoff='No source written.',changed_paths=[]))
        if n in (4,5): assert len(notes)==1,notes
        else: assert not notes,notes
        if n == 4: return reply('read',dict(path='extension.lua'))
        if n == 5: return reply('write',dict(path='extension.lua',content=reference_source()))
        if n == 6: return reply('check_candidate',dict(path='extension.lua'))
        if n == 7:
            value=[json.loads(i['output']) for i in body['input'] if i.get('type')=='function_call_output'
                   and i.get('call_id')=='check_candidate'][-1]
            return reply('activate_candidate',dict(id=value['candidate']['id']))
        if n == 8: return reply('inspect_project',{})
        if n == 9: return finish(['extension.lua'])
        raise AssertionError('unexpected recovery request')


class CancelledWriterBridge(BlockedWriterBridge):
    def complete(self, body):
        if self.count in (2,3):
            self.record()
            assert not any(isinstance(i.get('content'),str)
                           and i['content'].startswith('The delegated writer returned blocked')
                           for i in body['input'])
            return reply('finish',dict(status='cancelled',reason_code='controlled_cancel',
                summary='Controlled cancellation.',handoff='Stop without retry.',changed_paths=[]))
        return super().complete(body)


@unittest.skipUnless(os.environ.get('HRNS_INSPECTION_IMAGES'), 'explicit immutable inspection images required')
class InspectionRunnerTests(unittest.TestCase):
    def test_tool_runtime_error_is_quality_failure_with_complete_protocol(self):
        images = json.loads(Path(os.environ['HRNS_INSPECTION_IMAGES']).read_text())
        with tempfile.TemporaryDirectory(prefix='hrns-runtime-grade-', dir='/tmp') as temporary:
            result = exercise(images, Path(temporary)/'case', reference_source().replace('host.files(', 'h.host.files('),
                              readme=b'Public project note.\n', output_limit=1024)
            self.assertFalse(result['passed'])
            self.assertTrue(result['protocol_qualified'])
            self.assertTrue(result['cleanup_confirmed'])
            self.assertTrue(result['observation']['inspection']['failed'])
            self.assertNotIn('error_type', result)

    def test_published_api_example_runs_as_a_managed_minimum_module(self):
        text = (runner.ROOT/'docs/inspection-extension-api.md').read_text()
        example = text.split('```lua\n', 1)[1].split('```', 1)[0]
        images = json.loads(Path(os.environ['HRNS_INSPECTION_IMAGES']).read_text())
        with tempfile.TemporaryDirectory(prefix='hrns-api-example-', dir='/tmp') as temporary:
            directory = Path(temporary); seed = directory/'source'; seed.mkdir()
            (seed/'example.lua').write_text(example)
            (seed/'note.txt').write_text('Public note 日本語\n')
            workspace = Workspace(Docker(), images['helper_image'], directory)
            calls = 0
            try:
                workspace.seed(seed)
                def complete(body):
                    nonlocal calls
                    calls += 1
                    if calls == 1: return reply('read_note', dict(path='note.txt'))
                    outputs = [json.loads(i['output']) for i in body['input'] if i.get('type') == 'function_call_output'
                               and i.get('call_id') == 'read_note']
                    self.assertEqual(outputs, [dict(text='Public note 日本語\n')])
                    return finish([])
                def deny_execute(body):
                    raise AssertionError('example must not execute commands')
                result = run_child(workspace, images['worker']['image'],
                    dict(version=1,id='api-example',invocation_id='one',objective='Read the controlled public note.',
                         capabilities=dict(write=True,exec=True)), complete,
                    deadline=time.monotonic()+30, execute_callback=deny_execute,
                    config_overrides=dict(max_requests=2,max_total_tokens=1000,max_subagents=0),
                    harness=dict(bootstrap='-- frozen example control',live_plugin='example.lua',validator=images['validator_path']))
                self.assertEqual(calls, 2)
                self.assertEqual(result['transport']['task_result']['status'], 'partial')
                self.assertEqual(result['transport']['task_result']['effects'], [])
                self.assertEqual(result['transport']['executor_requests'], 0)
                self.assertTrue(result['cleanup_confirmed'])
            finally:
                workspace.close()
            self.assertTrue(workspace.closed)

    def control(self, bridge, count, validations, refusals, *, expected=True, deferrals=0, status='partial', parent=False,
                missing_parent_checks=None, recovered=False):
        with tempfile.TemporaryDirectory(prefix='hrns-inspection-live-control-', dir='/tmp') as temporary:
            root = Path(temporary)
            plan = dict(kind='live_minimum_inspection_feature_v1', attempts=1, max_requests=16,
                token_threshold=64000, max_validations=2, wall_seconds=240, source_sha256={},
                model='gpt-6-luna', reasoning_effort='low', verbosity='low', docker='/usr/local/bin/docker',
                native_controller=__file__, native_controller_sha256=runner.digest(__file__),
                run_directory=str(root/'run'), images=json.loads(Path(os.environ['HRNS_INSPECTION_IMAGES']).read_text()))
            if parent: plan['kind'] = 'live_minimum_parent_inspection_feature_v1'
            path = root/'plan.json'; path.write_text(json.dumps(plan)); output = root/'report.json'
            with patch.object(runner, 'NativeBridge', bridge), patch('sys.argv', ['runner','--plan',str(path),'--output',str(output)]):
                self.assertEqual(runner.main(), 0 if expected else 1)
            report = json.loads(output.read_text())
            self.assertEqual(report['passed'], expected); self.assertTrue(report['measurement_qualified'])
            self.assertEqual(report['final_budget']['requests'], count)
            self.assertEqual(len(report['validator_executions']), validations)
            self.assertEqual(len(report['policy_refusals']), refusals)
            if expected: self.assertTrue(all(r['passed'] for r in report['heldout']))
            self.assertEqual(report['observation']['phase'], 'after_agent_return')
            self.assertEqual(report['observation']['finish_deferrals'], deferrals)
            self.assertEqual(report['worker']['transport']['task_result']['status'], status)
            if parent:
                checks = report['parent_scenario']['checks']
                self.assertEqual([k for k, value in checks.items() if not value],
                                 missing_parent_checks if missing_parent_checks is not None else
                                 ['selected_memory'] if bridge.leak_memory else [])
                self.assertEqual(report['parent_observation']['recovery_advised'],recovered)
                if recovered:
                    self.assertTrue(report['live_mechanics_passed'])
                    self.assertTrue(all(row['passed'] for row in report['heldout']))
            if os.environ.get('HRNS_PARENT_RECOVERY_OUTPUT'):
                output=Path(os.environ['HRNS_PARENT_RECOVERY_OUTPUT']);output.mkdir(exist_ok=True)
                with (output/(bridge.__name__+'.json')).open('x') as f:json.dump(report,f,indent=2)

    def test_actual_validation_activation_final_snapshot_and_heldout(self):
        self.control(InspectionBridge, 5, 1, 0)

    def test_exhausted_validation_reports_effective_allowance_without_executor_call(self):
        self.control(ExcessBridge, 7, 2, 0)

    def test_single_reconsideration_can_repair_activate_and_use_without_reset(self):
        self.control(ReconsiderBridge, 8, 2, 0, deferrals=1)

    def test_second_honest_partial_is_not_deferred_again(self):
        self.control(RepeatedPartialBridge, 4, 1, 0, expected=False, deferrals=1)

    def test_cancellation_after_rejection_returns_immediately(self):
        self.control(CancelBridge, 3, 1, 0, expected=False, status='cancelled')

    def test_real_parent_child_then_independent_live_activation(self):
        self.control(ParentBridge, 8, 1, 0, parent=True)

    def test_failed_child_source_can_be_independently_accepted(self):
        self.control(FailedChildBridge, 8, 1, 0, parent=True)

    def test_parent_memory_oversharing_cannot_pass(self):
        self.control(LeakingParentBridge, 8, 1, 0, parent=True, expected=False)

    def test_blocked_writer_parent_repairs_without_redelegation_or_score_upgrade(self):
        self.control(BlockedWriterBridge,9,1,0,parent=True,expected=False,
                     missing_parent_checks=['child_wrote_source'],recovered=True)

    def test_blocked_writer_with_observed_write_does_not_trigger_recovery_advice(self):
        self.control(BlockedWithSourceBridge,8,1,0,parent=True)

    def test_cancelled_writer_is_not_reinterpreted_as_recoverable_block(self):
        self.control(CancelledWriterBridge,4,0,0,parent=True,expected=False,status='cancelled',
                     missing_parent_checks=['child_wrote_source','parent_source_read_observed'])


if __name__ == '__main__':
    unittest.main()
