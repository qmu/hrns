"""Independent actual-PTY check for an unsent Full composer draft."""
import json
import os
from pathlib import Path
import tempfile
import time
import unittest

from test_native_terminal import Terminal


class IdleCtrlCDraftGrade(unittest.TestCase):
    def test_ctrl_c_keeps_unsent_draft_and_enter_submits_it(self):
        binary = Path(os.environ['HRNS_SELFHOST_BIN']).resolve()
        with tempfile.TemporaryDirectory(prefix='hrns-idle-ctrl-c-draft-', dir='/tmp') as tmp:
            base = Path(tmp)
            root = base / 'workspace'
            root.mkdir()
            fixture = base / 'fixture.json'
            fixture.write_text(json.dumps([{'role': 'assistant', 'content': 'DRAFT_RECEIVED'}]))
            terminal = Terminal(root, fixture, binary=binary, home=base)
            try:
                terminal.wait('hrns Full')
                terminal.send('exact unsent draft')
                terminal.wait('exact unsent draft')
                terminal.send('\x03')
                time.sleep(0.5)
                self.assertFalse(terminal.restored.exists(), 'Ctrl+C already closed the TUI')
                self.assertIsNone(terminal.process.poll(), 'Ctrl+C discarded the unsent draft and exited')
                terminal.send('\r')
                terminal.wait('DRAFT_RECEIVED', seconds=15)
                terminal.wait('終了 0', seconds=15)
                events = [json.loads(line) for line in (root / '.hrns/main.jsonl').read_text().splitlines()]
                users = [event['text'] for event in events if event.get('type') == 'user']
                self.assertEqual(users, ['exact unsent draft'])
                terminal.send('/quit\r')
                self.assertEqual(terminal.finish(), 0)
                self.assertTrue(json.loads(terminal.restored.read_text()))
            finally:
                try:
                    terminal.close()
                except PermissionError:
                    # The shared PTY helper may race teardown when the current
                    # binary has already closed the terminal under test.
                    os.close(terminal.master)
                    os.close(terminal.slave)
                    if terminal.process.poll() is None:
                        terminal.process.terminate()
                    terminal.process.wait(timeout=3)

    def test_ctrl_c_with_empty_composer_still_exits(self):
        binary = Path(os.environ['HRNS_SELFHOST_BIN']).resolve()
        with tempfile.TemporaryDirectory(prefix='hrns-idle-ctrl-c-empty-', dir='/tmp') as tmp:
            base = Path(tmp)
            root = base / 'workspace'
            root.mkdir()
            fixture = base / 'fixture.json'
            fixture.write_text(json.dumps([{'role': 'assistant', 'content': 'unused'}]))
            terminal = Terminal(root, fixture, binary=binary, home=base)
            try:
                terminal.wait('hrns Full')
                terminal.send('\x03')
                self.assertEqual(terminal.finish(), 0)
                self.assertTrue(json.loads(terminal.restored.read_text()))
            finally:
                terminal.close()


if __name__ == '__main__':
    unittest.main()
