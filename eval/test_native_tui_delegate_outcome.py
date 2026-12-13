"""Actual PTY control for a returned but incomplete scoped child."""
import json
import os
from pathlib import Path
import tempfile
import unittest

from test_native_ssh import call
from test_native_terminal import Terminal


ROOT = Path(__file__).resolve().parents[1]
BIN = Path(os.environ.get('HRNS_TUI_BIN', ROOT / 'target/debug/hrns'))
IMAGE = os.environ.get('HRNS_DELEGATE_DOCKER_IMAGE')


class DelegateOutcomeTests(unittest.TestCase):
    def test_partial_child_is_visible_as_unfinished_in_chat_and_history(self):
        if not IMAGE:
            self.skipTest('set HRNS_DELEGATE_DOCKER_IMAGE to an installed pinned image')
        with tempfile.TemporaryDirectory(prefix='hrns-tui-child-outcome-', dir='/tmp') as tmp:
            base = Path(tmp)
            root = base / 'workspace'; root.mkdir()
            config = base / 'config.json'
            config.write_text(json.dumps({'docker': {'program': '/usr/local/bin/docker',
                'images': [IMAGE]}, 'max_subagents': 2, 'max_requests': 5}))
            fixture = base / 'fixture.json'
            fixture.write_text(json.dumps([
                call('delegate_docker', {'objective': 'Write draft, then report partial.',
                    'image': IMAGE, 'inputs': [],
                    'outputs': [{'from': 'out.txt', 'to': 'published.txt'}]}),
                call('write', {'path': 'out.txt', 'content': 'draft\n'}),
                call('finish', {'status': 'partial', 'reason_code': 'offline',
                    'summary': 'Unfinished.', 'handoff': 'Do not publish.',
                    'changed_paths': ['out.txt']}),
                {'role': 'assistant', 'content': 'PARENT_PARTIAL_OBSERVED'}]))
            terminal = Terminal(root, fixture, ('--config', str(config)), binary=BIN, home=base)
            try:
                terminal.wait('| C:')
                terminal.send('Run the child.\r')
                terminal.wait('! delegate_docker · 子が一部完了 · 出力未公開', seconds=12)
                terminal.wait('PARENT_PARTIAL_OBSERVED', seconds=12)
                terminal.wait('終了 0', seconds=12)
                self.assertFalse((root / 'published.txt').exists())
                mark = len(terminal.data)
                terminal.send('/tools\r')
                terminal.wait('子が一部完了', start=mark)
                mark = len(terminal.data)
                terminal.send('\r')
                terminal.wait('状態: 未完了', start=mark)
                mark = len(terminal.data)
                terminal.send('\x1b')
                terminal.wait('ツール履歴', start=mark)
                mark = len(terminal.data)
                terminal.send('\x1b')
                terminal.wait('| C:', start=mark)
                terminal.send('/quit\r')
                self.assertEqual(terminal.finish(), 0)
                self.assertTrue(json.loads(terminal.restored.read_text()))
            finally:
                terminal.close()


if __name__ == '__main__':
    unittest.main()
