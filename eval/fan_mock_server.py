"""Mock site for fan-out checks. It counts concurrent requests independently of hrns.

GET /stats reports {"requests", "peak"}. Other paths answer after --delay-ms.
"""
import argparse, asyncio, json, socketserver, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PAGE = ("<html><head><title>Probe</title><style>x{}</style></head><body>" + "<p>word " * 400 + "</body></html>").encode()


def serve(port=0, delay_ms=0, host="127.0.0.1"):
    lock, state = threading.Lock(), {"requests": 0, "active": 0, "peak": 0}

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        def log_message(self, *args): pass
        def send(self, status, body=b"", headers=()):
            self.send_response(status)
            for name, value in headers: self.send_header(name, value)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)
            self.close_connection = True
        def do_GET(self):
            if self.path == "/stats":
                with lock: return self.send(200, json.dumps(state).encode())
            with lock:
                state["requests"] += 1
                state["active"] += 1
                state["peak"] = max(state["peak"], state["active"])
            try:
                time.sleep(delay_ms / 1000)
                if self.path.startswith("/redirect"): return self.send(302, b"", [("Location", "/page")])
                if self.path.startswith("/missing"): return self.send(404, b"no")
                if self.path.startswith("/chunked"):
                    self.send_response(200)
                    self.send_header("Transfer-Encoding", "chunked")
                    self.send_header("Connection", "close")
                    self.end_headers()
                    self.wfile.write(b"%x\r\n%s\r\n0\r\n\r\n" % (len(PAGE), PAGE))
                    self.close_connection = True
                    return
                return self.send(200, PAGE)
            finally:
                with lock: state["active"] -= 1

    class Server(ThreadingHTTPServer):
        daemon_threads = True
        request_queue_size = 4096
    return Server((host, port), Handler)


async def serve_async(port, delay_ms, host):
    """One event loop, so the mock outlasts a thousand simultaneous workers."""
    state = {"requests": 0, "active": 0, "peak": 0}
    head = b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\nConnection: close\r\n\r\n"
    async def client(reader, writer):
        try:
            request = await reader.readuntil(b"\r\n\r\n")
            if request.startswith(b"GET /stats"):
                body = json.dumps(state).encode()
            else:
                state["requests"] += 1
                state["active"] += 1
                state["peak"] = max(state["peak"], state["active"])
                await asyncio.sleep(delay_ms / 1000)
                state["active"] -= 1
                body = PAGE
            writer.write(head % len(body) + body)
            await writer.drain()
        finally:
            writer.close()
    server = await asyncio.start_server(client, host, port, backlog=4096)
    await server.serve_forever()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--delay-ms", type=int, default=0)
    parser.add_argument("--host", default="0.0.0.0")
    args = parser.parse_args()
    asyncio.run(serve_async(args.port, args.delay_ms, args.host))
