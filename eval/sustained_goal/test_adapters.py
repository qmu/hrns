"""Installed CLI smoke against local synthetic provider. No credentials/inference."""
import json
import os
from pathlib import Path
import shutil
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from adapters import Adapter


def responses(text, model, reasoning=None):
    item = dict(id='msg_fixture', type='message', role='assistant', status='completed',
                content=[dict(type='output_text', text=text, annotations=[])])
    response = dict(id='resp_fixture', object='response', created_at=int(time.time()), model=model,
                    status='completed', output=[item], usage=dict(input_tokens=20, output_tokens=5, total_tokens=25))
    index = 1 if reasoning else 0
    if reasoning:
        response['output'] = [reasoning,item]
    rows = [dict(type='response.created', response=dict(response, status='in_progress', output=[])),
            dict(type='response.output_item.added', output_index=index, item=dict(item, status='in_progress', content=[])),
            dict(type='response.content_part.added', item_id=item['id'], output_index=index, content_index=0,
                 part=dict(type='output_text', text='', annotations=[])),
            dict(type='response.output_text.delta', item_id=item['id'], output_index=index, content_index=0, delta=text),
            dict(type='response.output_text.done', item_id=item['id'], output_index=index, content_index=0, text=text),
            dict(type='response.content_part.done', item_id=item['id'], output_index=index, content_index=0, part=item['content'][0]),
            dict(type='response.output_item.done', output_index=index, item=item),
            dict(type='response.completed', response=response)]
    if reasoning:
        rows[1:1] = [dict(type='response.output_item.added',output_index=0,item=reasoning),
                     dict(type='response.output_item.done',output_index=0,item=reasoning)]
    return b''.join(('event: '+row['type']+'\ndata: '+json.dumps(row)+'\n\n').encode() for row in rows)


class Provider(ThreadingHTTPServer):
    daemon_threads = True
    def __init__(self):
        self.requests = []
        super().__init__(('127.0.0.1', 0), Handler)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        text = 'SYNTHETIC_ASSISTANT_MEMORY_'+str(len(self.server.requests)+1)
        self.server.requests.append(dict(path=self.path, body=body, response_text=text))
        model = body.get('model', 'gpt-6-luna')
        if self.path.endswith('/responses'):
            reasoning = (dict(type='reasoning',id='rs_fixture',summary=[dict(type='summary_text',text='Synthetic history marker.')],
                              encrypted_content='OPAQUE_RESPONSE_HISTORY') if getattr(self.server,'include_reasoning',False) else None)
            data, content_type = responses(text, model, reasoning), 'text/event-stream'
        else:
            base = dict(id='chatcmpl_fixture', object='chat.completion', created=int(time.time()), model=model)
            usage = dict(prompt_tokens=20, completion_tokens=5, total_tokens=25)
            if body.get('stream'):
                rows = [dict(base, object='chat.completion.chunk', choices=[dict(index=0, delta=dict(role='assistant', content=text), finish_reason=None)]),
                        dict(base, object='chat.completion.chunk', choices=[dict(index=0, delta={}, finish_reason='stop')], usage=usage)]
                data = b''.join(('data: '+json.dumps(row)+'\n\n').encode() for row in rows)+b'data: [DONE]\n\n'
                content_type = 'text/event-stream'
            else:
                data = json.dumps(dict(base, choices=[dict(index=0, message=dict(role='assistant', content=text), finish_reason='stop')], usage=usage)).encode()
                content_type = 'application/json'
        self.send_response(200); self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(data))); self.end_headers(); self.wfile.write(data)


