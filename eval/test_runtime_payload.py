import gzip
import json
from pathlib import Path
import tempfile
import unittest
from runtime_payload import inventory

class PayloadInventory(unittest.TestCase):
    def test_inode_aliases_and_internal_links_do_not_duplicate_contents(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);payload=root/'payload';payload.mkdir();a=payload/'a';a.write_bytes(b'abc')
            (payload/'b').hardlink_to(a);(payload/'link').symlink_to('a')
            out=root/'manifest.gz';report=inventory({'bundle':payload,'same-leaf':a},out)
            self.assertEqual(report['regular_unique_inode_bytes'],3);self.assertEqual(report['regular_entry_bytes'],9)
            self.assertTrue(report['selected_symlink_closure_complete'])
            with gzip.open(out,'rt') as f:rows=[json.loads(line) for line in f]
            self.assertEqual(len(rows),4)
            with self.assertRaises(FileExistsError):inventory({'bundle':payload},out)

    def test_external_link_is_reported_without_following_its_data(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);payload=root/'payload';payload.mkdir();outside=root/'unselected';outside.write_bytes(b'not in the inventory')
            (payload/'link').symlink_to(outside)
            report=inventory({'bundle':payload},root/'manifest.gz')
            self.assertEqual(report['regular_unique_inode_bytes'],0)
            self.assertFalse(report['selected_symlink_closure_complete']);self.assertEqual(len(report['external_symlinks']),1)
