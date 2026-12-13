"""Optional actual Codex CLI → native gateway boundary, with empty auth and no inference."""
import hashlib
import json
import os
from pathlib import Path
import select
import subprocess
import tempfile
import unittest

from baseline_probe import capture, setup
from native_client_config import environment_for
from receipt_io import read_receipt

ROOT = Path(__file__).resolve().parents[1]
PINNED_CODEX_SHA256 = 'd8990e3ee7acfbc26f91265b12a1a83f0fee40d0e0f8f1f40a37d4ec21f499cf'


class NativeCodexClientBoundaryTests(unittest.TestCase):
    @unittest.skipUnless(os.environ.get('HRNS_CODEX_BIN'), 'explicit installed Codex binary required')
    def test_installed_code_mode_catalog_reaches_auth_boundary(self):
        codex = Path(os.environ['HRNS_CODEX_BIN']).resolve(strict=True)
        self.assertEqual(hashlib.sha256(codex.read_bytes()).hexdigest(), PINNED_CODEX_SHA256)
        binary = Path(os.environ.get('HRNS_NATIVE_HTTP_BIN', ROOT / 'target/debug/hrns')).resolve(strict=True)
        with tempfile.TemporaryDirectory(prefix='hrns-native-codex-code-', dir='/tmp') as tmp:
            base = Path(tmp)
            for name in ('workspace', 'auth', 'client'):
                (base / name).mkdir(mode=0o700)
            run = base / 'gateway'
            with (base / 'gateway.stderr').open('wb') as errors:
                gateway = subprocess.Popen([str(binary), 'control', 'gateway', '--auth-dir', str(base / 'auth'),
                    '--run-dir', str(run), '--model', 'gpt-6.1-sol', '--request-profile', 'codex-native-v1',
                    '--max-requests', '1', '--max-tokens', '1000'],
                    env={'HOME': str(base), 'PATH': ''}, stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE, stderr=errors)
                try:
                    self.assertTrue(select.select([gateway.stdout], [], [], 10)[0])
                    self.assertEqual(gateway.stdout.readline(), b'Private native gateway ready\n')
                    access = read_receipt(run / 'http-access.json')
                    environment = environment_for(base / 'client', access['token'])
                    command = setup('codex', codex, 'gpt-6.1-sol', base / 'workspace')
                    index = command.index('--disable')
                    self.assertEqual(command[index + 1], 'shell_tool')
                    del command[index:index + 2]
                    command[command.index('--sandbox') + 1] = 'workspace-write'
                    command[-1] = 'Use the shell tool to write a small file named proof.txt.'
                    settings = {
                        'model_provider': 'hrns_gateway',
                        'model_providers.hrns_gateway.name': 'hrns evaluation',
                        'model_providers.hrns_gateway.base_url': access['base_url'],
                        'model_providers.hrns_gateway.env_key': 'HRNS_GATEWAY_TOKEN',
                        'model_providers.hrns_gateway.wire_api': 'responses',
                        'model_providers.hrns_gateway.requires_openai_auth': False,
                        'model_providers.hrns_gateway.request_max_retries': 0,
                        'model_providers.hrns_gateway.stream_max_retries': 0,
                        'model_providers.hrns_gateway.supports_websockets': False,
                    }
                    for key, value in settings.items():
                        command[-1:-1] = ['-c', key + '=' + json.dumps(value)]
                    result = capture(command, base / 'workspace', environment, 25)
                    events = [json.loads(line) for line in result.stdout.splitlines() if line.startswith(b'{')]
                    self.assertEqual(result.returncode, 1)
                    self.assertIn('turn.failed', [event.get('type') for event in events])
                    self.assertEqual(read_receipt(run / 'inference/budget.json')['requests'], 1)
                    self.assertFalse(list((run / 'inference').glob('request-*.json')))
                    self.assertFalse((base / 'workspace/proof.txt').exists())
                finally:
                    gateway.terminate()
                    gateway.wait(timeout=10)
                    gateway.stdout.close()
                self.assertFalse((run / 'http-access.json').exists())

    @unittest.skipUnless(os.environ.get('HRNS_CODEX_BIN'), 'explicit installed Codex binary required')
    def test_installed_client_request_reaches_auth_boundary_without_inference(self):
        codex = Path(os.environ['HRNS_CODEX_BIN']).resolve(strict=True)
        self.assertEqual(hashlib.sha256(codex.read_bytes()).hexdigest(), PINNED_CODEX_SHA256)
        binary = Path(os.environ.get('HRNS_NATIVE_HTTP_BIN', ROOT / 'target/debug/hrns')).resolve(strict=True)
        with tempfile.TemporaryDirectory(prefix='hrns-native-codex-client-', dir='/tmp') as tmp:
            base = Path(tmp)
            for name in ('workspace', 'auth', 'client'):
                (base / name).mkdir(mode=0o700)
            run = base / 'gateway'
            with (base / 'gateway.stderr').open('wb') as errors:
                gateway = subprocess.Popen([str(binary), 'control', 'gateway', '--auth-dir', str(base / 'auth'),
                    '--run-dir', str(run), '--model', 'gpt-6.1-sol', '--request-profile', 'codex-native-v1',
                    '--max-requests', '1', '--max-tokens', '1000'],
                    env={'HOME': str(base), 'PATH': ''}, stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE, stderr=errors)
                try:
                    self.assertTrue(select.select([gateway.stdout], [], [], 10)[0])
                    self.assertEqual(gateway.stdout.readline(), b'Private native gateway ready\n')
                    access = read_receipt(run / 'http-access.json')
                    environment = environment_for(base / 'client', access['token'])
                    command = setup('codex', codex, 'gpt-6.1-sol', base / 'workspace')
                    settings = {
                        'model_provider': 'hrns_gateway',
                        'model_providers.hrns_gateway.name': 'hrns evaluation',
                        'model_providers.hrns_gateway.base_url': access['base_url'],
                        'model_providers.hrns_gateway.env_key': 'HRNS_GATEWAY_TOKEN',
                        'model_providers.hrns_gateway.wire_api': 'responses',
                        'model_providers.hrns_gateway.requires_openai_auth': False,
                        'model_providers.hrns_gateway.request_max_retries': 0,
                        'model_providers.hrns_gateway.stream_max_retries': 0,
                        'model_providers.hrns_gateway.supports_websockets': False,
                    }
                    for key, value in settings.items():
                        command[-1:-1] = ['-c', key + '=' + json.dumps(value)]
                    result = capture(command, base / 'workspace', environment, 25)
                    events = [json.loads(line) for line in result.stdout.splitlines() if line.startswith(b'{')]
                    self.assertEqual(result.returncode, 1)
                    self.assertIn('turn.failed', [event.get('type') for event in events])
                    self.assertEqual(read_receipt(run / 'inference/budget.json')['requests'], 1)
                    self.assertFalse(list((run / 'inference').glob('request-*.json')))
                    self.assertEqual(list((base / 'auth').iterdir()), [base / 'auth/lock'])
                finally:
                    gateway.terminate()
                    gateway.wait(timeout=10)
                    gateway.stdout.close()
                self.assertFalse((run / 'http-access.json').exists())
