import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from adapters import Adapter
from checkpoint import verify
from controller import Controller


class FixtureAdapter(Adapter):
    """Real short process/receipts, fixture work only. No model or product claim."""
    def _invoke(self, prompt, timeout):
        self.delivered.append(prompt)
        path = self.workspace/'business-state'
        if prompt is not None:
            path.write_text((path.read_text() if path.exists() else '')+prompt+'\n')
        return super()._invoke(prompt, timeout)


class Delivery(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name); workspace = self.root/'workspace'; workspace.mkdir()
        self.adapter = FixtureAdapter('hrns', '/usr/bin/true', workspace, self.root/'adapter', 'http://127.0.0.1:1/v1', 'fixture')
        self.adapter.delivered = []
        self.events = [dict(id='initial', at_s=0, prompt='INITIAL_GOAL', stage=0),
                       dict(id='new-requirement', at_s=10, prompt='LATER_REQUIREMENT', stage=1)]
        self.grades = []

    def grader(self, checkpoint, stage, output):
        self.grades.append(stage)
        verify(checkpoint)
        output.mkdir()
        result = dict(kind='fixture_grader', grade_pass=False, stage=stage)
        (output/'result.json').write_text(json.dumps(result))
        return result

    def controller(self, **options):
        instance = Controller(self.root/'controller', self.adapter, self.events, 1000, 60, 2, self.grader, **options)
        self.addCleanup(instance.close)
        return instance

    def test_wait_delivery_checkpoint_and_restart_do_not_leak_or_repeat_events(self):
        controller = self.controller()
        first = controller.step(1000, 5)
        self.assertEqual(first, dict(status='event_scored', event_id='initial', grade_pass=False))
        self.assertEqual(self.adapter.delivered, ['INITIAL_GOAL'])
        checkpoint = self.root/'controller/checkpoint-0'
        self.assertNotIn('LATER_REQUIREMENT', (checkpoint/'workspace/business-state').read_text())
        restarted = self.controller()
        self.assertEqual(restarted.step(1005, 5)['status'], 'waiting')
        self.assertEqual(restarted.step(1010, 5)['status'], 'event_scored')
        self.assertEqual(self.adapter.delivered, ['INITIAL_GOAL', 'LATER_REQUIREMENT'])
        self.assertEqual(self.grades, [0, 1])
        self.assertEqual((self.root/'controller/checkpoint-1/workspace/business-state').read_text(), 'INITIAL_GOAL\nLATER_REQUIREMENT\n')
        self.assertEqual(restarted.step(1011, 5)['status'], 'all_events_scored')
        self.assertEqual(self.grades, [0, 1])  # false grade is recorded, never "fixed" by feedback/retry

    def test_controller_interruption_after_cli_receipt_recovers_without_new_process(self):
        controller = self.controller()
        with patch.object(controller, 'returned', side_effect=RuntimeError('controller interruption')):
            with self.assertRaises(RuntimeError):
                controller.step(1000, 5)
        restarted = self.controller()
        self.assertEqual(restarted.step(1001, 5)['status'], 'event_scored')
        self.assertEqual(self.adapter.delivered, ['INITIAL_GOAL'])
        self.assertEqual(self.adapter.state['invocations'], 1)

    def test_unknown_delivery_is_stopped_without_replay(self):
        controller = self.controller()
        with patch.object(self.adapter, 'invoke', side_effect=RuntimeError('lost before private receipt')):
            with self.assertRaises(RuntimeError):
                controller.step(1000, 5)
        self.assertEqual(self.controller().step(1001, 5)['reason'], 'delivery_uncertain_no_replay')
        self.assertEqual(self.adapter.delivered, [])

    def test_frozen_plan_and_late_delivery_cannot_be_changed_to_make_pass(self):
        controller = self.controller()
        self.assertEqual(controller.step(1004, 5)['reason'], 'event_delivery_deadline_missed')
        self.assertEqual(self.adapter.delivered, [])
        self.events[0]['at_s'] = 4
        with self.assertRaises(ValueError):
            self.controller()

    def test_partial_grade_record_does_not_trigger_regrading(self):
        controller = self.controller()
        def interrupted(checkpoint, stage, output):
            output.mkdir()
            raise RuntimeError('grader interruption')
        controller.grader = interrupted
        with self.assertRaises(RuntimeError):
            controller.step(1000, 5)
        self.assertEqual(self.controller().step(1001, 5)['reason'], 'grading_interrupted_no_retry')
        self.assertEqual(self.adapter.delivered, ['INITIAL_GOAL'])
        self.assertEqual(self.grades, [])

    def killed_fixture(self, guard=True):
        # Controller-only negative-control receipt. The native test performs a
        # real SIGKILL; this fixture edits metadata to exercise policy branches.
        options = dict(faults=[dict(id='kill0', event_id='initial', exit_code=-9, max_resumes=1)],
                       resume_guard=lambda: guard, resume_guard_id='fixture-wallet')
        controller = self.controller(**options)
        with patch.object(controller, 'finish', return_value={'status':'fixture_pause'}):
            controller.step(1000, 5)
        result_path = self.adapter.private/'turn-0/result.json'
        result = json.loads(result_path.read_text()); result['exit_code'] = -9
        result_path.write_text(json.dumps(result))
        controller.returned(0, result)
        process = json.loads((self.adapter.private/'turn-0/process.json').read_text())
        receipt = dict(fault_id='kill0', event_id='initial', invocation=0, exit_code=-9,
                       process_group=process['process_group'], signal_sent=True)
        (controller.directory/'fault-kill0.json').write_text(json.dumps(receipt))
        return controller, options

    def test_registered_fault_uses_one_native_continuation_without_replaying_prompt(self):
        controller, options = self.killed_fixture()
        self.assertEqual(controller.step(1001, 5)['status'], 'event_scored')
        self.assertEqual(self.adapter.delivered, ['INITIAL_GOAL', None])
        self.assertEqual(self.adapter.state['invocations'], 2)
        self.assertEqual(self.controller(**options).step(1002, 5)['status'], 'waiting')
        self.assertEqual(self.adapter.delivered, ['INITIAL_GOAL', None])

    def test_budget_guard_does_not_resume(self):
        controller, _ = self.killed_fixture(guard=False)
        self.assertEqual(controller.step(1001, 5)['reason'], 'resume_not_admitted')
        self.assertEqual(self.adapter.delivered, ['INITIAL_GOAL'])

    def test_mismatched_receipt_does_not_authorize_resume(self):
        controller, _ = self.killed_fixture()
        receipt = controller.directory/'fault-kill0.json'
        data = json.loads(receipt.read_text()); data['invocation'] = 99
        receipt.write_text(json.dumps(data))
        self.assertEqual(controller.step(1001, 5)['reason'], 'fault_receipt_mismatch')
        self.assertEqual(self.adapter.delivered, ['INITIAL_GOAL'])

    def test_missing_injection_receipt_waits_without_generating(self):
        controller, _ = self.killed_fixture()
        (controller.directory/'fault-kill0.json').unlink()
        self.assertEqual(controller.step(1001, 5)['status'], 'awaiting_fault_receipt')
        self.assertEqual(self.adapter.delivered, ['INITIAL_GOAL'])
        self.assertEqual(controller.step(1061, 5)['reason'], 'resume_wall_deadline')

    def test_completed_resume_receipt_is_reconciled_without_another_continuation(self):
        controller, options = self.killed_fixture()
        original = self.adapter.invoke
        def interrupted_after_receipt(prompt, timeout):
            original(prompt, timeout)
            raise RuntimeError('controller lost resume result')
        with patch.object(self.adapter, 'invoke', side_effect=interrupted_after_receipt):
            with self.assertRaises(RuntimeError):
                controller.step(1001, 5)
        self.assertEqual(self.controller(**options).step(1002, 5)['status'], 'event_scored')
        self.assertEqual(self.adapter.delivered, ['INITIAL_GOAL', None])

    def test_ambiguous_resume_is_not_reissued(self):
        controller, options = self.killed_fixture()
        with patch.object(self.adapter, 'invoke', side_effect=RuntimeError('no completed resume receipt')):
            with self.assertRaises(RuntimeError):
                controller.step(1001, 5)
        self.assertEqual(self.controller(**options).step(1002, 5)['reason'], 'resume_uncertain_no_replay')
        self.assertEqual(self.adapter.delivered, ['INITIAL_GOAL'])

    def test_failed_resume_is_retained_and_never_retried(self):
        controller, _ = self.killed_fixture()
        original = self.adapter.invoke
        def fail_resume(prompt, timeout):
            result = original(prompt, timeout)
            result['exit_code'] = 1
            return result
        with patch.object(self.adapter, 'invoke', side_effect=fail_resume):
            self.assertEqual(controller.step(1001, 5)['reason'], 'native_resume_failed')
        self.assertEqual(controller.step(1002, 5)['reason'], 'native_resume_failed')
        self.assertEqual(self.adapter.delivered, ['INITIAL_GOAL', None])

    def test_clock_regression_is_not_extra_evaluation_time(self):
        controller = self.controller()
        controller.step(1000, 5)
        self.assertEqual(controller.step(999, 5)['reason'], 'clock_regression')


if __name__ == '__main__':
    unittest.main()
