import fcntl
import hashlib
import os
from pathlib import Path
import tempfile
import unittest

from selfhost_candidate_snapshot import copy_candidate_source


class CandidateSnapshotTests(unittest.TestCase):
    def test_copies_source_as_data_and_excludes_private_git_and_build_state(self):
        with tempfile.TemporaryDirectory(prefix='hrns-candidate-copy-',dir='/tmp') as temporary:
            base=Path(temporary);source=base/'source';source.mkdir()
            (source/'src').mkdir();(source/'src/main.rs').write_bytes(b'fn main() {}\n')
            (source/'task.sh').write_text('#!/bin/sh\ntouch SHOULD_NOT_EXECUTE\n');(source/'task.sh').chmod(0o755)
            for name in ('.git','.hrns','target'):
                (source/name).mkdir();(source/name/'private').write_text('synthetic-excluded')
            destination=base/'grade'
            receipt=copy_candidate_source(source,destination,1024,16)
            self.assertEqual(set(receipt['files']),{'src/main.rs','task.sh'})
            self.assertEqual(receipt['files']['src/main.rs']['sha256'],hashlib.sha256(b'fn main() {}\n').hexdigest())
            self.assertEqual((destination/'task.sh').stat().st_mode&0o777,0o755)
            self.assertFalse((destination/'SHOULD_NOT_EXECUTE').exists())
            for name in ('.git','.hrns','target'):self.assertFalse((destination/name).exists())
            (source/'src/main.rs').write_text('changed')
            self.assertEqual((destination/'src/main.rs').read_bytes(),b'fn main() {}\n')
            with self.assertRaises(FileExistsError):copy_candidate_source(source,destination,1024,16)

    def test_rejects_links_busy_sources_and_bounds_without_retaining_the_lease(self):
        with tempfile.TemporaryDirectory(prefix='hrns-candidate-copy-deny-',dir='/tmp') as temporary:
            base=Path(temporary);source=base/'source';source.mkdir()
            private=base/'private';private.write_text('synthetic-parent-only')
            (source/'link').symlink_to(private)
            with self.assertRaises(ValueError):copy_candidate_source(source,base/'link-copy',1024,16)
            self.assertFalse((base/'link-copy/link').exists())
            (source/'link').unlink();os.link(private,source/'hardlink')
            with self.assertRaises(ValueError):copy_candidate_source(source,base/'hardlink-copy',1024,16)
            (source/'hardlink').unlink();(source/'data').write_text('input')
            with self.assertRaises(ValueError):copy_candidate_source(source,base/'over-bytes',1,16)
            descriptor=os.open(source,os.O_RDONLY|os.O_DIRECTORY)
            try:
                fcntl.flock(descriptor,fcntl.LOCK_EX|fcntl.LOCK_NB)
                with self.assertRaises(BlockingIOError):copy_candidate_source(source,base/'busy-copy',1024,16)
            finally:
                fcntl.flock(descriptor,fcntl.LOCK_UN);os.close(descriptor)
            for number in range(17):(source/str(number)).touch()
            with self.assertRaises(ValueError):copy_candidate_source(source,base/'over-entries',1024,16)


if __name__=='__main__':unittest.main()