class AdapterContract(unittest.TestCase):
    def test_external_endpoint_and_private_state_inside_workspace_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for endpoint, private in [('https://example.org/v1', root/'private'),
                                      ('http://127.0.0.1:1/v1', root/'ws'/'private')]:
                with self.assertRaises(ValueError):
                    Adapter('pi', '/unused', root/'ws', private, endpoint, 'fixture')

    def test_interrupted_attempt_is_not_overwritten_or_silently_retried(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); workspace = root/'ws'; workspace.mkdir()
            adapter = Adapter('hrns', '/nonexistent/hrns', workspace, root/'private', 'http://127.0.0.1:1/v1', 'fixture')
            with self.assertRaises(OSError):
                adapter.invoke('one attempt')
            resumed = Adapter('hrns', '/nonexistent/hrns', workspace, root/'private', 'http://127.0.0.1:1/v1', 'fixture')
            with self.assertRaisesRegex(RuntimeError, 'unresolved'):
                resumed.invoke('must not retry')
            self.assertFalse((root/'private/turn-1').exists())
            self.assertEqual(json.loads((root/'private/turn-0/input.json').read_text())['prompt'], 'one attempt')

    def test_no_synthetic_continue_prompt_for_unsupported_clients(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for arm in ['pi', 'opencode']:
                adapter = Adapter(arm, '/unused', root/'ws', root/arm, 'http://127.0.0.1:1/v1', 'fixture')
                with self.assertRaises(NotImplementedError):
                    adapter.command(None)


@unittest.skipUnless(os.environ.get('HRNS_SUSTAINED_NATIVE') == '1', 'explicit installed-CLI synthetic smoke only')
class NativeContinuity(unittest.TestCase):
    def test_new_process_retains_user_and_assistant_history_without_prompt_replay(self):
        reports = {}
        for arm in ['hrns', 'pi', 'opencode']:
            with self.subTest(arm=arm), tempfile.TemporaryDirectory(prefix='hrns-sustained-native-') as directory:
                root = Path(directory); workspace = root/'workspace'; workspace.mkdir()
                binary = (str(Path(__file__).resolve().parents[2]/'target/release/hrns') if arm == 'hrns' else shutil.which(arm))
                self.assertTrue(binary, arm+' not installed')
                provider = Provider()
                thread = threading.Thread(target=provider.serve_forever, daemon=True); thread.start()
                try:
                    endpoint = 'http://127.0.0.1:'+str(provider.server_port)+'/v1'
                    first = Adapter(arm, binary, workspace, root/'private', endpoint, 'gpt-6-luna')
                    result1 = first.invoke('INITIAL_USER_MEMORY_ALPHA', timeout=45)
                    self.assertEqual(result1['exit_code'], 0, (arm, result1, (root/'private/turn-0/stderr').read_text()))
                    self.assertEqual(result1['status'], 'exited', (arm, result1))
                    second = Adapter(arm, binary, workspace, root/'private', endpoint, 'gpt-6-luna')
                    result2 = second.invoke('NEW_USER_REQUIREMENT_BETA', timeout=45)
                    self.assertEqual(result2['exit_code'], 0, (arm, result2, (root/'private/turn-1/stderr').read_text()))
                    self.assertEqual(result2['status'], 'exited', (arm, result2))
                    main_requests = [row for row in provider.requests if row['body'].get('tools')]
                    self.assertEqual(len(main_requests), 2, [(row['path'], bool(row['body'].get('tools'))) for row in provider.requests])
                    prior = json.dumps(main_requests[0]['body'])
                    latest = json.dumps(main_requests[1]['body'])
                    self.assertNotIn('NEW_USER_REQUIREMENT_BETA', prior)
                    for marker in ['INITIAL_USER_MEMORY_ALPHA', main_requests[0]['response_text'], 'NEW_USER_REQUIREMENT_BETA']:
                        self.assertIn(marker, latest, arm)
                    self.assertEqual(json.loads((root/'private/turn-1/input.json').read_text())['prompt'], 'NEW_USER_REQUIREMENT_BETA')
                    continuation = None
                    if arm == 'hrns':
                        continuation = second.invoke(None, timeout=45)
                        self.assertEqual(continuation['exit_code'], 0, continuation)
                        self.assertEqual(len(provider.requests), 3)
                        messages = provider.requests[-1]['body']['messages']
                        users = [row.get('content') for row in messages if row.get('role') == 'user']
                        self.assertEqual(users.count('INITIAL_USER_MEMORY_ALPHA'), 1)
                        self.assertEqual(users.count('NEW_USER_REQUIREMENT_BETA'), 1)
                        self.assertEqual(len(users), 3)  # native hrns adds its own continuation message
                        self.assertIsNone(json.loads((root/'private/turn-2/input.json').read_text())['prompt'])
                    reports[arm] = dict(first=result1, second=result2, no_input_continuation=continuation, requests=provider.requests)
                finally:
                    provider.shutdown(); provider.server_close(); thread.join(timeout=3)
        output = os.environ.get('HRNS_SUSTAINED_REPORT')
        if output:
            with Path(output).open('x') as stream:
                json.dump(reports, stream, indent=2)


if __name__ == '__main__':
    unittest.main()
