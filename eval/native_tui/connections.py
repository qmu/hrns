"""Offline terminal tests for connections."""
import http.server
import json
import os
from pathlib import Path
import select
import signal
import socket
import struct
import subprocess
import tempfile
import time
import threading
import unittest
from .driver import BIN, ROOT, Terminal


class ConnectionsTests(unittest.TestCase):
    def test_headless_ask_policy_blocks_without_second_model_request(self):
        from test_native_web import call
        with tempfile.TemporaryDirectory(prefix='hrns-policy-headless-',dir='/tmp') as tmp:
            base=Path(tmp);root=base/'workspace';root.mkdir();outside=base/'outside.txt'
            fixture=base/'fixture.json'
            fixture.write_text(json.dumps([
                call('exec',{'command':f'printf bad > {outside}',
                    'escalate':True,'reason':'Write outside the workspace'}),
                call('plan',{'finish':'This must not be reached.'})]))
            run=subprocess.run([str(BIN),'--extensions','+workflow','-p','--json','--root',str(root),'--fixture',str(fixture),
                '--access','full','--policy','ask_when_needed','--','Try outside write.'],
                capture_output=True,env={'PATH':'','HOME':str(base),'TMPDIR':str(base)},timeout=5)
            self.assertEqual(run.returncode,1,(run.stderr+run.stdout)[-3000:].decode(errors='replace'))
            self.assertFalse(outside.exists())
            events=[json.loads(line).get('event',json.loads(line)) for line in run.stdout.splitlines()]
            self.assertEqual(sum(row.get('type')=='turn_start' for row in events),1)
            outcome=next(row for row in events if row.get('type')=='agent_outcome')
            self.assertEqual((outcome['status'],outcome['reason']),('blocked','approval_required'))
            done=next(row for row in events if row.get('type')=='done')
            self.assertEqual((done['status'],done['reason_code']),('blocked','approval_required'))

    def test_token_budget_exit_reason_survives_reopen_without_stderr(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-budget-exit-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            config = Path(tmp) / 'config.json'
            config.write_text(json.dumps({'max_total_tokens': 1, 'max_requests': 4}))
            fixture = Path(tmp) / 'fixture.json'
            fixture.write_text(json.dumps([{'role': 'assistant', 'tool_calls': [{
                'id': 'inspect', 'type': 'function', 'function': {'name': 'list',
                    'arguments': json.dumps({'path': '.'})}}]}]))
            first = Terminal(root, fixture, ('--config', str(config)))
            try:
                first.wait('| C:')
                first.send('Inspect the workspace.\r')
                first.wait_wrapped('Model token budget exhausted. Work is incomplete or unverified', seconds=12)
                first.send('/quit\r')
                self.assertEqual(first.finish(), 0)
                self.assertTrue(json.loads(first.restored.read_text()))
            finally:
                first.close()
            events = [json.loads(line) for line in (root / '.hrns/main.jsonl').read_text().splitlines()]
            # The nonzero process exit and the durable partial result are both observable.
            exits = [event for event in events if event.get('type') == 'tui_worker_exit']
            self.assertEqual(len(exits), 1)
            self.assertEqual(exits[0]['exit_code'], 1)
            self.assertTrue(exits[0]['final_event'])
            self.assertEqual(exits[0]['final_status'], 'partial')
            self.assertFalse(exits[0]['interrupted'])
            self.assertNotIn('stderr', exits[0])
            done = [event for event in events if event.get('type') == 'done']
            self.assertEqual([(event['status'], event['source']) for event in done], [('partial', 'budget')])
            self.assertNotIn('stderr', done[0])
            reopened = Terminal(root, fixture)
            try:
                reopened.wait_wrapped('Model token budget exhausted. Work is incomplete or unverified', seconds=8)
                reopened.wait_wrapped('一部完了')
                reopened.send('/quit\r')
                self.assertEqual(reopened.finish(), 0)
                self.assertTrue(json.loads(reopened.restored.read_text()))
            finally:
                reopened.close()

    def test_broker_budget_stop_saves_partial_tui_result_without_model_request(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-broker-budget-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            endpoint = Path(tmp) / 'budget.sock'
            listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            listener.bind(str(endpoint)); listener.listen(4); listener.settimeout(.2)
            stop = threading.Event(); grant = threading.Event(); requests = []; errors = []
            def serve():
                while not stop.is_set():
                    try: connection, _ = listener.accept()
                    except socket.timeout: continue
                    try:
                        with connection:
                            connection.settimeout(2)
                            def exact(size):
                                data = b''
                                while len(data) < size:
                                    part = connection.recv(size-len(data))
                                    if not part: raise RuntimeError('broker request truncated')
                                    data += part
                                return data
                            size = struct.unpack('>I', exact(4))[0]
                            request = json.loads(exact(size))
                            requests.append(request)
                            reply = json.dumps({'hrns_control':'budget_status',
                                'requests_remaining':1 if grant.is_set() else 0,
                                'token_threshold_remaining':10000 if grant.is_set() else 0,
                                'estimated_total_tokens':False}).encode()
                            connection.sendall(struct.pack('>I',len(reply))+reply)
                    except Exception as error: errors.append(str(error))
            thread = threading.Thread(target=serve, daemon=True); thread.start()
            self.addCleanup(lambda: (stop.set(), thread.join(timeout=3), listener.close()))
            config = Path(tmp) / 'config.json'
            config.write_text(json.dumps({'broker_socket':str(endpoint)}))
            fixture = Path(tmp) / 'fixture.json'
            fixture.write_text(json.dumps([{'role':'assistant','content':'Recovered after budget.'}]))
            terminal = Terminal(root, fixture, ('--config', str(config)))
            try:
                terminal.wait('| C:')
                terminal.send('Do the task.\r')
                terminal.wait('一部完了', seconds=12)
                events = [json.loads(line) for line in (root / '.hrns/main.jsonl').read_text().splitlines()]
                done = [event for event in events if event.get('type') == 'done']
                self.assertEqual(len(done), 1)
                self.assertEqual(done[0]['status'], 'partial')
                self.assertEqual(done[0]['source'], 'budget')
                self.assertTrue(requests)
                self.assertEqual(errors, [])
                self.assertTrue(all(request == {'hrns_control':'budget_status'} for request in requests))
                terminal.send('/quit\r'); self.assertEqual(terminal.finish(), 0)
                self.assertTrue(json.loads(terminal.restored.read_text()))
            finally:
                terminal.close()
            grant.set()
            reopened = Terminal(root, fixture, ('--config', str(config)))
            try:
                reopened.wait('一部完了', seconds=8)
                mark = len(reopened.data)
                reopened.send('Continue the existing task.\r')
                reopened.wait('Recovered after budget.', start=mark, seconds=12)
                reopened.wait('終了 0', start=mark, seconds=12)
                events = [json.loads(line) for line in (root / '.hrns/main.jsonl').read_text().splitlines()]
                done = [event for event in events if event.get('type') == 'done']
                self.assertEqual([event['status'] for event in done], ['partial','answered'])
                self.assertEqual(errors, [])
                self.assertTrue(all(request == {'hrns_control':'budget_status'} for request in requests))
                reopened.send('/quit\r'); self.assertEqual(reopened.finish(), 0)
                self.assertTrue(json.loads(reopened.restored.read_text()))
            finally:
                reopened.close(); stop.set(); thread.join(timeout=3); listener.close()

    def test_broker_refusal_mid_request_saves_partial_tui_result(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-broker-refusal-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            endpoint = Path(tmp) / 'budget.sock'
            listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            listener.bind(str(endpoint)); listener.listen(4); listener.settimeout(.2)
            stop = threading.Event(); requests = []; errors = []
            def serve():
                while not stop.is_set():
                    try: connection, _ = listener.accept()
                    except socket.timeout: continue
                    try:
                        with connection:
                            connection.settimeout(2)
                            def exact(size):
                                data = b''
                                while len(data) < size:
                                    part = connection.recv(size-len(data))
                                    if not part: raise RuntimeError('broker request truncated')
                                    data += part
                                return data
                            size = struct.unpack('>I', exact(4))[0]
                            request = json.loads(exact(size)); requests.append(request)
                            reply = ({'hrns_control':'budget_status','requests_remaining':4,
                                'token_threshold_remaining':50000,'estimated_total_tokens':False}
                                if request.get('hrns_control') == 'budget_status' else
                                {'error':{'kind':'budget','message':'synthetic admission refusal',
                                    'retryable':False}})
                            body = json.dumps(reply).encode()
                            connection.sendall(struct.pack('>I',len(body))+body)
                    except Exception as error: errors.append(str(error))
            thread = threading.Thread(target=serve, daemon=True); thread.start()
            self.addCleanup(lambda: (stop.set(), thread.join(timeout=3), listener.close()))
            config = Path(tmp) / 'config.json'
            config.write_text(json.dumps({'broker_socket':str(endpoint),'model':'socket-test',
                'max_total_tokens':70000}))
            terminal = Terminal(root, None, ('--config', str(config)))
            try:
                terminal.wait('| C:')
                terminal.send('Edit source.\r')
                terminal.wait('一部完了', seconds=12)
                events = [json.loads(line) for line in (root / '.hrns/main.jsonl').read_text().splitlines()]
                done = [event for event in events if event.get('type') == 'done']
                self.assertEqual([(event['status'],event['source']) for event in done], [('partial','budget')])
                self.assertEqual(sum(request.get('hrns_control')!='budget_status' for request in requests),1)
                self.assertEqual(errors, [])
                self.assertNotIn(b'synthetic admission refusal',terminal.data)
                terminal.send('/quit\r'); self.assertEqual(terminal.finish(), 0)
                self.assertTrue(json.loads(terminal.restored.read_text()))
            finally:
                terminal.close(); stop.set(); thread.join(timeout=3); listener.close()

    def test_usage_pause_saves_partial_report_without_traceback_or_automatic_resume(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-usage-pause-', dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            fixture=Path(tmp)/'fixture.json'
            fixture.write_text(json.dumps([{'role':'assistant','tool_calls':[{'id':'save','type':'function',
                'function':{'name':'write','arguments':json.dumps({'path':'retained.txt','content':'retained'})}}]},
                {'error':{'kind':'usage_limit','message':'synthetic-secret-canary','retryable':True,'rate_limited':True}},
                {'role':'assistant','content':'MUST NOT RUN'}]))
            terminal=Terminal(root,fixture)
            try:
                terminal.wait('| C:');terminal.send('Write then verify.\r')
                terminal.wait_wrapped('この接続は現在利用できません');terminal.send('\x1b')
                terminal.wait('作業プロセスが終了',seconds=12)
                terminal.wait_wrapped('自動再試行は行っていません')
                terminal.wait_wrapped('一部完了の記録は保存済み')
                self.assertNotIn(b'stack traceback',terminal.data)
                self.assertNotIn(b'canary',terminal.data)
                self.assertNotIn(b'MUST NOT RUN',terminal.data)
                terminal.send('/quit\r');self.assertEqual(terminal.finish(),0)
                self.assertTrue(json.loads(terminal.restored.read_text()))
            finally:terminal.close()
            self.assertEqual((root/'retained.txt').read_text(),'retained')
            events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
            done=[e for e in events if e.get('type')=='done']
            self.assertEqual([(e['status'],e['reason_code']) for e in done],[('partial','provider_usage_limit')])
            exits=[e for e in events if e.get('type')=='tui_worker_exit']
            self.assertEqual(exits[-1]['reason_code'],'provider_usage_limit')
            self.assertEqual(exits[-1]['final_status'],'partial')
            reopened=Terminal(root,fixture)
            try:
                reopened.wait_wrapped('自動再試行は行っていません')
                reopened.settle(0.4)
                reopened.send('/quit\r');self.assertEqual(reopened.finish(),0)
            finally:reopened.close()
            after=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
            self.assertEqual(sum(e.get('type')=='done' for e in after),1)
            self.assertEqual(sum(e.get('type')=='run_start' for e in after),sum(e.get('type')=='run_start' for e in events))

    def test_normal_comment_continues_after_usage_error_and_removed_commands_do_not_run(self):
        with tempfile.TemporaryDirectory(prefix='hrns-chat-normal-',dir='/tmp') as tmp:
            root=Path(tmp)/'work';root.mkdir();fixture=Path(tmp)/'fixture.json'
            fixture.write_text(json.dumps([{'error':{'kind':'usage_limit','retryable':False}}]))
            t=Terminal(root,fixture)
            try:
                t.wait('| C:');t.send('hello\r');t.wait_wrapped('この接続は現在利用できません')
                fixture.write_text(json.dumps([{'role':'assistant','content':'CONVERSATION_CONTINUED'}]))
                mark=len(t.data);t.send('普通の追加コメント\r');t.wait('CONVERSATION_CONTINUED',start=mark,seconds=12);t.wait('終了 0',start=mark)
                mark=len(t.data);t.send('/diff\r');t.wait('というコマンドはありません',start=mark)
                mark=len(t.data);t.send('/continue\r');t.wait('というコマンドはありません',start=mark)
                t.send('/quit\r');self.assertEqual(t.finish(),0)
            finally:t.close()
            rows=[json.loads(l) for l in (root/'.hrns/main.jsonl').read_text().splitlines()]
            users=[r['text'] for r in rows if r.get('type')=='user']
            self.assertEqual(users,['hello','普通の追加コメント'])
            self.assertEqual(sum(r.get('type')=='run_start' for r in rows),2)

    def test_local_usage_pause_attempts_normal_request_without_manual_clear(self):
        with tempfile.TemporaryDirectory(prefix='hrns-auto-probe-',dir='/tmp') as tmp:
            base=Path(tmp);root=base/'work';root.mkdir();home=base/'home';home.mkdir()
            auth=home/'.local/share/hrns-control/auth';auth.mkdir(parents=True,mode=0o700)
            pause=auth/'inference-pause.json';pause.write_text('{"paused":true}');pause.chmod(0o600)
            t=Terminal(root,None,('--queue',str(base/'queue'),'--no-queue-autostart'),home=home)
            try:
                t.wait('| C:');t.send('hello\r');t.wait('作業プロセスが終了',seconds=15)
                self.assertTrue(json.loads(pause.read_text())['paused'])
                self.assertNotIn('利用可能と確認済み',t.screen())
                self.assertFalse((auth/'account.json').exists())
                claims=list(home.rglob('usage-probe.json'))
                self.assertEqual(len(claims),1)
                self.assertEqual(json.loads(claims[0].read_text()),{'attempted':True})
                t.send('exit\r');self.assertEqual(t.finish(),0)
            finally:t.close()

    def test_usage_error_offers_actual_accounts_and_continues_with_selected_account(self):
        with tempfile.TemporaryDirectory(prefix='hrns-account-recovery-',dir='/tmp') as tmp:
            base=Path(tmp);root=base/'work';root.mkdir();home=base/'home';home.mkdir();fixture=base/'fixture.json'
            fixture.write_text(json.dumps([{'error':{'kind':'usage_limit','retryable':False}}]))
            auth=home/'.local/share/hrns-control/auth';auth.mkdir(parents=True,mode=0o700)
            ids=['1'*32,'2'*32]
            def private(path,value):path.write_text(json.dumps(value));path.chmod(0o600)
            private(auth/'connections.json',ids);private(auth/'selected-connection.json',dict(id=ids[0],model='gpt-test'))
            (home/'.local/share/hrns-control/connections').mkdir(mode=0o700)
            profiles=[]
            for index,identifier in enumerate(ids):
                profile=home/'.local/share/hrns-control/connections'/identifier;profile.mkdir(parents=True,mode=0o700)
                private(profile/'account.json',dict(subject=identifier,display_name=f'account-{index}@example.invalid',access_token='DO_NOT_DISPLAY_SECRET'))
                private(profile/'inference-pause.json',dict(paused=index==0));profiles.append(profile)
            config=base/'config.json';config.write_text(json.dumps(dict(model='gpt-test')))
            t=Terminal(root,fixture,('--config',str(config)),home=home)
            try:
                t.wait('| C:');t.send('hello\r');t.wait_wrapped('この接続は現在利用できません')
                t.wait_wrapped('接続アカウントを切り替える・接続し直す')
                fixture.write_text(json.dumps([{'role':'assistant','content':'ACCOUNT_CONTINUED'}]))
                t.send('\r');t.wait('接続アカウント');t.wait('account-0@example.invalid');t.wait('account-1@example.invalid')
                self.assertNotIn(b'DO_NOT_DISPLAY_SECRET',t.data)
                self.assertNotIn('claude-opus-5-5',t.screen())
                t.send('\x1b[B');t.send('\r');t.wait('ACCOUNT_CONTINUED',seconds=12);t.wait('終了 0')
                self.assertEqual(json.loads((auth/'selected-connection.json').read_text())['id'],ids[1])
                self.assertTrue(json.loads((profiles[0]/'inference-pause.json').read_text())['paused'])
                t.send('exit\r');self.assertEqual(t.finish(),0)
            finally:t.close()
            rows=[json.loads(l) for l in (root/'.hrns/main.jsonl').read_text().splitlines()]
            self.assertEqual(len([r for r in rows if r.get('type')=='user']),2)
            self.assertFalse(any('account-1@example.invalid' in json.dumps(r) for r in rows))

    def test_default_startup_account_switch_persists_effective_model_and_restarts(self):
        with tempfile.TemporaryDirectory(prefix='hrns-default-account-',dir='/tmp') as tmp:
            base=Path(tmp);root=base/'work';root.mkdir();home=base/'home';home.mkdir()
            auth=home/'.local/share/hrns-control/auth';auth.mkdir(parents=True,mode=0o700)
            identifier='1'*32
            (auth/'connections.json').write_text(json.dumps([identifier]));(auth/'connections.json').chmod(0o600)
            profile=home/'.local/share/hrns-control/connections'/identifier;profile.mkdir(parents=True,mode=0o700)
            (profile/'account.json').write_text(json.dumps(dict(subject='synthetic',display_name='new@example.invalid',access_token='synthetic')))
            (profile/'account.json').chmod(0o600)
            selected=auth/'selected-connection.json'
            fixture=base/'fixture.json';fixture.write_text(json.dumps([dict(role='assistant',content='DEFAULT_ACCOUNT_OK')]))
            for attempt in range(2):
                if attempt == 1:
                    # Recover existing selections written by the previous version.
                    selected.write_text(json.dumps(dict(id=identifier,model='')));selected.chmod(0o600)
                t=Terminal(root,fixture,home=home)
                try:
                    t.wait('| C:');t.send('/accounts\r');t.wait('new@example.invalid')
                    t.send('\r');t.wait('接続アカウントを切り替えました')
                    self.assertEqual(json.loads(selected.read_text()),dict(id=identifier,model='gpt-6.1-sol'))
                    t.send('hello\r');t.wait('DEFAULT_ACCOUNT_OK');t.wait('終了 0')
                    t.send('exit\r');self.assertEqual(t.finish(),0)
                finally:t.close()

    def test_account_picker_uses_claude_auth_identity_and_client_default(self):
        with tempfile.TemporaryDirectory(prefix='hrns-claude-account-',dir='/tmp') as tmp:
            base=Path(tmp);root=base/'work';root.mkdir();home=base/'home';home.mkdir();commands=base/'bin';commands.mkdir()
            cli=commands/'claude';cli.write_text("""#!/bin/sh
if [ "$1 $2" = "auth status" ]; then echo '{"loggedIn":true,"email":"connected@example.invalid"}'; exit 0; fi
exit 99
""");cli.chmod(0o700)
            fixture=base/'fixture.json';fixture.write_text(json.dumps([dict(role='assistant',content='CLIENT_DEFAULT_CONTINUED')]))
            t=Terminal(root,fixture,home=home,path=str(commands))
            try:
                t.wait('| C:');t.send('/accounts\r');t.wait('Claude Code · connected@example.invalid')
                self.assertNotIn('claude-opus-5-5',t.screen())
                t.send('\r');t.wait('接続アカウントを切り替えました')
                t.send('Continue.\r');t.wait('CLIENT_DEFAULT_CONTINUED');t.wait('終了 0')
                selected=json.loads((home/'.local/share/hrns-control/auth/selected-connection.json').read_text())
                self.assertEqual(selected,dict(id='claude-code',model='claude-default'))
                t.send('exit\r');self.assertEqual(t.finish(),0)
            finally:t.close()
            t=Terminal(root,fixture,home=home,path=str(commands))
            try:
                t.wait('| C:');t.send('/model\r');t.wait('クライアントの既定モデル');t.send('\x1b');t.settle();t.send('exit\r');self.assertEqual(t.finish(),0)
            finally:t.close()

    def test_chatgpt_connection_recovers_stale_claude_preference_on_send(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
            home = Path(tmp).resolve()
            root = home / "work"
            root.mkdir()
            auth = home / ".local/share/hrns-control/auth"
            auth.mkdir(parents=True, mode=0o700)
            ident = "1" * 32
            profile = auth.parent / "connections" / ident
            profile.mkdir(parents=True, mode=0o700)
            pref = home / ".config/hrns"
            pref.mkdir(parents=True)
            for path, data in [(auth / "selected-connection.json", {"id":ident,"model":""}),
                               (profile / "account.json", {"subject":"example"}),
                               (pref / "config.json", {"model":"claude-sonnet-5-5","effort":"low"})]:
                path.write_text(json.dumps(data))
                path.chmod(0o600)
            fixture = home / "response.json"
            fixture.write_text(json.dumps([{"role":"assistant","content":"CHECKED_REPLY"}]))
            t = Terminal(root, fixture, home=home)
            try:
                t.wait_wrapped("gpt-6.1-sol low |")
                t.send("hi\r")
                t.wait("CHECKED_REPLY")
                t.wait("終了 0")
                rows = [json.loads(line) for line in (root/".hrns/main.jsonl").read_text().splitlines()]
                self.assertTrue(any(row.get("type")=="user" and row.get("text")=="hi" for row in rows))
            finally:
                t.close()

    def test_selected_native_account_cannot_silently_use_another_provider(self):
        for selected,model,expected in [('1'*32,'claude-test','現在の接続は ChatGPT です。'),('claude-code','gpt-test','Claude Code connection cannot use another provider')]:
            with tempfile.TemporaryDirectory(prefix='hrns-account-route-',dir='/tmp') as tmp:
                base=Path(tmp);root=base/'work';root.mkdir();home=base/'home';home.mkdir()
                auth=home/'.local/share/hrns-control/auth';auth.mkdir(parents=True,mode=0o700)
                choice=auth/'selected-connection.json';choice.write_text(json.dumps(dict(id=selected)));choice.chmod(0o600)
                (home/'.local/share/hrns-control/connections').mkdir(mode=0o700)
                profile=home/'.local/share/hrns-control/connections'/selected;profile.mkdir(mode=0o700)
                if selected!='claude-code':
                    credential=profile/'account.json';credential.write_text(json.dumps(dict(subject='synthetic',access_token='NEVER_SEND_THIS')));credential.chmod(0o600)
                t=Terminal(root,None,('--model',model,'--queue',str(base/'queue'),'--no-queue-autostart'),home=home)
                try:
                    t.wait('| C:');t.send('hello\r');t.wait_wrapped(expected)
                    self.assertEqual(list(home.rglob('usage-probe.json')),[])
                    self.assertNotIn(b'NEVER_SEND_THIS',t.data)
                    t.send('\x15exit\r');self.assertEqual(t.finish(),0)
                finally:t.close()

    def test_failed_new_login_releases_its_private_profile(self):
        with tempfile.TemporaryDirectory(dir='/tmp') as tmp:
            base = Path(tmp)
            root, home = base / 'work', base / 'home'
            root.mkdir()
            home.mkdir()
            fixture = base / 'fixture.json'
            fixture.write_text('[]')
            terminal = Terminal(root, fixture, home=home)
            try:
                terminal.wait('| C:')
                terminal.send('/login\r')
                terminal.wait('Anthropic · API キー')
                terminal.send('\x1b[B\x1b[B\r')
                terminal.wait('Anthropic API key (input hidden)')
                terminal.send('invalid\r')
                terminal.wait('接続は完了していません')
                profiles = home / '.local/share/hrns-control/connections'
                self.assertEqual([p for p in profiles.iterdir() if p.is_dir()], [])
                mark = len(terminal.data)
                terminal.send('/login\r')
                terminal.wait('Anthropic · API キー', start=mark)
                terminal.send('\x1b[B\x1b[B\r')
                terminal.wait('Anthropic API key (input hidden)', start=mark)
                terminal.send('sk-ant-synthetic-local-fixture\r')
                terminal.wait('この接続に使うモデル名', start=mark)
                terminal.send('claude-test-model\r')
                terminal.wait_wrapped('推論エフォート')
                terminal.send('\r')
                terminal.wait('モデルを claude-test-model に切り替えました', start=mark)
                terminal.send('/quit\r')
                self.assertEqual(terminal.finish(), 0)
            finally:
                terminal.close()
            auth = home / '.local/share/hrns-control/auth'
            ids = json.loads((auth / 'connections.json').read_text())
            self.assertEqual(len(ids), 1)
            self.assertEqual(json.loads((auth / 'selected-connection.json').read_text())['id'], ids[0])
            self.assertEqual([p.name for p in profiles.iterdir() if p.is_dir()], ids)

    def test_login_offers_provider_methods_without_selecting_a_saved_account(self):
        with tempfile.TemporaryDirectory(dir='/tmp') as tmp:
            base = Path(tmp)
            root, home = base / 'work', base / 'home'
            root.mkdir()
            home.mkdir()
            fixture = base / 'fixture.json'
            fixture.write_text('[]')
            t = Terminal(root, fixture, home=home)
            try:
                t.wait('| C:')
                t.send('/login\r')
                t.wait('OpenAI · ChatGPT')
                t.wait('Anthropic · Claude')
                t.wait('Anthropic · API キー')
                start = len(t.data)
                t.send('\x1b')
                t.wait('| C:', start)
                t.send('/accounts\r')
                t.wait('現在の接続を認証し直す')
                t.send('exit\r')
                self.assertEqual(t.finish(), 0)
            finally:
                t.close()

    def test_plain_exit_in_account_picker_does_not_select_or_authenticate(self):
        with tempfile.TemporaryDirectory(prefix='hrns-account-exit-',dir='/tmp') as tmp:
            base=Path(tmp);root=base/'work';root.mkdir();home=base/'home';home.mkdir()
            auth=home/'.local/share/hrns-control/auth';auth.mkdir(parents=True,mode=0o700)
            account=auth/'account.json';account.write_text(json.dumps(dict(subject='existing',display_name='existing@example.invalid',access_token='synthetic')));account.chmod(0o600)
            before=account.read_bytes();fixture=base/'fixture.json';fixture.write_text('[]')
            t=Terminal(root,fixture,home=home)
            try:
                t.wait('| C:');t.send('/accounts\r');t.wait('existing@example.invalid');t.send('exit\r');self.assertEqual(t.finish(),0)
                self.assertEqual(account.read_bytes(),before)
                self.assertFalse((auth/'selected-connection.json').exists())
                self.assertTrue(json.loads(t.restored.read_text()))
            finally:t.close()

    def test_current_api_account_keeps_its_saved_default_model(self):
        with tempfile.TemporaryDirectory(prefix='hrns-api-default-',dir='/tmp') as tmp:
            base=Path(tmp);root=base/'work';root.mkdir();home=base/'home';home.mkdir()
            auth=home/'.local/share/hrns-control/auth';auth.mkdir(parents=True,mode=0o700)
            identifier='1'*32;parent=home/'.local/share/hrns-control/connections';parent.mkdir(mode=0o700);profile=parent/identifier;profile.mkdir(mode=0o700)
            for path,value in [(auth/'connections.json',[identifier]),(auth/'selected-connection.json',dict(id=identifier,model='claude-configured')),(profile/'anthropic.json',dict(api_key='synthetic-private-key'))]:
                path.write_text(json.dumps(value));path.chmod(0o600)
            fixture=base/'fixture.json';fixture.write_text('[]');t=Terminal(root,fixture,home=home)
            try:
                t.wait('| C:');t.send('/accounts\r');t.wait('Anthropic API');t.send('\r');t.wait('接続アカウントを切り替えました')
                self.assertEqual(json.loads((auth/'selected-connection.json').read_text())['model'],'claude-configured')
                t.send('exit\r');self.assertEqual(t.finish(),0)
            finally:t.close()

    def test_logout_keeps_account_identity_and_other_credentials(self):
        with tempfile.TemporaryDirectory(prefix='hrns-account-logout-',dir='/tmp') as tmp:
            base=Path(tmp);root=base/'work';root.mkdir();home=base/'home';home.mkdir();auth=home/'.local/share/hrns-control/auth';auth.mkdir(parents=True,mode=0o700)
            account=auth/'account.json';account.write_text(json.dumps(dict(subject='remembered',display_name='remembered@example.invalid',access_token='ERASE_ACCESS',refresh_token='ERASE_REFRESH',id_token='ERASE_ID')));account.chmod(0o600)
            key=auth/'anthropic.json';key.write_text(json.dumps(dict(api_key='KEEP_OTHER_CONNECTION')));key.chmod(0o600);before=key.read_bytes()
            fixture=base/'fixture.json';fixture.write_text('[]');t=Terminal(root,fixture,home=home)
            try:
                t.wait('| C:');t.send('/logout\r');t.wait_wrapped('現在の接続をログアウトしました')
                saved=json.loads(account.read_text());self.assertTrue(saved['reauthentication_required'])
                self.assertFalse(any(k in saved for k in ['access_token','refresh_token','id_token']));self.assertEqual(key.read_bytes(),before)
                t.send('/accounts\r');t.wait('remembered@example.invalid');t.wait('再ログインが必要');t.wait('Anthropic API')
                self.assertNotIn(b'KEEP_OTHER_CONNECTION',t.data)
                t.send('exit\r');self.assertEqual(t.finish(),0)
            finally:t.close()

    def test_fixed_parent_connection_does_not_offer_account_switch(self):
        with tempfile.TemporaryDirectory(prefix='hrns-fixed-account-',dir='/tmp') as tmp:
            base=Path(tmp);root=base/'work';root.mkdir();home=base/'home';home.mkdir()
            config=base/'config.json';config.write_text(json.dumps(dict(base_url='http://127.0.0.1:9/v1')))
            fixture=base/'fixture.json';fixture.write_text('[]')
            t=Terminal(root,fixture,('--config',str(config)),home=home)
            try:
                t.wait('| C:');t.send('/accounts\r');t.wait_wrapped('この実行の接続は親または設定で固定されています')
                self.assertFalse((home/'.local/share/hrns-control/auth').exists())
                t.send('exit\r');self.assertEqual(t.finish(),0)
            finally:t.close()

    def test_claude_reconnect_requires_confirmed_login_before_switching(self):
        with tempfile.TemporaryDirectory(dir='/tmp') as tmp:
            base = Path(tmp)
            root, home, commands = base/'work', base/'home', base/'bin'
            for directory in (root, home, commands):
                directory.mkdir()
            auth = home/'.local/share/hrns-control/auth'
            auth.mkdir(parents=True, mode=0o700)
            choice = auth/'selected-connection.json'
            previous = json.dumps(dict(id='claude-code', model='claude-test'))
            choice.write_text(previous)
            choice.chmod(0o600)
            profiles = auth.parent/'connections'
            profiles.mkdir(mode=0o700)
            (profiles/'claude-code').mkdir(mode=0o700)
            cli = commands/'claude'
            cli.write_text("""#!/bin/sh
case "$2" in
  login) echo login >> "$HOME/calls"; exit 0;;
  status) echo '{"loggedIn":false}'; exit 0;;
  *) exit 1;;
esac
""")
            cli.chmod(0o700)
            terminal = Terminal(root, None, home=home, path=str(commands))
            try:
                terminal.wait('| C:')
                terminal.send('/accounts\r')
                terminal.wait('現在の接続を認証し直す')
                # No available account identities: Reconnect is the fourth action.
                terminal.send('\x1b[B' * 3 + '\r')
                terminal.wait_wrapped('ログインを確認できませんでした')
                terminal.wait('/login')
                self.assertEqual((home/'calls').read_text(), 'login\n')
                self.assertEqual(choice.read_text(), previous)
                terminal.send('exit\r')
                self.assertEqual(terminal.finish(), 0)
            finally:
                terminal.close()

    def test_claude_connection_uses_installed_client_default_without_model_override(self):
        with tempfile.TemporaryDirectory(prefix='hrns-native-default-',dir='/tmp') as tmp:
            base=Path(tmp);root=base/'work';root.mkdir();home=base/'home';home.mkdir();commands=base/'bin';commands.mkdir()
            auth=home/'.local/share/hrns-control/auth';auth.mkdir(parents=True,mode=0o700)
            choice=auth/'selected-connection.json';choice.write_text(json.dumps(dict(id='claude-code',model='claude-default')));choice.chmod(0o600)
            (home/'.local/share/hrns-control/connections').mkdir(mode=0o700)
            (home/'.local/share/hrns-control/connections/claude-code').mkdir(mode=0o700)
            config=base/'config.json';config.write_text(json.dumps(dict(max_output_tokens=64,max_total_tokens=200000,max_requests=4,http_timeout_secs=20)))
            cli=commands/'claude';cli.write_text("""#!/bin/sh
for argument in "$@"; do if [ "$argument" = "--model" ]; then exit 83; fi; done
echo client-default > "$HOME/client-default-used"
IFS= read -r line
echo '{"type":"result","is_error":false,"structured_output":{"text":"CLIENT_NATIVE_DEFAULT_RESULT","tool_calls":[]},"usage":{"input_tokens":3,"output_tokens":2,"cache_read_input_tokens":0,"cache_creation_input_tokens":0},"modelUsage":{"claude-from-installed-client":{}}}'
""");cli.chmod(0o700)
            t=Terminal(root,None,('--config',str(config),'--queue',str(base/'queue'),'--no-queue-autostart'),home=home,path=str(commands))
            try:
                t.wait('| C:');t.wait('既定モデル');t.send('hello\r');t.wait('CLIENT_NATIVE_DEFAULT_RESULT',seconds=15);t.wait('終了 0')
                self.assertEqual((home/'client-default-used').read_text().strip(),'client-default')
                t.send('exit\r');self.assertEqual(t.finish(),0)
            finally:t.close()

    def test_plain_exit_closes_idle_and_usage_panel_without_extra_model_dispatch(self):
        for paused in [False,True]:
            with tempfile.TemporaryDirectory(prefix='hrns-exit-',dir='/tmp') as tmp:
                base=Path(tmp);root=base/'work';root.mkdir();fixture=base/'fixture.json'
                fixture.write_text(json.dumps([{'error':{'kind':'usage_limit','retryable':False}}] if paused else [{'role':'assistant','content':'MUST_NOT_RUN'}]))
                t=Terminal(root,fixture)
                try:
                    t.wait('| C:')
                    if paused:t.send('hello\r');t.wait_wrapped('この接続は現在利用できません')
                    t.send('exit\r');self.assertEqual(t.finish(),0)
                    self.assertNotIn(b'MUST_NOT_RUN',t.data)
                    self.assertTrue(json.loads(t.restored.read_text()))
                finally:t.close()

    def test_rejected_model_request_keeps_the_reason_on_reopen(self):
        with tempfile.TemporaryDirectory(dir='/tmp') as tmp:
            root = Path(tmp) / 'work'
            root.mkdir()
            fixture = Path(tmp) / 'fixture.json'
            fixture.write_text(json.dumps([{'error': {'kind': 'http', 'reason_code': 'provider_invalid_request',
                'message': 'provider rejected the request as invalid', 'retryable': False}}]))
            for fresh in [True, False]:
                t = Terminal(root, fixture, extra_args=['--profile', 'core'])
                try:
                    t.wait('| C:')
                    if fresh:
                        t.send('hello\r')
                    t.wait_wrapped('モデルと送信設定を確認してください')
                    t.wait_wrapped('失敗の記録は保存済みです')
                    t.send('/quit\r')
                    self.assertEqual(t.finish(), 0)
                finally:
                    t.close()

    def test_provider_stream_failure_reason_survives_reopen(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-provider-exit-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            fixture = Path(tmp) / 'fixture.json'
            fixture.write_text(json.dumps([{'error': {'kind': 'transport',
                'message': 'provider stream failed; not retried', 'retryable': False}}]))
            first = Terminal(root, fixture)
            try:
                first.wait('| C:')
                first.send('Start a task.\r')
                first.wait('作業プロセスが終了', seconds=12)
                first.send('/quit\r'); self.assertEqual(first.finish(), 0)
            finally:
                first.close()
            events = [json.loads(line) for line in (root / '.hrns/main.jsonl').read_text().splitlines()]
            exits = [event for event in events if event.get('type') == 'tui_worker_exit']
            self.assertEqual(len(exits), 1)
            self.assertEqual(exits[0]['reason_code'], 'provider_transport')
            self.assertNotIn('stderr', exits[0])
            reopened = Terminal(root, fixture)
            try:
                reopened.wait('作業プロセスが終了', seconds=8)
                reopened.wait('要求は再送していません', seconds=8)
                reopened.send('/quit\r'); self.assertEqual(reopened.finish(), 0)
            finally:
                reopened.close()

    def test_model_picker_uses_bundled_catalog_without_local_data(self):
        catalog = json.loads((ROOT / "src/terminal/model_catalog.json").read_text())
        for provider, names in catalog.items():
            with self.subTest(provider=provider), tempfile.TemporaryDirectory(dir="/tmp") as tmp:
                self.assertGreater(len(names), 1)
                home = Path(tmp).resolve()
                root = home / "work"
                root.mkdir()
                terminal = Terminal(root, None, ("--model", names[-1]), home=home)
                try:
                    terminal.wait("C:")
                    terminal.send("/model\r")
                    terminal.wait_wrapped(names[0])
                    terminal.send("\x1b[B\r")
                    terminal.wait_wrapped("推論エフォート · " + names[0])
                    terminal.send("\r")
                    terminal.wait_wrapped(names[0] + " low |")
                    prefs = json.loads((home / ".config/hrns/config.json").read_text())
                    self.assertEqual(prefs["model"], names[0])
                finally:
                    terminal.close()

    def test_fresh_start_does_not_inherit_recalled_context(self):
        with tempfile.TemporaryDirectory(dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'
            root.mkdir()
            fixture = Path(tmp) / 'fixture.json'
            fixture.write_text('[]')
            state = root / '.hrns'
            state.mkdir(mode=0o700)
            journal = state / 'old.jsonl'
            events = [{'type':'run_start'}, {'type':'user','text':'previous instruction'},
                      {'type':'assistant','message':{'content':'previous answer'},
                       'context':{'bytes':125720,'limit':524288}}]
            journal.write_text(''.join(json.dumps(e) + '\n' for e in events))
            journal.chmod(0o600)
            for args, expected in [(('--session','old'), 'C:77% left'), ((), 'C:--')]:
                t = Terminal(root, fixture, args, default_session=None)
                try:
                    t.wait(expected)
                    t.send('\x1b[A')
                    t.wait_wrapped('> previous instruction')
                finally:
                    t.close()

    def test_model_call_activity_is_visible_without_persisting_it(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-model-activity-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            release = threading.Event()
            class Handler(http.server.BaseHTTPRequestHandler):
                def do_POST(self):
                    self.rfile.read(int(self.headers['Content-Length']))
                    release.wait(8)
                    body = json.dumps({'choices':[{'message':{'role':'assistant','content':'Activity test complete.'},
                                                   'finish_reason':'stop'}]}).encode()
                    self.send_response(200)
                    self.send_header('Content-Length', str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                def log_message(self, *_): pass
            server = http.server.HTTPServer(('127.0.0.1', 0), Handler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            t = Terminal(root, None, ('--base-url', f'http://127.0.0.1:{server.server_port}/v1'))
            try:
                t.wait('| C:')
                t.send('Check model activity.\r')
                t.wait_wrapped('応答待ち · 1秒')
                self.assertIn('応答待ち · 1秒', t.screen().splitlines()[-5])
                release.set()
                t.wait('esc で中断', seconds=8)
                t.wait('Activity test complete.', seconds=8)
                t.wait('終了 0', seconds=8)
                t.settle()
                t.wait_wrapped('完了 0分')
                row = t.screen().splitlines()[-5]
                self.assertRegex(row, r'^完了 \d+分\d{2}秒 \(\d{2}:\d{2}\)$')
                t.send('x'); t.settle()
                self.assertEqual(t.screen().splitlines()[-5], row)
                t.send('\x7f')
                self.assertNotIn('esc で中断', t.screen())
                t.send('/quit\r'); self.assertEqual(t.finish(), 0)
                self.assertTrue(json.loads(t.restored.read_text()))
                events = (root / '.hrns' / 'main.jsonl').read_text()
                self.assertNotIn('model_activity', events)
                self.assertNotIn('tui_worker_exit', events)
            finally:
                release.set()
                t.close()
                server.shutdown()
                thread.join()
                server.server_close()

    def test_ordinary_tui_creates_bounded_goal_and_displays_wait_and_cumulative_usage(self):
        from test_native_web import call
        requests = []
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *_): pass
            def do_POST(self):
                request = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                requests.append(request)
                response = call('plan', {'finish': 'Observed current result.',
                    **({'finish_status': 'partial'} if len(requests) == 1 else {})})
                if len(requests) == 1:
                    wait = call('goal', {'next_status': 'waiting', 'reason': 'Await scheduled dependency.', 'wait_seconds': 4})
                    response['choices'][0]['message']['tool_calls'].insert(0, wait['choices'][0]['message']['tool_calls'][0])
                response['usage'] = {'prompt_tokens': 5, 'completion_tokens': 10, 'total_tokens': 15}
                body = json.dumps(response).encode()
                self.send_response(200); self.send_header('Content-Length', str(len(body))); self.end_headers()
                self.wfile.write(body)
        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close); self.addCleanup(server.shutdown)
        with tempfile.TemporaryDirectory(prefix='hrns-tui-goal-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            config = Path(tmp) / 'config.json'
            config.write_text(json.dumps({'base_url': f'http://127.0.0.1:{server.server_port}/v1',
                'model': 'scripted', 'max_requests': 2, 'max_total_tokens': 1000, 'max_retries': 0}))
            t = Terminal(root, None, ('--config', str(config)), extensions='+workflow', queue=True)
            daemon_pid = None
            try:
                t.wait('| C:')
                t.send('/queue --id bounded-goal --goal --requests 2 --tokens 5000 --iterations 3 --for 10m --slice 1m Preserve original goal and verify work.\r')
                t.wait('ジョブ bounded-goal を投入しました')
                record = t.default_queue / '.hrns/queue.record'
                deadline = time.monotonic() + 15
                while time.monotonic() < deadline:
                    state = json.loads(record.read_text())
                    jobs = state['jobs']
                    if jobs:
                        daemon_pid = jobs[0].get('owner_pid', daemon_pid)
                        if jobs[0].get('goal_progress', {}).get('status') == 'waiting': break
                    time.sleep(.05)
                else: self.fail('goal did not reach waiting: ' + str(state))
                start = len(t.data); t.send('/job bounded-goal\r')
                t.wait('goal 待機中', start=start)
                t.wait('累積要求: 1 + 判断 0 / 2', start=start)
                t.wait('完了申告・未検証', start=start, seconds=15)
                t.wait('累積要求: 2 + 判断 0 / 2', start=start)
                final = json.loads(record.read_text())['jobs'][0]
                self.assertEqual(final['goal_progress']['iterations'], 2)
                self.assertEqual(final['usage']['tokens'], 30)
                self.assertEqual(len(requests), 2)
                self.assertEqual([m['content'] for m in requests[1]['messages'] if m.get('role') == 'user'],
                    ['Preserve original goal and verify work.', 'Continue the existing task. Inspect current state before repeating any side effects.'])
                t.send('\x1b'); t.wait('| C:')
                t.send('/quit\r'); self.assertEqual(t.finish(), 0)
                self.assertTrue(json.loads(t.restored.read_text()))
            finally:
                t.close()
                if daemon_pid is not None:
                    try:
                        command = subprocess.check_output(['ps', '-p', str(daemon_pid), '-o', 'command='], text=True, timeout=3)
                        if str(t.default_queue) in command and '--daemon' in command: os.kill(daemon_pid, signal.SIGTERM)
                    except (OSError, subprocess.SubprocessError): pass

    def test_automatic_broker_budget_grant_survives_tui_restart(self):
        # Empty synthetic auth refuses before any network request.
        with tempfile.TemporaryDirectory(prefix='hrns-tui-grant-',dir='/tmp') as tmp:
            base=Path(tmp);root=base/'workspace';root.mkdir();home=base/'home';home.mkdir()
            (home/'.local/share/hrns-control/auth').mkdir(parents=True,mode=0o700)
            def turn(prompt):
                terminal=Terminal(root,None,('--queue',str(base/'queue'),'--no-queue-autostart'),home=home)
                try:
                    terminal.wait('| C:')
                    journal=root/'.hrns/main.jsonl'
                    previous=[json.loads(line) for line in journal.read_text().splitlines()] if journal.exists() else []
                    old_exits=sum(row.get('type')=='tui_worker_exit' for row in previous)
                    terminal.send(prompt+'\r')
                    deadline=time.monotonic()+12
                    while time.monotonic()<deadline:
                        ledger=list((home/'.hrns/budget-grants').glob('*/*/budget.json'))
                        journal=root/'.hrns/main.jsonl'
                        events=[json.loads(line) for line in journal.read_text().splitlines()] if journal.exists() else []
                        if ledger and sum(row.get('type')=='tui_worker_exit' for row in events)>old_exits:break
                        if select.select([terminal.master],[],[],.05)[0]:
                            terminal.data+=os.read(terminal.master,65536)
                    else:self.fail('automatic broker did not settle its refused request')
                    terminal.send('/quit\r');self.assertEqual(terminal.finish(),0)
                    return {str(path):json.loads(path.read_text())['requests'] for path in ledger}
                finally:terminal.close()
            first=turn('Inspect this task.')
            self.assertEqual(list(first.values()),[1])
            second=turn('Continue the existing task.')
            self.assertEqual(len(second),2);self.assertEqual(sorted(second.values()),[1,1])
            third=turn('A new operator task.')
            self.assertEqual(len(third),3)
            self.assertEqual(third[next(iter(first))],1)
            self.assertEqual(sorted(third.values()),[1,1,1])

    def test_session_switch_reconnects_the_matching_budget_grant(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-grant-switch-',dir='/tmp') as tmp:
            base=Path(tmp);root=base/'workspace';root.mkdir();home=base/'home';home.mkdir()
            (home/'.local/share/hrns-control/auth').mkdir(parents=True,mode=0o700)
            config=base/'config.json';config.write_text('{}')
            terminal=Terminal(root,None,('--config',str(config),'--queue',str(base/'queue'),'--no-queue-autostart'),home=home)
            try:
                terminal.wait('| C:')
                def submit(session,prompt):
                    journal=root/'.hrns'/f'{session}.jsonl'
                    previous=[json.loads(line) for line in journal.read_text().splitlines()] if journal.exists() else []
                    exits=sum(row.get('type')=='tui_worker_exit' for row in previous)
                    terminal.send(prompt+'\r')
                    deadline=time.monotonic()+12
                    while time.monotonic()<deadline:
                        rows=[json.loads(line) for line in journal.read_text().splitlines()] if journal.exists() else []
                        if sum(row.get('type')=='tui_worker_exit' for row in rows)>exits:return
                        if select.select([terminal.master],[],[],.05)[0]:terminal.data+=os.read(terminal.master,65536)
                    self.fail('session worker did not exit: '+terminal.data[-2500:].decode(errors='replace'))
                submit('main','First task.')
                mark=len(terminal.data);terminal.send('/session other\r');terminal.wait('セッション: other',mark)
                submit('other','Other session task.')
                mark=len(terminal.data);terminal.send('/session main\r');terminal.wait('セッション: main',mark)
                submit('main','Continue the existing task.')
                ledgers=list((home/'.hrns/budget-grants').glob('*/*/budget.json'))
                self.assertEqual(sorted(json.loads(path.read_text())['requests'] for path in ledgers),[1,1,1])
                terminal.send('/quit\r');self.assertEqual(terminal.finish(),0)
            finally:terminal.close()

    def test_tui_marks_orphaned_running_usage_unknown_before_any_ledger(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-orphan-usage-',dir='/tmp') as tmp:
            root=Path(tmp)/'workspace';root.mkdir()
            queue=Path(tmp)/'queue'
            t=Terminal(root,None,('--queue',str(queue),'--no-queue-autostart'))
            try:
                t.wait('| C:')
                t.send('/queue --id orphan-usage Run later.\r')
                t.wait('ジョブ orphan-usage を投入しました')
                record=queue/'.hrns/queue.record'
                state=json.loads(record.read_text());state['jobs'][0]['status']='running'
                record.write_text(json.dumps(state))
                mark=len(t.data)
                t.send('/jobs\r')
                t.wait('親不在の実行記録 1 件（使用量不明）',mark)
                self.assertIsNone(state.get('usage_totals'))
                mark=len(t.data)
                t.send('\x1b');t.wait('| C:',mark)
                t.send('/quit\r');self.assertEqual(t.finish(),0)
            finally:t.close()

    def test_tui_switches_only_granted_models_for_next_turn(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-model-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            fixture = Path(tmp) / 'fixture.json'
            fixture.write_text(json.dumps([{'role':'assistant','content':'Model turn complete.'}]))
            config = Path(tmp) / 'config.json'
            config.write_text(json.dumps({'model':'base-model','elastic':{'models':['alternate-model']}}))
            plugin = Path(tmp) / 'probe.lua'
            plugin.write_text("hrns.on('run_start',function(_,state) "
                "hrns.emit(state,{type='test_model',model=hrns.config.elastic.default_model}) end)")
            t = Terminal(root, fixture, ('--config', str(config), '--plugin', str(plugin)))
            try:
                t.wait('| C:')
                t.send('/model\r'); t.wait('alternate-model')
                self.assertIn('base-model  (現在)', t.screen())
                mark = len(t.data); t.send('\x1b'); t.wait('| C:', mark)
                t.send('/model ungranted-model:low\r')
                t.wait('モデルを ungranted-model に切り替えました')
                t.send('\x7f' * 100 + '/model alternate-model:low\r')
                t.wait('モデルを alternate-model に切り替えました')
                t.send('Use the selected model.\r'); t.wait('Model turn complete.')
                journal = root / '.hrns/main.jsonl'
                rows = [json.loads(line) for line in journal.read_text().splitlines()]
                self.assertEqual([row.get('model') for row in rows if row.get('type')=='test_model'],
                    ['alternate-model'])
                t.send('/quit\r'); self.assertEqual(t.finish(), 0)
            finally: t.close()

    def test_broker_startup_error_keeps_unsent_prompt_editable(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-start-error-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            config = Path(tmp) / 'limits.json'
            config.write_text(json.dumps({'model_options': {'verbosity': 'invalid'}}))
            t = Terminal(root, None, ('--config', str(config)))
            try:
                t.wait('| C:')
                prompt = 'Please inspect the repository after login'
                t.send(prompt + '\r')
                mark = t.wait('automatic broker verbosity must be low, medium or high')
                t.wait_wrapped('> ' + prompt)
                t.send('\x15\x03')
                self.assertEqual(t.finish(), 0)
                self.assertTrue(json.loads(t.restored.read_text()))
                self.assertFalse((root / '.hrns/main.jsonl').exists())
            finally:
                t.close()

    def test_missing_credentials_explains_login_and_keeps_saved_instruction(self):
        with tempfile.TemporaryDirectory(prefix='hrns-tui-missing-auth-', dir='/tmp') as tmp:
            root = Path(tmp) / 'workspace'; root.mkdir()
            t = Terminal(root, None)
            try:
                t.wait('| C:')
                prompt = 'Inspect this repository'
                t.send(prompt + '\r')
                t.wait('/login',seconds=12)
                t.wait('終了 1',seconds=12)
                t.send('/quit\r')
                self.assertEqual(t.finish(), 0)
                self.assertTrue(json.loads(t.restored.read_text()))
                events=[json.loads(line) for line in (root / '.hrns/main.jsonl').read_text().splitlines()]
                self.assertTrue(any(event.get('type')=='user' and event.get('text')==prompt for event in events))
            finally:
                t.close()

    def test_budget_configuration_keeps_automatic_broker_and_selected_policy(self):
        with tempfile.TemporaryDirectory(prefix="hrt-", dir="/tmp") as tmp:
            home = Path(tmp)
            (home / ".local/share/hrns-control/auth").mkdir(parents=True, mode=0o700)
            (home / "executor").mkdir(mode=0o700)
            root = home / "workspace"
            root.mkdir()
            config = home / "limits.json"
            secret_policy = home / "actions.json"
            secret_policy.write_text(json.dumps({"version":1,"secrets":{},"actions":{
                "unused":{"origins":["https://example.invalid"],"secrets":[]}}}))
            secret_policy.chmod(0o600)
            config.write_text(json.dumps({"model":"selected-test-model", "max_requests":7,
                "secret_broker":str(secret_policy),
                "max_total_tokens":12345, "max_output_tokens":12000,
                "max_subagents":3, "http_timeout_secs":15,
                "model_options":{"reasoning_effort":"high","verbosity":"medium"},
                "elastic":{"models":["cheap-test-model","strong-test-model"]},
                "docker":{"program":"/unused/docker", "images":["sha256:" + "a" * 64]},
                "executor_socket":str(home / "executor/commands.sock")}))
            t = Terminal(root, None, ("--config", str(config), "check"))
            try:
                t.wait("selected-test-model")
                t.wait("/login で接続してください")
                t.wait("終了 1")
                t.send("/quit\r")
                self.assertEqual(t.finish(), 0)
                paths = list(home.glob("hrns-terminal-*/worker.json"))
                self.assertEqual(paths, [], "finished broker scratch must be removed")
                grants=list((home / ".hrns/budget-grants").glob("*/*/budget.json"))
                self.assertEqual(len(grants),1)
                policy=json.loads(grants[0].read_text())["policy"]
                self.assertEqual(policy["max_requests"], 7)
                self.assertEqual(policy["max_tokens"], 12345)
                self.assertEqual(policy["max_output_tokens"], 12000)
                self.assertEqual(policy["timeout"], 15)
                self.assertEqual(policy["models"], ["cheap-test-model","strong-test-model"])
                self.assertEqual(policy["model"],"selected-test-model")
            finally:
                t.close()

    def test_automatic_broker_uses_private_home_directory(self):
        with tempfile.TemporaryDirectory(prefix="hrt-", dir="/tmp") as tmp, \
             tempfile.TemporaryDirectory(prefix="hrns-eval-", dir="/tmp") as scratch:
            home = Path(tmp)
            (home / ".local/share/hrns-control/auth").mkdir(parents=True, mode=0o700)
            root = home / "workspace"
            root.mkdir()
            t = Terminal(root, None, ("check",), temp_dir=Path(scratch))
            try:
                t.wait("/login で接続してください")
                t.send("/quit\r")
                self.assertEqual(t.finish(), 0)
                # The broker's live socket and lock are under trusted HOME/.hrns
                # and are removed when this TUI exits.
                self.assertEqual(len(list(Path(scratch).glob("hrns-terminal-*/broker/lock"))), 0)
                self.assertEqual(list((home/'.hrns').glob("b-*/broker")), [])
            finally:
                t.close()

    def test_explicit_endpoint_uses_local_route_without_automatic_broker(self):
        received = []
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                received.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                body = json.dumps({"choices":[{"message":{"role":"assistant","content":"local routed"},
                    "finish_reason":"stop"}],"usage":{"total_tokens":1}}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            def log_message(self, *args): pass
        server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with tempfile.TemporaryDirectory(prefix="hrt-", dir="/tmp") as tmp:
                root = Path(tmp) / "workspace"
                root.mkdir()
                config = Path(tmp) / "local.json"
                config.write_text(json.dumps({"model":"local-test", "base_url":f"http://127.0.0.1:{server.server_port}/v1"}))
                t = Terminal(root, None, ("--config", str(config), "check"))
                try:
                    t.wait("local routed")
                    t.wait("終了 0")
                    t.send("/quit\r")
                    self.assertEqual(t.finish(), 0)
                    self.assertEqual(len(received), 1)
                    self.assertEqual(received[0]["model"], "local-test")
                    self.assertEqual(list(Path(tmp).glob("hrns-terminal-*")), [])
                finally:
                    t.close()
        finally:
            server.shutdown()
            thread.join()
            server.server_close()

    def test_picked_model_effort_reach_request_and_survive_restart(self):
        requests = []

        class Endpoint(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                body = json.dumps({"choices":[{"message":{"role":"assistant","content":"verified choice"},
                                               "finish_reason":"stop"}]}).encode()
                self.send_response(200)
                self.send_header("Content-Length",str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            def log_message(self,*args):
                pass

        with http.server.HTTPServer(("127.0.0.1",0),Endpoint) as endpoint, tempfile.TemporaryDirectory(dir="/tmp") as tmp:
            thread = threading.Thread(target=endpoint.serve_forever,daemon=True)
            thread.start()
            home = Path(tmp)
            root = home/"work"
            root.mkdir()
            args = ("--base-url",f"http://127.0.0.1:{endpoint.server_port}/v1")
            try:
                for first in (True, False):
                    tui = Terminal(root,None,args,home=home)
                    try:
                        tui.wait("待機")
                        if first:
                            tui.send("/model chosen-id\r")
                            tui.wait_wrapped("対応未確認")
                            tui.send("\x1b[B\x1b[B\r")
                        tui.wait_wrapped("chosen-id high |")
                        tui.send("Check the selected settings.\r")
                        tui.wait("verified choice")
                        tui.wait("終了 0")
                    finally:
                        tui.close()
            finally:
                endpoint.shutdown()
                thread.join()
        self.assertEqual([(r["model"],r["reasoning_effort"]) for r in requests],
                         [("chosen-id","high"),("chosen-id","high")])

    def test_automatic_broker_reaches_auth_boundary_without_credentials(self):
        with tempfile.TemporaryDirectory(prefix="hrns-tui-auth-", dir="/tmp") as tmp:
            (Path(tmp) / ".local/share/hrns-control/auth").mkdir(parents=True, mode=0o700)
            root = Path(tmp) / "workspace"
            root.mkdir()
            t = Terminal(root, None)
            try:
                t.wait("| C:")
                t.send("hello\r")
                t.wait("provider credentials unavailable")
                t.wait("終了 1")
                text = t.data.decode(errors="replace")
                self.assertNotIn("invalid elastic", text)
                self.assertNotIn("起動できません", text)
                self.assertIn("provider credentials unavailable", text)
                t.send("/quit\r")
                self.assertEqual(t.finish(), 0)
                self.assertTrue(json.loads(t.restored.read_text()))
            finally:
                t.close()
