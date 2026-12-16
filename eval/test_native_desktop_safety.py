"""Offline macOS probes against the native backend. Never request TCC access."""
import ctypes
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
BIN = Path(os.environ.get("HRNS_DESKTOP_BIN", ROOT / "target/debug/hrns")).resolve()


@unittest.skipUnless(sys.platform == "darwin", "macOS required")

def screen_locked():
    """A locked login session hides every window, so fixture windows cannot be seen or pressed."""
    out = subprocess.run(["/usr/sbin/ioreg", "-n", "Root", "-d1", "-a"], capture_output=True).stdout
    return b"<key>CGSSessionScreenIsLocked</key><true/>" in b"".join(out.split())

class DesktopSafety(unittest.TestCase):
    def setUp(self):
        self.env = dict(os.environ, HRNS_DESKTOP_BIN=str(BIN), CARGO_NET_OFFLINE="true")

    def permission(self, framework, function, label):
        path = f"/System/Library/Frameworks/{framework}.framework/{framework}"
        preflight = getattr(ctypes.CDLL(path), function)
        preflight.restype = ctypes.c_bool
        if not preflight():
            self.skipTest(f"{label} permission required")

    def probe(self, name):
        proc = subprocess.run(
            ["cargo", "test", "--offline", "--all-features", "--bin", "hrns",
             f"desktop::macos::{name}", "--", "--exact", "--ignored", "--nocapture"],
            cwd=ROOT, env=self.env, capture_output=True, text=True, timeout=300)
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        self.assertIn("1 passed", proc.stdout)
        if "SKIP:" in proc.stdout:
            self.skipTest(proc.stdout.split("SKIP:", 1)[1].splitlines()[0])

    def fixture(self, probe):
        if screen_locked():
            self.skipTest("screen is locked")
        self.permission("CoreGraphics", "CGPreflightScreenCaptureAccess", "Screen Recording")
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            contents = base / "Fixture.app/Contents"
            exe = contents / "MacOS/Fixture"
            exe.parent.mkdir(parents=True)
            bundle = f"org.example.desktopfixture.safety.p{os.getpid()}"
            (contents / "Info.plist").write_bytes(plistlib.dumps(dict(
                CFBundleName="Fixture", CFBundleExecutable="Fixture",
                CFBundlePackageType="APPL", CFBundleIdentifier=bundle)))
            subprocess.run(["swiftc", ROOT / "eval/fixtures/desktop/Fixture.swift", "-o", exe],
                           check=True, timeout=120)
            ready, pressed, swap = base / "ready", base / "pressed", base / "swap"
            self.env.update(HRNS_TEST_FIXTURE_APP=bundle, HRNS_TEST_FIXTURE_SWAP=str(swap))
            app = subprocess.Popen([exe, pressed, ready, swap])
            try:
                until = time.monotonic() + 10
                while not ready.exists():
                    self.assertIsNone(app.poll())
                    self.assertLess(time.monotonic(), until)
                    time.sleep(.05)
                time.sleep(.5)
                self.probe("native::" + probe)
                self.assertFalse(pressed.exists())
            finally:
                if app.poll() is None:
                    app.terminate()
                app.wait(timeout=10)

    def test_overlay_excluded(self):
        self.fixture("overlay_excluded")

    def test_modal_invalidates(self):
        self.permission("ApplicationServices", "AXIsProcessTrusted", "Accessibility")
        self.fixture("modal_invalidates")

    def test_takeover_latency(self):
        self.permission("CoreGraphics", "CGPreflightListenEventAccess", "Input Monitoring")
        self.permission("CoreGraphics", "CGPreflightPostEventAccess", "Accessibility")
        self.probe("drive::takeover_latency")


if __name__ == "__main__":
    unittest.main()
