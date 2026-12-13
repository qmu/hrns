"""Evaluation record bounds and filesystem rejection, without auth/provider imports."""
import os
from pathlib import Path
import tempfile
import unittest
from private_records import PrivateRecords, LIMIT


class PrivateRecordTests(unittest.TestCase):
    def test_atomic_records_roundtrip_and_oversize_keeps_previous_bytes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);records=PrivateRecords(root/'records')
            self.assertIsNone(records.load('absent.json'))
            records.save('worker.json',{'model':'fixture'})
            self.assertEqual(records.load('worker.json'),{'model':'fixture'})
            before=(records.directory/'worker.json').read_bytes()
            with self.assertRaises(ValueError):records.save('worker.json',{'text':'x'*LIMIT})
            self.assertEqual((records.directory/'worker.json').read_bytes(),before)
            for name in ['../escape.json','/tmp/escape.json','sub/file.json','..']:
                with self.subTest(name=name),self.assertRaises(ValueError):records.save(name,{})

    def test_rejects_link_fifo_permissions_duplicate_and_oversize(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);records=PrivateRecords(root/'records')
            outside=root/'outside.json';outside.write_text('{}');outside.chmod(0o600)
            (records.directory/'symlink.json').symlink_to(outside)
            os.link(outside,records.directory/'hardlink.json')
            os.mkfifo(records.directory/'fifo.json',0o600)
            for name in ['symlink.json','hardlink.json','fifo.json']:
                with self.subTest(name=name),self.assertRaises((ValueError,OSError)):records.load(name)
            for content,mode in [('{}',0o644),('{"x":1,"x":2}',0o600),('x'*(LIMIT+1),0o600)]:
                path=records.directory/'bad.json';path.write_text(content);path.chmod(mode)
                with self.assertRaises(ValueError):records.load('bad.json')
            self.assertEqual(outside.read_text(),'{}')
