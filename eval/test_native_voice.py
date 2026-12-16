"""Offline macOS voice replay through the real Full TUI. Never opens the microphone."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

if __package__:
    from .native_tui.driver import BIN, Terminal
else:
    from native_tui.driver import BIN, Terminal


class Voice(unittest.TestCase):
    def test_voice_refuses_headless(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Path(tmp) / "fixture.json"
            fixture.write_text("[]")
            result = subprocess.run([BIN, "--root", tmp, "--voice", "--fixture", fixture, "-p", "test"],
                                    capture_output=True, timeout=10)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(b"--voice", result.stderr)

    @unittest.skipUnless(sys.platform == "darwin", "requires macOS Speech")
    def test_on_device_wav_becomes_user_turn(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            work = base / "work"
            work.mkdir()
            wav = base / "request.wav"
            subprocess.run(["/usr/bin/say", "-v", "Samantha", "-o", wav, "--file-format=WAVE",
                            "--data-format=LEI16@16000", "Please open the calendar"],
                           check=True, timeout=20)
            self.assertGreater(wav.stat().st_size, 44)
            config = base / "config.json"
            config.write_text(json.dumps({"voice_locale": "en-US", "model": "fixture"}))
            fixture = base / "response.json"
            fixture.write_text(json.dumps([{"role": "assistant", "content": "Voice fixture answered."}]))
            terminal = Terminal(work, fixture, ["--config", config, "--voice"],
                                access="full", extensions="+desktop_use",
                                extra_env={"HRNS_NO_UPDATE_CHECK": "1", "HRNS_TEST_VOICE_WAV": str(wav)})
            try:
                deadline = time.monotonic() + 25
                while time.monotonic() < deadline:
                    terminal.settle(.2)
                    screen = terminal.screen()
                    if "Speech Recognition permission required" in screen or (
                            "On-device Speech Recognition unavailable" in screen):
                        terminal.send("Text still works\r")
                        terminal.wait("Voice fixture answered.")
                        reason = ("Speech Recognition permission required" if "permission required" in screen
                                  else "on-device en-US unavailable")
                        self.skipTest(reason)
                    if "Voice fixture answered." in screen:
                        break
                else:
                    self.fail(f"No voice turn received\n{terminal.screen()}")
                rows = map(json.loads, (work / ".hrns/main.jsonl").read_text().splitlines())
                users = [row["text"] for row in rows if row.get("type") == "user"]
                self.assertEqual(len(users), 1)
                self.assertIn("calendar", users[0].lower())
                self.assertFalse(list(work.rglob("*.wav")))
            finally:
                terminal.send("/quit\r")
                try:
                    self.assertEqual(terminal.finish(), 0)
                    self.assertTrue(json.loads(terminal.restored.read_text()))
                finally:
                    if terminal.process.poll() is None:
                        terminal.close()
                    else:
                        os.close(terminal.master)
                        os.close(terminal.slave)


if __name__ == "__main__":
    unittest.main()
