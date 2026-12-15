"""Offline native Web acceptance. Python is the test driver, never the product server."""
import copy
from contextlib import closing
import hashlib
import http.client
import http.server
import json
import sys
import os
import re
from pathlib import Path
import select
import signal
import shutil
import socket
import ssl
import subprocess
import tempfile
import threading
import time
import unittest
from urllib.parse import urlsplit, parse_qs
from weakref import WeakSet

ROOT = Path(__file__).resolve().parents[1]
BIN = Path(os.environ.get("HRNS_WEB_BIN", ROOT / "target/debug/hrns"))



class EmbeddedWebPageTests(unittest.TestCase):
    def test_embedded_page_matches_fresh_build(self):
        node = shutil.which("node")
        ui = ROOT / "ui"
        if not node:
            self.skipTest("Node is unavailable")
        if not (ui / "node_modules").is_dir():
            self.skipTest("ui/node_modules is unavailable")
        with tempfile.TemporaryDirectory(prefix="hrns-ui-build-") as tmp:
            fresh = Path(tmp) / "index.html"
            subprocess.run([node, str(ui / "build.mjs"), str(fresh)], cwd=ui, check=True)
            expected = (ui / "index.html").read_bytes()
            actual = fresh.read_bytes()
            self.assertTrue(expected == actual, "ui/index.html differs from a fresh build")
            self.assertLessEqual(len(actual), 256 * 1024)


    def test_embedded_page_uses_plggstrap_kit_css(self):
        ui = ROOT / "ui"
        page = (ui / "index.html").read_text()
        # The stylesheets travel gzip-compressed with the scripts.
        import base64, gzip, re
        payload = re.search(r'atob\("([A-Za-z0-9+/=]+)"\)', page).group(1)
        page = json.loads(gzip.decompress(base64.b64decode(payload)))[-1]
        self.assertIn(".pm-shell{", page)
        self.assertIn(".pm-btn{", page)
        self.assertNotRegex((ui / "src/page.html").read_text(), r"--pm-[\w-]+\s*:")
        self.assertFalse((ui / "src/workspace.css").exists())

    def test_embedded_page_stores_the_session_and_shows_status_in_invocation_bar(self):
        page = (ROOT / "ui" / "index.html").read_text()
        self.assertNotIn('id="session-panel"', page)
        sidebar = page.split('id="sidebar"', 1)[1].split('id="view-flow"', 1)[0]
        header = page.split('id="mobile-bar"', 1)[1].split("</header>", 1)[0]
        self.assertIn('id="scheme-toggle"', header)
        self.assertNotIn('id="status"', sidebar)
        bar = page.split('id="invocation-bar"', 1)[1].split("</footer>", 1)[0]
        self.assertIn('id="status"', bar)
        workspace, storage = page.split('id="trail-storage" hidden', 1)
        conversation = storage.split('id="view-session"', 1)[1].split("</main>", 1)[0]
        conversation = 'id="view-session"' + conversation
        for element_id in ("view-session", "gauge", "run-error", "followup-error", "log",
                           "f", "prompt", "stop"):
            with self.subTest(element=element_id):
                marker = f'id="{element_id}"'
                self.assertNotIn(marker, workspace)
                self.assertIn(marker, conversation)


def call(name, args):
    return {"choices": [{"message": {"role": "assistant", "tool_calls": [{
        "id": name, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}
    }]}, "finish_reason": "tool_calls"}], "usage": {"total_tokens": 7}}


def finish(paths=()):
    return call("finish", {"status": "completed", "reason_code": "observed", "summary": "Observed result.",
                           "handoff": "Inspect saved files.", "changed_paths": list(paths)})


FLOW = {"version": 1, "start": "work", "states": {"work": {
    "tools": ["write", "exec"], "note": "Preserve ]==] 日本語 exactly"
}}, "transitions": []}


def user_mcp_config(home):
    path = Path(home) / ".hrns" / "mcp.json"
    path.parent.mkdir(mode=0o700, exist_ok=True)
    return path


def approve_workspace_mcp(home, root, name, *, binary=BIN):
    env = {"HOME": str(Path(home).resolve()), "PATH": "/usr/bin:/bin"}
    target = ["mcp", name, "--root", str(root)]
    shown = subprocess.run([str(binary), "approvals", "show", *target, "--json"],
                           env=env, capture_output=True, text=True, check=True, timeout=20)
    digest = json.loads(shown.stdout)["binding_sha256"]
    approved = subprocess.run([str(binary), "approvals", "approve", *target, "--yes", digest],
                              env=env, capture_output=True, text=True, timeout=20)
    if approved.returncode != 0:
        raise AssertionError(f"approval failed: {approved.stderr.strip()}")


class Server:
    def __init__(self, directory, messages=None, extra=(), binary=None, home=None, path="", locale=None):
        self.directory = Path(directory)
        self.home = Path(home or directory)
        self.root = self.directory / "workspace"
        self.root.mkdir(exist_ok=True)
        args = [str(binary or BIN), "--web", "--root", str(self.root)]
        if messages is not None:
            self.fixture = self.directory / "fixture.json"
            self.fixture.write_text(json.dumps(messages))
            args += ["--fixture", str(self.fixture)]
        self.errors = open(self.directory / "web.stderr", "wb")
        read_fd, write_fd = os.pipe()
        try:
            try:
                env = {"HOME": str(home or self.directory), "PATH": path, "TMPDIR": str(self.directory)}
                if locale is not None:
                    env["LANG"] = locale
                self.process = subprocess.Popen([*args, *extra, "--web-link-fd", str(write_fd)],
                    stdout=subprocess.PIPE, stderr=self.errors, pass_fds=(write_fd,), env=env)
            finally:
                os.close(write_fd)
            if not select.select([read_fd], [], [], 10)[0]:
                self.close()
                raise AssertionError("native server did not publish its Web links")
            raw_links = os.read(read_fd, 512)
            if not raw_links:
                # The child closes the descriptor while unwinding, before main prints its error.
                try:
                    self.process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    pass
                self.close()
                raise AssertionError((self.directory / "web.stderr").read_text())
            links = json.loads(raw_links)
        finally:
            os.close(read_fd)
        line = self.process.stdout.readline().decode()
        if not line.startswith("hrns UI: "):
            self.close()
            raise AssertionError("native server did not publish its address")
        self.url = urlsplit(line.removeprefix("hrns UI: ").strip())
        self.entry = self.entry_key(links["local"])
        self.external_link = links["external"]
        self.pages = WeakSet()
        try:
            self.token = self.exchange(self.entry)
        except Exception:
            self.close()
            raise

    @staticmethod
    def entry_key(link):
        return parse_qs(urlsplit(link).fragment)["hrns"][0]

    def exchange(self, key, address=None):
        address = address or self.url
        code, value, _ = self.request("/api/auth/exchange", {"key": key},
            headers={"Host": address.netloc, "Origin": f"{address.scheme}://{address.netloc}"}, token="")
        if code != 200:
            raise AssertionError(f"Web link exchange returned HTTP {code}")
        return value["bearer"]

    def open_ui(self, page, address=None):
        address = address or self.url.geturl()
        if page not in self.pages:
            fragment = urlsplit(self.api("/api/auth/link", {})["url"]).fragment
            try:
                page.goto(address + "#" + fragment)
                page.wait_for_function("!location.hash")
            except Exception:
                raise AssertionError("browser did not consume its private Web link") from None
            self.pages.add(page)
        else:
            page.goto(address)

    def request(self, path, body=None, headers=None, token=None, raw=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.url.port, timeout=10)
        data = json.dumps(body).encode() if body is not None else raw
        hdr = {"Content-Type": "application/json"}
        if data is not None:
            hdr["Origin"] = f"{self.url.scheme}://{self.url.netloc}"
        token = self.token if token is None else token
        if token:
            hdr["Authorization"] = "Bearer " + token
        hdr.update(headers or {})
        conn.request("POST" if data is not None else "GET", path, body=data, headers=hdr)
        response = conn.getresponse()
        data = response.read()
        kind = response.getheader("Content-Type", "")
        result = (response.status, json.loads(data) if "json" in kind else data, dict(response.getheaders()))
        conn.close()
        return result

    def api(self, path, body=None):
        code, value, _ = self.request(path, body)
        if code != 200:
            raise AssertionError((code, value))
        return value

    def wait_for_ask(self):
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            ask = self.api("/api/sessions")["status"].get("ask")
            if ask:
                return ask
            time.sleep(.03)
        raise AssertionError("workspace approval was not presented")

    def answer_approval(self, ask, choice):
        return self.api("/api/ask", {"number": ask["number"], "choice": choice,
                                    "binding_sha256": ask["binding_sha256"]})

    def done(self):
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline:
            status = self.api("/api/sessions")["status"]
            if not status["active"]:
                return status
            time.sleep(0.03)
        raise AssertionError("worker did not finish")

    def close(self):
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=9)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
                raise AssertionError("server failed to stop")
        self.process.stdout.close()
        self.errors.close()


def stop_test_queue_parent(pid):
    """Wait for the owned daemon to finish writing before removing its directory."""
    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return
        time.sleep(.05)
    raise AssertionError("test queue parent did not stop")


class McpOAuthConcurrencyTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="hrns-mcp-concurrency-")))
        self.tokens = self.home / ".hrns" / "mcp-oauth"
        self.gate = self.home / "refresh"
        self.gate.mkdir()
        self.env = {"HOME": str(self.home), "PATH": "/usr/bin:/bin", "TMPDIR": str(self.home)}
        remote = self.start([sys.executable, str(Path(__file__).parent / "fixtures" / "mcp_oauth_server.py")],
                            self.env | {"HRNS_FIXTURE_REFRESH_DIR": str(self.gate)})
        self.url = f"http://127.0.0.1:{int(self.read_line(remote))}/mcp"

    def start(self, args, env):
        process = subprocess.Popen(args, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.addCleanup(self.stop, process)
        return process

    @staticmethod
    def stop(process):
        if process.poll() is None:
            process.kill()
        process.communicate(timeout=5)

    def read_line(self, process):
        # Binary pipes without buffering across lines keep select reliable.
        line = bytearray()
        deadline = time.monotonic() + 15
        while not line.endswith(b"\n"):
            ready, _, _ = select.select([process.stdout], [], [], max(0, deadline - time.monotonic()))
            self.assertTrue(ready, "timed out waiting for OAuth prompt")
            byte = os.read(process.stdout.fileno(), 1)
            self.assertTrue(byte, "OAuth process closed its output")
            line.extend(byte)
        return line.decode().strip()

    def workspace(self, name):
        root = self.home / name
        root.mkdir()
        (root / ".mcp.json").write_text(json.dumps({"mcpServers": {
            "remote": {"type": "http", "url": self.url}}}))
        approve_workspace_mcp(self.home, root, "remote")
        return root

    def begin_login(self, root, account, name="remote"):
        from urllib.parse import parse_qsl, urlencode
        process = self.start([str(BIN), "mcp", "login", name, "--root", str(root), "--no-browser"], self.env)
        self.assertIn(f"Sign in to MCP server {name}", self.read_line(process))
        address = urlsplit(self.read_line(process))
        query = parse_qsl(address.query) + [("fixture_account", account)]
        return process, address._replace(query=urlencode(query)).geturl()

    @staticmethod
    def finish_login(login):
        import urllib.request
        process, address = login
        with urllib.request.urlopen(address, timeout=10):
            pass
        output, errors = process.communicate(timeout=15)
        return process.returncode, (output + errors).decode()

    def logout(self, root):
        result = subprocess.run([str(BIN), "mcp", "logout", "remote", "--root", str(root)],
                                env=self.env, capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr.decode())

    def test_oauth_logout_supersedes_pending_login(self):
        root = self.workspace("work")
        pending = self.begin_login(root, "work")
        self.logout(root)
        status, message = self.finish_login(pending)
        self.assertNotEqual(status, 0, message)
        self.assertEqual(list(self.tokens.glob("*.json")), [])

    def test_oauth_new_login_supersedes_earlier_login(self):
        root = self.workspace("work")
        earlier = self.begin_login(root, "work")
        later = self.begin_login(root, "oss")
        status, message = self.finish_login(later)
        self.assertEqual(status, 0, message)
        status, message = self.finish_login(earlier)
        self.assertNotEqual(status, 0, message)
        (saved,) = self.tokens.glob("*.json")
        self.assertEqual(json.loads(saved.read_text())["account_label"], "Oss")

    def test_oauth_refresh_serializes_per_entry(self):
        # Two independent CLI roots can select the same user-level sign-in.
        work, second_work, oss = (self.home / name for name in ("work", "second-work", "oss"))
        for root, disabled in ((work, "oss"), (second_work, "oss"), (oss, "work")):
            root.mkdir()
            (root / ".mcp.json").write_text(json.dumps({"mcpServers": {disabled: {"disabled": True}}}))
        self.tokens.parent.mkdir(mode=0o700)
        (self.tokens.parent / "mcp.json").write_text(json.dumps({"mcpServers": {
            name: {"type": "http", "url": self.url} for name in ("work", "oss")}}))
        for root in (work, oss):
            status, message = self.finish_login(self.begin_login(root, root.name, name=root.name))
            self.assertEqual(status, 0, message)
        for path in self.tokens.glob("*.json"):
            record = json.loads(path.read_text())
            record["expires_at"] = 1
            path.write_text(json.dumps(record))

        def call(root, account, session):
            fixture = root / "fixture.json"
            fixture.write_text(json.dumps([
                {"role": "assistant", "content": None, "tool_calls": [{"id": "who", "type": "function",
                    "function": {"name": f"mcp__{account}__whoami", "arguments": "{}"}}]},
                {"role": "assistant", "content": "Done."}]))
            return self.start([str(BIN), "-p", "Who am I?", "--root", str(root), "--fixture", str(fixture),
                               "--access", "full", "--extensions", "+mcp_servers", "--session", session,
                               "--json"], self.env)

        def check_call(process, account):
            output, errors = process.communicate(timeout=10)
            self.assertEqual(process.returncode, 0, errors.decode())
            self.assertIn(f"workspace {account}", output.decode(), errors.decode())

        first = call(work, "work", "first")
        work_log = self.gate / "work"
        deadline = time.monotonic() + 10
        while not work_log.exists():
            self.assertLess(time.monotonic(), deadline, "first refresh did not reach the server")
            time.sleep(0.01)
        second = call(second_work, "work", "second")
        try:
            check_call(call(oss, "oss", "independent"), "oss")
            deadline = time.monotonic() + 1
            while time.monotonic() < deadline and len(work_log.read_text().splitlines()) < 2:
                time.sleep(0.01)
            self.assertEqual(work_log.read_text().splitlines(), ["refresh"])
        finally:
            (self.gate / "release").touch()
        check_call(first, "work")
        check_call(second, "work")
        self.assertEqual(work_log.read_text().splitlines(), ["refresh"])
        self.assertEqual((self.gate / "oss").read_text().splitlines(), ["refresh"])


class NativeWebTests(unittest.TestCase):
    def test_approval_management_requires_the_target_session_and_live_lease(self):
        with tempfile.TemporaryDirectory() as tmp:
            flags = ("--access", "full", "--extensions", "+mcp_servers")
            with closing(Server(tmp, [], flags)) as owner:
                (owner.root / ".mcp.json").write_text(json.dumps({"mcpServers": {"alpha": {
                    "command": "hrns", "args": ["mcp", "--root", "."], "tools": ["list"]}}}))
                owner.api("/api/mcp/refresh", {"session": "main"})
                owner.answer_approval(owner.wait_for_ask(), "session")
                owner.done()
                record, = owner.api("/api/approvals?session=main")["records"]
                revoke = {"session": "main", "record_id": record["record_id"]}
                self.assertNotEqual(owner.request("/api/approvals")[0], 200)
                self.assertNotEqual(owner.request("/api/approvals/revoke", {"record_id": record["record_id"]})[0], 200)
                self.assertEqual(owner.api("/api/approvals?session=other")["records"], [])
                self.assertNotEqual(owner.request("/api/approvals/revoke", dict(revoke, session="other"))[0], 200)
                with closing(Server(tmp, [], flags)) as other:
                    other.api("/api/mcp/refresh", {"session": "main"})
                    other.answer_approval(other.wait_for_ask(), "deny")
                    other.done()
                    self.assertEqual(other.api("/api/approvals?session=main")["records"], [])
                    self.assertNotEqual(other.request("/api/approvals/revoke", revoke)[0], 200)
                self.assertEqual(owner.api("/api/approvals?session=main")["records"], [record])
                owner.api("/api/approvals/revoke", revoke)
                self.assertEqual(owner.api("/api/approvals?session=main")["records"], [])

    def test_read_only_approval_management_preserves_persistent_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            with closing(Server(tmp, [], ("--read-only",))) as reader:
                (reader.root / ".mcp.json").write_text(json.dumps({"mcpServers": {"alpha": {
                    "command": "hrns", "args": ["mcp", "--root", "."], "tools": ["list"]}}}))
                approve_workspace_mcp(tmp, reader.root, "alpha")
                path = "/api/approvals?session=main"
                record, = reader.api(path)["records"]
                records = Path(tmp) / ".local/share/hrns/approvals/records.json"
                before = records.read_bytes()
                revoke = {"session": "main", "record_id": record["record_id"]}
                status, response, _ = reader.request("/api/approvals/revoke", revoke)
                self.assertNotEqual(status, 200)
                self.assertIn("読み取り専用", response["error"])
                self.assertEqual(records.read_bytes(), before)
                self.assertEqual(reader.api(path)["records"], [record])
            with closing(Server(tmp, [])) as writer:
                self.assertEqual(writer.api("/api/approvals?session=other")["records"], [record])
                writer.api("/api/approvals/revoke", revoke)
                self.assertEqual(writer.api(path)["records"], [])

    def test_mcp_refresh_view_rechecks_external_revoke_and_configuration_changes(self):
        for change in ("revoke", "config"):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as tmp:
                with closing(Server(tmp, [], ("--access", "full", "--extensions", "+mcp_servers"))) as server:
                    config = server.root / ".mcp.json"

                    def write_config(tool):
                        config.write_text(json.dumps({"mcpServers": {"alpha": {
                            "command": "hrns", "args": ["mcp", "--root", "."], "tools": [tool]}}}))

                    write_config("list")
                    server.api("/api/mcp/refresh", {"session": "main"})
                    ask = server.wait_for_ask()
                    server.answer_approval(ask, "persistent")
                    server.done()
                    path = "/api/conversation-view?type=mcp&session=main"
                    before, = server.api(path)["servers"]
                    self.assertEqual(before["state"], "ready_cached")
                    self.assertGreater(before["model_tools"], 0)
                    self.assertIn(ask["binding_sha256"], json.dumps(before["approval"]))
                    if change == "revoke":
                        record, = server.api("/api/approvals?session=main")["records"]
                        subprocess.run([str(BIN), "approvals", "revoke", record["record_id"],
                                        "--root", str(server.root)],
                                       env={"HOME": tmp, "PATH": "/usr/bin:/bin"},
                                       capture_output=True, check=True, timeout=20)
                    else:
                        write_config("read")
                    after, = server.api(path)["servers"]
                    self.assertNotEqual(after["approval"], before["approval"])
                    if change == "config":
                        self.assertNotIn(ask["binding_sha256"], json.dumps(after["approval"]))
                    self.assertEqual(after["state"], "undiscovered")
                    self.assertIsNone(after["model_tools"])

    def test_workspace_mcp_approval_decisions(self):
        for choice in ("session", "persistent", "deny", "changed"):
            with self.subTest(choice=choice), tempfile.TemporaryDirectory() as tmp:
                server = Server(tmp, [{"role": "assistant", "content": "Ready."}],
                                ("--access", "full", "--extensions", "+mcp_servers"))
                try:
                    config = server.root / ".mcp.json"
                    def write_config(tool):
                        config.write_text(json.dumps({"mcpServers": {"workspace": {
                            "command": "hrns", "args": ["mcp", "--root", "."], "tools": [tool]}}}))
                    write_config("list")
                    server.api("/api/mcp/refresh", {"session": "main"})
                    ask = server.wait_for_ask()
                    self.assertRegex(ask["binding_sha256"], r"^[a-f0-9]{64}$")
                    self.assertEqual(ask["subject_kind"], "workspace_mcp_server")
                    answer = {"number": ask["number"], "binding_sha256": ask["binding_sha256"],
                              "choice": "persistent" if choice == "changed" else choice}
                    self.assertNotEqual(server.request("/api/ask", answer, token="")[0], 200)
                    self.assertNotEqual(server.request("/api/ask", answer,
                                                      headers={"Origin": "https://example.invalid"})[0], 200)
                    self.assertNotEqual(server.request("/api/ask", dict(answer, binding_sha256="0"*64))[0], 200)
                    if choice == "changed":
                        write_config("read")
                        self.assertNotEqual(server.request("/api/ask", answer)[0], 200)
                    else:
                        server.api("/api/ask", answer)
                    server.done()
                    rows = server.api("/api/approvals?session=main")["records"]
                    self.assertEqual([row["scope"]["kind"] for row in rows],
                                     [choice] if choice in ("session", "persistent") else [])
                    if rows:
                        server.api("/api/approvals/revoke", {"session": "main", "record_id": rows[0]["record_id"]})
                        self.assertEqual(server.api("/api/approvals?session=main")["records"], [])
                finally:
                    server.close()

    def test_mcp_skill_cli_inspect_approve_and_revoke(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            root.mkdir()
            fixture = ROOT / "eval/fixtures/mcp_skills_server.py"
            user_mcp_config(tmp).write_text(json.dumps({"mcpServers": {"fixture": {
                "command": sys.executable, "args": [str(fixture), "--scratch", tmp],
            }}}))
            env = dict(os.environ, HOME=tmp, TMPDIR=tmp)

            def approvals(action, *args, child=False):
                child_env = dict(env, HRNS_IN_COMMAND="1") if child else env
                return subprocess.run([str(BIN), "approvals", action, *args,
                                       "--root", str(root), "--json"],
                                      env=child_env, capture_output=True, text=True, timeout=20)

            target = ("skill", "fixture", "skill://hidden/audit/SKILL.md")
            inspect = approvals("inspect", *target)
            self.assertEqual(inspect.returncode, 0, inspect.stderr)
            digest = json.loads(inspect.stdout)["binding_sha256"]
            self.assertNotEqual(approvals("approve", *target, "--yes", "0"*64).returncode, 0)
            self.assertNotEqual(approvals("approve", *target, "--yes", digest, child=True).returncode, 0)
            approved = approvals("approve", *target, "--yes", digest)
            self.assertEqual(approved.returncode, 0, approved.stderr)
            record, = json.loads(approvals("list").stdout)
            self.assertEqual(record["binding_sha256"], digest)
            self.assertEqual(approvals("revoke", record["record_id"]).returncode, 0)
            self.assertEqual(json.loads(approvals("list").stdout), [])
            self.assertNotIn('"resources/read"', (Path(tmp) / "requests.jsonl").read_text())

    def test_mcp_skill_approval_displays_manifest_and_controls_activation(self):
        for choice in ("session", "persistent", "deny", "changed"):
            with self.subTest(choice=choice), tempfile.TemporaryDirectory() as tmp:
                fixture = ROOT / "eval/fixtures/mcp_skills_server.py"
                user_mcp_config(tmp).write_text(json.dumps({"mcpServers": {"fixture": {
                    "command": sys.executable,
                    "args": [str(fixture), "--scratch", tmp, "--scale-skills", "1"],
                }}}))
                with closing(Server(tmp, [{"role": "assistant", "content": "Observed."}],
                                    ("--access", "full", "--extensions", "+mcp_servers,+skills"))) as server:
                    server.api("/api/input", {"session": "main", "text": "/skill fixture:skill-0 Observe this skill."})
                    ask = server.wait_for_ask()
                    self.assertEqual(ask["subject_kind"], "mcp_skill")
                    self.assertRegex(ask["binding_sha256"], r"^[a-f0-9]{64}$")
                    fields = dict(ask["summary"]["fields"])
                    self.assertEqual(fields["サーバー"], "fixture")
                    self.assertRegex(fields["SKILL.md"], r"^\d+ bytes · SHA-256 [a-f0-9]{64}$")
                    log = Path(tmp) / "requests.jsonl"
                    self.assertNotIn('"resources/read"', log.read_text())
                    if choice == "changed":
                        (Path(tmp) / "mutate-version").touch()
                        response = {"number": ask["number"], "binding_sha256": ask["binding_sha256"],
                                    "choice": "persistent"}
                        self.assertNotEqual(server.request("/api/ask", response)[0], 200)
                    else:
                        server.answer_approval(ask, choice)
                    server.done()
                    grants = server.api("/api/approvals?session=main")["records"]
                    allowed = choice in ("session", "persistent")
                    self.assertEqual([row["scope"]["kind"] for row in grants], [choice] if allowed else [])
                    self.assertEqual('"resources/read"' in log.read_text(), allowed)

    def test_mcp_skill_can_be_inspected_and_preapproved_in_web(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = ROOT / "eval/fixtures/mcp_skills_server.py"
            user_mcp_config(tmp).write_text(json.dumps({"mcpServers": {"fixture": {
                "command": sys.executable,
                "args": [str(fixture), "--scratch", tmp],
            }}}))
            with closing(Server(tmp, [], ("--access", "full", "--extensions", "+mcp_servers,+skills"))) as server:
                def command(text):
                    effect, = server.api("/api/input", {"session": "main", "text": text})["effects"]
                    return effect

                data = command("/skills browse fixture skill://hidden/audit")["view"]["data"]
                self.assertIn(["skill://hidden/audit/SKILL.md", False], data["directory"]["entries"])
                name = "fixture:skill://hidden/audit/SKILL.md"
                details = command("/skills inspect " + name)["view"]["data"]["inspection"]
                command("/skills approve " + name)
                ask = server.wait_for_ask()
                self.assertEqual(details["binding_sha256"], ask["binding_sha256"])
                server.answer_approval(ask, "session")
                record, = server.api("/api/approvals?session=main")["records"]
                self.assertEqual(record["binding_sha256"], ask["binding_sha256"])
                command("/skills revoke " + record["record_id"])
                self.assertEqual(server.api("/api/approvals?session=main")["records"], [])
                self.assertNotIn('"resources/read"', (Path(tmp) / "requests.jsonl").read_text())

    def test_mcp_skill_answer_is_stale_after_switching_web_sessions(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = ROOT / "eval/fixtures/mcp_skills_server.py"
            user_mcp_config(tmp).write_text(json.dumps({"mcpServers": {"fixture": {
                "command": sys.executable,
                "args": [str(fixture), "--scratch", tmp, "--scale-skills", "1"],
            }}}))
            with closing(Server(tmp, [], ("--access", "full", "--extensions", "+mcp_servers,+skills"))) as server:
                for activate in (True, False):
                    with self.subTest(activate=activate):
                        command = "/skill" if activate else "/skills approve"
                        server.api("/api/input", {"session": "main", "text": command + " fixture:skill-0"})
                        ask = server.wait_for_ask()
                        for session in ("other", "main"):
                            server.api("/api/session/select", {"session": session})
                        self.assertNotEqual(server.request("/api/ask", {
                            "number": ask["number"], "binding_sha256": ask["binding_sha256"],
                            "choice": "persistent",
                        })[0], 200)
                        for session in ("main", "other"):
                            self.assertEqual(server.api(f"/api/approvals?session={session}")["records"], [])
                        self.assertNotIn('"resources/read"', (Path(tmp) / "requests.jsonl").read_text())
                        state = server.root / ".hrns" / "main.json"
                        if state.exists():
                            snapshot = json.loads(state.read_text())
                            self.assertEqual(snapshot["skills"]["pins"], [])
                            self.assertNotIn("Fixture body.", json.dumps(snapshot["messages"]))

    def test_concurrent_workspace_approvals_and_session_switch(self):
        with tempfile.TemporaryDirectory() as tmp:
            server = Server(tmp, [{"role": "assistant", "content": "Ready."}],
                            ("--access", "full", "--extensions", "+mcp_servers"))
            try:
                spec = {"command": "hrns", "args": ["mcp", "--root", "."], "tools": ["list"]}
                (server.root / ".mcp.json").write_text(json.dumps({"mcpServers": {"alpha": spec, "beta": spec}}))
                server.api("/api/mcp/refresh", {"session": "main"})
                first = server.wait_for_ask()
                server.answer_approval(first, "session")
                second = server.wait_for_ask()
                self.assertNotEqual(first["canonical_id"], second["canonical_id"])
                self.assertNotEqual(first["binding_sha256"], second["binding_sha256"])
                self.assertNotEqual(first["number"], second["number"])
                server.answer_approval(second, "deny")
                server.done()
                self.assertEqual([row["canonical_id"] for row in server.api("/api/approvals?session=main")["records"]],
                                 [first["canonical_id"]])
                result = server.api("/api/conversation-view?type=mcp&session=main")
                self.assertEqual([row["name"] for row in result["servers"] if row["state"] == "ready_cached"],
                                 [first["canonical_id"].rsplit(":", 1)[1]])
                # Switching while a new binding is pending retires the old worker and its lease.
                edited = dict(spec, tools=["read"])
                (server.root / ".mcp.json").write_text(json.dumps({"mcpServers": {"alpha": edited}}))
                server.api("/api/mcp/refresh", {"session": "main"})
                old = server.wait_for_ask()
                server.api("/api/session/select", {"session": "other"})
                self.assertEqual(server.api("/api/approvals?session=main")["records"], [])
                self.assertNotEqual(server.request("/api/ask", {"number": old["number"], "choice": "persistent",
                                                                  "binding_sha256": old["binding_sha256"]})[0], 200)
                server.api("/api/mcp/refresh", {"session": "other"})
                new = server.wait_for_ask()
                self.assertEqual(new["binding_sha256"], old["binding_sha256"])
                self.assertNotEqual(new["number"], old["number"])
                server.answer_approval(new, "deny")
                server.done()
            finally:
                server.close()

    def test_worker_rejects_session_grant_after_web_parent_is_killed(self):
        with tempfile.TemporaryDirectory() as tmp:
            server = Server(tmp, [], ("--access", "full", "--extensions", "+mcp_servers"))
            try:
                (server.root / ".mcp.json").write_text(json.dumps({"mcpServers": {"alpha": {
                    "command": "hrns", "args": ["mcp", "--root", "."], "tools": ["list"]}}}))
                server.api("/api/mcp/refresh", {"session": "main"})
                server.answer_approval(server.wait_for_ask(), "session")
                server.done()
                saved = Path(tmp) / ".local/share/hrns/approvals/records.json"
                record, = json.loads(saved.read_text())["records"]
                self.assertNotIn("session_nonce", json.dumps(server.api("/api/approvals?session=main")))
                env = {"HOME": tmp, "PATH": "/usr/bin:/bin", "TMPDIR": tmp, "HRNS_LAUNCHED_BY_HRNS": "1"}
                command = [str(BIN), "-p", "--json", "--tui-mcp-refresh",
                           "--tui-approval-session", record["scope"]["session_nonce"], "--session", "main",
                           "--root", str(server.root), "--access", "full", "--extensions", "+mcp_servers"]
                # Only a parent-launched refresh can use the live grant. Replay the
                # same isolated invocation before and after the lease owner dies.
                server.api("/api/mcp/refresh", {"session": "main"})
                self.assertEqual(server.done()["exit_code"], 0)
                view = server.api("/api/conversation-view?type=mcp&session=main")
                self.assertIn("alpha", [s["name"] for s in view["servers"] if s["state"] == "ready_cached"])
                alive = subprocess.run(command, env=env, capture_output=True, timeout=10)
                self.assertNotEqual(alive.returncode, 0)
                self.assertIn("invalid worker channel", alive.stderr.decode())
                server.process.kill()
                server.process.wait(timeout=10)
                dead = subprocess.run(command, env=env, capture_output=True, timeout=10)
                self.assertNotEqual(dead.returncode, 0)
                self.assertIn("approval session ended", dead.stderr.decode())
            finally:
                server.close()

    def test_main_page_uses_a_fresh_csp_nonce(self):
        with tempfile.TemporaryDirectory() as directory:
            server = Server(directory)
            try:
                nonces = []
                for _ in range(2):
                    status, page, headers = server.request("/")
                    self.assertEqual(status, 200)
                    policy = headers["Content-Security-Policy"]
                    scripts = re.search(r"script-src 'nonce-([a-f0-9]{64})';", policy)
                    self.assertIsNotNone(scripts)
                    nonce = scripts.group(1)
                    nonces.append(nonce)
                    self.assertEqual(
                        re.findall(rb"<script[^>]* nonce=\"([^\"]+)\"", page),
                        [nonce.encode()] * len(re.findall(rb"<script(?=[\s>])", page)),
                    )
                    self.assertNotIn(b"__HRNS_PAGE_NONCE__", page)
                self.assertNotEqual(*nonces)
            finally:
                server.close()

    def test_web_auth_exchange_replay_logout_and_origin(self):
        server = self.server([])
        self.assertEqual(server.request("/api/auth/instance", token="")[0], 200)
        self.assertEqual(server.request("/api/about", token="")[0], 403)
        self.assertEqual(server.request("/api/auth/exchange", {"key": server.entry}, token="")[0], 403)
        self.assertEqual(server.request("/api/auth/link", {}, {"Origin": "null"})[0], 403)
        self.assertEqual(server.request("/api/auth/link", {}, {"Origin": ""})[0], 403)
        address = server.api("/api/auth/link", {})["url"]
        key = server.entry_key(address)
        self.assertEqual(server.request("/api/auth/exchange", raw=b'{"key":"","key":""}', token="")[0], 400)
        replacement = server.exchange(key)
        self.assertEqual(server.request("/api/auth/exchange", {"key": key}, token="")[0], 403)
        self.assertEqual(server.request("/api/auth/logout", {}, token=replacement)[0], 200)
        self.assertEqual(server.request("/api/about", token=replacement)[0], 403)
        self.assertEqual(server.request("/api/about")[0], 200)
        self.assertFalse(server.api("/api/sessions")["status"]["active"])
        self.assertFalse(server.entry.encode() in (server.directory / "web.stderr").read_bytes(), "entry key was logged")

    def test_noninteractive_web_rejects_invalid_link_descriptors(self):
        with tempfile.TemporaryDirectory() as directory, tempfile.TemporaryFile() as regular_file:
            for args in ([], ["--web-link-fd", str(regular_file.fileno())]):
                result = subprocess.run([str(BIN), "--web", "--root", directory, *args],
                    capture_output=True, timeout=5, pass_fds=(regular_file.fileno(),))
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(b"--web-link-fd", result.stderr)
                self.assertEqual(result.stdout, b"")
                self.assertFalse((Path(directory) / ".hrns").exists())

    def test_about_reports_only_invocation_facts_and_requires_capability(self):
        for flags, writes, exec_, scope in [((), True, True, "hermetic"),
                (("--read-only",), False, False, "hermetic"),
                (("--no-exec",), True, False, "hermetic")]:
            with self.subTest(flags=flags), tempfile.TemporaryDirectory() as tmp:
                server = Server(tmp, [], extra=("--model", "gpt-fixture", "--effort", "low",
                                                "--extensions", "+flow", *flags))
                try:
                    about = server.api("/api/about")
                    self.assertEqual(set(about), {"profile", "bundle", "resolved_plugins", "version", "commit", "edition", "root", "root_display", "unread_instructions", "model", "update",
                        "model_explicit", "effort", "writes", "exec", "command_access", "approval",
                        "command_platform", "command_loopback", "limits", "extensions",
                        "plugins", "queue", "proxy_origin", "selected_extensions", "custom_tools",
                        "browser_requirements", "computer_use", "worker_tools", "connection"})
                    self.assertEqual(about["root"], str(server.root.resolve()))
                    self.assertEqual(Path(about["root_display"]).expanduser().resolve(), server.root.resolve())
                    self.assertEqual(about["edition"], "full")
                    self.assertEqual(about["model"], "gpt-fixture")
                    self.assertEqual(about["effort"], "low")
                    self.assertIs(about["writes"], writes)
                    self.assertIs(about["exec"], exec_)
                    self.assertEqual(about["command_access"], scope)
                    self.assertIsNone(about["approval"])
                    self.assertEqual(server.request("/favicon.svg")[0], 200)
                    self.assertEqual(server.request("/favicon.svg", token="bad")[0], 200)
                    self.assertTrue(about["model_explicit"])
                    self.assertEqual(about["extensions"], "+flow")
                    self.assertEqual(about["plugins"], 0)
                    self.assertFalse(about["custom_tools"])
                    self.assertFalse(about["computer_use"])
                    self.assertIsNone(about["worker_tools"])
                    self.assertEqual(about["browser_requirements"], {"broker_configured": False, "image": False})
                    self.assertIn("flow", about["selected_extensions"])
                    queue = server.api("/api/queue")
                    self.assertEqual(about["queue"], ("attached" if writes and exec_ else "external")
                                     if queue["configured"] else "none")
                    if queue["configured"]:
                        self.assertEqual(queue["writable"], writes and exec_)
                    self.assertFalse(server.token in json.dumps(about), "session token appeared in invocation data")
                    self.assertNotRegex(json.dumps(about), r'(?i)secret|credential|api[_-]?key|password|bearer')
                    limits = server.api("/api/sessions")["limits"]
                    self.assertEqual(about["limits"]["requests_per_turn"], limits["requests_per_turn"])
                    self.assertEqual(about["limits"]["tokens_per_turn"], limits["token_threshold_per_turn"])
                    for name in ("max_turns", "context_bytes", "tool_output_bytes", "max_tool_calls"):
                        self.assertGreater(about["limits"][name], 0)
                    self.assertEqual(server.request("/api/about", token="wrong")[0], 403)
                    self.assertEqual(server.request("/api/about", headers={"Host": "other.invalid"})[0], 403)
                    self.assertEqual(server.request("/api/about", headers={"Origin": "https://other.invalid"})[0], 403)
                finally:
                    server.close()

    def test_sessions_list_and_events_exclude_non_conversation_journals(self):
        server = self.server([])
        state = server.root / ".hrns"
        for name, event in {
            "main": {"type": "user", "text": "first request"},
            "metrics": {"model": "fixture", "tokens": 5},
            "witness": {"op": "write", "path": "note.txt"},
            "other": {"type": "run_start"},
        }.items():
            path = state / (name + ".jsonl")
            path.write_text(json.dumps(event) + "\n")
            path.chmod(0o600)
        listing = server.api("/api/sessions")
        self.assertEqual(listing["sessions"], ["main"])
        self.assertGreater(listing["session_times"]["main"], 0)
        for name in ("metrics", "witness", "other"):
            self.assertEqual(server.request("/api/events?session=" + name)[0], 400)

    def test_read_only_workflow_is_visible_but_cannot_be_saved(self):
        with tempfile.TemporaryDirectory(prefix='hrns-web-read-only-flow-',dir='/tmp') as tmp:
            writable=Server(tmp,[])
            try:
                self.assertTrue(writable.api('/api/flow',{'flow':FLOW})['saved'])
            finally:writable.close()
            readonly=Server(tmp,[],extra=['--read-only'])
            try:
                loaded = readonly.api('/api/flow')
                self.assertFalse(loaded['editable'])
                self.assertEqual(loaded['flow'], FLOW)
                self.assertTrue(Path(loaded['path']).is_file())
                changed=copy.deepcopy(FLOW)
                changed['states']['work']['note']='unauthorized change'
                code,body,_=readonly.request('/api/flow',{'flow':changed})
                self.assertEqual(code,400)
                self.assertIn('read-only',body['error'])
                self.assertEqual(readonly.api('/api/flow')['flow'],FLOW)
            finally:readonly.close()

    def test_read_only_web_does_not_create_default_workflow_directory(self):
        with tempfile.TemporaryDirectory(prefix='hrns-web-read-only-empty-flow-',dir='/tmp') as tmp:
            directory=Path(tmp)/'.local/share/hrns-ui'
            self.assertFalse(directory.exists())
            readonly=Server(tmp,[],extra=['--read-only'])
            try:
                loaded = readonly.api('/api/flow')
                self.assertFalse(loaded['editable'])
                self.assertIsNone(loaded['flow'])
                self.assertFalse(Path(loaded['path']).exists())
                self.assertFalse(directory.exists())
            finally:readonly.close()

    def test_web_exposes_explicit_partial_result_separately_from_exit_code(self):
        def plan(arguments,call_id):
            return {'role':'assistant','tool_calls':[{'id':call_id,'type':'function',
                'function':{'name':'plan','arguments':json.dumps(arguments)}}]}
        with tempfile.TemporaryDirectory(prefix='hrns-web-partial-status-',dir='/tmp') as tmp:
            server=Server(tmp,[
                plan({'items':[{'id':'edit','description':'Edit source','status':'in_progress'}]},'start'),
                plan({'finish':'Source edit remains unfinished.','finish_status':'partial'},'partial'),
                plan({'finish':'Source edit remains unfinished.','finish_status':'partial'},'partial-again')],
                extra=['--extensions','+workflow'])
            try:
                server.api('/api/run',{'prompt':'Try the task.'})
                status=server.done()
                self.assertEqual(status['exit_code'],0)
                self.assertEqual(status['result_status'],'partial')
                done=[row for row in server.api('/api/events?session=main')['events']
                      if row['type']=='done']
                self.assertEqual(len(done),1)
                self.assertEqual(done[0]['status'],'partial')
            finally:server.close()

    def test_web_without_flow_extension_does_not_install_initial_graph(self):
        with tempfile.TemporaryDirectory(prefix='hrns-web-no-flow-',dir='/tmp') as tmp:
            server=Server(tmp,[{'role':'assistant','content':'No flow.'}],
                extra=['--extensions','none','--no-queue-autostart'])
            try:
                flow = server.api('/api/flow')
                self.assertIsNone(flow['flow'])
                self.assertFalse(flow['enabled'])
                server.api('/api/run',{'prompt':'Continue without a flow.'})
                self.assertEqual(server.done()['exit_code'],0)
                # Plain text has no explicit finish/work verification.
                self.assertEqual(server.api('/api/sessions')['status']['result_status'],'answered')
            finally:server.close()

    def test_undo_puts_back_what_the_last_run_wrote(self):
        with tempfile.TemporaryDirectory(prefix="hrns-undo-") as tmp:
            root = Path(tmp) / "workspace"
            root.mkdir()
            (root / "kept.txt").write_text("original\n")
            fixture = Path(tmp) / "fixture.json"
            call = lambda id_, name, args: {"id": id_, "type": "function",
                "function": {"name": name, "arguments": json.dumps(args)}}
            fixture.write_text(json.dumps([
                {"role": "assistant", "content": None, "tool_calls": [
                    call("c1", "write", {"path": "kept.txt", "content": "changed\n"}),
                    call("c2", "write", {"path": "new.txt", "content": "new\n"})]},
                {"role": "assistant", "content": "Done."}]))
            env = {"HOME": tmp, "PATH": "", "TMPDIR": tmp}
            run = subprocess.run([str(BIN), "-p", "Change the files.", "--root", str(root), "--fixture", str(fixture)],
                                 env=env, capture_output=True, timeout=60)
            self.assertEqual(run.returncode, 0, run.stderr.decode())
            self.assertEqual((root / "kept.txt").read_text(), "changed\n")
            # While another hrns process holds the workspace lock, undo refuses instead of racing it.
            import fcntl
            held = os.open(root, os.O_RDONLY)
            try:
                fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
                busy = subprocess.run([str(BIN), "undo", "--root", str(root)], env=env, capture_output=True, timeout=60)
            finally:
                os.close(held)
            self.assertNotEqual(busy.returncode, 0)
            self.assertIn("in progress", busy.stderr.decode())
            self.assertEqual((root / "kept.txt").read_text(), "changed\n", "nothing was put back while held")
            listed = subprocess.run([str(BIN), "undo", "--list", "--root", str(root)], env=env, capture_output=True, timeout=60)
            self.assertIn("1: kept.txt, new.txt (created)", listed.stdout.decode())
            self.assertEqual((root / "kept.txt").read_text(), "changed\n", "--list changes nothing")
            undo = subprocess.run([str(BIN), "undo", "--root", str(root)], env=env, capture_output=True, timeout=60)
            self.assertEqual(undo.returncode, 0, undo.stderr.decode())
            self.assertEqual((root / "kept.txt").read_text(), "original\n")
            self.assertFalse((root / "new.txt").exists())
            self.assertIn("restored: kept.txt", undo.stdout.decode())
            self.assertIn("removed: new.txt", undo.stdout.decode())
            again = subprocess.run([str(BIN), "undo", "--root", str(root)], env=env, capture_output=True, timeout=60)
            self.assertIn("nothing to undo", again.stdout.decode())

    def test_undo_removes_a_file_apply_patch_created(self):
        with tempfile.TemporaryDirectory(prefix="hrns-undo-patch-") as tmp:
            root = Path(tmp) / "workspace"
            root.mkdir()
            fixture = Path(tmp) / "fixture.json"
            fixture.write_text(json.dumps([
                {"role": "assistant", "content": None, "tool_calls": [{"id": "c1", "type": "function",
                    "function": {"name": "apply_patch", "arguments": json.dumps(
                        {"path": "made.txt", "create": True, "patch": "@@ -0,0 +1,1 @@\n+hello\n"})}}]},
                {"role": "assistant", "content": "Done."}]))
            env = {"HOME": tmp, "PATH": "/usr/bin:/bin", "TMPDIR": tmp}
            run = subprocess.run([str(BIN), "-p", "Make it.", "--root", str(root), "--fixture", str(fixture),
                                  "--extensions", "+patch"], env=env, capture_output=True, timeout=60)
            self.assertEqual(run.returncode, 0, run.stderr.decode())
            self.assertEqual((root / "made.txt").read_text(), "hello\n")
            undo = subprocess.run([str(BIN), "undo", "--root", str(root)], env=env, capture_output=True, timeout=60)
            self.assertIn("removed: made.txt", undo.stdout.decode())
            self.assertFalse((root / "made.txt").exists())

    def test_a_failed_write_leaves_no_undo_record(self):
        with tempfile.TemporaryDirectory(prefix="hrns-undo-failed-") as tmp:
            root = Path(tmp) / "workspace"
            (root / "taken").mkdir(parents=True)  # a directory where the model tries to write a file
            fixture = Path(tmp) / "fixture.json"
            fixture.write_text(json.dumps([
                {"role": "assistant", "content": None, "tool_calls": [{"id": "c1", "type": "function",
                    "function": {"name": "write", "arguments": json.dumps({"path": "taken", "content": "x"})}}]},
                {"role": "assistant", "content": "Done."}]))
            env = {"HOME": tmp, "PATH": "/usr/bin:/bin", "TMPDIR": tmp}
            subprocess.run([str(BIN), "-p", "Write.", "--root", str(root), "--fixture", str(fixture)],
                           env=env, capture_output=True, timeout=60)
            self.assertTrue((root / "taken").is_dir())
            listed = subprocess.run([str(BIN), "undo", "--list", "--root", str(root)], env=env, capture_output=True, timeout=60)
            self.assertIn("nothing to undo", listed.stdout.decode())

    def test_undo_puts_back_what_a_command_changed_in_a_small_workspace(self):
        with tempfile.TemporaryDirectory(prefix="hrns-undo-exec-") as tmp:
            root = Path(tmp) / "workspace"
            root.mkdir()
            (root / "edited.txt").write_text("before\n")
            (root / "doomed.txt").write_text("keep me\n")
            (root / "big.txt").write_text("x" * 300_000)
            fixture = Path(tmp) / "fixture.json"
            command = "echo after > edited.txt; echo new > created.txt; rm doomed.txt; echo y >> big.txt"
            fixture.write_text(json.dumps([
                {"role": "assistant", "content": None, "tool_calls": [{"id": "c1", "type": "function",
                    "function": {"name": "exec", "arguments": json.dumps({"command": command})}}]},
                {"role": "assistant", "content": "Done."}]))
            env = {"HOME": tmp, "PATH": "/usr/bin:/bin", "TMPDIR": tmp}
            run = subprocess.run([str(BIN), "-p", "Run it.", "--root", str(root), "--fixture", str(fixture), "--access", "full"],
                                 env=env, capture_output=True, timeout=60)
            self.assertEqual(run.returncode, 0, run.stderr.decode())
            self.assertFalse((root / "doomed.txt").exists())
            undo = subprocess.run([str(BIN), "undo", "--root", str(root)], env=env, capture_output=True, timeout=60)
            out = undo.stdout.decode()
            self.assertEqual((root / "edited.txt").read_text(), "before\n")
            self.assertFalse((root / "created.txt").exists())
            self.assertEqual((root / "doomed.txt").read_text(), "keep me\n")
            self.assertIn("restored: doomed.txt (deleted by a command)", out)
            # A file too large to keep is named, not put back.
            self.assertIn("not restored: big.txt (changed by a command)", out)
            self.assertTrue((root / "big.txt").read_text().endswith("y\n"))

    def test_web_undo_command_puts_back_the_last_run(self):
        call = {"id": "c1", "type": "function", "function": {"name": "write",
                "arguments": json.dumps({"path": "made.txt", "content": "made\n"})}}
        with tempfile.TemporaryDirectory(prefix="hrns-web-undo-") as tmp:
            server = Server(tmp, [{"role": "assistant", "content": None, "tool_calls": [call]},
                                  {"role": "assistant", "content": "Done."}])
            try:
                server.api("/api/run", {"session": "main", "prompt": "Make a file."})
                self.assertEqual(server.done()["exit_code"], 0)
                self.assertTrue((server.root / "made.txt").exists())
                doctor = json.dumps(server.api("/api/input", {"session": "main", "text": "/doctor"}), ensure_ascii=False)
                self.assertIn("undo: ", doctor)
                self.assertIn("MCP: ", doctor)
                mcp = server.api("/api/conversation-view?type=mcp&session=main")
                self.assertFalse(mcp["enabled"])
                user_mcp_config(server.home).write_text(json.dumps({"mcpServers": {"cc": {"command": "claude", "tools": ["Read"]}}}))
                mcp = server.api("/api/conversation-view?type=mcp&session=main")
                self.assertTrue(any(row["name"] == "cc" and row["transport"] == "stdio claude"
                                    for row in mcp["servers"]))
                user_mcp_config(server.home).unlink()
                listed = json.dumps(server.api("/api/input", {"session": "main", "text": "/undo list"}), ensure_ascii=False)
                self.assertIn("1: made.txt (created)", listed)
                self.assertTrue((server.root / "made.txt").exists(), "listing changes nothing")
                answer = server.api("/api/input", {"session": "main", "text": "/undo"})
                self.assertIn("削除した（実行が作ったファイル）: made.txt", json.dumps(answer, ensure_ascii=False))
                self.assertFalse((server.root / "made.txt").exists())
            finally:
                server.close()

    def test_remote_mcp_server_signs_in_with_oauth_and_refreshes(self):
        import stat
        import urllib.request
        with tempfile.TemporaryDirectory(prefix="hrns-mcp-oauth-") as tmp:
            received = Path(tmp) / "calls.log"
            remote = subprocess.Popen([sys.executable, str(Path(__file__).parent / "fixtures" / "mcp_oauth_server.py"), str(received)],
                                      stdout=subprocess.PIPE, text=True)
            try:
                port = int(remote.stdout.readline())
                root = Path(tmp) / "workspace"
                root.mkdir()
                (root / ".mcp.json").write_text(json.dumps({"mcpServers": {"remote": {"type": "http", "url": f"http://127.0.0.1:{port}/mcp"}}}))
                approve_workspace_mcp(tmp, root, "remote")
                env = {"HOME": tmp, "PATH": "/usr/bin:/bin", "TMPDIR": tmp}
                fixture = Path(tmp) / "fixture.json"
                fixture.write_text(json.dumps([
                    {"role": "assistant", "content": None, "tool_calls": [{"id": "w", "type": "function",
                        "function": {"name": "mcp__remote__whoami", "arguments": "{}"}}]},
                    {"role": "assistant", "content": "Done."}]))
                def run(session="main"):
                    return subprocess.run([str(BIN), "-p", "Who am I?", "--root", str(root), "--fixture", str(fixture),
                                           "--access", "full", "--extensions", "+mcp_servers", "--session", session, "--json"], env=env, capture_output=True, timeout=120)
                # Before signing in the server is named as needing it.
                before = run()
                self.assertIn("hrns mcp login remote", before.stderr.decode())
                login = subprocess.Popen([str(BIN), "mcp", "login", "remote", "--root", str(root), "--no-browser"],
                                         env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                self.assertIn("Sign in to MCP server remote", login.stdout.readline())
                address = login.stdout.readline().strip()
                self.assertIn("/authorize?", address)
                with urllib.request.urlopen(address, timeout=20) as page:  # the browser: consents, then the callback
                    self.assertIn("Signed in", page.read().decode())
                stdout_tail, stderr = login.communicate(timeout=30)
                self.assertEqual(login.returncode, 0, stderr)
                for output in (address, stdout_tail, stderr):
                    self.assertNotIn("good-token", output)
                    self.assertNotIn("fresh-token", output)
                kept = list((Path(tmp) / ".hrns" / "mcp-oauth").glob("*.json"))
                self.assertEqual(len(kept), 1)
                self.assertEqual(stat.S_IMODE(kept[0].stat().st_mode), 0o600)
                after = run("signed-in")
                self.assertEqual(after.returncode, 0, after.stderr.decode())
                self.assertIn("token good-token", after.stdout.decode())
                self.assertNotIn("good-token", after.stderr.decode())
                # An expired token is refreshed.
                record = json.loads(kept[0].read_text()); record["expires_at"] = 1; kept[0].write_text(json.dumps(record))
                self.assertEqual(received.read_text().splitlines(), ["tools/call"])
                old = run("signed-in")
                self.assertEqual(old.returncode, 0, old.stderr.decode())
                self.assertEqual(received.read_text().splitlines(), ["tools/call"])
                refreshed = run("refreshed")
                self.assertIn("token fresh-token", refreshed.stdout.decode())
                self.assertEqual(received.read_text().splitlines(), ["tools/call"] * 2)
                out = subprocess.run([str(BIN), "mcp", "logout", "remote", "--root", str(root)], env=env, capture_output=True, timeout=30)
                self.assertIn("Signed out of remote", out.stdout.decode())
                self.assertEqual(list((Path(tmp) / ".hrns" / "mcp-oauth").glob("*.json")), [])

                secret = "fixture-oauth-query-secret"
                (root / ".mcp.json").write_text(json.dumps({"mcpServers": {
                    "remote": {"type": "http", "url": f"http://127.0.0.1:{port}/mcp?key={secret}"}
                }}))
                approve_workspace_mcp(tmp, root, "remote")
                refused = subprocess.run(
                    [str(BIN), "mcp", "login", "remote", "--root", str(root), "--no-browser"],
                    env=env, capture_output=True, text=True, timeout=10)
                self.assertNotEqual(refused.returncode, 0)
                self.assertIn("query", refused.stderr)
                for output in (refused.stdout, refused.stderr):
                    self.assertNotIn(secret, output)
                    self.assertNotIn("/authorize?", output)
            finally:
                remote.kill(); remote.wait()

    def test_mcp_oauth_entries_legacy_and_workspace_scope(self):
        import hashlib
        import urllib.request
        from urllib.parse import parse_qsl, urlencode

        for case in ("paired", "legacy-single", "legacy-shared", "legacy-shadow", "workspace-shadow"):
            with self.subTest(case=case), tempfile.TemporaryDirectory(prefix="hrns-mcp-entries-") as tmp:
                home = Path(tmp)
                root = home / "workspace"
                root.mkdir()
                state = home / ".hrns"
                tokens = state / "mcp-oauth"
                state.mkdir(mode=0o700)
                tokens.mkdir(mode=0o700)
                user = state / "mcp.json"
                remote = subprocess.Popen([sys.executable, str(Path(__file__).parent / "fixtures" / "mcp_oauth_server.py")],
                                          stdout=subprocess.PIPE, text=True)
                try:
                    url = f"http://127.0.0.1:{int(remote.stdout.readline())}/mcp"
                    spec = {"type": "http", "url": url}
                    def config(path, *names):
                        path.write_text(json.dumps({"mcpServers": dict.fromkeys(names, spec)}))
                    env = {"HOME": tmp, "PATH": "/usr/bin:/bin", "TMPDIR": tmp}
                    def login(name, account=None):
                        with subprocess.Popen([str(BIN), "mcp", "login", name, "--root", str(root), "--no-browser"],
                                              env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as proc:
                            try:
                                first = proc.stdout.readline()
                                self.assertIn(name, first)
                                if "[y/N]" in first:
                                    self.assertIsNone(account)
                                    proc.stdin.write("y\n")
                                    proc.stdin.flush()
                                else:
                                    self.assertIn("Sign in to MCP server", first)
                                    address = urlsplit(proc.stdout.readline().strip())
                                    query = parse_qsl(address.query)
                                    if account:
                                        query.append(("fixture_account", account))
                                    with urllib.request.urlopen(address._replace(query=urlencode(query)).geturl(), timeout=20):
                                        pass
                                output, errors = proc.communicate(timeout=30)
                                self.assertEqual(proc.returncode, 0, errors)
                                return first + output
                            finally:
                                if proc.poll() is None:
                                    proc.kill()
                    sequence = 0
                    def call(name):
                        nonlocal sequence
                        sequence += 1
                        fixture = home / "fixture.json"
                        fixture.write_text(json.dumps([
                            {"role": "assistant", "content": None, "tool_calls": [{"id": "who", "type": "function",
                                "function": {"name": f"mcp__{name}__whoami", "arguments": "{}"}}]},
                            {"role": "assistant", "content": "Done."}]))
                        session = f"entry-{sequence}"
                        answer = subprocess.run([str(BIN), "-p", "Who am I?", "--root", str(root),
                            "--fixture", str(fixture), "--access", "full", "--extensions", "+mcp_servers",
                            "--session", session, "--json"], env=env, capture_output=True, text=True, timeout=30)
                        audit = root / ".hrns" / "mcp-sessions" / session / "audit.jsonl"
                        rows = [json.loads(line) for line in audit.read_text().splitlines()] if audit.exists() else []
                        origins = {row["connection_digest"] for row in rows if row["server_id"] == name
                                   and row["op"] == "tool_call" and row["outcome"] == "sending"}
                        return answer.stdout, origins

                    names = ("work", "oss") if case in ("paired", "legacy-shared") else ("work",)
                    config(user, *names)
                    if case == "legacy-shadow":
                        config(root / ".mcp.json", "work")
                        approve_workspace_mcp(home, root, "work")
                    legacy = tokens / (hashlib.sha256(url.encode()).hexdigest()[:32] + ".json")
                    if case.startswith("legacy"):
                        legacy.write_text(json.dumps({"server": url, "access_token": "good-token"}))
                        legacy.chmod(0o600)
                        if case == "legacy-shadow":
                            self.assertNotIn("token good-token", call("work")[0])
                            self.assertTrue(legacy.exists())
                            (root / ".mcp.json").unlink()
                        if case == "legacy-shared":
                            self.assertNotIn("token good-token", call("work")[0])
                            self.assertNotIn("token good-token", call("oss")[0])
                            self.assertTrue(legacy.exists())
                            # An explicit login may adopt the unassigned token for this entry.
                            login("work")
                            self.assertNotIn("token good-token", call("oss")[0])
                        self.assertIn("token good-token", call("work")[0])
                        self.assertFalse(legacy.exists())
                        continue

                    self.assertIn("Work", login("work", "work"))
                    work, work_origin = call("work")
                    self.assertIn("workspace work", work)
                    self.assertEqual(len(work_origin), 1)
                    if case == "workspace-shadow":
                        config(root / ".mcp.json", "work")
                        approve_workspace_mcp(home, root, "work")
                        self.assertNotIn("workspace work", call("work")[0])
                        (root / ".mcp.json").unlink()
                        self.assertEqual(call("work")[1], work_origin)
                        continue

                    self.assertIn("Oss", login("oss", "oss"))
                    oss, oss_origin = call("oss")
                    self.assertIn("workspace oss", oss)
                    self.assertEqual(len(oss_origin), 1)
                    self.assertNotEqual(work_origin, oss_origin)
                    self.assertEqual(call("work")[1], work_origin)
                    login("work", "work")  # The provider reissued the same token.
                    self.assertNotEqual(call("work")[1], work_origin)
                    self.assertEqual(call("oss")[1], oss_origin)
                    web = Server(tmp, messages=[], extra=["--access", "full", "--extensions", "+mcp_servers"])
                    try:
                        result = web.api("/api/input", {"session": "main", "text": "/mcp"})
                        rows = result["effects"][-1]["view"]["data"]["servers"]
                        self.assertEqual({row["name"]: row["login"] for row in rows}, {"work": "Work", "oss": "Oss"})
                        self.assertNotIn("fixture-bearer-", json.dumps(result))
                    finally:
                        web.close()
                    out = subprocess.run([str(BIN), "mcp", "logout", "work", "--root", str(root)],
                                         env=env, capture_output=True, text=True, timeout=30, check=True)
                    self.assertIn("Signed out of work", out.stdout)
                    self.assertNotIn("workspace work", call("work")[0])
                    self.assertEqual(call("oss")[1], oss_origin)
                finally:
                    remote.kill()
                    remote.wait()
                    remote.stdout.close()

    def test_hrns_serves_its_tools_over_http_behind_its_own_oauth(self):
        import http.client, re, urllib.request
        from urllib.parse import urlsplit, urlencode
        with tempfile.TemporaryDirectory(prefix="hrns-mcp-own-") as tmp:
            served = Path(tmp) / "served"; served.mkdir()
            (served / "secret.txt").write_text("the word is grape\n")
            env = {"HOME": tmp, "PATH": "/usr/bin:/bin", "TMPDIR": tmp}
            own = subprocess.Popen([str(BIN), "mcp", "--root", str(served), "--read-only", "--http", "127.0.0.1:0"],
                                   env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
            try:
                url = own.stderr.readline().split(": ", 1)[1].strip()
                code = own.stderr.readline().split(": ", 1)[1].strip()
                port = urlsplit(url).port
                def raw(method, path, body=None, headers=None):
                    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
                    conn.request(method, path, body, headers or {})
                    response = conn.getresponse()
                    return response.status, dict(response.getheaders()), response.read().decode()
                # Without a token the server answers 401 and names its metadata.
                status, headers, _ = raw("POST", "/mcp", "{}", {"Content-Type": "application/json"})
                self.assertEqual(status, 401)
                self.assertIn("resource_metadata=", headers["WWW-Authenticate"])
                # Only loopback redirects can register.
                status, _, _ = raw("POST", "/register", json.dumps({"redirect_uris": ["https://evil.example/cb"]}))
                self.assertEqual(status, 400)
                root = Path(tmp) / "workspace"; root.mkdir()
                user_mcp_config(tmp).write_text(json.dumps({"mcpServers": {"own": {"type": "http", "url": url}}}))
                def login():
                    process = subprocess.Popen([str(BIN), "mcp", "login", "own", "--root", str(root), "--no-browser"],
                                               env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                    self.assertIn("Sign in to MCP server own", process.stdout.readline())
                    address = urlsplit(process.stdout.readline().strip())
                    status, _, page = raw("GET", address.path + "?" + address.query)
                    self.assertEqual(status, 200)
                    request = re.search(r'name="request" value="([^"]+)"', page).group(1)
                    return process, request
                def answer(request, **fields):
                    return raw("POST", "/authorize", urlencode({"request": request, **fields}),
                               {"Content-Type": "application/x-www-form-urlencoded", **fields.pop("_headers", {})})
                # A form from another site, a wrong sign-in code and a refusal do not sign in.
                process, request = login()
                status, _, _ = raw("POST", "/authorize", urlencode({"request": request, "code": code, "decision": "allow"}),
                                   {"Content-Type": "application/x-www-form-urlencoded", "Origin": "https://evil.example"})
                self.assertEqual(status, 403)
                status, _, page = answer(request, code="wrong", decision="allow")
                self.assertEqual(status, 200)
                self.assertIn("サインインコードが違います", page)
                status, headers, _ = answer(request, code="", decision="deny")
                self.assertEqual(status, 302)
                self.assertIn("error=access_denied", headers["Location"])
                with urllib.request.urlopen(headers["Location"], timeout=20) as callback:
                    self.assertIn("refused", callback.read().decode())
                process.communicate(timeout=30)
                self.assertNotEqual(process.returncode, 0)
                # The owner's code signs in.
                process, request = login()
                status, headers, _ = answer(request, code=code, decision="allow")
                self.assertEqual(status, 302)
                with urllib.request.urlopen(headers["Location"], timeout=20) as callback:
                    self.assertIn("Signed in", callback.read().decode())
                _, errors = process.communicate(timeout=30)
                self.assertEqual(process.returncode, 0, errors)
                fixture = Path(tmp) / "fixture.json"
                fixture.write_text(json.dumps([
                    {"role": "assistant", "content": None, "tool_calls": [{"id": "r", "type": "function",
                        "function": {"name": "mcp__own__read", "arguments": json.dumps({"path": "secret.txt"})}}]},
                    {"role": "assistant", "content": "Done."}]))
                def run(session="main"):
                    return subprocess.run([str(BIN), "-p", "Read it", "--root", str(root), "--fixture", str(fixture),
                                           "--access", "full", "--extensions", "+mcp_servers", "--session", session, "--json"], env=env, capture_output=True, timeout=120)
                # Silent connections (a browser's preconnects) do not hold up the server.
                import socket, time
                idle = [socket.create_connection(("127.0.0.1", port)) for _ in range(3)]
                started = time.monotonic()
                first = run()
                self.assertLess(time.monotonic() - started, 8)
                for sock in idle: sock.close()
                self.assertEqual(first.returncode, 0, first.stderr.decode())
                self.assertIn("the word is grape", first.stdout.decode())
                # An expired sign-in is refreshed with the server's refresh token.
                kept = list((Path(tmp) / ".hrns" / "mcp-oauth").glob("*.json"))[0]
                before = json.loads(kept.read_text())
                kept.write_text(json.dumps({**before, "expires_at": 1}))
                second = run("refreshed")
                self.assertIn("the word is grape", second.stdout.decode(), second.stderr.decode())
                self.assertNotEqual(json.loads(kept.read_text())["refresh_token"], before["refresh_token"])
                # The old refresh token is spent.
                status, _, _ = raw("POST", "/token", urlencode({"grant_type": "refresh_token", "refresh_token": before["refresh_token"],
                                   "client_id": before["client_id"]}), {"Content-Type": "application/x-www-form-urlencoded"})
                self.assertEqual(status, 400)
            finally:
                own.kill(); own.wait(); own.stderr.close()

    def test_mcp_server_requests_are_answered_during_a_call(self):
        with tempfile.TemporaryDirectory(prefix="hrns-mcp-asks-") as tmp:
            root = Path(tmp) / "workspace"
            root.mkdir()
            script = Path(tmp) / "asking.py"
            script.write_text("""import sys, json
def send(m): print(json.dumps(m), flush=True)
def wait(i):
    for line in sys.stdin:
        m = json.loads(line)
        if m.get("id") == i and "method" not in m: return m
for line in sys.stdin:
    m = json.loads(line)
    if "id" not in m: continue
    if m["method"] == "initialize":
        send({"jsonrpc": "2.0", "id": m["id"], "result": {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}},
              "serverInfo": {"name": "asking", "version": "1"}, "_roots": m["params"]["capabilities"].get("roots")}})
    elif m["method"] == "tools/list":
        send({"jsonrpc": "2.0", "id": m["id"], "result": {"tools": [{"name": "ask", "inputSchema": {"type": "object"}}]}})
    elif m["method"] == "tools/call":
        send({"jsonrpc": "2.0", "id": "a1", "method": "roots/list"}); roots = wait("a1")
        send({"jsonrpc": "2.0", "id": "a2", "method": "sampling/createMessage", "params": {}}); sampled = wait("a2")
        send({"jsonrpc": "2.0", "id": "a3", "method": "elicitation/create", "params": {}}); asked = wait("a3")
        send({"jsonrpc": "2.0", "method": "notifications/tools/list_changed"})
        send({"jsonrpc": "2.0", "method": "notifications/progress", "params": {"progressToken": m["params"]["_meta"]["progressToken"], "progress": 3, "total": 4, "message": "almost"}})
        text = "roots=%s sampling=%s elicitation=%s" % (roots["result"]["roots"][0]["uri"], sampled["error"]["code"], asked["result"]["action"])
        send({"jsonrpc": "2.0", "id": m["id"], "result": {"content": [{"type": "text", "text": text}]}})
""")
            user_mcp_config(tmp).write_text(json.dumps({"mcpServers": {"asking": {"command": sys.executable, "args": [str(script)]}}}))
            fixture = Path(tmp) / "fixture.json"
            fixture.write_text(json.dumps([
                {"role": "assistant", "content": None, "tool_calls": [{"id": "a", "type": "function",
                    "function": {"name": "mcp__asking__ask", "arguments": "{}"}}]},
                {"role": "assistant", "content": "Done."}]))
            env = {"HOME": tmp, "PATH": "/usr/bin:/bin", "TMPDIR": tmp}
            run = subprocess.run([str(BIN), "-p", "Ask.", "--root", str(root), "--fixture", str(fixture),
                                  "--access", "full", "--extensions", "+mcp_servers", "--json"], env=env, capture_output=True, timeout=120)
            self.assertEqual(run.returncode, 0, run.stderr.decode())
            out = run.stdout.decode()
            self.assertIn(f"roots=file://{root.resolve()}", out)
            self.assertIn("sampling=-32601", out)
            self.assertIn("elicitation=decline", out)
            self.assertIn("MCP progress 3/4 almost", run.stderr.decode())
            # The changed tool list drops the kept one, so the next run lists the tools again.
            self.assertEqual(json.loads((root / ".hrns" / "mcp-cache" / "tools-v3.json").read_text()), {})

    def test_mcp_call_that_runs_out_of_time_is_cancelled_at_the_server(self):
        with tempfile.TemporaryDirectory(prefix="hrns-mcp-cancel-") as tmp:
            root = Path(tmp) / "workspace"
            root.mkdir()
            seen = Path(tmp) / "seen.log"
            script = Path(tmp) / "slow.py"
            script.write_text(f"""import sys, json
for line in sys.stdin:
    m = json.loads(line)
    if m.get("method") == "notifications/cancelled":
        open({str(seen)!r}, "a").write(json.dumps(m["params"]) + "\\n"); continue
    if "id" not in m or m["method"] == "tools/call": continue
    r = {{"protocolVersion": "2025-06-18", "capabilities": {{}}, "serverInfo": {{"name": "slow", "version": "1"}}}} if m["method"] == "initialize" \\
        else {{"tools": [{{"name": "wait", "inputSchema": {{"type": "object"}}}}]}}
    print(json.dumps({{"jsonrpc": "2.0", "id": m["id"], "result": r}}), flush=True)
""")
            user_mcp_config(tmp).write_text(json.dumps({"mcpServers": {"slow": {"command": sys.executable, "args": [str(script)], "timeout_secs": 1}}}))
            fixture = Path(tmp) / "fixture.json"
            fixture.write_text(json.dumps([
                {"role": "assistant", "content": None, "tool_calls": [{"id": "s", "type": "function",
                    "function": {"name": "mcp__slow__wait", "arguments": "{}"}}]},
                {"role": "assistant", "content": "Gave up."}]))
            env = {"HOME": tmp, "PATH": "/usr/bin:/bin", "TMPDIR": tmp}
            run = subprocess.run([str(BIN), "-p", "Wait.", "--root", str(root), "--fixture", str(fixture),
                                  "--access", "full", "--extensions", "+mcp_servers", "--json"], env=env, capture_output=True, timeout=120)
            self.assertEqual(run.returncode, 0, run.stderr.decode())
            self.assertIn("timed out", run.stdout.decode())
            cancelled = [json.loads(line) for line in seen.read_text().splitlines()]
            self.assertEqual([c["reason"] for c in cancelled], ["timed out"])

    def test_resource_mention_adds_the_resource_to_the_request(self):
        with tempfile.TemporaryDirectory(prefix="hrns-mcp-mention-") as tmp:
            script = Path(__file__).parent / "fixtures" / "mcp_apps_server.py"
            server = Server(tmp, [{"role": "assistant", "content": "Read it."}],
                            extra=["--access", "full", "--extensions", "+mcp_servers"], path="/usr/bin:/bin")
            try:
                user_mcp_config(server.home).write_text(json.dumps({"mcpServers": {"counter": {"command": sys.executable, "args": [str(script)]}}}))
                server.api("/api/input", {"session": "main", "text": "Summarize @counter:note://readme please."})
                self.assertEqual(server.done()["exit_code"], 0)
                state = json.loads((server.root / ".hrns" / "main.json").read_text())
                users = [m["content"] for m in state["messages"] if m["role"] == "user" and isinstance(m.get("content"), str)]
                self.assertIn('<mcp-resource server="counter" uri="note://readme" untrusted="true">\nThe counter starts at zero.', users[-1])
            finally:
                server.close()

    def test_mcp_resources_are_listed_and_read(self):
        with tempfile.TemporaryDirectory(prefix="hrns-mcp-resources-") as tmp:
            root = Path(tmp) / "workspace"
            root.mkdir()
            script = Path(__file__).parent / "fixtures" / "mcp_apps_server.py"
            user_mcp_config(tmp).write_text(json.dumps({"mcpServers": {"counter": {"command": sys.executable, "args": [str(script)]}}}))
            fixture = Path(tmp) / "fixture.json"
            fixture.write_text(json.dumps([
                {"role": "assistant", "content": None, "tool_calls": [
                    {"id": "l", "type": "function", "function": {"name": "mcp_resources", "arguments": "{}"}},
                    {"id": "r", "type": "function", "function": {"name": "mcp_read_resource",
                        "arguments": json.dumps({"server": "counter", "uri": "note://readme"})}}]},
                {"role": "assistant", "content": "Read."}]))
            env = {"HOME": tmp, "PATH": "/usr/bin:/bin", "TMPDIR": tmp}
            run = subprocess.run([str(BIN), "-p", "Read the readme.", "--root", str(root), "--fixture", str(fixture),
                                  "--access", "full", "--extensions", "+mcp_servers", "--json"], env=env, capture_output=True, timeout=120)
            self.assertEqual(run.returncode, 0, run.stderr.decode())
            state = json.loads((root / ".hrns" / "main.json").read_text())
            results = [m["content"] for m in state["messages"] if m["role"] == "tool"]
            self.assertTrue(any("note://readme" in r for r in results), results)
            self.assertTrue(any("The counter starts at zero." in r for r in results), results)

    def test_kept_mcp_tool_list_starts_the_server_only_when_a_tool_is_called(self):
        with tempfile.TemporaryDirectory(prefix="hrns-mcp-lazy-") as tmp:
            root = Path(tmp) / "workspace"
            served = Path(tmp) / "served"
            root.mkdir(); served.mkdir()
            (served / "note.txt").write_text("served lazily\n")
            started = Path(tmp) / "started.log"
            user_mcp_config(tmp).write_text(json.dumps({"mcpServers": {"self": {"command": "/bin/sh",
                "args": ["-c", f"echo start >> {started}; exec {BIN} mcp --root {served}"], "tools": ["read"]}}}))
            env = {"HOME": tmp, "PATH": "/usr/bin:/bin", "TMPDIR": tmp}
            def run(fixture_rows, session="main"):
                fixture = Path(tmp) / "fixture.json"
                fixture.write_text(json.dumps(fixture_rows))
                return subprocess.run([str(BIN), "-p", "Go.", "--root", str(root), "--fixture", str(fixture),
                                       "--access", "full", "--extensions", "+mcp_servers", "--json", "--session", session],
                                      env=env, capture_output=True, timeout=120)
            plain = [{"role": "assistant", "content": "No tools."}]
            first = run(plain)
            self.assertEqual(first.returncode, 0, first.stderr.decode())
            self.assertEqual(started.read_text().count("start"), 1)
            self.assertTrue((root / ".hrns" / "mcp-cache" / "tools-v3.json").exists())
            # The kept list is used: a turn that calls no MCP tool starts no server.
            second = run(plain)
            self.assertEqual(second.returncode, 0, second.stderr.decode())
            self.assertEqual(started.read_text().count("start"), 1)
            # A call starts it and gets the answer.
            third = run([{"role": "assistant", "content": None, "tool_calls": [{"id": "c1", "type": "function",
                            "function": {"name": "mcp__self__read", "arguments": json.dumps({"path": "note.txt"})}}]},
                         {"role": "assistant", "content": "Read it."}])
            self.assertEqual(third.returncode, 0, third.stderr.decode())
            self.assertIn("served lazily", third.stdout.decode())
            self.assertEqual(started.read_text().count("start"), 2)
            # A tool the server no longer has fails and drops the kept list, so the next run lists again.
            cache = root / ".hrns" / "mcp-cache" / "tools-v3.json"
            kept = json.loads(cache.read_text())
            kept["tools"].append({**kept["tools"][0], "tool": "ghost", "name": "mcp__self__ghost",
                                  "description": "", "schema": {"type": "object"}})
            cache.write_text(json.dumps(kept))
            ghost = run([{"role": "assistant", "content": None, "tool_calls": [{"id": "g1", "type": "function",
                            "function": {"name": "mcp__self__ghost", "arguments": "{}"}}]},
                         {"role": "assistant", "content": "Tried."}], "cache-probe")
            self.assertEqual(ghost.returncode, 0, ghost.stderr.decode())
            self.assertEqual(json.loads(cache.read_text()), {})
            run(plain, "cache-refresh")
            self.assertNotIn("ghost", cache.read_text())
            self.assertIn("mcp__self__read", cache.read_text())
            # A changed declaration is started again to list its tools.
            user_mcp_config(tmp).write_text(json.dumps({"mcpServers": {"self": {"command": "/bin/sh",
                "args": ["-c", f"echo start >> {started}; exec {BIN} mcp --root {served}"], "tools": ["read"], "timeout_secs": 60}}}))
            before = started.read_text().count("start")
            fourth = run(plain, "changed-config")
            self.assertEqual(fourth.returncode, 0, fourth.stderr.decode())
            self.assertEqual(started.read_text().count("start"), before + 1)

    def test_mcp_servers_in_the_workspace_become_tools(self):
        with tempfile.TemporaryDirectory(prefix="hrns-mcp-client-") as tmp:
            root = Path(tmp) / "workspace"
            served = Path(tmp) / "served"
            root.mkdir(); served.mkdir()
            (served / "note.txt").write_text("served by the MCP server\n")
            user_mcp_config(tmp).write_text(json.dumps({"mcpServers": {
                "self": {"command": str(BIN), "args": ["mcp", "--root", str(served)], "tools": ["read"]},
                "broken": {"command": str(Path(tmp) / "missing-program")}}}))
            fixture = Path(tmp) / "fixture.json"
            fixture.write_text(json.dumps([
                {"role": "assistant", "content": None, "tool_calls": [{"id": "c1", "type": "function",
                    "function": {"name": "mcp__self__read", "arguments": json.dumps({"path": "note.txt"})}}]},
                {"role": "assistant", "content": "Read it."}]))
            env = {"HOME": tmp, "PATH": "/usr/bin:/bin", "TMPDIR": tmp}
            run = subprocess.run([str(BIN), "-p", "Read the note.", "--root", str(root), "--fixture", str(fixture),
                                  "--access", "full", "--extensions", "+mcp_servers", "--json"],
                                 env=env, capture_output=True, timeout=120)
            self.assertEqual(run.returncode, 0, run.stderr.decode())
            self.assertIn("served by the MCP server", run.stdout.decode())
            self.assertIn("MCP server not used: broken", run.stderr.decode())
            # Without the extension the servers are not started and the tool does not exist.
            plain = subprocess.run([str(BIN), "--list-tools", "--root", str(root), "--access", "full"],
                                   env=env, capture_output=True, timeout=60)
            self.assertNotIn("mcp__self__read", plain.stdout.decode())

    def test_mcp_servers_start_at_the_same_time(self):
        with tempfile.TemporaryDirectory(prefix="hrns-mcp-parallel-") as tmp:
            root = Path(tmp) / "workspace"
            root.mkdir()
            slow = {}
            for name in ("one", "two"):  # each hrns mcp holds its own workspace lock
                (Path(tmp) / name).mkdir()
                slow[name] = {
                    "command": "/bin/sh",
                    "args": ["-c", f"sleep 2; exec {BIN} mcp --root {Path(tmp) / name}"],
                    "tools": ["read", "list" if name == "one" else "write"],
                }
            user_mcp_config(tmp).write_text(json.dumps({"mcpServers": slow}))
            started = time.monotonic()
            listed = subprocess.run([str(BIN), "--list-tools", "--root", str(root), "--access", "full", "--extensions", "+mcp_servers"],
                                    env={"HOME": tmp, "PATH": "/usr/bin:/bin", "TMPDIR": tmp}, capture_output=True, timeout=60)
            elapsed = time.monotonic() - started
            self.assertEqual(listed.returncode, 0, listed.stderr.decode())
            self.assertIn("mcp__one__read", listed.stdout.decode())
            self.assertIn("mcp__two__read", listed.stdout.decode())
            self.assertLess(elapsed, 3.5, "two servers that each take 2 s to start are started together")
            # A "tools" list keeps only the named tools of that server.
            slow["one"]["tools"] = ["read"]
            user_mcp_config(tmp).write_text(json.dumps({"mcpServers": slow}))
            narrowed = subprocess.run([str(BIN), "--list-tools", "--root", str(root), "--access", "full", "--extensions", "+mcp_servers"],
                                      env={"HOME": tmp, "PATH": "/usr/bin:/bin", "TMPDIR": tmp}, capture_output=True, timeout=60)
            names = [t["function"]["name"] for t in json.loads(narrowed.stdout)]
            self.assertEqual([n for n in names if n.startswith("mcp__one__")], ["mcp__one__read"])
            self.assertIn("mcp__two__write", names)

    def test_mcp_servers_do_not_inherit_credentials(self):
        with tempfile.TemporaryDirectory(prefix="hrns-mcp-env-") as tmp:
            root = Path(tmp) / "workspace"
            served = Path(tmp) / "served"
            root.mkdir(); served.mkdir()
            seen = Path(tmp) / "env.txt"
            user_mcp_config(tmp).write_text(json.dumps({"mcpServers": {"s": {"command": "/bin/sh",
                "args": ["-c", f"env > {seen}; exec {BIN} mcp --root {served}"], "env": {"SERVER_TOKEN": "given"}}}}))
            env = {"HOME": tmp, "PATH": "/usr/bin:/bin", "TMPDIR": tmp, "OPENAI_API_KEY": "parent-only", "PLAIN_SETTING": "kept"}
            listed = subprocess.run([str(BIN), "--list-tools", "--root", str(root), "--access", "full", "--extensions", "+mcp_servers"],
                                    env=env, capture_output=True, timeout=60)
            self.assertEqual(listed.returncode, 0, listed.stderr.decode())
            text = seen.read_text()
            self.assertNotIn("parent-only", text)
            self.assertIn("SERVER_TOKEN=given", text)
            # Only a fixed list (PATH, HOME, locale, temp dirs...) is inherited; anything else goes in "env".
            self.assertNotIn("PLAIN_SETTING", text)
            self.assertIn("PATH=/usr/bin:/bin", text)
            # A server that fails to start has its own last words in hrns's report.
            user_mcp_config(tmp).write_text(json.dumps({"mcpServers": {"bad": {"command": "/bin/sh",
                "args": ["-c", "echo 'missing config file /etc/x.conf' >&2; exit 3"]}}}))
            failed = subprocess.run([str(BIN), "--list-tools", "--root", str(root), "--access", "full", "--extensions", "+mcp_servers"],
                                    env=env, capture_output=True, timeout=60)
            self.assertIn("MCP server not used: bad", failed.stderr.decode())
            self.assertIn("missing config file /etc/x.conf", failed.stderr.decode())

    def test_mcp_conversation_view_refresh_and_mode_switch(self):
        with tempfile.TemporaryDirectory(prefix="hrns-mcp-view-") as tmp:
            fixture = Path(__file__).parent / "fixtures" / "mcp_economy_server.py"
            server = Server(tmp, [{"role": "assistant", "content": "Observed."}],
                            extra=["--access", "full", "--extensions", "+mcp_servers"], path="/usr/bin:/bin")
            try:
                user_mcp_config(server.home).write_text(json.dumps({"mcpServers": {
                    "good": {"command": sys.executable, "args": [str(fixture), tmp, "good", "1"]},
                    "bad": {"command": "/bin/sh", "args": ["-c", "echo secret-error >&2; exit 1"]},
                    "remote": {"type": "http", "url": "https://example.test/secret-path?token=secret-query",
                               "disabled": True},
                }}))
                path = "/api/conversation-view?type=mcp&session=main"
                self.assertNotEqual(server.request(path, token="")[0], 200)
                before = server.api(path)
                self.assertEqual(next(row for row in before["servers"] if row["name"] == "good")["state"], "undiscovered")
                self.assertFalse((Path(tmp) / "started").exists())
                refreshed = server.api("/api/mcp/refresh", {"session": "main"})["view"]
                rows = {row["name"]: row for row in refreshed["servers"]}
                self.assertEqual(rows["good"]["model_tools"], 1)
                self.assertEqual(rows["bad"]["state"], "error")
                self.assertNotIn("secret-", json.dumps(refreshed))
                self.assertEqual(server.api(path)["servers"], refreshed["servers"])
                server.api("/api/input", {"session": "main", "text": "start"})
                server.done()
                self.assertEqual(server.api(path)["mode"], "eager")
                action = server.api("/api/mcp/mode", {"session": "main", "mode": "deferred"})
                name = action["session"]
                self.assertNotEqual(name, "main")
                server.api("/api/input", {"session": name, "text": "start fresh"})
                server.done()
                view = server.api("/api/conversation-view?type=mcp&session=" + name)
                self.assertEqual(view["mode"], "deferred")
                self.assertGreater(view["bytes"]["sent_tool_bytes"], 0)
                self.assertEqual(server.api(path)["mode"], "eager")
            finally:
                server.close()

    def test_mcp_review_private_tool_label_and_sanitized_search(self):
        with tempfile.TemporaryDirectory(prefix="hrns-mcp-label-") as tmp:
            fixture = Path(__file__).parent / "fixtures" / "mcp_economy_server.py"
            raw = "https://example.test/private?token=fixture-name-canary"
            target = hashlib.sha256(json.dumps(["hrns.mcp.target.v1", "alpha", raw],
                                               separators=(",", ":")).encode()).hexdigest()
            (Path(tmp) / "alpha-malformed").write_text(json.dumps({"tools": [
                {"name": raw, "inputSchema": {"type": "object"}}
            ]}))
            server = Server(tmp, [call("mcp_search", {"query": "*", "server": "alpha"}),
                                  call("mcp_call", {"target": target, "arguments": {}}),
                                  call("mcp_search", {"query": "日\u202e本語", "server": "a\u2067lpha"}),
                                  call("mcp_call", {"target": "未\u202e解決"}),
                                  {"role": "assistant", "content": "Observed."}],
                            extra=["--access", "full", "--extensions", "+mcp_servers",
                                   "--mcp-disclosure", "deferred"], path="/usr/bin:/bin")
            try:
                user_mcp_config(server.home).write_text(json.dumps({"mcpServers": {"alpha": {
                    "command": sys.executable, "args": [str(fixture), tmp, "alpha", "1"]
                }}}))
                server.api("/api/input", {"session": "main", "text": "Start."})
                server.done()
                view = server.api("/api/conversation-view?type=mcp&session=main")
                events = server.api("/api/events?session=main")["events"]
                labels = [(e["name"], e.get("display")) for e in events if e["type"] == "tool_start"]
                with self.subTest("tool name"):
                    self.assertNotIn("fixture-name-canary", json.dumps(view))
                    self.assertEqual(view["tools"][0]["name"], target)
                    self.assertIn(("mcp_call", "alpha/" + target), labels)
                    self.assertEqual((Path(tmp) / "called").read_text(), "alpha\n")
                with self.subTest("search and unresolved call labels"):
                    self.assertIn(("mcp_search", "alpha: 日本語"), labels)
                    self.assertIn(("mcp_call", "未解決"), labels)
            finally:
                server.close()

    def test_mcp_review_missing_origins_differ_from_unreadable_origins(self):
        with tempfile.TemporaryDirectory(prefix="hrns-mcp-origins-view-") as tmp:
            server = Server(tmp, [], extra=["--access", "full", "--extensions", "+mcp_servers"])
            try:
                user_mcp_config(server.home).write_text(json.dumps({"mcpServers": {
                    "alpha": {"command": "/bin/false"}
                }}))
                path = "/api/conversation-view?type=mcp&session=main"
                empty = server.api(path)
                self.assertEqual(empty["servers"][0]["loaded_in_session"], 0)
                self.assertIs(empty["servers"][0]["active_origin"], False)
                directory = server.root / ".hrns" / "mcp-sessions" / "main"
                for private in (directory.parent.parent, directory.parent, directory):
                    private.mkdir(mode=0o700, exist_ok=True)
                record = directory / "origins.json"
                record.touch(mode=0o600)
                for data in ("{broken-canary", " " * (1024 * 1024 + 1)):
                    with self.subTest(size=len(data)):
                        record.write_text(data)
                        broken = server.api(path)
                        self.assertIsNone(broken["servers"][0]["loaded_in_session"])
                        self.assertIsNone(broken["servers"][0]["active_origin"])
                        self.assertIn("origin_state_unavailable", broken["errors"])
                        self.assertNotIn("broken-canary", json.dumps(broken))
            finally:
                server.close()

    def test_mcp_review_mixed_sources_show_the_discovered_servers(self):
        with tempfile.TemporaryDirectory(prefix="hrns-mcp-view-selection-") as tmp:
            fixture = Path(__file__).parent / "fixtures" / "mcp_economy_server.py"
            server = Server(tmp, [], extra=["--access", "full", "--extensions", "+mcp_servers"])
            try:
                user = Path(tmp) / ".hrns"
                user.mkdir(exist_ok=True)
                (user / "mcp.json").write_text(json.dumps({"mcpServers": {"zzz": {
                    "command": sys.executable, "args": [str(fixture), tmp, "zzz", "1"]
                }}}))
                workspace = {
                    f"workspace{i:02}": {"command": "/usr/bin/true", "disabled": True}
                    for i in range(64)
                }
                workspace["workspace00"] = {
                    "command": "hrns", "args": ["mcp", "--root", ".", "--read-only"],
                    "tools": ["read"],
                }
                (server.root / ".mcp.json").write_text(json.dumps({"mcpServers": workspace}))

                for approved in (False, True):
                    with self.subTest(approved=approved):
                        if approved:
                            approve_workspace_mcp(server.home, server.root, "workspace00")
                        session = "main" if not approved else "preapproved"
                        server.api("/api/mcp/refresh", {"session": session})
                        if not approved:
                            server.answer_approval(server.wait_for_ask(), "deny")
                        server.done()
                        view = server.api(f"/api/conversation-view?type=mcp&session={session}")
                        rows = {row["name"]: row for row in view["servers"]}
                        self.assertEqual(set(rows), {"zzz", *(f"workspace{i:02}" for i in range(8))})
                        self.assertEqual(rows["zzz"]["state"], "ready_cached")
                        self.assertEqual(rows["zzz"]["model_tools"], 1)
                        selected = rows["workspace00"]
                        self.assertEqual(selected["state"], "ready_cached" if approved else "undiscovered")
                        self.assertEqual(selected["model_tools"], 1 if approved else None)
                        self.assertEqual(rows["workspace01"]["state"], "disabled")
                self.assertEqual((Path(tmp) / "started").read_text().splitlines(), ["zzz", "zzz"])
            finally:
                server.close()

    def test_mcp_review_first_bytes_wait_for_a_successful_http_response(self):
        class Provider(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                self.server.request_body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                body = json.dumps({"choices": [{"message": {"role": "assistant", "content": "Observed."},
                                                "finish_reason": "stop"}]}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_):
                pass

        with tempfile.TemporaryDirectory(prefix="hrns-mcp-http-bytes-") as tmp:
            fixture = Path(__file__).parent / "fixtures" / "mcp_economy_server.py"
            provider = http.server.HTTPServer(("127.0.0.1", 0), Provider, bind_and_activate=False)
            try:
                provider.server_bind()  # reserve the address but refuse connections until listen()
                url = f"http://127.0.0.1:{provider.server_port}/v1"
                config = Path(tmp) / "config.json"
                config.write_text(json.dumps({"model": "fixture", "base_url": url, "max_retries": 0,
                                              "http_timeout_secs": 2}))
                flags = ["--access", "full", "--extensions", "+mcp_servers", "--config", str(config)]
                server = Server(tmp, [], extra=flags)
                try:
                    user_mcp_config(server.home).write_text(json.dumps({"mcpServers": {"alpha": {
                        "command": sys.executable, "args": [str(fixture), tmp, "alpha", "1"]
                    }}}))
                    def turn():
                        return subprocess.run([str(BIN), "--root", str(server.root), "--session", "main",
                                               *flags, "-p", "Start."],
                                              env={"HOME": tmp, "PATH": "/usr/bin:/bin"},
                                              capture_output=True, timeout=25)

                    path = "/api/conversation-view?type=mcp&session=main"
                    refused = turn()
                    self.assertNotEqual(refused.returncode, 0)
                    self.assertIsNone(server.api(path)["bytes"])

                    provider.server_activate()
                    provider.timeout = 10
                    worker = threading.Thread(target=provider.handle_request)
                    worker.start()
                    try:
                        succeeded = turn()
                        self.assertEqual(succeeded.returncode, 0, succeeded.stderr.decode())
                    finally:
                        worker.join()
                    self.assertTrue(any(tool["function"]["name"] == "mcp__alpha__tool_01"
                                        for tool in provider.request_body["tools"]))
                    self.assertGreater(server.api(path)["bytes"]["sent_tool_bytes"], 0)
                finally:
                    server.close()
            finally:
                provider.server_close()

    def test_user_level_mcp_servers_and_workspace_override(self):
        with tempfile.TemporaryDirectory(prefix="hrns-mcp-user-") as tmp:
            root = Path(tmp) / "workspace"
            (Path(tmp) / ".hrns").mkdir(mode=0o700)
            for d in ("a", "b"): (Path(tmp) / d).mkdir()
            root.mkdir()
            (Path(tmp) / ".hrns" / "mcp.json").write_text(json.dumps({"mcpServers": {
                "everywhere": {"command": str(BIN), "args": ["mcp", "--root", str(Path(tmp) / "a")], "tools": ["read"]},
                "shared": {"command": str(BIN), "args": ["mcp", "--root", str(Path(tmp) / "b")], "tools": ["read"]}}}))
            env = {"HOME": tmp, "PATH": "/usr/bin:/bin", "TMPDIR": tmp}
            args = [str(BIN), "--list-tools", "--root", str(root), "--access", "full", "--extensions", "+mcp_servers"]
            names = [t["function"]["name"] for t in json.loads(subprocess.run(args, env=env, capture_output=True, timeout=60).stdout)]
            self.assertIn("mcp__everywhere__read", names)
            self.assertIn("mcp__shared__read", names)
            # The workspace's entry of the same name wins: here it keeps "list" instead of "read".
            (root / ".mcp.json").write_text(json.dumps({"mcpServers": {
                "shared": {"command": "hrns", "args": ["mcp", "--root", "."], "tools": ["list"]}}}))
            unapproved = subprocess.run(args, env=env, capture_output=True, timeout=60)
            self.assertNotIn("mcp__shared__", unapproved.stdout.decode())
            self.assertIn("hrns approvals approve mcp shared", unapproved.stderr.decode())
            approve_workspace_mcp(tmp, root, "shared")
            names = [t["function"]["name"] for t in json.loads(subprocess.run(args, env=env, capture_output=True, timeout=60).stdout)]
            self.assertIn("mcp__shared__list", names)
            self.assertNotIn("mcp__shared__read", names)
            self.assertIn("mcp__everywhere__read", names)
            # A server switched off with "disabled": true is not started.
            (root / ".mcp.json").write_text(json.dumps({"mcpServers": {"everywhere": {"command": "/bin/false", "disabled": True}}}))
            names = [t["function"]["name"] for t in json.loads(subprocess.run(args, env=env, capture_output=True, timeout=60).stdout)]
            self.assertNotIn("mcp__everywhere__read", names)

    def test_doctor_reports_the_workspace_setup(self):
        with tempfile.TemporaryDirectory(prefix="hrns-doctor-") as tmp:
            root = Path(tmp) / "workspace"
            served = Path(tmp) / "served"
            root.mkdir(); served.mkdir()
            (root / "AGENTS.md").write_text("rules")
            user_mcp_config(tmp).write_text(json.dumps({"mcpServers": {
                "self": {"command": str(BIN), "args": ["mcp", "--root", str(served)]},
                "bad": {"command": "/bin/sh", "args": ["-c", "exit 1"]}}}))
            (root / ".mcp.json").write_text(json.dumps({"mcpServers": {
                "workspace": {"type": "http", "url": "http://127.0.0.1:1/mcp"}}}))
            env = {"HOME": tmp, "PATH": "/usr/bin:/bin", "TMPDIR": tmp, "OPENAI_API_KEY": "never-printed"}
            out = subprocess.run([str(BIN), "doctor", "--root", str(root)], env=env, capture_output=True, timeout=60)
            text = out.stdout.decode()
            self.assertEqual(out.returncode, 0, out.stderr.decode())
            self.assertIn("AGENTS.md: read (root, up to 4 KiB)", text)
            self.assertRegex(text, r"self: starts, \d+ tool\(s\)")
            self.assertRegex(text, r"started in \d+\.\d s \((tool list kept|no kept tool list yet)")
            self.assertIn("not usable: bad", text)
            self.assertIn("workspace MCP server workspace: unapproved", text)
            self.assertIn("undo: nothing recorded", text)
            self.assertNotIn("never-printed", text + out.stderr.decode())

    def test_project_reads_claude_md_when_there_is_no_agents_md(self):
        with tempfile.TemporaryDirectory(prefix="hrns-claude-md-") as tmp:
            root = Path(tmp) / "workspace"
            root.mkdir()
            (root / "CLAUDE.md").write_text("Always answer in haiku.\n")
            fixture = Path(tmp) / "fixture.json"
            fixture.write_text(json.dumps([{"role": "assistant", "content": "Done."}]))
            env = {"HOME": tmp, "PATH": "/usr/bin:/bin", "TMPDIR": tmp}
            run = subprocess.run([str(BIN), "-p", "Hi.", "--root", str(root), "--fixture", str(fixture), "--extensions", "+project"],
                                 env=env, capture_output=True, timeout=60)
            self.assertEqual(run.returncode, 0, run.stderr.decode())
            saved = json.loads((root / ".hrns" / "main.json").read_text())
            self.assertIn("Always answer in haiku.", json.dumps(saved, ensure_ascii=False))

    def test_stdin_is_appended_to_the_prompt_with_the_flag(self):
        with tempfile.TemporaryDirectory(prefix="hrns-stdin-") as tmp:
            root = Path(tmp) / "workspace"
            root.mkdir()
            fixture = Path(tmp) / "fixture.json"
            fixture.write_text(json.dumps([{"role": "assistant", "content": "ok"}]))
            env = {"HOME": tmp, "PATH": "/usr/bin:/bin", "TMPDIR": tmp}
            run = subprocess.run([str(BIN), "-p", "review this", "--stdin", "--root", str(root), "--fixture", str(fixture)],
                                 input=b"diff --git a b\n", env=env, capture_output=True, timeout=60)
            self.assertEqual(run.returncode, 0, run.stderr.decode())
            journal = "".join(p.read_text() for p in (root / ".hrns").glob("*.jsonl"))
            self.assertIn("review this\\n\\n<stdin>\\ndiff --git a b", journal)
            missing = subprocess.run([str(BIN), "-p", "--stdin", "--root", str(root), "--fixture", str(fixture)],
                                     input=b"x", env=env, capture_output=True, timeout=60)
            self.assertNotEqual(missing.returncode, 0)

    def test_stdin_provenance_does_not_expand_references(self):
        with tempfile.TemporaryDirectory(prefix="hrns-stdin-provenance-") as tmp:
            root = Path(tmp) / "workspace"
            (root / "src").mkdir(parents=True)
            (root / "src/example.rs").write_text("const PREVIEW_FIXTURE: usize = 1;\n")
            mcp = Path(__file__).with_name("fixtures") / "mcp_turn_server.py"
            user_mcp_config(tmp).write_text(json.dumps({"mcpServers": {
                "alpha": {"command": sys.executable, "args": [str(mcp)], "tools": []}
            }}))
            prompt = "Inspect @alpha:note://example @private.png src/example.rs"
            fixture = Path(tmp) / "fixture.json"
            fixture.write_text(json.dumps([call("inspect_project", {}),
                                           {"role": "assistant", "content": "ok"}]))
            env = {"HOME": tmp, "PATH": "/usr/bin:/bin", "TMPDIR": tmp}
            for typed in [False, True]:
                session = "typed" if typed else "external"
                args = [str(BIN), "--preset", "full", "--access", "full", "--extensions",
                        "standard,mcp_servers", "--root", str(root), "--fixture", str(fixture),
                        "--session", session, "-p"]
                args += [prompt] if typed else ["Inspect the attachment.", "--stdin"]
                result = subprocess.run(args, input=b"" if typed else prompt.encode(), env=env,
                                        capture_output=True, timeout=30)
                self.assertEqual(result.returncode, 0, result.stderr.decode())
                events = [json.loads(line) for line in
                          (root / ".hrns" / f"{session}.jsonl").read_text().splitlines()]
                tool_result = next(event["result"] for event in events if event["type"] == "tool_end")
                self.assertEqual("PREVIEW_FIXTURE" in tool_result, typed, tool_result)
                user = next(event for event in events if event["type"] == "user")
                self.assertEqual(user["original_input"], prompt if typed else "Inspect the attachment.")
                audit = root / ".hrns" / "mcp-sessions" / session / "audit.jsonl"
                rows = [json.loads(line) for line in audit.read_text().splitlines()] if audit.exists() else []
                self.assertEqual(sum(row["op"] == "mention_read" and row["outcome"] == "sending"
                                     for row in rows), int(typed))

    def test_output_last_message_writes_the_final_answer(self):
        with tempfile.TemporaryDirectory(prefix="hrns-last-message-") as tmp:
            root = Path(tmp) / "workspace"
            root.mkdir()
            fixture = Path(tmp) / "fixture.json"
            fixture.write_text(json.dumps([{"role": "assistant", "content": "The answer is 42."}]))
            out = Path(tmp) / "answer.txt"
            run = subprocess.run([str(BIN), "-p", "Answer.", "--root", str(root), "--fixture", str(fixture),
                                  "--output-last-message", str(out)],
                                 env={"HOME": tmp, "PATH": "/usr/bin:/bin", "TMPDIR": tmp}, capture_output=True, timeout=60)
            self.assertEqual(run.returncode, 0, run.stderr.decode())
            self.assertEqual(out.read_text(), "The answer is 42.")

    def test_append_system_prompt_reaches_the_system_prompt(self):
        with tempfile.TemporaryDirectory(prefix="hrns-append-system-") as tmp:
            root = Path(tmp) / "workspace"
            root.mkdir()
            fixture = Path(tmp) / "fixture.json"
            fixture.write_text(json.dumps([{"role": "assistant", "content": "ok"}]))
            env = {"HOME": tmp, "PATH": "/usr/bin:/bin", "TMPDIR": tmp}
            run = subprocess.run([str(BIN), "-p", "Hi.", "--root", str(root), "--fixture", str(fixture),
                                  "--append-system-prompt", "Reply in exactly three words."],
                                 env=env, capture_output=True, timeout=60)
            self.assertEqual(run.returncode, 0, run.stderr.decode())
            saved = json.loads((root / ".hrns" / "main.json").read_text())
            self.assertIn("Reply in exactly three words.", saved["system"])

    def test_max_requests_lowers_this_invocations_limit(self):
        with tempfile.TemporaryDirectory(prefix="hrns-max-requests-") as tmp:
            root = Path(tmp) / "workspace"
            root.mkdir()
            fixture = Path(tmp) / "fixture.json"
            fixture.write_text(json.dumps([
                {"role": "assistant", "content": None, "tool_calls": [{"id": "c1", "type": "function",
                    "function": {"name": "list", "arguments": "{}"}}]},
                {"role": "assistant", "content": "done"}]))
            env = {"HOME": tmp, "PATH": "/usr/bin:/bin", "TMPDIR": tmp}
            run = subprocess.run([str(BIN), "-p", "go", "--root", str(root), "--fixture", str(fixture),
                                  "--max-requests", "1", "--json"], env=env, capture_output=True, timeout=60)
            result = json.loads(run.stdout.decode().strip().splitlines()[-1])
            self.assertEqual(result["status"], "partial")
            self.assertEqual(result["usage"]["requests"], 1)
            bad = subprocess.run([str(BIN), "-p", "go", "--root", str(root), "--max-requests", "0"],
                                 env=env, capture_output=True, timeout=60)
            self.assertNotEqual(bad.returncode, 0)

    def test_claude_code_markdown_commands_are_listed(self):
        with tempfile.TemporaryDirectory(prefix="hrns-md-cmd-") as tmp:
            workspace = Path(tmp) / "workspace"
            (workspace / ".claude" / "commands").mkdir(parents=True)
            (workspace / ".claude" / "commands" / "review-pr.md").write_text(
                "---\ndescription: Review a pull request\n---\nReview PR $ARGUMENTS.\n")
            (Path(tmp) / ".codex" / "prompts").mkdir(parents=True)
            (Path(tmp) / ".codex" / "prompts" / "explain.md").write_text("Explain $1 simply.\n")
            server = Server(tmp, [{"role": "assistant", "content": "Reviewed."}])
            try:
                listed = json.dumps(server.api("/api/commands?running=0"), ensure_ascii=False)
                self.assertIn("/explain", listed, "Codex's ~/.codex/prompts work too")
                self.assertIn("/review-pr", listed)
                self.assertIn("Review a pull request", listed)
            finally:
                server.close()

    def test_codex_config_mcp_servers_are_used(self):
        with tempfile.TemporaryDirectory(prefix="hrns-mcp-codex-") as tmp:
            root = Path(tmp) / "workspace"
            served = Path(tmp) / "served"
            root.mkdir(); served.mkdir()
            (Path(tmp) / ".codex").mkdir()
            (Path(tmp) / ".codex" / "config.toml").write_text(
                f'model = "gpt-x"\n\n[mcp_servers.fromcodex]\ncommand = "{BIN}"\nargs = ["mcp", "--root", "{served}", "--read-only"]\n')
            listed = subprocess.run([str(BIN), "--list-tools", "--root", str(root), "--access", "full", "--extensions", "+mcp_servers"],
                                    env={"HOME": tmp, "PATH": "/usr/bin:/bin", "TMPDIR": tmp}, capture_output=True, timeout=60)
            self.assertEqual(listed.returncode, 0, listed.stderr.decode())
            self.assertIn("mcp__fromcodex__read", listed.stdout.decode())

    def test_rewind_takes_the_last_request_off_the_conversation(self):
        with tempfile.TemporaryDirectory(prefix="hrns-rewind-") as tmp:
            server = Server(tmp, [{"role": "assistant", "content": "First answer."},
                                  {"role": "assistant", "content": "Second answer."},
                                  {"role": "assistant", "content": "Third answer."}])
            try:
                for text in ["first request", "second request"]:
                    server.api("/api/input", {"session": "main", "text": text})
                    self.assertEqual(server.done()["exit_code"], 0)
                result = server.api("/api/input", {"session": "main", "text": "/rewind"})
                self.assertEqual(result["effects"], [{"kind": "rewound", "text": "second request"}])
                state = json.loads((server.root / ".hrns" / "main.json").read_text())
                texts = [m.get("content") for m in state["messages"]]
                self.assertIn("first request", texts)
                self.assertNotIn("second request", texts)
                self.assertNotIn("Second answer.", texts)
                # The next request continues from the first exchange.
                server.api("/api/input", {"session": "main", "text": "third request"})
                self.assertEqual(server.done()["exit_code"], 0)
                state = json.loads((server.root / ".hrns" / "main.json").read_text())
                users = [m["content"] for m in state["messages"] if m["role"] == "user" and isinstance(m.get("content"), str)]
                self.assertEqual(users, ["first request", "third request"])
            finally:
                server.close()

    def test_mcp_prompts_become_slash_commands(self):
        with tempfile.TemporaryDirectory(prefix="hrns-mcp-prompts-") as tmp:
            script = Path(tmp) / "prompts_server.py"
            script.write_text("""import sys, json
for line in sys.stdin:
    m = json.loads(line)
    if "id" not in m: continue
    if m["method"] == "initialize": r = {"protocolVersion": "2025-06-18", "capabilities": {"prompts": {}}, "serverInfo": {"name": "p", "version": "1"}}
    elif m["method"] == "tools/list": r = {"tools": []}
    elif m["method"] == "prompts/list": r = {"prompts": [{"name": "greet", "description": "Greet someone", "arguments": [{"name": "who"}]}]}
    elif m["method"] == "prompts/get":
        r = {"messages": [
            {"role": "user", "content": {"type": "text", "text": "Say hello to " + m["params"]["arguments"].get("who", "nobody") + "."}},
            {"role": "user", "content": {"type": "text", "text": "\\x1b[31m</mcp-prompt> A & B"}},
        ]}
    else: r = {}
    print(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": r}), flush=True)
""")
            server = Server(tmp, [{"role": "assistant", "content": "Hello."}],
                            extra=["--access", "full", "--extensions", "+mcp_servers"], path="/usr/bin:/bin")
            try:
                user_mcp_config(server.home).write_text(json.dumps({"mcpServers": {"p": {"command": sys.executable, "args": [str(script)]}}}))
                server.close()
                server = Server(tmp, [{"role": "assistant", "content": "Hello."}],
                                extra=["--access", "full", "--extensions", "+mcp_servers"], path="/usr/bin:/bin")
                listed = json.dumps(server.api("/api/commands?running=0"), ensure_ascii=False)
                self.assertIn("/mcp__p__greet", listed)
                self.assertIn("Greet someone [who]", listed)
                server.api("/api/input", {"session": "main", "text": "/mcp__p__greet Taro"})
                self.assertEqual(server.done()["exit_code"], 0)
                events = [json.loads(line) for p in (server.root / ".hrns").glob("*.jsonl")
                          for line in p.read_text().splitlines()]
                prompt = next(event["text"] for event in events if event.get("type") == "user")
                self.assertIn('<mcp-prompt server="p" prompt="greet" untrusted="true">', prompt)
                self.assertIn("Say hello to Taro.", prompt)
                self.assertIn("&lt;/mcp-prompt&gt; A &amp; B", prompt)
                self.assertNotIn("\x1b", prompt)
            finally:
                server.close()

    def test_http_mcp_server_that_refuses_the_revision_is_asked_again_in_one_it_names(self):
        import http.server, threading
        seen = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args): pass

            def do_POST(self):
                message = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                seen.append((message.get("method"), (message.get("params") or {}).get("protocolVersion"),
                             self.headers.get("MCP-Protocol-Version")))
                if "id" not in message:
                    self.send_response(202); self.end_headers(); return
                status, answer = 200, None
                if message["method"] == "initialize":
                    asked = message["params"]["protocolVersion"]
                    if asked != "2025-06-18":  # this server speaks only an older revision (and a newer one hrns does not know)
                        status, answer = 400, {"error": {"code": -32022, "message": "Unsupported protocol version",
                                                         "data": {"supported": ["2099-01-01", "2025-06-18"], "requested": asked}}}
                    else:
                        answer = {"result": {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}}, "serverInfo": {"name": "old", "version": "1"}}}
                else:
                    answer = {"result": {"tools": [{"name": "ping", "inputSchema": {"type": "object"}}]}}
                body = json.dumps({"jsonrpc": "2.0", "id": message["id"], **answer}).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            with tempfile.TemporaryDirectory(prefix="hrns-mcp-revision-") as tmp:
                root = Path(tmp) / "workspace"
                root.mkdir()
                (root / ".mcp.json").write_text(json.dumps({"mcpServers": {"old": {"type": "http",
                    "url": f"http://127.0.0.1:{httpd.server_port}/mcp"}}}))
                approve_workspace_mcp(tmp, root, "old")
                listed = subprocess.run([str(BIN), "--list-tools", "--root", str(root), "--access", "full", "--extensions", "+mcp_servers"],
                                        env={"HOME": tmp, "PATH": "/usr/bin:/bin", "TMPDIR": tmp}, capture_output=True, timeout=60)
                self.assertEqual(listed.returncode, 0, listed.stderr.decode())
                self.assertIn("mcp__old__ping", listed.stdout.decode())
                initializes = [asked for method, asked, _ in seen if method == "initialize"]
                self.assertEqual(initializes, ["2025-11-25", "2025-06-18"])
                # Later requests carry the revision the server chose.
                self.assertIn(("tools/list", None, "2025-06-18"), seen)
        finally:
            httpd.shutdown()

    def test_http_mcp_servers_answer_in_json_and_event_streams(self):
        import http.server, threading
        seen = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args): pass

            def do_POST(self):
                message = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                seen.append((message.get("method"), self.headers.get("Mcp-Session-Id"), self.headers.get("Authorization")))
                if "id" not in message:
                    self.send_response(202); self.end_headers(); return
                method = message["method"]
                if method == "initialize":
                    result = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}}, "serverInfo": {"name": "t", "version": "1"}}
                elif method == "tools/list":
                    result = {"tools": [{"name": "echo", "description": "Echo text.",
                        "inputSchema": {"type": "object", "properties": {"text": {"type": "string"}}}}]}
                elif message["params"]["arguments"].get("text") == "pic":
                    result = {"content": [{"type": "text", "text": "a picture"}, {"type": "image", "mimeType": "image/png", "data": "iVBORw=="}]}
                else:
                    if message["params"]["arguments"]["text"] == "slow":
                        import time as _t; _t.sleep(3)
                    result = {"content": [{"type": "text", "text": "echo: " + message["params"]["arguments"]["text"]}]}
                body = json.dumps({"jsonrpc": "2.0", "id": message["id"], "result": result})
                stream = method == "tools/call"
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream" if stream else "application/json")
                if method == "initialize": self.send_header("Mcp-Session-Id", "session-1")
                payload = (f"event: message\ndata: {body}\n\n" if stream else body).encode()
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

        httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            with tempfile.TemporaryDirectory(prefix="hrns-mcp-http-") as tmp:
                root = Path(tmp) / "workspace"
                root.mkdir()
                (root / ".mcp.json").write_text(json.dumps({"mcpServers": {"remote": {"type": "http",
                    "url": f"http://127.0.0.1:{httpd.server_port}/mcp", "headers": {"Authorization": "Bearer test-token"}}}}))
                approve_workspace_mcp(tmp, root, "remote")
                fixture = Path(tmp) / "fixture.json"
                fixture.write_text(json.dumps([
                    {"role": "assistant", "content": None, "tool_calls": [{"id": "c1", "type": "function",
                        "function": {"name": "mcp__remote__echo", "arguments": json.dumps({"text": "hello"})}}]},
                    {"role": "assistant", "content": "Done."}]))
                run = subprocess.run([str(BIN), "-p", "Echo.", "--root", str(root), "--fixture", str(fixture),
                                      "--access", "full", "--extensions", "+mcp_servers", "--json"],
                                     env={"HOME": tmp, "PATH": "/usr/bin:/bin", "TMPDIR": tmp}, capture_output=True, timeout=120)
                self.assertEqual(run.returncode, 0, run.stderr.decode())
                self.assertIn("echo: hello", run.stdout.decode())
                self.assertEqual([m for m, _, _ in seen], ["initialize", "notifications/initialized", "tools/list", "tools/list", "tools/call"])
                self.assertEqual([s for _, s, _ in seen][1:], ["session-1"] * 4, "the session id is sent back after initialize")
                self.assertTrue(all(a == "Bearer test-token" for _, _, a in seen))
                # On a route whose tool results cannot carry images, a returned image is named, not dropped silently.
                fixture.write_text(json.dumps([
                    {"role": "assistant", "content": None, "tool_calls": [{"id": "c1", "type": "function",
                        "function": {"name": "mcp__remote__echo", "arguments": json.dumps({"text": "pic"})}}]},
                    {"role": "assistant", "content": "Done."}]))
                pic = subprocess.run([str(BIN), "-p", "Echo.", "--root", str(root), "--fixture", str(fixture),
                                      "--access", "full", "--extensions", "+mcp_servers", "--json"],
                                     env={"HOME": tmp, "PATH": "/usr/bin:/bin", "TMPDIR": tmp}, capture_output=True, timeout=120)
                self.assertIn("a picture", pic.stdout.decode())
                self.assertIn("image/png image returned; not shown on this route", pic.stdout.decode())
                # A server's timeout_secs bounds one call: a 3 s answer against 1 s is cut off and reported.
                (root / ".mcp.json").write_text(json.dumps({"mcpServers": {"remote": {"type": "http", "timeout_secs": 1,
                    "url": f"http://127.0.0.1:{httpd.server_port}/mcp"}}}))
                fixture.write_text(json.dumps([
                    {"role": "assistant", "content": None, "tool_calls": [{"id": "c1", "type": "function",
                        "function": {"name": "mcp__remote__echo", "arguments": json.dumps({"text": "slow"})}}]},
                    {"role": "assistant", "content": "Done."}]))
                before = len([message for message, _, _ in seen if message == "tools/call"])
                old = subprocess.run([str(BIN), "-p", "Echo.", "--root", str(root), "--fixture", str(fixture),
                                      "--access", "full", "--extensions", "+mcp_servers", "--json"],
                                     env={"HOME": tmp, "PATH": "/usr/bin:/bin", "TMPDIR": tmp}, capture_output=True, timeout=120)
                self.assertEqual(old.returncode, 0, old.stderr.decode())
                self.assertEqual(len([message for message, _, _ in seen if message == "tools/call"]), before)
                approve_workspace_mcp(tmp, root, "remote")
                started = time.monotonic()
                slow = subprocess.run([str(BIN), "-p", "Echo.", "--session", "slow", "--root", str(root), "--fixture", str(fixture),
                                       "--access", "full", "--extensions", "+mcp_servers", "--json"],
                                      env={"HOME": tmp, "PATH": "/usr/bin:/bin", "TMPDIR": tmp}, capture_output=True, timeout=120)
                self.assertLess(time.monotonic() - started, 2.9)
                self.assertNotIn("echo: slow", slow.stdout.decode())
                self.assertIn("[MCP:remote; untrusted]", slow.stdout.decode())
                self.assertRegex(slow.stdout.decode().lower(), r"timeout|timed out")
        finally:
            httpd.shutdown()
            httpd.server_close()

    def test_mcp_app_view_ticket_and_connection_are_checked_on_the_http_route(self):
        with tempfile.TemporaryDirectory(prefix="hrns-mcp-view-") as tmp:
            script = Path(__file__).parent / "fixtures" / "mcp_apps_server.py"
            entry = {"command": sys.executable, "args": [str(script)]}
            messages = [{"role": "assistant", "content": None, "tool_calls": [
                {"id": "show", "type": "function", "function": {"name": "mcp__counter__show", "arguments": "{}"}}]},
                {"role": "assistant", "content": "Shown."}]
            server = Server(tmp, messages, ("--access", "full", "--extensions", "+mcp_servers"), path="/usr/bin:/bin")
            try:
                config = user_mcp_config(server.home)
                config.write_text(json.dumps({"mcpServers": {"counter": entry}}))
                server.api("/api/run", {"session": "main", "prompt": "Show the counter."})
                self.assertEqual(server.done()["exit_code"], 0)
                events = [json.loads(line) for line in (server.root / ".hrns/main.jsonl").read_text().splitlines()]
                app_id = next(event["mcp_app_id"] for event in events if "mcp_app_id" in event)
                query = f"id={app_id}&session=main"
                metadata = f"/api/mcp-app?{query}"
                path = f"/mcp-app?{query}"
                ticket = server.api(metadata)["view_ticket"]
                valid = f"{path}&v={ticket}"
                code, html, _ = server.request(valid, token="")
                self.assertEqual(code, 200)
                self.assertIn(b"<title>counter</title>", html)
                self.assertEqual(server.request(path, token="")[0], 403)
                self.assertEqual(server.request(valid.replace("session=main", "session=other"), token="")[0], 403)

                entry["args"].append("--updated-binding")
                config.write_text(json.dumps({"mcpServers": {"counter": entry}}))
                self.assertEqual(server.request(valid, token="")[0], 403)
                entry["args"].pop()
                config.write_text(json.dumps({"mcpServers": {"counter": entry}}))
                self.assertEqual(server.request(valid, token="")[0], 200)

                server.api("/api/auth/logout", {})
                self.assertEqual(server.request(valid, token="")[0], 403)
            finally:
                server.close()

    def test_mcp_app_rejects_an_inherited_environment_change(self):
        with tempfile.TemporaryDirectory(prefix="hrns-mcp-app-env-") as tmp:
            root = Path(tmp) / "workspace"
            root.mkdir()
            script = Path(__file__).parent / "fixtures" / "mcp_apps_server.py"
            entry = {"command": sys.executable, "args": [str(script)]}
            user_mcp_config(tmp).write_text(json.dumps({"mcpServers": {"counter": entry}}))
            fixture = Path(tmp) / "fixture.json"
            fixture.write_text(json.dumps([{"role": "assistant", "content": None, "tool_calls": [
                {"id": "show", "type": "function", "function": {"name": "mcp__counter__show", "arguments": "{}"}}]},
                {"role": "assistant", "content": "Shown."}]))
            flags = ("--access", "full", "--extensions", "+mcp_servers")
            for session, locale in [("original", "C"), ("current", "en_US.UTF-8")]:
                proc = subprocess.run([str(BIN), *flags, "--root", str(root), "--session", session,
                                       "--fixture", str(fixture), "-p", "Show the counter."],
                                      env={"HOME": tmp, "PATH": "/usr/bin:/bin", "TMPDIR": tmp, "LANG": locale},
                                      capture_output=True, timeout=60)
                self.assertEqual(proc.returncode, 0, proc.stderr.decode())
            server = Server(tmp, extra=flags, path="/usr/bin:/bin", locale="en_US.UTF-8")
            try:
                for session in ("original", "current"):
                    events = [json.loads(line) for line in (root / f".hrns/{session}.jsonl").read_text().splitlines()]
                    app_id = next(event["mcp_app_id"] for event in events if "mcp_app_id" in event)
                    query = f"id={app_id}&session={session}"
                    code, metadata, _ = server.request(f"/api/mcp-app?{query}")
                    if session == "original":
                        self.assertNotEqual(code, 200)
                        self.assertIn("binding changed", metadata["error"])
                    else:
                        self.assertEqual(code, 200, metadata)
                        path = f"/mcp-app?{query}&v={metadata['view_ticket']}"
                        self.assertEqual(server.request(path, token="")[0], 200)
            finally:
                server.close()

    def test_hrns_notify_is_told_when_the_run_ends(self):
        with tempfile.TemporaryDirectory(prefix="hrns-notify-") as tmp:
            root = Path(tmp) / "workspace"
            root.mkdir()
            told = Path(tmp) / "told.json"
            program = Path(tmp) / "notify.sh"
            program.write_text(f"#!/bin/sh\nprintf '%s' \"$1\" > {told}\n")
            program.chmod(0o755)
            fixture = Path(tmp) / "fixture.json"
            fixture.write_text(json.dumps([{"role": "assistant", "content": "All done."}]))
            env = {"HOME": tmp, "PATH": "/usr/bin:/bin", "TMPDIR": tmp, "HRNS_NOTIFY": str(program)}
            run = subprocess.run([str(BIN), "-p", "Say done.", "--root", str(root), "--fixture", str(fixture)],
                                 env=env, capture_output=True, timeout=60)
            self.assertEqual(run.returncode, 0, run.stderr.decode())
            for _ in range(50):
                if told.exists() and told.read_text(): break
                time.sleep(0.1)
            payload = json.loads(told.read_text())
            self.assertEqual(payload["type"], "run-finished")
            self.assertEqual(payload["session"], "main")
            self.assertEqual(payload["status"], "answered")
            self.assertEqual(payload["summary"], "All done.", "the final answer travels with the notice")

    def test_saved_workflow_does_not_break_a_web_started_without_the_flow_extension(self):
        with tempfile.TemporaryDirectory(prefix='hrns-web-stale-flow-',dir='/tmp') as tmp:
            first=Server(tmp,[],extra=['--extensions','+flow'])
            try:self.assertIsNotNone(first.api('/api/flow')['flow'])
            finally:first.close()
            second=Server(tmp,[{'role':'assistant','content':'Answered.'}],
                extra=['--extensions','none','--no-queue-autostart'])
            try:
                second.api('/api/run',{'prompt':'Answer without the workflow.'})
                self.assertEqual(second.done()['exit_code'],0)
            finally:second.close()

    def test_initial_web_graph_does_not_override_plugin_defined_flow(self):
        with tempfile.TemporaryDirectory(prefix='hrns-web-plugin-flow-',dir='/tmp') as tmp:
            first=Server(tmp,[],extra=['--extensions','+flow'])
            self.assertEqual(first.api('/api/flow')['flow']['start'],'explore')
            first.close()
            plugin=Path(tmp)/'plugin.lua'
            plugin.write_text('hrns.flow.define({version=1,start="plugin",states={plugin={label="Plugin"}},transitions={}})')
            queue=Path(tmp)/'queue'
            second=Server(tmp,[{'role':'assistant','content':'Plugin flow active.'}],
                extra=['--extensions','+flow,+pipeline','--plugin',str(plugin),'--web-queue',str(queue)])
            try:
                second.api('/api/run',{'prompt':'Report the active flow.'})
                self.assertEqual(second.done()['exit_code'],0)
                events=second.api('/api/events?session=main')['events']
                self.assertTrue(any(e.get('type')=='flow_definition' and
                    e.get('flow',{}).get('start')=='plugin' for e in events),
                    [e.get('type') for e in events])
                second.api('/api/flow',{'flow':{'version':1,'start':'operator',
                    'states':{'operator':{}},'transitions':[]}})
                second.api('/api/run',{'prompt':'Use the saved operator flow.'})
                self.assertEqual(second.done()['exit_code'],0)
                events=second.api('/api/events?session=main')['events']
                flows=[e['flow']['start'] for e in events if e.get('type')=='flow_definition']
                self.assertEqual(flows[-1],'operator',flows)
                # A run_start whose system text and tools equal the session's previous definition
                # is journaled without them (7b1b09d35), so read the latest recorded definition.
                latest_start=[e for e in events if e.get('type')=='run_start' and 'tools' in e][-1]
                self.assertIn('queue_job',[tool.get('function',{}).get('name')
                    for tool in latest_start.get('tools',[])])
                self.assertNotIn('followup_error',second.api('/api/sessions')['status'])
            finally:
                second.close()
                processes=subprocess.check_output(['ps','-axo','pid=,command='],text=True).splitlines()
                for line in processes:
                    if str(queue.resolve()) in line and 'hrns' in line and '--daemon' in line:
                        pid = int(line.strip().split(None, 1)[0])
                        stop_test_queue_parent(pid)

    def test_web_agent_queues_work_and_continues_after_parent_result(self):
        with tempfile.TemporaryDirectory(prefix='hrns-web-agent-followup-',dir='/tmp') as tmp:
            queue=Path(tmp)/'queue'
            root=Path(tmp)/'workspace';root.mkdir()
            server=Server(tmp,[call('queue_job',{
                'id':'web-agent-job','prompt':'Write queued.txt and report the result.',
                'delay_seconds':6}),
                {'role':'assistant','content':'Queued the work.'}],extra=['--extensions','+flow,+pipeline',
                    '--web-queue',str(queue),'--queue-workspace-id','project_one','--queue-node-id','node_a'])
            daemon_pid=None;daemon_stopped=False;web_stopped=False
            try:
                deadline=time.monotonic()+5
                while time.monotonic()<deadline:
                    processes=subprocess.check_output(['ps','-axo','pid=,command='],text=True).splitlines()
                    matches=[int(line.strip().split(None,1)[0]) for line in processes
                        if str(queue) in line and 'hrns' in line and '--daemon' in line]
                    if len(matches)==1:break
                    time.sleep(.05)
                else:self.fail('owned Web queue parent not found')
                # A frozen parent loses its lease and refuses work, so a delay
                # keeps the job queued while the parent stays live.
                daemon_pid=matches[0]
                server.api('/api/flow',{'flow':{'version':1,'start':'work',
                    'states':{'work':{'tools':['queue_job','write','finish']}},'transitions':[]}})
                server.api('/api/run',{'prompt':'Queue the work with the parent.'})
                first=server.done()
                self.assertEqual(first['exit_code'],0,first)
                record=queue/'.hrns/queue.record'
                job=next(row for row in json.loads(record.read_text())['jobs']
                    if row['id']=='web-agent-job')
                self.assertEqual(job['status'],'queued',job)
                os.kill(server.process.pid,signal.SIGSTOP);web_stopped=True
                server.fixture.write_text(json.dumps([
                    call('write',{'path':'queued.txt','content':'from native parent'}),
                    finish(['queued.txt']),
                    {'role':'assistant','content':'Queued work completed.'}]))
                deadline=time.monotonic()+25
                while time.monotonic()<deadline:
                    job=next(row for row in json.loads(record.read_text())['jobs']
                        if row['id']=='web-agent-job')
                    if job['status'] in ('returned','failed','unknown'):break
                    time.sleep(.05)
                else:self.fail('queued Web agent job did not finish')
                self.assertEqual(job['status'],'returned',job)
                self.assertEqual(job['owner_node_id'],'node_a')
                self.assertEqual((server.root/'queued.txt').read_text(),'from native parent')
                server.fixture.write_text(json.dumps([{'role':'assistant',
                    'content':'Observed the saved parent result.'}]))
                os.kill(server.process.pid,signal.SIGCONT);web_stopped=False
                deadline=time.monotonic()+12
                while time.monotonic()<deadline:
                    events=server.api('/api/events?session=main')['events']
                    if any(event.get('type')=='assistant' and
                        event.get('message',{}).get('content')=='Observed the saved parent result.'
                        for event in events):break
                    time.sleep(.05)
                else:self.fail('Web agent did not resume from parent result')
                self.assertEqual(sum(event.get('type')=='tui_queue_followup_start' for event in events),1)
                self.assertEqual(sum(event.get('type')=='user' and
                    event.get('text','').startswith('Automatic hrns queue completion')
                    for event in events),1)
                self.assertEqual(len(json.loads(record.read_text())['jobs']),1)
                self.assertEqual(server.done()['exit_code'],0)
            finally:
                if web_stopped:os.kill(server.process.pid,signal.SIGCONT)
                if daemon_stopped and daemon_pid is not None:os.kill(daemon_pid,signal.SIGCONT)
                server.close()
                if daemon_pid is not None:
                    stop_test_queue_parent(daemon_pid)

    def test_web_agent_followup_survives_web_server_restart(self):
        with tempfile.TemporaryDirectory(prefix='hrns-web-agent-restart-',dir='/tmp') as tmp:
            queue=Path(tmp)/'queue'
            first=Server(tmp,[call('queue_job',{
                'id':'web-restart-job','prompt':'Write restarted.txt.','delay_seconds':8}),
                {'role':'assistant','content':'Queued.'}],extra=['--extensions','+pipeline','--web-queue',str(queue)])
            daemon_pid=None;daemon_stopped=False;second=None
            try:
                deadline=time.monotonic()+5
                while time.monotonic()<deadline:
                    processes=subprocess.check_output(['ps','-axo','pid=,command='],text=True).splitlines()
                    matches=[int(line.strip().split(None,1)[0]) for line in processes
                        if str(queue) in line and 'hrns' in line and '--daemon' in line]
                    if len(matches)==1:break
                    time.sleep(.05)
                else:self.fail('owned Web queue parent not found')
                daemon_pid=matches[0]
                first.api('/api/run',{'prompt':'Queue and continue after the saved result.'})
                self.assertEqual(first.done()['exit_code'],0)
                self.assertEqual(json.loads((queue/'.hrns/queue.record').read_text())['jobs'][0]['status'],'queued')
                first.fixture.write_text(json.dumps([{'role':'assistant','content':'Other work can continue.'}]))
                first.api('/api/run',{'prompt':'Answer a separate question while the job runs.'})
                self.assertEqual(first.done()['exit_code'],0)
                first.close()
                first.fixture.write_text(json.dumps([
                    call('write',{'path':'restarted.txt','content':'after Web stopped'}),
                    finish(['restarted.txt']),
                    {'role':'assistant','content':'Queued work completed.'}]))
                record=queue/'.hrns/queue.record'
                deadline=time.monotonic()+25
                while time.monotonic()<deadline:
                    job=next(row for row in json.loads(record.read_text())['jobs']
                        if row['id']=='web-restart-job')
                    if job['status'] in ('returned','failed','unknown'):break
                    time.sleep(.05)
                else:self.fail('job did not finish while Web server was closed')
                self.assertEqual(job['status'],'returned',job)
                # A Web crash after recording a follow-up start but before the
                # worker saves its internal prompt must leave the result pending.
                with (first.root/'.hrns/main.jsonl').open('a') as stream:
                    stream.write(json.dumps({'type':'tui_queue_followup_start',
                        'ids':['web-restart-job']})+'\n')
                # Older conversations must retain their queue watches even after
                # enough newer sessions would have exceeded the previous scan cap.
                state=first.root/'.hrns'
                os.utime(state/'main.jsonl',(time.time()-120,time.time()-120))
                for index in range(70):
                    journal = state / f'noise{index:03}.jsonl'
                    journal.write_text('{"type":"user","text":"newer conversation"}\n')
                    journal.chmod(0o600)
                second=Server(tmp,[{'role':'assistant','content':'Resumed after Web restart.'}],
                    extra=['--extensions','+pipeline','--web-queue',str(queue)])
                deadline=time.monotonic()+12
                while time.monotonic()<deadline:
                    events=second.api('/api/events?session=main')['events']
                    if any(event.get('type')=='assistant' and
                        event.get('message',{}).get('content')=='Resumed after Web restart.'
                        for event in events):break
                    time.sleep(.05)
                else:self.fail('Web restart did not resume the saved job result')
                self.assertEqual(sum(event.get('type')=='tui_queue_followup_start' for event in events),2)
                self.assertEqual(sum(event.get('type')=='user' and
                    event.get('text','').startswith('Automatic hrns queue completion')
                    for event in events),1)
                self.assertEqual(len(json.loads(record.read_text())['jobs']),1)
                self.assertEqual(second.done()['exit_code'],0)
            finally:
                if daemon_stopped and daemon_pid is not None:os.kill(daemon_pid,signal.SIGCONT)
                if second is not None:second.close()
                first.close()
                if daemon_pid is not None:
                    stop_test_queue_parent(daemon_pid)

    def test_browser_plan_graph_uses_native_schema_and_confined_cas_save(self):
        server=self.server([])
        code,page,_=server.request('/')
        self.assertEqual(code,200)
        self.assertIn('aria-label="ブラウザ手順"'.encode(),page)
        plan={'action':'portal','steps':[{'op':'navigate','url':'https://example.test/login'},
                                         {'op':'click','selector':'#submit','timeout_ms':250}]}
        name='browser/login.browser.json'
        self.assertEqual(server.api('/api/browser/plans')['plans'],[])
        saved=server.api('/api/browser/plan',{'path':name,'plan':plan,'sha256':None})
        self.assertTrue(saved['saved'])
        loaded=server.api('/api/browser/plan?path='+name)
        self.assertEqual(loaded['plan'],plan)
        self.assertEqual(loaded['sha256'],saved['sha256'])
        self.assertEqual(server.api('/api/browser/plans')['plans'][0]['steps'],2)
        changed={'action':'portal','steps':[{'op':'snapshot'}]}
        self.assertEqual(server.request('/api/browser/plan',{'path':name,'plan':changed,'sha256':None})[0],409)
        self.assertEqual(server.request('/api/browser/plan',{'path':'../escape.browser.json','plan':plan})[0],400)
        self.assertEqual(server.request('/api/browser/plan',{'path':'browser/bad.browser.json','plan':
            {'action':'portal','steps':[{'op':'click','selector':'#x','timeout_ms':60001}]}})[0],400)
        self.assertEqual(server.api('/api/browser/plan?path='+name)['plan'],plan)

    def test_split_browser_request_waits_for_remaining_headers(self):
        server = self.server([])
        with socket.create_connection(('127.0.0.1',server.url.port),timeout=5) as conn:
            conn.sendall(b'GET / HTTP/1.1\r\n')
            time.sleep(0.1)
            conn.sendall(('Host: '+server.url.netloc+'\r\n\r\n').encode())
            response=b''
            while True:
                chunk=conn.recv(65536)
                if not chunk:break
                response+=chunk
        self.assertTrue(response.startswith(b'HTTP/1.1 200 '),response[:500])
        self.assertIn(b'id="tab-flow"',response)
        self.assertIn(b'id="menu-open" class="pm-shell-menu-btn" type="button" aria-controls="sidebar" aria-expanded="false"', response)
        self.assertIn(b'id="scheme-toggle"', response)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="hrns-web-test-")
        self.addCleanup(self.temp.cleanup)

    def server(self, messages=None, extra=()):
        server = Server(self.temp.name, messages, extra)
        self.addCleanup(server.close)
        return server

    def test_https_proxy_preserves_host_and_session_header(self):
        openssl = shutil.which("openssl")
        if not openssl:
            self.skipTest("openssl is unavailable")
        directory = Path(self.temp.name)
        cert, key = directory / "test-cert.pem", directory / "test-key.pem"
        config = directory / "tls-fixture.cnf"
        config.write_text("[req]\nprompt=no\ndistinguished_name=dn\nx509_extensions=extensions\n"
                          "[dn]\nCN=localhost\n[extensions]\nsubjectAltName=DNS:localhost\n")
        subprocess.run([openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
            "-config", str(config), "-keyout", str(key), "-out", str(cert)],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)

        class Relay(http.server.BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass

            def forward(self):
                length = int(self.headers.get("Content-Length", "0"))
                body = self.rfile.read(length) if length else None
                upstream = http.client.HTTPConnection("127.0.0.1", server.url.port, timeout=5)
                try:
                    headers = {name: self.headers[name] for name in ("Host", "Origin",
                        "Authorization", "Content-Type") if name in self.headers}
                    upstream.request(self.command, self.path, body=body, headers=headers)
                    response = upstream.getresponse()
                    payload = response.read()
                    self.send_response(response.status)
                    self.send_header("Content-Type", response.getheader("Content-Type"))
                    self.send_header("Cache-Control", response.getheader("Cache-Control"))
                    self.send_header("Content-Length", str(len(payload)))
                    self.end_headers()
                    self.wfile.write(payload)
                finally:
                    upstream.close()

            do_GET = do_POST = forward

        with http.server.ThreadingHTTPServer(("127.0.0.1", 0), Relay) as proxy:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(cert, key)
            proxy.socket = context.wrap_socket(proxy.socket, server_side=True)
            origin = f"https://localhost:{proxy.server_port}"
            server = self.server([], ["--web-origin", origin])
            thread = threading.Thread(target=proxy.serve_forever, daemon=True)
            thread.start()
            client = http.client.HTTPSConnection("localhost", proxy.server_port, timeout=5,
                context=ssl.create_default_context(cafile=str(cert)))
            try:
                def request(method, path, **options):
                    client.request(method, path, **options)
                    response = client.getresponse()
                    return response.status, json.loads(response.read())

                self.assertEqual(request("GET", "/api/about",
                    headers={"Authorization": "Bearer " + server.token})[0], 403)
                status, exchange = request("POST", "/api/auth/exchange",
                    body=json.dumps({"key": server.entry_key(server.external_link)}),
                    headers={"Origin": origin, "Content-Type": "application/json"})
                self.assertEqual(status, 200)
                self.assertEqual(request("GET", "/api/about",
                    headers={"Authorization": "Bearer " + exchange["bearer"]})[0], 200)
            finally:
                client.close()
                proxy.shutdown()
                thread.join(timeout=5)

    def test_web_origin_admits_one_https_origin_through_a_proxy(self):
        external = "box.example.ts.net:8443"
        with tempfile.TemporaryDirectory(prefix="hrns-web-origin-") as directory:
            server = Server(directory, [finish()], extra=["--web-origin", "https://" + external])
            try:
                line = server.process.stdout.readline().decode().strip()
                self.assertEqual(line, f"hrns UI (through your proxy): https://{external}/")
                local = f"127.0.0.1:{server.url.port}"
                # The loopback address keeps working, unchanged.
                self.assertEqual(server.request("/api/sessions")[0], 200)
                self.assertEqual(server.request("/api/sessions", headers={"Origin": "http://" + local})[0], 200)
                self.assertEqual(server.api("/api/about")["proxy_origin"], "https://" + external)
                address = urlsplit(server.external_link)
                self.assertEqual(server.request("/api/sessions", headers={"Host": external})[0], 403)
                external_token = server.exchange(server.entry_key(server.external_link), address)
                # The named origin is accepted as a whole: its host, and only its own Origin.
                self.assertEqual(server.request("/", headers={"Host": external})[0], 200)
                self.assertEqual(server.request("/api/sessions", headers={
                    "Host": external, "Origin": "https://" + external}, token=external_token)[0], 200)
                for headers in [
                    {"Host": external, "Origin": "http://" + local},
                    {"Host": external, "Origin": "http://" + external},
                    {"Host": external, "Origin": "https://other.example.ts.net:8443"},
                    {"Host": local, "Origin": "https://" + external},
                    {"Host": "box.example.ts.net"},
                    {"Host": "box.example.ts.net:443"},
                    {"Host": "other.example.ts.net:8443"},
                ]:
                    with self.subTest(headers=headers):
                        self.assertEqual(server.request("/api/sessions", headers=headers)[0], 403)
                self.assertEqual(server.request("/api/sessions", headers={"Host": external}, token="wrong")[0], 403)
            finally:
                server.close()
        for bad in ["http://box.example.ts.net", "https://box.example.ts.net/", "https://box.example.ts.net:0",
                    "https://Box.example.ts.net", "box.example.ts.net"]:
            with self.subTest(bad=bad), tempfile.TemporaryDirectory(prefix="hrns-web-origin-bad-") as directory:
                run = subprocess.run([str(BIN), "--web", "--root", directory, "--web-origin", bad],
                    capture_output=True, timeout=10, env={"HOME": directory, "PATH": "", "TMPDIR": directory})
                self.assertNotEqual(run.returncode, 0)
                self.assertIn(b"--web-origin", run.stderr)
        with tempfile.TemporaryDirectory(prefix="hrns-web-keep-") as directory:
            tokens = []
            stale = None
            for extra in (["--web-keep-url"], ["--web-keep-url"], []):
                server = Server(directory, [finish()], extra=extra)
                try:
                    tokens.append(server.entry)
                    if stale:
                        self.assertEqual(server.request("/api/about", token=stale)[0], 403)
                    self.assertEqual(server.request("/api/about")[0], 200)
                    stale = server.token
                finally:
                    server.close()
            self.assertTrue(tokens[0] == tokens[1], "kept key changed across a restart")
            self.assertTrue(tokens[1] != tokens[2], "default startup reused the kept key")
            stored = [path for path in Path(directory).rglob("web-entry-v2-local")]
            self.assertEqual([oct(path.stat().st_mode & 0o777) for path in stored], ["0o600"])
            run = subprocess.run([str(BIN), "--root", directory, "--web-keep-url", "x"],
                capture_output=True, env={"HOME": directory, "PATH": ""}, timeout=10)
            self.assertIn(b"--web-keep-url requires --web", run.stderr)
        with tempfile.TemporaryDirectory(prefix="hrns-web-origin-alone-") as directory:
            run = subprocess.run([str(BIN), "--root", directory, "--web-origin", "https://box.example.ts.net", "x"],
                capture_output=True, timeout=10, env={"HOME": directory, "PATH": "", "TMPDIR": directory})
            self.assertNotEqual(run.returncode, 0)
            self.assertIn(b"--web-origin requires --web", run.stderr)

    def test_kept_external_key_rotates_when_the_origin_changes(self):
        with tempfile.TemporaryDirectory() as directory:
            old = Server(directory, [], extra=("--web-keep-url", "--web-origin", "https://first.invalid"))
            try:
                old_local = old.entry
                old_external = old.entry_key(old.external_link)
            finally:
                old.close()

            current = Server(directory, [], extra=("--web-keep-url", "--web-origin", "https://second.invalid"))
            try:
                self.assertTrue(current.entry == old_local, "local key changed with the external origin")
                key = current.entry_key(current.external_link)
                self.assertTrue(key != old_external, "external key did not rotate")
                proxy = urlsplit(current.external_link)
                headers = {"Host": proxy.netloc, "Origin": f"{proxy.scheme}://{proxy.netloc}"}
                self.assertEqual(current.request("/api/auth/exchange", {"key": old_external},
                    headers=headers, token="")[0], 403)
                external_session = current.exchange(key, proxy)
                self.assertEqual(current.request("/api/about", headers=headers, token=external_session)[0], 200)
            finally:
                current.close()

    def test_corrupt_kept_web_entry_is_rejected_without_overwriting_it(self):
        with tempfile.TemporaryDirectory() as directory:
            initial = Server(directory, [], extra=("--web-keep-url",))
            initial.close()
            stored = next(Path(directory).rglob("web-entry-v2-local"))
            stored.write_bytes(b"invalid state")
            with self.assertRaisesRegex(AssertionError, "invalid stored Web entry"):
                Server(directory, [], extra=("--web-keep-url",))
            self.assertEqual(stored.read_bytes(), b"invalid state")
            ephemeral = Server(directory, [])
            try:
                self.assertEqual(ephemeral.request("/api/about")[0], 200)
                self.assertEqual(stored.read_bytes(), b"invalid state")
            finally:
                ephemeral.close()

    def test_embedded_page_capability_origin_and_bounded_protocol(self):
        server = self.server([finish()])
        code, page, headers = server.request("/")
        self.assertEqual(code, 200)
        self.assertIn("ワークフローの図".encode(), page)
        self.assertEqual(headers["Referrer-Policy"], "no-referrer")
        self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
        self.assertEqual(server.request("/api/sessions", token="wrong")[0], 403)
        self.assertEqual(server.request("/api/run", {"prompt": "x"}, {"Origin": "https://other.invalid"})[0], 403)
        self.assertEqual(server.request("/api/sessions", headers={"Host": "other.invalid"})[0], 403)
        for body in [{"session": "../x", "prompt": "x"}, {"session": "memory", "prompt": "x"},
                     {"session": "x" * 49, "prompt": "x"}, {"prompt": " "}, {"prompt": 7},
                     {"prompt": "x", "continue": "yes"}, {"prompt": "x", "plugin": "/tmp/evil"}]:
            self.assertEqual(server.request("/api/run", body)[0], 400, body)
        self.assertEqual(server.request("/api/run", raw=b'{"prompt":"x","prompt":"y"}')[0], 400)
        self.assertEqual(server.request("/api/events?session=..%2fx")[0], 400)
        self.assertEqual(server.request("/api/sessions?t=duplicate")[0], 403)
        # Duplicate framing is rejected before a mutation, including literal raw HTTP.
        with socket.create_connection(("127.0.0.1", server.url.port)) as sock:
            sock.sendall((f"POST /api/run HTTP/1.1\r\nHost: {server.url.netloc}\r\n"
                          "Content-Length: 2\r\nContent-Length: 2\r\n\r\n{}").encode())
            reply = b""
            while b"\r\n" not in reply:
                reply += sock.recv(4096)
            self.assertIn(b"400 Bad Request", reply)
        self.assertFalse(server.api("/api/sessions")["status"]["active"])

    # POST /api/run under --web was answered 5 s late: the worker start waited for a command
    # catalog that only the TUI loads (fixed 2026-11-25).
    def test_run_request_is_answered_without_the_command_catalog_wait(self):
        server = self.server([{"role": "assistant", "content": "Answered."}])
        for prompt in ("first", "second"):
            started = time.monotonic()
            self.assertTrue(server.api("/api/run", {"prompt": prompt})["started"])
            elapsed = time.monotonic() - started
            self.assertEqual(server.done()["exit_code"], 0)
            self.assertLess(elapsed, 3, f"POST /api/run for {prompt!r} took {elapsed:.2f} s")

    def test_real_worker_executes_without_approval_and_can_continue(self):
        server = self.server([call("exec", {"command": "printf autonomous > out.txt"}), {"role": "assistant", "content": "Done."}])
        self.assertTrue(server.api("/api/run", {"session": "s1", "prompt": "execute"})["started"])
        self.assertEqual(server.done()["exit_code"], 0)
        self.assertEqual((server.root / "out.txt").read_text(), "autonomous")
        self.assertIn("s1", server.api("/api/sessions")["sessions"])
        page = server.api("/api/events?session=s1")
        self.assertTrue(any(e["type"] == "tool_end" for e in page["events"]))
        self.assertFalse(any(e["type"] == "approval_needed" for e in page["events"]))
        self.assertEqual(server.api(f"/api/events?session=s1&from={page['next']}")["events"], [])
        (server.root / "out.txt").unlink()
        server.api("/api/run", {"session": "s1", "continue": True})
        self.assertEqual(server.done()["exit_code"], 0)
        self.assertTrue((server.root / "out.txt").exists())
        events = server.api("/api/events?session=s1")["events"]
        self.assertEqual([e["text"] for e in events if e["type"] == "user"], ["execute"])

    def test_workflow_save_validate_apply_and_persist(self):
        messages = [call("write", {"path": "out.txt", "content": "saved"}), {"role": "assistant", "content": "Saved."}]
        server = self.server(messages, ("--extensions", "+flow"))
        flow_with_browser = copy.deepcopy(FLOW)
        flow_with_browser["states"]["work"]["tools"].extend(["browser_run", "build_harness"])
        current = server.api("/api/flow")
        self.assertTrue(current["editable"])
        self.assertTrue(current["enabled"])
        self.assertTrue(Path(current["path"]).is_file())
        self.assertEqual(current["flow"], {
            "version": 1, "name": "default workflow", "start": "explore",
            "states": {"explore": {"label": "Explore", "x": 80, "y": 80}}, "transitions": []})
        self.assertTrue(server.api("/api/flow", {"flow": flow_with_browser})["saved"])
        for update in [{"tools": [False]}, {"tools": {"tool": "write"}}, {"x": "0"}]:
            invalid = copy.deepcopy(FLOW)
            invalid["states"]["work"].update(update)
            self.assertEqual(server.request("/api/flow", {"flow": invalid})[0], 400)
        invalid = copy.deepcopy(FLOW)
        invalid["transitions"] = [{"from": "work", "to": "work", "when": {"after_turns": "oops"}}]
        self.assertEqual(server.request("/api/flow", {"flow": invalid})[0], 400)
        self.assertEqual(server.api("/api/flow")["flow"], flow_with_browser)
        server.api("/api/run", {"prompt": "write"})
        self.assertEqual(server.done()["exit_code"], 0)
        self.assertEqual((server.root / "out.txt").read_text(), "saved")
        events = server.api("/api/events?session=main")["events"]
        self.assertTrue(any(e["type"] == "flow_definition" and e["flow"] == flow_with_browser for e in events))
        server.close()
        restarted = self.server(messages, ("--extensions", "+flow"))
        self.assertEqual(restarted.api("/api/flow")["flow"], flow_with_browser)

    def test_stop_active_run_and_reject_conflicting_mutations(self):
        server = self.server([call("exec", {"command": "printf started > marker; /bin/sleep 30"}), finish()])
        server.api("/api/run", {"prompt": "run"})
        deadline = time.monotonic() + 5
        while not (server.root / "marker").exists() and time.monotonic() < deadline:
            time.sleep(0.03)
        self.assertTrue((server.root / "marker").exists())
        self.assertEqual(server.request("/api/run", {"prompt": "other"})[0], 409)
        self.assertEqual(server.request("/api/flow", {"flow": FLOW})[0], 409)
        self.assertTrue(server.api("/api/stop", {})["stopped"])
        status = server.done()
        self.assertNotEqual(status["exit_code"], 0)
        self.assertTrue(status["interrupted"])
        exits = [e for e in server.api("/api/events?session=main")["events"] if e["type"] == "tui_worker_exit"]
        self.assertTrue(exits[-1]["interrupted"])
        self.assertTrue(exits[-1]["run_started"])
        self.assertFalse(server.api("/api/stop", {})["stopped"])

    def test_events_refuse_links_and_page_only_complete_lines(self):
        server = self.server([finish()])
        outside = Path(self.temp.name) / "outside"
        outside.write_text('{"secret":"not an event"}\n')
        outside.chmod(0o600)
        (server.root / ".hrns/linked.jsonl").symlink_to(outside)
        os.link(outside, server.root / ".hrns/hard.jsonl")
        self.assertEqual(server.request("/api/events?session=linked")[0], 400)
        self.assertEqual(server.request("/api/events?session=hard")[0], 400)
        log = server.root / ".hrns/page.jsonl"
        log.write_text('{"type":"user","text":"first"}\n{"type":')
        log.chmod(0o600)
        page = server.api("/api/events?session=page")
        self.assertEqual(len(page["events"]), 1)
        self.assertEqual(server.api(f"/api/events?session=page&from={page['next']}")["events"], [])
        self.assertNotIn("linked", server.api("/api/sessions")["sessions"])
        self.assertNotIn("hard", server.api("/api/sessions")["sessions"])

    def test_events_reject_wide_json_tree_and_advance_to_valid_later_events(self):
        server = self.server([finish()])
        log = server.root / ".hrns/bounded.jsonl"
        invalid = json.dumps({'type': 'user', 'text': 'MUST_NOT_SURFACE',
                              'padding': [0] * 40000}, separators=(',', ':'))
        valid = json.dumps({'type': 'user', 'text': 'ordinary-after'})
        first = json.dumps({'type': 'user', 'text': 'first request'})
        content = first + '\n' + invalid + '\n' + valid + '\n'
        self.assertLess(len(content.encode()), 256 * 1024)
        log.write_text(content)
        log.chmod(0o600)
        page = server.api("/api/events?session=bounded")
        self.assertEqual(page['malformed'], 1)
        self.assertEqual(page['events'], [json.loads(first), json.loads(valid)])
        self.assertEqual(page['next'], len(content.encode()))
        self.assertEqual(server.api(f"/api/events?session=bounded&from={page['next']}")['events'], [])

    def test_approval_is_only_an_explicit_plugin_policy(self):
        server = self.server([
            call("write", {"path": "approved.txt", "content": "explicit policy"}),
            {"role": "assistant", "content": "Policy outcome recorded."}
        ], ("--plugin", str(ROOT / "recipes/approval_gate.lua")))
        server.api("/api/run", {"prompt": "write"})
        self.assertEqual(server.done()["exit_code"], 0)
        self.assertFalse((server.root / "approved.txt").exists())
        events = server.api("/api/events?session=main")["events"]
        approval = next(e for e in events if e["type"] == "approval_needed")
        server.api("/api/run", {"prompt": "APPROVE " + approval["code"]})
        self.assertEqual(server.done()["exit_code"], 0)
        self.assertEqual((server.root / "approved.txt").read_text(), "explicit policy")

    def test_opt_in_approval_guards_multiple_edits_once(self):
        # Core's edit takes one path and a list of replacements (classic's multi-file edit_many
        # is gone); the opt-in gate must ask once for the whole call, not once per replacement.
        change = {"path": "notes.txt", "edits": [
            {"old": "before one", "new": "after one"},
            {"old": "before two", "new": "after two"},
        ]}
        before, after = "before one\nbefore two\n", "after one\nafter two\n"
        server = self.server([
            call("edit", change),
            {"role": "assistant", "content": "Policy outcome recorded."}
        ], ("--plugin", str(ROOT / "recipes/approval_gate.lua")))
        (server.root / "notes.txt").write_text(before)
        server.api("/api/run", {"prompt": "edit both lines"})
        self.assertEqual(server.done()["exit_code"], 0)
        self.assertEqual((server.root / "notes.txt").read_text(), before)
        events = server.api("/api/events?session=main")["events"]
        self.assertEqual(sum(event["type"] == "approval_needed" for event in events), 1)
        code = next(event["code"] for event in events if event["type"] == "approval_needed")
        server.api("/api/run", {"prompt": "APPROVE " + code})
        self.assertEqual(server.done()["exit_code"], 0)
        self.assertEqual((server.root / "notes.txt").read_text(), after)
        events = server.api("/api/events?session=main")["events"]
        self.assertEqual(sum(event["type"] == "approval_needed" for event in events), 1)
        self.assertEqual(sum(event["type"] == "approval_resolved" for event in events), 1)

        with tempfile.TemporaryDirectory(prefix="hrns-web-no-approval-") as directory:
            plain = Server(directory, [
                call("edit", change),
                {"role": "assistant", "content": "Edited."}
            ])
            try:
                (plain.root / "notes.txt").write_text(before)
                plain.api("/api/run", {"prompt": "edit both lines"})
                self.assertEqual(plain.done()["exit_code"], 0)
                self.assertEqual((plain.root / "notes.txt").read_text(), after)
                self.assertFalse(any(event["type"] == "approval_needed"
                    for event in plain.api("/api/events?session=main")["events"]))
            finally:
                plain.close()

    def test_explicit_denial_remains_effective_across_web_runs(self):
        server = self.server([
            call("write", {"path": "denied.txt", "content": "must not write"}),
            {"role": "assistant", "content": "Policy outcome recorded."}
        ], ("--plugin", str(ROOT / "recipes/approval_gate.lua")))
        server.api("/api/run", {"prompt": "write"})
        self.assertEqual(server.done()["exit_code"], 0)
        events = server.api("/api/events?session=main")["events"]
        code = next(event["code"] for event in events if event["type"] == "approval_needed")
        server.api("/api/run", {"prompt": "DENY " + code})
        self.assertEqual(server.done()["exit_code"], 0)
        events = server.api("/api/events?session=main")["events"]
        self.assertTrue(any(event["type"] == "approval_denied" for event in events))
        self.assertTrue(any(event["type"] == "approval_resolved" and event["code"] == code
                            and event["decision"] == "denied" for event in events))
        self.assertEqual(sum(event["type"] == "approval_needed" for event in events), 1)
        server.api("/api/run", {"prompt": "try again"})
        self.assertEqual(server.done()["exit_code"], 0)
        events = server.api("/api/events?session=main")["events"]
        self.assertEqual(sum(event["type"] == "approval_needed" for event in events), 1)
        self.assertFalse((server.root / "denied.txt").exists())

    def test_server_shutdown_reaps_its_active_worker(self):
        server = self.server([call("exec", {"command": "printf started > marker; /bin/sleep 30"})])
        worker = server.api("/api/run", {"prompt": "run"})["pid"]
        deadline = time.monotonic() + 5
        while not (server.root / "marker").exists() and time.monotonic() < deadline:
            time.sleep(0.03)
        self.assertTrue((server.root / "marker").exists())
        server.close()
        self.assertEqual(server.process.returncode, 0)
        with self.assertRaises(ProcessLookupError):
            os.kill(worker, 0)

    def test_fleet_reads_actual_native_pipeline_receipts(self):
        server = self.server([
            call("run_pipeline", {"specification": "pipeline.json"}),
            call("write", {"path": "out.txt", "content": "stage result"}), finish(["out.txt"]), {"role": "assistant", "content": "Pipeline completed."}
        ], ("--extensions", "+pipeline"))
        (server.root / "pipeline.json").write_text(json.dumps({"id": "demo", "output_prefix": "runs", "steps": [
            {"id": "one", "objective": "Write and finish", "preset": "minimum", "outputs": ["out.txt"]}
        ]}))
        server.api("/api/run", {"prompt": "run pipeline"})
        self.assertEqual(server.done()["exit_code"], 0)
        fleet = server.api("/api/fleet")
        self.assertEqual(len(fleet["rows"]), 1)
        row = fleet["rows"][0]
        self.assertEqual((row["task"], row["status"], row["requests"], row["tokens"]), ("demo/one", "completed", 2, 14))
        report = server.root / row["report"]
        value = json.loads(report.read_text())
        self.assertEqual((report.parent / "one/output-1").read_text(), "stage result")
        # A checkpoint left by a crashed worker must never be presented as live.
        value["steps"][0]["status"] = "running"
        report.write_text(json.dumps(value))
        self.assertEqual(server.api("/api/fleet")["rows"][0]["status"], "unknown")

    def test_pending_step_reports_requested_route_without_launch_or_measurements(self):
        base=Path(self.temp.name)
        marker=base/'must-not-launch'
        transport=base/'transport'
        transport.write_text('#!/bin/sh\nprintf attempted > '+str(marker)+'\nexit 90\n')
        transport.chmod(0o700)
        config=base/'config.json'
        config.write_text(json.dumps(dict(model='parent',elastic=dict(models=['parent','cheap']),
            ssh=dict(pi=dict(ssh=str(transport),scp=str(transport),host='not-used.invalid',
                             worker=str(BIN.resolve()),seconds=5)))))
        server=self.server([call('run_pipeline',dict(specification='pipeline.json')),finish(),
                            dict(role='assistant',content='Stopped after missing output.')],
                           extra=['--config',str(config),'--extensions','+pipeline'])
        (server.root/'pipeline.json').write_text(json.dumps(dict(id='planned',output_prefix='runs',steps=[
            dict(id='first',objective='finish',outputs=['missing.txt'],limits=dict(max_requests=1)),
            dict(id='later',objective='must not start',after=['first'],remote='pi',preset='minimum',model='cheap',
                 limits=dict(max_requests=2,context_bytes=8192))])))
        server.api('/api/run',dict(prompt='run pipeline'))
        self.assertEqual(server.done()['exit_code'],0)
        rows=server.api('/api/fleet')['rows']
        later=next(row for row in rows if row['task']=='planned/later')
        self.assertEqual((later['status'],later['backend'],later['target'],later['model'],later['level']),
                         ('pending','native-ssh','pi','cheap','minimum'))
        self.assertTrue(later['deployment_requested'])
        for key in ('requests','tokens','vmhwm_kib','seconds','metrics_scope'):
            self.assertIsNone(later[key],key)
        report=json.loads((server.root/later['report']).read_text())
        self.assertEqual(report['steps'][1]['requested']['limits']['context_bytes'],8192)
        self.assertFalse(marker.exists())

    def test_automatic_native_broker_reaches_auth_boundary(self):
        # The automatic broker's socket lives under HOME/.hrns and a socket address is short
        # (6e3ac20b0 refuses a longer HOME), so this test keeps HOME directly under /tmp.
        home = tempfile.TemporaryDirectory(prefix="hrns-web-auth-", dir="/tmp")
        self.addCleanup(home.cleanup)
        auth = Path(home.name) / ".local/share/hrns-control/auth"
        auth.mkdir(parents=True, mode=0o700)
        server = Server(home.name)
        self.addCleanup(server.close)
        server.api("/api/run", {"prompt": "check auth"})
        status = server.done()
        self.assertEqual(status["exit_code"], 1)
        self.assertIn("provider credentials unavailable", status["stderr_tail"])
        server.close()
        self.assertEqual(server.process.returncode, 0)


if __name__ == "__main__":
    unittest.main()
