"""Independent CLI check: corrupted lease records must fail closed."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


class CoordinatorRecordIntegrityGrade(unittest.TestCase):
    def test_status_rejects_inconsistent_or_malformed_records(self):
        binary = Path(os.environ['HRNS_SELFHOST_BIN']).resolve()
        with tempfile.TemporaryDirectory(prefix='hrns-lease-integrity-', dir='/tmp') as tmp:
            root = Path(tmp)
            private = root / '.hrns'
            private.mkdir(mode=0o700)
            record = private / 'lease-project.json'
            valid = {'workspace_id': 'project', 'generation': 2, 'node_id': 'node_a',
                     'deadline_ms': 10000, 'token': 'a' * 64}

            def status(value):
                record.write_text(json.dumps(value))
                record.chmod(0o600)
                before = record.read_bytes()
                result = subprocess.run([str(binary), 'coordinator-status', str(root), 'project'],
                                        capture_output=True, text=True, timeout=10)
                self.assertEqual(record.read_bytes(), before, 'status rewrote the record')
                self.assertNotIn('a' * 64, result.stdout + result.stderr)
                return result

            good = status(valid)
            self.assertEqual(good.returncode, 0, good.stderr)
            self.assertEqual(json.loads(good.stdout),
                             {key: valid[key] for key in ('workspace_id', 'generation',
                                                           'node_id', 'deadline_ms')})
            bad = [
                {**valid, 'generation': 0},
                {**valid, 'node_id': None},
                {**valid, 'node_id': '../bad'},
                {**valid, 'deadline_ms': 0},
                {**valid, 'token': None},
                {**valid, 'token': 'short'},
                {**valid, 'token': 'A' * 64},
                {**valid, 'unexpected': 1},
                {'workspace_id': 'project', 'generation': 0, 'node_id': 'node_a',
                 'deadline_ms': 0, 'token': None},
            ]
            for value in bad:
                with self.subTest(record=value):
                    result = status(value)
                    self.assertNotEqual(result.returncode, 0, result.stdout)
                    self.assertEqual(result.stdout, '')


if __name__ == '__main__':
    unittest.main()
