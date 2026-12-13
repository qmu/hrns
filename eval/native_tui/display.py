"""Offline terminal tests for display."""
import json
import os
from pathlib import Path
import re
import select
import subprocess
import tempfile
import time
import unittest
from .driver import argv_command, BIN, Terminal


class DisplayTests(unittest.TestCase):
    def test_reopened_session_restores_unfinished_status_and_switches_cleanly(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-resume-status-', dir='/tmp') as tmp:
            base = Path(tmp)
            root = base / 'workspace'
            root.mkdir()
            fixture = base / 'fixture.json'
            def plan(arguments, call_id):
                return {'role': 'assistant', 'tool_calls': [{'id': call_id, 'type': 'function',
                    'function': {'name': 'plan', 'arguments': json.dumps(arguments)}}]}
            fixture.write_text(json.dumps([
                plan({'items': [{'id': 'edit', 'description': 'Edit source',
                                 'status': 'in_progress'}]}, 'start'),
                plan({'finish': 'Source edit remains unfinished.',
                      'finish_status': 'partial'}, 'partial'),
                plan({'finish': 'Source edit remains unfinished.',
                      'finish_status': 'partial'}, 'partial-again')]))
            first = Terminal(root, fixture, home=base, extensions='+workflow')
            try:
                first.wait('| C:')
                first.send('Try the task.\r')
                first.wait('[partial] Source edit remains unfinished.', seconds=12)
                first.send('/quit\r')
                self.assertEqual(first.finish(), 0)
            finally:
                first.close()
            second = Terminal(root, fixture, home=base, extensions='+workflow')
            try:
                second.wait('| C:')
                second.wait('一部完了 · コメントを送信', seconds=5)
                mark = len(second.data)
                second.send('/status\r')
                second.wait_wrapped('作業 一部完了 · コメントを送信')
                mark = len(second.data)
                second.send('/session fresh\r')
                second.wait('セッション: fresh', start=mark)
                second.wait('待機', start=mark)
                mark = len(second.data)
                second.send('/session main\r')
                second.wait('一部完了 · コメントを送信', start=mark)
                second.send('/quit\r')
                self.assertEqual(second.finish(), 0)
                self.assertTrue(json.loads(second.restored.read_text()))
            finally:
                second.close()

    def test_failed_worker_outcome_is_saved_and_visible_after_reopen(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-worker-exit-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            fixture = Path(tmp) / 'fixture.json'
            fixture.write_text(json.dumps([{'error': {'kind': 'transient',
                'message': 'Fixture stream stopped', 'retryable': False}}]))
            first = Terminal(root, fixture)
            try:
                first.wait('| C:')
                first.send('Start a task.\r')
                first.wait('作業プロセスが終了', seconds=12)
                first.send('/quit\r')
                self.assertEqual(first.finish(), 0)
                self.assertTrue(json.loads(first.restored.read_text()))
            finally:
                first.close()
            events = [json.loads(line) for line in (root / '.hrns/main.jsonl').read_text().splitlines()]
            exits = [event for event in events if event.get('type') == 'tui_worker_exit']
            self.assertEqual(len(exits), 1)
            self.assertEqual(exits[0]['exit_code'], 1)
            self.assertIs(exits[0]['final_event'], False)
            self.assertIs(exits[0]['interrupted'], False)
            self.assertIsNone(exits[0]['reason_code'])
            recovered_fixture = Path(tmp) / 'recovered.json'
            recovered_fixture.write_text(json.dumps([{'role': 'assistant',
                'content': 'Recovered after failure.'}]))
            reopened = Terminal(root, recovered_fixture)
            try:
                reopened.wait('作業プロセスが終了', seconds=8)
                reopened.send('Continue the existing task.\r')
                reopened.wait('Recovered after failure.', seconds=8)
                reopened.wait('終了 0', seconds=8)
                reopened.send('/quit\r')
                self.assertEqual(reopened.finish(), 0)
                self.assertTrue(json.loads(reopened.restored.read_text()))
            finally:
                reopened.close()
            events = [json.loads(line) for line in (root / '.hrns/main.jsonl').read_text().splitlines()]
            self.assertEqual(sum(event.get('type') == 'tui_worker_exit' for event in events), 1)
            self.assertTrue(any(event.get('type') == 'done' and
                event.get('text') == 'Recovered after failure.' for event in events))

    def test_status_during_worker_is_local_and_does_not_interrupt(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-status-active-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            fixture = Path(tmp) / 'fixture.json'
            fixture.write_text(json.dumps([{'role': 'assistant', 'tool_calls': [{
                'id': 'slow', 'type': 'function', 'function': {'name': 'exec',
                    'arguments': json.dumps(argv_command(['/bin/sleep', '2']))}}]},
                {'role': 'assistant', 'content': 'STATUS_ACTIVE_DONE'}]))
            terminal = Terminal(root, fixture)
            try:
                terminal.wait('| C:')
                terminal.send('Run a slow command.\r')
                terminal.wait('▶ exec', seconds=8)
                terminal.send('/status\r')
                terminal.wait('実行状況', seconds=8)
                terminal.wait('STATUS_ACTIVE_DONE', seconds=8)
                terminal.wait('終了 0', seconds=8)
                events = [json.loads(line) for line in (root / '.hrns/main.jsonl').read_text().splitlines()]
                self.assertEqual([e['text'] for e in events if e.get('type') == 'user'],
                    ['Run a slow command.'])
                self.assertEqual(sum(e.get('type') == 'run_start' for e in events), 1)
                self.assertTrue(any(e.get('type') == 'done' and e.get('text') == 'STATUS_ACTIVE_DONE'
                    for e in events))
                terminal.send('/quit\r')
                self.assertEqual(terminal.finish(), 0)
                self.assertTrue(json.loads(terminal.restored.read_text()))
            finally:
                terminal.close()

    def test_status_distinguishes_direct_and_delegated_exec(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-exec-capability-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            terminal = Terminal(root, None)
            try:
                terminal.wait('| C:')
                terminal.send('/status\r')
                terminal.wait('子ワーカー exec')
                terminal.wait_wrapped('直接 exec 有効 · 子ワーカー exec 不可（隔離 executor 未設定）')
                mark = len(terminal.data)
                terminal.send('/exec off\r')
                terminal.wait('コマンド実行を無効にしました。', start=mark)
                mark = len(terminal.data)
                terminal.send('/status\r')
                terminal.wait('子ワーカー exec', start=mark)
                terminal.wait_wrapped('直接 exec 無効 · 子ワーカー exec 無効')
                terminal.send('/quit\r')
                self.assertEqual(terminal.finish(), 0)
                self.assertTrue(json.loads(terminal.restored.read_text()))
            finally:
                terminal.close()

    def test_scrolled_conversation_stays_at_reading_position_during_tool_output(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-scroll-live-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            state = root / '.hrns'; state.mkdir(mode=0o700)
            log = state / 'main.jsonl'
            log.write_text(''.join(json.dumps({'type': 'user',
                'text': f'prior message {index:02d}'}) + '\n' for index in range(40)))
            log.chmod(0o600)
            fixture = Path(tmp) / 'fixture.json'
            fixture.write_text(json.dumps([{'role': 'assistant', 'tool_calls': [{
                'id': 'delayed', 'type': 'function', 'function': {'name': 'exec',
                    'arguments': json.dumps(argv_command(['/bin/sh', '-c',
                        'printf READY; /bin/sleep 4; printf NEW_OUTPUT; printf ready > output-started']))}}]},
                {'role': 'assistant', 'content': 'Done.'}]))
            t = Terminal(root, fixture)
            try:
                t.wait('prior message 39')
                t.send('Run the delayed command.\r')
                mark = t.wait('stdout · READY')
                self.assertFalse((root / 'output-started').exists())
                t.send('\x1b[<64;10;10M')
                t.wait('下に ', mark)
                position = re.compile('下に (\\d+) 行')
                t.settle()
                before = int(position.findall(t.screen())[-1])
                top = t.screen().splitlines()[4:8]
                deadline = time.monotonic() + 10
                after = before
                while after <= before and time.monotonic() < deadline:
                    if select.select([t.master], [], [], 0.1)[0]:
                        t.data += os.read(t.master, 65536)
                    positions = position.findall(t.screen())
                    if positions: after = int(positions[-1])
                self.assertTrue((root / 'output-started').exists())
                self.assertGreater(after, before)
                t.settle()
                self.assertEqual(t.screen().splitlines()[4:8], top)
                t.wait('終了 0', seconds=10)
                t.send('/quit\r'); self.assertEqual(t.finish(), 0)
                self.assertTrue(json.loads(t.restored.read_text()))
            finally: t.close()

    def test_invalid_command_bytes_cannot_expand_preview_past_display_limit(self):
        with tempfile.TemporaryDirectory(prefix='hrns-invalid-stream-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            fixture = Path(tmp) / 'fixture.json'
            fixture.write_text(json.dumps([{'role': 'assistant', 'tool_calls': [{
                'id': 'invalid-output', 'type': 'function', 'function': {'name': 'exec',
                    'arguments': json.dumps(argv_command(['/bin/sh', '-c',
                        "i=0; while [ $i -lt 6000 ]; do printf '\\377'; i=$((i+1)); done"]))}}]},
                {'role': 'assistant', 'content': 'Done.'}]))
            result = subprocess.run([str(BIN), '--preset', 'full', '--root', str(root),
                '--fixture', str(fixture), '-p', '--json', 'Run the command.'],
                env={'PATH': '', 'HOME': tmp}, capture_output=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stderr)
            events = [row['event'] for line in result.stdout.splitlines()
                      if (row := json.loads(line)).get('event') is not None]
            previews = [event['text'] for event in events if event.get('type') == 'tool_output']
            self.assertLessEqual(sum(len(text.encode()) for text in previews), 16 * 1024)
            self.assertEqual(sum(event.get('type') == 'tool_output_limit' for event in events), 1)

    def test_local_command_output_is_visible_before_command_finishes(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-stream-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            fixture = Path(tmp) / 'fixture.json'
            fixture.write_text(json.dumps([{'role': 'assistant', 'tool_calls': [{
                'id': 'streaming-command', 'type': 'function', 'function': {'name': 'exec',
                    'arguments': json.dumps(argv_command(['/bin/sh', '-c',
                        'printf STREAM_FIRST; /bin/sleep 4; printf STREAM_LAST; printf done > completed']))}}]},
                {'role': 'assistant', 'content': 'Command finished.'}]))
            t = Terminal(root, fixture)
            try:
                t.wait('| C:'); t.send('Run and report the command.\r')
                t.wait('stdout · STREAM_FIRST')
                self.assertFalse((root / 'completed').exists())
                t.wait('Command finished.', seconds=10)
                self.assertEqual((root / 'completed').read_text(), 'done')
                events = [json.loads(line) for line in (root / '.hrns/main.jsonl').read_text().splitlines()]
                self.assertFalse(any(event.get('type') == 'tool_output' for event in events))
                self.assertTrue(any(event.get('type') == 'tool_end' and 'STREAM_FIRSTSTREAM_LAST' in event.get('result', '') for event in events))
                t.send('/quit\r'); self.assertEqual(t.finish(), 0)
            finally: t.close()

    def test_core_shell_command_is_visible_while_running_and_after_failure(self):
        with tempfile.TemporaryDirectory(dir='/tmp') as tmp:
            root = Path(tmp) / 'work'
            root.mkdir()
            fixture = Path(tmp) / 'fixture.json'
            command = '/bin/sleep 2; exit 101'
            fixture.write_text(json.dumps([
                {'role': 'assistant', 'tool_calls': [{'id': 'shell', 'type': 'function',
                    'function': {'name': 'exec', 'arguments': json.dumps({'command': command})}}]},
                {'role': 'assistant', 'content': 'The command failed.'},
            ]))
            t = Terminal(root, fixture, extra_args=['--profile', 'core'])
            try:
                t.wait('| C:')
                t.send('Run the command.\r')
                t.wait('▶ exec · ' + command)
                t.wait_wrapped('exec · ' + command + ' · 1秒')
                self.assertIn('exec · ' + command + ' · 1秒', t.screen().splitlines()[-5])
                t.wait('✗ exec · ' + command + ' · 失敗 · exit 101')
                t.wait('終了 0')
                t.send('/quit\r')
                self.assertEqual(t.finish(), 0)
            finally:
                t.close()

    def test_conversation_renders_markdown_code_and_tool_activity(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-styled-log-',dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            state=root/'.hrns';state.mkdir(mode=0o700)
            log=state/'main.jsonl'
            events=[{'type':'user','text':'Check the code.'},
                {'type':'assistant','message':{'content':'## Findings\n```rust\nlet answer = 42;\n```\nDone.'}},
                {'type':'tool_start','name':'read','display':'src/main.rs'},
                {'type':'tool_end','name':'read','arguments':json.dumps({'path':'src/main.rs'}),'result':'ok','is_error':False}]
            log.write_text(''.join(json.dumps(event)+'\n' for event in events));log.chmod(0o600)
            t=Terminal(root,None)
            try:
                t.wait('let answer = 42;')
                t.wait('┌─ rust')
                t.wait('└─')
                t.wait('Done.')
                t.wait('src/main.rs')
                backgrounds = set(re.findall(rb'\x1b\[48;[0-9;]+m', t.data))
                self.assertEqual(backgrounds, {b'\x1b[48;2;25;42;57m'})
                t.send('/quit\r');self.assertEqual(t.finish(),0)
                self.assertTrue(json.loads(t.restored.read_text()))
            finally:t.close()
