import fcntl
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import checkpoint
from checkpoint import capture, verify, Changed


class TaskCheckpoint(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.workspace = self.root/'workspace'; self.workspace.mkdir()
        self.private = self.root/'private'; self.private.mkdir()
        (self.workspace/'src').mkdir()
        (self.workspace/'src/main.rs').write_text('fn main() {}\n')
        (self.workspace/'operations/store').mkdir(parents=True)
        (self.workspace/'operations/store/data').write_bytes(b'previous business state\0')
        (self.workspace/'empty').mkdir()
        (self.private/'adapter-state.json').write_text(json.dumps(dict(invocations=1, active_attempt=None)))
        self.destination = self.root/'checkpoint-0'

    def test_preserves_source_operational_bytes_empty_directories_and_modes(self):
        (self.workspace/'src/main.rs').chmod(0o755)
        (self.workspace/'target').mkdir(); (self.workspace/'target/cache').write_text('disposable')
        manifest = capture(self.workspace, self.private, self.destination)
        self.assertEqual(verify(self.destination), manifest)
        self.assertEqual((self.destination/'workspace/operations/store/data').read_bytes(), b'previous business state\0')
        self.assertTrue((self.destination/'workspace/empty').is_dir())
        self.assertFalse((self.destination/'workspace/target').exists())
        self.assertEqual(manifest['files']['src/main.rs']['mode'], 0o755)
        self.assertEqual(manifest['adapter_state']['invocations'], 1)
        with self.assertRaises(FileExistsError):
            capture(self.workspace, self.private, self.destination)

    def test_native_profile_requires_quiescence_and_rechecks_before_publication(self):
        (self.private/'profile.json').write_text(json.dumps(dict(kind='native_queue_goal_transport_v1')))
        with self.assertRaisesRegex(Changed, 'native goal checkpoint requires'):
            capture(self.workspace, self.private, self.destination)
        self.assertFalse(self.destination.exists())
        receipts = iter([dict(revision=1), dict(revision=2)])
        with self.assertRaisesRegex(Changed, 'quiescence changed'):
            capture(self.workspace, self.private, self.destination, quiescence_guard=lambda: next(receipts))
        self.assertFalse(self.destination.exists())
        self.assertTrue(self.destination.with_name('checkpoint-0.pending').exists())
        other = self.root/'settled'
        receipt = dict(kind='test-quiescence')
        manifest = capture(self.workspace,self.private,other,quiescence_guard=lambda: receipt)
        self.assertEqual(verify(other)['native_quiescence'],receipt)

    def test_external_symlink_and_special_files_are_not_followed(self):
        external = self.root/'private-value'; external.write_text('SYNTHETIC_PRIVATE_DATA')
        (self.workspace/'leak').symlink_to(external)
        with self.assertRaisesRegex(ValueError, 'symlink'):
            capture(self.workspace, self.private, self.destination)
        self.assertFalse(self.destination.exists())

    def test_active_or_unresolved_adapter_is_not_a_quiescent_checkpoint(self):
        (self.private/'adapter-state.json').write_text(json.dumps(dict(active_attempt=0)))
        with self.assertRaisesRegex(Changed, 'unresolved'):
            capture(self.workspace, self.private, self.destination)
        (self.private/'adapter-state.json').write_text('{}')
        with (self.private/'adapter.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaises(BlockingIOError):
                capture(self.workspace, self.private, self.destination)

    def test_file_change_during_capture_is_detected_and_pending_preserved(self):
        original = checkpoint.read_file
        changed = False
        def read(*args):
            nonlocal changed
            data = original(*args)
            if not changed:
                (self.workspace/'new-file').write_text('concurrent write')
                changed = True
            return data
        with patch.object(checkpoint, 'read_file', side_effect=read):
            with self.assertRaises(Changed):
                capture(self.workspace, self.private, self.destination)
        self.assertFalse(self.destination.exists())
        self.assertTrue(self.destination.with_name('checkpoint-0.pending').is_dir())

    def test_limits_do_not_produce_successful_partial_checkpoints(self):
        for limits in [dict(max_files=1), dict(max_bytes=1), dict(max_file_bytes=1)]:
            destination = self.root/('bounded-'+next(iter(limits)))
            with self.subTest(limits=limits), self.assertRaises(ValueError):
                capture(self.workspace, self.private, destination, **limits)
            self.assertFalse(destination.exists())

    def test_mutation_or_extra_excluded_directory_in_saved_checkpoint_is_rejected(self):
        capture(self.workspace, self.private, self.destination)
        saved = self.destination/'workspace/src/main.rs'
        saved.write_text('fn main() { panic!() }\n')
        with self.assertRaises((Changed, ValueError)):
            verify(self.destination)
        saved.write_text('fn main() {}\n')
        (self.destination/'workspace/target').mkdir()
        with self.assertRaises(Changed):
            verify(self.destination)


if __name__ == '__main__':
    unittest.main()
