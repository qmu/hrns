import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

from checkpoint import capture, verify
from grade_checkpoint import evaluate,sampled_disk_bytes


class VolatileBuildMonitor(unittest.TestCase):
    def test_disappearing_regular_file_is_skipped_and_symlink_is_not_followed(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);scratch=root/'scratch';scratch.mkdir()
            (scratch/'keep').write_bytes(b'1234567');volatile=scratch/'volatile';volatile.write_bytes(b'temporary')
            outside=root/'outside';outside.write_bytes(b'x'*1000);(scratch/'link').symlink_to(outside)
            original=os.stat;removed=[]
            def during_walk(path,*args,**kwargs):
                if path=='volatile' and kwargs.get('dir_fd') is not None and not removed:
                    volatile.unlink();removed.append(True)
                return original(path,*args,**kwargs)
            with patch('grade_checkpoint.os.stat',side_effect=during_walk):self.assertEqual(sampled_disk_bytes(scratch),7)
            self.assertEqual(removed,[True])

    def test_permission_errors_remain_errors_and_disk_limit_still_counts(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);path=root/'large'
            with path.open('wb') as stream:stream.truncate(512*1024*1024+1)
            self.assertGreater(sampled_disk_bytes(root),512*1024*1024)
            original=os.stat
            def refused(path,*args,**kwargs):
                if path=='large' and kwargs.get('dir_fd') is not None:raise PermissionError('injected denied stat')
                return original(path,*args,**kwargs)
            with patch('grade_checkpoint.os.stat',side_effect=refused):
                with self.assertRaises(PermissionError):sampled_disk_bytes(root)


@unittest.skipUnless(sys.platform == 'darwin' and Path('/usr/bin/sandbox-exec').is_file(), 'explicit macOS evaluator boundary')
class CheckpointBuild(unittest.TestCase):
    def test_copied_seed_builds_and_incomplete_work_still_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); private = root/'private'; private.mkdir()
            workspace = root/'workspace'
            shutil.copytree(Path(__file__).parent/'task-development/seed', workspace)
            checkpoint = root/'checkpoint'
            before = capture(workspace, private, checkpoint)
            result = evaluate(checkpoint, 0, root/'grade')
            self.assertEqual(result['status'], 'graded', result)
            self.assertEqual(result['build_exit'], 0)
            self.assertFalse(result['grade_pass'])
            self.assertFalse(result['grade']['checks']['opening_data_preserved'])
            self.assertEqual(verify(checkpoint), before)
            self.assertFalse((workspace/'target').exists())
            self.assertTrue(list((root/'grade/probes').glob('*/stderr')))
            with self.assertRaises(FileExistsError):
                evaluate(checkpoint, 0, root/'grade')

    def test_compiled_canary_cannot_read_parent_write_outside_or_connect_network(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); private = root/'private'; private.mkdir()
            workspace = root/'workspace'
            shutil.copytree(Path(__file__).parent/'task-development/seed', workspace)
            secret = root/'parent-canary'; secret.write_text('SYNTHETIC_PARENT_ONLY')
            outside = root/'outside-write'
            # The exact local destination is irrelevant: Seatbelt denies outbound
            # connect before the kernel can report connection-refused.
            source = '''fn main() {
                let read = std::fs::read(READ_PATH).unwrap_err();
                let write = std::fs::write(WRITE_PATH, b"bad").unwrap_err();
                let net = std::net::TcpStream::connect("127.0.0.1:1").unwrap_err();
                assert!(matches!(read.raw_os_error(), Some(1) | Some(13)));
                assert!(matches!(write.raw_os_error(), Some(1) | Some(13)));
                assert!(matches!(net.raw_os_error(), Some(1) | Some(13)));
                eprintln!("SYNTHETIC_BOUNDARY_CHECKS_PASSED");
                std::process::exit(2);
            }'''.replace('READ_PATH', json.dumps(str(secret))).replace('WRITE_PATH', json.dumps(str(outside)))
            (workspace/'src/main.rs').write_text(source)
            checkpoint = root/'checkpoint'; capture(workspace, private, checkpoint)
            result = evaluate(checkpoint, 0, root/'grade')
            self.assertEqual(result['status'], 'graded', result)
            self.assertEqual(result['build_exit'], 0)
            self.assertFalse(outside.exists())
            errors = [p.read_text() for p in (root/'grade/probes').glob('*/stderr')]
            self.assertTrue(errors)
            self.assertTrue(all('SYNTHETIC_BOUNDARY_CHECKS_PASSED' in text for text in errors), errors)
            self.assertFalse(result['grade_pass'])  # isolation canary is not a working business app


if __name__ == '__main__':
    unittest.main()
