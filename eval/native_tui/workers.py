"""Offline terminal tests for workers."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import time
import threading
import unittest
from .driver import argv_command, BIN, ROOT, Terminal


class WorkersTests(unittest.TestCase):
    def test_user_boundary_terminal_mcp_prompt_and_mention(self):
        from test_native_web import user_mcp_config
        from test_native_web_conversation import mcp_turn_audit, mcp_turn_config
        for op, text in [("prompt_get", "/beta:greet"), ("mention_read", "Read @beta:note://ready")]:
            for key, change in [("3", False), ("1", True), ("1", False)]:
                with self.subTest(op=op, key=key, change=change), tempfile.TemporaryDirectory(dir="/tmp") as tmp:
                    base = Path(tmp)
                    root = base / "workspace"
                    root.mkdir()
                    settings = mcp_turn_config(root)
                    fixture = base / "fixture.json"
                    fixture.write_text(json.dumps([{"role": "assistant", "content": "Fixture answer."}]))
                    t = Terminal(root, fixture, access="full", extensions="+mcp_servers", path="/usr/bin:/bin")
                    try:
                        t.wait("| C:")
                        t.send("Read @alpha:note://one\r")
                        t.wait("Fixture answer.")
                        t.wait("終了 0")
                        fixture.write_text(json.dumps([{"role": "assistant", "content": "Follow-up fixture answer."}]))
                        start = len(t.data)
                        t.send(text + "\r")
                        t.wait("MCP サーバーの依頼", start=start, seconds=15)
                        self.assertEqual(mcp_turn_audit(root, "main", op, "beta"), [])
                        if change:
                            settings["mcpServers"]["beta"]["args"].append("changed")
                            user_mcp_config(base).write_text(json.dumps(settings))
                        time.sleep(0.6)
                        t.send(key)
                        allowed = key == "1" and not change
                        expected = "Follow-up fixture answer." if allowed else "MCP connection" if change else "was declined"
                        t.wait(expected, start=start, seconds=15)
                        rows = mcp_turn_audit(root, "main", op, "beta")
                        self.assertEqual([row["outcome"] for row in rows], ["sending", "ok"] if allowed else ["refused"])
                    finally:
                        t.close()

    def test_tui_ask_records_choice_and_unblocks_command(self):
        from test_native_web import call
        for key, choice, allowed in [('1','once',True),('2','session',True),
                                     ('3','deny',False),('\x1b','deny',False),('\x03','deny',False)]:
            with self.subTest(choice=choice,key=key), tempfile.TemporaryDirectory(prefix='hrns-tui-ask-', dir='/tmp') as tmp:
                base = Path(tmp); root = base / 'workspace'; root.mkdir()
                plugin = base / 'ask.lua'
                plugin.write_text("-- hrns-plugin: policy\n"
                    "hrns.on('before_tool',function(call) "
                    "if call.name=='exec' then "
                    "local choice=host.ask{command=call.arguments.command,"
                    "reason='The model requests a write',allow_session=true}; "
                    "if choice~='once' and choice~='session' then return 'Approval denied' end "
                    "end end)\n")
                fixture = base / 'fixture.json'
                fixture.write_text(json.dumps([
                    call('exec', argv_command(['/bin/sh','-c','printf approved > approved.txt'])),
                    call('plan', {'finish':'Ask flow finished.'})]))
                t = Terminal(root, fixture, ('--plugin', str(plugin)), access='full', extensions='+workflow')
                try:
                    t.wait('| C:'); t.send('Run the requested command.\r')
                    t.wait('承認の確認', seconds=15)
                    self.assertIn('モデルの説明', t.screen())
                    pending=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
                    self.assertEqual(sum(row.get('type')=='turn_start' for row in pending),1)
                    if key=='1':
                        t.send('1')
                        time.sleep(0.55)
                        self.assertFalse(any(row.get('type')=='tui_ask_answer' for row in
                            (json.loads(line) for line in (root/'.hrns/witness.jsonl').read_text().splitlines())))
                    time.sleep(0.6); t.send(key)
                    t.wait('Ask flow finished.', seconds=15)
                    self.assertEqual((root/'approved.txt').exists(), allowed)
                    witness = [json.loads(line) for line in (root/'.hrns/witness.jsonl').read_text().splitlines()]
                    answer = next(row for row in witness if row.get('type')=='tui_ask_answer')
                    self.assertEqual(answer['choice'], choice)
                    shown=('実行コマンド:\nprintf approved > approved.txt\n'
                           'モデルの説明:\nThe model requests a write')
                    self.assertEqual(answer['display_sha256'],hashlib.sha256(shown.encode()).hexdigest())
                    t.send('/quit\r'); self.assertEqual(t.finish(), 0)
                finally: t.close()

    def test_tui_ask_hides_session_choice_for_long_command(self):
        from test_native_web import call
        with tempfile.TemporaryDirectory(prefix='hrns-tui-ask-long-', dir='/tmp') as tmp:
            base=Path(tmp); root=base/'workspace'; root.mkdir()
            plugin=base/'ask.lua'
            plugin.write_text("-- hrns-plugin: policy\n"
                    "hrns.on('before_tool',function(call) if call.name=='exec' then "
                "local choice=host.ask{command=string.rep('x',5000),reason='Long command',allow_session=true}; "
                "if choice~='once' then return 'Long approval denied' end end end)\n")
            fixture=base/'fixture.json'
            fixture.write_text(json.dumps([call('exec',argv_command(['/bin/sh','-c','printf yes > long.txt'])),
                call('plan',{'finish':'Long ask finished.'})]))
            t=Terminal(root,fixture,('--plugin',str(plugin)),access='full', extensions='+workflow')
            try:
                t.wait('| C:');t.send('Run long ask.\r');t.wait('承認の確認',seconds=15)
                self.assertNotIn('この会話の間',t.screen())
                time.sleep(0.6);t.send('2');time.sleep(0.3)
                self.assertFalse(any(row.get('type')=='tui_ask_answer' for row in
                    (json.loads(line) for line in (root/'.hrns/witness.jsonl').read_text().splitlines())))
                t.send('1');t.wait('Long ask finished.',seconds=15)
                self.assertEqual((root/'long.txt').read_text(),'yes')
                t.send('\x15/quit\r');self.assertEqual(t.finish(),0)
            finally:t.close()

    def test_tui_ask_does_not_use_key_sent_before_question(self):
        from test_native_web import call
        with tempfile.TemporaryDirectory(prefix='hrns-tui-ask-early-',dir='/tmp') as tmp:
            base=Path(tmp);root=base/'workspace';root.mkdir()
            plugin=base/'ask.lua'
            plugin.write_text("-- hrns-plugin: policy\n"
                    "hrns.on('before_tool',function(call) if call.name=='exec' then "
                "host.exec({'/bin/sleep','1'}); "
                "local choice=host.ask{command='printf yes > early.txt',reason='Early key check'}; "
                "if choice~='once' then return 'Early key denied' end end end)\n")
            fixture=base/'fixture.json'
            fixture.write_text(json.dumps([call('exec',argv_command(['/bin/sh','-c','printf yes > early.txt'])),
                call('plan',{'finish':'Early key finished.'})]))
            t=Terminal(root,fixture,('--plugin',str(plugin)),access='full', extensions='+workflow')
            try:
                t.wait('| C:');t.send('Check early key.\r');t.wait('実行中')
                t.send('1')
                t.wait('承認の確認',seconds=15)
                time.sleep(0.6)
                witness=[json.loads(line) for line in (root/'.hrns/witness.jsonl').read_text().splitlines()]
                self.assertFalse(any(row.get('type')=='tui_ask_answer' for row in witness))
                t.send('1');t.wait('Early key finished.',seconds=15)
                self.assertEqual((root/'early.txt').read_text(),'yes')
                t.send('\x15/quit\r');self.assertEqual(t.finish(),0)
            finally:t.close()

    def test_headless_ask_returns_unavailable_without_waiting(self):
        from test_native_web import call
        with tempfile.TemporaryDirectory(prefix='hrns-headless-ask-',dir='/tmp') as tmp:
            base=Path(tmp);root=base/'workspace';root.mkdir()
            plugin=base/'ask.lua'
            plugin.write_text("-- hrns-plugin: policy\n"
                    "hrns.on('before_tool',function(call) if call.name=='exec' then "
                "local choice=host.ask{command='echo no',reason='Headless check'}; "
                "if choice~='unavailable' then error('unexpected ask answer: '..choice) end; "
                "return 'Approval unavailable' end end)\n")
            fixture=base/'fixture.json'
            fixture.write_text(json.dumps([call('exec',argv_command(['/bin/sh','-c','printf no > denied.txt'])),
                call('plan',{'finish':'Headless ask finished.'})]))
            started=time.monotonic()
            run=subprocess.run([str(BIN),'--extensions','+workflow','-p','--json','--root',str(root),'--fixture',str(fixture),
                '--plugin',str(plugin),'--access','full','--','Run headless ask.'],
                capture_output=True,env={'PATH':'','HOME':str(base),'TMPDIR':str(base)},timeout=5)
            self.assertLess(time.monotonic()-started,3)
            self.assertEqual(run.returncode,0,run.stderr.decode(errors='replace'))
            self.assertFalse((root/'denied.txt').exists())
            events=[json.loads(line) for line in run.stdout.splitlines()]
            denial=next(row.get('event',row) for row in events if
                row.get('event',row).get('type')=='tool_end' and row.get('event',row).get('name')=='exec')
            self.assertIn('Approval unavailable',denial['result'])

    def test_macos_workspace_access_read_write_boundary(self):
        if sys.platform!='darwin': self.skipTest('macOS sandbox profile')
        from test_native_web import call
        with tempfile.TemporaryDirectory(prefix='hrns-workspace-boundary-',dir='/tmp') as tmp:
            base=Path(tmp);root=base/'workspace';root.mkdir();home=base/'home';home.mkdir()
            (home/'.gitconfig').write_text('[user]\nname = Sandbox Tester\nemail = sandbox@example.test\n')
            (home/'.npm').mkdir();(home/'.npm'/'sample').write_text('npm-readable')
            (home/'.hrns').mkdir();(home/'.hrns'/'broker-key').write_text('private')
            keydir=home/'keys';keydir.mkdir();key=keydir/'api-key';key.write_text('synthetic-key')
            (root/'README').write_text('test\n')
            git_env={**os.environ,'HOME':str(home),'GIT_CONFIG_NOSYSTEM':'1'}
            subprocess.run(['git','init','-q',str(root)],check=True,env=git_env)
            subprocess.run(['git','-C',str(root),'add','README'],check=True,env=git_env)
            script="import multiprocessing as m; s=m.Semaphore(1); print('semaphore-ok' if s.acquire(False) else 'semaphore-failed')"
            net="import socket; s=socket.socket();\ntry: s.connect(('127.0.0.1',9)); print('connected')\nexcept OSError as e: print('network-errno',e.errno)"
            commands=[
                ['/usr/bin/id','-un'],
                ['/bin/cat',str(home/'.gitconfig')],
                ['/bin/cat',str(home/'.npm'/'sample')],
                [sys.executable,'-c',script],
                ['/usr/bin/git','commit','-m','workspace test'],
                ['/bin/sh','-c',f'printf bad > {base}/outside.txt'],
                ['/bin/sh','-c','printf bad > .git/hooks/denied'],
                ['/bin/cat',str(key)],
                ['/bin/cat',str(home/'.hrns'/'broker-key')],
                [sys.executable,'-c',net],
            ]
            fixture=base/'fixture.json'
            fixture.write_text(json.dumps([*(call('exec',argv_command(argv)) for argv in commands),
                call('plan',{'finish':'Workspace boundary checked.'})]))
            run=subprocess.run([str(BIN),'--extensions','+workflow','-p','--json','--root',str(root),'--fixture',str(fixture),
                '--access','workspace','--','Check workspace boundary.'],capture_output=True,
                env={'PATH':os.environ.get('PATH','/usr/bin:/bin'),'HOME':str(home),'TMPDIR':str(base),
                     'HRNS_API_KEY_FILE':str(key),'GIT_CONFIG_NOSYSTEM':'1'},timeout=60)
            self.assertEqual(run.returncode,0,run.stderr.decode(errors='replace'))
            events=[json.loads(line).get('event',json.loads(line)) for line in run.stdout.splitlines()]
            results=[]
            for row in events:
                if row.get('type')=='tool_end' and row.get('name')=='exec':
                    result=row['result'];match=re.search(r'exit_code=(-?\d+)',result)
                    if match:
                        out=result.split('stdout:\n',1)[1].split('\nstderr:\n',1)[0]
                        results.append({'exit_code':int(match.group(1)),'stdout':out,'raw':result})
                    else: results.append({'error':result})
            self.assertEqual(len(results),len(commands),run.stdout[-2000:])
            for index in range(5): self.assertEqual(results[index].get('exit_code'),0,(index,results[index]))
            self.assertEqual(results[0]['stdout'].strip(),os.environ['USER'])
            self.assertIn('Sandbox Tester',results[1]['stdout'])
            self.assertIn('npm-readable',results[2]['stdout'])
            self.assertIn('semaphore-ok',results[3]['stdout'])
            self.assertTrue((root/'.git/logs/HEAD').exists())
            for index in range(5,9): self.assertNotEqual(results[index]['exit_code'],0,(index,results[index]))
            self.assertFalse((base/'outside.txt').exists())
            self.assertFalse((root/'.git/hooks/denied').exists())
            self.assertIn('network-errno 1',results[9]['stdout'])

    def test_full_host_workspace_write_scope_rejects_outside_paths(self):
        from test_native_web import call
        with tempfile.TemporaryDirectory(prefix='hrns-write-scope-',dir='/tmp') as tmp:
            base=Path(tmp);root=base/'workspace';root.mkdir()
            outside=base/'outside.txt'
            plugin=base/'scope.lua'
            plugin.write_text("-- hrns-plugin: adds\n"
                f"local scope={{scope='workspace'}}\n"
                f"assert(not pcall(function() host.write('{outside}','bad',nil,scope) end))\n"
                f"assert(not pcall(function() host.create_new('{outside}','bad',scope) end))\n"
                f"host.write('inside.txt','good',nil,scope)\n"
                f"host.create_new('new.txt','new',scope)\n")
            fixture=base/'fixture.json';fixture.write_text(json.dumps([
                call('plan',{'finish':'Workspace write scope checked.'})]))
            run=subprocess.run([str(BIN),'--extensions','+workflow','-p','--json','--root',str(root),'--fixture',str(fixture),
                '--plugin',str(plugin),'--access','full','--','Check scoped writes.'],
                capture_output=True,env={'PATH':'','HOME':str(base),'TMPDIR':str(base)},timeout=5)
            self.assertEqual(run.returncode,0,run.stderr.decode(errors='replace'))
            self.assertFalse(outside.exists())
            self.assertEqual((root/'inside.txt').read_text(),'good')
            self.assertEqual((root/'new.txt').read_text(),'new')

    def test_ask_policy_commits_then_asks_once_for_push(self):
        from test_native_web import call
        with tempfile.TemporaryDirectory(prefix='hrns-policy-push-',dir='/tmp') as tmp:
            base=Path(tmp);root=base/'workspace';root.mkdir();home=base/'home';home.mkdir()
            bare=base/'remote.git'
            (home/'.gitconfig').write_text('[user]\nname = Policy Tester\nemail = policy@example.test\n')
            git_env={**os.environ,'HOME':str(home),'GIT_CONFIG_NOSYSTEM':'1'}
            subprocess.run(['git','init','-q','--bare',str(bare)],check=True,env=git_env)
            subprocess.run(['git','init','-q',str(root)],check=True,env=git_env)
            subprocess.run(['git','-C',str(root),'symbolic-ref','HEAD','refs/heads/main'],check=True,env=git_env)
            subprocess.run(['git','-C',str(root),'remote','add','origin',str(bare)],check=True,env=git_env)
            (root/'README').write_text('policy test\n')
            fixture=base/'fixture.json'
            fixture.write_text(json.dumps([
                call('exec',argv_command(['git','add','README'])),
                call('exec',argv_command(['git','commit','-m','policy test'])),
                call('exec',argv_command(['git','push','origin','main'])),
                call('plan',{'finish':'Policy push finished.'})]))
            t=Terminal(root,fixture,('--policy','ask_when_needed'),home=home,access='full',
                path=os.environ.get('PATH','/usr/bin:/bin'), extensions='+workflow')
            try:
                t.wait('| C:');t.send('Commit and push.\r')
                t.wait('承認の確認',seconds=20)
                self.assertIn('送信先 URL',t.screen())
                time.sleep(0.6);t.send('1')
                t.wait('Policy push finished.',seconds=20)
                self.assertTrue((bare/'refs/heads/main').exists())
                witness=[json.loads(line) for line in (root/'.hrns/witness.jsonl').read_text().splitlines()]
                answers=[row for row in witness if row.get('type')=='tui_ask_answer']
                self.assertEqual(len(answers),1)
                self.assertEqual(answers[0]['choice'],'once')
                t.send('/quit\r');self.assertEqual(t.finish(),0)
            finally:t.close()

    def test_ask_policy_core_command_schema_commits_then_asks_for_push(self):
        from test_native_web import call
        with tempfile.TemporaryDirectory(prefix='hrns-policy-core-push-',dir='/tmp') as tmp:
            base=Path(tmp);root=base/'workspace';root.mkdir();home=base/'home';home.mkdir()
            bare=base/'remote.git'
            (home/'.gitconfig').write_text('[user]\nname = Policy Tester\nemail = policy@example.test\n')
            git_env={**os.environ,'HOME':str(home),'GIT_CONFIG_NOSYSTEM':'1'}
            subprocess.run(['git','init','-q','--bare',str(bare)],check=True,env=git_env)
            subprocess.run(['git','init','-q',str(root)],check=True,env=git_env)
            subprocess.run(['git','-C',str(root),'symbolic-ref','HEAD','refs/heads/main'],check=True,env=git_env)
            subprocess.run(['git','-C',str(root),'remote','add','origin',str(bare)],check=True,env=git_env)
            (root/'README').write_text('core policy test\n')
            fixture=base/'fixture.json'
            fixture.write_text(json.dumps([
                call('exec',{'command':'git add README'}),
                call('exec',{'command':'git commit -m core-policy-test'}),
                call('exec',{'command':': ' + 'long build description ' * 130 + ' && git push origin main'}),
                {'role':'assistant','content':'Core approval completed.'}]))
            t=Terminal(root,fixture,('--profile','core','--policy','ask_when_needed'),
                home=home,access='full',path=os.environ.get('PATH','/usr/bin:/bin'))
            try:
                t.wait('core');t.send('Commit and push.\r')
                t.wait('承認の確認',seconds=20)
                t.settle()
                self.assertIn('送信先 URL: ' + str(bare), t.screen())
                time.sleep(0.6);t.send('1')
                t.wait('Core approval completed.',seconds=20)
                self.assertTrue((bare/'refs/heads/main').exists())
                witness=[json.loads(line) for line in (root/'.hrns/witness.jsonl').read_text().splitlines()]
                self.assertEqual([row['choice'] for row in witness if row.get('type')=='tui_ask_answer'],['once'])
                t.send('/quit\r');self.assertEqual(t.finish(),0)
            finally:t.close()

    def test_ask_policy_core_escalation_reaches_selected_full_command(self):
        from test_native_web import call
        with tempfile.TemporaryDirectory(prefix='hrns-policy-core-escalate-',dir='/tmp') as tmp:
            base=Path(tmp);root=base/'workspace';root.mkdir();outside=base/'outside.txt'
            fixture=base/'fixture.json'
            fixture.write_text(json.dumps([
                call('exec',{'command':f'printf approved > {outside}',
                    'escalate':True,'reason':'Write the requested outside file'}),
                {'role':'assistant','content':'Core escalation completed.'}]))
            t=Terminal(root,fixture,('--profile','core','--policy','ask_when_needed'),
                access='full',path=os.environ.get('PATH','/usr/bin:/bin'))
            try:
                t.wait('core');t.send('Write the outside file.\r')
                t.wait('承認の確認',seconds=15)
                time.sleep(0.6);t.send('1')
                t.wait('Core escalation completed.',seconds=15)
                self.assertEqual(outside.read_text(),'approved')
                witness=[json.loads(line) for line in (root/'.hrns/witness.jsonl').read_text().splitlines()]
                self.assertEqual([row['choice'] for row in witness if row.get('type')=='tui_ask_answer'],['once'])
                t.send('/quit\r');self.assertEqual(t.finish(),0)
            finally:t.close()

    def test_ask_policy_session_grant_does_not_cover_shell_or_other_remote(self):
        from test_native_web import call
        with tempfile.TemporaryDirectory(prefix='hrns-policy-grant-',dir='/tmp') as tmp:
            base=Path(tmp);root=base/'workspace';root.mkdir();home=base/'home';home.mkdir()
            first=base/'first.git';second=base/'second.git'
            (home/'.gitconfig').write_text('[user]\nname = Policy Tester\nemail = policy@example.test\n')
            git_env={**os.environ,'HOME':str(home),'GIT_CONFIG_NOSYSTEM':'1'}
            for target in (first,second): subprocess.run(['git','init','-q','--bare',str(target)],check=True,env=git_env)
            subprocess.run(['git','init','-q',str(root)],check=True,env=git_env)
            subprocess.run(['git','-C',str(root),'symbolic-ref','HEAD','refs/heads/main'],check=True,env=git_env)
            subprocess.run(['git','-C',str(root),'remote','add','origin',str(first)],check=True,env=git_env)
            (root/'README').write_text('grant test\n')
            subprocess.run(['git','-C',str(root),'add','README'],check=True,env=git_env)
            subprocess.run(['git','-C',str(root),'commit','-qm','initial'],check=True,env=git_env)
            fixture=base/'fixture.json'
            fixture.write_text(json.dumps([
                call('exec',argv_command(['git','push','origin','main'])),
                call('exec',argv_command(['git','push','origin','main'])),
                call('exec',argv_command(['sh','-c','git push origin main; echo x'])),
                call('exec',argv_command(['git','push',str(second),'main'])),
                call('plan',{'finish':'Grant boundary finished.'})]))
            t=Terminal(root,fixture,('--policy','ask_when_needed'),home=home,access='full',
                path=os.environ.get('PATH','/usr/bin:/bin'), extensions='+workflow')
            try:
                t.wait('| C:');t.send('Check grant boundaries.\r')
                start=t.wait('承認の確認',seconds=20)
                time.sleep(0.6);t.send('2')
                start=t.wait('承認の確認',start=start,seconds=20)
                self.assertNotIn('この会話の間',t.screen())
                time.sleep(0.6);t.send('3')
                start=t.wait('承認の確認',start=start,seconds=20)
                time.sleep(0.6);t.send('3')
                t.wait('Grant boundary finished.',seconds=20)
                self.assertTrue((first/'refs/heads/main').exists())
                self.assertFalse((second/'refs/heads/main').exists())
                witness=[json.loads(line) for line in (root/'.hrns/witness.jsonl').read_text().splitlines()]
                self.assertEqual([row['choice'] for row in witness if row.get('type')=='tui_ask_answer'],
                                 ['session','deny','deny'])
                t.send('/quit\r');self.assertEqual(t.finish(),0)
            finally:t.close()

    def test_closed_terminal_exits_even_when_sighup_is_ignored(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-disconnect-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            t = Terminal(root, None, ignore_hup=True)
            try:
                t.wait('| C:')
                os.close(t.master)
                t.master = -1
                t.process.wait(timeout=5)
                processes = subprocess.check_output(['ps', '-axo', 'command='], text=True)
                self.assertNotIn(f'--root {root}', processes)
            finally:
                if t.master >= 0: t.close()
                else:
                    os.close(t.slave)
                    if t.process.poll() is None:
                        t.process.kill()
                        t.process.wait(timeout=5)

    def test_closed_terminal_exits_without_orphaned_busy_loop(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-disconnect-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            t = Terminal(root, None)
            try:
                t.wait('| C:')
                os.close(t.master)
                t.master = -1
                t.process.wait(timeout=5)
                # The launcher ends first; hrns follows at its next hangup check.
                deadline = time.time() + 2
                while True:
                    remaining = subprocess.check_output(['ps', '-axo', 'command='], text=True)
                    if f'--root {root}' not in remaining or time.time() > deadline: break
                    time.sleep(0.05)
                self.assertNotIn(f'--root {root}', remaining)
            finally:
                if t.process.poll() is None:
                    os.killpg(t.process.pid, signal.SIGKILL)
                    t.process.wait(timeout=5)
                if t.master >= 0: os.close(t.master)
                os.close(t.slave)

    def test_full_batches_edit_then_check_and_skips_check_after_failed_edit(self):
        for edits, expected, ran in [(['return 1'], 'return 2\n', True),
                                     (['missing text'], 'return 1\n', False),
                                     (['missing text', 'return 1'], 'return 2\n', False)]:
            with self.subTest(edits=edits), tempfile.TemporaryDirectory(
                    prefix='hrns-tui-edit-check-batch-', dir='/tmp') as tmp:
                root=Path(tmp)/'workspace';root.mkdir()
                (root/'script.lua').write_text('return 1\n')
                fixture=Path(tmp)/'fixture.json'
                calls=[('edit',{'path':'script.lua','edits':[{'old':old,'new':'return 2'}]})
                       for old in edits]
                calls.append(('exec',argv_command(['/bin/sh','-c',
                           'grep -q "return 2" script.lua && printf checked > check-ran'])))
                fixture.write_text(json.dumps([{'role':'assistant','tool_calls':[
                    {'id':f'call-{i}','type':'function','function':{'name':name,
                        'arguments':json.dumps(args)}} for i,(name,args) in enumerate(calls)]},
                    {'role':'assistant','content':'Batch result observed.'}]))
                t=Terminal(root,fixture, extensions='+verify')
                try:
                    t.wait('| C:');t.send('Edit and check the source.\r')
                    t.wait('Batch result observed.',seconds=15)
                    events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
                    rows=[row for row in events if row.get('type')=='tool_end'
                          and row.get('name') in ('edit','exec')]
                    self.assertEqual([row['name'] for row in rows],['edit']*len(edits)+['exec'])
                    self.assertEqual((root/'script.lua').read_text(),expected)
                    self.assertEqual((root/'check-ran').exists(),ran)
                    if ran:
                        self.assertFalse(rows[-1]['is_error'])
                        self.assertIn('exit_code=0',rows[-1]['result'])
                    else:
                        self.assertTrue(rows[0]['is_error'])
                        self.assertTrue(rows[-1]['is_error'])
                        self.assertIn('was not executed',rows[-1]['result'])
                    t.send('/quit\r');self.assertEqual(t.finish(),0)
                finally:t.close()

    def test_full_batched_edit_check_then_explicit_completion(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-edit-check-finish-', dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            (root/'script.lua').write_text('return 1\n')
            fixture=Path(tmp)/'fixture.json'
            fixture.write_text(json.dumps([
                {'role':'assistant','tool_calls':[
                    {'id':'edit','type':'function','function':{'name':'edit','arguments':json.dumps(
                        {'path':'script.lua','edits':[{'old':'return 1','new':'return 2'}]})}},
                    {'id':'check','type':'function','function':{'name':'exec','arguments':json.dumps(
                        argv_command(['/bin/sh','-c',
                            'grep -q "return 2" script.lua && printf verified > check-ran']))}}]},
                {'role':'assistant','tool_calls':[{'id':'finish','type':'function','function':{
                    'name':'plan','arguments':json.dumps({'finish':'Edited and checked script.lua.'})}}]}]))
            t=Terminal(root,fixture, extensions='+verify,+workflow')
            try:
                t.wait('| C:');t.send('Edit and check script.lua.\r')
                t.wait('Edited and checked script.lua.',seconds=15)
                events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
                self.assertEqual([row['status'] for row in events if row['type']=='done'],
                                 ['completed'])
                self.assertEqual((root/'script.lua').read_text(),'return 2\n')
                self.assertEqual((root/'check-ran').read_text(),'verified')
                self.assertEqual([row['name'] for row in events if row.get('type')=='tool_end'
                                  and row.get('name') in ('edit','exec','plan')],
                                 ['edit','exec','plan'])
                t.send('/quit\r');self.assertEqual(t.finish(),0)
            finally:t.close()

    def test_full_other_edit_tools_run_known_check_only_after_success(self):
        from test_native_web import call
        cases=[
            ('apply_patch',{'path':'first.lua',
                'patch':'@@ -1,1 +1,1 @@\n-return 1\n+return 2\n'},True),
            ('apply_patch',{'path':'first.lua',
                'patch':'@@ -1,1 +1,1 @@\n-missing\n+return 2\n'},False),
        ]
        for tool, arguments, should_check in cases:
            with self.subTest(tool=tool,should_check=should_check), tempfile.TemporaryDirectory(
                    prefix='hrns-tui-other-embedded-check-',dir='/tmp') as tmp:
                root=Path(tmp)/'workspace';root.mkdir()
                for name in ('first.lua','second.lua'):
                    (root/name).write_text('return 1\n')
                command=Path(tmp)/'cargo'
                command.write_text('#!/bin/sh\n/usr/bin/grep -q "return 2" first.lua || exit 4\n'
                    'printf checked > check-ran\n')
                command.chmod(0o755)
                arguments={**arguments,'check_argv':[str(command),'test']}
                finish={'finish':'Other edit check recorded.'}
                if not should_check: finish['finish_status']='partial'
                fixture=Path(tmp)/'fixture.json'
                fixture.write_text(json.dumps([call(tool,arguments),call('plan',finish),call('plan',finish)]))
                t=Terminal(root,fixture, extensions='+patch,+verify,+workflow')
                try:
                    t.wait('| C:');t.send('Make the source change and check it.\r')
                    t.wait('Other edit check recorded.',seconds=15)
                    events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
                    edits=[row for row in events if row.get('type')=='tool_end' and row.get('name')==tool]
                    self.assertEqual(len(edits),1)
                    self.assertEqual((root/'check-ran').exists(),should_check)
                    self.assertEqual((root/'first.lua').read_text(),
                                     'return 2\n' if should_check else 'return 1\n')
                    self.assertEqual([row['status'] for row in events if row.get('type')=='done'],
                                     ['completed' if should_check else 'partial'])
                    if should_check:
                        self.assertIn('exit_code=0',json.loads(edits[0]['result'])['check_result'])
                    t.send('/quit\r');self.assertEqual(t.finish(),0)
                finally:t.close()

    def test_full_failed_direct_check_after_valid_lua_syntax_stays_partial(self):
        from test_native_web import call
        for recovered, status in ((False, 'partial'), (True, 'completed')):
            with self.subTest(recovered=recovered), tempfile.TemporaryDirectory(
                    prefix='hrns-tui-failed-check-', dir='/tmp') as tmp:
                root=Path(tmp)/'workspace';root.mkdir()
                (root/'script.lua').write_text('return 1\n')
                commands=[]
                for name, code in [('fail', 1), ('pass', 0)]:
                    command=Path(tmp)/name/'cargo';command.parent.mkdir()
                    command.write_text(f'#!/bin/sh\nexit {code}\n')
                    command.chmod(0o755)
                    commands.append(str(command))
                rows=[call('edit',{'path':'script.lua','edits':[{'old':'return 1','new':'return 2'}]}),
                      call('exec',argv_command([commands[0],'test']))]
                if recovered:rows.append(call('exec',argv_command([commands[1],'test'])))
                rows.append(call('plan',{'finish':'Check outcome recorded.'}))
                fixture=Path(tmp)/'fixture.json';fixture.write_text(json.dumps(rows))
                t=Terminal(root,fixture, extensions='+verify,+workflow')
                try:
                    t.wait('| C:');t.send('Edit Lua and run the direct check.\r')
                    t.wait('Check outcome recorded.',seconds=15)
                    events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
                    self.assertEqual([row['status'] for row in events if row['type']=='done'],
                                     [status])
                    self.assertEqual((root/'script.lua').read_text(),'return 2\n')
                    t.send('/quit\r');self.assertEqual(t.finish(),0)
                finally:t.close()

    def test_plan_view_is_session_scoped_and_empty_state_is_explicit(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-plan-scope-', dir='/tmp') as tmp:
            base=Path(tmp);root=base/'workspace';root.mkdir()
            fixture=base/'fixture.json'
            fixture.write_text(json.dumps([
                {'role':'assistant','tool_calls':[{'id':'plan','type':'function',
                    'function':{'name':'plan','arguments':json.dumps({'items':[
                        {'id':'inspect','description':'Inspect source','status':'done',
                         'evidence':'Read exact range'}]})}}]},
                {'role':'assistant','content':'PLAN_VIEW_DONE'}]))
            terminal=Terminal(root,fixture,home=base, extensions='+workflow')
            try:
                terminal.wait('| C:')
                terminal.send('Inspect source.\r')
                terminal.wait('PLAN_VIEW_DONE',seconds=12)
                terminal.wait('終了 0',seconds=12)
                mark=len(terminal.data)
                terminal.send('/session fresh\r')
                terminal.wait('セッション: fresh')
                mark=len(terminal.data)
                terminal.send('/plan\r')
                terminal.wait('保存済みの作業計画がありません',start=mark)
                mark=len(terminal.data)
                terminal.send('\x1b')
                terminal.wait('| C:',start=mark)
                mark=len(terminal.data)
                terminal.send('/session main\r')
                terminal.wait('セッション: main')
                mark=len(terminal.data)
                terminal.send('/plan\r')
                terminal.wait('Read exact range',start=mark)
                mark=len(terminal.data)
                terminal.send('\x1b')
                terminal.wait('| C:',start=mark)
                terminal.send('/quit\r')
                self.assertEqual(terminal.finish(),0)
                self.assertTrue(json.loads(terminal.restored.read_text()))
            finally:terminal.close()

    def test_plan_view_during_worker_does_not_interrupt(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-plan-running-', dir='/tmp') as tmp:
            base=Path(tmp);root=base/'workspace';root.mkdir()
            fixture=base/'fixture.json'
            fixture.write_text(json.dumps([
                {'role':'assistant','tool_calls':[{'id':'plan','type':'function',
                    'function':{'name':'plan','arguments':json.dumps({'items':[
                        {'id':'inspect','description':'Inspect while running','status':'done',
                         'evidence':'Read the source'}]})}}]},
                {'role':'assistant','tool_calls':[{'id':'slow','type':'function',
                    'function':{'name':'exec','arguments':json.dumps(argv_command(['/bin/sleep','2']))}}]},
                {'role':'assistant','content':'PLAN_RUNNING_DONE'}]))
            terminal=Terminal(root,fixture,home=base, extensions='+workflow')
            try:
                terminal.wait('| C:')
                terminal.send('Work and inspect.\r')
                terminal.wait('▶ exec',seconds=10)
                mark=len(terminal.data)
                terminal.send('/plan\r')
                terminal.wait('作業計画',start=mark,seconds=5)
                terminal.wait('Inspect while running',start=mark,seconds=5)
                mark=len(terminal.data)
                terminal.send('\x1b')
                terminal.wait('| C:',start=mark,seconds=5)
                terminal.wait('PLAN_RUNNING_DONE',seconds=10)
                terminal.wait('終了 0',seconds=10)
                events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
                self.assertEqual([e['text'] for e in events if e.get('type')=='user'],
                    ['Work and inspect.'])
                terminal.send('/quit\r')
                self.assertEqual(terminal.finish(),0)
                self.assertTrue(json.loads(terminal.restored.read_text()))
            finally:terminal.close()

    def test_unfinished_plan_can_return_explicit_partial_result(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-partial-plan-', dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            fixture=Path(tmp)/'fixture.json'
            def plan(arguments,call_id):
                return {'role':'assistant','tool_calls':[{'id':call_id,'type':'function',
                    'function':{'name':'plan','arguments':json.dumps(arguments)}}]}
            fixture.write_text(json.dumps([
                plan({'items':[{'id':'edit','description':'Edit source','status':'in_progress'}]},'start'),
                plan({'finish':'Source edit remains unfinished.','finish_status':'partial'},'partial'),
                plan({'finish':'Source edit remains unfinished.','finish_status':'partial'},'partial-again')]))
            t=Terminal(root,fixture, extensions='+workflow')
            try:
                t.wait('| C:')
                t.send('Try the task.\r')
                t.wait('[partial] Source edit remains unfinished.',seconds=12)
                t.wait('一部完了',seconds=12)
                events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
                self.assertEqual([row['status'] for row in events if row['type']=='done'],['partial'])
                t.send('/quit\r');self.assertEqual(t.finish(),0)
                self.assertTrue(json.loads(t.restored.read_text()))
            finally:t.close()

    def test_source_edit_without_successful_check_stays_partial_in_tui(self):
        from test_native_web import call
        with tempfile.TemporaryDirectory(prefix='hrns-tui-unchecked-edit-', dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            (root/'main.rs').write_text('fn main() {}\n')
            fixture=Path(tmp)/'fixture.json'
            fixture.write_text(json.dumps([
                call('edit',{'path':'main.rs','edits':[{'old':'fn main() {}','new':'fn main() { println!("ok"); }'}]}),
                call('plan',{'finish':'Source edited and finished.'}),call('plan',{'finish':'Source edited and finished.'})]))
            t=Terminal(root,fixture, extensions='+verify,+workflow')
            try:
                t.wait('| C:')
                t.send('Edit the source.\r')
                t.wait('[partial] Source edited and finished.',seconds=15)
                events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
                self.assertEqual([row['status'] for row in events if row['type']=='done'],['partial'])
                self.assertIn('println!',(root/'main.rs').read_text())
                t.send('/quit\r');self.assertEqual(t.finish(),0)
            finally:t.close()

    def test_source_edit_followed_by_noop_stays_partial_in_tui(self):
        from test_native_web import call
        with tempfile.TemporaryDirectory(prefix='hrns-tui-noop-edit-', dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            (root/'main.rs').write_text('fn main() {}\n')
            fixture=Path(tmp)/'fixture.json'
            fixture.write_text(json.dumps([
                call('edit',{'path':'main.rs','edits':[{'old':'fn main() {}','new':'fn main() { println!("ok"); }'}]}),
                call('exec',argv_command(['/usr/bin/true'])),
                call('plan',{'finish':'Source edited and finished.'}),call('plan',{'finish':'Source edited and finished.'})]))
            t=Terminal(root,fixture, extensions='+verify,+workflow')
            try:
                t.wait('| C:')
                t.send('Edit and check the source.\r')
                t.wait('[partial] Source edited and finished.',seconds=15)
                events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
                self.assertEqual([row['status'] for row in events if row['type']=='done'],['partial'])
                self.assertIn('println!',(root/'main.rs').read_text())
                t.send('/quit\r');self.assertEqual(t.finish(),0)
            finally:t.close()

    def test_source_edit_followed_by_cargo_help_stays_partial_in_tui(self):
        from test_native_web import call
        cargo=subprocess.check_output(['rustup','which','cargo'],text=True).strip()
        with tempfile.TemporaryDirectory(prefix='hrns-tui-cargo-help-', dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            (root/'main.rs').write_text('fn main() {}\n')
            fixture=Path(tmp)/'fixture.json'
            fixture.write_text(json.dumps([
                call('edit',{'path':'main.rs','edits':[{'old':'fn main() {}','new':'fn main() { println!("ok"); }'}]}),
                call('exec',argv_command([cargo,'test','--help'])),
                call('plan',{'finish':'Cargo help is not a source check.'}),call('plan',{'finish':'Cargo help is not a source check.'})]))
            t=Terminal(root,fixture, extensions='+verify,+workflow')
            try:
                t.wait('| C:')
                t.send('Edit Rust and inspect Cargo help.\r')
                t.wait('[partial] Cargo help is not a source check.',seconds=15)
                events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
                self.assertEqual([row['status'] for row in events if row['type']=='done'],['partial'])
                self.assertIn('println!',(root/'main.rs').read_text())
                t.send('/quit\r');self.assertEqual(t.finish(),0)
            finally:t.close()

    def test_rust_edit_followed_by_unrelated_node_check_stays_partial_in_tui(self):
        from test_native_web import call
        node=shutil.which('node')
        if not node:self.skipTest('node unavailable')
        with tempfile.TemporaryDirectory(prefix='hrns-tui-unrelated-check-', dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            (root/'main.rs').write_text('fn main() {}\n')
            (root/'other.js').write_text('console.log(1)\n')
            fixture=Path(tmp)/'fixture.json'
            fixture.write_text(json.dumps([
                call('edit',{'path':'main.rs','edits':[{'old':'fn main() {}','new':'fn main() { println!("ok"); }'}]}),
                call('exec',argv_command([node,'--check','other.js'])),
                call('plan',{'finish':'Rust source checked.'}),call('plan',{'finish':'Rust source checked.'})]))
            t=Terminal(root,fixture, extensions='+verify,+workflow')
            try:
                t.wait('| C:')
                t.send('Edit Rust and check JavaScript.\r')
                t.wait('[partial] Rust source checked.',seconds=15)
                events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
                self.assertEqual([row['status'] for row in events if row['type']=='done'],['partial'])
                self.assertIn('println!',(root/'main.rs').read_text())
                t.send('/quit\r');self.assertEqual(t.finish(),0)
            finally:t.close()

    def test_javascript_edit_requires_check_of_the_changed_path_in_tui(self):
        from test_native_web import call
        node=shutil.which('node')
        if not node:self.skipTest('node unavailable')
        for checked,status in (('other.js','partial'),('first.js','completed')):
            with self.subTest(checked=checked), tempfile.TemporaryDirectory(
                prefix='hrns-tui-js-check-path-', dir='/tmp') as tmp:
                root=Path(tmp)/'workspace';root.mkdir()
                (root/'first.js').write_text('console.log(1)\n')
                (root/'other.js').write_text('console.log(1)\n')
                fixture=Path(tmp)/'fixture.json'
                fixture.write_text(json.dumps([
                    call('edit',{'path':'first.js','edits':[{'old':'console.log(1)','new':'console.log(2)'}]}),
                    call('exec',argv_command([node,'--check',checked])),
                    call('plan',{'finish':'JavaScript syntax checked.'}),call('plan',{'finish':'JavaScript syntax checked.'})]))
                t=Terminal(root,fixture, extensions='+verify,+workflow')
                try:
                    t.wait('| C:')
                    t.send('Edit and check JavaScript.\r')
                    t.wait('JavaScript syntax checked.',seconds=15)
                    events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
                    self.assertEqual([row['status'] for row in events if row['type']=='done'],[status])
                    self.assertEqual((root/'first.js').read_text(),'console.log(2)\n')
                    t.send('/quit\r');self.assertEqual(t.finish(),0)
                finally:t.close()

    def test_mixed_rust_lua_edit_requires_both_check_families_in_tui(self):
        from test_native_web import call
        cargo=shutil.which('cargo')
        if not cargo:self.skipTest('cargo unavailable')
        if shutil.which('rustup'):
            cargo=subprocess.check_output(['rustup','which','cargo'],text=True).strip()
        # Since 3f21306 the built-in edit returns a bound post_edit_lua_syntax receipt,
        # so Lua is checked without a separate lua_syntax call; Cargo covers Rust.
        # lua_syntax is not a core tool; only the post-edit receipt can cover Lua.
        for lua_check,first,status in ((False,'cargo','completed'),):
            with self.subTest(lua_check=lua_check,first=first), tempfile.TemporaryDirectory(
                prefix='hrns-tui-mixed-check-', dir='/tmp') as tmp:
                root=Path(tmp)/'workspace';root.mkdir()
                (root/'Cargo.toml').write_text('[package]\nname="mixed-check"\nversion="0.1.0"\nedition="2021"\n')
                (root/'src').mkdir()
                (root/'src/main.rs').write_text('fn main() {}\n')
                (root/'script.lua').write_text('return 1\n')
                rows=[
                    call('edit',{'path':'src/main.rs','edits':[{'old':'fn main() {}','new':'fn main() { println!("ok"); }'}]}),
                    call('edit',{'path':'script.lua','edits':[{'old':'return 1','new':'return 2'}]})]
                checks=[call('exec',argv_command([cargo,'check']))]
                rows.extend(checks)
                rows.extend([call('plan',{'finish':'Checked both sources.'})]*2)
                fixture=Path(tmp)/'fixture.json';fixture.write_text(json.dumps(rows))
                t=Terminal(root,fixture,path=str(Path(cargo).parent), extensions='+verify,+workflow')
                try:
                    t.wait('| C:')
                    t.send('Edit Rust and Lua and check both.\r')
                    t.wait('Checked both sources.',seconds=20)
                    events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
                    self.assertEqual([row['status'] for row in events if row['type']=='done'],[status])
                    t.send('/quit\r');self.assertEqual(t.finish(),0)
                finally:t.close()

    def test_builtin_patch_edits_lua_without_external_editor_in_tui(self):
        from test_native_web import call
        with tempfile.TemporaryDirectory(prefix='hrns-tui-builtin-patch-', dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            (root/'script.lua').write_text('return 1\n')
            fixture=Path(tmp)/'fixture.json'
            fixture.write_text(json.dumps([
                call('apply_patch',{'path':'script.lua',
                    'patch':'@@ -1 +1 @@\n-return 1\n+return 2\n'}),
                call('plan',{'finish':'Patched and checked Lua.'})]))
            t=Terminal(root,fixture,path='', extensions='+patch,+verify,+workflow')
            try:
                t.wait('| C:')
                t.send('Patch and check the Lua file.\r')
                t.wait('Patched and checked Lua.',seconds=15)
                events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
                self.assertEqual([row['status'] for row in events if row['type']=='done'],['completed'])
                result=next(row['result'] for row in events if row.get('type')=='tool_end'
                    and row.get('name')=='apply_patch')
                self.assertEqual(json.loads(result)['post_edit_lua_syntax']['syntax'],'valid')
                self.assertEqual((root/'script.lua').read_text(),'return 2\n')
                t.send('/quit\r');self.assertEqual(t.finish(),0)
            finally:t.close()

    def test_builtin_patch_creates_lua_without_external_editor_in_tui(self):
        from test_native_web import call
        with tempfile.TemporaryDirectory(prefix='hrns-tui-builtin-patch-create-', dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            fixture=Path(tmp)/'fixture.json'
            fixture.write_text(json.dumps([
                call('apply_patch',{'path':'created.lua','create':True,
                    'patch':'@@ -0,0 +1,1 @@\n+return 7\n'}),
                call('plan',{'finish':'Created and checked Lua.'})]))
            t=Terminal(root,fixture,path='', extensions='+patch,+verify,+workflow')
            try:
                t.wait('| C:')
                t.send('Create and check a Lua file.\r')
                t.wait('Created and checked Lua.',seconds=15)
                events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
                self.assertEqual([row['status'] for row in events if row['type']=='done'],['completed'])
                self.assertEqual((root/'created.lua').read_text(),'return 7\n')
                t.send('/quit\r');self.assertEqual(t.finish(),0)
            finally:t.close()

    def test_builtin_patch_keeps_invalid_lua_and_reports_partial_in_tui(self):
        from test_native_web import call
        with tempfile.TemporaryDirectory(prefix='hrns-tui-builtin-patch-invalid-', dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            (root/'script.lua').write_text('return 1\n')
            fixture=Path(tmp)/'fixture.json'
            fixture.write_text(json.dumps([
                call('apply_patch',{'path':'script.lua',
                    'patch':'@@ -1 +1 @@\n-return 1\n+return (\n'}),
                call('plan',{'finish':'Patched Lua.'}),call('plan',{'finish':'Patched Lua.'})]))
            t=Terminal(root,fixture,path='', extensions='+patch,+verify,+workflow')
            try:
                t.wait('| C:')
                t.send('Patch the Lua file.\r')
                t.wait('Patched Lua.',seconds=15)
                events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
                self.assertEqual([row['status'] for row in events if row['type']=='done'],['partial'])
                result=next(row['result'] for row in events if row.get('type')=='tool_end'
                    and row.get('name')=='apply_patch')
                self.assertEqual(json.loads(result)['post_edit_lua_syntax']['syntax'],'invalid')
                self.assertEqual((root/'script.lua').read_text(),'return (\n')
                t.send('/quit\r');self.assertEqual(t.finish(),0)
            finally:t.close()

    def test_project_inspection_previews_named_source_in_tui(self):
        from test_native_web import call
        with tempfile.TemporaryDirectory(prefix='hrns-tui-target-preview-', dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            (root/'README.md').write_text('Project overview.\n')
            (root/'Cargo.toml').write_text('[package]\nname = "preview"\n')
            (root/'lua').mkdir()
            (root/'lua/target.lua').write_text('return 7\n')
            (root/'eval').mkdir()
            (root/'eval/test_target.py').write_text('def test_target(): pass\n')
            fixture=Path(tmp)/'fixture.json'
            fixture.write_text(json.dumps([call('inspect_project',{}),
                {'role':'assistant','content':'Located the target source.'}]))
            t=Terminal(root,fixture, extensions='+standard')
            try:
                t.wait('| C:')
                t.send('Inspect lua/target.lua.\r')
                t.wait('Located the target source.',seconds=15)
                events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
                result=next(row['result'] for row in events if row.get('type')=='tool_end'
                    and row.get('name')=='inspect_project')
                inspection=json.loads(result)
                self.assertEqual(inspection['target_source']['content'],'1: return 7\n2: ')
                self.assertEqual(inspection['related_tests'],['eval/test_target.py'])
                self.assertEqual(inspection['build_manifest']['path'],'Cargo.toml')
                self.assertIn('name = "preview"',inspection['build_manifest']['content'])
                t.send('/quit\r');self.assertEqual(t.finish(),0)
            finally:t.close()

    def test_parent_tool_discovery_in_ordinary_tui(self):
        from test_native_web import call
        with tempfile.TemporaryDirectory(prefix='hrns-tui-parent-tool-discovery-', dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            fixture=Path(tmp)/'fixture.json'
            fixture.write_text(json.dumps([call('tool_discover',{'query':'pipeline'}),
                {'role':'assistant','content':'Pipeline tools available.'}]))
            t=Terminal(root,fixture, extensions='+workflow')
            try:
                t.wait('| C:')
                t.send('Find the pipeline tools.\r')
                t.wait('Pipeline tools available.',seconds=15)
                events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
                discovered=json.loads(next(row['result'] for row in events
                    if row.get('type')=='tool_end' and row.get('name')=='tool_discover'))
                self.assertIn('run_pipeline',discovered['enabled'])
                self.assertIn('resume_pipeline',discovered['enabled'])
                t.send('/quit\r');self.assertEqual(t.finish(),0)
                self.assertTrue(json.loads(t.restored.read_text()))
            finally:t.close()

    def test_search_many_distinguishes_file_listing_from_match_limit(self):
        from test_native_web import call
        with tempfile.TemporaryDirectory(prefix='hrns-tui-search-truncation-', dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            large=root/'large';large.mkdir()
            for index in range(2100): (large/f'{index:04}.txt').write_text('')
            hits=root/'hits';hits.mkdir()
            (hits/'one.txt').write_text('needle\nneedle\nneedle\nunique\n')
            fixture=Path(tmp)/'fixture.json'
            fixture.write_text(json.dumps([call('search_many',{'queries':[
                {'query':'absent','path':'large'},
                {'query':'needle','path':'hits','max_matches':2},
                {'query':'unique','path':'hits'}]}),
                {'role':'assistant','content':'Search complete.'}]))
            terminal=Terminal(root,fixture, extensions='+standard')
            try:
                terminal.wait('| C:')
                terminal.send('Search the three scopes.\r')
                terminal.wait('Search complete.',seconds=15)
                events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
                raw=next(row['result'] for row in events if row.get('type')=='tool_end'
                    and row.get('name')=='search_many')
                rows=json.loads(raw)
                self.assertLessEqual(len(raw.encode()),16*1024)
                self.assertEqual([row['query'] for row in rows],['absent','needle','unique'])
                self.assertEqual([(row['truncated'],row['listing_truncated']) for row in rows],
                    [(True,True),(True,False),(False,False)])
                self.assertEqual([len(row['matches']) for row in rows],[0,2,1])
                terminal.send('/quit\r');self.assertEqual(terminal.finish(),0)
            finally:terminal.close()
            standard=Path(tmp)/'standard';standard.mkdir()
            (standard/'one.txt').write_text('unique\n')
            standard_fixture=Path(tmp)/'standard-fixture.json'
            standard_fixture.write_text(json.dumps([call('search',{'query':'unique'}),
                {'role':'assistant','content':'Standard search complete.'}]))
            run=subprocess.run([str(BIN),'--extensions','+standard','--root',str(standard),'--preset','standard',
                '--fixture',str(standard_fixture),'-p','Search.'],capture_output=True,
                env={'HOME':tmp,'PATH':'','TMPDIR':tmp},timeout=15)
            self.assertEqual(run.returncode,0,run.stderr)
            saved=json.loads((standard/'.hrns/main.json').read_text())
            result=json.loads(next(message['content'] for message in saved['messages']
                if message['role']=='tool'))
            self.assertIs(result['listing_truncated'],False)
            self.assertEqual(result['matches'][0]['line'],1)

    def test_project_inspection_locates_task_word_in_large_named_source(self):
        from test_native_web import call
        with tempfile.TemporaryDirectory(prefix='hrns-tui-target-hint-', dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            (root/'src').mkdir()
            source=''.join(f'fn filler_{i}() {{}}\n' for i in range(800))
            source+='fn automatic_recovery_receipt() {}\n'
            (root/'src/large.rs').write_text(source)
            fixture=Path(tmp)/'fixture.json'
            fixture.write_text(json.dumps([call('inspect_project',{}),
                {'role':'assistant','content':'Located the recovery function.'}]))
            t=Terminal(root,fixture, extensions='+standard')
            try:
                t.wait('| C:')
                t.send('In src/large.rs, improve the automatic recovery receipt.\r')
                t.wait('Located the recovery function.',seconds=15)
                events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
                inspection=json.loads(next(row['result'] for row in events
                    if row.get('type')=='tool_end' and row.get('name')=='inspect_project'))
                self.assertEqual(inspection['target_source']['path'],'src/large.rs')
                self.assertEqual(inspection['target_matches']['query'],'automatic')
                self.assertEqual(inspection['target_matches']['matches'][0]['line'],801)
                self.assertIn('automatic_recovery_receipt',
                    inspection['target_matches']['matches'][0]['text'])
                t.send('/quit\r');self.assertEqual(t.finish(),0)
            finally:t.close()

    def test_project_inspection_prefers_later_named_symbol_over_early_prose_match(self):
        from test_native_web import call
        with tempfile.TemporaryDirectory(prefix='hrns-tui-later-symbol-', dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            (root/'src').mkdir()
            source=''.join(f'fn filler_{line}() {{}}\n' for line in range(1,500))
            source+='fn relative() {}\n'
            source+=''.join(f'fn filler_{line}() {{}}\n' for line in range(501,801))
            source+='fn open_location() {}\n'
            (root/'src/large.rs').write_text(source)
            fixture=Path(tmp)/'fixture.json'
            fixture.write_text(json.dumps([call('inspect_project',{}),
                {'role':'assistant','content':'Located the precise symbol.'}]))
            t=Terminal(root,fixture, extensions='+standard')
            try:
                t.wait('| C:')
                t.send('In src/large.rs, fix the Full TUI command for a valid relative filename containing a colon. '
                    'Preserve line-number jumps, confined file access, invalid numeric suffix rejection, and terminal restoration. '
                    'Focus on open_location and its direct tests.\r')
                t.wait('Located the precise symbol.',seconds=15)
                events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
                inspection=json.loads(next(row['result'] for row in events
                    if row.get('type')=='tool_end' and row.get('name')=='inspect_project'))
                self.assertEqual(inspection['target_matches']['query'],'fn open_location(')
                self.assertEqual(inspection['target_matches']['matches'][0]['line'],801)
                t.send('/quit\r');self.assertEqual(t.finish(),0)
            finally:t.close()

    def test_project_inspection_locates_short_method_after_named_source(self):
        from test_native_web import call
        with tempfile.TemporaryDirectory(prefix='hrns-tui-short-method-', dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            (root/'src').mkdir()
            source=''.join(f'fn filler_{line}() {{}}\n' for line in range(1,801))
            source+='impl FilePager { fn find(&self) {} }\n'
            (root/'src/large.rs').write_text(source)
            fixture=Path(tmp)/'fixture.json'
            fixture.write_text(json.dumps([call('inspect_project',{}),
                {'role':'assistant','content':'Located the method.'}]))
            t=Terminal(root,fixture, extensions='+standard')
            try:
                t.wait('| C:')
                t.send('Improve src/large.rs. The relevant method is FilePager::find; '
                    'keep the bounded source search.\r')
                t.wait('Located the method.',seconds=15)
                events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
                inspection=json.loads(next(row['result'] for row in events
                    if row.get('type')=='tool_end' and row.get('name')=='inspect_project'))
                self.assertEqual(inspection['target_matches']['query'],'fn find(')
                self.assertEqual(inspection['target_matches']['matches'][0]['line'],801)
                context=inspection['target_matches']['context']
                self.assertEqual(context['path'],'src/large.rs')
                self.assertIn('801: impl FilePager { fn find(&self) {} }',context['content'])
                self.assertEqual(len(context['sha256']),64)
                t.send('/quit\r');self.assertEqual(t.finish(),0)
            finally:t.close()

    def test_project_inspection_locates_symbol_before_named_source(self):
        from test_native_web import call
        with tempfile.TemporaryDirectory(prefix='hrns-tui-before-path-hint-', dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            (root/'lua').mkdir()
            (root/'README.md').write_text('overview\n'*600)
            (root/'lua/tools.lua').write_text(''.join(f'local filler_{line} = {line}\n'
                for line in range(1,801))+'function read_many() end\n')
            fixture=Path(tmp)/'fixture.json'
            fixture.write_text(json.dumps([call('inspect_project',{}),
                {'role':'assistant','content':'Located named symbol.'}]))
            t=Terminal(root,fixture, extensions='+standard')
            try:
                t.wait('| C:')
                t.send('Improve Full read_many in lua/tools.lua for duplicate ranges.\r')
                t.wait('Located named symbol.',seconds=15)
                events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
                raw=next(row['result'] for row in events if row.get('type')=='tool_end'
                    and row.get('name')=='inspect_project')
                self.assertLessEqual(len(raw.encode()),16*1024)
                result=json.loads(raw)
                self.assertEqual(result['target_source']['path'],'lua/tools.lua')
                self.assertEqual(result['target_matches']['query'],'read_many')
                self.assertEqual(result['target_matches']['matches'][0]['line'],801)
                t.send('/quit\r');self.assertEqual(t.finish(),0)
            finally:t.close()

    def test_project_inspection_locates_short_tool_name_before_lua_path(self):
        from test_native_web import call
        with tempfile.TemporaryDirectory(prefix='hrns-tui-short-symbol-hint-', dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            (root/'lua').mkdir()
            (root/'lua/tools.lua').write_text(''.join(
                ('local optional_decoy = true\n' if line==500 else f'local filler_{line} = {line}\n')
                for line in range(1,801))+'h.tool { name = "edit" }\n')
            fixture=Path(tmp)/'fixture.json'
            fixture.write_text(json.dumps([call('inspect_project',{}),
                {'role':'assistant','content':'Located the edit tool.'}]))
            t=Terminal(root,fixture, extensions='+standard')
            try:
                t.wait('| C:')
                t.send('Improve Full edit in lua/tools.lua: accept an optional receipt.\r')
                t.wait('Located the edit tool.',seconds=15)
                events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
                raw=next(row['result'] for row in events if row.get('type')=='tool_end'
                    and row.get('name')=='inspect_project')
                self.assertLessEqual(len(raw.encode()),16*1024)
                hint=json.loads(raw)['target_matches']
                self.assertEqual(hint['query'],'name = "edit"')
                self.assertEqual(hint['matches'][0]['line'],801)
                t.send('/quit\r');self.assertEqual(t.finish(),0)
            finally:t.close()

    def test_compact_during_worker_waits_for_saved_answer(self):
        with tempfile.TemporaryDirectory(dir='/tmp') as tmp:
            base = Path(tmp)
            root = base / 'workspace'
            root.mkdir()
            fixture = base / 'fixture.json'
            fixture.write_text(json.dumps([
                {'role': 'assistant', 'tool_calls': [{'id': 'slow', 'type': 'function',
                    'function': {'name': 'exec', 'arguments': json.dumps(argv_command(['/bin/sleep', '2']))}}]},
                {'role': 'assistant', 'content': 'Finished before compact.'}]))
            terminal = Terminal(root, fixture, home=base)
            try:
                terminal.wait('| C:')
                terminal.send('Remember the invoice.\r')
                terminal.wait('▶ exec')
                fixture.write_text(json.dumps([{'role': 'assistant', 'content': 'Invoice handoff.'}]))
                terminal.send('/compact\r')
                terminal.wait('現在の作業が完了したら会話を圧縮します')
                terminal.wait('Finished before compact.')
                terminal.wait('会話を圧縮しました')
                terminal.send('/quit\r')
                self.assertEqual(terminal.finish(), 0)
            finally:
                terminal.close()
            messages = json.loads((root / '.hrns/main.json').read_text())['messages']
            self.assertIn('Invoice handoff.', messages[1]['content'])

    def test_project_inspection_matches_each_long_source_near_its_filename(self):
        from test_native_web import call
        with tempfile.TemporaryDirectory(prefix='hrns-tui-two-source-hints-', dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            (root/'README.md').write_text('overview and usage\n' * 600)
            (root/'Cargo.toml').write_text('[package]\nname = "two-source-hints"\n')
            (root/'src').mkdir()
            filler=''.join(f'fn filler_{i}() {{}}\n' for i in range(800))
            (root/'src/first.rs').write_text(filler+'fn automatic_recovery() {}\n')
            (root/'src/second.rs').write_text(filler+'fn automatic_decoy() {}\nfn transactional_receipt() {}\n')
            fixture=Path(tmp)/'fixture.json'
            fixture.write_text(json.dumps([call('inspect_project',{}),
                {'role':'assistant','content':'Located both hints.'}]))
            t=Terminal(root,fixture, extensions='+standard')
            try:
                t.wait('| C:')
                t.send('In src/first.rs improve automatic recovery; in src/second.rs improve transactional receipt.\r')
                t.wait('Located both hints.',seconds=15)
                events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
                result=next(row['result'] for row in events if row.get('type')=='tool_end'
                    and row.get('name')=='inspect_project')
                inspection=json.loads(result)
                self.assertLessEqual(len(result.encode()),16*1024)
                self.assertIn('build_manifest', inspection)
                self.assertFalse(inspection['readme']['eof'])
                for field,path in [('target_source','src/first.rs'),('additional_source','src/second.rs')]:
                    self.assertEqual(inspection[field]['path'],path)
                    self.assertIn('fn filler_0()',inspection[field]['content'])
                    self.assertIsInstance(inspection[field]['next_line'],int)
                for field,query,line in [('target_matches','automatic',801),
                                         ('additional_matches','transactional',802)]:
                    hint=inspection[field]
                    self.assertEqual(hint['query'],query)
                    self.assertGreater(len(hint['matches']),0)
                    self.assertLessEqual(len(hint['matches']),4)
                    self.assertEqual(hint['matches'][0]['line'],line)
                    self.assertIn(query,hint['matches'][0]['text'])
                t.send('/quit\r');self.assertEqual(t.finish(),0)
            finally:t.close()

    def test_project_inspection_previews_two_named_sources(self):
        from test_native_web import call
        with tempfile.TemporaryDirectory(prefix='hrns-tui-two-source-preview-', dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            (root/'src').mkdir();(root/'lua').mkdir()
            (root/'src/first.rs').write_text(''.join(f'fn first_{i}() {{}}\n' for i in range(500)))
            (root/'lua/second.lua').write_text(''.join(f'local second_{i} = {i}\n' for i in range(500)))
            (root/'lua/third.lua').write_text('return 3\n')
            fixture=Path(tmp)/'fixture.json'
            fixture.write_text(json.dumps([call('inspect_project',{}),
                {'role':'assistant','content':'Located both sources.'}]))
            t=Terminal(root,fixture, extensions='+standard')
            try:
                t.wait('| C:')
                t.send('Inspect src/first.rs and lua/second.lua, then lua/third.lua.\r')
                t.wait('Located both sources.',seconds=15)
                events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
                result=next(row['result'] for row in events if row.get('type')=='tool_end'
                    and row.get('name')=='inspect_project')
                inspection=json.loads(result)
                self.assertLessEqual(len(result.encode()),16*1024)
                self.assertEqual(inspection['target_source']['path'],'src/first.rs')
                self.assertIn('fn first_0()',inspection['target_source']['content'])
                self.assertEqual(inspection['additional_source']['path'],'lua/second.lua')
                self.assertIn('local second_0',inspection['additional_source']['content'])
                self.assertNotIn('third.lua',inspection['additional_source']['content'])
                t.send('/quit\r');self.assertEqual(t.finish(),0)
            finally:t.close()

    def test_project_inspection_skips_missing_example_before_second_real_source(self):
        from test_native_web import call
        with tempfile.TemporaryDirectory(prefix='hrns-tui-real-sources-', dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            (root/'src').mkdir()
            (root/'src/target.rs').write_text('fn target() {}\n')
            (root/'src/second.rs').write_text('fn second() {}\n')
            fixture=Path(tmp)/'fixture.json'
            fixture.write_text(json.dumps([call('inspect_project',{}),
                {'role':'assistant','content':'Inspected existing sources.'}]))
            t=Terminal(root,fixture, extensions='+standard')
            try:
                t.wait('| C:')
                t.send('Inspect src/target.rs; src/missing.rs is only an example. Also check src/second.rs.\r')
                t.wait('Inspected existing sources.',seconds=15)
                events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
                inspection=json.loads(next(row['result'] for row in events
                    if row.get('type')=='tool_end' and row.get('name')=='inspect_project'))
                self.assertEqual(inspection['target_source']['path'],'src/target.rs')
                self.assertEqual(inspection['additional_source']['path'],'src/second.rs')
                self.assertEqual(inspection['named_source_unavailable'],['src/missing.rs'])
                t.send('/quit\r');self.assertEqual(t.finish(),0)
            finally:t.close()

    def test_project_inspection_prioritizes_named_source_over_long_readme(self):
        from test_native_web import call
        with tempfile.TemporaryDirectory(prefix='hrns-tui-source-priority-', dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            (root/'README.md').write_text('overview\n' * 600)
            (root/'Cargo.toml').write_text('[package]\nname = "source-priority"\n')
            (root/'lua').mkdir()
            source=''.join(f'local line_{i} = {i}\n' for i in range(1,91))
            (root/'lua/target.lua').write_text(source)
            fixture=Path(tmp)/'fixture.json'
            fixture.write_text(json.dumps([call('inspect_project',{}),
                {'role':'assistant','content':'Located the whole target.'}]))
            t=Terminal(root,fixture, extensions='+standard')
            try:
                t.wait('| C:')
                t.send('Inspect lua/target.lua.\r')
                t.wait('Located the whole target.',seconds=15)
                events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
                result=next(row['result'] for row in events if row.get('type')=='tool_end'
                    and row.get('name')=='inspect_project')
                self.assertLessEqual(len(result.encode()),8192)
                inspection=json.loads(result)
                self.assertIn('90: local line_90 = 90',inspection['target_source']['content'])
                self.assertIsNone(inspection['target_source']['next_line'])
                self.assertFalse(inspection['readme']['eof'])
                t.send('/quit\r');self.assertEqual(t.finish(),0)
            finally:t.close()

    def test_ordinary_plain_first_turn_keeps_default_parent_stopped(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-plain-no-parent-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            fixture = Path(tmp) / 'fixture.json'
            fixture.write_text(json.dumps([{'role': 'assistant', 'content': 'Plain turn finished.'}]))
            t = Terminal(root, fixture)
            try:
                t.wait('| C:')
                t.send('Reply without calling tools.\r')
                t.wait('Plain turn finished.', seconds=12)
                t.wait('終了 0', seconds=12)
                processes = subprocess.check_output(['ps', '-axo', 'pid=,command='], text=True)
                self.assertFalse(any(f'--daemon {t.default_queue}' in line and 'hrns' in line
                                     for line in processes.splitlines()))
                t.send('/quit\r'); self.assertEqual(t.finish(), 0)
                self.assertTrue(json.loads(t.restored.read_text()))
            finally: t.close()

    def test_plain_exit_stops_running_command_and_restores_terminal(self):
        with tempfile.TemporaryDirectory(prefix='hrns-exit-busy-',dir='/tmp') as tmp:
            root=Path(tmp)/'work';root.mkdir();fixture=Path(tmp)/'fixture.json'
            fixture.write_text(json.dumps([{'role':'assistant','tool_calls':[{'id':'busy','type':'function',
                'function':{'name':'exec','arguments':json.dumps(argv_command(['sh','-c','echo $$ > running.pid; sleep 30']))}}]}]))
            t=Terminal(root,fixture,path=os.defpath)
            try:
                t.wait('| C:');t.send('Start a command.\r')
                deadline=time.monotonic()+10
                while not (root/'running.pid').exists():
                    if time.monotonic()>deadline:self.fail('command never started')
                    t.settle(.05)
                pid=int((root/'running.pid').read_text());t.send('exit\r');self.assertEqual(t.finish(),0)
                self.assertTrue(json.loads(t.restored.read_text()))
                with self.assertRaises(ProcessLookupError):os.kill(pid,0)
            finally:t.close()

    def test_full_tui_streams_native_executor_socket_output_before_completion(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-executor-stream-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            sock = Path(tmp) / 'executor.sock'
            fixture = Path(tmp) / 'fixture.json'
            fixture.write_text(json.dumps([{'role':'assistant','tool_calls':[{'id':'run','type':'function',
                'function':{'name':'exec','arguments':json.dumps(argv_command(['/bin/echo','hello']))}}]},
                {'role':'assistant','content':'Executor stream finished.'}]))
            config = Path(tmp) / 'config.json'
            config.write_text(json.dumps({'model':'fixture','executor_socket':str(sock)}))
            ready = threading.Event()
            observed = []

            def serve():
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
                    listener.bind(str(sock)); listener.listen(1); ready.set()
                    connection, _ = listener.accept()
                    with connection:
                        def exact(size):
                            data = b''
                            while len(data) < size:
                                part = connection.recv(size-len(data))
                                if not part: raise AssertionError('executor request ended early')
                                data += part
                            return data
                        size = struct.unpack('>I', exact(4))[0]
                        request = json.loads(exact(size))
                        observed.append(request)
                        def send(value):
                            encoded = json.dumps(value).encode()
                            connection.sendall(struct.pack('>I',len(encoded))+encoded)
                        send({'type':'output','stream':'stdout','bytes_hex':b'FIRST\n'.hex()})
                        time.sleep(1)
                        send({'type':'output','stream':'stdout','bytes_hex':b'SECOND\n'.hex()})
                        send({'type':'result','result':{'stdout':'FIRST\nSECOND\n','stderr':'',
                            'exit_code':0,'timed_out':False,'truncated':False,'cleanup_confirmed':True}})

            server = threading.Thread(target=serve, daemon=True); server.start()
            self.assertTrue(ready.wait(3))
            t = Terminal(root, fixture, ('--config', str(config)))
            try:
                t.wait('| C:'); t.send('Run the command.\r')
                t.wait('FIRST', seconds=8)
                self.assertNotIn(b'SECOND', t.data)
                t.wait('Executor stream finished.', seconds=8)
                t.wait('終了 0')
                t.send('/quit\r'); self.assertEqual(t.finish(), 0)
                self.assertEqual(len(observed),1)
                self.assertIs(observed[0]['stream'],True)
                self.assertTrue(json.loads(t.restored.read_text()))
            finally:
                t.close()
                server.join(3)

    def test_tool_result_detail_survives_session_restart(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-tool-history-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            fixture = Path(tmp) / 'fixture.json'
            fixture.write_text(json.dumps([{'role': 'assistant', 'tool_calls': [{
                'id': 'listed-output', 'type': 'function', 'function': {'name': 'exec',
                    'arguments': json.dumps(argv_command(['/bin/sh', '-c', "printf 'FIRST\\nSECOND\\n'"]))}}]},
                {'role': 'assistant', 'content': 'Output checked.'}]))
            first = Terminal(root, fixture)
            try:
                first.wait('| C:'); first.send('Run the command.\r')
                first.wait('Output checked.'); first.wait('終了 0')
                first.send('/quit\r'); self.assertEqual(first.finish(), 0)
            finally: first.close()
            second = Terminal(root, fixture)
            try:
                second.wait('| C:')
                mark = len(second.data)
                second.send('/tools\r'); second.wait('ツール履歴', mark)
                second.wait('exec', mark)
                mark = len(second.data)
                second.send('\r'); second.wait('状態: 完了', mark)
                second.wait('SECOND', mark)
                mark = len(second.data)
                second.send('\x1b'); second.wait('ツール履歴', mark)
                mark = len(second.data)
                second.send('\x1b'); second.wait('| C:', mark)
                time.sleep(.15)
                second.send('/quit\r'); self.assertEqual(second.finish(), 0)
            finally: second.close()

    def test_session_picker_restores_previous_conversation(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-sessions-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            fixture = Path(tmp) / 'fixture.json'
            fixture.write_text(json.dumps([{'role': 'assistant', 'content': 'First session answer.'}]))
            t = Terminal(root, fixture)
            try:
                t.wait('| C:')
                t.send('Remember this in main.\r'); t.wait('First session answer.')
                t.wait('終了 0')
                t.send('/session second\r'); t.wait('second')
                mark=len(t.data);t.send('A second conversation.\r');t.wait('First session answer.',mark);t.wait('終了 0',mark)
                t.send('/sessions\r'); t.wait('セッション')
                t.wait('❯ second  (現在)')
                mark = len(t.data)
                t.send('\x1b[A\r')
                t.wait('Remember this in main.', mark)
                self.assertIn('main', t.data[mark:].decode(errors='replace'))
                t.send('/quit\r'); self.assertEqual(t.finish(), 0)
            finally: t.close()

    def test_ctrl_j_inserts_newline_without_submitting(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-ctrl-j-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            fixture = Path(tmp) / 'fixture.json'
            fixture.write_text(json.dumps([{'role': 'assistant', 'content': 'newline received'}]))
            t = Terminal(root, fixture)
            try:
                t.wait('| C:')
                t.send('first\x0asecond\r')
                t.wait('newline received'); t.wait('終了 0')
                events = [json.loads(line) for line in (root / '.hrns/main.jsonl').read_text().splitlines()]
                self.assertTrue(any(event.get('type') == 'user' and event.get('text') == 'first\nsecond'
                                    for event in events), events)
                t.send('/quit\r'); self.assertEqual(t.finish(), 0)
            finally: t.close()

    def test_headless_json_command_preview_preserves_existing_final_result_bound(self):
        with tempfile.TemporaryDirectory(prefix='hrns-command-stream-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            fixture = Path(tmp) / 'fixture.json'
            fixture.write_text(json.dumps([{'role': 'assistant', 'tool_calls': [{
                'id': 'large-command', 'type': 'function', 'function': {'name': 'exec',
                    'arguments': json.dumps(argv_command(['/bin/sh', '-c', "printf '%060000d' 0"]))}}]},
                {'role': 'assistant', 'content': 'Large command returned.'}]))
            result = subprocess.run([str(BIN), '--preset', 'full', '--root', str(root),
                '--fixture', str(fixture), '-p', '--json', 'Run the command.'],
                env={'PATH': '', 'HOME': tmp}, capture_output=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stderr)
            events = [row['event'] for line in result.stdout.splitlines()
                      if (row := json.loads(line)).get('event') is not None]
            previews = [event['text'] for event in events if event.get('type') == 'tool_output']
            self.assertLessEqual(sum(len(text.encode()) for text in previews), 16 * 1024)
            self.assertEqual(sum(event.get('type') == 'tool_output_limit' for event in events), 1)
            receipts = [event['result'] for event in events if event.get('type') == 'tool_end'
                        and event.get('name') == 'exec']
            self.assertEqual(len(receipts), 1)
            # Full's final tool result bound scales with context, 16-48 KiB, since bc2d3cb0.
            self.assertGreaterEqual(len(receipts[0]), 16000)
            self.assertLessEqual(len(receipts[0]), 48 * 1024)
            self.assertIn('result_read id=', receipts[0])

    def test_long_command_preview_stays_compact_and_tool_detail_retains_tail(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-compact-stream-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            fixture = Path(tmp) / 'fixture.json'
            # Pauses keep the preview on screen: a finished call replaces it.
            script = ('i=0; while [ $i -lt 300 ]; do printf "line%03d\\n" "$i"; '
                      'i=$((i+1)); done; /bin/sleep 1; printf "second\\n"; /bin/sleep 1; '
                      'printf "TAIL_SENTINEL\\n"')
            fixture.write_text(json.dumps([{'role':'assistant','tool_calls':[{
                'id':'long-output','type':'function','function':{'name':'exec',
                    'arguments':json.dumps(argv_command(['/bin/sh','-c',script]))}}]},
                {'role':'assistant','content':'Compact output complete.'}]))
            t = Terminal(root, fixture)
            try:
                t.wait('| C:'); t.send('Run long output.\r')
                t.wait_wrapped('詳細は /tools', seconds=8)
                t.wait('Compact output complete.', seconds=8)
                self.assertNotIn(b'TAIL_SENTINEL', t.data)
                mark = len(t.data)
                t.send('/tools\r'); t.wait('ツール履歴', mark)
                mark = len(t.data)
                t.send('\r'); t.wait('状態: 完了', mark)
                mark = len(t.data)
                t.send('\x1b[F'); t.wait('TAIL_SENTINEL', mark)
                mark = len(t.data)
                t.send('\x1b'); t.wait('ツール履歴', mark)
                mark = len(t.data)
                t.send('\x1b'); t.wait('| C:', mark)
                t.send('/quit\r'); self.assertEqual(t.finish(), 0)
                self.assertTrue(json.loads(t.restored.read_text()))
            finally: t.close()

    def test_running_turn_accepts_new_instruction_after_stopping_without_replaying_tool(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-steer-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            fixture = Path(tmp) / 'fixture.json'
            fixture.write_text(json.dumps([{'role': 'assistant', 'tool_calls': [{
                'id': 'first-command', 'type': 'function', 'function': {'name': 'exec',
                    'arguments': json.dumps(argv_command(['/bin/sh', '-c', 'printf once >> starts; /bin/sleep 10']))}}]}]))
            t = Terminal(root, fixture)
            try:
                t.wait('| C:'); t.send('Start the first command.\r')
                t.wait('▶ exec')
                deadline = time.monotonic() + 5
                while not (root / 'starts').exists() and time.monotonic() < deadline: time.sleep(.02)
                self.assertEqual((root / 'starts').read_text(), 'once')
                fixture.write_text(json.dumps([{'role': 'assistant', 'content': 'The revised instruction is complete.'}]))
                t.send('Change course and report the state.\r')
                t.wait('The revised instruction is complete.', seconds=10)
                t.wait('終了 0')
                self.assertEqual((root / 'starts').read_text(), 'once')
                events = [json.loads(line) for line in (root / '.hrns/main.jsonl').read_text().splitlines()]
                users = [event['text'] for event in events if event.get('type') == 'user']
                self.assertEqual(users, ['Start the first command.', 'Change course and report the state.'])
                starts = [event for event in events if event.get('type') == 'tool_start' and event.get('name') == 'exec']
                self.assertEqual(len(starts), 1)
                self.assertIn('/bin/sleep 10', starts[0]['display'])
                self.assertNotIn('arguments', starts[0])
                t.send('/quit\r'); self.assertEqual(t.finish(), 0)
            finally: t.close()

    def test_failed_command_receipt_names_command_and_exit(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-exit-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            fixture = Path(tmp) / 'fixture.json'
            fixture.write_text(json.dumps([{'role': 'assistant', 'tool_calls': [{
                'id': 'failed-command', 'type': 'function', 'function': {
                    'name': 'exec', 'arguments': json.dumps(argv_command(['/bin/sh', '-c', 'exit 7']))}}]},
                {'role': 'assistant', 'content': 'The command failed.'}]))
            t = Terminal(root, fixture)
            try:
                t.wait('| C:'); t.send('Run the command and report its result.\r')
                t.wait('✗ exec · exit 7 · 失敗 · exit 7')
                t.wait('終了 0')
                t.send('/tools\r'); t.wait('ツール履歴')
                mark = len(t.data)
                t.send('\r'); t.wait('状態: 失敗', mark)
                mark = len(t.data)
                t.send('\x1b'); t.wait('ツール履歴', mark)
                mark = len(t.data)
                t.send('\x1b'); t.wait('| C:', mark)
                time.sleep(.15)
                t.send('/quit\r'); self.assertEqual(t.finish(), 0)
                self.assertTrue(json.loads(t.restored.read_text()))
            finally: t.close()

    def test_executor_recovery_notice_reports_unknown_without_asking(self):
        # Rendering control only; real SIGKILL/recovery is tested against Docker.
        with tempfile.TemporaryDirectory(prefix="hrns-tui-recovery-") as tmp:
            root = Path(tmp) / "workspace"
            root.mkdir()
            plugin = Path(tmp) / "notice.lua"
            plugin.write_text("host.execution_recovery={cleanup_confirmed=true,command_outcome='unknown',automatic_replay=false}")
            fixture = Path(tmp) / "fixture.json"
            fixture.write_text(json.dumps([{"role":"assistant","content":"recovery observed"}]))
            t = Terminal(root, fixture, ("--plugin", str(plugin), "inspect recovery"))
            try:
                t.wait("中断した工程のコンテナーを回収しました")
                t.wait("実行結果は不明です")
                t.wait("終了 0")
                t.send("/quit\r")
                self.assertEqual(t.finish(), 0)
            finally:
                t.close()

    def test_operator_flow_is_forwarded_to_native_worker(self):
        with tempfile.TemporaryDirectory(prefix="hrns-tui-flow-") as tmp:
            root = Path(tmp) / "workspace"
            root.mkdir()
            definition = {"version": 1, "start": "work", "states": {
                "work": {"tools": ["write"], "note": "Preserve ]==] 日本語"}
            }, "transitions": []}
            flow = Path(tmp) / "flow.json"
            flow.write_text(json.dumps(definition))
            t = Terminal(root, ROOT / "examples/offline.json", ("--flow", str(flow), "実行"), extensions='+flow')
            try:
                t.wait("終了 0")
                self.assertEqual((root / "hello.txt").read_text(), "Hello from hrns.\n")
                events = [json.loads(line) for line in (root / ".hrns/main.jsonl").read_text().splitlines()]
                self.assertTrue(any(e.get("type") == "flow_definition" and e["flow"] == definition for e in events))
                t.send("/quit\r")
                self.assertEqual(t.finish(), 0)
                self.assertTrue(json.loads(t.restored.read_text()))
            finally:
                t.close()

    def test_ordinary_start_write_followup_and_restore_terminal(self):
        with tempfile.TemporaryDirectory(prefix="hrns-tui-test-") as tmp:
            root = Path(tmp) / "workspace"
            root.mkdir()
            t = Terminal(root, ROOT / "examples/offline.json")
            try:
                t.wait("| C:")
                t.send("動作確認\r")
                mark = t.wait("終了 0")
                self.assertEqual((root / "hello.txt").read_text(), "Hello from hrns.\n")
                t.send("追加の指示\r")
                t.wait("実行中", mark)
                t.wait("終了 0", mark)
                t.send("/quit\r")
                self.assertEqual(t.finish(), 0)
                self.assertTrue(json.loads(t.restored.read_text()))
                events = [json.loads(line) for line in (root / ".hrns/main.jsonl").read_text().splitlines()]
                self.assertTrue(any(e.get("event", e).get("text") == "追加の指示" for e in events))
                write_starts = [e for e in events if e.get('type') == 'tool_start' and e.get('name') == 'write']
                self.assertTrue(write_starts)
                self.assertEqual(write_starts[0]['display'], 'hello.txt')
                self.assertNotIn('arguments', write_starts[0])
            finally:
                t.close()
            t = Terminal(root, ROOT / "examples/offline.json")
            try:
                t.wait("追加の指示")
                t.wait("✓ write · hello.txt")
                t.send("/quit\r")
                self.assertEqual(t.finish(), 0)
                self.assertTrue(json.loads(t.restored.read_text()))
            finally:
                t.close()
