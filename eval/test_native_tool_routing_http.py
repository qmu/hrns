"""Constant selected routing interface on real HTTP and fresh Full TUI resume.

Covers a selected fixture and complete-registry reachability of the optional profile.
"""
import hashlib
import http.server
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest

from test_native_terminal import ROOT, Terminal


class ToolRoutingHttpTests(unittest.TestCase):
    def test_constant_schemas_and_protocol_pairing_survive_fresh_resume(self):
        self.exercise(False)

    def test_complete_profile_retains_registered_targets_without_catalog_churn(self):
        self.exercise(True)

    def exercise(self, profile):
        target = 'source_receipt' if profile else 'read'
        expected = hashlib.sha256(b'HTTP_ROUTE_SOURCE').hexdigest() if profile else 'HTTP_ROUTE_SOURCE'
        received = []
        transcripts = []
        def call(identity, name, arguments):
            return {'role': 'assistant', 'tool_calls': [{'id': identity, 'type': 'function',
                'function': {'name': name, 'arguments': json.dumps(arguments)}}]}
        replies = [
            call('schema', 'tool_lookup', {'name': target}),
            call('first-read', 'tool_call', {'name': target, 'arguments': {'path': 'note.txt'}}),
            call('first-end', 'plan', {'finish': 'ROUTE_FIRST_DONE', 'finish_status': 'completed'}),
            call('second-read', 'tool_call', {'name': target, 'arguments': {'path': 'note.txt'}}),
            call('second-end', 'plan', {'finish': 'ROUTE_RESUME_DONE', 'finish_status': 'completed'}),
        ]
        offset = 1 if profile else 0
        if profile:
            replies.insert(0, call('discover', 'tool_discover', {'query':'complete SHA-256'}))
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                received.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
                index = len(received) - 1
                if index >= len(replies):
                    self.send_error(500, 'script exhausted')
                    return
                payload = json.dumps({'choices': [{'message': replies[index], 'finish_reason': 'tool_calls'}],
                                      'usage': {'prompt_tokens': 1, 'completion_tokens': 1, 'total_tokens': 2}}).encode()
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
            def log_message(self, *args):
                pass
        server = http.server.HTTPServer(('127.0.0.1', 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with tempfile.TemporaryDirectory(prefix='hrns-route-http-', dir='/tmp') as tmp:
                root = Path(tmp) / 'workspace'
                root.mkdir()
                (root / 'note.txt').write_text('HTTP_ROUTE_SOURCE')
                plugin = root / 'route.lua'
                plugin.write_text("""hrns.register_tool_router{targets={'read','write','exec'}}
hrns.on('before_request',function(request,state)
  assert((state.depth or 0)==0,'fixture is parent only')
  local kept=hrns.array({})
  for _,schema in ipairs(request.tools) do
    local name=schema['function'].name
    if name=='tool_call' or name=='tool_lookup' or name=='plan' then kept[#kept+1]=schema end
  end
  request.tools=kept
end)
""")
                if profile:
                    plugin.write_text((ROOT / 'recipes/coding_stable_tools.lua').read_text() + "\nhrns.on('before_request',function() host.save('profile-registry',hrns.schemas()) end)\n")
                config = Path(tmp) / 'local.json'
                config.write_text(json.dumps({'model': 'local-test', 'base_url': f'http://127.0.0.1:{server.server_port}/v1'}))
                extra = ('--config', str(config), '--plugin', str(plugin))
                for resume, answer in [(False, 'ROUTE_FIRST_DONE'), (True, 'ROUTE_RESUME_DONE')]:
                    terminal = Terminal(root, None, extra + (('--continue',) if resume else ()))
                    try:
                        terminal.wait('| C:')
                        terminal.send('Read note.txt and finish.\r')
                        terminal.wait(answer, seconds=20)
                        terminal.send('/quit\r')
                        self.assertEqual(terminal.finish(), 0)
                        self.assertTrue(json.loads(terminal.restored.read_text()))
                        transcripts.append(terminal.data.decode(errors='replace'))
                    finally:
                        terminal.close()
                self.assertEqual(len(received), 5 + offset)
                catalogs = [body['tools'] for body in received]
                self.assertTrue(all(catalog == catalogs[0] for catalog in catalogs))
                offered = {tool['function']['name'] for tool in catalogs[0]}
                if profile:
                    registry_rows = json.loads((root/'.hrns/profile-registry.json').read_text())
                    registry = {t['function']['name'] for t in registry_rows}
                    latent = next(t for t in catalogs[0] if t['function']['name']=='tool_call')['function']['parameters']['properties']['name']['enum']
                    self.assertEqual(offered | set(latent), registry)
                    self.assertIn('subagents', offered)
                    self.assertIn('build_harness', latent)
                    self.assertIn('read', offered)
                    self.assertNotIn('source_receipt', offered)
                else:
                    self.assertEqual(offered, {'tool_lookup', 'tool_call', 'plan'})
                if profile:
                    discovered = next(m for m in received[1]['messages'] if m.get('tool_call_id') == 'discover')
                    self.assertIn('source_receipt', json.loads(discovered['content'])['available'])
                    self.assertEqual(json.loads(discovered['content'])['interface'], 'stable')
                    self.assertNotIn('matching schemas appear in the next response', json.dumps(received[0]['messages']))
                lookup = next(m for m in received[1+offset]['messages'] if m.get('tool_call_id') == 'schema')
                self.assertEqual(json.loads(lookup['content'])['name'], target)
                for identity, next_request in [('first-read', received[2+offset]), ('second-read', received[4+offset])]:
                    model_call = next(c for m in next_request['messages'] for c in m.get('tool_calls', []) if c['id'] == identity)
                    self.assertEqual(model_call['function']['name'], 'tool_call')
                    result = next(m for m in next_request['messages'] if m.get('tool_call_id') == identity)
                    self.assertIn(expected, result['content'])
                events = [json.loads(line) for line in (root / '.hrns/main.jsonl').read_text().splitlines()]
                ends = [e for e in events if e.get('type') == 'tool_end']
                self.assertEqual([e['name'] for e in ends], (['tool_discover'] if profile else []) + ['tool_lookup', target, 'plan', target, 'plan'])
                self.assertFalse(any(e.get('is_error') for e in ends))
                self.assertTrue(all(e['invoked_as'] == 'tool_call' for e in ends if e['name'] == target))
                self.assertEqual((root / 'note.txt').read_text(), 'HTTP_ROUTE_SOURCE')
                evidence = os.environ.get('HRNS_ROUTING_HTTP_EVIDENCE')
                if evidence:
                    output = Path(evidence) / ('complete-profile' if profile else 'selected-fixture')
                    output.mkdir(parents=True)
                    (output / 'requests.json').write_text(json.dumps(received, indent=2) + '\n')
                    (output / 'events.json').write_text(json.dumps(events, indent=2) + '\n')
                    (output / 'transcripts.json').write_text(json.dumps(transcripts) + '\n')
                    (output / 'plugin.lua').write_text(plugin.read_text())
                    if profile:
                        (output / 'registry.json').write_text(json.dumps(registry_rows, indent=2) + '\n')
                    canonical = json.dumps(catalogs[0], sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()
                    (output / 'summary.json').write_text(json.dumps({'requests': len(received), 'identical_catalogs': True,
                        'catalog_sha256_python_canonical': hashlib.sha256(canonical).hexdigest(),
                        'catalog_bytes_python_canonical': len(canonical), 'external_model_calls': 0,
                        'scope': 'complete registry reachability profile' if profile else 'selected three-target fixture'}, indent=2) + '\n')
        finally:
            server.shutdown()
            server.server_close()
            thread.join(3)
            self.assertFalse(thread.is_alive())


if __name__ == '__main__':
    unittest.main()
