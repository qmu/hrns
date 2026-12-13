"""Actual Full PTY control for recent archived job discovery."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from test_native_terminal import Terminal, BIN
from test_native_web import Server


class RecentArchivesTerminalTests(unittest.TestCase):
    def test_archived_job_is_visible_and_opens_without_model_turn(self):
        with tempfile.TemporaryDirectory(prefix='hrns-recent-archives-', dir='/tmp') as temp:
            base = Path(temp)
            root = base / 'workspace'
            root.mkdir()
            queue = base / 'queue'
            state_dir = queue / '.hrns'
            state_dir.mkdir(parents=True, mode=0o700)
            result = {'id': 'completed-42', 'status': 'returned',
                      'response': 'ARCHIVED_DETAIL_42', 'prompt': 'private prompt'}
            receipt = state_dir / ('archive-' + hashlib.sha256(b'completed-42').hexdigest() + '.record')
            receipt.write_text(json.dumps(result))
            receipt.chmod(0o600)
            record = state_dir / 'queue.record'
            record.write_text(json.dumps({'version': 1, 'root': str(root.resolve()), 'jobs': [],
                'archived_jobs': 1, 'recent_archives': [{'id': 'completed-42', 'status': 'returned'}]}))
            record.chmod(0o600)
            terminal = Terminal(root, None, ('--queue', str(queue), '--no-queue-autostart'), binary=BIN)
            try:
                terminal.wait('| C:')
                marker = len(terminal.data)
                terminal.send('/jobs\r')
                terminal.wait('completed-42', start=marker, seconds=6)
                terminal.wait('保存済み', start=marker, seconds=6)
                marker = len(terminal.data)
                terminal.send('\r')
                terminal.wait('ARCHIVED_DETAIL_42', start=marker, seconds=6)
                marker = len(terminal.data)
                terminal.send('\x1b')
                terminal.wait('常時稼働ジョブ', start=marker, seconds=6)
                marker = len(terminal.data)
                terminal.send('\x1b')
                terminal.wait('| C:', start=marker, seconds=6)
                terminal.send('\x1b[200~/quit\x1b[201~\r')
                self.assertEqual(terminal.finish(), 0)
                self.assertTrue(json.loads(terminal.restored.read_text()))
                self.assertFalse((root / '.hrns/main.jsonl').exists())
            finally:
                terminal.close()

    def test_web_status_exposes_recent_archive_without_prompt(self):
        with tempfile.TemporaryDirectory(prefix='hrns-recent-web-', dir='/tmp') as temp:
            base = Path(temp)
            queue = base / 'queue'
            server = Server(base, [], extra=['--web-queue', str(queue)], binary=BIN)
            try:
                record = queue / '.hrns/queue.record'
                state = json.loads(record.read_text())
                state['archived_jobs'] = 1
                state['recent_archives'] = [{'id': 'saved-1', 'status': 'failed'}]
                record.write_text(json.dumps(state))
                status = server.api('/api/queue')
                self.assertEqual(status['recent_archives'], [{'id': 'saved-1', 'status': 'failed'}])
                self.assertNotIn('prompt', json.dumps(status))
            finally:
                server.close()


if __name__ == '__main__':
    unittest.main()
