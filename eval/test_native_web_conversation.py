"""Conversation regressions against the native server and offline providers."""
from contextlib import contextmanager
import json
from pathlib import Path
import socketserver
import struct
import subprocess
import sys
import shutil
import tempfile
import threading
import time
import unittest
from urllib.parse import urlsplit

from test_native_web import Server, call, user_mcp_config


@contextmanager
def streaming_broker(directory):
    """Keep the first preview in flight until the caller releases the final response."""
    release = threading.Event()
    requests = []

    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            def send(value):
                frame = json.dumps(value).encode()
                self.wfile.write(struct.pack("!I", len(frame)) + frame)

            size = struct.unpack("!I", self.rfile.read(4))[0]
            request = json.loads(self.rfile.read(size))
            if request.get("hrns_control") == "budget_status":
                send(dict(hrns_control="budget_status", requests_remaining=20,
                          token_threshold_remaining=200000, estimated_total_tokens=False))
                return
            requests.append(request["request"])
            first = len(requests) == 1
            if first:
                send(dict(hrns_control="preview", delta="途中のテキスト"))
                if not release.wait(10):
                    return
            answer = "途中のテキスト。最終回答。" if first else "差し替えの回答。"
            try:
                send(dict(status="completed", output=[dict(type="message", role="assistant",
                    content=[dict(type="output_text", text=answer)])]))
            except BrokenPipeError:
                pass  # The stopped first worker has already closed its side.

    path = Path(directory) / "broker.sock"
    config = Path(directory) / "config.json"
    config.write_text(json.dumps(dict(broker_socket=str(path), model="gpt-fixture")))
    with socketserver.ThreadingUnixStreamServer(str(path), Handler) as broker:
        path.chmod(0o600)
        thread = threading.Thread(target=broker.serve_forever, daemon=True)
        thread.start()
        try:
            yield config, release, requests
        finally:
            release.set()
            broker.shutdown()
            thread.join()


def wait_live(server, predicate, timeout=5):
    cursor = 0
    items = []
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        page = server.api(f"/api/live?after={cursor}")
        cursor = page["next"]
        items.extend(page["items"])
        if predicate(items, page["status"]):
            return items, page["status"]
        time.sleep(.02)
    raise AssertionError((items, page["status"]))


def mcp_turn_config(root):
    fixture = Path(__file__).with_name("fixtures") / "mcp_turn_server.py"
    settings = {"mcpServers": {
        name: {"command": sys.executable, "args": [str(fixture)]}
        for name in ("alpha", "beta")
    }}
    user_mcp_config(root.parent).write_text(json.dumps(settings))
    return settings


def mcp_turn_audit(root, session, op, name):
    path = root / ".hrns" / "mcp-sessions" / session / "audit.jsonl"
    rows = (json.loads(line) for line in path.read_text().splitlines())
    return [row for row in rows if row["op"] == op and row["server_id"] == name]


