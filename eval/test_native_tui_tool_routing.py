"""Opt-in routing through ordinary Full startup; offline protocol/event checks."""
import json
from pathlib import Path
import tempfile
import unittest

from test_native_terminal import Terminal


class NativeTuiToolRoutingTests(unittest.TestCase):
    def test_lookup_routed_read_and_direct_completion(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-route-', dir='/tmp') as tmp:
            base = Path(tmp)
            root = base / 'workspace'
            root.mkdir()
            (root / 'note.txt').write_text('ROUTED_SOURCE_CONTENT')
            plugin = root / 'route.lua'
            plugin.write_text("hrns.register_tool_router{targets={'read'}}")
            def call(identity, name, args):
                return {'role': 'assistant', 'tool_calls': [{'id': identity, 'type': 'function',
                    'function': {'name': name, 'arguments': json.dumps(args)}}]}
            fixture = base / 'fixture.json'
            fixture.write_text(json.dumps([
                call('lookup', 'tool_lookup', {'name': 'read'}),
                call('read-original', 'tool_call', {'name': 'read', 'arguments': {'path': 'note.txt'}}),
                call('finish', 'plan', {'finish': 'ROUTED_TUI_DONE', 'finish_status': 'completed'}),
            ]))
            terminal = Terminal(root, fixture, extra_args=('--plugin', str(plugin)))
            try:
                terminal.wait('| C:')
                terminal.send('Read note.txt, then finish.\r')
                terminal.wait('ROUTED_TUI_DONE', seconds=20)
                terminal.send('/quit\r')
                self.assertEqual(terminal.finish(), 0)
            finally:
                terminal.close()
            state = json.loads((root / '.hrns/main.json').read_text())
            self.assertEqual(state['last_outcome']['status'], 'completed')
            calls = [c for m in state['messages'] for c in m.get('tool_calls', [])]
            original = next(c for c in calls if c['id'] == 'read-original')
            self.assertEqual(original['function']['name'], 'tool_call')
            self.assertEqual(json.loads(original['function']['arguments']),
                             {'name': 'read', 'arguments': {'path': 'note.txt'}})
            events = [json.loads(line) for line in (root / '.hrns/main.jsonl').read_text().splitlines()]
            ends = [e for e in events if e.get('type') == 'tool_end']
            self.assertEqual([e['name'] for e in ends], ['tool_lookup', 'read', 'plan'])
            routed = ends[1]
            self.assertEqual(routed['call_id'], 'read-original')
            self.assertEqual(routed['invoked_as'], 'tool_call')
            self.assertFalse(routed.get('is_error'))
            self.assertIn('ROUTED_SOURCE_CONTENT', routed['result'])
            self.assertEqual((root / 'note.txt').read_text(), 'ROUTED_SOURCE_CONTENT')


if __name__ == '__main__':
    unittest.main()
