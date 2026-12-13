import socket
import tempfile
import threading
from pathlib import Path
import unittest
from unittest.mock import patch
from native_daemon_health import require_healthy

class NativeDaemonHealth(unittest.TestCase):
    def fixture(self,root,reply):
        path=root/'docker.sock';server=socket.socket(socket.AF_UNIX);server.bind(str(path));server.listen()
        def serve():
            try:
                c,_=server.accept()
                with c:
                    request=c.recv(1024);self.assertTrue(request.startswith(b'GET /_ping HTTP/1.0'))
                    if reply is None:c.settimeout(.1);c.recv(1)
                    else:c.sendall(reply)
            finally:server.close()
        thread=threading.Thread(target=serve);thread.start();return 'unix://'+str(path),thread

    def test_only_bounded_success_admits_and_failure_never_infers_health(self):
        for reply,healthy in [(b'HTTP/1.0 200 OK\r\nContent-Length: 2\r\n\r\nOK',True),
                              (b'HTTP/1.0 500 Error\r\n\r\nOK',False),
                              (b'HTTP/1.0 200 OK\r\n\r\nNOT_OK',False),
                              (b'HTTP/1.0 200 OK\r\n\r\n'+b'x'*2049,False),(None,False)]:
            with self.subTest(reply=reply),tempfile.TemporaryDirectory() as t:
                endpoint,thread=self.fixture(Path(t),reply)
                try:
                    with patch('native_daemon_health.subprocess.check_output',return_value=endpoint):
                        if healthy:self.assertEqual(require_healthy('/unused/docker',.05)['status'],'responsive')
                        else:
                            with self.assertRaisesRegex(ValueError,'no inference'):require_healthy('/unused/docker',.05)
                finally:thread.join(timeout=1);self.assertFalse(thread.is_alive())

    def test_remote_endpoint_and_invalid_timeout_refuse(self):
        with patch('native_daemon_health.subprocess.check_output',return_value='tcp://remote:2375'):
            with self.assertRaisesRegex(ValueError,'no inference'):require_healthy('/unused')
        for timeout in [0,6,True]:
            with self.assertRaises(ValueError):require_healthy('/unused',timeout)

    def test_environment_validation_stops_on_ping_before_upstream_or_inference(self):
        import platform,shutil
        from live_pilot import validate_environment
        from probe_clients import ROOT
        plan=dict(sources={},runtimes={},platform=platform.platform(),node=str(Path(shutil.which('node')).resolve()),
                  rustc_version='fixture-rust',developer='/fixture-developer',executor=dict(docker='/fixture-docker',image='sha256:fixed',wall=45,memory_mib=1024,quota_mib=256,quota_inodes=20000))
        with patch('live_pilot.subprocess.check_output',side_effect=['fixture-rust','/fixture-developer','sha256:fixed']) as child,patch('native_daemon_health.require_healthy',side_effect=ValueError('native Docker health unavailable; no inference admitted')) as health:
            with self.assertRaisesRegex(ValueError,'no inference'):validate_environment(ROOT/'unused-health-plan.json',plan)
            self.assertEqual(child.call_count,3)
            health.assert_called_once_with('/fixture-docker')

    def test_context_lookup_matches_native_sanitized_environment(self):
        import os
        with tempfile.TemporaryDirectory() as t:
            endpoint,thread=self.fixture(Path(t),b'HTTP/1.0 200 OK\r\nContent-Length: 2\r\n\r\nOK')
            try:
                with patch.dict(os.environ,{'DOCKER_CONTEXT':'unregistered-context','API_KEY':'fixture-only'}),patch('native_daemon_health.subprocess.check_output',return_value=endpoint) as lookup:
                    require_healthy('/unused/docker',.05)
                    environment=lookup.call_args.kwargs['env']
                    self.assertNotIn('DOCKER_CONTEXT',environment);self.assertNotIn('API_KEY',environment)
                    self.assertLessEqual(set(environment),{'PATH','HOME','LANG','LC_ALL','TMPDIR','TERM'})
            finally:thread.join(timeout=1);self.assertFalse(thread.is_alive())
