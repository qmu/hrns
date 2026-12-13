"""Offline computer-use workflow through the real control broker and DevTools pipe."""
import base64
import contextlib
import http.server
import json
import os
from pathlib import Path
import signal
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import unittest

import test_native_browser
from test_native_web import call

ROOT = Path(__file__).resolve().parents[1]
BIN = Path(os.environ.get('HRNS_SECRET_BIN', ROOT / 'target/debug/hrns'))
IMAGE = 'sha256:' + 'a' * 64
PNG = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII='


@contextlib.contextmanager
def model(base, scenario):
    requests = []
    released = threading.Event()
    class Endpoint(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            requests.append((self.path, self.headers['Authorization'], body))
            if scenario in ('timeout', 'cancel') and len(requests) == 2:
                # Hold the second model turn open until the worker stops waiting.
                if released.wait(45):
                    return
            if scenario == 'refused':
                self.send_response(403)
                encoded = json.dumps({'error': {'code': 'subscription_sharing_unsupported_capability'}}).encode()
                media = 'application/json'
            else:
                item = {'type': 'computer_call', 'call_id': 'call_1', 'actions': [
                    {'type': 'click', 'x': 10, 'y': 10}]}
                if scenario == 'review':
                    item['pending_safety_checks'] = [{'id': 'check', 'code': 'sensitive_domain'}]
                if scenario == 'invalid':
                    item['actions'].append({'type': 'type', 'text': '{{secret}}'})
                if scenario in ('resources', 'error_back', 'post'):
                    item['actions'].append({'type': 'wait', 'ms': 500})
                if scenario == 'error_back' and len(requests) == 2:
                    item['actions'] = [{'type': 'keypress', 'keys': ['Alt', 'ArrowLeft']},
                                       {'type': 'wait', 'ms': 500}]
                if len(requests) == (3 if scenario == 'error_back' else 2):
                    item = {'type': 'message', 'content': [{'type': 'output_text', 'text': 'Fixture answer'}]}
                response = dict(id='resp_1', status='completed', output=[item],
                                usage=dict(input_tokens=20, output_tokens=3, total_tokens=23))
                encoded = ('data: ' + json.dumps(dict(type='response.completed', response=response)) + '\n\n').encode()
                self.send_response(200)
                media = 'text/event-stream'
            self.send_header('Content-Type', media)
            self.send_header('Content-Length', str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

    with http.server.ThreadingHTTPServer(('127.0.0.1', 0), Endpoint) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        auth = base / 'auth'
        auth.mkdir(mode=0o700)
        transport = base / 'transport'
        proc = subprocess.Popen([BIN, 'control', 'serve', '--run-dir', transport, '--auth-dir', auth,
                                 '--model', 'gpt-fixture', '--computer-model', 'gpt-fixture',
                                 '--computer-max-requests', '3' if scenario == 'error_back' else '2', '--max-tokens','10000000'],
                                env=dict(os.environ, HOME=str(base),
                                         HRNS_EVAL_COMPUTER_LOOPBACK_PORT=str(server.server_port)))
        try:
            socket = transport / 'inference.sock'
            until = time.monotonic() + 5
            while not socket.exists():
                if proc.poll() is not None or time.monotonic() > until:
                    raise RuntimeError('fixture control broker failed to start')
                time.sleep(0.02)
            yield socket, requests
        finally:
            released.set()
            if proc.poll() is None:
                proc.terminate()
            proc.wait(timeout=10)
            server.shutdown()
            thread.join()


def start(base, work, config, socket, url, max_steps, login_steps=None):
    config.update(broker_socket=str(socket), computer_model='gpt-fixture')
    path = base / 'config.json'
    path.write_text(json.dumps(config))
    fixture = base / 'fixture.json'
    args = dict(action='portal', start_url=url, goal='Inspect the page', max_steps=max_steps)
    if login_steps is not None:
        args['login_steps'] = login_steps
    fixture.write_text(json.dumps([call('operate_browser', args),
                              dict(role='assistant', content='Finished fixture')]))
    return subprocess.Popen([BIN, '--preset', 'full', '--access', 'full', '--extensions', '+computer_use',
                             '--root', work, '--config', path, '--fixture', fixture, '-p', 'Inspect the page'],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=dict(os.environ, HOME=str(base)))


def receipt(work):
    history = (work / '.hrns/main.jsonl').read_text()
    rows = [json.loads(line) for line in history.splitlines()]
    row = next(row for row in rows if row.get('name') == 'operate_browser' and row.get('type') == 'tool_end')
    assert not row['is_error'], row
    return json.loads(row['result']), history


def docker():
    base = Path(sys.argv[0]).parent
    args = sys.argv[1:]
    if args[:1] == ['--host']:
        args = args[2:]
    cmd = args[0]
    if cmd == 'context':
        print('unix:///tmp/computer-use-fixture.sock')
    elif cmd == 'info':
        print('fixture')
    elif cmd == 'image':
        print(args[-1])
    elif cmd == 'create':
        assert args[args.index('timeout')+3] == '30', args
        owner = args[args.index('--label')+1].split('=')[1]
        (base/'owner').write_text(owner)
        print('b'*64)
    elif cmd == 'container':
        print('b'*64, (base/'owner').read_text())
    elif cmd == 'start':
        url = ''
        while True:
            frame = bytearray()
            while True:
                byte = sys.stdin.buffer.read(1)
                if not byte:
                    return
                if byte == b'\0':
                    break
                frame.extend(byte)
            req = json.loads(frame)
            params = req['params']
            method = req['method']
            with (base/'commands').open('a') as f:
                print(method, file=f)
            result = {}
            if method == 'Target.createTarget':
                result = dict(targetId='page')
            elif method == 'Target.attachToTarget':
                result = dict(sessionId='session')
            elif method == 'Page.getFrameTree':
                result = dict(frameTree=dict(frame=dict(id='main', url=url)))
            elif method == 'Page.navigate':
                url = params['url']
            elif method == 'Runtime.evaluate':
                result = dict(result=dict(value=url if params['expression']=='location.href' else True))
            elif method == 'Page.captureScreenshot':
                result = dict(data=PNG)
            sys.stdout.buffer.write(json.dumps(dict(id=req['id'],result=result)).encode()+b'\0')
            sys.stdout.buffer.flush()
    elif cmd == 'rm':
        (base/'removed').write_text(args[-1])
    else:
        raise ValueError(args)


class ScriptedBrowser(unittest.TestCase):
    def scenario(self, scenario, status):
        with tempfile.TemporaryDirectory(dir='/tmp') as directory:
            base = Path(directory)
            work = base/'work'
            work.mkdir()
            program = base/'docker'
            program.write_text('#!'+sys.executable+'\n'+
                               'import sys\nsys.path.insert(0,'+repr(str(Path(__file__).parent))+')\n'+
                               'from test_native_computer_use import docker\ndocker()\n')
            program.chmod(0o700)
            origin = 'https://fixture.invalid'
            policy = base/'policy'
            policy.write_text(json.dumps(dict(version=1, secrets={}, actions=dict(portal=dict(origins=[origin],secrets=[])))))
            policy.chmod(0o600)
            config = dict(secret_broker=str(policy),docker=dict(program=str(program),images=[IMAGE],
                          browser=dict(image=IMAGE,program='/fixture/chrome')))
            config.update(computer_timeout_secs=30, command_timeout_secs=3)
            with model(base, scenario) as (socket, requests):
                proc = start(base,work,config,socket,origin+'/' if scenario!='denied' else 'https://other.invalid/',
                             1 if scenario=='limit' else 4)
                try:
                    if scenario=='cancel':
                        until=time.monotonic()+10
                        while len(requests) < 2:
                            self.assertLess(time.monotonic(),until)
                            time.sleep(.02)
                        proc.send_signal(signal.SIGINT)
                    out,err=proc.communicate(timeout=40 if scenario=='timeout' else 10)
                    self.assertEqual((base/'removed').read_text(), 'b'*64)
                    if scenario=='cancel':
                        self.assertEqual(len(requests),2)
                        self.assertNotIn(b'Fixture answer',out)
                        return
                    self.assertEqual(proc.returncode,0,(out,err))
                    result,history=receipt(work)
                    self.assertEqual(result['status'],status,result)
                    self.assertFalse(result['verified'])
                    self.assertNotIn(PNG,history)
                    commands=(base/'commands').read_text()
                    if status in ('failed','needs_review','refused','origin_denied'):
                        self.assertNotIn('Input.dispatchMouseEvent',commands)
                    if requests:
                        self.assertEqual(requests[0][:2],('/v1/responses','Bearer synthetic-fixture-key'))
                        self.assertEqual(requests[0][2]['tools'],[{'type':'computer'}])
                        self.assertTrue(requests[0][2]['store'])
                    if status=='answered':
                        self.assertEqual(len(requests),2)
                        self.assertEqual(requests[1][2]['previous_response_id'],'resp_1')
                        self.assertEqual(requests[1][2]['input'][0]['call_id'],'call_1')
                        self.assertEqual(result['answer'],'Fixture answer')
                        self.assertEqual(result['usage']['output_tokens'],6)
                        self.assertEqual((work/result['last_screenshot_path']).read_bytes(),base64.b64decode(PNG))
                        self.assertEqual(len((work/result['log_path']).read_text().splitlines()),2)
                        log = work/result['log_path']
                        self.assertEqual(log.with_name('step-1.png').read_bytes(), base64.b64decode(PNG))
                        self.assertTrue(json.loads(log.read_text().splitlines()[0])['screenshot_saved'])
                    if status=='timeout':
                        self.assertEqual(len(requests),2)
                        self.assertEqual(result['steps'],1)
                        self.assertIn('30-second time limit',result['reason'])
                        self.assertTrue(result['cleanup_confirmed'])
                    if status=='refused':
                        self.assertEqual(result['code'],'subscription_sharing_unsupported_capability')
                finally:
                    if proc.poll() is None:
                        proc.kill()
                        proc.wait()

    def test_workflow(self):
        for scenario,status in [('answer','answered'),('limit','step_limit'),('review','needs_review'),
                                ('invalid','failed'),('denied','origin_denied'),('refused','refused'),
                                ('timeout','timeout'),('cancel','cancelled')]:
            with self.subTest(scenario=scenario):
                self.scenario(scenario,status)


class RealChromiumNetworkFailures(test_native_browser.BrowserFixture):
    def blocked_portal(self):
        denied = self.start_portal(ssl.CERT_OPTIONAL)
        self.server.blocked_origin = f'https://127.0.0.1:{denied.server_port}'
        return denied

    def operate(self, path, scenario, login_steps=None):
        config = json.loads(self.config.read_text())
        with model(self.base, scenario) as (broker_socket, requests):
            process = start(self.base, self.root, config, broker_socket, self.origin + path, 4, login_steps)
            try:
                out, error = process.communicate(timeout=80)
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()
            self.assertEqual(process.returncode, 0, (out, error))
            result, _ = receipt(self.root)
        steps = [json.loads(line) for line in (self.root / result['log_path']).read_text().splitlines()]
        self.assert_clean()
        return result, steps, requests

    def test_blocked_and_failed_subresources_do_not_stop_computer_use(self):
        denied = self.blocked_portal()
        result, steps, requests = self.operate('/computer-resources', 'resources')
        self.assertEqual(result['status'], 'answered', result)
        self.assertEqual(result['blocked_origins'], [self.server.blocked_origin])
        self.assertEqual((result['blocked_requests'], result['failed_requests']), (1, 1))
        self.assertEqual([(step['blocked_requests'], step['failed_requests']) for step in steps],
                         [(1, 1), (0, 0)])
        self.assertEqual(denied.seen, [])
        self.assertIn(('GET', '/broken'), [row[:2] for row in self.server.seen])
        self.assertIn(('GET', '/clicked'), [row[:2] for row in self.server.seen])
        self.assertEqual(len(requests), 2)
        for _, _, body in requests:
            self.assertNotIn(self.server.blocked_origin, json.dumps(body))

    def test_login_steps_tolerate_blocked_subresources(self):
        # A real login page (2026-11-25, the-internet.herokuapp.com) loads subresources from
        # other origins; the login steps ended the run with origin_denied before the first model turn.
        denied = self.blocked_portal()
        result, steps, _ = self.operate('/computer-resources', 'resources',
            login_steps=[dict(op='navigate', url=self.origin + '/computer-resources')])
        self.assertEqual(result['status'], 'answered', result)
        self.assertEqual(result['blocked_origins'], [self.server.blocked_origin])
        self.assertEqual((result['blocked_requests'], result['failed_requests']), (2, 2))
        self.assertEqual(denied.seen, [])

    def test_model_operated_page_loads_a_document_over_one_mebibyte(self):
        # 2026-11-25: navigating to a Wikipedia article ended the run with
        # "HTTPS response exceeds 1 MiB". While a model operates the page the bound is 4 MiB.
        result, steps, _ = self.operate('/computer-large', 'resources')
        self.assertEqual(result['status'], 'answered', result)
        self.assertIn(('GET', '/large'), [row[:2] for row in self.server.seen])
        self.assertEqual(result['failed_requests'], 0)
        self.assertTrue(result['final_url'].endswith('/large'), result)

    def test_blocked_main_document_allows_back_from_error_page(self):
        denied = self.blocked_portal()
        result, steps, requests = self.operate('/computer-outside', 'error_back')
        self.assertEqual(result['status'], 'answered', result)
        self.assertEqual(result['final_url'], self.origin + '/computer-outside')
        self.assertEqual(result['blocked_origins'], [self.server.blocked_origin])
        self.assertEqual((result['blocked_requests'], result['failed_requests']), (1, 0))
        self.assertEqual([step['blocked_requests'] for step in steps], [1, 0, 0])
        self.assertEqual(len(requests), 3)
        self.assertEqual(denied.seen, [])

    def test_allowed_post_transport_failure_stops_without_replay(self):
        result, steps, requests = self.operate('/computer-post', 'post')
        self.assertEqual(result['status'], 'failed', result)
        self.assertEqual(result['reason'], 'HTTPS transport failed; outcome unknown; not retried')
        self.assertEqual((result['blocked_requests'], result['failed_requests']), (0, 0))
        self.assertEqual(len(requests), 1)
        self.assertEqual(len(steps), 1)
        self.assertEqual(sum(row[:2] == ('POST', '/broken') for row in self.server.seen), 1)
        record = json.loads((self.root / '.hrns/native-actions.record').read_text())
        self.assertEqual(record['current']['method'], 'POST')
        self.assertEqual(record['current']['outcome'], 'unknown')
        self.assertFalse(record['current']['automatic_replay'])

    def test_browser_run_still_fails_with_original_denial(self):
        denied = self.blocked_portal()
        result = self.returned(self.start([dict(op='navigate', url=self.server.blocked_origin + '/private/document')]))
        self.assertEqual(result['exit_code'], 2, result)
        self.assertEqual(result['failure_kind'], 'origin_denied')
        self.assertEqual(result['error'], 'origin not allowed for action')
        self.assertEqual(denied.seen, [])
        self.assert_clean()


if __name__=='__main__':
    unittest.main()
