import argparse
from pathlib import Path
import tempfile
import unittest

from vm_executor_server import serve
from baseline_probe import capture
import os
import sys
import subprocess
import time


class ServerBoundaryTests(unittest.TestCase):
    def test_startup_rejects_existing_endpoint_or_pending_receipt(self):
        for filename in ('exec.sock', 'vm-active.json'):
            with self.subTest(filename=filename), tempfile.TemporaryDirectory() as name:
                base = Path(name).resolve()
                root, run = base / 'workspace', base / 'run'
                root.mkdir(mode=0o700)
                run.mkdir(mode=0o700)
                (run / filename).touch(mode=0o600)
                with self.assertRaises(ValueError):
                    serve(argparse.Namespace(root=root, socket=run / 'exec.sock'))
                self.assertTrue((run / filename).exists())

    def test_socket_directory_must_be_private_and_outside_workspace(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name).resolve()
            inside = root / 'inside'
            inside.mkdir(mode=0o700)
            with self.assertRaises(ValueError):
                serve(argparse.Namespace(root=root, socket=inside / 'exec.sock'))
            with tempfile.TemporaryDirectory() as other:
                run = Path(other).resolve()
                run.chmod(0o755)
                with self.assertRaises(ValueError):
                    serve(argparse.Namespace(root=root, socket=run / 'exec.sock'))

    def test_capture_cancellation_reaps_owned_process(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            pid = root / 'pid'
            command = [sys.executable, '-c', 'import os,time,sys; open(sys.argv[1],"w").write(str(os.getpid())); time.sleep(30)', str(pid)]
            started = time.monotonic()
            with self.assertRaises(subprocess.TimeoutExpired):
                capture(command, root, {'PATH': os.defpath}, 10, cancelled=pid.exists)
            self.assertLess(time.monotonic() - started, 5)
            with self.assertRaises(ProcessLookupError):
                os.kill(int(pid.read_text()), 0)


@unittest.skipUnless(all(os.environ.get(key) for key in ('HRNS_VM_BUNDLE', 'HRNS_VM_ZIG', 'HRNS_VM_NODE_RUNTIME', 'HRNS_TEST_BINARY')),
                     'explicit VM toolchain and worker paths required')
class WorkerVMIntegrationTests(unittest.TestCase):
    def test_worker_executes_node_and_rejects_shell_without_local_fallback(self):
        import json
        import signal
        base = Path(tempfile.mkdtemp(prefix='hrns-vm-worker-', dir='/tmp')).resolve()
        root, run = base / 'workspace', base / 'run'
        root.mkdir(mode=0o700)
        run.mkdir(mode=0o700)
        (root / 'solution.cjs').write_text('module.exports = x => x + 1;')
        endpoint = run / 'exec.sock'
        repository = Path(__file__).resolve().parents[1]
        command = [sys.executable, str(repository / 'eval/vm_executor_server.py'), '--root', str(root),
                   '--socket', str(endpoint), '--bundle', os.environ['HRNS_VM_BUNDLE'],
                   '--zig', os.environ['HRNS_VM_ZIG'], '--node-runtime', os.environ['HRNS_VM_NODE_RUNTIME']]
        with (run / 'service.log').open('wb') as log:
            server = subprocess.Popen(command, stdout=log, stderr=log, cwd=repository)
            try:
                deadline = time.monotonic() + 10
                while not endpoint.exists():
                    self.assertIsNone(server.poll(), (run / 'service.log').read_text())
                    self.assertLess(time.monotonic(), deadline)
                    time.sleep(.02)
                config = base / 'config.json'
                config.write_text(json.dumps({'executor_socket': str(endpoint), 'command_timeout_secs': 10}))
                fixture = base / 'fixture.json'
                calls = [('node-check', ['node', '-e', "process.stdout.write(String(require('./solution.cjs')(4)))"]),
                         ('shell-denied', ['sh', '-c', 'touch local-fallback'])]
                fixture.write_text(json.dumps([
                    {'role': 'assistant', 'tool_calls': [{'id': identifier, 'type': 'function', 'function':
                     {'name': 'exec', 'arguments': json.dumps({'argv': argv})}}]}
                    for identifier, argv in calls] + [{'role': 'assistant', 'content': 'verified'}]))
                result = capture([os.environ['HRNS_TEST_BINARY'], '--root', str(root), '--preset', 'minimum',
                                  '--fixture', str(fixture), '--config', str(config), '--allow-exec',
                                  '--plugin', str(repository / 'eval/fixtures/readonly_vm.lua'), '--json', 'verify node'],
                                 base, {'PATH': os.defpath}, 55)
                (run / 'worker.stdout').write_bytes(result.stdout)
                (run / 'worker.stderr').write_bytes(result.stderr)
                self.assertEqual(result.returncode, 0, result.stderr)
                events = [json.loads(line)['event'] for line in result.stdout.splitlines()]
                schema = next(tool['function'] for tool in events[0]['tools'] if tool['function']['name'] == 'exec')
                self.assertIn('read-only /workspace', schema['description'])
                self.assertEqual(schema['parameters']['properties']['timeout_secs']['enum'], [10])
                tools = [event for event in events if event['type'] == 'tool_end']
                self.assertEqual(len(tools), 2)
                self.assertFalse(tools[0]['is_error'])
                self.assertIn('exit_code=0 timed_out=false truncated=false\nstdout:\n5\n', tools[0]['result'])
                self.assertTrue(tools[1]['is_error'])
                self.assertFalse((root / 'local-fallback').exists())
                self.assertEqual(events[-1]['type'], 'done')
                self.assertFalse((run / 'vm-active.json').exists())
                self.assertTrue((run / 'vm-last.json').exists())
            finally:
                server.send_signal(signal.SIGTERM)
                server.wait(timeout=10)
            self.assertFalse(endpoint.exists())
