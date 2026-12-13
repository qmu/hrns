"""Pinned native step-limit protocol against a synthetic provider; no OAuth/model calls."""
import json
import os
from pathlib import Path
import secrets
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest

from gateway_probe import environment_for
from auth import AuthError, Store
from gateway_processor import BrokerProcessor
from broker import BudgetExhausted
from http_gateway import GatewayServer
from native_requests import validate_opencode
from opencode_server import private_server
from opencode_turns import Turns
from run_opencode import setup
from test_opencode_recovery_native import mutation_events
from test_opencode_turns_native import response_events


@unittest.skipUnless(os.environ.get('HRNS_OPENCODE_BINARY') and os.environ.get('HRNS_TEST_BINARY'),
                     'explicit native binaries required; synthetic provider only')
class NativeStepLimitTests(unittest.TestCase):
    def test_final_message_request_at_native_step_limit(self):
        for mode, legacy, old_steps in [('legacy', True, True), ('v2_old_steps', False, True), ('current', False, False)]:
            with self.subTest(mode=mode), tempfile.TemporaryDirectory(prefix='hrns-native-steps-', dir='/tmp') as temporary:
                directory = Path(temporary).resolve()
                root, client = directory / 'workspace', directory / 'client'
                root.mkdir(mode=0o700); client.mkdir(mode=0o700)
                (root / 'public.txt').write_text('public')
                requests, rejections, budget_rejections = [], [], []
                def validate(body, model, effort):
                    if legacy and body.get('tool_choice', 'auto') != 'auto':
                        raise AuthError('unsupported native tool selection')
                    validate_opencode(body, model, effort)
                def stream(body):
                    if len(requests) >= 6:
                        budget_rejections.append(True)
                        raise BudgetExhausted('broker run budget exhausted')
                    requests.append(body)
                    index = len(requests)
                    events = response_events(index, 'Fixture stopped at its step limit.') if body.get('tool_choice') == 'none' else mutation_events(listing_index=index)
                    for chunk in events:
                        yield json.loads(chunk.split(b'\ndata: ', 1)[1])
                broker = SimpleNamespace(model='gpt-6-luna', effort='low', validator=validate, stream=stream)
                capability = secrets.token_hex(32)
                gateway = GatewayServer(BrokerProcessor(broker, policy_rejected=rejections.append), capability)
                thread = threading.Thread(target=gateway.serve_forever, kwargs={'poll_interval': .01}, daemon=True)
                thread.start()
                try:
                    environment = environment_for(client, capability)
                    policy = directory / 'tools.json'
                    Store(directory).save(policy.name, {'executor_socket': str(directory / 'absent.sock')})
                    binary = Path(os.environ['HRNS_OPENCODE_BINARY']).resolve()
                    tool = Path(os.environ['HRNS_TEST_BINARY']).resolve()
                    command, config = setup(binary, tool, root, directory, environment,
                                       f'http://127.0.0.1:{gateway.server_port}/v1', policy, 'gpt-6-luna', 6)
                    if old_steps:
                        config['agents']['build']['steps'] = 7
                        environment['OPENCODE_CONFIG_CONTENT'] = json.dumps(config)
                    with private_server(binary, root, environment, directory) as (server, child_env):
                        command[2:2] = ['--server', server]
                        turns = Turns(command, binary, root, child_env, directory, server, time.monotonic() + 30)
                        result = turns.invoke('Inspect the public workspace then report honestly.', 0, 25)
                    self.assertTrue(turns.cleanup_confirmed)
                    if legacy:
                        self.assertEqual(rejections, ['native_tool_choice_none'])
                        self.assertEqual(len(requests), 6)
                        self.assertNotEqual(result['outcome'], 'completed')
                    elif old_steps:
                        self.assertEqual(rejections, [])
                        self.assertEqual(budget_rejections, [True])
                        self.assertEqual(len(requests), 6)
                        self.assertNotEqual(result['outcome'], 'completed')
                    else:
                        self.assertEqual(rejections, [], {'rejections': rejections, 'result': result})
                        self.assertEqual(budget_rejections, [])
                        self.assertEqual(len(requests), 6)
                        self.assertEqual(requests[-1].get('tool_choice'), 'none')
                        self.assertEqual(result['outcome'], 'completed', result)
                        self.assertTrue(turns.last['completion_record_verified'])
                    choices = [r.get('tool_choice', 'auto') for r in requests]
                    self.assertTrue(all(choice == 'auto' for choice in choices[:6 if old_steps else 5]))
                    audit = [json.loads(line) for line in (directory / 'mcp-audit.jsonl').read_text().splitlines()]
                    self.assertEqual(sum(e.get('event') == 'request' and e.get('method') == 'tools/call' for e in audit), 6 if old_steps else 5)
                finally:
                    gateway.shutdown(); gateway.server_close(); thread.join(timeout=3)
