"""Private loopback Responses transport; upstream credentials stay in its controller.

Only POST /v1/responses exists. The injected processor owns model policy and budget.
This is not a public HTTP service or a general forward proxy.
"""
import hmac
import io
import json
import socket
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from wire_json import unique_keys, reject_constant

LIMIT = 1024 * 1024


class DeadlineReader(io.RawIOBase):
    def __init__(self, connection, seconds=5):
        self.connection = connection
        self.deadline = time.monotonic() + seconds
        self.remaining = LIMIT + 16384

    def readable(self):
        return True

    def readinto(self, buffer):
        seconds = self.deadline - time.monotonic()
        if seconds <= 0 or self.remaining <= 0:
            raise TimeoutError("gateway input bound exceeded")
        self.connection.settimeout(seconds)
        count = self.connection.recv_into(buffer, min(len(buffer), self.remaining))
        self.remaining -= count
        return count


class GatewayServer(HTTPServer):
    def __init__(self, processor, token):
        if not isinstance(token, str) or len(token) < 32 or not token.isascii():
            raise ValueError("a private high-entropy gateway capability is required")
        self.processor, self.capability = processor, "Bearer " + token
        super().__init__(("127.0.0.1", 0), GatewayHandler)

    def handle_error(self, request, client_address):
        pass  # Tracebacks must not expose client headers or provider state.


class GatewayHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"  # Exactly one request per connection.

    def setup(self):
        super().setup()
        self.response_started = False
        self.rfile.close()
        self.rfile = io.BufferedReader(DeadlineReader(self.connection))

    def log_message(self, *_args):
        pass

    def send_error(self, code, message=None, explain=None):
        self.reply(code, {"error": {"type": "invalid_request_error", "message": "gateway rejected request"}})

    def reply(self, status, body, media="application/json"):
        streaming = media == "text/event-stream" and not isinstance(body, (bytes, dict))
        data = None if streaming else body if isinstance(body, bytes) else json.dumps(body).encode()
        self.close_connection = True
        self.connection.settimeout(5)
        self.response_started = True
        self.send_response(status)
        self.send_header("Content-Type", media)
        if not streaming:
            self.send_header("Content-Length", str(len(data)))
        self.send_header("Connection", "close")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if streaming:
            iterator = iter(body)
            total = 0
            try:
                for chunk in iterator:
                    if not isinstance(chunk, bytes):
                        raise ValueError("gateway stream must contain bytes")
                    total += len(chunk)
                    if total > 8 * LIMIT:
                        raise ValueError("gateway stream exceeds limit")
                    self.wfile.write(chunk)
                    self.wfile.flush()
            finally:
                close = getattr(iterator, "close", None)
                if close:
                    close()
        else:
            self.wfile.write(data)

    def do_POST(self):
        try:
            authorization = self.headers.get_all("Authorization", [])
            if (len(authorization) != 1 or not authorization[0].isascii()
                    or not hmac.compare_digest(authorization[0], self.server.capability)):
                self.send_error(401)
                return
            hosts = self.headers.get_all("Host", [])
            expected = f"127.0.0.1:{self.server.server_port}"
            if hosts != [expected] or self.path != "/v1/responses":
                self.send_error(404)
                return
            lengths = self.headers.get_all("Content-Length", [])
            media = self.headers.get_all("Content-Type", [])
            if (len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdecimal()
                    or self.headers.get_all("Transfer-Encoding")
                    or self.headers.get_all("Content-Encoding")
                    or len(media) != 1 or media[0].split(";", 1)[0].strip().lower() != "application/json"):
                self.send_error(400)
                return
            size = int(lengths[0])
            if not 0 < size <= LIMIT:
                self.send_error(413)
                return
            body = self.rfile.read(size)
            if len(body) != size:
                self.send_error(400)
                return
            request = json.loads(body, object_pairs_hook=unique_keys, parse_constant=reject_constant)
            if not isinstance(request, dict):
                raise ValueError("request must be an object")
            # The processor returns a response, never a URL or a header to forward.
            status, result, media = self.server.processor(request)
            try:
                self.reply(status, result, media)
            finally:
                # Also close a prefetched upstream stream if writing headers fails.
                close = getattr(result, "close", None)
                if close:
                    close()
        except (OSError, ValueError, TypeError, RecursionError):
            self.close_connection = True
            try:
                if not self.response_started:
                    self.send_error(400)
            except OSError:
                pass
