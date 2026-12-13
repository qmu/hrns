"""Offline terminal tests for input."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from .driver import argv_command, BIN, ROOT, Terminal


class InputTests(unittest.TestCase):
    def test_ask_policy_prompts_for_destructive_and_outside_commands(self):
        from test_native_web import call
        with tempfile.TemporaryDirectory(prefix='hrns-policy-danger-',dir='/tmp') as tmp:
            base=Path(tmp);root=base/'workspace';root.mkdir();outside=base/'outside.txt'
            subprocess.run(['git','init','-q',str(root)],check=True)
            commands=[
                ['git','reset','--hard'],['git','clean','-fd'],['git','branch','-D','main'],
                ['/bin/sh','-c',f'printf bad > {outside}'],
                ['/bin/sh','-c','printf bad > .git/config'],
            ]
            fixture=base/'fixture.json'
            fixture.write_text(json.dumps([*(call('exec',argv_command(argv)) for argv in commands),
                call('plan',{'finish':'Dangerous calls checked.'})]))
            t=Terminal(root,fixture,('--policy','ask_when_needed'),access='full',
                path=os.environ.get('PATH','/usr/bin:/bin'), extensions='+workflow')
            try:
                t.wait('| C:');t.send('Check dangerous operations.\r')
                start=0
                for _ in commands:
                    start=t.wait('承認の確認',start=start,seconds=15)
                    time.sleep(0.6);t.send('3')
                t.wait('Dangerous calls checked.',seconds=15)
                self.assertFalse(outside.exists())
                witness=[json.loads(line) for line in (root/'.hrns/witness.jsonl').read_text().splitlines()]
                self.assertEqual([row['choice'] for row in witness if row.get('type')=='tui_ask_answer'],
                                 ['deny']*len(commands))
                t.send('/quit\r');self.assertEqual(t.finish(),0)
            finally:t.close()

    def test_slash_compact_keeps_handoff_for_next_turn(self):
        with tempfile.TemporaryDirectory(dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'
            root.mkdir()
            fixture = Path(tmp) / 'fixture.json'

            def reply(content):
                fixture.write_text(json.dumps([{'role': 'assistant', 'content': content}]))

            reply('Initial answer.')
            terminal = Terminal(root, fixture)
            try:
                terminal.wait('| C:')
                terminal.send('Keep the invoice tax rule.\r')
                terminal.wait('Initial answer.')
                reply('引き継ぎ事項：税率10%。')
                terminal.send('/compact\r')
                terminal.wait('会話を圧縮しました')
                reply('Follow-up complete.')
                terminal.send('Apply the saved rule.\r')
                terminal.wait('Follow-up complete.')
                terminal.send('/quit\r')
                self.assertEqual(terminal.finish(), 0)
            finally:
                terminal.close()
            messages = json.loads((root / '.hrns/main.json').read_text())['messages']
            self.assertIn('引き継ぎ事項：税率10%。', messages[1]['content'])
            self.assertEqual(messages[-1]['content'], 'Follow-up complete.')

    def test_output_limit_continues_once_after_discarded_partial_response(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-output-limit-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            fixture = Path(tmp) / 'fixture.json'
            fixture.write_text(json.dumps([{'error': {'kind': 'output_limit',
                'message': 'provider output token limit reached; partial output discarded',
                'retryable': False}}, {'role':'assistant','content':'Recovered answer.'}]))
            terminal = Terminal(root, fixture)
            try:
                terminal.wait('| C:')
                terminal.send('Start a task.\r')
                terminal.wait('Recovered answer.', seconds=12)
                terminal.wait('終了 0', seconds=12)
                terminal.send('/quit\r'); self.assertEqual(terminal.finish(), 0)
                self.assertTrue(json.loads(terminal.restored.read_text()))
            finally:
                terminal.close()
            events = [json.loads(line) for line in (root / '.hrns/main.jsonl').read_text().splitlines()]
            self.assertEqual(sum(event.get('type')=='output_limit_continue' for event in events),1)
            self.assertTrue(any(event.get('type') == 'done' for event in events))

    def test_startup_splash_slash_menu_and_catalog_selection(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
            home = Path(tmp).resolve()
            root = home / "work"
            root.mkdir()
            (root / ".git").mkdir()
            (root / ".git/HEAD").write_text("ref: refs/heads/example\n")
            cache = home / ".codex"
            cache.mkdir()
            (cache / "models_cache.json").write_text(json.dumps({"models": [
                {"slug": "catalog-choice", "visibility": "list"},
                {"slug": "hidden-choice", "visibility": "hide"}]}))
            terminal = Terminal(root, None, home=home)
            try:
                version = subprocess.check_output([str(BIN), "--version"], text=True).strip()
                terminal.wait_wrapped(version)
                terminal.wait_wrapped("low | ~/work (example) | C:-- W:--")
                screen = terminal.screen()
                self.assertEqual(screen.splitlines()[-5], version)
                for unwanted in ("◆ hrns", "⏸ |", "何を進めますか", "Enter で送信", "履歴を読み込めません"):
                    self.assertNotIn(unwanted, screen)
                terminal.send("/")
                terminal.wait_wrapped("❯ /help")
                self.assertNotIn("◆ hrns", terminal.screen())
                terminal.send("mo\r")
                terminal.wait_wrapped("catalog-choice")
                self.assertNotIn("hidden-choice", terminal.screen())
                terminal.send("\x1b[B\r")
                terminal.wait_wrapped("推論エフォート · catalog-choice")
                terminal.send("\x1b")
                terminal.wait_wrapped("設定済みモデル")
                self.assertFalse((home / ".config/hrns/config.json").exists())
                terminal.send("\r")
                terminal.wait_wrapped("推論エフォート · catalog-choice")
                terminal.send("\x1b[B\x1b[B\r")
                terminal.wait_wrapped("catalog-choice high |")
                prefs = json.loads((home / ".config/hrns/config.json").read_text())
                self.assertEqual((prefs["model"],prefs["effort"]), ("catalog-choice","high"))
            finally:
                terminal.close()

    def test_slash_tab_completion_runs_only_after_enter(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-slash-tab-',dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            terminal=Terminal(root,None)
            try:
                terminal.wait('| C:')
                terminal.send('/stat\t')
                terminal.wait('/status',seconds=5)
                self.assertFalse((root/'.hrns/main.jsonl').exists())
                terminal.send('\r')
                terminal.wait('実行状況',seconds=5)
                terminal.send('/jo\t')
                terminal.wait('候補: /jobs  /job',seconds=5)
                self.assertFalse((root/'.hrns/main.jsonl').exists())
                terminal.send('\x15/quit\r')
                self.assertEqual(terminal.finish(),0)
                self.assertTrue(json.loads(terminal.restored.read_text()))
            finally:terminal.close()

    def test_multiline_arrow_edit_and_mouse_history_scroll(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-multiline-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            fixture = Path(tmp) / 'fixture.json'
            fixture.write_text(json.dumps([{'role': 'assistant', 'content': '\n'.join(
                f'line {index:02d}' for index in range(40))}]))
            t = Terminal(root, fixture)
            try:
                t.wait('| C:')
                t.send('\x1b[200~abc\nx\nabc\x1b[201~')
                t.send('\x1b[A' + 'Z' + '\r')
                t.wait('終了 0')
                events = [json.loads(line) for line in (root / '.hrns/main.jsonl').read_text().splitlines()]
                self.assertTrue(any(event.get('type') == 'user' and event.get('text') == 'abc\nxZ\nabc'
                                    for event in events))
                mark = len(t.data)
                t.send('\x1b[<64;10;10M')
                t.wait('下に 3 行', mark)
                t.send('/quit\r'); self.assertEqual(t.finish(), 0)
                self.assertTrue(json.loads(t.restored.read_text()))
            finally: t.close()

    def test_prompt_recall_survives_restart_and_restores_draft(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-recall-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            fixture = Path(tmp) / 'fixture.json'
            fixture.write_text(json.dumps([{'role': 'assistant', 'content': 'first turn complete'}]))
            first = Terminal(root, fixture)
            try:
                first.wait('| C:'); first.send('以前の指示\r')
                first.wait('first turn complete'); first.wait('終了 0')
                first.send('/quit\r'); self.assertEqual(first.finish(), 0)
            finally: first.close()
            second = Terminal(root, fixture)
            try:
                second.wait('| C:'); second.send('編集中')
                second.wait('> 編集中')
                second.send('\x1b[A'); second.wait('> 以前の指示')
                second.send('\x1b[B'); second.wait('> 編集中')
                second.send('\x7f\x7f\x7f/quit\r')
                self.assertEqual(second.finish(), 0)
            finally: second.close()

    def test_interrupt_then_continue_uses_same_session_without_replaying_command(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-continue-',dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            fixture=Path(tmp)/'fixture.json'
            fixture.write_text(json.dumps([{'role':'assistant','tool_calls':[{
                'id':'interrupted','type':'function','function':{'name':'exec','arguments':json.dumps(argv_command(['/bin/sh','-c','printf once >> starts; /bin/sleep 10']))}}]}]))
            t=Terminal(root,fixture)
            try:
                t.wait('| C:');t.send('Run once and keep this session.\r')
                mark=t.wait('▶ exec')
                deadline=time.monotonic()+5
                while not (root/'starts').exists() and time.monotonic()<deadline:time.sleep(.02)
                self.assertEqual((root/'starts').read_text(),'once')
                t.send('\x1b');mark=t.wait('終了',mark,seconds=8)
                fixture.write_text(json.dumps([{'role':'assistant','content':'continued same task without repeating the command'}]))
                t.send('Continue the existing task.\r')
                t.wait('continued same task without repeating the command',mark)
                t.wait('終了 0',mark)
                self.assertEqual((root/'starts').read_text(),'once')
                rows=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
                events=[row.get('event',row) for row in rows]
                self.assertTrue(any(e.get('text')=='Run once and keep this session.' for e in events))
                t.send('/quit\r');self.assertEqual(t.finish(),0)
                self.assertTrue(json.loads(t.restored.read_text()))
            finally:t.close()

            fixture.write_text(json.dumps([{'role':'assistant','content':'continued after reopening'}]))
            reopened=Terminal(root,fixture,("--continue",))
            try:
                reopened.wait('待機')
                reopened.send('Continue after reopening.\r')
                reopened.wait('continued after reopening')
                reopened.wait('終了 0')
                self.assertEqual((root/'starts').read_text(),'once')
                rows=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
                events=[row.get('event',row) for row in rows]
                self.assertTrue(any(e.get('type')=='user' and e.get('text')=='Continue after reopening.'
                    for e in events),events)
                reopened.send('/quit\r');self.assertEqual(reopened.finish(),0)
            finally:reopened.close()

    def test_unicode_cursor_editing_and_multiline_paste_reach_the_saved_prompt_exactly(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-editor-',dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            fixture=Path(tmp)/'fixture.json'
            fixture.write_text(json.dumps([{'role':'assistant','content':'edited prompt received'}]))
            t=Terminal(root,fixture)
            try:
                t.wait('| C:')
                t.send('\x1b[200~ab日本cd\x1b[201~')
                t.send('\x1b[D'*3+'語'+'\x1b[3~'+'\x7f')
                t.send('\x1b[H先頭-\x1b[F\x1b\r')
                t.send('\x1b[200~末尾\x1b[201~'+'\x1b[D補\x1b[C\x7f\r')
                t.wait('edited prompt received');t.wait('終了 0')
                t.send('/quit\r');self.assertEqual(t.finish(),0)
                self.assertTrue(json.loads(t.restored.read_text()))
                rows=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
                events=[row.get('event',row) for row in rows]
                self.assertTrue(any(e.get('text')=='先頭-ab日cd\n末補' for e in events),events)
            finally:t.close()

    def test_word_shortcuts_edit_multilingual_prompt_in_actual_terminal(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-words-',dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            fixture=Path(tmp)/'fixture.json'
            fixture.write_text(json.dumps([{'role':'assistant','content':'word edit received'}]))
            t=Terminal(root,fixture)
            try:
                t.wait('| C:')
                t.send('\x1b[200~fix 日本語 now\x1b[201~')
                t.send('\x1b[1;5D\x17\x1b[1;5C!\r')
                t.wait('word edit received');t.wait('終了 0')
                t.send('/quit\r');self.assertEqual(t.finish(),0)
                self.assertTrue(json.loads(t.restored.read_text()))
                events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
                events=[row.get('event',row) for row in events]
                self.assertTrue(any(e.get('type')=='user' and e.get('text')=='fix now!'
                    for e in events),events)
            finally:t.close()

    def test_startup_prompt_and_continue_execute_without_an_extra_enter(self):
        with tempfile.TemporaryDirectory(prefix="hrns-tui-resume-") as tmp:
            root = Path(tmp) / "workspace"
            root.mkdir()
            t = Terminal(root, ROOT / "examples/offline.json", ("起動時の指示",))
            try:
                t.wait("終了 0")
                self.assertEqual((root / "hello.txt").read_text(), "Hello from hrns.\n")
                t.send("/quit\r")
                self.assertEqual(t.finish(), 0)
                self.assertTrue(json.loads(t.restored.read_text()))
            finally:
                t.close()
            (root / "hello.txt").unlink()
            # Startup continuation opens history; a normal comment starts the next turn.
            t = Terminal(root, ROOT / "examples/offline.json", ("--continue",))
            try:
                t.wait("起動時の指示")
                t.wait("待機")
                time.sleep(1)
                self.assertFalse((root / "hello.txt").exists())
                t.send("Continue the existing task.\r")
                t.wait("終了 0")
                self.assertEqual((root / "hello.txt").read_text(), "Hello from hrns.\n")
                t.send("/quit\r")
                self.assertEqual(t.finish(), 0)
                self.assertTrue(json.loads(t.restored.read_text()))
            finally:
                t.close()
            events = [json.loads(line) for line in (root / ".hrns/main.jsonl").read_text().splitlines()]
            users = [e["text"] for e in events if e.get("type") == "user"]
            self.assertEqual(users, ["起動時の指示", "Continue the existing task."])

    def test_default_exec_and_escape_stops_worker(self):
        with tempfile.TemporaryDirectory(prefix="hrns-tui-stop-") as tmp:
            root = Path(tmp) / "workspace"
            root.mkdir()
            fixture = Path(tmp) / "fixture.json"
            fixture.write_text(json.dumps([{"role":"assistant", "tool_calls":[{
                "id":"sleep", "type":"function", "function":{"name":"exec",
                "arguments":json.dumps({"command":"/bin/sleep 10"})}}]}, {"role":"assistant","content":"done"}]))
            t = Terminal(root, fixture)
            try:
                t.wait("| C:")
                t.send("run\r")
                mark = t.wait("▶ exec")
                t.send("\x1b")
                t.wait("終了", mark, seconds=8)
                events = [json.loads(line) for line in (root / '.hrns/main.jsonl').read_text().splitlines()]
                exits = [event for event in events if event.get('type') == 'tui_worker_exit']
                self.assertEqual(len(exits), 1)
                self.assertIs(exits[0]['interrupted'], True)
                self.assertIs(exits[0]['final_event'], False)
                t.send("/quit\r")
                self.assertEqual(t.finish(), 0)
                self.assertTrue(json.loads(t.restored.read_text()))
            finally:
                t.close()
