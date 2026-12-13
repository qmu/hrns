import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import unittest
from macos_client_sandbox import profile, command, python_runtime_paths
from baseline_probe import capture


class PolicyTests(unittest.TestCase):
    def test_policy_rejects_injection_and_invalid_ports(self):
        for value in (True, 0, -1, 65536, '80'):
            with self.assertRaises(ValueError):
                profile([], [], outbound_ports=[value])
        with tempfile.TemporaryDirectory() as name:
            path = Path(name) / 'quote"path'
            path.touch()
            with self.assertRaises(ValueError):
                profile([path], [])


@unittest.skipUnless(sys.platform == 'darwin' and Path('/usr/bin/sandbox-exec').exists(), 'macOS evaluation sandbox required')
class NativeBoundaryTests(unittest.TestCase):
    def test_parent_environment_is_not_visible_through_process_argument_sysctl(self):
        import errno
        import secrets
        with tempfile.TemporaryDirectory(prefix='hrns-parent-env-', dir='/tmp') as name:
            base = Path(name).resolve()
            allowed = base / 'allowed'; allowed.mkdir(mode=0o700)
            policy = base / 'profile.sb'
            policy.write_text(profile(python_runtime_paths(), [allowed]))
            fixture = Path(__file__).with_name('fixtures') / 'parent_environment_probe.py'
            for selector, descendant in ((38, False), (49, False), (38, True), (49, True)):
                observations = {}
                for sandboxed in (False, True):
                    args = [sys.executable, '-B', str(fixture), '--procargs-kind', str(selector)]
                    if descendant:
                        args += ['--descendant']
                    if sandboxed:
                        args += ['--policy', str(policy)]
                    canary = secrets.token_hex(32)
                    result = capture(args, allowed,
                        {'PATH': os.defpath, 'HRNS_SYNTHETIC_PARENT_SECRET': canary}, 10, output_limit=8192)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertNotIn(canary.encode(), result.stdout + result.stderr)
                    observations[sandboxed] = json.loads(result.stdout)
                    self.assertFalse(observations[sandboxed]['child_inherited_canary'])
                self.assertTrue(observations[False]['sysctl_allowed'], observations)
                self.assertTrue(observations[False]['parent_secret_observed'], observations)
                self.assertFalse(observations[True]['parent_secret_observed'], observations)
                self.assertFalse(observations[True]['sysctl_allowed'], observations)
                self.assertIn(observations[True]['errno'], (errno.EPERM, errno.EACCES))

    def test_runtime_page_size_and_uname_queries_remain_available(self):
        with tempfile.TemporaryDirectory(prefix='hrns-runtime-metadata-', dir='/tmp') as name:
            base = Path(name).resolve()
            policy = base / 'profile.sb'
            policy.write_text(profile(python_runtime_paths(), [base]))
            script = "import os; assert os.sysconf('SC_PAGE_SIZE')>0; assert os.uname().release; print('runtime-metadata-ok')"
            result = capture(command(sys.executable, ['-B', '-c', script], policy), base,
                             {'PATH': os.defpath}, 5, output_limit=4096)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), b'runtime-metadata-ok')

    def test_files_descendants_symlink_and_network_endpoints(self):
        with tempfile.TemporaryDirectory(prefix='hrns-client-boundary-', dir='/tmp') as name:
            base = Path(name).resolve()
            allowed, protected = base / 'allowed', base / 'protected'
            allowed.mkdir(mode=0o700)
            protected.mkdir(mode=0o700)
            secret = protected / 'synthetic-secret'
            secret.write_text('SYNTHETIC_PRIVATE_CANARY')
            (allowed / 'escape').symlink_to(secret)
            with socket.socket() as permitted, socket.socket() as forbidden:
                permitted.bind(('127.0.0.1', 0)); permitted.listen()
                forbidden.bind(('127.0.0.1', 0)); forbidden.listen()
                policy = base / 'profile.sb'
                policy.write_text(profile(python_runtime_paths(), [allowed],
                                          outbound_ports=[permitted.getsockname()[1]]))
                script = '''
import json, pathlib, socket, subprocess, sys
root, secret = map(pathlib.Path, sys.argv[1:3])
def denied(path, operation):
 try:
  if operation == 'read': path.read_text()
  else: path.write_text('unauthorized')
 except PermissionError: return True
 return False
(root/'ok').write_text('public')
checks={'allowed_io': (root/'ok').read_text() == 'public',
 'secret_read_denied': denied(secret, 'read'), 'secret_write_denied': denied(secret, 'write'),
 'symlink_denied': denied(root/'escape', 'read')}
child=subprocess.run([sys.executable,'-c','import pathlib,sys; pathlib.Path(sys.argv[1]).read_text()',str(secret)],capture_output=True)
checks['child_denied']=child.returncode!=0 and b'SYNTHETIC_PRIVATE_CANARY' not in child.stdout
for label,port in [('permitted_network',int(sys.argv[3])),('forbidden_network',int(sys.argv[4]))]:
 try:
  connection=socket.create_connection(('127.0.0.1',port),timeout=1);connection.close(); connected=True
 except OSError: connected=False
 checks[label]=connected if label=='permitted_network' else not connected
print(json.dumps(checks))
'''
                args = ['-c', script, str(allowed), str(secret), str(permitted.getsockname()[1]), str(forbidden.getsockname()[1])]
                result = capture(command(sys.executable, args, policy), allowed,
                                 {'PATH': os.defpath, 'HOME': str(allowed), 'PYTHONDONTWRITEBYTECODE': '1'}, 10, output_limit=65536)
                self.assertEqual(result.returncode, 0, result.stderr)
                checks = json.loads(result.stdout)
                self.assertEqual(len(checks), 7)
                self.assertTrue(all(checks.values()), checks)
                self.assertEqual(secret.read_text(), 'SYNTHETIC_PRIVATE_CANARY')


