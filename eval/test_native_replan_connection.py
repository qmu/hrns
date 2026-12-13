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