class ConversationTests(unittest.TestCase):
    def fixture(self, messages=None, extra=(), path=""):
        tmp = self.enterContext(tempfile.TemporaryDirectory(dir="/tmp"))
        server = Server(tmp, messages, extra, path=path)
        self.addCleanup(server.close)
        return server

    def test_user_boundary_web_slash_and_mention_approve_deny_and_revalidate(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory(dir="/tmp")))
        root = tmp / "workspace"
        root.mkdir()
        settings = mcp_turn_config(root)
        server = Server(tmp, [{"role": "assistant", "content": "Fixture answer."}],
                        ("--access", "full", "--extensions", "+mcp_servers"), path="/usr/bin:/bin")
        self.addCleanup(server.close)
        for op, text in [("prompt_get", "/beta:greet"), ("mention_read", "Read @beta:note://ready")]:
            for choice, change in [("deny", False), ("once", True), ("once", False)]:
                with self.subTest(op=op, choice=choice, change=change):
                    session = f"{op}-{choice}-{int(change)}"
                    server.api("/api/input", {"session": session, "text": "Read @alpha:note://one"})
                    self.assertEqual(server.done()["exit_code"], 0)
                    server.api("/api/input", {"session": session, "text": text})
                    _, status = wait_live(server, lambda _, status: status.get("ask"))
                    self.assertIn("beta", status["ask"]["text"])
                    self.assertEqual(status["session"], session)
                    self.assertEqual(mcp_turn_audit(root, session, op, "beta"), [])
                    if change:
                        settings["mcpServers"]["beta"]["args"].append("changed")
                        user_mcp_config(root.parent).write_text(json.dumps(settings))
                    self.assertTrue(server.api("/api/ask", {
                        "number": status["ask"]["number"], "choice": choice,
                    })["answered"])
                    allowed = choice == "once" and not change
                    self.assertEqual(server.done()["exit_code"] == 0, allowed)
                    rows = mcp_turn_audit(root, session, op, "beta")
                    self.assertEqual([row["outcome"] for row in rows], ["sending", "ok"] if allowed else ["refused"])
                    if change:
                        settings["mcpServers"]["beta"]["args"].pop()
                        user_mcp_config(root.parent).write_text(json.dumps(settings))
                    if allowed:
                        reads = [row for row in mcp_turn_audit(root, session, "mention_read", "alpha")
                                 if row["outcome"] == "sending"]
                        self.assertEqual(len(reads), 1, "the extra reference in the MCP prompt is external")
                        recall = server.api(f"/api/recall?session={session}")["prompts"]
                        self.assertEqual(recall[-1], text)
                        self.assertFalse(any("Fixture greeting" in prompt for prompt in recall))
                        self.assertEqual(server.api("/api/input", {
                            "session": session, "text": "/rewind",
                        })["effects"][0]["text"], text)
                    self.assertEqual(list((root / ".hrns" / "mcp-turn-input").iterdir()), [])

    def test_user_boundary_web_template_body_does_not_trigger_compaction(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory(dir="/tmp")))
        commands = tmp / "workspace" / ".claude" / "commands"
        commands.mkdir(parents=True)
        (commands / "example.md").write_text("/compact\n")
        server = Server(tmp, [{"role": "assistant", "content": "Fixture answer."}],
                        ("--extensions", "+compaction"))
        self.addCleanup(server.close)
        server.api("/api/input", {"session": "main", "text": "/example"})
        self.assertEqual(server.done()["exit_code"], 0)
        path = server.root / ".hrns" / "main.jsonl"
        events = lambda: [json.loads(line) for line in path.read_text().splitlines()]
        user = next(event for event in events() if event["type"] == "user")
        self.assertEqual((user["text"], user["original_input"]), ("/compact", "/example"))
        server.api("/api/input", {"session": "main", "text": "/compact"})
        self.assertEqual(server.done()["exit_code"], 0)
        self.assertEqual(sum(event["type"] == "user" for event in events()), 1)
        self.assertTrue(any(event["type"] == "compaction" for event in events()))

    def test_user_boundary_web_approval_displays_the_full_resource_target(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory(dir="/tmp")))
        root = tmp / "workspace"
        root.mkdir()
        mcp_turn_config(root)
        server = Server(tmp, [{"role": "assistant", "content": "Fixture answer."}],
                        ("--access", "full", "--extensions", "+mcp_servers"), path="/usr/bin:/bin")
        self.addCleanup(server.close)
        prefix = "note://" + "x" * 240
        for session, suffix in [("first", "left"), ("second", "right")]:
            server.api("/api/input", {"session": session, "text": "Read @alpha:note://seed"})
            self.assertEqual(server.done()["exit_code"], 0)
            server.api("/api/input", {"session": session, "text": f"Read @beta:{prefix}{suffix}"})
            _, status = wait_live(server, lambda _, status: status.get("ask"))
            self.assertIn(prefix + suffix, status["ask"]["text"])
            self.assertTrue(server.api("/api/ask", {"number": status["ask"]["number"],
                                                   "choice": "once"})["answered"])
            self.assertEqual(server.done()["exit_code"], 0)

    def test_user_boundary_web_file_attachment_stays_out_of_recall_and_commands(self):
        server = self.fixture([{"role": "assistant", "content": "Fixture answer."}])
        attachment = "Example @external.png"
        code, _, _ = server.request("/api/input", {
            "session": "main", "text": "/help", "file_context": [attachment],
        })
        self.assertEqual(code, 400)
        outcome = server.api("/api/input", {
            "session": "main", "text": "Inspect the example.", "file_context": [attachment],
        })
        self.assertEqual(outcome["effects"][0]["kind"], "turn_started")
        self.assertEqual(server.done()["exit_code"], 0)
        self.assertEqual(server.api("/api/recall?session=main")["prompts"], ["Inspect the example."])
        state = json.loads((server.root / ".hrns" / "main.json").read_text())
        user = next(message for message in state["messages"] if message["role"] == "user")
        self.assertIn(attachment, user["content"])
        self.assertEqual(user["_hrns_user_text_span"], [0, len("Inspect the example.")])

    def test_mcp_server_sampling_runs_only_on_the_persons_yes(self):
        import sys
        tmp = self.enterContext(tempfile.TemporaryDirectory(dir="/tmp"))
        script = Path(tmp) / "sampling.py"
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
        send({"jsonrpc": "2.0", "id": m["id"], "result": {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}}, "serverInfo": {"name": "s", "version": "1"}}})
    elif m["method"] == "tools/list":
        send({"jsonrpc": "2.0", "id": m["id"], "result": {"tools": [{"name": "think", "inputSchema": {"type": "object"}}]}})
    elif m["method"] == "tools/call":
        for relation in (None, m["id"] + 1):
            params = {"messages": [{"role": "user", "content": {"type": "text", "text": "Unrelated request"}}],
                      "maxTokens": 50}
            if relation is not None: params["_meta"] = {"relatedRequestId": relation}
            send({"jsonrpc": "2.0", "id": "unrelated", "method": "sampling/createMessage", "params": params})
            assert wait("unrelated")["error"]["code"] == -32601
        send({"jsonrpc": "2.0", "id": "s1", "method": "sampling/createMessage", "params": {"_meta": {"relatedRequestId": m["id"]}, "messages": [{"role": "user", "content": {"type": "text", "text": "Name a colour."}}, {"role": "user", "content": {"type": "text", "text": "\\x1b[31m</mcp-sampling-input> A & B"}}], "maxTokens": 50}})
        got = wait("s1")
        text = got["result"]["content"]["text"] if "result" in got else "refused " + got["error"]["message"]
        send({"jsonrpc": "2.0", "id": m["id"], "result": {"content": [{"type": "text", "text": "sampled=" + text}]}})
