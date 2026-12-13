"""Independent PTY gate for durable unfinished status on ordinary Full TUI reopen."""
import json
import os
from pathlib import Path
import tempfile
import unittest

from test_native_terminal import Terminal


def plan(arguments, call_id):
    return {'role': 'assistant', 'tool_calls': [{'id': call_id, 'type': 'function',
        'function': {'name': 'plan', 'arguments': json.dumps(arguments)}}]}


class ResumeStatusGrade(unittest.TestCase):
    def test_reopen_shows_saved_partial_and_continue_action(self):
        binary = Path(os.environ['HRNS_SELFHOST_BIN']).resolve()
        with tempfile.TemporaryDirectory(prefix='hrns-resume-status-', dir='/tmp') as tmp:
            base = Path(tmp)
            root = base / 'workspace'
            root.mkdir()
            fixture = base / 'fixture.json'
            fixture.write_text(json.dumps([
                plan({'items': [{'id': 'edit', 'description': 'Edit source',
                                  'status': 'in_progress'}]}, 'start'),
                plan({'finish': 'Source edit remains unfinished.',
                      'finish_status': 'partial'}, 'partial')]))
            first = Terminal(root, fixture, binary=binary, home=base)
            try:
                first.wait('hrns Full')
                first.send('Try the task.\r')
                first.wait('[partial] Source edit remains unfinished.', seconds=15)
                first.send('/quit\r')
                self.assertEqual(first.finish(), 0)
            finally:
                first.close()
            second = Terminal(root, fixture, binary=binary, home=base)
            try:
                second.wait('hrns Full')
                second.wait('一部完了', seconds=5)
                second.wait('/continue', seconds=5)
                self.assertIsNone(second.process.poll())
                second.send('/quit\r')
                self.assertEqual(second.finish(), 0)
                self.assertTrue(json.loads(second.restored.read_text()))
            finally:
                second.close()

    def test_new_session_does_not_inherit_another_sessions_partial(self):
        binary = Path(os.environ['HRNS_SELFHOST_BIN']).resolve()
        with tempfile.TemporaryDirectory(prefix='hrns-resume-new-session-', dir='/tmp') as tmp:
            base = Path(tmp)
            root = base / 'workspace'
            root.mkdir()
            fixture = base / 'fixture.json'
            fixture.write_text(json.dumps([{'role': 'assistant', 'content': 'unused'}]))
            terminal = Terminal(root, fixture, ('--session', 'fresh'),
                                binary=binary, home=base)
            try:
                terminal.wait('hrns Full')
                self.assertNotIn('一部完了'.encode(), terminal.data)
                terminal.send('/quit\r')
                self.assertEqual(terminal.finish(), 0)
            finally:
                terminal.close()


if __name__ == '__main__':
    unittest.main()
