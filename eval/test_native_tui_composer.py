"""Actual PTY control for Full's expanding multiline composer."""
import json
import time
import re
import tempfile
import sys
import unittest
from pathlib import Path

import test_native_terminal as harness
from test_native_web import approve_workspace_mcp, user_mcp_config


def session_log(root):
    # Terminal starts these fixtures with --session main.
    return root / ".hrns" / "main.jsonl"


class NativeTuiComposerTests(unittest.TestCase):
    def test_read_only_approval_revoke_preserves_the_record(self):
        for read_only in (True, False):
            with self.subTest(read_only=read_only), tempfile.TemporaryDirectory(prefix="hrns-approval-", dir="/tmp") as tmp:
                base = Path(tmp).resolve()
                root = base / "workspace"
                root.mkdir()
                (root / ".mcp.json").write_text(json.dumps({"mcpServers": {"alpha": {
                    "command": "hrns", "args": ["mcp", "--root", "."], "tools": ["list"]}}}))
                approve_workspace_mcp(base, root, "alpha", binary=harness.BIN)
                records = base / ".local/share/hrns/approvals/records.json"
                before = records.read_bytes()
                record, = json.loads(before)["records"]
                flags = ("--read-only",) if read_only else ()
                terminal = harness.Terminal(root, None, flags, home=base, access="full")
                try:
                    terminal.wait("| C:")
                    terminal.send(f"/approvals revoke {record['record_id']}\r")
                    terminal.wait("読み取り専用のため承認を取り消せません" if read_only else "有効な承認はありません")
                    if read_only:
                        self.assertEqual(records.read_bytes(), before)
                    else:
                        revoked, = json.loads(records.read_text())["records"]
                        self.assertIsNotNone(revoked["revoked_unix"])
                finally:
                    terminal.close()

    def test_workspace_mcp_approval_decisions(self):
        for case, key in (("session", "1"), ("persistent", "2"), ("deny", "3"), ("changed", "2")):
            with self.subTest(case=case), tempfile.TemporaryDirectory(prefix="hrns-approval-", dir="/tmp") as tmp:
                base = Path(tmp)
                root = base / "workspace"
                root.mkdir()
                fixture = base / "fixture.json"
                fixture.write_text(json.dumps([{"role": "assistant", "content": "Ready."}]))
                config = root / ".mcp.json"
                def write_config(tool):
                    config.write_text(json.dumps({"mcpServers": {"workspace": {
                        "command": "hrns", "args": ["mcp", "--root", "."], "tools": [tool]}}}))
                write_config("list")
                terminal = harness.Terminal(root, fixture, home=base, access="full", extensions="+mcp_servers")
                try:
                    terminal.wait("| C:")
                    terminal.send("/mcp refresh\r")
                    terminal.wait("Workspace MCP server workspace")
                    terminal.wait("保存して許可")
                    self.assertRegex(terminal.screen(), r"SHA-256 [a-f0-9]{64}")
                    time.sleep(.55)
                    if case == "changed":
                        write_config("read")
                    start = len(terminal.data)
                    terminal.send(key)
                    terminal.wait("このセッションで読み込んだ道具", start)
                    self.assertIn("取得済" if case in ("session", "persistent") else "未取得", terminal.screen())
                    records = base / ".local/share/hrns/approvals/records.json"
                    rows = json.loads(records.read_text())["records"] if records.exists() else []
                    self.assertEqual([row["scope"]["kind"] for row in rows],
                                     [case] if case in ("session", "persistent") else [])
                    if rows:
                        start = len(terminal.data)
                        terminal.send("\x1b")
                        terminal.wait("| C:", start)
                        terminal.send("/approvals\r")
                        terminal.wait(rows[0]["record_id"], start)
                        start = len(terminal.data)
                        terminal.send("\x1b")
                        terminal.wait("| C:", start)
                        terminal.send(f"/approvals revoke {rows[0]['record_id']}\r")
                        terminal.wait("有効な承認はありません", start)
                    start = len(terminal.data)
                    terminal.send("\x1b")
                    terminal.wait("| C:", start)
                    terminal.send("/quit\r")
                    self.assertEqual(terminal.finish(), 0)
                finally:
                    terminal.close()

    def test_mcp_opens_detail_without_starting_a_turn(self):
        with tempfile.TemporaryDirectory(prefix="hrns-tui-mcp-", dir="/tmp") as tmp:
            root = Path(tmp) / "workspace"
            root.mkdir()
            fixture = Path(tmp) / "fixture.json"
            fixture.write_text(json.dumps([{"role": "assistant", "content": "Fixture reply."}]))
            script = Path(__file__).with_name("fixtures") / "mcp_economy_server.py"
            user_mcp_config(tmp).write_text(json.dumps({"mcpServers": {"fixture-server": {
                "command": sys.executable, "args": [str(script), tmp, "fixture-server", "1"]}}}))
            terminal = harness.Terminal(root, fixture, access="full", extensions="+mcp_servers")
            try:
                terminal.wait("| C:")
                terminal.send("/mcp\r")
                terminal.wait("fixture-server")
                self.assertFalse((Path(tmp) / "started").exists())
                if session_log(root).exists():
                    events = [json.loads(line) for line in session_log(root).read_text().splitlines()]
                    self.assertFalse(any(event.get("type") == "user" for event in events))
                start = len(terminal.data)
                terminal.send("\x1b")
                terminal.wait("| C:", start)
                start = len(terminal.data)
                terminal.send("/mcp mode deferred\r")
                terminal.wait("設定 deferred", start)
                start = len(terminal.data)
                terminal.send("\x1b")
                terminal.wait("| C:", start)
                terminal.send("Continue normally\r")
                terminal.wait("Fixture reply.")
                terminal.wait("終了 0")
                state = json.loads((root / ".hrns" / "main.json").read_text())
                self.assertEqual(state["mcp_disclosure"]["mode"], "deferred")
                terminal.send("/quit\r")
                self.assertEqual(terminal.finish(), 0)
            finally:
                terminal.close()

    def test_mcp_review_cached_tool_name_uses_an_opaque_label(self):
        with tempfile.TemporaryDirectory(prefix="hrns-tui-mcp-label-", dir="/tmp") as tmp:
            root = Path(tmp) / "workspace"
            root.mkdir()
            fixture = Path(tmp) / "fixture.json"
            fixture.write_text(json.dumps([{"role": "assistant", "content": "Ready."}]))
            script = Path(__file__).with_name("fixtures") / "mcp_economy_server.py"
            (Path(tmp) / "alpha-malformed").write_text(json.dumps({"tools": [{
                "name": "https://example.test/private?token=fixture-name-canary",
                "inputSchema": {"type": "object"},
            }]}))
            user_mcp_config(tmp).write_text(json.dumps({"mcpServers": {"alpha": {
                "command": sys.executable, "args": [str(script), tmp, "alpha", "1"]}}}))
            terminal = harness.Terminal(root, fixture, access="full", extensions="+mcp_servers")
            try:
                terminal.wait("| C:")
                terminal.send("/mcp refresh\r")
                terminal.wait("取得済")
                start = len(terminal.data)
                terminal.send("\x1b")
                terminal.wait("| C:", start)
                start = len(terminal.data)
                terminal.send("/mcp tools alpha\r")
                terminal.wait("キャッシュされた道具", start)
                terminal.wait("alpha/", start)
                self.assertNotIn(b"example.test", terminal.data[start:])
                self.assertNotIn(b"fixture-name-canary", terminal.data[start:])
            finally:
                terminal.close()

    def test_idle_ctrl_c_preserves_exact_draft_then_empty_ctrl_c_exits(self):
        with tempfile.TemporaryDirectory(prefix="hrns-tui-idle-ctrl-c-", dir="/tmp") as tmp:
            root = Path(tmp) / "workspace"
            root.mkdir()
            fixture = Path(tmp) / "fixture.json"
            fixture.write_text(json.dumps([{"role": "assistant", "content": "Draft received."}]))
            terminal = harness.Terminal(root, fixture)
            draft = "  unsent α😊 draft  "
            try:
                terminal.wait("| C:")
                terminal.send("discarded draft\x03")
                terminal.send("\r")  # The draft is gone, so this submits nothing.
                self.assertIsNone(terminal.process.poll())
                terminal.send("discarded too\x04")  # Past the end, Ctrl+D discards as well.
                terminal.send(draft + "\r")
                terminal.wait("Draft received.")
                terminal.wait("終了 0")
                self.assertIsNone(terminal.process.poll())
                events = [json.loads(line) for line in (session_log(root)).read_text().splitlines()]
                self.assertEqual([event["text"] for event in events if event.get("type") == "user"], [draft])
                terminal.send("\x04")  # Empty input: Ctrl+D quits, as Ctrl+C does.
                self.assertEqual(terminal.finish(), 0)
            finally:
                terminal.close()

    def test_rewind_takes_the_last_request_off_the_screen_and_into_the_composer(self):
        with tempfile.TemporaryDirectory(prefix="hrns-tui-rewind-", dir="/tmp") as tmp:
            root = Path(tmp) / "workspace"
            root.mkdir()
            fixture = Path(tmp) / "fixture.json"
            fixture.write_text(json.dumps([{"role": "assistant", "content": "Answer one."},
                                           {"role": "assistant", "content": "Answer two."}]))
            terminal = harness.Terminal(root, fixture)
            try:
                terminal.wait("| C:")
                terminal.send("keep this request\r")
                terminal.wait("Answer one.")
                terminal.wait("終了 0")
                terminal.send("drop this request\r")
                terminal.wait("drop this request")
                time.sleep(1.5)
                terminal.wait("終了 0")
                terminal.send("/rewind\r")
                terminal.wait("入力欄に戻しました")
                terminal.wait_wrapped("> drop this request")
                screen = terminal.screen()
                self.assertIn("keep this request", screen)
                self.assertNotIn("あなた: drop this request", screen)
                self.assertIn("> drop this request", screen)
            finally:
                terminal.close()

    def test_header_shows_remaining_context_and_weekly_allowance(self):
        with tempfile.TemporaryDirectory(prefix="hrns-tui-meters-", dir="/tmp") as tmp:
            root = Path(tmp) / "workspace"
            root.mkdir()
            fixture = Path(tmp) / "fixture.json"
            fixture.write_text(json.dumps([{"choices": [{"message": {"role": "assistant", "content": "Measured."},
                "finish_reason": "stop"}], "usage": {"total_tokens": 5, "weekly_used_percent": 30}}]))
            terminal = harness.Terminal(root, fixture)
            try:
                terminal.wait("C:-- W:--")
                terminal.send("hello\r")
                terminal.wait("Measured.")
                terminal.wait("終了 0")
                terminal.settle()
                screen = terminal.screen()
                self.assertRegex(screen, r"C:\d+% left W:70% left")
                self.assertIn("hello", screen)
                raw = re.sub(rb"\x1b\[[0-9;?]*[A-Za-z]", b"", terminal.data).decode(errors="replace")
                self.assertNotIn("コンテキスト 残り", raw)
                self.assertTrue(screen.splitlines()[-2].strip().startswith("─"))
                self.assertNotIn("▏", raw)
                terminal.send("/quit\r")
                self.assertEqual(terminal.finish(), 0)
            finally:
                terminal.close()

    def test_status_line_is_scripted_from_home_and_falls_back_on_error(self):
        for source, expected in [("return function(s) return 'MINE ' .. s.model end", "MINE "),
                                 ("return function(s) return os.getenv('HOME') end", "statusline.lua エラー"),
                                 ("not lua", "statusline.lua エラー")]:
            with self.subTest(source=source), tempfile.TemporaryDirectory(prefix="hrns-tui-line-", dir="/tmp") as tmp:
                base = Path(tmp)
                root = base / "workspace"
                root.mkdir()
                (base / ".config/hrns").mkdir(parents=True)
                (base / ".config/hrns/statusline.lua").write_text(source)
                terminal = harness.Terminal(root, None, home=base)
                try:
                    terminal.wait(expected)
                    if "エラー" in expected:
                        terminal.wait("| C:")
                    terminal.send("\x03")
                    self.assertEqual(terminal.finish(), 0)
                finally:
                    terminal.close()

    def test_ctrl_p_n_recall_and_restore_unsent_draft(self):
        with tempfile.TemporaryDirectory(prefix="hrns-tui-ctrl-pn-", dir="/tmp") as tmp:
            root = Path(tmp) / "workspace"
            root.mkdir()
            fixture = Path(tmp) / "fixture.json"
            fixture.write_text(json.dumps([{"role": "assistant", "content": "Navigation done."}]))
            terminal = harness.Terminal(root, fixture)
            try:
                terminal.wait("| C:")
                terminal.send("/help\r")
                terminal.wait("/login 接続先を選んで認証")  # help rendered; earlier lines scroll off 24 rows
                for keys in ["history α😊\r", "\x10\r", "draft β\x10\x0e\r"]:
                    start = len(terminal.data)
                    terminal.send(keys)
                    terminal.wait("Navigation done.", start=start)
                    terminal.wait("終了 0", start=start)
                terminal.send("/quit\r")
                self.assertEqual(terminal.finish(), 0)
                events = [json.loads(line) for line in (session_log(root)).read_text().splitlines()]
                self.assertEqual([event["text"] for event in events if event.get("type") == "user"],
                                 ["history α😊", "history α😊", "draft β"])
                self.assertTrue(json.loads(terminal.restored.read_text()))
            finally:
                terminal.close()

    def test_ctrl_d_matches_delete_one_grapheme_and_never_submits_or_quits(self):
        for delete in ["\x04", "\x1b[3~"]:
            with self.subTest(delete=repr(delete)), tempfile.TemporaryDirectory(
                    prefix="hrns-tui-forward-delete-", dir="/tmp") as tmp:
                root = Path(tmp) / "workspace"
                root.mkdir()
                fixture = Path(tmp) / "fixture.json"
                fixture.write_text(json.dumps([{"role": "assistant", "content": "Deletion received."}]))
                terminal = harness.Terminal(root, fixture)
                try:
                    terminal.wait("| C:")
                    terminal.send("/help\r")
                    terminal.wait("/login 接続先を選んで認証")
                    if delete != "\x04":  # Ctrl+D on empty input quits; see the draft test.
                        terminal.send(delete)
                    draft = "Ae\u0301👩‍👩‍👧‍👦🇯🇵漢\nZ"
                    terminal.send("\x1b[200~" + draft + "\x1b[201~" + ("" if delete == "\x04" else delete))
                    terminal.send("\x01" + delete)  # Delete Z at the last line's start.
                    terminal.send("\x1b[D" + delete)  # Delete the newline, joining lines.
                    terminal.send("\x01\x1b[C" + delete)  # Combining grapheme.
                    terminal.send(delete + delete)  # ZWJ family and flag, one each.
                    terminal.send("!")  # Cursor stayed before 漢.
                    terminal.wait("A!漢")
                    # Nothing was submitted, so no session log exists yet.
                    self.assertFalse(session_log(root).exists())
                    self.assertIsNone(terminal.process.poll())
                    terminal.send("\r")
                    terminal.wait("Deletion received.")
                    terminal.wait("終了 0")
                    events = [json.loads(line) for line in session_log(root).read_text().splitlines()]
                    self.assertEqual([e["text"] for e in events if e.get("type") == "user"], ["A!漢"])
                    terminal.send("/quit\r")
                    self.assertEqual(terminal.finish(), 0)
                    self.assertTrue(json.loads(terminal.restored.read_text()))
                finally:
                    terminal.close()

    def test_line_keys_edit_only_current_logical_line(self):
        # Both common Home/End encodings and Ctrl+A/E, including an empty
        # middle line, a visually wrapped line and multicodepoint graphemes.
        for home, end in [("\x1b[H", "\x1b[F"), ("\x1b[1~", "\x1b[4~"),
                          ("\x01", "\x05")]:
            with self.subTest(home=repr(home)), tempfile.TemporaryDirectory(
                    prefix="hrns-tui-home-end-", dir="/tmp") as tmp:
                root = Path(tmp) / "workspace"
                root.mkdir()
                fixture = Path(tmp) / "fixture.json"
                fixture.write_text(json.dumps([{"role": "assistant", "content": "Line keys received."}]))
                terminal = harness.Terminal(root, fixture)
                try:
                    terminal.wait("| C:")
                    middle = "漢e\u0301👩‍👩‍👧‍👦🇯🇵" + "x" * 110 + "終"
                    terminal.send("\x1b[200~first\n" + middle + "\n\nlast\x1b[201~")
                    # Start of last line -> empty line -> end of middle line.
                    terminal.send(home + "\x1b[D" + home + end + "\x1b[D")
                    terminal.send(home + home + "\x1b[3~新" + end + end + "\x7f末")
                    # Left/Right still move over the whole combining grapheme.
                    terminal.send(home + "\x1b[C\x1b[C\x1b[D!" + end + "\r")
                    terminal.wait("Line keys received.")
                    terminal.wait("終了 0")
                    events = [json.loads(line) for line in
                        (session_log(root)).read_text().splitlines()]
                    self.assertEqual([event["text"] for event in events if event.get("type") == "user"],
                        ["first\n新!" + middle[len("漢"):-len("終")] + "末\n\nlast"])
                    terminal.send("/quit\r")
                    self.assertEqual(terminal.finish(), 0)
                    self.assertTrue(json.loads(terminal.restored.read_text()))
                finally:
                    terminal.close()

    def test_word_kill_yank_exact_utf8_and_shared_buffer(self):
        cases = [
            # Word kill includes trailing punctuation, emoji and newline; yank
            # at another cursor position, after a no-op word kill at byte zero.
            ("head\ne\u0301lan, 👩‍👩‍👧‍👦🇯🇵 \t\ntail",
             "\x01\x17\x01\x1b[D\x01\x17\x19",
             "e\u0301lan, 👩‍👩‍👧‍👦🇯🇵 \t\nhead\ntail"),
            # Ctrl+U seeds the same buffer; no-op Ctrl+W preserves it.
            ("漢e\u0301👩‍💻", "\x15\x17\x19", "漢e\u0301👩‍💻"),
            # Ctrl+K replaces the word kill, and no-op Ctrl+W preserves it.
            ("old new", "\x17\x01\x0b\x17\x19", "old "),
            # No-op Ctrl+K must not overwrite a successful Ctrl+W kill.
            ("prefix 日本語👩‍💻", "\x17\x0b\x19", "prefix 日本語👩‍💻"),
        ]
        for draft, keys, expected in cases:
            with self.subTest(draft=draft, keys=repr(keys)), tempfile.TemporaryDirectory(
                    prefix="hrns-tui-word-yank-", dir="/tmp") as tmp:
                root = Path(tmp) / "workspace"
                root.mkdir()
                fixture = Path(tmp) / "fixture.json"
                fixture.write_text(json.dumps([{"role": "assistant", "content": "Yank received."}]))
                terminal = harness.Terminal(root, fixture)
                try:
                    terminal.wait("| C:")
                    terminal.send("\x1b[200~" + draft + "\x1b[201~")
                    terminal.send(keys + "\r")
                    terminal.wait("Yank received.")
                    terminal.wait("終了 0")
                    events = [json.loads(line) for line in
                        (session_log(root)).read_text().splitlines()]
                    self.assertEqual([event["text"] for event in events if event.get("type") == "user"],
                                     [expected])
                    terminal.send("/quit\r")
                    self.assertEqual(terminal.finish(), 0)
                    self.assertTrue(json.loads(terminal.restored.read_text()))
                finally:
                    terminal.close()

    def test_long_reply_tail_remains_visible_in_conversation(self):
        with tempfile.TemporaryDirectory(prefix="hrns-tui-long-reply-", dir="/tmp") as tmp:
            root = Path(tmp) / "workspace"
            root.mkdir()
            fixture = Path(tmp) / "fixture.json"
            reply = "x" * 5000 + "VISIBLE_TAIL"
            fixture.write_text(json.dumps([{"role": "assistant", "content": reply}]))
            terminal = harness.Terminal(root, fixture)
            try:
                terminal.wait("| C:")
                terminal.send("Show the full reply.\r")
                terminal.wait("VISIBLE_TAIL")
                terminal.wait("終了 0")
                terminal.send("/quit\r")
                self.assertEqual(terminal.finish(), 0)
                self.assertTrue(json.loads(terminal.restored.read_text()))
            finally:
                terminal.close()

    def test_submitted_instruction_keeps_outer_whitespace(self):
        with tempfile.TemporaryDirectory(prefix="hrns-tui-prompt-bytes-", dir="/tmp") as tmp:
            root = Path(tmp) / "workspace"
            root.mkdir()
            fixture = Path(tmp) / "fixture.json"
            fixture.write_text(json.dumps([{"role": "assistant", "content": "Prompt received."}]))
            terminal = harness.Terminal(root, fixture)
            try:
                terminal.wait("| C:")
                prompt = "  leading spaces\nindented  \n"
                terminal.send("\x1b[200~" + prompt + "\x1b[201~\r")
                terminal.wait("Prompt received.")
                terminal.wait("終了 0")
                events = [json.loads(line) for line in
                    (session_log(root)).read_text().splitlines()]
                self.assertTrue(any(event.get("type") == "user" and event.get("text") == prompt
                    for event in events))
                terminal.send("/quit\r")
                self.assertEqual(terminal.finish(), 0)
                self.assertTrue(json.loads(terminal.restored.read_text()))
            finally:
                terminal.close()

    def test_escape_twice_puts_the_previous_request_back(self):
        with tempfile.TemporaryDirectory(prefix="hrns-tui-esc-esc-", dir="/tmp") as tmp:
            root = Path(tmp) / "workspace"
            root.mkdir()
            fixture = Path(tmp) / "fixture.json"
            fixture.write_text(json.dumps([{"role": "assistant", "content": "First answer."}]))
            terminal = harness.Terminal(root, fixture)
            try:
                terminal.wait("| C:")
                terminal.send("explain zebra stripes\r")
                terminal.wait("First answer.")
                terminal.wait("終了 0")
                terminal.send("\x1b")
                time.sleep(0.1)
                terminal.send("\x1b")
                terminal.wait("直前の依頼を入力欄に戻しました")
                terminal.send("\x15")  # clear the composer before quitting
                terminal.send("/quit\r")
                self.assertEqual(terminal.finish(), 0)
            finally:
                terminal.close()

    def test_ctrl_o_toggles_output_and_tools_opens_history(self):
        with tempfile.TemporaryDirectory(prefix="hrns-tui-ctrl-o-", dir="/tmp") as tmp:
            root = Path(tmp) / "workspace"
            root.mkdir()
            fixture = Path(tmp) / "fixture.json"
            fixture.write_text(json.dumps([{"role": "assistant", "content": "Nothing to do."}]))
            terminal = harness.Terminal(root, fixture)
            try:
                terminal.wait("| C:")
                terminal.send("\x0f")
                terminal.wait("ツールの出力を表示中")
                terminal.send("\x0f")
                terminal.wait("ツールの出力を閉じました")
                terminal.send("/tools\r")
                terminal.wait("ツール履歴")
                terminal.send("\x1b")
                terminal.send("/quit\r")
                self.assertEqual(terminal.finish(), 0)
            finally:
                terminal.close()

    def test_six_line_draft_expands_then_submits_exact_text(self):
        with tempfile.TemporaryDirectory(prefix="hrns-tui-composer-", dir="/tmp") as tmp:
            root = Path(tmp) / "workspace"
            root.mkdir()
            fixture = Path(tmp) / "fixture.json"
            fixture.write_text(json.dumps([{"role": "assistant", "content": "Composer submitted."}]))
            terminal = harness.Terminal(root, fixture)
            try:
                terminal.wait("| C:")
                text = "one\ntwo\nthree\nfour\nfive\nsix"
                pasted = len(terminal.data)
                terminal.send("\x1b[200~" + text + "\x1b[201~")
                terminal.wait("six")
                # All six pasted lines are visible in the expanded composer before sending.
                visible = re.sub(rb"\x1b\[[0-9;?]*[ -/]*[@-~]", b"", terminal.data[pasted:])
                for line in text.split("\n"):
                    self.assertIn(line.encode(), visible)
                terminal.send("\r")
                terminal.wait("Composer submitted.")
                terminal.wait("終了 0")
                events = [json.loads(line) for line in
                    (session_log(root)).read_text().splitlines()]
                self.assertTrue(any(event.get("type") == "user" and event.get("text") == text
                    for event in events))
                terminal.send("/quit\r")
                self.assertEqual(terminal.finish(), 0)
                self.assertTrue(json.loads(terminal.restored.read_text()))
            finally:
                terminal.close()


if __name__ == "__main__":
    unittest.main()
