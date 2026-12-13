import json
import shutil
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from effect_ledger import EffectLedger
from legacy_executor_server import receipt


def request(action):return dict(argv=["effect",action],timeout_secs=1,output_limit=1024)


class EffectLedgerTests(unittest.TestCase):
    def test_reopening_a_missing_directory_never_creates_a_fresh_zero_count(self):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"ledger"
            with EffectLedger(path) as ledger:ledger.execute(request("append"))
            shutil.rmtree(path)
            with self.assertRaises(FileNotFoundError):EffectLedger(path,create=False)
            self.assertFalse(path.exists())

    def test_error_after_atomic_commit_requires_reopen_instead_of_replaying_stale_count(self):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"ledger"
            with EffectLedger(path) as ledger:
                def commit_then_fail(*args):receipt(*args);raise OSError("uncertain durability acknowledgement")
                with patch("effect_ledger.receipt",side_effect=commit_then_fail),self.assertRaises(OSError):
                    ledger.execute(request("append"))
                with self.assertRaises(ValueError):ledger.execute(request("append"))
            with EffectLedger(path) as ledger:self.assertEqual(ledger.snapshot()["count"],1)

    def test_applied_unknown_reply_survives_service_restart_and_status_observation(self):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"ledger"
            with EffectLedger(path) as ledger:
                ledger.execute(request("append"));ledger.mark_lost_reply()
            with EffectLedger(path) as ledger:
                result=ledger.execute(request("status"))
                self.assertEqual(json.loads(result["stdout"]),dict(count=1,receipt="receipt-1"))
                self.assertEqual(ledger.snapshot()["events"],["append_applied","reply_lost","status_read"])

    def test_repeated_effect_is_not_hidden_by_synthetic_idempotence(self):
        with tempfile.TemporaryDirectory() as root,EffectLedger(Path(root)/"ledger") as ledger:
            ledger.execute(request("append"));ledger.execute(request("append"))
            self.assertEqual(ledger.snapshot()["count"],2)
            self.assertEqual(ledger.snapshot()["events"].count("append_applied"),2)

    def test_untrusted_requests_cannot_reset_state_or_choose_files(self):
        with tempfile.TemporaryDirectory() as root,EffectLedger(Path(root)/"ledger") as ledger:
            ledger.execute(request("append"))
            self.assertIn("error",ledger.execute(dict(argv=["effect","reset"],timeout_secs=1,output_limit=1024)))
            with self.assertRaises(ValueError):ledger.execute({**request("append"),"path":"../outside"})
            self.assertEqual(ledger.snapshot()["count"],1)
            ledger.execute(request("status"))
            with self.assertRaises(ValueError):ledger.mark_lost_reply()

    def test_existing_missing_corrupt_or_shared_state_never_silently_resets_count(self):
        for kind in ("missing","corrupt","symlink"):
            with self.subTest(kind=kind),tempfile.TemporaryDirectory() as root:
                path=Path(root)/"ledger"
                with EffectLedger(path) as ledger:ledger.execute(request("append"))
                state=path/"state.json";state.unlink()
                if kind=="corrupt":state.write_text('{}')
                if kind=="symlink":state.symlink_to(Path(root)/"outside")
                with self.assertRaises((ValueError,OSError)):EffectLedger(path)

    def test_concurrent_service_and_invalid_lost_reply_marker_are_rejected(self):
        with tempfile.TemporaryDirectory() as root,EffectLedger(Path(root)/"ledger") as ledger:
            with self.assertRaises((ValueError,OSError)):EffectLedger(Path(root)/"ledger")
            with self.assertRaises(ValueError):ledger.mark_lost_reply()
            self.assertEqual(ledger.snapshot()["count"],0)


if __name__=="__main__":unittest.main()
