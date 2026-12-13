import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

from auth import Store
from recovery_barrier import RecoveryBarrier, mutation_result


def request():
    return {'input': [{'type': 'function_call', 'name': 'hrns_eval_write', 'call_id': 'call-1',
                       'arguments': '{"content":"synthetic-source"}'},
                      {'type': 'function_call_output', 'call_id': 'call-1', 'output': 'saved'}]}


class BarrierTests(unittest.TestCase):
    def test_only_paired_mutation_results_trigger(self):
        body = request()
        self.assertEqual(mutation_result(body)['call_id'], 'call-1')
        self.assertIsNone(mutation_result({'input': body['input'][:1]}))
        self.assertIsNone(mutation_result({'input': list(reversed(body['input']))}))
        missing = request()
        del missing['input'][1]['output']
        self.assertIsNone(mutation_result(missing))
        body['input'][0]['name'] = 'hrns_eval_read'
        self.assertIsNone(mutation_result(body))

    def test_release_discards_request_without_upstream_then_allows_resume(self):
        with tempfile.TemporaryDirectory() as directory:
            store, upstream = Store(directory), Mock(return_value=(200, {}, 'application/json'))
            barrier = RecoveryBarrier(upstream, lambda body: None, store, 5)
            result, errors = [], []
            def invoke():
                try:
                    result.append(barrier(request()))
                except Exception as error:
                    errors.append(type(error).__name__)
            thread = threading.Thread(target=invoke)
            thread.start()
            try:
                deadline = time.monotonic() + 3
                while store.load('recovery-barrier.json') is None:
                    self.assertLess(time.monotonic(), deadline)
                    time.sleep(.01)
                saved = store.load('recovery-barrier.json')
                self.assertEqual(saved['status'], 'waiting')
                self.assertNotIn('synthetic-source', str(saved))
                upstream.assert_not_called()
                store.save('recovery-release.json', {'action': 'discard'})
                thread.join(timeout=3)
                self.assertFalse(thread.is_alive())
                self.assertEqual(errors, [])
                self.assertEqual(result[0][0], 409)
                upstream.assert_not_called()
                self.assertEqual(store.load('recovery-barrier.json')['status'], 'discarded')
                self.assertEqual(barrier(request())[0], 200)
                upstream.assert_called_once()
            finally:
                store.save('recovery-release.json', {'action': 'discard'})
                thread.join(timeout=6)

    def test_expiry_and_invalid_policy_never_dispatch(self):
        with tempfile.TemporaryDirectory() as directory:
            store, upstream = Store(directory), Mock()
            barrier = RecoveryBarrier(upstream, lambda body: None, store, 1)
            with patch('recovery_barrier.time.monotonic', side_effect=[0, 2]):
                self.assertEqual(barrier(request())[0], 409)
            self.assertEqual(store.load('recovery-barrier.json')['status'], 'expired')
            self.assertEqual(barrier({'input': []})[0], 409)
            upstream.assert_not_called()
            with self.assertRaises(ValueError):
                RecoveryBarrier(upstream, lambda body: None, store, 1)
        with tempfile.TemporaryDirectory() as directory:
            def reject(body):
                raise ValueError('invalid model policy')
            store = Store(directory)
            barrier = RecoveryBarrier(upstream, reject, store, 1)
            self.assertEqual(barrier(request())[0], 400)
            self.assertIsNone(store.load('recovery-barrier.json'))
            upstream.assert_not_called()

    def test_malformed_release_fails_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            store, upstream = Store(directory), Mock()
            barrier = RecoveryBarrier(upstream, lambda body: None, store, 1)
            store.save('recovery-release.json', {'action': 'forward'})
            with self.assertRaises(ValueError):
                barrier(request())
            self.assertEqual(barrier({'input': []})[0], 409)
            upstream.assert_not_called()


if __name__ == '__main__':
    unittest.main()
