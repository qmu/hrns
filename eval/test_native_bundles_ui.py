"""Offline checks of bundle selection on both Full surfaces."""
import json
from pathlib import Path
import tempfile
import unittest

from test_native_terminal import Terminal
from test_native_web import Server

BIN = Path(__file__).resolve().parents[1] / "target/debug/hrns"


class BundleUI(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.base = Path(work.name).resolve()
        bundle = self.base / "headless-review.json"
        bundle.write_text(json.dumps(dict(schema_version=1, name=bundle.stem,
            extends="standard", plugins=["-coding_tools", "+decide"])))
        self.args = ("--bundle", str(bundle))

    def test_tui(self):
        root = self.base / "workspace"
        root.mkdir()
        fixture = self.base / "offline.json"
        fixture.write_text('[{"role":"assistant","content":"review complete"}]')
        term = Terminal(root, fixture, extra_args=self.args, binary=BIN)
        self.addCleanup(term.close)
        term.wait("[bundle:headless-review]")
        term.send("hello\r")
        term.wait_wrapped("review complete", seconds=20)
        saved = json.loads((root / ".hrns/main.json").read_text())["session_plan"]
        self.assertEqual(saved["bundle"], "headless-review")
        self.assertNotIn("coding_tools", saved["plugins"])
        term.send("/quit\r")
        self.assertEqual(term.finish(), 0)

    def test_web(self):
        server = Server(self.base, [], extra=self.args, binary=BIN)
        self.addCleanup(server.close)
        about = server.api("/api/about")
        self.assertEqual(about["bundle"], "headless-review")
        self.assertIn("decide", about["resolved_plugins"])
        self.assertNotIn("coding_tools", about["resolved_plugins"])

    def test_default_web_request(self):
        from test_native_replan_request_shape import FIXTURE, PLUGIN
        plugin = self.base / "capture.lua"
        plugin.write_text(PLUGIN)
        server = Server(self.base, [{"role": "assistant", "content": "Done."}],
                        extra=("--plugin", str(plugin), "--access", "hermetic"), binary=BIN)
        self.addCleanup(server.close)
        self.assertEqual(server.api("/api/about")["bundle"], "web")
        server.api("/api/run", {"prompt": "hello"})
        self.assertEqual(server.done()["exit_code"], 0)
        raw = (server.root / "request-shape.json").read_text()
        shape = json.loads(raw.replace(str(server.root.resolve()), "<workspace>")
                           .replace("OS: macos;", "OS: <os>;").replace("OS: linux;", "OS: <os>;"))
        expected = json.loads(FIXTURE.read_text())
        self.assertEqual(shape["tools"], expected["tools"])
        self.assertEqual(shape["messages"][0]["content"], expected["messages"][0]["content"])

    def test_explicit_minimum_ignores_saved_extensions(self):
        pref = self.base / ".config/hrns/config.json"
        pref.parent.mkdir(parents=True)
        pref.write_text(json.dumps({"extensions": ["decide"]}))
        server = Server(self.base, [], extra=("--bundle", "minimum"), binary=BIN)
        self.addCleanup(server.close)
        about = server.api("/api/about")
        self.assertEqual(about["bundle"], "minimum")
        self.assertNotIn("decide", about["resolved_plugins"])
