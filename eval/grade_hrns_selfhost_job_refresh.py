"""Independent actual-PTY check for refreshing an open Full TUI job result."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_native_terminal import Terminal

ROOT = Path(__file__).resolve().parents[1]


def candidate_binary():
    override = os.environ.get('HRNS_SELFHOST_BIN')
    if override:
        return Path(override).resolve()
    subprocess.run(['cargo', 'build', '--features', 'full', '--manifest-path', str(ROOT / 'Cargo.toml')],
                   check=True, timeout=240, cwd=ROOT)
    return ROOT / 'target/debug/hrns'


class JobRefreshGrade(unittest.TestCase):
    def test_open_archived_result_refreshes_locally(self):
        with tempfile.TemporaryDirectory(prefix='hrns-job-refresh-grade-', dir='/tmp') as tmp:
            base = Path(tmp)
            root = base / 'workspace'
            root.mkdir()
            queue = base / 'queue'
            terminal = Terminal(root, None, ('--queue', str(queue), '--no-queue-autostart'),
                                binary=candidate_binary())
            try:
                terminal.wait('hrns Full')
                archive = queue / '.hrns' / ('archive-' + hashlib.sha256(b'work').hexdigest() + '.record')
                archive.write_text(json.dumps({'id': 'work', 'status': 'queued', 'response': 'OLD_RECEIPT_92'}))
                archive.chmod(0o600)
                marker = len(terminal.data)
                terminal.send('/job work\r')
                terminal.wait('OLD_RECEIPT_92', start=marker, seconds=6)
                archive.write_text(json.dumps({'id': 'work', 'status': 'returned', 'response': 'NEW_RECEIPT_37'}))
                marker = len(terminal.data)
                terminal.send('r')
                terminal.wait('NEW_RECEIPT_37', start=marker, seconds=6)
                marker = len(terminal.data)
                terminal.send('\x1b')
                terminal.wait('MESSAGE', start=marker, seconds=6)
                terminal.send('/quit\r')
                self.assertEqual(terminal.finish(), 0)
                self.assertTrue(json.loads(terminal.restored.read_text()))
                self.assertFalse((root / '.hrns' / 'main.jsonl').exists(),
                                 'local job refresh must not start a model conversation')
            finally:
                terminal.close()


if __name__ == '__main__':
    unittest.main()
