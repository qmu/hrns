"""Offline controls for the actual native SSH-side launcher (no model service)."""
import json
import os
from pathlib import Path
import signal
import selectors
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'eval/legacy_control'))
from worker_transport import pump
BIN = Path(os.environ.get('HRNS_REMOTE_BIN', ROOT / 'target/debug/hrns')).resolve()


class NativeRemoteTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='hrns-remote-test-')
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        for name in ('workspace', 'plugins'):
            (self.base / name).mkdir(mode=0o700)
        self.config = dict(broker_stdio=True, max_subagents=0, model='fixture', max_retries=0,
                           max_requests=4, max_total_tokens=1000)
        self.task = dict(version=1, id='t', invocation_id='one', objective='write notes', memory=[],
                         capabilities=dict(write=True, exec=False),
                         limits=dict(max_requests=4, max_total_tokens=1000))

    def start(self, seconds=10, native=False):
        for name, value in [('config', self.config), ('task', self.task)]:
            (self.base / (name + '.json')).write_text(json.dumps(value))
        process = subprocess.Popen([str(BIN), 'remote-run', str(self.base), str(seconds)] + (['--parent-stdio'] if native else []),
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   env=dict(os.environ, HRNS_MODEL='must-not-inherit'))
        def cleanup():
            if process.poll() is None:
                process.kill()
            process.wait(timeout=5)
            for pipe in (process.stdin, process.stdout, process.stderr):
                pipe.close()
        self.addCleanup(cleanup)
        return process

    def receipt(self):
        return json.loads((self.base / '.hrns/remote-launch.record').read_text())

    def test_real_worker_returns_artifact_and_refuses_replay(self):
        replies = [('write', dict(path='notes.txt', content='native\n')),
                   ('finish', dict(status='completed', reason_code='offline', summary='done',
                                   handoff='', changed_paths=['notes.txt']))]
        def complete(body):
            self.assertEqual(body['model'], 'fixture')
            name, args = replies.pop(0)
            return dict(status='completed', output=[dict(type='function_call', namespace='hrns',
                        name=name, call_id=name, arguments=json.dumps(args))], usage=dict(total_tokens=10))
        process = self.start()
        result = pump(process, complete, time.monotonic() + 10, expected_task=('t', 'one'))
        self.assertEqual(process.wait(timeout=5), 0)
        self.assertEqual(result['task_result']['status'], 'completed')
        self.assertEqual((self.base / 'workspace/notes.txt').read_text(), 'native\n')
        receipt = self.receipt()
        self.assertEqual(receipt['status'], 'returned')
        self.assertTrue(receipt['worker_reaped'])
        repeated = self.start()
        repeated.communicate(timeout=5)
        self.assertNotEqual(repeated.returncode, 0)
        self.assertEqual(self.receipt(), receipt)
        overwrite = subprocess.run([str(BIN), 'remote-file', str(self.base), 'put',
                                    'workspace/notes.txt', '1024'], input=b'changed',
                                   capture_output=True, timeout=5)
        self.assertNotEqual(overwrite.returncode, 0)
        self.assertEqual((self.base/'workspace/notes.txt').read_text(), 'native\n')

    def test_native_parent_protocol_preserves_usage_and_sequence(self):
        self.config['broker_stdio'] = False
        process = self.start(native=True)
        calls = [('write', dict(path='native.txt', content='parent protocol\n')),
                 ('finish', dict(status='completed', reason_code='offline', summary='done',
                                 handoff='', changed_paths=['native.txt']))]
        sequences = []
        terminal = None
        # The worker waits for each reply, so each readiness event has one frame.
        with selectors.DefaultSelector() as poll:
            poll.register(process.stdout, selectors.EVENT_READ)
            for _ in range(3):
                self.assertTrue(poll.select(5), 'native worker frame timed out')
                frame = json.loads(process.stdout.readline())
                if frame['type'] == 'task_result':
                    terminal = frame
                    break
                self.assertEqual(frame['type'], 'model_request')
                self.assertIn('messages', frame['request'])
                self.assertNotIn('model', frame['request'])
                sequences.append(frame['seq'])
                name, args = calls.pop(0)
                response = dict(choices=[dict(message=dict(role='assistant', content=None,
                    tool_calls=[dict(id=name, type='function', function=dict(name=name,
                        arguments=json.dumps(args)))]), finish_reason='tool_calls')],
                    usage=dict(total_tokens=10))
                process.stdin.write((json.dumps(dict(type='model_response',
                    seq=frame['seq'], response=response)) + '\n').encode())
                process.stdin.flush()
        self.assertEqual(process.wait(timeout=5), 0)
        self.assertIsNotNone(terminal)
        self.assertEqual(terminal['status'], 'completed')
        self.assertEqual(terminal['usage']['requests'], 2)
        self.assertEqual(terminal['usage']['tokens'], 20)
        self.assertEqual(len(set(sequences)), 2)
        self.assertEqual((self.base / 'workspace/native.txt').read_text(), 'parent protocol\n')
        self.assertEqual(self.receipt()['status'], 'returned')

    def test_rejects_ambiguous_parent_transport(self):
        process = self.start(native=True)
        process.communicate(timeout=5)
        self.assertNotEqual(process.returncode, 0)
        self.assertFalse((self.base / '.hrns/remote-launch.record').exists())

    def test_deadline_reaps_worker_and_records_unknown(self):
        process = self.start(1)
        # Keep the parent's input open, deliberately withholding inference.
        process.wait(timeout=5)
        receipt = self.receipt()
        self.assertEqual(receipt['status'], 'unknown')
        self.assertTrue(receipt['timed_out'])
        self.assertTrue(receipt['worker_reaped'])
        with self.assertRaises(ProcessLookupError):
            os.kill(receipt['worker_pid'], 0)

    def test_cancellation_reaps_worker(self):
        process = self.start()
        until = time.monotonic() + 5
        while time.monotonic() < until:
            try:
                if self.receipt()['status'] == 'running':
                    break
            except (FileNotFoundError, json.JSONDecodeError):
                pass
            time.sleep(.01)
        else:
            self.fail('worker did not start')
        process.send_signal(signal.SIGTERM)
        process.wait(timeout=5)
        receipt = self.receipt()
        self.assertTrue(receipt['cancelled'])
        self.assertTrue(receipt['worker_reaped'])
        self.assertEqual(receipt['status'], 'unknown')

    def test_binary_transfer_rejects_escape_and_symlink(self):
        def transfer(action, name, data=b''):
            return subprocess.run([str(BIN), 'remote-file', str(self.base), action, name, '1024'],
                                  input=data, capture_output=True, timeout=5)
        payload = b'\x00\xffbinary'
        self.assertEqual(transfer('put', 'workspace/data.bin', payload).returncode, 0)
        self.assertEqual(transfer('get', 'workspace/data.bin').stdout, payload)
        outside = self.base / 'outside.txt'
        outside.write_text('must not export')
        (self.base/'workspace/link').symlink_to(outside)
        self.assertNotEqual(transfer('get', 'workspace/link').returncode, 0)
        self.assertNotEqual(transfer('put', 'workspace/../escape', b'no').returncode, 0)
        self.assertNotEqual(transfer('get', 'config.json').returncode, 0)

    def test_transfer_refuses_active_worker(self):
        (self.base/'workspace/data.txt').write_text('data')
        process = self.start(2)
        until = time.monotonic() + 5
        while time.monotonic() < until:
            try:
                if self.receipt()['status'] == 'running':
                    break
            except (FileNotFoundError, json.JSONDecodeError):
                pass
            time.sleep(.01)
        else:
            self.fail('worker did not start')
        result = subprocess.run([str(BIN), 'remote-file', str(self.base), 'get',
                                 'workspace/data.txt', '1024'], capture_output=True, timeout=5)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, b'')
        process.send_signal(signal.SIGTERM)
        process.wait(timeout=5)

    def test_rejects_local_credentials_before_launch(self):
        self.config['api_key'] = 'synthetic-local-key'
        process = self.start()
        process.communicate(timeout=5)
        self.assertNotEqual(process.returncode, 0)
        self.assertFalse((self.base / '.hrns/remote-launch.record').exists())


if __name__ == '__main__':
    unittest.main()
