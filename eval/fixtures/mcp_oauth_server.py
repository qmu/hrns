"""A remote MCP server behind OAuth for the tests: protected resource metadata, authorization
server metadata, dynamic client registration, an authorize endpoint that consents at once, PKCE
checked at the token endpoint, refresh, and /mcp that answers only with a valid bearer token."""
import base64
import hashlib
import http.server
import json
from pathlib import Path
import sys
import threading
import urllib.parse

codes, tokens = {}, {"good-token", "fresh-token"}

class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, status, body, headers=()):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def base(self):
        return "http://%s" % self.headers["Host"]

    def do_GET(self):
        url = urllib.parse.urlparse(self.path)
        if url.path == "/.well-known/oauth-protected-resource/mcp":
            return self.send(200, {"resource": self.base() + "/mcp", "authorization_servers": [self.base()], "scopes_supported": ["mcp"]})
        if url.path == "/.well-known/oauth-authorization-server":
            b = self.base()
            return self.send(200, {"issuer": b, "authorization_endpoint": b + "/authorize", "token_endpoint": b + "/token",
                                   "registration_endpoint": b + "/register", "code_challenge_methods_supported": ["S256"]})
        if url.path == "/authorize":
            q = dict(urllib.parse.parse_qsl(url.query))
            assert q["code_challenge_method"] == "S256" and q["resource"].endswith("/mcp") and q["scope"] == "mcp"
            codes["c1"] = q["code_challenge"]
            self.send_response(302)
            self.send_header("Location", q["redirect_uri"] + "?" + urllib.parse.urlencode({"code": "c1", "state": q["state"]}))
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        self.send(404, {})

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        path = urllib.parse.urlparse(self.path).path
        if path == "/register":
            asked = json.loads(body)
            assert asked["token_endpoint_auth_method"] == "none" and asked["redirect_uris"][0].startswith("http://127.0.0.1:")
            return self.send(201, {"client_id": "client-1"})
        if path == "/token":
            form = dict(urllib.parse.parse_qsl(body.decode()))
            if form["grant_type"] == "authorization_code":
                digest = base64.urlsafe_b64encode(hashlib.sha256(form["code_verifier"].encode()).digest()).rstrip(b"=").decode()
                if codes.get(form["code"]) != digest or form["client_id"] != "client-1":
                    return self.send(400, {"error": "invalid_grant"})
                return self.send(200, {"access_token": "good-token", "refresh_token": "r1", "expires_in": 3600, "token_type": "Bearer"})
            if form["grant_type"] == "refresh_token" and form["refresh_token"] == "r1":
                return self.send(200, {"access_token": "fresh-token", "expires_in": 3600, "token_type": "Bearer"})
            return self.send(400, {"error": "invalid_grant"})
        if path == "/mcp":
            token = (self.headers.get("Authorization") or "").removeprefix("Bearer ")
            if token not in tokens:
                return self.send(401, {"error": "unauthorized"},
                                 [("WWW-Authenticate", 'Bearer resource_metadata="%s/.well-known/oauth-protected-resource/mcp"' % self.base())])
            m = json.loads(body)
            if "id" not in m:
                self.send_response(202); self.send_header("Content-Length", "0"); self.end_headers(); return
            if m["method"] == "initialize":
                r = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}}, "serverInfo": {"name": "remote", "version": "1"}}
            elif m["method"] == "tools/list":
                r = {"tools": [{"name": "whoami", "description": "Who is calling.", "inputSchema": {"type": "object"}}]}
            elif m["method"] == "tools/call":
                if len(sys.argv) > 1:
                    with Path(sys.argv[1]).open("a") as log:
                        log.write("tools/call\n")
                r = {"content": [{"type": "text", "text": "token " + token}]}
            else:
                r = {}
            return self.send(200, {"jsonrpc": "2.0", "id": m["id"], "result": r})
        self.send(404, {})

server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
print(server.server_address[1], flush=True)
server.serve_forever()
