"""Independent actual-PTY check for Full queue policy waits in /status."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest

from test_native_terminal import Terminal


class PolicyWaitStatusGrade(unittest.TestCase):
    def test_status_exposes_policy_wait_without_claiming_execution(self):
        with tempfile.TemporaryDirectory(prefix='hrns-policy-status-grade-', dir='/tmp') as tmp:
            base = Path(tmp)
            root = base / 'workspace'
            root.mkdir()
            queue = base / 'queue'
            binary = Path(os.environ['HRNS_SELFHOST_BIN']).resolve()
            first = Terminal(root, None, ('--queue', str(queue), '--no-queue-autostart'),
                             binary=binary)
            try:
                first.wait('hrns Full')
                first.send('/queue --id policy-wait Keep this saved work queued.\r')
                first.wait('ジョブ policy-wait を投入しました')
                first.send('/quit\r')
                self.assertEqual(first.finish(), 0)
            finally:
                first.close()

            record = queue / '.hrns' / 'queue.record'
            state = json.loads(record.read_text())
            self.assertEqual(state['jobs'][0]['status'], 'queued')
            self.assertIn('parent_policy', state['jobs'][0])
            fixture = base / 'fixture.json'
            fixture.write_text(json.dumps([{'role': 'assistant', 'content': 'MUST_NOT_RUN'}]))
            daemon = subprocess.Popen([str(binary), '--daemon', str(queue), '--root', str(root),
                                       '--no-exec', '--fixture', str(fixture)],
                                      stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                      env={'PATH': '', 'HOME': tmp, 'TMPDIR': tmp})
            try:
                deadline = time.monotonic() + 8
                while time.monotonic() < deadline:
                    if daemon.poll() is not None:
                        self.fail('mismatched parent exited: ' + daemon.stderr.read().decode())
                    if json.loads(record.read_text()).get('recovery', {}).get('status') == 'ready':
                        break
                    time.sleep(.05)
                else:
                    self.fail('mismatched parent did not become ready')
                observed = json.loads(subprocess.check_output(
                    [str(binary), 'queue', str(queue), 'status'], text=True))
                self.assertTrue(observed['owner_active'])
                self.assertNotEqual(observed['jobs'][0]['parent_policy'],
                                    observed['recovery']['policy_identity'])
                saved = record.read_bytes()
                second = Terminal(root, None, ('--queue', str(queue), '--no-queue-autostart'),
                                  binary=binary)
                try:
                    second.wait('hrns Full')
                    mark = len(second.data)
                    second.send('/status\r')
                    second.wait('親設定待ち 1', start=mark)
                    self.assertEqual(record.read_bytes(), saved)
                    second.send('/quit\r')
                    self.assertEqual(second.finish(), 0)
                    self.assertTrue(json.loads(second.restored.read_text()))
                finally:
                    second.close()
            finally:
                daemon.terminate()
                daemon.communicate(timeout=8)


if __name__ == '__main__':
    unittest.main()
