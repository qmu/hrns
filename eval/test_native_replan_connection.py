"""Offline checks for explicit Full headless connection selection."""
import os
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from test_native_terminal import Terminal

ROOT = Path(__file__).resolve().parents[1]
BIN = Path(os.environ.get("HRNS_TEST_NATIVE_EXECUTABLE", ROOT / "target/debug/hrns"))


class ReplanConnectionTests(unittest.TestCase):
    def test_switching_to_an_api_account_asks_for_a_model(self):
        with tempfile.TemporaryDirectory(prefix="hrns-m1-connection-") as tmp:
            base=Path(tmp);home=base/"home";home.mkdir()
            root=base/"workspace";root.mkdir()
            auth=home/".local/share/hrns-control/auth"
            auth.mkdir(parents=True,mode=0o700)
            for name,value in [
                ("account.json",{"subject":"synthetic-chatgpt","display_name":"ChatGPT test","access_token":"synthetic"}),
                ("anthropic.json",{"api_key":"synthetic"}),
                ("selected-connection.json",{"id":"legacy","model":"gpt-test"})]:
                file=auth/name;file.write_text(json.dumps(value));file.chmod(0o600)
            fixture=base/"fixture.json";fixture.write_text(json.dumps([{"role":"assistant","content":"ok"}]))
            terminal=Terminal(root,fixture,home=home)
            try:
                terminal.wait("待機")
                terminal.send("/accounts\r")
                terminal.wait("Anthropic API")
                terminal.send("\x1b[B\r")
                terminal.wait("この接続に使うモデル名を /model 名前 で入力してください")
                terminal.send("claude-test\r")
                terminal.wait_wrapped("legacy · claude-test")
                self.assertEqual(json.loads((auth/"selected-connection.json").read_text())["model"],"claude-test")
                terminal.send("go\r")
                terminal.wait("ok",seconds=20)
            finally:
                terminal.close()

    def test_model_picks_connection_then_model_then_effort(self):
        with tempfile.TemporaryDirectory(prefix="hrns-model-stages-", dir="/tmp") as tmp:
            base=Path(tmp);home=base/"home";home.mkdir()
            root=base/"workspace";root.mkdir()
            commands=base/"bin";commands.mkdir()
            cli=commands/"claude"
            cli.write_text("""#!/bin/sh
if [ "$1 $2" = "auth status" ]; then echo '{"loggedIn":true,"email":"connected@example.invalid"}'; exit 0; fi
exit 99
""");cli.chmod(0o700)
            auth=home/".local/share/hrns-control/auth"
            auth.mkdir(parents=True,mode=0o700)
            before={"id":"legacy","model":"gpt-test"}
            for name,value in [
                ("account.json",{"subject":"synthetic-chatgpt","display_name":"first@example.invalid","access_token":"synthetic"}),
                ("selected-connection.json",before)]:
                file=auth/name;file.write_text(json.dumps(value));file.chmod(0o600)
            selected=lambda:json.loads((auth/"selected-connection.json").read_text())
            terminal=Terminal(root,None,home=home,path=str(commands))
            def step(keys,text):
                mark=len(terminal.data);terminal.send(keys);terminal.wait(text,mark);terminal.settle()
                return terminal.screen()
            try:
                terminal.wait("待機")
                screen=step("/model\r","接続を選ぶ")
                self.assertRegex(screen,r"❯ ChatGPT +· first@example.invalid +● 現在")
                self.assertIn("Claude Code · connected@example.invalid",screen)
                self.assertNotIn("gpt-test",screen.split("接続を選ぶ")[1])
                screen=step("\r","モデルを選ぶ")
                self.assertIn("gpt-test  (現在)",screen)
                self.assertNotIn("Claude Code",screen)
                step("\x1b","接続を選ぶ")
                screen=step("\x1b[B\r","クライアントの既定モデル")
                self.assertNotIn("gpt-",screen)
                step("\r","推論エフォート · claude-default")
                step("\x1b","モデルを選ぶ")
                step("\x1b","接続を選ぶ")
                self.assertEqual(selected(),before)
                step("\r","モデルを選ぶ")
                step("\r","推論エフォート · claude-default")
                step("\r","モデルを claude-default に切り替えました")
                self.assertEqual(selected(),{"id":"claude-code","model":"claude-default"})
            finally:
                terminal.close()

    def test_invalid_connection_id_is_refused_before_inference(self):
        with tempfile.TemporaryDirectory(prefix="hrns-m1-connection-") as tmp:
            base = Path(tmp)
            home = base / "home"
            home.mkdir()
            root = base / "workspace"
            root.mkdir()
            result = subprocess.run([str(BIN), "--root", str(root), "-p", "go",
                                     "--connection", "not-a-connection-id"],
                                    env=dict(os.environ, HOME=str(home)), capture_output=True,
                                    text=True, timeout=10)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("invalid connection identity", result.stderr)

    def test_connection_model_mismatch_is_one_sentence(self):
        with tempfile.TemporaryDirectory(prefix="hrns-m1-connection-") as tmp:
            base = Path(tmp)
            home = base / "home"
            profile = home / ".local/share/hrns-control/connections/claude-code"
            profile.mkdir(parents=True)
            directory = profile
            while directory != base:
                directory.chmod(0o700)
                directory = directory.parent
            root = base / "workspace"
            root.mkdir()
            result = subprocess.run([str(BIN), "--root", str(root), "-p", "go",
                                     "--connection", "claude-code", "--model", "gpt-6.1-sol"],
                                    env=dict(os.environ, HOME=str(home)), capture_output=True,
                                    text=True, timeout=10)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Claude Code connection cannot use another provider's credentials", result.stderr)
            self.assertEqual(len(result.stderr.strip().splitlines()), 1)


if __name__ == "__main__":
    unittest.main()
