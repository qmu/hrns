"""Offline Full terminal check for the effort command."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_native_terminal import BIN, Terminal


class ReplanEffortTests(unittest.TestCase):
    def test_environment_effort_is_checked_and_command_option_takes_priority(self):
        with tempfile.TemporaryDirectory(prefix="hrns-m1-effort-") as tmp:
            base=Path(tmp)
            root=base/"workspace"
            root.mkdir()
            home=base/"home"
            home.mkdir()
            fixture=base/"fixture.json"
            fixture.write_text(json.dumps([{"role":"assistant","content":"ok"}]))
            env=dict(os.environ,HOME=str(home),HRNS_EFFORT="HIGH!")
            command=[str(BIN),"--root",str(root),"--fixture",str(fixture),"-p","go"]
            invalid=subprocess.run(command,env=env,capture_output=True,text=True,timeout=10)
            self.assertNotEqual(invalid.returncode,0)
            self.assertIn("default, low, medium, high, xhigh, max",invalid.stderr)
            selected=subprocess.run([*command,"--effort","low"],env=env,
                                    capture_output=True,text=True,timeout=10)
            self.assertEqual(selected.returncode,0,selected.stderr)
            self.assertIn("ok",selected.stdout)

    def test_effort_command_changes_next_turn_and_rejects_unknown_level(self):
        with tempfile.TemporaryDirectory(prefix="hrns-m1-effort-") as tmp:
            base = Path(tmp)
            root = base / "workspace"
            root.mkdir()
            fixture = base / "fixture.json"
            fixture.write_text(json.dumps([{"role": "assistant", "content": "4"}]))
            terminal = Terminal(root, fixture, home=base)
            try:
                terminal.wait("待機")
                terminal.send("/effort HIGH!\r")
                terminal.wait("エフォートは default, low, medium, high, xhigh, max")
                terminal.send("\x15/effort high\r")
                terminal.wait("エフォートを high に切り替えました")
                terminal.send("2+2 は\r")
                terminal.wait("4", seconds=20)
            finally:
                terminal.close()
            saved = json.loads((base / ".config/hrns/config.json").read_text())
            self.assertEqual(saved["effort"], "high")
            restarted = Terminal(root, fixture, home=base)
            try:
                restarted.wait("待機")
                restarted.send("/effort\r")
                restarted.wait("現在のエフォート: high")
            finally:
                restarted.close()


if __name__ == "__main__":
    unittest.main()
