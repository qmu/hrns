import http.client
import json
import socket
import threading
import unittest
from unittest.mock import Mock, patch

from http_gateway import DeadlineReader, GatewayServer, LIMIT


class GatewayTests(unittest.TestCase):
    def setUp(self):
        self.token = "a" * 64
        self.processor = Mock(return_value=(200, {"status": "completed"}, "application/json"))
        self.server = GatewayServer(self.processor, self.token)
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": .01}, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.assertFalse(self.thread.is_alive())

    def raw(self, extra, body=b"{}", path="/v1/responses", authorization=None):
        headers = [f"POST {path} HTTP/1.1", f"Host: 127.0.0.1:{self.server.server_port}",
                   "Authorization: " + (authorization or "Bearer " + self.token),
                   "Content-Type: application/json", *extra, "", ""]
        with socket.create_connection(self.server.server_address, timeout=2) as connection:
            connection.sendall("\r\n".join(headers).encode() + body)
            connection.shutdown(socket.SHUT_WR)
            response = http.client.HTTPResponse(connection)
            response.begin()
            return response.status, response.read()

    def test_only_authenticated_bounded_json_reaches_processor(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        status, body = self.raw(["Content-Length: 2"])
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), {"status": "completed"})
        self.processor.assert_called_once_with({})

    def test_rejects_ambiguous_framing_routes_and_json_without_processing(self):
        for headers, body, path, auth, expected in [
            (["Content-Length: 2"], b"{}", "/v1/responses", "Bearer wrong", 401),
            (["Content-Length: 2"], b"{}", "/v1/responses?url=evil", None, 404),
            ([], b"{}", "/v1/responses", None, 400),
            (["Content-Length: 2", "Content-Length: 2"], b"{}", "/v1/responses", None, 400),
            (["Content-Length: 2", "Transfer-Encoding: chunked"], b"{}", "/v1/responses", None, 400),
            (["Content-Length: 2", "Content-Encoding: gzip"], b"{}", "/v1/responses", None, 400),
            ([f"Content-Length: {LIMIT+1}"], b"{}", "/v1/responses", None, 413),
            (["Content-Length: 3"], b"{}", "/v1/responses", None, 400),
            (["Content-Length: 13"], b'{"a":1,"a":2}', "/v1/responses", None, 400),
            (["Content-Length: 9"], b'{"a":NaN}', "/v1/responses", None, 400),
        ]:
            with self.subTest(headers=headers, body=body):
                status, result = self.raw(headers, body, path, auth)
                self.assertEqual(status, expected)
                self.assertNotIn(b"wrong", result)
        self.processor.assert_not_called()

    def test_input_deadline_is_total_and_bytes_cannot_exceed_bound(self):
        connection = Mock()
        connection.recv_into.return_value = 2
        with patch("http_gateway.time.monotonic", side_effect=[0, 4, 6]):
            reader = DeadlineReader(connection, seconds=5)
            self.assertEqual(reader.readinto(bytearray(2)), 2)
            connection.settimeout.assert_called_once_with(1)
            with self.assertRaises(TimeoutError):
                reader.readinto(bytearray(2))
        reader.remaining = 0
        with self.assertRaises(TimeoutError):
            reader.readinto(bytearray(2))

    def test_sse_bytes_arrive_before_terminal_event_and_partial_failure_stays_partial(self):
        release = threading.Event()
        closed = threading.Event()
        first = b'data: {"type":"response.output_text.delta","delta":"first"}\n\n'
        final = b'data: {"type":"response.completed"}\n\n'
        def stream():
            try:
                yield first
                if not release.wait(timeout=2):
                    raise TimeoutError("test stream did not advance")
                yield final
            finally:
                closed.set()
        self.processor.return_value = (200, stream(), "text/event-stream")
        connection = http.client.HTTPConnection(*self.server.server_address, timeout=2)
        try:
            connection.request("POST", "/v1/responses", "{}", headers={
                "Authorization": "Bearer " + self.token, "Content-Type": "application/json"})
            response = connection.getresponse()
            self.assertEqual(response.read(len(first)), first)
            self.assertFalse(closed.is_set())
            release.set()
            self.assertEqual(response.read(), final)
            self.assertTrue(closed.wait(timeout=1))
        finally:
            release.set()
            connection.close()

        def partial():
            yield first
            raise ValueError("upstream stopped secret-canary")
        self.processor.return_value = (200, partial(), "text/event-stream")
        status, data = self.raw(["Content-Length: 2"])
        self.assertEqual(status, 200)
        self.assertEqual(data, first)
        self.assertNotIn(b"completed", data)
