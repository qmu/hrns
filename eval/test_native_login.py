"""Loopback login denial tests with synthetic accounts; no upstream calls."""
import json
import os
from pathlib import Path
import select
import socket
import subprocess
import tempfile
import unittest
from urllib.parse import urlsplit, parse_qs, urlencode


@unittest.skipUnless(os.environ.get("HRNS_NATIVE_OAUTH_BINARY"), "native OAuth binary required")
class NativeLoginTests(unittest.TestCase):
    def stop(self, process):
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=7)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=3)
                self.fail("login did not stop")
        process.stdout.close()
        process.stderr.close()

    def start(self, directory):
        process = subprocess.Popen([os.environ["HRNS_NATIVE_OAUTH_BINARY"], "login", "--auth-dir", str(directory)],
            env={"PATH": os.defpath}, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.addCleanup(self.stop, process)
        self.assertTrue(select.select([process.stdout], [], [], 5)[0])
        self.assertEqual(process.stdout.readline(), b"Continue with ChatGPT (hrns):\n")
        url = process.stdout.readline().decode().strip()
        parsed = urlsplit(url)
        self.assertEqual(parsed.scheme, "https")
        self.assertEqual(parsed.netloc, "auth.openai.com")
        self.assertEqual(parsed.path, "/api/accounts/authorize")
        params = parse_qs(parsed.query, strict_parsing=True)
        self.assertTrue(all(len(v) == 1 for v in params.values()))
        self.assertNotIn("id_token_hint", params)
        self.assertEqual(params["code_challenge_method"], ["S256"])
        self.assertEqual(len(params["code_challenge"][0]), 43)
        redirect = urlsplit(params["redirect_uri"][0])
        self.assertEqual(redirect.hostname, "127.0.0.1")
        self.assertEqual(redirect.path, "/auth/callback")
        return process, params, redirect, url

    def request(self, redirect, query, host=None, extra=""):
        with socket.create_connection(("127.0.0.1", redirect.port), timeout=3) as connection:
            connection.sendall((f"GET /auth/callback?{query} HTTP/1.1\r\nHost: {host or redirect.netloc}\r\n{extra}\r\n").encode())
            data = b""
            while True:
                part = connection.recv(4096)
                if not part:
                    break
                data += part
                self.assertLessEqual(len(data), 8192)
            return data

    def test_invalid_callbacks_do_not_end_attempt_then_bound_denial_closes_listener(self):
        with tempfile.TemporaryDirectory(prefix="hrns-login-") as temporary:
            directory = Path(temporary)
            process, params, redirect, url = self.start(directory)
            self.assertEqual(params["client_id"], ["dynamic_agent_client"])
            self.assertEqual(params["agent_name_hint"], ["hrns"])
            state = params["state"][0]
            good = urlencode({"state": state, "code": "DO_NOT_LOG_CODE", "client_id": "issued-fixture"})
            for query, host, extra in [(good.replace(state, "wrong"), None, ""),
                                       (good, "evil.invalid", ""),
                                       (good + "&code=duplicate", None, ""),
                                       (good, None, "Host: duplicate\r\n"),
                                       (good, None, "Transfer-Encoding: chunked\r\n")]:
                self.assertTrue(self.request(redirect, query, host, extra).startswith(b"HTTP/1.1 400"))
                self.assertIsNone(process.poll())
                self.assertFalse((directory / "account.json").exists())
            response = self.request(redirect, urlencode({"state": state, "error": "access_denied"}))
            self.assertTrue(response.startswith(b"HTTP/1.1 400"))
            self.assertNotEqual(process.wait(timeout=5), 0)
            self.assertNotIn(b"DO_NOT_LOG_CODE", process.stdout.read() + process.stderr.read())
            self.assertFalse((directory / "account.json").exists())
            with self.assertRaises(OSError):
                socket.create_connection(("127.0.0.1", redirect.port), timeout=1)

    def test_returning_account_and_host_are_preserved_on_denial(self):
        with tempfile.TemporaryDirectory(prefix="hrns-login-") as temporary:
            directory = Path(temporary)
            directory.chmod(0o700)
            account = directory / "account.json"
            account.write_text(json.dumps({"client_id": "issued-fixture", "subject": "saved-account",
                                          "id_token": "SECRET_ID_TOKEN_CANARY"}))
            account.chmod(0o600)
            original = account.read_bytes()
            host = directory / "host.json"
            host.write_text(json.dumps({"id": "urn:uuid:11111111-1111-4111-8111-111111111111"}))
            host.chmod(0o600)
            original_host = host.read_bytes()
            process, params, redirect, url = self.start(directory)
            self.assertEqual(params["client_id"], ["issued-fixture"])
            self.assertNotIn("agent_name_hint", params)
            self.assertNotIn("SECRET_ID_TOKEN_CANARY", url)
            self.assertEqual(params["ext_agent_host_id"], [json.loads(original_host)["id"]])
            self.request(redirect, urlencode({"state": params["state"][0], "error": "access_denied"}))
            self.assertNotEqual(process.wait(timeout=5), 0)
            self.assertEqual(account.read_bytes(), original)
            self.assertEqual(host.read_bytes(), original_host)
            self.assertNotIn(b"SECRET_ID_TOKEN_CANARY", process.stdout.read() + process.stderr.read())

    def test_fragmented_callback_headers_wait_then_process_bound_denial(self):
        with tempfile.TemporaryDirectory(prefix="hrns-login-") as temporary:
            directory = Path(temporary)
            process, params, redirect, _ = self.start(directory)
            query = urlencode({"state": params["state"][0], "error": "access_denied"})
            with socket.create_connection(("127.0.0.1", redirect.port), timeout=3) as connection:
                connection.sendall(f"GET /auth/callback?{query} HTTP/1.1\r\n".encode())
                connection.settimeout(0.1)
                with self.assertRaises(socket.timeout):
                    connection.recv(1)
                connection.settimeout(3)
                connection.sendall(f"Host: {redirect.netloc}\r\n\r\n".encode())
                self.assertTrue(connection.recv(4096).startswith(b"HTTP/1.1 400"))
            self.assertNotEqual(process.wait(timeout=5), 0)
            self.assertFalse((directory / "account.json").exists())


if __name__ == "__main__":
    unittest.main()
