import os
from pathlib import Path
import tempfile
import unittest
from contextlib import contextmanager
from unittest.mock import patch
from vm_workspace import snapshot, SnapshotError


class SnapshotTests(unittest.TestCase):
    def test_inventory_overflow_stops_streaming_before_materializing_all_names(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name)
            for index in range(512):(root/str(index)).mkdir()
            scanned=[];scandir=os.scandir
            @contextmanager
            def counted(directory):
                with scandir(directory) as entries:
                    def record():
                        for entry in entries:
                            scanned.append(entry.name);yield entry
                    yield record()
            with patch('vm_workspace.os.scandir',side_effect=counted), \
                 patch('vm_workspace.os.listdir',side_effect=AssertionError('unbounded directory allocation')):
                with self.assertRaises(SnapshotError):snapshot(root,binary_digests=True)
            self.assertEqual(len(scanned),257)

    def test_nested_text_and_session_exclusion(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            (root / 'src').mkdir()
            (root / 'src/a.js').write_text('日本語')
            (root / '.hrns').mkdir()
            (root / '.hrns/private').write_bytes(b'\xff')
            self.assertEqual(snapshot(root), {'src/a.js': '日本語'})
            (root / 'src/.hrns').mkdir()
            (root / 'src/.hrns/data').write_text('included')
            self.assertIn('src/.hrns/data', snapshot(root))

    def test_links_special_files_and_binary_are_rejected(self):
        for kind in ('symlink', 'hardlink', 'fifo', 'binary', 'large'):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as name:
                root = Path(name)
                path = root / 'bad'
                if kind == 'symlink':
                    path.symlink_to('/etc/passwd')
                elif kind == 'hardlink':
                    (root / 'original').write_text('x')
                    os.link(root / 'original', path)
                elif kind == 'fifo':
                    os.mkfifo(path)
                elif kind == 'binary':
                    path.write_bytes(b'\xff')
                else:
                    path.write_bytes(b'x' * (1024 * 1024 + 1))
                with self.assertRaises(SnapshotError):
                    snapshot(root)

    def test_root_symlink_and_inventory_limits(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            (root / 'real').mkdir()
            (root / 'alias').symlink_to(root / 'real')
            with self.assertRaises(OSError):
                snapshot(root / 'alias')
            for index in range(129):
                (root / 'real' / str(index)).touch()
            with self.assertRaises(SnapshotError):
                snapshot(root / 'real')
