"""Cross-language private-state compatibility; synthetic credentials only."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent / "legacy_control"))
from auth import Store, REQUIRED_SCOPES


@unittest.skipUnless(os.environ.get("HRNS_NATIVE_CONTROL_BINARY"), "explicit native controller binary required")
class NativeControlTests(unittest.TestCase):
    def command(self, directory, action="status"):
        return subprocess.run([os.environ["HRNS_NATIVE_CONTROL_BINARY"], action, "--auth-dir", str(directory)],
                              env={"PATH": os.defpath}, stdin=subprocess.DEVNULL,
                              capture_output=True, timeout=5)

    def account(self):
        return {"client_id": "synthetic-client", "subject": "synthetic-subject",
                "access_token": "synthetic-access-canary", "refresh_token": "synthetic-refresh-canary",
                "expires_at": time.time() + 3600, "scopes": sorted(REQUIRED_SCOPES)}

    def test_status_matches_synthetic_states_without_echoing_or_modifying_credentials(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            store = Store(directory)
            for account in (None, self.account(), self.account() | {"expires_at": 0},
                            {"client_id": "synthetic-client", "subject": "synthetic-subject", "reauthentication_required": True}):
                if account is not None:
                    store.save("account.json", account)
                original = (directory / "account.json").read_bytes() if account is not None else None
                native = self.command(directory)
                self.assertEqual(native.returncode, 0, native.stderr)
                signed_in=bool(account and not account.get('reauthentication_required'))
                expected=dict(signed_in=signed_in,reauthentication_required=bool(account and account.get('reauthentication_required')),
                    refresh_needed=bool(signed_in and account['expires_at']<=time.time()+120),
                    inference_scope=signed_in,usage_paused=False,cloudflare_configured=False)
                self.assertEqual(json.loads(native.stdout),expected)
                self.assertNotIn(b"canary", native.stdout + native.stderr)
                if original is not None:
                    self.assertEqual((directory / "account.json").read_bytes(), original)

    def test_native_write_changes_only_pause_and_python_can_read_it(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            store = Store(directory)
            account = self.account()
            store.save("account.json", account)
            store.save("inference-pause.json", {"paused": True})
            result = self.command(directory, "resume-usage")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(store.load("account.json"), account)
            self.assertEqual(store.load("inference-pause.json"), {"paused": False})
            self.assertEqual((directory / "inference-pause.json").stat().st_mode & 0o777, 0o600)
            self.assertNotIn(b"canary", result.stdout + result.stderr)

    def test_python_flock_blocks_native_status_and_writes(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            store = Store(directory)
            store.save("account.json", self.account())
            store.save("inference-pause.json", {"paused": True})
            with store.locked():
                for action in ("status", "resume-usage"):
                    result = self.command(directory, action)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertNotIn(b"canary", result.stdout + result.stderr)
            self.assertEqual(store.load("inference-pause.json"), {"paused": True})

    def test_shared_or_malformed_state_fails_with_content_free_error(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            store = Store(directory)
            store.save("account.json", self.account())
            (directory / "account.json").chmod(0o644)
            result = self.command(directory)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn(b"canary", result.stdout + result.stderr)
            (directory / "account.json").chmod(0o600)
            store.save("account.json", {"client_id": "malformed-secret-canary"})
            result = self.command(directory)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn(b"canary", result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
