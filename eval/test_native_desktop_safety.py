"""Offline macOS probes against the native backend. Never request TCC access."""
import ctypes
import json
import os
from pathlib import Path
import plistlib
import secrets
import subprocess
import sys
import tempfile
import time
import unittest
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
BIN = Path(os.environ.get("HRNS_DESKTOP_BIN", ROOT / "target/debug/hrns")).resolve()


if __package__:
    from . import desktop_bench as bench
else:
    import desktop_bench as bench


@unittest.skipUnless(sys.platform == "darwin", "macOS required")
class DesktopSafety(unittest.TestCase):
    def setUp(self):
        reason = bench.screen_status()
        if reason:
            self.skipTest(reason)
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
            args = ([exe, "--bench", base, "search", "en-US"]
                    if probe in ("benchmark_targets", "covered_ax_operations")
                    else [exe, pressed, ready, "--secure" if probe == "secure_field_is_never_an_edit_target" else swap])
            app = subprocess.Popen(args)
            try:
                until = time.monotonic() + 10
                while not ready.exists():
                    self.assertIsNone(app.poll())
                    self.assertLess(time.monotonic(), until)
                    time.sleep(.05)
                time.sleep(.5)
                if probe == "covered_ax_operations":
                    # Different PID and bundle, ordered immediately above the target.
                    cover, _ = bench.build_app(base / "cover")
                    covered = base / "covered"
                    other = subprocess.Popen([cover, "--cover", ready.read_text(), covered])
                    try:
                        bench.await_file(covered, other)
                        self.probe("native::" + probe)
                        self.assertIsNone(other.poll())
                        (base / "check").write_text("")
                        bench.await_file(base / "state.json", app)
                        self.assertFalse(json.loads((base / "state.json").read_text())["became_active"])
                    finally:
                        other.terminate()
                        other.wait(timeout=10)
                else:
                    self.probe("native::" + probe)
                self.assertFalse(pressed.exists())
            finally:
                if app.poll() is None:
                    app.terminate()
                app.wait(timeout=10)

    def test_overlay_and_cursor_excluded(self):
        self.fixture("overlay_and_cursor_excluded")

    def test_benchmark_targets(self):
        self.permission("ApplicationServices", "AXIsProcessTrusted", "Accessibility")
        self.fixture("benchmark_targets")

    def test_background_ax(self):
        reason = bench.unavailable()
        if reason:
            self.skipTest(reason)
        for probe in ("covered_ax_operations", "secure_field_is_never_an_edit_target"):
            with self.subTest(probe=probe):
                self.fixture(probe)

    @unittest.skipUnless(os.environ.get("HRNS_TEST_SAFARI_VM") == "1", "disposable VM only")
    def test_background_safari_form(self):
        # Use the guest's pre-granted Canary. Its --front mode is guest-only.
        guest = Path.cwd().resolve()
        self.assertRegex(str(guest), r"^/Users/admin/bench/hrns-trial-[0-9]+-[0-9]+-[0-9]+$")
        self.assertEqual(os.getuid(), 501)
        exe = guest / "Canary.app/Contents/MacOS/Canary"
        nonce = secrets.token_hex(16)
        self.env.update(HRNS_TEST_FIXTURE_APP="com.apple.Safari", HRNS_TEST_SAFARI_FORM=nonce)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            trial = root / ("hrns_bench_" + nonce)
            trial.mkdir()
            page = trial / "form.html"
            page.write_text(f"""<!doctype html><meta charset="utf-8"><form>
                <input aria-label="Empty-{nonce}" placeholder="Empty-{nonce}">
                <input aria-label="Existing-{nonce}" placeholder="Existing-{nonce}" value="旧😀">
                <textarea aria-label="Body-{nonce}" placeholder="Body-{nonce}"></textarea>
                </form>""", encoding="utf-8")
            subprocess.run(["/usr/bin/open", "-a", "Safari", page], check=True, timeout=10)
            time.sleep(2)
            canary = subprocess.Popen([exe, root, "--front", "--check-access"])
            try:
                (root / "arm").write_text(trial.name)
                bench.await_file(trial / "armed", canary)
                self.assertEqual((trial / "armed").read_bytes(), b"checked")
                try:
                    self.probe("native::background_safari_form")
                finally:
                    (trial / "finish").touch()
                    bench.await_file(trial / "canary.json", canary)
                    state = json.loads((trial / "canary.json").read_text())
                    self.assertEqual(state["stand_in_pid"], canary.pid)
                    self.assertTrue(bench.l3.front_held(state))
                    self.assertTrue(bench.l5.pasteboard_held(state))
                    self.assertEqual(state["synthetic_events"], 0)
            finally:
                bench.stop_process(canary)

    def test_background_voice_scenarios(self):
        reason = bench.unavailable()
        if reason:
            self.skipTest(reason)
        opts = SimpleNamespace(offline=True, drive=False, binary=BIN)
        with tempfile.TemporaryDirectory() as tmp:
            app = bench.build_ladder(Path(tmp))
            for scenario, phrases in bench.SCENARIOS.items():
                for (locale, voice), phrase in zip(bench.LOCALES, phrases):
                    with self.subTest(scenario=scenario, locale=locale), tempfile.TemporaryDirectory() as run:
                        row = dict(mode="background", bench_version=bench.BENCH_VERSION, seed=bench.trial_seed(42, list(bench.SCENARIOS).index(scenario)),
                                   scenario=scenario, locale=locale, phrase=phrase,
                                   clocks_ms=dict.fromkeys(bench.CLOCKS), status="fail")
                        bench.trial(Path(run), app, opts, row, voice)
                        if row["status"] == "skip":
                            self.skipTest(row["reason"])
                        self.assertEqual(row["status"], "pass", row)

    def test_command_and_unicode_tags(self):
        self.probe("drive::chord_including_flags_and_unicode_carries_nonce")

    def test_modal_invalidates(self):
        self.permission("ApplicationServices", "AXIsProcessTrusted", "Accessibility")
        self.fixture("modal_invalidates")

    def test_takeover_latency(self):
        self.permission("CoreGraphics", "CGPreflightListenEventAccess", "Input Monitoring")
        self.permission("CoreGraphics", "CGPreflightPostEventAccess", "Accessibility")
        self.probe("drive::takeover_latency")


if __name__ == "__main__":
    unittest.main()
