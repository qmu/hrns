import tempfile
import threading
import time
from pathlib import Path
import unittest
from unittest.mock import Mock

from auth import Store
from native_handoff_checkpoint import NativeHandoffCheckpoint


class CheckpointTests(unittest.TestCase):
    def wait(self,predicate):
        deadline=time.monotonic()+2
        while not predicate():
            self.assertLess(time.monotonic(),deadline);time.sleep(.01)

    def test_no_change_continues_then_changed_files_stop_and_create_bounded_memory(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)/'workspace';root.mkdir();(root/'source').write_text('PRIVATE_SOURCE_BEFORE')
            store=Store(Path(directory)/'control');cancel=threading.Event()
            checkpoint=NativeHandoffCheckpoint(root,store,cancel,timeout=5);checkpoint.start()
            try:
                store.save('native-recovery-1.json',dict(ticket=1,status='waiting'))
                self.wait(lambda:store.load('native-recovery-release-1.json') is not None)
                self.assertEqual(store.load('native-recovery-release-1.json')['action'],'continue')
                self.assertFalse(cancel.is_set())
                (root/'source').write_text('PRIVATE_SOURCE_AFTER')
                store.save('native-recovery-2.json',dict(ticket=2,status='waiting'))
                self.wait(cancel.is_set)
                with self.assertRaises(RuntimeError):checkpoint.memory()
                with self.assertRaises(RuntimeError):checkpoint.confirm_stopped([Mock(poll=lambda:None),Mock(poll=lambda:0)])
                checkpoint.confirm_stopped([Mock(poll=lambda:0),Mock(poll=lambda:0)])
                memory=checkpoint.memory()
                self.assertIn('source',memory[0]);self.assertNotIn('PRIVATE_SOURCE',memory[0])
                self.assertLessEqual(len(memory[0].encode()),8192)
                self.assertEqual(store.load('native-recovery-release-2.json')['action'],'discard')
                (root/'source').write_text('late change')
                with self.assertRaises(RuntimeError):checkpoint.confirm_stopped([Mock(poll=lambda:0),Mock(poll=lambda:0)])
                with self.assertRaises(RuntimeError):checkpoint.memory()
            finally:checkpoint.close()

    def test_snapshot_link_failure_stops_before_continuing_request(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)/'workspace';root.mkdir();store=Store(Path(directory)/'control')
            canary=Path(directory)/'canary';canary.write_text('not readable through link')
            cancel=threading.Event();checkpoint=NativeHandoffCheckpoint(root,store,cancel,timeout=5)
            (root/'link').symlink_to(canary);checkpoint.start()
            try:
                store.save('native-recovery-1.json',dict(ticket=1,status='waiting'))
                self.wait(cancel.is_set)
                self.wait(lambda:store.load('native-recovery-release-1.json') is not None)
                self.assertIsNotNone(checkpoint.error)
                self.assertEqual(store.load('native-recovery-release-1.json')['action'],'discard')
                with self.assertRaises(RuntimeError):checkpoint.confirm_stopped([Mock(poll=lambda:0),Mock(poll=lambda:0)])
            finally:checkpoint.close()


if __name__=='__main__':unittest.main()
