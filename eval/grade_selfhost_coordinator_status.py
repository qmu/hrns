"""Independent CLI check for a token-free coordinator status command."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class CoordinatorStatusGrade(unittest.TestCase):
    def test_status_is_read_only_and_never_exposes_owner_token(self):
        binary = Path(os.environ['HRNS_SELFHOST_BIN']).resolve()
        with tempfile.TemporaryDirectory(prefix='hrns-coordinator-status-', dir='/tmp') as tmp:
            root = Path(tmp)
            state = root / '.hrns'
            state.mkdir(mode=0o700)
            record = state / 'lease-project_one.json'
            token = 'synthetic-secret-token-never-print'
            initial = {'workspace_id': 'project_one', 'generation': 4,
                       'node_id': 'node_a', 'deadline_ms': 123456789,
                       'token': token}
            record.write_text(json.dumps(initial))
            record.chmod(0o600)
            command = [str(binary), 'coordinator-status', str(root), 'project_one']
            result = subprocess.run(command, capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn(token, result.stdout + result.stderr)
            value = json.loads(result.stdout)
            self.assertEqual(value, {'workspace_id': 'project_one', 'generation': 4,
                                     'node_id': 'node_a', 'deadline_ms': 123456789})
            self.assertEqual(json.loads(record.read_text()), initial,
                             'status must not rewrite the lease')
            invalid = subprocess.run([str(binary), 'coordinator-status', str(root), '../bad'],
                                     capture_output=True, text=True, timeout=10)
            self.assertNotEqual(invalid.returncode, 0)
            self.assertNotIn(token, invalid.stdout + invalid.stderr)


if __name__ == '__main__':
    unittest.main()
