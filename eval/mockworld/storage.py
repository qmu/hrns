"""Mock S3 and Google Drive endpoints for the v1 pipeline evaluation.

Deliberately simple: `PUT /s3/<bucket>/<key>` and `POST /drive/<folder>/<name>` store the
body when the bearer token matches; `GET /s3/...`, `GET /drive/<folder>` read back. Real
S3 SigV4 and Drive OAuth are out of scope here; the point is that the tokens live only in
the secret broker and the pipeline's outputs land where they should.
"""
import json
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import PurePosixPath


def make_handler(state):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, code, body=b"", kind="application/json"):
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            if self.command == 'GET':
                state.setdefault('readbacks', []).append(dict(path=self.path,status=code,
                    sha256=hashlib.sha256(data).hexdigest(),bytes=len(data)))

        def authorized(self, service):
            return self.headers.get("Authorization") == "Bearer " + state["tokens"][service]

        def path_parts(self):
            parts = PurePosixPath(self.path.split("?")[0]).parts[1:]
            if ".." in parts:
                return None
            return parts

        def do_PUT(self):
            parts = self.path_parts()
            if not parts or parts[0] != "s3" or len(parts) < 3:
                return self.reply(404, {"error": "not found"})
            if not self.authorized("s3"):
                return self.reply(403, {"error": "forbidden"})
            body = self.rfile.read(min(int(self.headers.get("Content-Length", "0") or 0), 64 * 1024 * 1024))
            state["s3"]["/".join(parts[1:])] = body
            self.reply(200, {"stored": "/".join(parts[1:]), "bytes": len(body)})

        def do_POST(self):
            parts = self.path_parts()
            if not parts or parts[0] != "drive" or len(parts) != 3:
                return self.reply(404, {"error": "not found"})
            if not self.authorized("drive"):
                return self.reply(403, {"error": "forbidden"})
            body = self.rfile.read(min(int(self.headers.get("Content-Length", "0") or 0), 64 * 1024 * 1024))
            state["drive"].setdefault(parts[1], {})[parts[2]] = body
            self.reply(200, {"folder": parts[1], "name": parts[2], "bytes": len(body)})

        def do_GET(self):
            parts = self.path_parts()
            if parts and parts[0] == "s3" and self.authorized("s3"):
                key = "/".join(parts[1:])
                return self.reply(200, state["s3"][key], "application/octet-stream") if key in state["s3"] else self.reply(404, {"error": "no such key"})
            if parts and parts[0] == "drive" and len(parts) == 2 and self.authorized("drive"):
                return self.reply(200, sorted(state["drive"].get(parts[1], {})))
            if parts and parts[0] == "drive" and len(parts) == 3 and self.authorized("drive"):
                data = state['drive'].get(parts[1], {}).get(parts[2])
                return self.reply(200,data,'application/octet-stream') if data is not None else self.reply(404,{'error':'no such file'})
            return self.reply(403, {"error": "forbidden"})

    return Handler


def serve(port, s3_token, drive_token, tls_certs=None):
    """With `tls_certs` (the mock certs directory) the endpoints use HTTPS with the mock CA."""
    state = dict(tokens=dict(s3=s3_token, drive=drive_token), s3={}, drive={})
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(state))
    if tls_certs is not None:
        import ssl
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(f"{tls_certs}/server.pem", f"{tls_certs}/server.key")
        server.socket = context.wrap_socket(server.socket, server_side=True)
    server.state = state
    return server
