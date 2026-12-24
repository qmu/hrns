"""The TUI relay of eval/vm_guest/l7.py: a cancelled call is not a relay error."""
import json
import socket
import struct
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).parent))
from vm_guest import l7


class Relay(unittest.TestCase):
    def relay(self, client_leaves, upstream_dies=False):
        asked, gone, done = threading.Event(), threading.Event(), threading.Event()

        class Upstream(BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                asked.set()
                gone.wait(5)
                if upstream_dies:
                    self.connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
                    self.connection.close()
                    return
                self.send_response(200)
                self.end_headers()
                for _ in range(20):
                    self.wfile.write(b"x" * 65536)

            def finish(self):
                try:
                    super().finish()
                except (OSError, ValueError):
                    pass

            def log_message(self, *_):
                pass

        class Handler(l7.Script):
            def do_POST(self):
                try:
                    super().do_POST()
                finally:
                    done.set()

            def log_message(self, *_):
                pass

        up = ThreadingHTTPServer(("127.0.0.1", 0), Upstream)
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.upstream, server.started, server.failure = urlsplit(f"http://127.0.0.1:{up.server_port}"), True, None
        for s in (up, server):
            s.handle_error = lambda *_: None
            threading.Thread(target=s.serve_forever, daemon=True).start()
        body = json.dumps({"messages": []}).encode()
        with socket.create_connection(server.server_address) as c:
            c.sendall(b"POST /chat/completions HTTP/1.1\r\nHost: x\r\nContent-Length: %d\r\n\r\n" % len(body) + body)
            self.assertTrue(asked.wait(5))
            if client_leaves:
                c.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
                c.close()
            gone.set()
            if not client_leaves:
                c.settimeout(5)
                while c.recv(65536):
                    pass
        self.assertTrue(done.wait(5))
        for s in (up, server):
            s.shutdown()
            s.server_close()
        return server.failure

    def test_a_client_that_stops_waiting_is_not_a_failure(self):
        self.assertIsNone(self.relay(True))

    def test_a_complete_reply_is_not_a_failure(self):
        self.assertIsNone(self.relay(False))

    def test_a_lost_upstream_is_a_failure(self):
        self.assertEqual(self.relay(False, upstream_dies=True), "TUI relay error")


if __name__ == "__main__":
    unittest.main()
