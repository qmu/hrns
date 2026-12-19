"""Offline Full catalog and macOS window dry-run. No network or permissions prompts."""
import ctypes
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
BIN = Path(os.environ.get("HRNS_DESKTOP_BIN", ROOT / "target/debug/hrns"))



class Desktop(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.work = self.base / "work"
        self.work.mkdir()
        self.env = dict(os.environ, HOME=str(self.base))
        self.args = [BIN, "--root", self.work, "--preset", "full", "--extensions", "+desktop_use"]

    def test_parent_only(self):
        for flags, present in [(["--access", "full"], True), (["--access", "workspace"], False),
                               (["--access", "hermetic"], False), (["--access", "full", "--no-exec"], False),
                               (["--access", "full", "--read-only"], False)]:
            out = subprocess.run(self.args + ["--list-tools"] + flags, capture_output=True, env=self.env)
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertEqual(b"operate_desktop" in out.stdout, present, flags)

    def test_policy_before_observation(self):
        fixture = self.base / "policy.json"
        def call(target):
            args = json.dumps(dict(goal="preview", target_app=target))
            fn = dict(name="operate_desktop", arguments=args)
            return dict(role="assistant", tool_calls=[dict(id=target, type="function", function=fn)])
        fixture.write_text(json.dumps([call("Terminal"), call("Fixture"),
                                       dict(role="assistant", content="Finished")]))
        # Explicit ungranted Clef must never silently fall back to chat.
        config = self.base / "ungranted.json"
        config.write_text(json.dumps({"desktop_decider": "clef-2"}))
        proc = subprocess.run(self.args + ["--access", "full", "--config", config, "--fixture", fixture, "-p", "Preview"],
                              env=self.env, capture_output=True, timeout=20)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        lines = (self.work / ".hrns/main.jsonl").read_text().splitlines()
        results = [json.loads(row["result"]) for row in map(json.loads, lines)
                   if row.get("type") == "tool_end" and row.get("name") == "operate_desktop"]
        self.assertEqual(len(results), 2)
        for result in results:
            self.assertFalse(result["verified"])
            self.assertEqual(result["decision_calls"], 0)
            self.assertEqual(result["actor_calls"], 0)
        if sys.platform == "darwin":
            self.assertEqual(results[0]["stop_reason"], "target_denied")
            self.assertIn("grant", results[1]["stop_reason"])
        else:
            self.assertTrue(all(r["status"] == "unavailable" for r in results))

    @unittest.skipUnless(sys.platform == "darwin", "macOS required")
    def test_dry_run(self):
        frameworks = "/System/Library/Frameworks/"
        ax = ctypes.CDLL(frameworks + "ApplicationServices.framework/ApplicationServices")
        ax.AXIsProcessTrusted.restype = ctypes.c_bool
        if not ax.AXIsProcessTrusted():
            self.skipTest("Accessibility permission required")
        cg = ctypes.CDLL(frameworks + "CoreGraphics.framework/CoreGraphics")
        cg.CGPreflightScreenCaptureAccess.restype = ctypes.c_bool
        if not cg.CGPreflightScreenCaptureAccess():
            self.skipTest("Screen Recording permission required")
        contents = self.base / "Fixture.app/Contents"
        exe = contents / "MacOS/Fixture"
        exe.parent.mkdir(parents=True)
        bundle = f"org.example.desktopfixture.p{os.getpid()}"
        (contents / "Info.plist").write_bytes(plistlib.dumps(dict(
            CFBundleName="Fixture", CFBundleExecutable="Fixture", CFBundlePackageType="APPL",
            CFBundleIdentifier=bundle)))
        subprocess.run(["swiftc", ROOT / "eval/fixtures/desktop/Fixture.swift", "-o", exe], check=True)
        pressed, ready = self.base / "pressed", self.base / "ready"
        app = subprocess.Popen([exe, pressed, ready])
        try:
            until = time.monotonic() + 10
            while not ready.exists():
                self.assertIsNone(app.poll())
                self.assertLess(time.monotonic(), until)
                time.sleep(.05)
            self.check_preview(bundle, pressed)
        finally:
            if app.poll() is None:
                app.terminate()
            app.wait(timeout=10)

    def test_preview_stopped_before_decision(self):
        result, _ = self.preview("Terminal")
        self.assertEqual(result["decision_calls"], 0)
        self.assertFalse(result["verified"])
        self.assertEqual(result["stop_reason"], "target_denied" if sys.platform == "darwin" else "macOS required")

    def preview(self, bundle):
        config = self.base / "config.json"
        config.write_text(json.dumps({"model": "fixture", "elastic": {
            "decision": {"models": {"clef-2": "cloudflare"}, "max_calls": 1}}}))
        fixture = self.base / "fixture.json"
        args = json.dumps(dict(goal="Press Next", target_app=bundle))
        call = dict(id="test", type="function", function=dict(name="operate_desktop", arguments=args))
        # Chat and decisions consume the same FIFO. A stop before the first
        # decision leaves this entry for the outer model's final chat call.
        stopped = dict(role="assistant", content="Preview stopped")
        fixture.write_text(json.dumps([
            dict(role="assistant", tool_calls=[call]),
            dict(choices=[dict(message=stopped, finish_reason="stop")],
                 answers=dict(goal_done=dict(noul=0), plan_stale=dict(noul=0),
                              pick_action=dict(choice="c1", confidence=.95, probabilities=dict(c1=.95)),
                              consequential=dict(score=.05, confidence=.98, probabilities=[.95, .05]))),
            dict(role="assistant", content="Preview finished")]))
        proc = subprocess.run(self.args + ["--access", "full", "--fixture", fixture, "--config", config,
                                           "-p", "Preview Next"], env=self.env, capture_output=True, timeout=30)
        history = (self.work / ".hrns/main.jsonl").read_text()
        row = next(item for item in map(json.loads, history.splitlines())
                   if item.get("type") == "tool_end" and item.get("name") == "operate_desktop")
        result = json.loads(row["result"])
        self.assertEqual(proc.returncode, 0, (proc.stderr, result))
        return result, history

    def check_preview(self, bundle, pressed):
        result, history = self.preview(bundle)
        self.assertFalse(pressed.exists())
        self.assertFalse(result["verified"])
        if result["status"] == "unavailable" and result["reason"] in (
                "Accessibility permission required", "Screen Recording permission required"):
            self.skipTest(result["reason"])
        if result["stop_reason"] == "screen_locked":
            self.skipTest("AX unavailable under screen lock")
        self.assertEqual(result["status"], "dry-run", result)
        self.assertIn("Next", result["answer"])
        self.assertEqual(result["decision_calls"], 1)
        log = self.work / result["log_path"]
        self.assertEqual([log], list(log.parent.iterdir()))
        self.assertNotIn("fixture-redaction-sentinel", history + log.read_text())
        self.assertNotIn("/9j/", history + log.read_text())


if __name__ == "__main__":
    unittest.main()