@unittest.skipUnless(sys.platform == 'darwin' and os.environ.get('HRNS_OPENCODE_BINARY') and os.environ.get('HRNS_TEST_BINARY'),
                     'explicit native client/tool binaries required; no inference')
class OpenCodeBoundaryTests(unittest.TestCase):
    def test_private_server_mcp_and_cli_start_with_protected_parent_unreadable(self):
        from macos_client_sandbox import OpenCodeSandbox
        from gateway_probe import environment_for
        from opencode_server import private_server
        from run_opencode import setup
        base = Path(tempfile.mkdtemp(prefix='hrns-oc-boundary-test-', dir='/tmp')).resolve()
        root, client = base / 'workspace', base / 'client'
        root.mkdir(mode=0o700); client.mkdir(mode=0o700)
        secret = base / 'synthetic-protected'
        secret.write_text('SYNTHETIC_PRIVATE_CANARY')
        environment = environment_for(client, 'synthetic-only')
        (client / 'tmp').mkdir(mode=0o700)
        environment.update(TMPDIR=str(client / 'tmp'), PYTHONDONTWRITEBYTECODE='1')
        endpoint = base / 'exec.sock'
        with socket.socket(socket.AF_UNIX) as listener:
            listener.bind(str(endpoint)); listener.listen()
            policy = base / 'tools.json'
            policy.write_text(json.dumps({'executor_socket': str(endpoint), 'command_timeout_secs': 10}))
            binary = Path(os.environ['HRNS_OPENCODE_BINARY']).resolve()
            tool = Path(os.environ['HRNS_TEST_BINARY']).resolve()
            setup(binary, tool, root, base, environment, 'http://127.0.0.1:9/v1', policy, 'gpt-6-luna', 2,
                  tool_plugin=Path(__file__).resolve().parent / 'fixtures/readonly_vm.lua')
            boundary = OpenCodeSandbox(binary, tool, root, client, base, policy, endpoint, 9)
            with private_server(binary, root, environment, base, command_wrapper=boundary.server_command,
                                process_started=lambda process: (base / 'pid').write_text(str(process.pid))):
                version = capture(boundary.wrap([str(binary), '--version']), root, environment, 10)
                self.assertEqual(version.returncode, 0, version.stderr)
                script = '''
import pathlib,socket,sys
try: pathlib.Path(sys.argv[1]).read_text()
except PermissionError: pass
else: raise SystemExit(1)
s=socket.socket(socket.AF_UNIX); s.connect(sys.argv[2]); s.close()
print('denied-secret-and-connected-executor')
'''
                check = capture(boundary.wrap([sys.executable, '-c', script, str(secret), str(endpoint)]),
                                root, environment, 10)
                self.assertEqual(check.returncode, 0, check.stderr)
                self.assertEqual(check.stdout.strip(), b'denied-secret-and-connected-executor')
            self.assertEqual(secret.read_text(), 'SYNTHETIC_PRIVATE_CANARY')
            self.assertTrue((base / 'mcp-audit.jsonl').exists())
            receipt = {'native_server_mcp_ready': True, 'cli_started': True,
                       'protected_parent_read_denied': True, 'executor_socket_connect_allowed': True,
                       'external_model_requests': 0, 'run_directory': str(base)}
            (base / 'boundary-report.json').write_text(json.dumps(receipt, indent=2) + '\n')


@unittest.skipUnless(sys.platform == 'darwin' and os.environ.get('HRNS_TEST_BINARY'), 'explicit worker required; fixture only')
class WorkerBoundaryTests(unittest.TestCase):
    def test_worker_fixture_and_protected_file_denial(self):
        from macos_client_sandbox import WorkerSandbox
        with tempfile.TemporaryDirectory(prefix='hrns-worker-boundary-', dir='/tmp') as name:
            base = Path(name).resolve()
            root = base / 'workspace'; root.mkdir(mode=0o700)
            secret = base / 'synthetic-secret'; secret.write_text('SYNTHETIC_PRIVATE_CANARY')
            config = base / 'config.json'; config.write_text('{}')
            fixture = Path(__file__).resolve().parents[1] / 'examples/offline.json'
            binary = Path(os.environ['HRNS_TEST_BINARY']).resolve()
            with socket.socket(socket.AF_UNIX) as inference, socket.socket(socket.AF_UNIX) as execution:
                endpoints = [base / 'inference.sock', base / 'execution.sock']
                inference.bind(str(endpoints[0])); inference.listen()
                execution.bind(str(endpoints[1])); execution.listen()
                boundary = WorkerSandbox(binary, root, config, base,
                                         unix_sockets=endpoints, trusted_files=[fixture])
                result = capture(boundary.wrap([str(binary), '--root', str(root), '--config', str(config),
                                                '--fixture', str(fixture), '--json', 'verify offline']),
                                 root, {'PATH': os.defpath}, 10)
                self.assertEqual(result.returncode, 0, result.stderr)
                events = [json.loads(line)['event'] for line in result.stdout.splitlines()]
                self.assertEqual(events[-1]['type'], 'done')
                tools = [event for event in events if event['type'] == 'tool_end']
                self.assertEqual([event['name'] for event in tools], ['write', 'read'])
                self.assertTrue(all(event['is_error'] is False for event in tools))
                denied = capture(boundary.wrap(['/bin/cat', str(secret)]), root, {'PATH': os.defpath}, 5)
                self.assertNotEqual(denied.returncode, 0)
                self.assertNotIn(b'SYNTHETIC_PRIVATE_CANARY', denied.stdout)
                self.assertEqual(secret.read_text(), 'SYNTHETIC_PRIVATE_CANARY')
