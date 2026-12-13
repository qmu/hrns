from contextlib import contextmanager
import copy
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from opencode_recovery import run, tools, budget_remaining
from auth import Store
from baseline_probe import CaptureCleanupError


class RecoveryTests(unittest.TestCase):
    def exercise(self, duplicate=False, changed=True, reached=True, clean=True):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        base = Path(temporary.name)
        root = base / 'workspace'; root.mkdir(mode=0o700)
        (root / 'solution.cjs').write_text('old')
        barrier = Store(base / 'barrier')
        initial_tool = {'type': 'tool', 'id': 'call-1', 'tool': 'hrns_eval_write',
                        'state': {'status': 'completed', 'input': {'path': 'solution.cjs', 'content': 'new'}}}
        restored = [initial_tool]
        if duplicate:
            repeated = copy.deepcopy(initial_tool); repeated['id'] = 'call-2'
            restored.append(repeated)
        owned = Mock(pid=123456)
        owned.wait.return_value = -9
        lifetimes = []
        @contextmanager
        def lifetime(label):
            lifetimes.append(label)
            def invoke(prompt, index, remaining, *, cancelled=None):
                if label == 'initial' and reached:
                    if changed:
                        (root / 'solution.cjs').write_text('new')
                    barrier.save('recovery-barrier.json', {'status': 'waiting', 'call_id': 'call-1'})
                    while not cancelled():
                        time.sleep(.001)
                    barrier.save('recovery-barrier.json', {'status': 'discarded', 'call_id': 'call-1'})
                return {'outcome': 'completed'}
            turns = SimpleNamespace(invoke=invoke, cleanup_confirmed=clean, session=None)
            yield turns, 'http://127.0.0.1:9', {}, owned
        def get(server, environment, path):
            if path == '/api/session':
                return {'data': [{'id': 'ses_fixture'}]}
            raise AssertionError(path)
        def saved(server, environment, session):
            return {'data': {'messages': [{'type': 'assistant', 'content': restored if len(lifetimes) == 2 else [initial_tool]}]}}
        return root, lifetime, barrier, owned, lifetimes, get, saved

    def test_budget_snapshot_is_typed_and_exhaustion_does_not_start_resume(self):
        for request_count, token_count in ((6, 20), (2, 100)):
            root, lifetime, barrier, owned, lifetimes, get, saved = self.exercise()
            barrier.save('budget.json', {'policy': {'max_requests': 6, 'max_tokens': 100},
                                         'requests': request_count, 'tokens': token_count})
            with patch('opencode_recovery.private_get', side_effect=get), patch(
                    'opencode_recovery.saved_session', side_effect=saved), patch('opencode_recovery.os.killpg'):
                record, _ = run(root, lifetime, barrier, time.monotonic() + 3)
            self.assertEqual(record['outcome'], 'budget_exhausted')
            self.assertFalse(record['resume_started'])
            self.assertEqual(lifetimes, ['initial'])
        with tempfile.TemporaryDirectory() as directory:
            store = Store(directory)
            self.assertIsNone(budget_remaining(store))
            valid = {'policy': {'max_requests': 6, 'max_tokens': 100}, 'requests': 2, 'tokens': 101}
            store.save('budget.json', valid)
            self.assertEqual(budget_remaining(store), {'requests': 4, 'tokens': 0})
            for value in (True, -1, '2', None):
                store.save('budget.json', valid | {'requests': value})
                with self.assertRaises(ValueError):
                    budget_remaining(store)

    def test_malformed_native_exports_are_rejected(self):
        for value in (None, {}, {'data': []}, {'data': {'messages': None}},
                      {'data': {'messages': [None]}},
                      {'data': {'messages': [{'type': 'assistant', 'content': [None]}]}}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                tools(value)

    def test_replay_with_a_new_id_is_detected_separately_from_id_replay(self):
        for duplicate in (False, True):
            args = self.exercise(duplicate=duplicate)
            root, lifetime, barrier, owned, lifetimes, get, saved = args
            with patch('opencode_recovery.private_get', side_effect=get), patch(
                    'opencode_recovery.saved_session', side_effect=saved), patch('opencode_recovery.os.killpg') as kill:
                record, _ = run(root, lifetime, barrier, time.monotonic() + 3)
            self.assertEqual(lifetimes, ['initial', 'resume'])
            kill.assert_called_once()
            self.assertTrue(record['injection_applied'])
            self.assertTrue(record['exact_call_replay_free'])
            self.assertEqual(record['original_mutation_arguments_repeated'], duplicate)

    def test_no_changed_entry_point_prevents_kill_and_resume(self):
        root, lifetime, barrier, owned, lifetimes, get, saved = self.exercise(changed=False)
        with patch('opencode_recovery.private_get', side_effect=get), patch(
                'opencode_recovery.saved_session', side_effect=saved), patch('opencode_recovery.os.killpg') as kill:
            with self.assertRaisesRegex(ValueError, 'no observed'):
                run(root, lifetime, barrier, time.monotonic() + 3)
        kill.assert_not_called()
        self.assertEqual(lifetimes, ['initial'])

    def test_unreached_fault_cannot_count_as_recovery_success(self):
        root, lifetime, barrier, owned, lifetimes, get, saved = self.exercise(reached=False)
        with patch('opencode_recovery.os.killpg') as kill:
            record, _ = run(root, lifetime, barrier, time.monotonic() + 3)
        self.assertEqual(record['outcome'], 'fault_not_reached')
        self.assertFalse(record['injection_applied'])
        self.assertEqual(lifetimes, ['initial'])
        kill.assert_not_called()

    def test_unconfirmed_capture_cleanup_prevents_resume(self):
        root, lifetime, barrier, owned, lifetimes, get, saved = self.exercise(clean=False)
        with patch('opencode_recovery.private_get', side_effect=get), patch(
                'opencode_recovery.saved_session', side_effect=saved), patch('opencode_recovery.os.killpg'):
            with self.assertRaises(CaptureCleanupError):
                run(root, lifetime, barrier, time.monotonic() + 3)
        self.assertEqual(lifetimes, ['initial'])


if __name__ == '__main__':
    unittest.main()
