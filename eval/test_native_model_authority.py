"""Synthetic loopback wire checks; never uses a real model or parent credentials."""
import http.server
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest

ROOT = Path(__file__).resolve().parents[1]
BIN = Path(os.environ.get('HRNS_MODEL_AUTHORITY_BIN', ROOT / 'target/debug/hrns'))


class NativeModelAuthorityTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='hrns-model-authority-', dir='/tmp')
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.root = self.home / 'workspace'
        self.root.mkdir()
        self.seen = []
        seen = self.seen

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                seen.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
                body = json.dumps({'choices': [{'message': {'role': 'assistant', 'content': 'Wire accepted.'}}],
                                   'usage': {'total_tokens': 2}}).encode()
                self.send_response(200)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.server = http.server.HTTPServer(('127.0.0.1', 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.close_server)

    def close_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.assertFalse(self.thread.is_alive())

    def run_worker(self, options, hook=''):
        config = self.home / 'config.json'
        config.write_text(json.dumps({'model_options': options, 'max_output_tokens': 64,
            'elastic': {'max_output_tokens': 128, 'models': ['granted-model']}}))
        plugin = self.home / 'plugin.lua'
        plugin.write_text("hrns.on('before_request',function(r) " + hook + ' end)')
        return subprocess.run([str(BIN), '--preset', 'minimum', '--root', str(self.root),
            '--config', str(config), '--plugin', str(plugin), '--model', 'synthetic-model',
            '--base-url', f'http://127.0.0.1:{self.server.server_port}/v1', '-p', 'Return once.'],
            env={'PATH': '', 'HOME': str(self.home), 'TMPDIR': str(self.home)},
            capture_output=True, timeout=10)

    def test_config_cannot_replace_validated_tool_choice_or_add_legacy_tools(self):
        for key in ['tool_choice', 'functions', 'function_call', 'max_output_tokens', 'n', 'best_of']:
            with self.subTest(key=key):
                result = self.run_worker({key: None})
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(f'model_options cannot override {key}'.encode(), result.stderr)
                self.assertEqual(self.seen, [])

    def test_raw_request_cannot_bypass_route_output_effort_or_multiplicity(self):
        for key in ['model', 'stream', 'max_tokens', 'max_completion_tokens', 'max_output_tokens',
                    'n', 'best_of', 'functions', 'function_call', 'reasoning_effort', 'reasoning']:
            with self.subTest(key=key):
                result = self.run_worker({}, f"r['{key}']=999")
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(f'model request cannot override {key}'.encode(), result.stderr)
                self.assertEqual(self.seen, [])

    def test_granted_options_and_ordinary_provider_options_reach_exact_wire(self):
        result = self.run_worker({'temperature': 0},
            "r.options={model='granted-model',max_output_tokens=96}")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(b'Wire accepted.', result.stdout)
        self.assertEqual(len(self.seen), 1)
        wire = self.seen[0]
        self.assertEqual((wire['model'], wire['max_tokens'], wire['stream'], wire['temperature']),
                         ('granted-model', 96, False, 0))
        self.assertNotIn('options', wire)


if __name__ == '__main__':
    unittest.main()
