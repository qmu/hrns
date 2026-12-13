"""Frozen actual-PTY check for a Full TUI session plan view."""
import json
import os
from pathlib import Path
import tempfile
import unittest

from test_native_terminal import Terminal


class PlanViewGrade(unittest.TestCase):
    def test_saved_plan_is_visible_after_turn_and_reopen(self):
        binary = Path(os.environ['HRNS_SELFHOST_BIN'])
        with tempfile.TemporaryDirectory(prefix='hrns-grade-plan-view-', dir='/tmp') as tmp:
            base = Path(tmp)
            root = base / 'workspace'
            root.mkdir()
            fixture = base / 'fixture.json'
            def plan(arguments, call_id):
                return {'role': 'assistant', 'tool_calls': [{'id': call_id,
                    'type': 'function', 'function': {'name': 'plan',
                    'arguments': json.dumps(arguments)}}]}
            fixture.write_text(json.dumps([
                plan({'items': [
                    {'id': 'inspect', 'description': 'Inspect source', 'status': 'done',
                     'evidence': 'Read the relevant function'},
                    {'id': 'verify', 'description': 'Verify behavior', 'status': 'pending'}]}, 'set'),
                plan({'finish': 'Verification remains pending.',
                      'finish_status': 'partial'}, 'finish')]))
            first = Terminal(root, fixture, binary=binary, home=base)
            try:
                first.wait('hrns Full')
                first.send('Inspect and verify.\r')
                first.wait('[partial] Verification remains pending.', seconds=15)
                mark = len(first.data)
                first.send('/plan\r')
                first.wait('作業計画', start=mark, seconds=5)
                first.wait('Inspect source', start=mark, seconds=5)
                first.wait('Verify behavior', start=mark, seconds=5)
                mark = len(first.data)
                first.send('\x1b')
                first.wait('MESSAGE', start=mark, seconds=5)
                first.send('/quit\r')
                self.assertEqual(first.finish(), 0)
                self.assertTrue(json.loads(first.restored.read_text()))
            finally:
                first.close()
            second = Terminal(root, fixture, binary=binary, home=base)
            try:
                second.wait('hrns Full')
                mark = len(second.data)
                second.send('/plan\r')
                second.wait('作業計画', start=mark, seconds=5)
                second.wait('Inspect source', start=mark, seconds=5)
                second.wait('Verify behavior', start=mark, seconds=5)
                mark = len(second.data)
                second.send('\x1b')
                second.wait('MESSAGE', start=mark, seconds=5)
                second.send('/quit\r')
                self.assertEqual(second.finish(), 0)
                self.assertTrue(json.loads(second.restored.read_text()))
            finally:
                second.close()


if __name__ == '__main__':
    unittest.main()
