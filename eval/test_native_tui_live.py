"""Qualify the registered TUI session grader with real PTY turns and bad outputs."""
import json
from pathlib import Path
import tempfile
import unittest

from run_native_tui_live import session_checks
from test_native_terminal import Terminal


class NativeTuiLiveGraderTests(unittest.TestCase):
    def run_scripted(self, second_answer):
        plan = dict(first_prompt='first', second_prompt='second',
                    output_file='proof.txt', expected='MARKER')
        with tempfile.TemporaryDirectory(prefix='ht-grader-', dir='/tmp') as tmp:
            base = Path(tmp); root = base / 'workspace'; root.mkdir()
            fixture = base / 'fixture.json'
            def call(name, arguments):
                return {'role': 'assistant', 'tool_calls': [{'id': name, 'type': 'function',
                    'function': {'name': name, 'arguments': json.dumps(arguments)}}]}
            fixture.write_text(json.dumps([
                call('write', {'path': 'proof.txt', 'content': 'MARKER'}),
                {'role': 'assistant', 'content': 'created'}]))
            terminal = Terminal(root, fixture)
            try:
                terminal.wait('| C:'); terminal.send('first\r')
                terminal.wait('終了 0', seconds=15)
                fixture.write_text(json.dumps([
                    call('read', {'path': 'proof.txt'}),
                    {'role': 'assistant', 'content': second_answer}]))
                start = len(terminal.data); terminal.send('second\r')
                running = terminal.wait('実行中', start=start, seconds=15)
                terminal.wait('終了 0', start=running, seconds=15)
                terminal.send('/quit\r')
                self.assertEqual(terminal.finish(), 0)
                checks, tools = session_checks(root, plan)
                (root / 'proof.txt').unlink()
                missing, _ = session_checks(root, plan)
                return checks, missing, tools
            finally:
                terminal.close()

    def test_known_reference_passes_and_missing_file_fails(self):
        checks, missing, tools = self.run_scripted('MARKER')
        self.assertTrue(all(checks.values()), checks)
        self.assertEqual(tools, ['write', 'read'])
        self.assertFalse(missing['exact_file'])

    def test_wrong_second_answer_fails_independent_reply_check(self):
        checks, _, _ = self.run_scripted('WRONG')
        self.assertTrue(checks['exact_file'])
        self.assertTrue(checks['same_session_prompts'])
        self.assertFalse(checks['second_reply'])
