"""Native parent-only HTTPS/mTLS controls. Synthetic secrets; no model inference."""
import http.server
import http.cookies
import hashlib
import json
import os
import signal
from pathlib import Path
import shutil
import ssl
import subprocess
import tempfile
import threading
import time
import unittest
from urllib.parse import parse_qs, quote

from test_native_web import call, finish

ROOT = Path(__file__).resolve().parents[1]
BIN = Path(os.environ.get("HRNS_SECRET_BIN", ROOT / "target/debug/hrns"))
PASSWORD = "synthetic-password-canary-37&end"
TOKEN = "synthetic-upload-canary-92"
COOKIE = "synthetic-cookie-canary-18"
PDF = b"%PDF-mock\n\x00\xffpayload\n"


def certificates(directory):
    openssl = shutil.which("openssl")
    if not openssl:
        raise unittest.SkipTest("OpenSSL required only to generate test certificates")
    def run(*args):
        subprocess.run([openssl, *args], cwd=directory, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    run("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", "ca.key", "-out", "ca.pem", "-days", "1", "-subj", "/CN=Native broker test CA",
        "-addext", "basicConstraints=critical,CA:TRUE", "-addext", "keyUsage=critical,keyCertSign,cRLSign")
    for name, usage in [("server", "serverAuth"), ("client", "clientAuth")]:
        run("req", "-newkey", "rsa:2048", "-nodes", "-keyout", name + ".key", "-out", name + ".csr", "-subj", "/CN=" + name)
        (directory / (name + ".ext")).write_text("basicConstraints=CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\nextendedKeyUsage=" + usage + "\nsubjectAltName=IP:127.0.0.1\n")
        run("x509", "-req", "-in", name + ".csr", "-CA", "ca.pem", "-CAkey", "ca.key", "-CAcreateserial", "-out", name + ".pem", "-days", "1", "-extfile", name + ".ext")
    (directory / "client-bundle.pem").write_bytes((directory / "client.pem").read_bytes() + (directory / "client.key").read_bytes())
    for path in directory.iterdir():
        path.chmod(0o600)


class Portal(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        self.handle_action()

    def do_POST(self):
        self.handle_action()

    def handle_action(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        self.server.seen.append((self.command, self.path, dict(self.headers), body, bool(self.connection.getpeercert())))
        status, data, headers = 200, b"ok", {}
        if self.path.startswith('/objects/'):
            if self.headers.get('Authorization') != 'Bearer '+TOKEN:
                status,data=403,b'forbidden'
            elif self.command=='POST':
                self.server.objects[self.path]=body;data=b'stored'
            elif self.path in self.server.objects:
                data=self.server.objects[self.path]
            else:status,data=404,b'absent'
        elif self.path == "/login":
            if parse_qs(body.decode()).get("password") != [PASSWORD]:
                status, data = 403, b"bad credentials"
            else:
                headers["Set-Cookie"] = "session=" + COOKIE + "; Path=/; Secure; HttpOnly"
                data = (PASSWORD + " " + quote(PASSWORD, safe="") + " " + COOKIE).encode()
        elif self.path in ("/download", "/expired"):
            jar = http.cookies.SimpleCookie(self.headers.get("Cookie", ""))
            if "session" not in jar or jar["session"].value != COOKIE:
                status, data = (302 if self.path == "/expired" else 401), b"login required"
            else:
                data = PDF
        elif self.path == "/echo":
            data = (PASSWORD + " " + quote(PASSWORD, safe="") + " " + COOKIE + " " + TOKEN).encode()
            headers["X-Untrusted"] = PASSWORD
        elif self.path == "/command-echo":
            data = (PASSWORD + " " + quote(PASSWORD, safe="")).encode()
        elif self.path == "/leak":
            data = PASSWORD.encode()
        elif self.path == "/redirect":
            status, headers = 302, {"Location": "https://127.0.0.1:1/forbidden"}
        elif self.path == "/upload":
            status = 201 if body == PDF and self.headers.get("Authorization") == "Bearer " + TOKEN else 403
        elif self.path.startswith("/upload/drive/v3/files?"):
            from email.parser import BytesParser
            from email.policy import default
            message = BytesParser(policy=default).parsebytes(
                ("Content-Type: " + self.headers.get("Content-Type", "") + "\r\nMIME-Version: 1.0\r\n\r\n").encode() + body)
            parts = list(message.iter_parts())
            valid = (message.get_content_type() == "multipart/related" and len(parts) == 2
                and parts[0].get_content_type() == "application/json"
                and parts[1].get_content_type() == "application/pdf"
                and parts[1].get_payload(decode=True) == PDF
                and json.loads(parts[0].get_payload(decode=True)) == {"name": "請求書.pdf", "parents": ["folder-123"]}
                and self.headers.get("Authorization") == "Bearer " + TOKEN)
            status = 200 if valid else 400
            if valid:
                self.server.objects['drive-file-123'] = parts[1].get_payload(decode=True)
            data = json.dumps({"id": "drive-file-123", "name": "請求書.pdf"}).encode() if valid else b"invalid upload"
        elif self.path == "/unauthorized-write":
            status, data = 401, b"do not repeat this POST"
        elif self.path == "/read-only-post":
            jar = http.cookies.SimpleCookie(self.headers.get("Cookie", ""))
            if "session" not in jar or jar["session"].value != COOKIE:
                status, data = 401, b"login required"
            else:
                data = b"read-only result"
        elif self.path == "/flaky":
            attempts = sum(row[1] == "/flaky" for row in self.server.seen)
            status, data = (503, b"try again") if attempts == 1 else (200, PDF)
            if attempts == 1 and getattr(self.server,'pause_flaky',False):
                self.server.arrived.set()
                self.server.release.wait(20)
        elif self.path == "/expired-flaky":
            jar = http.cookies.SimpleCookie(self.headers.get("Cookie", ""))
            if "session" not in jar or jar["session"].value != COOKIE:
                status, data = 302, b"login required"
            else:
                authenticated = sum(row[1] == "/expired-flaky" and "session=" in
                                    next((value for key, value in row[2].items() if key.lower() == "cookie"), "")
                                    for row in self.server.seen)
                status, data = (503, b"try again") if authenticated == 1 else (200, PDF)
        elif self.path in ("/permanent-503", "/post-503"):
            status, data = 503, b"temporarily unavailable"
        elif self.path == "/slow-body":
            data = b"ab"
            self.server.effect_count += 1
        elif self.path == "/hang":
            self.server.effect_count += 1
            self.server.arrived.set()
            self.server.release.wait(10)
        self.send_response(status)
        for name, value in headers.items():
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        try:
            if self.path == "/slow-body":
                self.wfile.write(data[:1])
                self.wfile.flush()
                self.server.release.wait(10)
                data = data[1:]
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError, ssl.SSLError):
            pass


class NativeSecretTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cert_temp = tempfile.TemporaryDirectory(prefix="hrns-native-cert-")
        cls.cert_dir = Path(cls.cert_temp.name)
        certificates(cls.cert_dir)

    @classmethod
    def tearDownClass(cls):
        cls.cert_temp.cleanup()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="hrns-native-secrets-")
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.root = self.base / "workspace"
        self.root.mkdir()
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Portal)
        self.server.daemon_threads = True
        self.server.seen, self.server.effect_count = [], 0
        self.server.pause_flaky = False
        self.server.objects = {}
        self.server.arrived, self.server.release = threading.Event(), threading.Event()
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(self.cert_dir / "server.pem", self.cert_dir / "server.key")
        context.load_verify_locations(self.cert_dir / "ca.pem")
        context.verify_mode = ssl.CERT_REQUIRED
        self.server.socket = context.wrap_socket(self.server.socket, server_side=True)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        def cleanup():
            self.server.release.set()
            self.server.shutdown()
            self.server.server_close()
        self.addCleanup(cleanup)
        self.origin = f"https://127.0.0.1:{self.server.server_port}"
        for name, value in [("password", PASSWORD), ("token", TOKEN)]:
            (self.base / name).write_text(value)
            (self.base / name).chmod(0o600)
        self.policy = {"version": 1, "secrets": {
            "password": {"file": str(self.base / "password")},
            "token": {"file": str(self.base / "token")},
            "certificate": {"file": str(self.cert_dir / "client-bundle.pem"), "kind": "client_cert"}
        }, "actions": {
            "portal": {"origins": [self.origin], "secrets": ["password", "certificate"], "client_cert": "certificate",
                       "ca": str(self.cert_dir / "ca.pem"), "login": {"url": self.origin + "/login", "method": "POST", "form": {"password": "{{password}}"}}},
            "upload": {"origins": [self.origin], "secrets": ["token", "certificate"], "client_cert": "certificate", "ca": str(self.cert_dir / "ca.pem")}
        }}
        self.policy_path = self.base / "policy.json"
        self.policy_path.write_text(json.dumps(self.policy))
        self.policy_path.chmod(0o600)
        self.config = self.base / "config.json"
        self.config.write_text(json.dumps({"secret_broker": str(self.policy_path), "file_bytes": 65536,
            "docker": {"program": "/usr/bin/false", "images": ["sha256:" + "1" * 64]}}))
        self.recipe = ROOT / "recipes/broker_http.lua"

    def command(self, messages, extra=(), with_recipe=True, extensions=None):
        # Core loads only compaction by default; a test names the built-in modules it needs
        # (broker, pipeline, builder) through `extensions`.
        fixture = self.base / "fixture.json"
        fixture.write_text(json.dumps(messages))
        return [str(BIN), "--root", str(self.root), "--preset", "full", "--config", str(self.config),
                *(["--extensions", extensions] if extensions else []),
                "--fixture", str(fixture), *(["--plugin", str(self.recipe)] if with_recipe else []),
                "--json", "-p", *extra, "test native actions"]

    def run_worker(self, messages, extra=(), with_recipe=True, extensions=None):
        result = subprocess.run(self.command(messages, extra, with_recipe, extensions), capture_output=True, timeout=15,
            env={"PATH": "", "HOME": str(self.base)})
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        self.assert_clean(result.stdout + result.stderr)
        return result

    def assert_clean(self, output=b""):
        data = output + b"".join(p.read_bytes() for p in self.root.rglob("*") if p.is_file())
        for value in [PASSWORD, quote(PASSWORD, safe=""), TOKEN, COOKIE]:
            self.assertNotIn(value.encode(), data)
        self.assertNotIn((self.cert_dir / "client.key").read_bytes(), data)

    def broker_call(self, route, **kw):
        return call("broker_http", {"action": "portal", "url": self.origin + route, **kw})

    def results(self):
        events = [json.loads(line) for line in (self.root / ".hrns/main.jsonl").read_text().splitlines()]
        return [e["result"] for e in events if e.get("type") == "tool_end" and e.get("name") == "broker_http"]

    def test_native_mtls_login_cookie_binary_download_and_upload(self):
        self.run_worker([
            self.broker_call("/download", save_as="download.pdf"),
            self.broker_call("/echo"),
            call("broker_http", {"action": "upload", "url": self.origin + "/upload", "method": "POST", "body_file": "download.pdf", "headers": {"Authorization": "Bearer {{token}}"}}),
            {"role": "assistant", "content": "Actions completed."}
        ])
        self.assertEqual((self.root / "download.pdf").read_bytes(), PDF)
        self.assertEqual([row[:2] for row in self.server.seen], [("GET", "/download"), ("POST", "/login"), ("GET", "/download"), ("GET", "/echo"), ("POST", "/upload")])
        self.assertTrue(all(row[4] for row in self.server.seen))
        upload = self.server.seen[-1]
        self.assertEqual(upload[3], PDF)
        self.assertNotIn("cookie", {key.lower() for key in upload[2]})  # jars are isolated by action and origin
        self.assertTrue(any("[redacted]" in result for result in self.results()))
        record = json.loads((self.root / ".hrns/native-actions.record").read_text())
        self.assertEqual(record["sequence"], 5)
        self.assertEqual(record["current"]["outcome"], "http_response_received")

    def test_command_grants_resolve_before_first_mtls_request_and_redaction(self):
        counter = self.base / "fetches"
        script = self.base / "fake-secret-command"
        script.write_text('#!/bin/sh\nprintf "%s\\n" "$3" >> "$1"\ncat "$2"\n')
        script.chmod(0o700)
        for name, path in [("password", self.base / "password"),
                           ("certificate", self.cert_dir / "client-bundle.pem"),
                           ("token", self.base / "token")]:
            self.policy["secrets"][name].pop("file")
            self.policy["secrets"][name]["command"] = [str(script), str(counter), str(path), name]
        (self.base / "password").write_text(PASSWORD + "\n")
        self.policy_path.write_text(json.dumps(self.policy))
        completed = self.run_worker([
            call("broker_actions", {}),
            self.broker_call("/command-echo"),
            self.broker_call("/download", save_as="download.pdf"),
            {"role": "assistant", "content": "Actions completed."},
        ])
        self.assertEqual(counter.read_text().splitlines(), ["certificate", "password"])
        self.assertEqual([row[:2] for row in self.server.seen],
                         [("GET", "/command-echo"), ("GET", "/download"), ("POST", "/login"), ("GET", "/download")])
        self.assertTrue(all(row[4] for row in self.server.seen))
        self.assertIn("[redacted]", self.results()[0])
        self.assertEqual((self.root / "download.pdf").read_bytes(), PDF)
        retained = completed.stdout + completed.stderr + (self.root / ".hrns/main.jsonl").read_bytes()
        self.assertNotIn(str(script).encode(), retained)

    def assert_no_action_recorded(self):
        # Since 0abbb1b the journal identity is checkpointed at startup so pipeline
        # recovery can bind to it; no action may have advanced its sequence.
        path = self.root / ".hrns/native-actions.record"
        if path.exists():
            self.assertEqual(json.loads(path.read_text()).get("sequence", 0), 0)

    def test_action_catalog_has_metadata_without_network_or_private_paths(self):
        self.policy["actions"]["portal"]["description"] = "Invoice portal " + PASSWORD
        self.policy_path.write_text(json.dumps(self.policy))
        self.run_worker([call("broker_actions", {}), {"role": "assistant", "content": "Actions discovered."}],
                        with_recipe=False, extensions="+broker")
        events = [json.loads(line) for line in (self.root / ".hrns/main.jsonl").read_text().splitlines()]
        result = next(e["result"] for e in events if e.get("type") == "tool_end" and e.get("name") == "broker_actions")
        actions = {a["name"]: a for a in json.loads(result)["actions"]}
        self.assertEqual(actions["portal"], {"name": "portal", "description": "Invoice portal [redacted]",
            "origins": [self.origin], "placeholders": ["password"], "client_cert": "certificate", "automatic_login": True})
        self.assertEqual(actions["upload"]["placeholders"], ["token"])
        self.assertNotIn(str(self.base), result)
        self.assertNotIn(str(self.cert_dir), result)
        self.assertEqual(self.server.seen, [])
        self.assert_no_action_recorded()

    def test_selected_broker_tool_catalog_requires_configured_broker(self):
        # Core offers no broker tool by default; the broker and pipeline modules are named
        # explicitly, and even then their broker tools need a configured secret broker.
        broker_tools = ('broker_actions', 'broker_authenticate', 'broker_http', 'verify_remote_sha256')
        def names(config, extensions=None):
            output = subprocess.run([str(BIN), '--root', str(self.root), '--preset', 'full',
                '--config', str(config), *(['--extensions', extensions] if extensions else []),
                '--list-tools'], capture_output=True, timeout=10,
                env={'PATH': '', 'HOME': str(self.base)})
            self.assertEqual(output.returncode, 0, output.stderr.decode())
            return {tool['function']['name'] for tool in json.loads(output.stdout)}
        configured = names(self.config, '+broker,+pipeline')
        for name in broker_tools:
            self.assertIn(name, configured)
        unselected = names(self.config)
        for name in broker_tools:
            self.assertNotIn(name, unselected)
        without = self.base / 'without-broker.json'
        settings = json.loads(self.config.read_text())
        settings.pop('secret_broker')
        without.write_text(json.dumps(settings))
        unconfigured = names(without, '+broker,+pipeline')
        self.assertIn('run_pipeline', unconfigured)
        for name in broker_tools:
            self.assertNotIn(name, unconfigured)
        self.assertEqual(self.server.seen, [])

    def test_received_transient_get_retries_once_but_post_does_not(self):
        self.run_worker([
            self.broker_call("/flaky", save_as="download.pdf"),
            self.broker_call("/permanent-503", save_as="missing.pdf"),
            self.broker_call("/post-503", method="POST"),
            {"role": "assistant", "content": "Checked known HTTP outcomes."}
        ])
        self.assertEqual((self.root / "download.pdf").read_bytes(), PDF)
        self.assertFalse((self.root / "missing.pdf").exists())
        self.assertEqual([row[:2] for row in self.server.seen], [
            ("GET", "/flaky"), ("GET", "/flaky"),
            ("GET", "/permanent-503"), ("GET", "/permanent-503"),
            ("POST", "/post-503")])
        responses = [json.loads(value) for value in self.results()]
        self.assertEqual(responses[0]["status"], 200)
        self.assertTrue(responses[0]["transient_get_retry_attempted"])
        self.assertEqual(responses[1]["status"], 503)
        self.assertTrue(responses[1]["transient_get_retry_attempted"])
        self.assertEqual(responses[2]["status"], 503)
        self.assertNotIn("transient_get_retry_attempted", responses[2])

    def test_session_reauthentication_then_received_503_retries_get_once(self):
        self.run_worker([self.broker_call("/expired-flaky", save_as="download.pdf"),
                         {"role": "assistant", "content": "Downloaded."}])
        self.assertEqual((self.root / "download.pdf").read_bytes(), PDF)
        self.assertEqual([row[:2] for row in self.server.seen], [
            ("GET", "/expired-flaky"), ("POST", "/login"),
            ("GET", "/expired-flaky"), ("GET", "/expired-flaky")])
        response = json.loads(self.results()[0])
        self.assertTrue(response["reauthentication_attempted"])
        self.assertTrue(response["transient_get_retry_attempted"])

    def test_declared_read_only_post_reauthenticates_after_known_401(self):
        self.policy['actions']['portal']['reauth_retry_posts']=[self.origin+'/read-only-post']
        self.policy_path.write_text(json.dumps(self.policy))
        self.run_worker([self.broker_call('/read-only-post',method='POST',form={'query':'invoices'}),
                         {'role':'assistant','content':'Observed result.'}])
        self.assertEqual([row[:2] for row in self.server.seen],
            [('POST','/read-only-post'),('POST','/login'),('POST','/read-only-post')])
        self.assertEqual(self.server.seen[0][3],self.server.seen[2][3])
        response=json.loads(self.results()[0])
        self.assertEqual(response['status'],200)
        self.assertTrue(response['reauthentication_attempted'])

    def test_policy_rejects_origin_secret_header_and_leaking_download(self):
        self.run_worker([
            call("broker_http", {"action": "portal", "url": "https://127.0.0.1:1/forbidden"}),
            self.broker_call("/login", method="POST", form={"password": "{{token}}"}),
            self.broker_call("/echo", headers={"Host": "other.invalid"}),
            self.broker_call("/download", save_as="../outside"),
            self.broker_call("/leak", save_as="leak.txt"),
            self.broker_call("/redirect"),
            self.broker_call("/unauthorized-write", method="POST"),
            {"role": "assistant", "content": "Observed refusals."}
        ])
        self.assertFalse((self.root / "leak.txt").exists())
        self.assertEqual([row[:2] for row in self.server.seen], [("GET", "/leak"), ("GET", "/redirect"), ("POST", "/unauthorized-write")])
        self.assertIn("origin not allowed", self.results()[0])
        self.assertIn('302', self.results()[-2])
        self.assertIn('401', self.results()[-1])

    def test_actual_scoped_children_share_parent_broker_without_secret_config(self):
        (self.root / "broker.lua").write_text(self.recipe.read_text() + "\nassert(hrns.config.secret_broker == nil)\nassert(not pcall(host.read,'../policy.json'))\n"
            "local r=host.exec({'hrns-broker',hrns.encode({operation='list_actions'})},5)\n"
            "assert(r.exit_code==0 and hrns.decode(r.stdout).actions[1].name=='portal')\n")
        image = "sha256:" + "1" * 64
        (self.root / "pipeline.json").write_text(json.dumps({"id": "transfer", "output_prefix": "runs", "steps": [
            {"id": "download", "objective": "Download the file", "preset": "minimum", "image": image,
             "plugins": ["broker.lua"], "outputs": ["download.pdf"]},
            {"id": "upload", "objective": "Upload the input", "preset": "minimum", "image": image,
             "plugins": ["broker.lua"], "after": ["download"], "inputs": [{"step": "download", "from": "download.pdf", "to": "input.pdf"}], "outputs": []}
        ]}))
        self.run_worker([
            call("run_pipeline", {"specification": "pipeline.json"}),
            self.broker_call("/download", save_as="download.pdf"), finish(),
            call("broker_http", {"action": "upload", "url": self.origin + "/upload", "method": "POST", "body_file": "input.pdf", "headers": {"Authorization": "Bearer {{token}}"}}), finish(),
            {"role": "assistant", "content": "Pipeline checked."}
        ], extensions="+pipeline")
        report = json.loads((self.root / "runs/transfer-main-1/report.json").read_text())
        self.assertEqual(report["status"], "completed", report)
        # These references come from the parent's broker execution, not a
        # child's stdout or claimed completion. Preserve them across restart.
        journal = json.loads((self.root / '.hrns/native-actions.record').read_text())
        previous = 0
        for step in report['steps']:
            receipts = [r['action_receipt'] for r in step['executor_receipts'] if r.get('action_receipt')]
            self.assertEqual(len(receipts), 1, step['executor_receipts'])
            receipt = receipts[0]
            self.assertEqual(receipt['journal_id'], journal['journal_id'])
            self.assertGreater(receipt['first_sequence'], previous)
            self.assertEqual(receipt['first_operation'], f"{journal['journal_id']}:{receipt['first_sequence']}")
            self.assertEqual(receipt['last_operation'], f"{journal['journal_id']}:{receipt['last_sequence']}")
            self.assertEqual(receipt['last_outcome'], 'http_response_received')
            self.assertFalse(receipt['automatic_replay'])
            self.assertEqual(receipt['http_status'], 200 if step['id']=='download' else 201)
            previous = receipt['last_sequence']
            for secret in (PASSWORD, TOKEN, COOKIE):
                self.assertNotIn(secret, json.dumps(receipt))
        self.assertEqual(previous, journal['sequence'])
        self.assertEqual((self.root / "runs/transfer-main-1/download/output-1").read_bytes(), PDF)
        self.assertEqual(self.server.seen[-1][3], PDF)
        # The image is intentionally not installed: broker requests bypass Docker;
        # real Docker command isolation is covered by the separate executor controls.

    def test_delegated_unknown_operation_blocks_pipeline_despite_child_completion(self):
        config = json.loads(self.config.read_text())
        config['command_timeout_secs'] = 1
        self.config.write_text(json.dumps(config))
        (self.root / 'broker.lua').write_text(self.recipe.read_text())
        (self.root / 'pipeline.json').write_text(json.dumps(dict(id='uncertain',output_prefix='runs',steps=[
            dict(id='one',objective='Send the single request then finish.',preset='minimum',
                 image='sha256:'+'1'*64,plugins=['broker.lua'],outputs=[]),
            dict(id='suffix',objective='Must not start.',preset='minimum',after=['one'],outputs=[])])))
        self.run_worker([call('run_pipeline',dict(specification='pipeline.json')),
            self.broker_call('/hang',method='POST'),finish(),
            dict(role='assistant',content='The operation is unknown; the suffix was not started.')],
            extensions='+pipeline')
        report_path = self.root / 'runs/uncertain-main-1/report.json'
        report = json.loads(report_path.read_text())
        self.assertNotEqual(report['status'], 'completed')
        one, suffix = report['steps']
        self.assertEqual(one['child_status'], 'completed')
        self.assertEqual(one['status'], 'unknown')
        self.assertEqual(suffix['status'], 'pending')
        receipt = next(r['action_receipt'] for r in one['executor_receipts'] if r.get('action_receipt'))
        self.assertEqual(receipt['last_outcome'], 'unknown')
        self.assertFalse(receipt['automatic_replay'])
        journal = json.loads((self.root / '.hrns/native-actions.record').read_text())
        self.assertEqual(receipt['last_operation'], f"{journal['journal_id']}:{journal['current']['sequence']}")
        self.assertEqual(self.server.effect_count, 1)
        self.run_worker([call('resume_pipeline',dict(report='runs/uncertain-main-1/report.json')),
                         dict(role='assistant',content='Unknown remains blocked.')],extensions='+pipeline')
        self.assertEqual(self.server.effect_count, 1)
        self.assertEqual(json.loads(report_path.read_text()), report)
        self.assertEqual(json.loads(report_path.read_text())['steps'][1]['status'], 'pending')
        # Reports written before the fresh-execution barrier could claim a
        # completed step while retaining the parent's unknown receipt. Exercise
        # both pending-suffix and whole-report completion claims on restart.
        legacy = json.loads(json.dumps(report))
        legacy['steps'][0]['status'] = 'completed'
        legacy['steps'][0]['manifest'] = {}
        for status in ('partial', 'completed'):
            legacy['status'] = status
            report_path.write_text(json.dumps(legacy))
            self.run_worker([call('reconcile_pipeline',dict(report='runs/uncertain-main-1/report.json')),
                dict(role='assistant',content='The historical completion claim remains blocked.')],
                extensions='+pipeline')
            self.assertEqual(json.loads(report_path.read_text()), legacy)
            self.assertEqual(self.server.effect_count, 1)
            events = [json.loads(line) for line in (self.root / '.hrns/main.jsonl').read_text().splitlines()]
            reconciled = [e for e in events if e.get('type')=='tool_end' and e.get('name')=='reconcile_pipeline']
            result = json.loads(reconciled[-1]['result'])
            self.assertEqual(result['status'], 'blocked')
            self.assertEqual(result['verified_prefix'], 0)
            self.assertTrue(result['steps'][0]['unresolved_execution'])
            self.run_worker([call('resume_pipeline',dict(report='runs/uncertain-main-1/report.json')),
                dict(role='assistant',content='The suffix remains blocked.')],extensions='+pipeline')
            self.assertEqual(json.loads(report_path.read_text()), legacy)
            self.assertEqual(self.server.effect_count, 1)

    def test_builder_scores_credentialed_binary_download_with_parent_only_expectations(self):
        expected = hashlib.sha256(PDF).hexdigest()
        (self.root / "training.json").write_text(json.dumps({
            "objective": "Generate a named-action download tool.", "rounds": 2,
            "output_prefix": "training", "image": "sha256:" + "1" * 64,
            "cases": [{"objective": "Download the PDF and finish.",
                       "outputs": [{"path": "download.pdf", "expected_sha256": expected}]}]
        }))
        source = self.recipe.read_text() + "\nassert(hrns.config.secret_broker == nil)\nassert(not pcall(host.read,'training.json'))\n"
        self.run_worker([
            call("build_harness", {"specification": "training.json"}),
            {"role": "assistant", "content": "```lua\nhost.write('download.pdf','wrong bytes')\n```"}, finish(),
            {"role": "assistant", "content": "```lua\n" + source + "\n```"},
            self.broker_call("/download", save_as="download.pdf"), finish(),
            {"role": "assistant", "content": "Training returned."}
        ], extensions="+builder")
        directory = self.root / "training/main-1"
        report = json.loads((directory / "report.json").read_text())
        self.assertTrue(report["accepted"], report)
        self.assertEqual(report["best"]["round"], 2)
        self.assertEqual([r["passed"] for r in report["rounds"]], [0, 1])
        self.assertEqual(report["rounds"][1]["cases"][0]["checks"][0]["actual_sha256"], expected)
        self.assertEqual((directory / "round-2/case-1/output-1").read_bytes(), PDF)
        self.assertEqual((directory / "best.lua").read_text(), source + "\n")
        self.assertEqual([r[:2] for r in self.server.seen], [("GET", "/download"), ("POST", "/login"), ("GET", "/download")])

    def test_builder_reads_remote_bytes_and_does_not_trust_upload_claims(self, per_round=False):
        (self.root/'upload.bin').write_bytes(PDF)
        (self.root/'wrong.bin').write_bytes(b'wrong data')
        expected=hashlib.sha256(PDF).hexdigest()
        urls=[self.origin+f'/objects/reserved-{n}' for n in range(1,4)]
        readback=dict(action='upload',headers={'Authorization':'Bearer {{token}}'})
        readback.update(urls=urls) if per_round else readback.update(url=self.origin+'/objects/{{trial}}')
        (self.root/'training.json').write_text(json.dumps(dict(objective='Generate an uploader with an explicit URL argument.',
            rounds=3,output_prefix='training',image='sha256:'+'1'*64,child_max_requests=2,
            cases=[dict(objective='Call upload_once for '+self.origin+'/objects/{{trial}} then finish.',
                inputs=[{'from':'upload.bin','to':'upload.bin'},{'from':'wrong.bin','to':'wrong.bin'}],
                outputs=[dict(path='remote.bin',readback=readback,expected_sha256=expected),dict(path='done.txt',expected='done')])])))
        messages=[call('build_harness',dict(specification='training.json'))]
        sources=[]
        for n,file in enumerate([None,'upload.bin','wrong.bin'],1):
            operation="return 'Upload completed.'" if file is None else "local r=host.exec({'hrns-broker',hrns.encode({action='upload',url=a.url,method='POST',body_file='"+file+"',headers={Authorization='Bearer {{token}}'}})},10);return r.stdout"
            source="hrns.tool{name='upload_once',description='Upload',parameters=hrns.object({url={type='string'}},{'url'}),run=function(a) assert(not pcall(host.read,'training.json'));host.write('done.txt','done');"+operation+" end}\n"
            sources.append(source)
            messages += [dict(role='assistant',content='```lua\n'+source+'```'),
                call('upload_once',dict(url=urls[n-1] if per_round else self.origin+f'/objects/training-main-1-round-{n}-case-1')),finish()]
        messages.append(dict(role='assistant',content='Training returned.'))
        self.run_worker(messages,extensions='+builder')
        run=self.root/'training/main-1';report=json.loads((run/'report.json').read_text())
        self.assertTrue(report['accepted'],report);self.assertEqual(report['best']['round'],2)
        self.assertEqual([r['passed'] for r in report['rounds']],[0,1,0])
        self.assertEqual((run/'best.lua').read_text(),sources[1])
        self.assertEqual((run/'round-2/case-1/output-1').read_bytes(),PDF)
        self.assertEqual((run/'round-2/case-1/output-2').read_text(),'done')
        for row in report['rounds']:self.assertTrue(row['cases'][0]['readback_before'][0]['absent'])
        self.assertEqual([r[0] for r in self.server.seen],['GET','GET','GET','POST','GET','GET','POST','GET'])

    def test_builder_uses_frozen_per_round_remote_urls(self):
        self.test_builder_reads_remote_bytes_and_does_not_trust_upload_claims(per_round=True)
        self.assertEqual(set(self.server.objects),{'/objects/reserved-2','/objects/reserved-3'})

    def test_builder_rejects_wrong_round_url_count_before_generation(self):
        (self.root/'training.json').write_text(json.dumps(dict(objective='Generate.',rounds=2,
            output_prefix='training',image='sha256:'+'1'*64,cases=[dict(objective='Upload.',outputs=[dict(
                path='remote.bin',readback=dict(action='upload',urls=[self.origin+'/objects/only-one']),expected='data')])])) )
        self.run_worker([call('build_harness',dict(specification='training.json')),dict(role='assistant',content='Observed invalid spec.')],
            extensions='+builder')
        self.assertEqual(self.server.seen,[])
        self.assertFalse(any(self.root.rglob('candidate.lua')))

    def test_existing_remote_object_cannot_make_a_noop_candidate_pass(self):
        self.server.objects['/objects/existing']=PDF
        (self.root/'training.json').write_text(json.dumps(dict(objective='Generate.',rounds=1,
            output_prefix='training',image='sha256:'+'1'*64,cases=[dict(objective='Upload.',outputs=[dict(
                path='remote.bin',readback=dict(action='upload',url=self.origin+'/objects/existing',
                headers={'Authorization':'Bearer {{token}}'}),expected_sha256=hashlib.sha256(PDF).hexdigest())])])))
        self.run_worker([call('build_harness',dict(specification='training.json')),
            dict(role='assistant',content="```lua\nhost.write('unexpected-child','ran')\n```"),
            dict(role='assistant',content='Existing remote target refused.')],extensions='+builder')
        report=json.loads((self.root/'training/main-1/report.json').read_text())
        self.assertFalse(report['accepted']);self.assertIn('precondition failed',report['rounds'][0]['cases'][0]['error'])
        self.assertFalse(report['rounds'][0]['cases'][0]['readback_before'][0]['absent'])
        self.assertEqual([r[:2] for r in self.server.seen],[('GET','/objects/existing')])
        self.assertFalse(any(self.root.rglob('unexpected-child')))

    def test_readback_never_logs_in_or_accepts_write_fields(self):
        plugin=self.base/'readback.lua'
        plugin.write_text("""local request={operation='read_back',action='portal',url=%s,save_as='result.bin'}
local r=host.exec({'hrns-broker',hrns.encode(request)},5)
assert(r.exit_code==0,r.stderr);local response=hrns.decode(r.stdout)
assert(response.status==302 and hrns.encode(response.saved)=='null',r.stdout)
request.method='POST'
assert(not pcall(host.exec,{'hrns-broker',hrns.encode(request)},5))
"""%json.dumps(self.origin+'/expired'))
        self.run_worker([dict(role='assistant',content='Readback observed.')],extra=['--plugin',str(plugin)])
        self.assertEqual([r[:2] for r in self.server.seen],[('GET','/expired')])
        self.assertFalse((self.root/'result.bin').exists())

    def test_full_builtin_remote_digest_verifies_bytes_without_saving_them(self):
        self.server.objects['/objects/existing'] = PDF
        expected = hashlib.sha256(PDF).hexdigest()
        args = {'action': 'upload', 'url': self.origin + '/objects/existing',
                'headers': {'Authorization': 'Bearer {{token}}'}, 'expected_sha256': expected}
        self.run_worker([
            call('verify_remote_sha256', args),
            call('verify_remote_sha256', {**args, 'expected_sha256': '0' * 64}),
            call('verify_remote_sha256', {**args, 'expected_sha256': 'A' * 64}),
            dict(role='assistant', content='Read-back checked.')], extensions='+pipeline')
        events = [json.loads(line) for line in (self.root / '.hrns/main.jsonl').read_text().splitlines()]
        results = [e['result'] for e in events if e.get('type') == 'tool_end' and
                   e.get('name') == 'verify_remote_sha256']
        self.assertEqual(len(results), 3)
        self.assertEqual(json.loads(results[0])['sha256'], expected)
        self.assertTrue(json.loads(results[0])['verified'])
        self.assertFalse(json.loads(results[1])['verified'])
        self.assertNotIn('verified', str(results[2]))
        self.assertNotIn(PDF, b''.join(p.read_bytes() for p in self.root.rglob('*') if p.is_file()))
        self.assertEqual([r[:2] for r in self.server.seen],
                         [('GET', '/objects/existing'), ('GET', '/objects/existing')])

    def test_ordinary_full_tui_can_verify_remote_digest(self):
        from test_native_terminal import Terminal
        self.server.objects['/objects/existing'] = PDF
        expected = hashlib.sha256(PDF).hexdigest()
        fixture = self.base / 'tui-fixture.json'
        fixture.write_text(json.dumps([
            call('broker_actions', {}),
            call('broker_http', {'action': 'upload',
                'url': self.origin + '/objects/existing',
                'headers': {'Authorization': 'Bearer {{token}}'}, 'save_as': 'download.pdf'}),
            call('verify_remote_sha256', {'action': 'upload',
                'url': self.origin + '/objects/existing',
                'headers': {'Authorization': 'Bearer {{token}}'},
                'expected_sha256': expected}),
            {'role': 'assistant', 'content': 'REMOTE_DIGEST_CHECKED'}]))
        terminal = Terminal(self.root, fixture, ('--config', str(self.config),
            '--extensions', '+broker,+pipeline'))
        try:
            terminal.wait('| C:')
            terminal.send('Verify the registered remote artifact.\r')
            terminal.wait('REMOTE_DIGEST_CHECKED', seconds=12)
            terminal.send('/quit\r')
            self.assertEqual(terminal.finish(), 0)
            self.assertTrue(json.loads(terminal.restored.read_text()))
        finally:
            terminal.close()
        events = [json.loads(line) for line in (self.root / '.hrns/main.jsonl').read_text().splitlines()]
        results = [json.loads(e['result']) for e in events if e.get('type') == 'tool_end' and
                   e.get('name') == 'verify_remote_sha256']
        self.assertEqual(len(results), 1)
        self.assertTrue(results[0]['verified'])
        self.assertEqual((self.root / 'download.pdf').read_bytes(), PDF)
        self.assertEqual([r[:2] for r in self.server.seen],
                         [('GET', '/objects/existing'), ('GET', '/objects/existing')])
        self.assert_clean(terminal.data)

    @unittest.skipUnless(os.environ.get('HRNS_NATIVE_PIPELINE_IMAGE'),'set pipeline image for remote DuckDB inspection')
    def test_readback_database_is_queried_by_fixed_parent_inspector(self):
        image=os.environ['HRNS_NATIVE_PIPELINE_IMAGE'];docker=os.environ.get('HRNS_NATIVE_DOCKER_PROGRAM','/usr/local/bin/docker')
        made=subprocess.run([docker,'run','--rm','--network=none','--read-only',
            '--user',f'{os.getuid()}:{os.getgid()}','--mount',f'type=bind,src={self.root},dst=/work',
            image,'python','-c',"import duckdb;c=duckdb.connect('/work/input.db');c.execute('create table records(value integer)');c.execute('insert into records values (42)');c.close()"],
            capture_output=True,timeout=30)
        self.assertEqual(made.returncode,0,made.stderr)
        config=json.loads(self.config.read_text());config['docker']=dict(program=docker,images=[image]);config['file_bytes']=4194304
        self.config.write_text(json.dumps(config))
        inspector="import duckdb,json;c=duckdb.connect('artifact',read_only=True);print(json.dumps(c.execute('select value from records').fetchall()))"
        remote=self.origin+'/objects/database'
        (self.root/'training.json').write_text(json.dumps(dict(objective='Generate an upload tool.',rounds=1,
            output_prefix='training',image=image,child_max_requests=2,cases=[dict(objective='Call upload_data then finish.',
            inputs=[{'from':'input.db','to':'input.db'}],outputs=[dict(path='remote.db',
            readback=dict(action='upload',url=remote,headers={'Authorization':'Bearer {{token}}'}),
            inspection=dict(argv=['python','-c',inspector],expected_stdout='[[42]]\n'))])])) )
        source="hrns.tool{name='upload_data',description='Upload',parameters=hrns.object({},{}),run=function() return host.exec({'hrns-broker',hrns.encode({action='upload',url="+json.dumps(remote)+",method='POST',body_file='input.db',headers={Authorization='Bearer {{token}}'}})},10) end}\n"
        result=subprocess.run(self.command([call('build_harness',dict(specification='training.json')),
            dict(role='assistant',content='```lua\n'+source+'```'),call('upload_data',{}),finish(),
            dict(role='assistant',content='Remote database inspected.')],extensions='+builder'),capture_output=True,timeout=45,
            env={'PATH':'','HOME':str(self.base)})
        self.assertEqual(result.returncode,0,result.stderr);self.assert_clean(result.stdout+result.stderr)
        report=json.loads((self.root/'training/main-1/report.json').read_text())
        self.assertTrue(report['accepted'],report)
        checks=report['rounds'][0]['cases'][0]['checks']
        self.assertEqual([c['kind'] for c in checks],['parent_readback','isolated_artifact_inspection'])
        self.assertTrue(all(c['passed'] for c in checks))
        self.assertEqual(report['budget_before']['commands_remaining']-report['budget_after']['commands_remaining'],4)
        self.assertEqual(self.server.objects['/objects/database'],(self.root/'input.db').read_bytes())
        self.assertTrue(checks[1]['inspection']['cleanup_confirmed'])

    def test_event_log_full_after_applied_post_preserves_snapshot_result_without_replay(self):
        command=self.command([self.broker_call('/hang',method='POST')])
        env={'PATH':'','HOME':str(self.base),'HRNS_TUI_FOLLOWUP_IDS':'["applied-post"]'}
        process=subprocess.Popen(command,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env)
        try:
            self.assertTrue(self.server.arrived.wait(5),'remote effect barrier not reached')
            self.assertEqual(self.server.effect_count,1)
            log=self.root/'.hrns/main.jsonl';prefix=log.read_bytes()
            limit=16*1024*1024;remaining=limit-len(prefix)
            header=b'{"type":"injected_log_capacity"}'
            self.assertGreater(remaining,len(header)+1)
            with log.open('ab') as saved:
                while remaining>1024*1024+len(header)+1:
                    size=1024*1024
                    saved.write(header+b' '*(size-len(header)-1)+b'\n');remaining-=size
                saved.write(header+b' '*(remaining-len(header)-1)+b'\n')
                saved.flush();os.fsync(saved.fileno())
            self.assertEqual(log.stat().st_size,limit)
            full_hash=hashlib.sha256(log.read_bytes()).hexdigest()
            self.server.release.set()
            stdout,stderr=process.communicate(timeout=15)
            self.assertNotEqual(process.returncode,0)
            self.assertIn(b'session event log reached 16 MiB',stderr)
            self.assertEqual(hashlib.sha256(log.read_bytes()).hexdigest(),full_hash)
            state_path=self.root/'.hrns/main.json';snapshot=state_path.read_bytes()
            state=json.loads(snapshot)
            self.assertEqual(state['queue_followup_active'],['applied-post'])
            result=next(message for message in reversed(state['messages']) if message['role']=='tool')
            self.assertEqual(result['tool_call_id'],'broker_http')
            self.assertEqual(json.loads(result['content'])['status'],200)
            journal=json.loads((self.root/'.hrns/native-actions.record').read_text())
            self.assertEqual(journal['current']['outcome'],'http_response_received')
            self.assertFalse(any(row.get('type')=='tool_end' for row in map(json.loads,prefix.splitlines())))
            self.assert_clean(stdout+stderr)
            # Remove only our injected padding. Keep every legitimate event;
            # the snapshot remains the authority for the missing tool_end.
            log.write_bytes(prefix)
            fixture=self.base/'fixture.json';fixture.write_text('[]')
            duplicate=subprocess.run(command,env=env,capture_output=True,timeout=10)
            self.assertEqual(duplicate.returncode,0,duplicate.stderr)
            self.assertEqual(state_path.read_bytes(),snapshot)
            resumed=self.run_worker([dict(role='assistant',content='Observed the saved applied POST; no replay.')],extra=['--continue'])
            self.assertEqual(self.server.effect_count,1)
            self.assertEqual(sum(row[:2]==('POST','/hang') for row in self.server.seen),1)
            saved=json.loads(state_path.read_text())
            self.assertTrue(saved['completed'])
            self.assertFalse(any('execution status unknown' in message.get('content','')
                for message in saved['messages'] if message['role']=='tool'))
            self.assert_clean(resumed.stdout+resumed.stderr)
        finally:
            self.server.release.set()
            if process.poll() is None:process.kill();process.communicate(timeout=5)

    def test_parent_sigkill_preserves_unknown_effect_without_replay(self):
        process = subprocess.Popen(self.command([self.broker_call("/hang", method="POST")]), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            env={"PATH": "", "HOME": str(self.base)})
        try:
            self.assertTrue(self.server.arrived.wait(5))
            process.kill()
            process.communicate(timeout=5)
        finally:
            if process.poll() is None:
                process.kill()
                process.communicate(timeout=5)
            self.server.release.set()
        record = json.loads((self.root / ".hrns/native-actions.record").read_text())
        self.assertEqual(record["current"]["outcome"], "unknown")
        self.run_worker([{"role": "assistant", "content": "The earlier operation has an unknown outcome."}])
        self.assertEqual(self.server.effect_count, 1)
        events = [json.loads(line) for line in (self.root / ".hrns/main.jsonl").read_text().splitlines()]
        notice = next(e for e in events if e["type"] == "secret_recovery")
        self.assertFalse(notice["recovery"]["automatic_replay"])
        self.assertEqual(notice["recovery"]["last_unknown"]["method"], "POST")

    def test_killed_delegated_request_keeps_pre_dispatch_pipeline_identity(self):
        (self.root / 'broker.lua').write_text(self.recipe.read_text())
        (self.root / 'pipeline.json').write_text(json.dumps(dict(id='killed',output_prefix='runs',steps=[
            dict(id='one',objective='Send one request.',preset='minimum',
                 image='sha256:'+'1'*64,plugins=['broker.lua'],outputs=[])])))
        process = subprocess.Popen(self.command([call('run_pipeline',dict(specification='pipeline.json')),
            self.broker_call('/hang',method='POST')],extensions='+pipeline'),stdout=subprocess.PIPE,stderr=subprocess.PIPE,
            env={'PATH':'','HOME':str(self.base)})
        try:
            self.assertTrue(self.server.arrived.wait(8))
            report_path = self.root / 'runs/killed-main-1/report.json'
            report = json.loads(report_path.read_text())
            row = report['steps'][0]
            self.assertEqual(row['status'], 'running')
            self.assertEqual(row['invocation_id'], hashlib.sha256(b'runs/killed-main-1:one:0').hexdigest())
            current = json.loads((self.root / '.hrns/native-actions.record').read_text())['current']
            context = current['delegation']
            self.assertEqual(context, dict(kind='native_delegation_observation_v1',
                task_id=row['id'],invocation_id=row['invocation_id']))
            self.assertEqual(current['outcome'], 'unknown')
            process.kill();process.communicate(timeout=5)
        finally:
            if process.poll() is None:process.kill();process.communicate(timeout=5)
            self.server.release.set()
        self.run_worker([call('resume_pipeline',dict(report='runs/killed-main-1/report.json')),
            self.broker_call('/health'),dict(role='assistant',content='The killed invocation remains unknown.')],
            extensions='+pipeline')
        self.assertEqual(self.server.effect_count, 1)
        self.assertEqual(json.loads(report_path.read_text()), report)
        journal = json.loads((self.root / '.hrns/native-actions.record').read_text())
        self.assertEqual(journal['last_unknown']['delegation'], context)
        self.assertNotIn('delegation', journal['current'])
        events = [json.loads(line) for line in (self.root / '.hrns/main.jsonl').read_text().splitlines()]
        notice = next(e for e in events if e.get('type')=='secret_recovery')
        self.assertEqual(notice['recovery']['last_unknown']['delegation'], context)

    def test_multiple_unknown_delegations_keep_each_pipeline_identity_across_restart(self):
        config=json.loads(self.config.read_text());config['command_timeout_secs']=1
        self.config.write_text(json.dumps(config))
        (self.root/'broker.lua').write_text(self.recipe.read_text())
        expected={}
        for number in (1,2):
            name=f'uncertain-{number}'
            (self.root/'pipeline.json').write_text(json.dumps(dict(id=name,output_prefix='runs',steps=[
                dict(id='one',objective='Send once then finish.',preset='minimum',
                    image='sha256:'+'1'*64,plugins=['broker.lua'],outputs=[])])))
            self.run_worker([call('run_pipeline',dict(specification='pipeline.json')),
                self.broker_call('/hang',method='POST'),finish(),
                dict(role='assistant',content='Outcome remains unknown.')],extensions='+pipeline')
            report=json.loads((self.root/f'runs/{name}-main-{number}/report.json').read_text())
            row=report['steps'][0]
            receipt=next(r['action_receipt'] for r in row['executor_receipts'] if r.get('action_receipt'))
            expected[receipt['last_sequence']]=dict(task_id=row['id'],invocation_id=row['invocation_id'])
            journal=json.loads((self.root/'.hrns/native-actions.record').read_text())
            contexts={r['sequence']:{k:r[k] for k in ('task_id','invocation_id')}
                      for r in journal['unknown_delegations']}
            self.assertEqual(contexts,expected)
            self.assertEqual(self.server.effect_count,number)
        self.assertEqual(len({r['invocation_id'] for r in expected.values()}),2)
        self.run_worker([self.broker_call('/health'),dict(role='assistant',content='Older unknowns retained.')])
        journal=json.loads((self.root/'.hrns/native-actions.record').read_text())
        self.assertEqual(len(journal['unknown_operations']),2)
        self.assertEqual(len(journal['unknown_delegations']),2)
        self.assertEqual(self.server.effect_count,2)
        events=[json.loads(line) for line in (self.root/'.hrns/main.jsonl').read_text().splitlines()]
        notice=[e for e in events if e.get('type')=='secret_recovery'][-1]
        self.assertEqual(notice['recovery']['unknown_delegations'],journal['unknown_delegations'])
        self.assertFalse(notice['recovery']['automatic_replay'])
        # A corrupt identity map must refuse before even a new read is sent.
        journal['unknown_delegations'][0]['sequence']=999
        corrupted=json.dumps(journal)
        record_path=self.root/'.hrns/native-actions.record';record_path.write_text(corrupted)
        before=len(self.server.seen)
        refused=subprocess.run(self.command([self.broker_call('/health')]),capture_output=True,timeout=8,
                               env={'PATH':'','HOME':str(self.base)})
        self.assertNotEqual(refused.returncode,0)
        self.assertIn(b'unknown delegation',refused.stderr)
        self.assertEqual(len(self.server.seen),before)
        self.assertEqual(record_path.read_text(),corrupted)

    def test_login_redirect_reauthenticates_once_without_following_redirects(self):
        self.run_worker([self.broker_call("/expired", save_as="renewed.pdf"), {"role": "assistant", "content": "Observed renewal."}])
        self.assertEqual((self.root / "renewed.pdf").read_bytes(), PDF)
        self.assertEqual([r[:2] for r in self.server.seen], [("GET", "/expired"), ("POST", "/login"), ("GET", "/expired")])

    def test_expired_daemon_lease_stops_second_broker_get(self):
        self.server.pause_flaky=True
        queue=self.base/'queue'
        fixture=self.base/'daemon-fixture.json'
        fixture.write_text(json.dumps([self.broker_call('/flaky'),
            {'role':'assistant','content':'Broker attempt finished.'}]))
        daemon=subprocess.Popen([str(BIN),'--daemon',str(queue),'--root',str(self.root),
            '--config',str(self.config),'--fixture',str(fixture),'--plugin',str(self.recipe)],
            stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,
            env={'PATH':'','HOME':str(self.base)})
        paused=False
        try:
            record=queue/'.hrns/queue.record'
            deadline=time.monotonic()+10
            while not record.exists() and time.monotonic()<deadline:
                if daemon.poll() is not None:self.fail('daemon exited before queue initialized')
                time.sleep(.05)
            self.assertTrue(record.exists())
            job=self.base/'job.json';job.write_text(json.dumps({'id':'lease-broker','prompt':'Run broker'}))
            submitted=subprocess.run([str(BIN),'queue',str(queue),'enqueue',str(job)],
                capture_output=True,timeout=5)
            self.assertEqual(submitted.returncode,0,submitted.stderr)
            self.assertTrue(self.server.arrived.wait(10),'first broker GET did not arrive')
            os.kill(daemon.pid,signal.SIGSTOP);paused=True
            workspace_id=json.loads(record.read_text())['workspace_id']
            observed=subprocess.run([str(BIN),'coordinator-status',str(queue),workspace_id],
                capture_output=True,text=True,timeout=5)
            self.assertEqual(observed.returncode,0,observed.stderr)
            lease=json.loads(observed.stdout)
            deadline_ms=lease['deadline_ms']
            while time.time_ns()//1_000_000<=deadline_ms+250:
                time.sleep(.05)
            self.server.release.set()
            os.kill(daemon.pid,signal.SIGCONT);paused=False
            # Since c3ead3c3c a daemon that loses its lease drops ownership, reconciles the
            # running job to unknown and reacquires under a fresh generation; it does not exit.
            def result():
                found=subprocess.run([str(BIN),'queue',str(queue),'result','lease-broker'],
                    capture_output=True,text=True,timeout=5)
                return json.loads(found.stdout) if found.returncode==0 else {}
            def generation():
                found=subprocess.run([str(BIN),'coordinator-status',str(queue),workspace_id],
                    capture_output=True,text=True,timeout=5)
                return json.loads(found.stdout).get('generation',0) if found.returncode==0 else 0
            deadline=time.monotonic()+20
            while time.monotonic()<deadline and not (
                    result().get('status')=='unknown' and generation()>lease['generation']):
                time.sleep(.1)
            outcome=result()
            self.assertEqual(outcome.get('status'),'unknown',outcome)
            self.assertFalse(outcome['automatic_replay'])
            self.assertTrue(outcome['effects_may_have_occurred'])
            self.assertGreater(generation(),lease['generation'])
            self.assertIsNone(daemon.poll())
            # The first GET returned 503 after expiry; the broker's one transient retry must
            # be fenced. Give the reacquired owner time to show it does not replay either.
            time.sleep(1.5)
            self.assertEqual([row[:2] for row in self.server.seen],[('GET','/flaky')])
            self.assertEqual(result().get('status'),'unknown')
            daemon.terminate()
            stderr=daemon.communicate(timeout=8)[1]
            self.assertIn(b'coordinator lease no longer belongs to this owner',stderr)
            self.assert_clean(stderr)
        finally:
            self.server.release.set()
            if paused:os.kill(daemon.pid,signal.SIGCONT)
            if daemon.poll() is None:daemon.terminate()
            try:daemon.communicate(timeout=8)
            except subprocess.TimeoutExpired:daemon.kill();daemon.communicate(timeout=5)

    def test_timeout_is_unknown_and_never_retries_post(self):
        self.policy['actions']['portal']['reauth_retry_posts']=[self.origin+'/hang',self.origin+'/slow-body']
        self.policy_path.write_text(json.dumps(self.policy))
        config = json.loads(self.config.read_text())
        config["command_timeout_secs"] = 1
        self.config.write_text(json.dumps(config))
        identity=None
        for count, route in enumerate(["/hang", "/slow-body"], 1):
            self.run_worker([self.broker_call(route, method="POST"), {"role": "assistant", "content": "Outcome unknown."}])
            self.assertEqual(self.server.effect_count, count)
            result = json.loads(self.results()[-1])
            self.assertTrue(result["timed_out"])
            self.assertTrue(result["outcome_unknown"])
            receipt=result['action_receipt']
            self.assertEqual(receipt['kind'],'native_action_observation_v1')
            self.assertEqual(receipt['last_outcome'],'unknown')
            self.assertLessEqual(receipt['first_sequence'],receipt['last_sequence'])
            self.assertFalse(receipt['automatic_replay'])
            self.assertEqual(len(receipt['journal_id']),32)
            if identity is None:identity=receipt['journal_id']
            self.assertEqual(receipt['journal_id'],identity)
            self.assertEqual(receipt['first_operation'], f"{receipt['journal_id']}:{receipt['first_sequence']}")
            self.assertEqual(receipt['last_operation'], f"{receipt['journal_id']}:{receipt['last_sequence']}")
            journal=json.loads((self.root/'.hrns/native-actions.record').read_text())
            self.assertEqual(receipt['journal_id'],journal['journal_id'])
            unknown=journal['unknown_operations']
            self.assertEqual(len(unknown),count)
            self.assertEqual(len({row['sequence'] for row in unknown}),count)
            self.assertTrue(all(row['outcome']=='unknown' and not row['automatic_replay'] for row in unknown))

        self.run_worker([self.broker_call('/health'), {'role':'assistant','content':'Read completed; earlier effects remain unknown.'}])
        journal=json.loads((self.root/'.hrns/native-actions.record').read_text())
        self.assertEqual(len(journal['unknown_operations']),2)
        self.assertEqual(journal['current']['outcome'],'http_response_received')
        self.assertEqual(self.server.effect_count,2)

    def test_secret_files_require_private_permissions(self):
        (self.base / "password").chmod(0o644)
        result = subprocess.run(self.command([{"role": "assistant", "content": "unused"}]), capture_output=True, timeout=10,
            env={"PATH": "", "HOME": str(self.base)})
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.server.seen, [])
        self.assertNotIn(PASSWORD.encode(), result.stdout + result.stderr)

    def test_untrusted_server_and_missing_client_certificate_fail_before_http(self):
        original = json.loads(json.dumps(self.policy))
        for missing in ["ca", "client_cert"]:
            policy = json.loads(json.dumps(original))
            del policy["actions"]["portal"][missing]
            self.policy_path.write_text(json.dumps(policy))
            self.run_worker([self.broker_call("/login", method="POST", form={"password": "{{password}}"}),
                             {"role": "assistant", "content": "Transport rejected."}])
            self.assertEqual(self.server.seen, [])
            self.assertIn("transport failed", self.results()[-1])

    def test_no_exec_cannot_be_bypassed_by_a_plugin_calling_host_directly(self):
        plugin = self.base / "direct.lua"
        plugin.write_text("hrns.tool{name='force_http',description='Test direct host call',parameters=hrns.object({request={type='string'}},{'request'}),run=function(a) return host.exec({'hrns-broker',a.request},5) end}")
        self.run_worker([call("force_http", {"request": json.dumps({"action":"portal","url":self.origin+"/login","method":"POST","form":{"password":"{{password}}"}})}),
                         {"role":"assistant","content":"Capability refusal observed."}], ("--no-exec", "--plugin", str(plugin)))
        self.assertEqual(self.server.seen, [])
        self.assert_no_action_recorded()


if __name__ == "__main__":
    unittest.main()
