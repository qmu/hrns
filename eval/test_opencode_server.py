import io
import itertools
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
import urllib.error

from opencode_server import connected, private_server


class ServerTests(unittest.TestCase):
    def test_readiness_requires_named_connected_server(self):
        self.assertFalse(connected({"data": []}, "hrns_eval"))
        self.assertFalse(connected({"data": [{"name": "other", "status": {"status": "connected"}}]}, "hrns_eval"))
        self.assertFalse(connected({"data": [{"name": "hrns_eval", "status": {"status": "pending"}}]}, "hrns_eval"))

    def exercise(self, authentication_required, fail_body=False, transient=False):
        process = Mock(pid=12345)
        process.poll.return_value = None
        opener = Mock()
        requests = []
        unavailable = io.BytesIO(b"temporary startup failure")
        failed_once = False
        def open_url(request, timeout):
            nonlocal failed_once
            requests.append(request)
            if isinstance(request, str):
                if authentication_required:
                    raise urllib.error.HTTPError(request, 401, "denied", {}, None)
                return io.BytesIO(b"{}")
            if transient and not failed_once:
                failed_once = True
                raise urllib.error.HTTPError(request.full_url, 503, "unavailable", {}, unavailable)
            return io.BytesIO(json.dumps({"data": [{"name": "hrns_eval", "status": {"status": "connected"}}]}).encode())
        opener.open.side_effect = open_url
        environment = {"PATH": "/test"}
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            with patch("opencode_server.subprocess.Popen", return_value=process) as launch, \
                 patch("opencode_server.urllib.request.build_opener", return_value=opener), \
                 patch("opencode_server.os.killpg") as kill, \
                 patch("opencode_server.time.monotonic", side_effect=itertools.count(0, .3)), \
                 patch("opencode_server.time.sleep"):
                try:
                    with private_server(Path("/trusted/opencode"), directory, environment, directory) as (url, child_env):
                        self.assertTrue(authentication_required)
                        self.assertTrue(url.startswith("http://127.0.0.1:"))
                        self.assertEqual(len(child_env["OPENCODE_SERVER_PASSWORD"]), 64)
                        if fail_body:
                            raise ValueError("caller failure")
                finally:
                    kill.assert_called_once()
                    process.wait.assert_called_once()
                    self.assertNotIn("OPENCODE_SERVER_PASSWORD", environment)
                    self.assertNotIn("OPENCODE_SERVER_PASSWORD", " ".join(launch.call_args.args[0]))
                    self.assertEqual((directory / "server.log").stat().st_mode & 0o777, 0o600)
                    if transient:
                        self.assertTrue(unavailable.closed)
                    else:
                        unavailable.close()
        return requests

    def test_unauthenticated_server_is_rejected_and_stopped(self):
        with self.assertRaisesRegex(RuntimeError, "require authentication"):
            self.exercise(False)

    def test_authenticated_readiness_and_caller_exception_cleanup(self):
        requests = self.exercise(True)
        self.assertTrue(any(not isinstance(item, str) and item.get_header("Authorization") for item in requests))
        with self.assertRaisesRegex(ValueError, "caller failure"):
            self.exercise(True, fail_body=True)

    def test_transient_readiness_error_response_is_closed_before_retry(self):
        self.exercise(True, transient=True)


