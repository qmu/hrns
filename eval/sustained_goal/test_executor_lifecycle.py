from contextlib import ExitStack
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from native_executor import RunningExecutor,native_executor


class Lifecycle(unittest.TestCase):
    def test_checkpoint_rejects_pending_commands_and_dead_service(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);(root/'.hrns').mkdir();record=root/'.hrns/native-executor.record'
            live=SimpleNamespace(poll=lambda:None);service=RunningExecutor(live,root/'exec.sock',root)
            service.require_quiescent()
            record.write_text(json.dumps(dict(status='pending')))
            with self.assertRaisesRegex(RuntimeError,'not ready'):service.require_quiescent()
            record.write_text(json.dumps(dict(status='removed')));service.require_quiescent()
            dead=RunningExecutor(SimpleNamespace(poll=lambda:1),root/'exec.sock',root)
            with self.assertRaisesRegex(RuntimeError,'not ready'):dead.require_quiescent()

    def test_mutable_image_tag_is_rejected_before_starting_any_service(self):
        with tempfile.TemporaryDirectory() as temporary,patch('native_executor.subprocess.Popen') as spawn:
            root=Path(temporary)
            with self.assertRaisesRegex(ValueError,'image digest'):
                with native_executor('/unused/hrns','/unused/docker','mutable:latest',root,root/'exec.sock',root/'service'):pass
            spawn.assert_not_called();self.assertFalse((root/'service').exists())

    def test_invalid_record_limits_and_candidate_paths_refuse_before_spawn(self):
        with tempfile.TemporaryDirectory() as temporary,patch('native_executor.subprocess.Popen') as spawn:
            root=Path(temporary)
            for limit in [True,0,129,1001,'8',1.5]:
                with self.subTest(limit=limit),self.assertRaisesRegex(ValueError,'record limit'):
                    with native_executor('/unused/hrns','/unused/docker','sha256:'+'a'*64,
                                         root,root/'exec.sock',root/'service',record_limit=limit):pass
            with self.assertRaisesRegex(ValueError,'outside'):
                with native_executor('/unused/hrns','/unused/docker','sha256:'+'a'*64,
                                     root,root/'exec.sock',root/'service',record_limit=8):pass
            spawn.assert_not_called();self.assertFalse((root/'service').exists())


if __name__=='__main__':unittest.main()
