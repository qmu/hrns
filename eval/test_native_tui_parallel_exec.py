"""Full TUI: independent commands of one response run at once and still display and record in order."""
import json
from pathlib import Path
import tempfile
import time
import unittest

from test_native_terminal import Terminal


class NativeTuiParallelExecTests(unittest.TestCase):
    def test_four_independent_commands_run_at_once(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-parallel-', dir='/tmp') as tmp:
            base = Path(tmp)
            root = base / 'workspace'
            root.mkdir()
            calls = [{'id': f'check-{i}', 'type': 'function', 'function': {'name': 'exec',
                      'arguments': json.dumps({'command': f'sleep 2; echo PARALLEL_VALUE_{i}'})}} for i in range(4)]
            fixture = base / 'fixture.json'
            fixture.write_text(json.dumps([
                {'role': 'assistant', 'tool_calls': calls},
                {'role': 'assistant', 'content': 'PARALLEL_TUI_DONE'},
            ]))
            terminal = Terminal(root, fixture, access='full', extra_args=('--allow-exec',), path='/usr/bin:/bin')
            try:
                terminal.wait('| C:')
                started = time.monotonic()
                terminal.send('Run the four checks.\r')
                terminal.wait('PARALLEL_TUI_DONE', seconds=30)
                elapsed = time.monotonic() - started
                terminal.send('/quit\r')
                self.assertEqual(terminal.finish(), 0)
            finally:
                terminal.close()
            self.assertGreater(elapsed, 1.8, 'the commands did not run')
            self.assertLess(elapsed, 6.5, f'four 2-second commands took {elapsed:.1f}s')
            events = [json.loads(line) for line in (root / '.hrns/main.jsonl').read_text().splitlines()]
            ends = [e for e in events if e.get('type') == 'tool_end']
            self.assertEqual([e['call_id'] for e in ends], [f'check-{i}' for i in range(4)])
            for i, end in enumerate(ends):
                self.assertFalse(end.get('is_error'))
                self.assertIn(f'PARALLEL_VALUE_{i}', end['result'])
                self.assertNotIn('No such file', end['result'])


if __name__ == '__main__':
    unittest.main()
