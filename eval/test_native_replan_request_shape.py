"""Offline first-request snapshot for Full's ordinary queued TUI worker."""
import json
import os
from pathlib import Path
import tempfile
import unittest

from test_native_terminal import Terminal

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests/fixtures/request_shape/tui-worker.json"
FIXTURE_REPLY = "Offline request capture completed"
PLUGIN = "-- hrns-plugin: adds\nhrns.on('request_ready',function(request,state) host.write('request-shape.json',hrns.encode({tools=request.tools,messages=request.messages})) end)\n"


def capture():
    with tempfile.TemporaryDirectory(prefix="hrns-tui-shape-") as tmp:
        base = Path(tmp)
        root = base / "empty-workspace"
        root.mkdir()
        fixture = base / "fixture.json"
        fixture.write_text(json.dumps([{"role": "assistant", "content": FIXTURE_REPLY}]))
        plugin = base / "capture.lua"
        plugin.write_text(PLUGIN)
        terminal = Terminal(root, fixture, extra_args=("--plugin", str(plugin)),
                            binary=os.environ.get("HRNS_TUI_BIN", ROOT / "target/debug/hrns"), path="/usr/bin:/bin")
        try:
            terminal.wait("| C:")
            terminal.send("hello\r")
            # A short response can also appear inside the terminal status text.
            terminal.wait_wrapped(FIXTURE_REPLY, seconds=20)
            # Core names the workspace and OS in its first instruction.
            text = (root / "request-shape.json").read_text().replace(str(root.resolve()), "<workspace>")
            shape = json.loads(text.replace("OS: %s;" % ("macos" if os.uname().sysname == "Darwin" else "linux"), "OS: <os>;"))
            # The hook sees the saved message before the provider removes provenance.
            for message in shape["messages"]:
                message.pop("_hrns_user_text_span", None)
                message.pop("_hrns_original_input", None)
            terminal.send("/quit\r")
            assert terminal.finish() == 0
            return shape
        finally:
            terminal.close()


class RequestShapeTest(unittest.TestCase):
    def test_ordinary_tui_worker_first_request(self):
        self.assertEqual(capture(), json.loads(FIXTURE.read_text()))


if __name__ == "__main__":
    unittest.main()
