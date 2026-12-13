#!/usr/bin/env python3
"""A TUI session keeps the plugins it started with after the lockfile changes."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_native_terminal import BIN, Terminal
from test_native_web import call


def text_under(path):
    return b''.join(item.read_bytes() for item in path.rglob('*') if item.is_file()).decode(errors='replace')


class TuiPluginPinTests(unittest.TestCase):
    def test_lock_change_does_not_reach_a_running_session(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-pin-', dir='/tmp') as tmp:
            base = Path(tmp).resolve()
            root = base/'workspace'
            root.mkdir()
            source = ('hrns.tool {name="pinned_tool", description="d", parameters=hrns.object({}), '
                      'run=function() return "PIN_RESULT" end}')
            commit = 'a'*40
            store = base/'.local/share/hrns/plugins'
            (store/'pinned'/commit).mkdir(parents=True)
            (store/'pinned'/commit/'plugin.lua').write_text(source)
            lock = store/'lock.json'
            lock.write_text(json.dumps({'version': 1, 'plugins': [{
                'name': 'pinned', 'repository': 'file:///unused', 'commit': commit, 'entry': 'plugin.lua',
                'sha256': hashlib.sha256(source.encode()).hexdigest()}]}))
            fixture = base/'fixture.json'
            turn = lambda final: [call('pinned_tool', {}), {'role': 'assistant', 'content': final}]
            fixture.write_text(json.dumps(turn('TURN_ONE_DONE')))
            terminal = Terminal(root, fixture, home=base)
            try:
                terminal.wait('| C:')
                terminal.send('first\r')
                terminal.wait('TURN_ONE_DONE')
                lock.write_text(json.dumps({'version': 1, 'plugins': []}))
                fixture.write_text(json.dumps(turn('TURN_TWO_DONE')))
                terminal.send('second\r')
                terminal.wait('TURN_TWO_DONE')
            finally:
                terminal.close()
            logged = text_under(base/'.hrns') if (base/'.hrns').exists() else ''
            logged += text_under(root)
            self.assertNotIn('unknown tool', logged.lower())
            self.assertGreaterEqual(logged.count('PIN_RESULT'), 2, logged[-1500:])
            # Control: a new process reads the emptied lockfile and lacks the tool.
            listed = subprocess.run([str(BIN), '--root', str(root), '--preset', 'standard', '--list-tools'],
                env={'HOME': str(base), 'PATH': '/usr/bin:/bin'}, capture_output=True, text=True)
            self.assertEqual(listed.returncode, 0, listed.stderr)
            self.assertNotIn('pinned_tool', listed.stdout)


if __name__ == '__main__':
    unittest.main()
