"""Mock portal for the v1 pipeline evaluation (section C of docs/codex-handoff.md).

HTTPS with a required client certificate (signed by the mock CA), then a login form with
ID/password, a report form (period), a list of invoice PDFs and their downloads. Faults
can be switched on to test runtime repair: `flaky` (first request to each PDF returns 503),
`renamed` (the period field is called `range` instead of `period`), `expiry` (sessions
expire after 3 requests), `button_renamed` (the report submit button uses `fetch`
instead of `search`).
"""
import argparse
import html
import http.cookies
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import secrets
import ssl
from urllib.parse import parse_qs, urlparse

HERE = Path(__file__).resolve().parent


def make_handler(state):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def page(self, code, body, cookie=None, kind="text/html; charset=utf-8"):
            data = body if isinstance(body, bytes) else body.encode()
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            if cookie:
                self.send_header("Set-Cookie", f"session={cookie}; Path=/; Secure; HttpOnly")
            self.end_headers()
            self.wfile.write(data)

        def session(self):
            jar = http.cookies.SimpleCookie(self.headers.get("Cookie", ""))
            token = jar["session"].value if "session" in jar else None
            if token not in state["sessions"]:
                return None
            state["sessions"][token] += 1
            limit = 2 if "expiry_short" in state["faults"] else 3
            if ("expiry" in state["faults"] or "expiry_short" in state["faults"]) and state["sessions"][token] > limit:
                del state["sessions"][token]
                return None
            return token

        def do_GET(self):
            url = urlparse(self.path)
            if url.path in ("/", "/login"):
                return self.page(200, '<form method=post action=/login><label>ID <input name=user id=user></label>'
                                      '<label>Password <input name=password id=password type=password></label>'
                                      '<button id=submit>Sign in</button></form>')
            if not self.session():
                return self.page(302 if url.path != "/reports" else 401, "<a href=/login>session expired, sign in</a>")
            if url.path == "/reports":
                field = "range" if "renamed" in state["faults"] else "period"
                button = "fetch" if "button_renamed" in state["faults"] else "search"
                return self.page(200, f'<form method=post action=/reports><label>Period <input name={field} id={field} '
                                      f'placeholder="YYYY-MM"></label><button id={button}>Search</button></form>')
            if url.path.startswith("/pdf/"):
                name = url.path[5:]
                pdf = HERE / "pdfs" / f"{name}.pdf"
                if not pdf.is_file() or "/" in name:
                    return self.page(404, "not found")
                if "flaky" in state["faults"] and name not in state["served"]:
                    state["served"].add(name)
                    return self.page(503, "temporarily unavailable, retry")
                return self.page(200, pdf.read_bytes(), kind="application/pdf")
            return self.page(404, "not found")

        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0") or 0)
            form = {k: v[0] for k, v in parse_qs(self.rfile.read(min(length, 65536)).decode()).items()}
            url = urlparse(self.path)
            if url.path == "/login":
                if form.get("user") == state["user"] and form.get("password") == state["password"]:
                    token = secrets.token_hex(16)
                    state["sessions"][token] = 0
                    return self.page(200, '<a id=reports href=/reports>Reports</a>', cookie=token)
                return self.page(403, "wrong ID or password")
            if url.path == "/reports":
                if not self.session():
                    return self.page(401, "<a href=/login>session expired, sign in</a>")
                field = "range" if "renamed" in state["faults"] else "period"
                period = form.get(field, "")
                items = [i for i in state["invoices"] if i["date"].startswith(period)] if period else []
                links = "".join(f'<li><a class=pdf href="/pdf/{html.escape(i["number"])}">{html.escape(i["number"])}</a></li>' for i in items)
                return self.page(200, f"<ul id=results>{links}</ul>")
            return self.page(404, "not found")

    return Handler


def serve(port, user, password, faults=(), certs=HERE / "certs"):
    state = dict(user=user, password=password, sessions={}, served=set(), faults=set(faults),
                 invoices=json.loads((HERE / "invoices.json").read_text()))
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(state))
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(certs / "server.pem", certs / "server.key")
    context.load_verify_locations(certs / "ca.pem")
    context.verify_mode = ssl.CERT_REQUIRED
    server.socket = context.wrap_socket(server.socket, server_side=True)
    server.state = state
    return server


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8443)
    parser.add_argument("--user-file", type=Path, required=True)
    parser.add_argument("--password-file", type=Path, required=True)
    parser.add_argument("--fault", action="append", default=[], choices=["flaky", "renamed", "expiry", "expiry_short", "button_renamed"])
    a = parser.parse_args()
    serve(a.port, a.user_file.read_text().strip(), a.password_file.read_text().strip(), a.fault).serve_forever()
