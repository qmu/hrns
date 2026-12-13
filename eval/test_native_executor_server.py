"""Real Docker controls for the native Unix executor service; Python is test driver only."""
import json
import os
from pathlib import Path
import select
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import unittest


ROOT = Path(__file__).resolve().parents[1]
BIN = Path(os.environ.get('HRNS_NATIVE_EXECUTOR_BIN', ROOT / 'target/debug/hrns'))
IMAGE = os.environ.get('HRNS_NATIVE_EXECUTOR_IMAGE')
DOCKER = os.environ.get('HRNS_NATIVE_DOCKER_PROGRAM', '/usr/local/bin/docker')


class NativeExecutorCheckpointTests(unittest.TestCase):
    def test_one_shot_checkpoint_reaches_and_releases_after_client_disconnect(self):
        with tempfile.TemporaryDirectory(prefix='hrns-native-exec-checkpoint-', dir='/tmp') as tmp:
            base = Path(tmp).resolve(); root = base / 'workspace'; root.mkdir(mode=0o700)
            socket_path = base / 'exec.sock'; nonce = 'a' * 64
            command = [str(BIN), 'executor-serve', '--socket', str(socket_path), '--root', str(root),
                       '--docker', shutil.which('true'), '--image', 'sha256:' + '0' * 64,
                       '--wall', '3', '--checkpoint-nonce', nonce]
            process = subprocess.Popen(command, env=dict(PATH='', HOME=str(base)),
                                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            try:
                self.assertTrue(select.select([process.stdout], [], [], 10)[0])
                self.assertEqual(process.stdout.readline(), b'Executor ready\n')
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as invalid:
                    invalid.settimeout(5); invalid.connect(str(socket_path))
                    bad = json.dumps(dict(argv=['__hrns_eval_checkpoint__', 'b' * 64],
                                          timeout_secs=2, output_limit=4096)).encode()
                    invalid.sendall(struct.pack('>I', len(bad)) + bad)
                    size = struct.unpack('>I', invalid.recv(4))[0]
                    self.assertIn('error', json.loads(invalid.recv(size)))
                self.assertFalse((base / 'checkpoint.json').exists())
                self.assertFalse((root / '.hrns/native-executor.record').exists())
                stream = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                try:
                    stream.connect(str(socket_path))
                    body = json.dumps(dict(argv=['__hrns_eval_checkpoint__', nonce],
                                           timeout_secs=2, output_limit=4096)).encode()
                    stream.sendall(struct.pack('>I', len(body)) + body)
                    receipt = base / 'checkpoint.json'
                    deadline = time.monotonic() + 5
                    while not receipt.exists() and time.monotonic() < deadline: time.sleep(.01)
                    self.assertEqual(json.loads(receipt.read_text()), dict(reached=True, released=False))
                finally: stream.close()
                deadline = time.monotonic() + 8
                while time.monotonic() < deadline:
                    if json.loads(receipt.read_text()).get('released'): break
                    time.sleep(.01)
                self.assertEqual(json.loads(receipt.read_text()), dict(reached=True, released=True))
                self.assertIsNone(process.poll())
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as again:
                    again.settimeout(5); again.connect(str(socket_path))
                    streamed = json.dumps(dict(argv=['__hrns_eval_checkpoint__', nonce],
                        timeout_secs=2, output_limit=4096, stream=True)).encode()
                    again.sendall(struct.pack('>I', len(streamed)) + streamed)
                    size = struct.unpack('>I', again.recv(4))[0]
                    frame = json.loads(again.recv(size))
                    self.assertEqual(frame['type'], 'result')
                    self.assertEqual(frame['result']['exit_code'], 0)
                process.terminate()
                self.assertEqual(process.wait(timeout=8), 0, process.stderr.read())
                self.assertFalse(socket_path.exists())
            finally:
                if process.poll() is None: process.terminate()
                process.communicate(timeout=8)

    def test_invalid_checkpoint_capability_is_rejected_before_socket_creation(self):
        with tempfile.TemporaryDirectory(prefix='hrns-native-exec-checkpoint-', dir='/tmp') as tmp:
            base = Path(tmp).resolve(); root = base / 'workspace'; root.mkdir(mode=0o700)
            socket_path = base / 'exec.sock'
            result = subprocess.run([str(BIN), 'executor-serve', '--socket', str(socket_path),
                '--root', str(root), '--docker', shutil.which('true'),
                '--image', 'sha256:' + '0' * 64, '--checkpoint-nonce', 'bad'],
                env=dict(PATH='', HOME=str(base)), capture_output=True, timeout=8)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(socket_path.exists())

    def test_workspace_quota_requires_both_bounded_limits_before_socket_creation(self):
        with tempfile.TemporaryDirectory(prefix='hrns-native-exec-quota-', dir='/tmp') as tmp:
            base = Path(tmp).resolve(); root = base / 'workspace'; root.mkdir(mode=0o700)
            socket_path = base / 'exec.sock'
            command = [str(BIN), 'executor-serve', '--socket', str(socket_path),
                '--root', str(root), '--docker', shutil.which('true'),
                '--image', 'sha256:' + '0' * 64]
            for options in (["--workspace-quota-mib", "16"],
                            ["--workspace-quota-inodes", "128"],
                            ["--workspace-quota-mib", "0", "--workspace-quota-inodes", "128"],
                            ["--workspace-quota-mib", "16", "--workspace-quota-inodes", "8"]):
                with self.subTest(options=options):
                    result = subprocess.run(command + options,
                        env=dict(PATH='', HOME=str(base)), capture_output=True, timeout=8)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(socket_path.exists())
            process = subprocess.Popen(command + ["--workspace-quota-mib", "16",
                "--workspace-quota-inodes", "128"],
                env=dict(PATH='', HOME=str(base)), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            try:
                self.assertTrue(select.select([process.stdout], [], [], 10)[0])
                self.assertEqual(process.stdout.readline(), b'Executor ready\n')
                process.terminate()
                _, error = process.communicate(timeout=8)
                self.assertEqual(process.returncode, 0, error)
                self.assertFalse(socket_path.exists())
            finally:
                if process.poll() is None:
                    process.terminate()
                    process.communicate(timeout=8)


@unittest.skipUnless(IMAGE, 'set HRNS_NATIVE_EXECUTOR_IMAGE to an installed sha256 image ID')
class NativeExecutorServerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='hrns-native-exec-server-', dir='/tmp')
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.root = self.base / 'workspace'
        self.root.mkdir(mode=0o700)
        self.socket = self.base / 'exec.sock'
        self.service_command = [str(BIN), 'executor-serve', '--socket', str(self.socket),
            '--root', str(self.root), '--docker', DOCKER, '--image', IMAGE, '--memory-mib', '128']
        self.process = subprocess.Popen(self.service_command,
            env=dict(PATH='', HOME=str(self.base)), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.addCleanup(self.stop)
        self.assertTrue(select.select([self.process.stdout], [], [], 10)[0])
        self.assertEqual(self.process.stdout.readline(), b'Executor ready\n')

    def stop(self):
        if self.process.poll() is None:
            self.process.terminate()
        _, error = self.process.communicate(timeout=30)
        self.assertEqual(self.process.returncode, 0, error)
        self.assertFalse(self.socket.exists())

    def request(self, body):
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as stream:
            stream.settimeout(30)
            stream.connect(str(self.socket))
            encoded = json.dumps(body).encode()
            stream.sendall(struct.pack('>I', len(encoded)) + encoded)
            def exact(size):
                data = b''
                while len(data) < size:
                    part = stream.recv(size-len(data))
                    if not part:
                        raise AssertionError('executor response was truncated')
                    data += part
                return data
            size = struct.unpack('>I', exact(4))[0]
            self.assertLessEqual(size, 1024*1024)
            return json.loads(exact(size))

    def test_invalid_request_refuses_then_worker_executes_in_docker(self):
        second = subprocess.run([str(BIN), 'executor-serve', '--socket', str(self.socket),
            '--root', str(self.root), '--docker', DOCKER, '--image', IMAGE],
            env=dict(PATH='', HOME=str(self.base)), capture_output=True, timeout=10)
        self.assertNotEqual(second.returncode, 0)
        self.assertTrue(self.socket.exists())
        refused = self.request(dict(argv=['/bin/busybox', 'sh', '-c', 'touch denied.txt'],
                                    timeout_secs=10, output_limit=4096, extra=True))
        self.assertEqual(refused, dict(error='executor rejected or failed the request'))
        self.assertFalse((self.root / 'denied.txt').exists())
        direct = self.request(dict(argv=['/bin/busybox', 'sh', '-c', 'printf DIRECT_OK'],
                                   timeout_secs=10, output_limit=4096))
        self.assertEqual(direct['stdout'], 'DIRECT_OK')
        self.assertEqual(direct['exit_code'], 0)
        self.assertTrue(direct['cleanup_confirmed'])
        memory = self.request(dict(argv=['/bin/busybox', 'sh', '-c',
            'cat /sys/fs/cgroup/memory.max 2>/dev/null || cat /sys/fs/cgroup/memory/memory.limit_in_bytes'],
            timeout_secs=10, output_limit=4096))
        self.assertEqual(memory['exit_code'], 0)
        self.assertEqual(memory['stdout'].strip(), str(128*1024*1024))
        config = self.base / 'config.json'
        config.write_text(json.dumps(dict(model='fixture', executor_socket=str(self.socket),
                                          command_timeout_secs=15)))
        fixture = self.base / 'fixture.json'
        fixture.write_text(json.dumps([{'choices': [{'message': {'role': 'assistant', 'tool_calls': [{
            'id': 'e1', 'type': 'function', 'function': {'name': 'exec', 'arguments': json.dumps({
                'argv': ['/bin/busybox', 'sh', '-c', 'printf NATIVE_WORKER_OK'], 'timeout_secs': 10})}}]},
            'finish_reason': 'tool_calls'}], 'usage': {'total_tokens': 1}},
            {'choices': [{'message': {'role': 'assistant', 'content': 'done'},
                          'finish_reason': 'stop'}], 'usage': {'total_tokens': 1}}]))
        worker = subprocess.run([str(BIN), '--preset', 'standard', '--root', str(self.root),
            '--config', str(config), '--fixture', str(fixture), '--allow-exec', '-p', '--json', 'go'],
            env=dict(PATH='', HOME=str(self.base)), capture_output=True, timeout=40)
        self.assertEqual(worker.returncode, 0, worker.stderr)
        events = [row['event'] for line in worker.stdout.splitlines()
                  if (row := json.loads(line)).get('event')]
        results = [event['result'] for event in events
                   if event.get('type') == 'tool_end' and event.get('name') == 'exec']
        self.assertEqual(len(results), 1)
        self.assertIn('NATIVE_WORKER_OK', results[0])
        self.assertIn('exit_code=0 timed_out=false truncated=false', results[0])
        self.assertTrue(any(event.get('type') == 'done' for event in events))
        journal = json.loads((self.root / '.hrns/native-executor.record').read_text())
        self.assertEqual(journal['status'], 'removed')

    def test_container_hardlinks_become_independent_files_and_symlinks_still_refuse(self):
        result = self.request(dict(argv=['/bin/busybox', 'sh', '-c',
            'printf code > artifact; ln artifact copy'], timeout_secs=10, output_limit=4096))
        self.assertEqual(result.get('exit_code'), 0, result)
        self.assertTrue(result['cleanup_confirmed'])
        for name in ('artifact', 'copy'):
            self.assertEqual((self.root / name).read_bytes(), b'code')
            self.assertEqual((self.root / name).stat().st_nlink, 1)
        (self.root / 'copy').write_bytes(b'edit')
        self.assertEqual((self.root / 'artifact').read_bytes(), b'code')
        refused = self.request(dict(argv=['/bin/busybox', 'sh', '-c',
            'printf changed > artifact; ln -s artifact alias'], timeout_secs=10, output_limit=4096))
        self.assertEqual(refused, dict(error='executor rejected or failed the request'))
        self.assertEqual((self.root / 'artifact').read_bytes(), b'code')
        self.assertFalse((self.root / 'alias').exists())
        journal = json.loads((self.root / '.hrns/native-executor.record').read_text())
        self.assertEqual(journal['status'], 'removed')
        self.assertTrue(journal['last_recovery']['cleanup_confirmed'])

    @unittest.skipUnless(sys.platform == 'darwin' and Path('/usr/bin/sandbox-exec').exists(),
                         'macOS client boundary required')
    def test_sandboxed_native_mcp_executes_via_native_socket(self):
        from macos_client_sandbox import command, profile
        policy = self.base / 'policy.json'
        policy.write_text(json.dumps(dict(executor_socket=str(self.socket), command_timeout_secs=10)))
        sandbox = self.base / 'sandbox.sb'
        sandbox.write_text(profile([BIN, policy], [self.root], unix_socket=self.socket))
        requests = [dict(jsonrpc='2.0', id=1, method='initialize', params=dict(protocolVersion='2025-06-18')),
                    dict(jsonrpc='2.0', method='notifications/initialized', params={}),
                    dict(jsonrpc='2.0', id=2, method='tools/call', params=dict(name='exec', arguments=dict(
                        argv=['/bin/busybox', 'sh', '-c', 'printf SANDBOX_NATIVE > output.txt'], timeout_secs=10)))]
        result = subprocess.run(command(BIN, ['mcp', '--root', str(self.root), '--config', str(policy),
                                             '--allow-exec'], sandbox),
                                input=('\n'.join(json.dumps(item) for item in requests)+'\n').encode(),
                                cwd=self.root, env=dict(PATH='', HOME=str(self.base)),
                                capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        responses = {row['id']: row for line in result.stdout.splitlines()
                     if (row := json.loads(line)).get('id') in (1, 2)}
        self.assertIn(1, responses)
        self.assertFalse(responses[2]['result']['isError'], responses[2])
        self.assertIn('exit_code=0', responses[2]['result']['content'][0]['text'])
        self.assertEqual((self.root / 'output.txt').read_text(), 'SANDBOX_NATIVE')
        self.assertEqual(json.loads((self.root / '.hrns/native-executor.record').read_text())['status'], 'removed')

    def test_client_disconnect_cancels_running_container_and_stops_service(self):
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as stream:
            stream.connect(str(self.socket))
            body = json.dumps(dict(argv=['/bin/busybox', 'sleep', '30'], timeout_secs=30,
                                   output_limit=4096)).encode()
            stream.sendall(struct.pack('>I', len(body)) + body)
            record = self.root / '.hrns/native-executor.record'
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                try:
                    state = json.loads(record.read_text())
                except (FileNotFoundError, json.JSONDecodeError):
                    state = {}
                if state.get('phase') == 'running':
                    break
                time.sleep(.02)
            else:
                self.fail('native Docker command did not enter running phase')
        self.process.wait(timeout=20)
        self.assertEqual(self.process.returncode, 0, self.process.stderr.read())
        interrupted = json.loads(record.read_text())
        self.assertEqual(interrupted['status'], 'removed')
        self.assertEqual(interrupted['last_recovery']['workspace_writeback'], 'not_started')

    def test_sigkill_restarts_only_after_owned_container_recovery(self):
        stream = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.addCleanup(stream.close)
        stream.connect(str(self.socket))
        body = json.dumps(dict(argv=['/bin/busybox', 'sleep', '30'], timeout_secs=30,
                               output_limit=4096)).encode()
        stream.sendall(struct.pack('>I', len(body)) + body)
        record = self.root / '.hrns/native-executor.record'
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            try:
                state = json.loads(record.read_text())
            except (FileNotFoundError, json.JSONDecodeError):
                state = {}
            if state.get('phase') == 'running':
                break
            time.sleep(.02)
        else:
            self.fail('native Docker command did not enter running phase')
        self.process.kill()
        self.process.communicate(timeout=10)
        self.assertNotEqual(self.process.returncode, 0)
        self.process = subprocess.Popen(self.service_command,
            env=dict(PATH='', HOME=str(self.base)), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertTrue(select.select([self.process.stdout], [], [], 20)[0])
        self.assertEqual(self.process.stdout.readline(), b'Executor ready\n')
        recovered = json.loads(record.read_text())
        self.assertEqual(recovered['status'], 'removed')
        self.assertEqual(recovered['last_recovery']['command_outcome'], 'unknown')
        self.assertFalse(recovered['last_recovery']['automatic_replay'])
        self.assertTrue(recovered['last_recovery']['cleanup_confirmed'])
        self.assertEqual(recovered['last_recovery']['workspace_writeback'], 'not_started')
        self.assertFalse(Path(recovered['last_recovery']['stage']).exists())
        self.assertFalse(Path(recovered['scratch']).exists())
        fresh = self.request(dict(argv=['/bin/busybox', 'sh', '-c', 'printf NEXT_ONLY'],
                                  timeout_secs=10, output_limit=4096))
        self.assertEqual(fresh['stdout'], 'NEXT_ONLY')
        self.assertTrue(fresh['cleanup_confirmed'])

    def test_unknown_writeback_blocks_restart_without_discarding_stage(self):
        result = self.request(dict(argv=['/bin/busybox', 'true'],
                                   timeout_secs=10, output_limit=4096))
        self.assertEqual(result['exit_code'], 0)
        record_path = self.root / '.hrns/native-executor.record'
        record = json.loads(record_path.read_text())
        self.process.terminate()
        self.assertEqual(self.process.wait(timeout=10), 0)
        self.assertFalse(self.socket.exists())
        with tempfile.TemporaryDirectory(prefix='hrns-step-', dir='/tmp') as stage:
            retained = Path(stage) / 'retained-payload'
            retained.write_bytes(b'not implicitly published')
            record['status'] = 'pending'
            record['phase'] = 'writeback'
            record['stage'] = str(Path(stage).resolve())
            record_path.write_text(json.dumps(record))
            restarted = subprocess.run(self.service_command,
                env=dict(PATH='', HOME=str(self.base)), capture_output=True, timeout=10)
            self.assertNotEqual(restarted.returncode, 0)
            self.assertIn(b'write-back unresolved', restarted.stderr)
            self.assertFalse(self.socket.exists())
            self.assertTrue(Path(stage).is_dir())
            self.assertEqual(retained.read_bytes(), b'not implicitly published')
            self.assertFalse((self.root / 'retained-payload').exists())
            pending = json.loads(record_path.read_text())
            self.assertEqual(pending['status'], 'pending')
            self.assertEqual(pending['last_recovery']['workspace_writeback'], 'unknown')
            self.assertFalse(pending['last_recovery']['automatic_replay'])