class PrivateReadTests(unittest.TestCase):
    def test_only_fixed_loopback_endpoints_and_api_paths_are_accepted(self):
        from opencode_server import private_get
        with patch('opencode_server.urllib.request.build_opener') as opener:
            for server, path in [('https://127.0.0.1:1234', '/api/session'),
                                 ('http://example.com:1234', '/api/session'),
                                 ('http://user@127.0.0.1:1234', '/api/session'),
                                 ('http://127.0.0.1:1234/path', '/api/session'),
                                 ('http://127.0.0.1:1234', '//example.com'),
                                 ('http://127.0.0.1:1234', '/api/session?redirect=x')]:
                with self.subTest(server=server, path=path), self.assertRaises(ValueError):
                    private_get(server, {'OPENCODE_SERVER_PASSWORD': 'synthetic'}, path)
            opener.assert_not_called()

    def test_redirect_does_not_forward_authorization(self):
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        import threading
        from opencode_server import private_get
        paths = []
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                paths.append(self.path)
                self.send_response(302)
                self.send_header('Location', '/api/redirected')
                self.end_headers()
            def log_message(self, *args):
                pass
        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        thread = threading.Thread(target=server.serve_forever, kwargs={'poll_interval': .01})
        thread.start()
        try:
            with self.assertRaises(urllib.error.HTTPError) as error:
                private_get(f'http://127.0.0.1:{server.server_port}',
                            {'OPENCODE_SERVER_PASSWORD': 'synthetic'}, '/api/session')
            error.exception.close()
            self.assertEqual(paths, ['/api/session'])
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

    def test_bounded_read_and_closed_response(self):
        from opencode_server import private_get
        for raw, failure in [(b'{"data":[]}', False), (b' ' * (2 * 1024 * 1024 + 1), True)]:
            response = io.BytesIO(raw)
            opener = Mock()
            opener.open.return_value = response
            with patch('opencode_server.urllib.request.build_opener', return_value=opener):
                if failure:
                    with self.assertRaisesRegex(ValueError, 'exceeded bound'):
                        private_get('http://127.0.0.1:1234', {'OPENCODE_SERVER_PASSWORD': 'synthetic'}, '/api/session')
                else:
                    self.assertEqual(private_get('http://127.0.0.1:1234',
                        {'OPENCODE_SERVER_PASSWORD': 'synthetic'}, '/api/session'), {'data': []})
            self.assertTrue(response.closed)


class PrivateSessionTests(unittest.TestCase):
    def test_session_rules_must_start_with_explicit_bounded_deny(self):
        from opencode_server import private_create_session
        invalid=[[],[dict(action='*',resource='*',effect='allow')],
                 [dict(action='*',resource='*',effect='deny'),dict(action='read',resource='../secret',effect='allow')],
                 [dict(action='*',resource='*',effect='deny'),dict(action='read',resource='*',effect='ask')]]
        with patch('opencode_server.urllib.request.build_opener') as opener:
            for rules in invalid:
                with self.subTest(rules=rules), self.assertRaises(ValueError):
                    private_create_session('http://127.0.0.1:1234',{'OPENCODE_SERVER_PASSWORD':'synthetic'},rules)
            opener.assert_not_called()

    def test_session_post_retains_exact_parent_rules_and_rejects_changed_reply(self):
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        from opencode_server import private_create_session
        rules=[dict(action='*',resource='*',effect='deny'),dict(action='hrns_eval_read',resource='*',effect='allow')]
        received=[]
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_POST(self):
                received.append((self.path,json.loads(self.rfile.read(int(self.headers['Content-Length'])))))
                permissions=rules if len(received)==1 else [dict(action='*',resource='*',effect='allow')]
                raw=json.dumps({'data':{'id':'ses_synthetic','permissions':permissions}}).encode()
                self.send_response(200);self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        thread=threading.Thread(target=server.serve_forever,kwargs={'poll_interval':.01});thread.start()
        try:
            endpoint=f'http://127.0.0.1:{server.server_port}';env={'OPENCODE_SERVER_PASSWORD':'synthetic'}
            self.assertEqual(private_create_session(endpoint,env,rules),'ses_synthetic')
            with self.assertRaisesRegex(ValueError,'did not retain'):private_create_session(endpoint,env,rules)
            self.assertEqual([path for path,_ in received],['/api/session','/api/session'])
            self.assertTrue(all(body['permissions']==rules and body['agent']=='build' for _,body in received))
        finally:
            server.shutdown();server.server_close();thread.join(timeout=2)
