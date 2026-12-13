"""Synthetic HTTP and daemon controls for conservative native usage receipts."""
import http.server
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest
import test_native_daemon as daemon

ROOT = Path(__file__).resolve().parents[1]
BIN = Path(os.environ.get('HRNS_COMPLETION_USAGE_BIN', ROOT / 'target/debug/hrns'))


class NativeCompletionUsageTests(unittest.TestCase):
    def wire(self, usage, expected, estimated, input_tokens):
        with tempfile.TemporaryDirectory(prefix='hrns-completion-usage-', dir='/tmp') as tmp:
            base = Path(tmp); root = base / 'workspace'; root.mkdir()
            seen = []
            class Handler(http.server.BaseHTTPRequestHandler):
                def log_message(self, *args):
                    pass
                def do_POST(self):
                    seen.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
                    body = json.dumps(dict(choices=[dict(message=dict(role='assistant', content='Usage returned.'))], usage=usage)).encode()
                    self.send_response(200); self.send_header('Content-Length', str(len(body)))
                    self.end_headers(); self.wfile.write(body)
            server = http.server.HTTPServer(('127.0.0.1', 0), Handler)
            thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
            config = base / 'config.json'
            config.write_text(json.dumps(dict(max_requests=5, max_total_tokens=expected)))
            plugin = base / 'plugin.lua'
            plugin.write_text('''
local request={messages={{role='user',content='Return once.'}}}
local first=host.complete(request)
assert(first.tokens==EXPECTED and first.estimated_usage==ESTIMATED)
local ok,e=pcall(host.complete,request)
assert(not ok and tostring(e):find('model token budget exhausted',1,true))
local b=host.budget_status();assert(b.token_threshold_remaining==0 and b.requests_remaining==4)
host.write('receipt.json',hrns.encode(b))
'''.replace('EXPECTED', str(expected)).replace('ESTIMATED', str(estimated).lower()))
            try:
                result = subprocess.run([str(BIN), '--root', str(root), '--preset', 'minimum',
                    '--model', 'synthetic-usage', '--base-url', f'http://127.0.0.1:{server.server_port}/v1',
                    '--config', str(config), '--plugin', str(plugin), '--list-tools'],
                    capture_output=True, timeout=12, env={'PATH': '', 'HOME': str(base), 'TMPDIR': str(base)})
            finally:
                server.shutdown(); server.server_close(); thread.join(timeout=2)
            self.assertFalse(thread.is_alive())
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(len(seen), 1)
            receipt = json.loads((root / 'receipt.json').read_text())
            self.assertEqual(receipt['estimated_total_tokens'], estimated)
            self.assertEqual(receipt['last_measured_input_tokens'], input_tokens)

    def test_contradictory_chat_receipt_blocks_second_wire_request(self):
        self.wire(dict(total_tokens=2, prompt_tokens=2500, completion_tokens=1500), 4000, True, None)

    def test_consistent_chat_components_support_measured_input_reserve(self):
        self.wire(dict(prompt_tokens=19, completion_tokens=2), 21, False, 19)


class NativeCompletionQueueTests(unittest.TestCase):
    setUp = daemon.NativeDaemonTests.setUp
    stop_all = daemon.NativeDaemonTests.stop_all
    enqueue = daemon.NativeDaemonTests.enqueue
    state = daemon.NativeDaemonTests.state
    launch = daemon.NativeDaemonTests.launch

    def assert_uncertain_reservation(self, incoming, used):
        config = self.base / 'token-config.json'
        config.write_text(json.dumps(dict(max_total_tokens=4000, daemon_max_tokens=4000)))
        self.fixture.write_text(json.dumps([dict(choices=[dict(message=dict(role='assistant', content='Returned.'))],
            usage=dict(total_tokens=2, input_tokens=incoming, output_tokens=1500))]))
        self.enqueue('first').check_returncode(); self.enqueue('second').check_returncode()
        process = self.launch(['--config', str(config), '--daemon-wakes', '1'])
        _, error = process.communicate(timeout=20)
        self.assertEqual(process.returncode, 0, error)
        state = self.state()
        self.assertEqual([job['status'] for job in state['jobs']], ['returned', 'queued'])
        self.assertEqual(state['jobs'][0]['usage']['tokens'], used)
        self.assertTrue(state['jobs'][0]['usage']['estimated'])
        self.assertEqual(state['token_budget']['refunded'], 0)
        self.assertEqual(state['token_budget']['reserved'], used)
        self.assertEqual(state['token_budget']['overshoot'], used - 4000)
        self.assertEqual(state['token_budget']['settled_tokens'], 0)
        settlement = state['jobs'][0]['token_settlement']
        self.assertIsNone(settlement['measured_tokens'])
        self.assertEqual(settlement['accounted_tokens'], used)
        process = self.launch(['--config', str(config), '--daemon-wakes', '1'])
        _, error = process.communicate(timeout=20)
        self.assertEqual(process.returncode, 0, error)
        self.assertEqual(self.state()['jobs'][1]['status'], 'queued')
        self.assertEqual(self.state()['token_budget']['reserved'], used)


    def test_contradictory_receipt_cannot_refund_queue_token_reservation(self):
        self.assert_uncertain_reservation(2500, 4000)

    def test_uncertain_receipt_overshoot_survives_queue_restart(self):
        self.assert_uncertain_reservation(3500, 5000)


if __name__ == '__main__':
    unittest.main()
