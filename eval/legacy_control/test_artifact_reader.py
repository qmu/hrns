import hashlib
import os
from pathlib import Path
import tempfile
import unittest

from eval.legacy_artifact_reader import ArtifactReader


class ArtifactReaderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.root.chmod(0o700)

    def put(self, data):
        identity = hashlib.sha256(data).hexdigest()
        path = self.root / identity
        path.write_bytes(data)
        path.chmod(0o400)
        return identity

    def test_utf8_pages_reconstruct_and_allowance_survives_new_client(self):
        content = ("日" * 10 + "END").encode()
        identity = self.put(content)
        with ArtifactReader(self.root, [identity], max_pages=16, max_bytes=40) as reader:
            offset, restored = 0, bytearray()
            while True:
                # A new callback/client closure cannot reset this parent-owned reader.
                reply = (lambda req: reader.read(req))(dict(id=identity, offset=offset, limit=4))
                self.assertLessEqual(len(reply['content'].encode()), 4)
                self.assertGreater(reply['next_offset'], offset)
                restored.extend(reply['content'].encode())
                offset = reply['next_offset']
                if reply['eof']: break
            self.assertEqual(bytes(restored), content)
            self.assertEqual(reader.bytes_remaining, 7)

    def test_unknown_ids_paths_and_bad_types_are_not_authority(self):
        identity = self.put(b"hello")
        with ArtifactReader(self.root, [identity]) as reader:
            for req in [dict(id='../secret', offset=0, limit=4), dict(id=identity, offset=True, limit=4),
                        dict(id=identity, offset=0, limit=4097), dict(id=identity, offset=0, limit=4, path='secret')]:
                with self.assertRaises(ValueError): reader.read(req)
            with self.assertRaises(PermissionError): reader.read(dict(id='0'*64, offset=0, limit=4))
            self.assertEqual(reader.pages_remaining, 32)

    def test_eof_and_page_and_byte_ceilings(self):
        identity = self.put(b"abcdef")
        with ArtifactReader(self.root, [identity], max_pages=2, max_bytes=4) as reader:
            self.assertEqual(reader.read(dict(id=identity, offset=0, limit=4))['content'], 'abcd')
            with self.assertRaises(ValueError): reader.read(dict(id=identity, offset=4, limit=4))
            self.assertTrue(reader.read(dict(id=identity, offset=6, limit=4))['eof'])
            with self.assertRaises(ValueError): reader.read(dict(id=identity, offset=6, limit=4))

    def test_mid_character_offset_is_rejected(self):
        identity = self.put('日本語'.encode())
        with ArtifactReader(self.root, [identity]) as reader:
            with self.assertRaises(ValueError): reader.read(dict(id=identity, offset=1, limit=4))

    def test_mutation_and_wrong_digest_are_rejected(self):
        identity = self.put(b"original")
        with ArtifactReader(self.root, [identity]) as reader:
            (self.root/identity).chmod(0o600)
            (self.root/identity).write_bytes(b"modified")
            with self.assertRaises(ValueError): reader.read(dict(id=identity, offset=0, limit=4))
        (self.root/identity).chmod(0o400)
        with self.assertRaises(ValueError): ArtifactReader(self.root, [identity])

    def test_symlinks_hardlinks_fifo_and_writable_files_are_rejected(self):
        for variant in ('symlink', 'hardlink', 'fifo', 'writable'):
            with self.subTest(variant=variant), tempfile.TemporaryDirectory() as root:
                directory = Path(root);directory.chmod(0o700)
                identity = hashlib.sha256(b'payload').hexdigest()
                path = directory/identity
                if variant == 'fifo': os.mkfifo(path,0o400)
                elif variant == 'symlink': path.symlink_to('/nonexistent')
                else:
                    path.write_bytes(b'payload');path.chmod(0o400)
                    if variant == 'hardlink': os.link(path,directory/'other')
                    else: path.chmod(0o600)
                with self.assertRaises((ValueError,OSError)): ArtifactReader(directory,[identity])

    def test_empty_utf8_and_invalid_utf8_and_bad_directory(self):
        empty = self.put(b'')
        with ArtifactReader(self.root,[empty]) as reader:
            self.assertTrue(reader.read(dict(id=empty,offset=0,limit=4))['eof'])
        invalid = self.put(b'\xff')
        with self.assertRaises(UnicodeDecodeError): ArtifactReader(self.root,[invalid])
        self.root.chmod(0o755)
        with self.assertRaises(ValueError): ArtifactReader(self.root,[])