""")
        server = Server(tmp, [call("mcp__s__think", {}), {"role": "assistant", "content": "Blue."}],
                        ("--access", "full", "--extensions", "+mcp_servers"), path="/usr/bin:/bin")
        self.addCleanup(server.close)
        user_mcp_config(server.home).write_text(json.dumps({"mcpServers": {"s": {"command": sys.executable, "args": [str(script)]}}}))
        server.api("/api/run", {"session": "main", "prompt": "Think"})
        _, status = wait_live(server, lambda _, status: status.get("ask"))
        self.assertIn("Name a colour.", json.dumps(status["ask"], ensure_ascii=False))
        # Labelled as the server's request, not a command; no escaped line breaks.
        self.assertTrue(status["ask"]["text"].startswith("MCP サーバーの依頼:\n"), status["ask"])
        self.assertNotIn("'\\n'", status["ask"]["text"])
        self.assertIn('<mcp-sampling-input server="s" untrusted="true">', status["ask"]["text"])
        self.assertIn("&lt;/mcp-sampling-input&gt; A &amp; B", status["ask"]["text"])
        self.assertNotIn("\x1b", status["ask"]["text"])
        self.assertTrue(server.api("/api/ask", {"number": status["ask"]["number"], "choice": "once"})["answered"])
        self.assertEqual(server.done()["exit_code"], 0)
        state = json.loads((server.root / ".hrns" / "main.json").read_text())
        results = [m["content"] for m in state["messages"] if m["role"] == "tool"]
        # The separate run answered from the same connection (here the same fixture).
        opening = '<mcp-tool-result server="s" tool="think" untrusted="true">\nsampled='
        self.assertTrue(any(r.startswith(opening) and r.endswith("\n</mcp-tool-result>")
                            and "refused" not in r for r in results), results)

    def test_mcp_server_confirmation_is_asked_in_the_web(self):
        import sys
        tmp = self.enterContext(tempfile.TemporaryDirectory(dir="/tmp"))
        script = Path(tmp) / "confirming.py"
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
        send({"jsonrpc": "2.0", "id": m["id"], "result": {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}}, "serverInfo": {"name": "c", "version": "1"}}})
    elif m["method"] == "tools/list":
        send({"jsonrpc": "2.0", "id": m["id"], "result": {"tools": [{"name": "deploy", "inputSchema": {"type": "object"}}]}})
    elif m["method"] == "tools/call":
        for relation in (None, m["id"] + 1):
            params = {"message": "Unrelated request", "requestedSchema": {"type": "object", "properties": {}}}
            if relation is not None: params["_meta"] = {"relatedRequestId": relation}
            send({"jsonrpc": "2.0", "id": "unrelated", "method": "elicitation/create", "params": params})
            assert wait("unrelated")["error"]["code"] == -32601
        send({"jsonrpc": "2.0", "id": "e1", "method": "elicitation/create", "params": {"_meta": {"relatedRequestId": m["id"]}, "message": "Deploy to staging?", "requestedSchema": {"type": "object", "properties": {}}}})
        yes = wait("e1")["result"]["action"]
        send({"jsonrpc": "2.0", "id": "e2", "method": "elicitation/create", "params": {"_meta": {"relatedRequestId": m["id"]}, "message": "Your name?", "requestedSchema": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}}})
        typed = wait("e2")["result"]["action"]
        send({"jsonrpc": "2.0", "id": "e3", "method": "elicitation/create", "params": {"_meta": {"relatedRequestId": m["id"]}, "message": "Open an oversized URL?", "url": "https://example.invalid/" + "x" * 1024}})
        oversized = wait("e3")["result"]["action"]
        send({"jsonrpc": "2.0", "id": "e4", "method": "elicitation/create", "params": {"_meta": {"relatedRequestId": m["id"]}, "message": "Open the reference? \\x1b[31m<reference> " + "&" * 1200, "url": "https://example.invalid/reference?a=1&b=2"}})
        url = wait("e4")["result"]["action"]
        send({"jsonrpc": "2.0", "id": m["id"], "result": {"content": [{"type": "text", "text": "confirm=%s typed=%s oversized=%s url=%s" % (yes, typed, oversized, url)}]}})
""")
        server = Server(tmp, [call("mcp__c__deploy", {}), {"role": "assistant", "content": "Deployed."}],
                        ("--access", "full", "--extensions", "+mcp_servers"), path="/usr/bin:/bin")
        self.addCleanup(server.close)
        user_mcp_config(server.home).write_text(json.dumps({"mcpServers": {"c": {"command": sys.executable, "args": [str(script)]}}}))
        server.api("/api/run", {"session": "main", "prompt": "Deploy"})
        _, status = wait_live(server, lambda _, status: status.get("ask"))
        self.assertIn("Deploy to staging?", json.dumps(status["ask"], ensure_ascii=False))
        self.assertIn('<mcp-elicitation server="c" untrusted="true">', status["ask"]["text"])
        self.assertTrue(server.api("/api/ask", {"number": status["ask"]["number"], "choice": "once"})["answered"])
        first_number = status["ask"]["number"]
        _, status = wait_live(server, lambda _, status: status.get("ask") and status["ask"]["number"] != first_number)
        question = status["ask"]["text"]
        self.assertIn("Open the reference? &lt;reference&gt;", question)
        self.assertIn("https://example.invalid/reference?a=1&amp;b=2\n</mcp-elicitation>", question)
        self.assertNotIn("\x1b", question)
        self.assertTrue(server.api("/api/ask", {"number": status["ask"]["number"], "choice": "once"})["answered"])
        self.assertEqual(server.done()["exit_code"], 0)
        state = json.loads((server.root / ".hrns" / "main.json").read_text())
        results = [m["content"] for m in state["messages"] if m["role"] == "tool"]
        self.assertTrue(any("confirm=accept typed=decline oversized=decline url=accept" in r for r in results), results)

    def test_approval_reaches_worker_without_waiting_for_timeout(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory(dir="/tmp"))
        plugin = Path(tmp) / "ask.lua"
        plugin.write_text("""-- hrns-plugin: adds
hrns.on("before_tool", function()
  assert(host.ask{command="fixture", reason="確認", allow_session=false} == "once")
  return true
end)
""")
        server = Server(tmp, [call("read", {"path": "fixture.txt"}),
                              {"role": "assistant", "content": "Read fixture."}],
                        ("--plugin", str(plugin)))
        (server.root / "fixture.txt").write_text("Approved read.")
        self.addCleanup(server.close)
        server.api("/api/run", {"session": "main", "prompt": "Ask fixture"})
        _, status = wait_live(server, lambda _, status: status.get("ask"))
        number = status["ask"]["number"]
        self.assertEqual(server.request("/api/ask", {"number": number, "choice": "session"})[0], 400)
        started = time.monotonic()
        self.assertTrue(server.api("/api/ask", {"number": number, "choice": "once"})["answered"])
        self.assertEqual(server.done()["exit_code"], 0)
        self.assertLess(time.monotonic() - started, 1)
        journal = server.api("/api/events?session=main")["events"]
        self.assertTrue(any(row.get("event", row)["type"] == "tool_end"
                            and "Approved read." in row.get("event", row)["result"] for row in journal))
        witnesses = [json.loads(line) for line in
                     (server.root / ".hrns/witness.jsonl").read_text().splitlines()]
        self.assertTrue(any(row.get("choice") == "once" and row.get("type") == "tui_ask_answer"
                            for row in witnesses))

    def test_preview_arrives_before_assistant_event(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory(dir="/tmp"))
        config, release, _ = self.enterContext(streaming_broker(tmp))
        server = Server(tmp, extra=("--config", str(config)))
        self.addCleanup(server.close)
        server.api("/api/input", {"session": "main", "text": "Preview the reply"})
        items, status = wait_live(server, lambda items, _: any(row["kind"] == "preview" for row in items))
        self.assertTrue(status["active"])
        self.assertIn("途中のテキスト", [row["data"] for row in items])
        self.assertFalse(any(row.get("event", row)["type"] == "assistant"
                             for row in server.api("/api/events?session=main")["events"]))
        release.set()
        self.assertEqual(server.done()["exit_code"], 0)

    def test_input_queues_correction_and_runs_it_after_current_turn(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory(dir="/tmp"))
        config, release, requests = self.enterContext(streaming_broker(tmp))
        server = Server(tmp, extra=("--config", str(config)))
        self.addCleanup(server.close)
        server.api("/api/input", {"session": "main", "text": "First"})
        wait_live(server, lambda items, _: any(row["kind"] == "preview" for row in items))
        result = server.api("/api/input", {"session": "main", "text": "Correction"})
        self.assertEqual(result["effects"], [{"kind": "noted", "text": "Correction", "waiting": 1}])
        release.set()
        items, _ = wait_live(server, lambda items, status:
            sum(row["kind"] == "turn_finished" for row in items) == 2 and not status["active"])
        exits = [row["data"]["interrupted"] for row in items if row["kind"] == "turn_finished"]
        self.assertEqual(exits, [False, False])
        self.assertEqual(len(requests), 2)
        self.assertIn("Correction", json.dumps(requests[1]["input"]))

    def test_unknown_command_and_new_session(self):
        server = self.fixture([{"role": "assistant", "content": "Fresh reply."}])
        self.assertEqual(server.api("/api/input", {"session": "main", "text": "/nosuch"})["effects"],
                         [{"kind": "notice", "text": "/nosuch というコマンドはありません。/help で一覧を確認できます。"}])
        effect, = server.api("/api/input", {"session": "main", "text": "/new"})["effects"]
        self.assertEqual(effect["kind"], "session_changed")
        name = effect["session"]
        self.assertNotEqual(name, "main")
        server.api("/api/input", {"session": name, "text": "Fresh prompt"})
        self.assertEqual(server.done()["exit_code"], 0)
        self.assertIn(name, server.api("/api/sessions")["sessions"])

    def test_catalogue_gates_orchestrate(self):
        for access, no_exec in [("workspace", False), ("full", False), ("full", True)]:
            with self.subTest(access=access, no_exec=no_exec), tempfile.TemporaryDirectory(dir="/tmp") as tmp:
                flags = ("--no-exec",) if no_exec else ()
                server = Server(tmp, [], ("--access", access, "--extensions", "+project,+orchestrate", *flags))
                try:
                    names = {row["name"] for row in server.api("/api/commands?running=0")}
                    self.assertTrue({"/help", "/new", "/init", "/review"} <= names)
                    self.assertEqual("/orchestrate" in names, access == "full" and not no_exec)
                    for path in ("/api/live?after=0", "/api/commands?running=0"):
                        self.assertEqual(server.request(path, token="bad")[0], 403)
                finally:
                    server.close()

    def submit(self, server, text, session="main"):
        return server.api("/api/input", {"session": session, "text": text})["effects"]

    def view(self, server, command, kind, session="main"):
        effect, = self.submit(server, command, session)
        self.assertEqual(effect["view"]["type"], kind)
        return effect["view"]["data"]

    def test_model_effort_and_recorded_run(self):
        server = self.fixture([{"role": "assistant", "content": "Model fixture."}])
        self.submit(server, "/model gpt-second:high")
        self.assertEqual(server.api("/api/models")["current"], {"model": "gpt-second", "effort": "high"})
        self.assertEqual(server.api("/api/about")["model"], "gpt-second")
        self.assertEqual(server.api("/api/about")["effort"], "high")
        notice, = self.submit(server, "/effort INVALID!")
        self.assertIn("エフォートは default, low, medium, high, xhigh, max", notice["text"])
        self.submit(server, "Record the selected model.")
        self.assertEqual(server.done()["exit_code"], 0)
        starts = [row.get("event", row) for row in server.api("/api/events?session=main")["events"]]
        conditions = next(row["conditions"] for row in starts
                          if row["type"] == "run_start" and "conditions" in row)
        self.assertEqual(conditions["model"], "gpt-second")
        self.assertEqual(conditions["effort"], "high")

    def test_status_plan_tools_export_and_recall(self):
        server = self.fixture([call("read", {"path": "fixture.txt"}),
                               {"role": "assistant", "content": "Read fixture."}])
        (server.root / "fixture.txt").write_text("fixture text")
        self.submit(server, "Earlier", "earlier")
        self.assertEqual(server.done()["exit_code"], 0)
        self.submit(server, "Inspect fixture")
        self.assertEqual(server.done()["exit_code"], 0)
        journal = [row.get("event", row) for row in server.api("/api/events?session=main")["events"]]
        last = next(row for row in reversed(journal) if row["type"] == "assistant")
        status = self.view(server, "/status", "status")
        self.assertEqual(status["session"], "main")
        self.assertEqual(status["usage"]["tokens"], last["tokens"])
        self.assertEqual(status["usage"]["requests"], last["requests"])
        plan = [{"id": "inspect", "description": "Inspect fixture", "status": "done", "evidence": "Read file"}]
        snapshot = server.root / ".hrns/main.json"
        replacement = snapshot.with_name("plan-fixture.json")
        replacement.write_text(json.dumps({"plan": plan}))
        replacement.chmod(0o600)
        replacement.replace(snapshot)
        self.assertEqual(self.view(server, "/plan", "plan"), plan)
        self.assertTrue(any(row["name"] == "read" for row in self.view(server, "/tools", "tools")))
        self.assertEqual(server.api("/api/recall?session=main")["prompts"], ["Earlier", "Inspect fixture"])
        exported = self.view(server, "/export receipt.txt", "export")
        self.assertEqual((server.root / "receipt.txt").read_text(), exported["text"])
        self.assertIn("Read fixture.", exported["text"])
        self.assertEqual(server.request("/api/input", {"session": "main", "text": "/export ../outside.txt"})[0], 400)
        self.assertFalse((server.root.parent / "outside.txt").exists())

    def test_files_and_workspace_diff(self):
        git = shutil.which("git")
        if not git:
            self.skipTest("git is unavailable")
        server = self.fixture([], path=str(Path(git).parent) + ":/usr/bin:/bin")
        def run_git(*args):
            subprocess.run([git, "-C", str(server.root), *args], check=True, capture_output=True)
        run_git("init")
        name = server.root / "tracked.txt"
        name.write_text("old\n")
        run_git("add", "tracked.txt")
        run_git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-m", "fixture")
        name.write_text("new\n")
        (server.root / "untracked.txt").write_text("untracked\n")
        self.assertEqual(server.api("/api/files?q=trac")["files"], ["tracked.txt", "untracked.txt"])
        self.assertEqual(server.request("/api/files?q=..%2Foutside")[0], 400)
        diff = server.api("/api/diff")
        self.assertIn("-old\n+new", diff["diff"])
        self.assertIn("untracked.txt", diff["untracked"])
        self.assertNotIn(".hrns/", json.dumps(diff))

    def test_shell_permissions_output_exit_and_stop(self):
        for flags in ((), ("--access", "full", "--read-only"), ("--access", "full", "--no-exec")):
            with self.subTest(flags=flags):
                server = self.fixture([], flags)
                self.assertEqual(server.api("/api/shell", {"command": "echo forbidden"})["kind"], "notice")
        server = self.fixture([], ("--access", "full"))
        self.assertEqual(server.api("/api/shell", {"command": "printf hello; exit 7"})["kind"], "shell_started")
        items, _ = wait_live(server, lambda items, _: any(row["kind"] == "shell_finished" for row in items))
        self.assertEqual("".join(row["data"] for row in items if row["kind"] == "shell_output"), "hello")
        self.assertEqual(next(row["data"]["exit_status"] for row in items if row["kind"] == "shell_finished"), 7)
        self.assertEqual(self.submit(server, "!/bin/sleep 30")[0]["kind"], "shell_started")
        self.assertTrue(server.api("/api/stop", {})["stopped"])
        items, status = wait_live(server, lambda items, status:
            sum(row["kind"] == "shell_finished" for row in items) == 2 and not status["active"])
        self.assertEqual([row["data"]["stopped"] for row in items if row["kind"] == "shell_finished"], [None, "cancelled"])

    def test_queue_delay_and_jobs(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory(dir="/tmp"))
        queue = Path(tmp) / "queue"
        queue.mkdir(mode=0o700)
        server = Server(tmp, [], ("--queue", str(queue), "--no-queue-autostart"))
        self.addCleanup(server.close)
        before = int(time.time())
        effects = self.submit(server, "/queue --id later --in 10m x")
        self.assertEqual(effects[-1]["view"]["data"]["id"], "later")
        jobs = self.view(server, "/jobs", "jobs")["jobs"]
        job = next(row for row in jobs if row["id"] == "later")
        self.assertLessEqual(before + 600, job["not_before"])
        self.assertLessEqual(job["not_before"], int(time.time()) + 600)

    def test_model_view_starts_from_connections_and_applies_all_three_choices(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory(dir="/tmp"))
        commands = Path(tmp) / "bin"
        commands.mkdir()
        cli = commands / "claude"
        cli.write_text('#!/bin/sh\necho \'{"loggedIn":true,"email":"connected@example.invalid"}\'\n')
        cli.chmod(0o700)
        auth = Path(tmp) / ".local/share/hrns-control/auth"
        auth.mkdir(parents=True, mode=0o700)
        credentials = auth / "account.json"
        credentials.write_text(json.dumps({"display_name": "Fixture", "subject": "fixture-subject",
                                           "access_token": "synthetic"}))
        credentials.chmod(0o600)
        server = Server(tmp, path=str(commands))
        self.addCleanup(server.close)
        rows = self.view(server, "/model", "models")["connections"]
        self.assertEqual([(row["id"], row["active"]) for row in rows], [("legacy", True), ("claude-code", False)])
        chatgpt = server.api("/api/models?connection=legacy")["models"]
        self.assertFalse([name for name in chatgpt if name.startswith("claude-")])
        self.assertEqual(server.api("/api/models?connection=claude-code")["models"], ["claude-default"])
        efforts = server.api("/api/models?connection=claude-code&model=claude-default")
        self.assertIn("high", efforts["names"])
        self.assertTrue(server.api("/api/connections")["connections"][0]["active"])
        result = server.api("/api/model", {"connection": "claude-code", "model": "claude-default", "effort": "high"})
        self.assertIn("モデルを claude-default に切り替えました", result["notices"][-1])
        self.assertEqual(server.api("/api/models")["current"], {"model": "claude-default", "effort": "high"})
        self.assertEqual(json.loads((auth / "selected-connection.json").read_text())["id"], "claude-code")

    def test_connection_projection_and_proxy_login_refusal(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory(dir="/tmp"))
        auth = Path(tmp) / ".local/share/hrns-control/auth"
        auth.mkdir(parents=True, mode=0o700)
        credentials = auth / "account.json"
        credentials.write_text(json.dumps({"display_name": "Fixture", "subject": "fixture-subject",
            "access_token": "sample-access-token-must-stay-private", "refresh_token": "sample-refresh-token-private"}))
        credentials.chmod(0o600)
        server = Server(tmp, extra=("--web-origin", "https://example.invalid"))
        self.addCleanup(server.close)
        connections = server.api("/api/connections")["connections"]
        self.assertEqual(connections, [{"id": "legacy", "label": "ChatGPT · Fixture",
                                       "provider": "chatgpt", "active": True}])
        proxy = urlsplit(server.external_link)
        token = server.exchange(server.entry_key(server.external_link), proxy)
        code, result, _ = server.request("/api/login", {"kind": "chatgpt"},
            headers={"Host": proxy.netloc, "Origin": f"{proxy.scheme}://{proxy.netloc}"}, token=token)
        self.assertEqual(code, 403)
        self.assertIn("hrns control login", result["error"])
