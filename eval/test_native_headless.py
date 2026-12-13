"""Full-build headless startup/routing, with no real model inference."""
import http.server
import json
import os
from pathlib import Path
import socket
import struct
import subprocess
import tempfile
import threading
import unittest

ROOT=Path(__file__).resolve().parents[1]
BIN=Path(os.environ.get('HRNS_HEADLESS_BIN',ROOT/'target/debug/hrns'))


class NativeHeadlessTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='hhl-',dir='/tmp')
        self.addCleanup(self.temp.cleanup)
        self.home=Path(self.temp.name).resolve()
        self.root=self.home/'workspace';self.root.mkdir()
        (self.home/'.local/share/hrns-control/auth').mkdir(parents=True,mode=0o700)
        self.env=dict(PATH='',HOME=str(self.home),TMPDIR=str(self.home))

    def run_worker(self,args=(),input=None,env=None):
        return subprocess.run([str(BIN),'--root',str(self.root),'--access','hermetic',*args],input=input,
            env={**self.env,**(env or {})},capture_output=True,timeout=15)

    def policies(self):
        return list(self.home.glob('hrns-terminal-*/worker.json'))

    def assert_auth_boundary(self,result):
        self.assertNotEqual(result.returncode,0)
        self.assertIn(b'provider credentials unavailable',result.stderr)
        self.assertEqual(result.stdout,b'')
        self.assertEqual(self.policies(),[],"finished broker scratch must be removed")
        self.assertNotIn('127.0.0.1:8080',result.stderr.decode())
        return result

    def test_default_print_and_stdin_reach_native_auth_without_manual_broker(self):
        result=self.run_worker(['-p'],input=b'Inspect this workspace.')
        self.assert_auth_boundary(result)

    def test_full_print_custom_config_reaches_native_auth_and_cleans_scratch(self):
        secret=self.home/'actions.json'
        secret.write_text(json.dumps(dict(version=1,secrets={},actions={'unused':dict(origins=['https://example.invalid'],secrets=[])})))
        secret.chmod(0o600)
        executor=self.home/'executor';executor.mkdir(mode=0o700)
        config=self.home/'config.json'
        config.write_text(json.dumps(dict(model='selected-test-model',max_requests=7,max_total_tokens=12345,
            max_subagents=3,http_timeout_secs=15,secret_broker=str(secret),executor_socket=str(executor/'commands.sock'),
            model_options=dict(reasoning_effort='high',verbosity='medium'),elastic=dict(models=['cheap-test','strong-test']))))
        self.assert_auth_boundary(self.run_worker(['--preset','full','--config',str(config),'-p','Inspect.']))

    def test_continue_uses_automatic_route(self):
        fixture=self.home/'fixture.json';fixture.write_text(json.dumps([dict(role='assistant',content='Saved response.')]))
        initial=self.run_worker(['--fixture',str(fixture),'-p','Remember this task.'])
        self.assertEqual(initial.returncode,0,initial.stderr.decode())
        self.assert_auth_boundary(self.run_worker(['--continue']))

    def record_event_owner_case(self,name,result):
        if not (location:=os.environ.get('HRNS_EVENT_OWNER_EVIDENCE')):return
        case=Path(location)/name;case.mkdir(parents=True,exist_ok=False)
        (case/'stdout').write_bytes(result.stdout or b'')
        (case/'stderr').write_bytes(result.stderr or b'')
        (case/'result.json').write_text(json.dumps(dict(command=result.args,exit_code=result.returncode),indent=2)+'\n')
        state=self.root/'.hrns'
        if state.exists():
            for path in state.iterdir():
                if path.is_file() and (path.suffix in ['.json','.jsonl'] or path.name=='event-owner.pending'):
                    (case/path.name).write_bytes(path.read_bytes())

    def test_unresolved_parent_event_state_blocks_restart_without_rewriting_saved_evidence(self):
        fixture=self.home/'fixture.json'
        fixture.write_text(json.dumps([dict(role='assistant',content='Original saved response.')]))
        initial=self.run_worker(['--fixture',str(fixture),'-p','Remember.'])
        self.record_event_owner_case('initial',initial)
        self.assertEqual(initial.returncode,0,initial.stderr.decode())
        state=self.root/'.hrns'
        before={p.name:p.read_bytes() for p in state.iterdir() if p.suffix in ['.json','.jsonl']}
        marker=state/'event-owner.pending'
        # A stale PID/completed claim cannot grant authority to another startup.
        marker.write_text(json.dumps(dict(version=1,pid=0,state='completed')));marker.chmod(0o600)
        marked=marker.read_bytes()
        for preset in ['minimum','standard','full']:
            for tail in [['-p','New work must not run.'],['--continue','-p']]:
                result=self.run_worker(['--preset',preset,'--fixture',str(fixture),*tail])
                self.record_event_owner_case(preset+('-continue' if '--continue' in tail else '-new'),result)
                self.assertNotEqual(result.returncode,0,(preset,tail,result.stdout,result.stderr))
                self.assertIn(b'unresolved parent-owned event state',result.stderr)
                self.assertNotIn(b'Original saved response.',result.stdout)
                self.assertEqual(marker.read_bytes(),marked)
                self.assertEqual({p.name:p.read_bytes() for p in state.iterdir() if p.suffix in ['.json','.jsonl']},before)
        self.assertEqual(self.policies(),[],'guarded fixture startup must not create a model broker')

    def test_full_tui_rejects_unresolved_parent_event_state_before_starting_a_worker(self):
        import pty,select,time
        state=self.root/'.hrns';state.mkdir(mode=0o700)
        marker=state/'event-owner.pending';marker.write_bytes(b'');marker.chmod(0o600)
        fixture=self.home/'fixture.json';fixture.write_text(json.dumps([dict(role='assistant',content='Must not execute.')]))
        master,slave=pty.openpty()
        process=None;output=bytearray()
        try:
            process=subprocess.Popen([str(BIN),'--root',str(self.root),'--preset','full','--fixture',str(fixture)],
                stdin=slave,stdout=slave,stderr=slave,env=self.env,start_new_session=True)
            os.close(slave);slave=None
            until=time.monotonic()+10
            while time.monotonic()<until:
                if select.select([master],[],[],.05)[0]:
                    try:data=os.read(master,65536)
                    except OSError:break
                    output.extend(data)
                    if not data:break
                if process.poll() is not None:
                    while select.select([master],[],[],0)[0]:
                        try:data=os.read(master,65536)
                        except OSError:break
                        if not data:break
                        output.extend(data)
                    break
            self.assertNotEqual(process.wait(timeout=2),0,output)
            self.assertIn(b'unresolved parent-owned event state',output)
            self.assertNotIn(b'Must not execute.',output)
            self.assertEqual(marker.read_bytes(),b'')
            self.assertFalse((state/'main.json').exists())
            self.assertFalse((state/'main.jsonl').exists())
            self.assertEqual(self.policies(),[])
        finally:
            if process is not None and process.poll() is None:process.kill();process.wait(timeout=3)
            if process is not None:
                self.record_event_owner_case('full-tui',subprocess.CompletedProcess(process.args,process.returncode,bytes(output),b''))
            os.close(master)
            if slave is not None:os.close(slave)

    def test_fixture_and_offline_tool_listing_do_not_start_a_broker(self):
        config=self.home/'config.json';config.write_text(json.dumps(dict(model_options=dict(temperature=0))))
        fixture=self.home/'fixture.json';fixture.write_text(json.dumps([dict(role='assistant',content='Fixture response.')]))
        result=self.run_worker(['--preset','full','--config',str(config),'--fixture',str(fixture),'-p','Inspect.'])
        self.assertEqual(result.returncode,0,result.stderr.decode())
        self.assertIn(b'Fixture response.',result.stdout)
        result=self.run_worker(['--preset','full','--config',str(config),'--list-tools'])
        self.assertEqual(result.returncode,0,result.stderr.decode())
        self.assertEqual(self.policies(),[])

    def test_task_child_does_not_create_its_own_credentialed_transport(self):
        task=self.home/'task.json'
        task.write_text(json.dumps(dict(version=1,id='child',invocation_id='one',objective='Inspect workspace.')))
        # An absent model fails before any HTTP network call on the inherited
        # direct route. An accidental automatic broker would replace this with
        # its default model and instead reach the OAuth credential boundary.
        result=self.run_worker(['--task',str(task)])
        self.assertNotEqual(result.returncode,0)
        body=json.loads(result.stdout)
        self.assertEqual(body['status'],'failed')
        self.assertIn('set HRNS_MODEL',json.dumps(body))
        self.assertEqual(self.policies(),[])

    def test_explicit_http_route_is_used_without_automatic_broker(self):
        received=[]
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_POST(self):
                received.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
                body=json.dumps(dict(choices=[dict(message=dict(role='assistant',content='HTTP routed'),finish_reason='stop')],usage=dict(total_tokens=1))).encode()
                self.send_response(200);self.send_header('Content-Type','application/json')
                self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
        server=http.server.HTTPServer(('127.0.0.1',0),Handler)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        self.addCleanup(server.server_close);self.addCleanup(server.shutdown)
        config=self.home/'config.json';config.write_text(json.dumps(dict(base_url=f'http://127.0.0.1:{server.server_port}/v1',model='http-test')))
        result=self.run_worker(['--config',str(config),'-p','Inspect.'])
        self.assertEqual(result.returncode,0,result.stderr.decode())
        self.assertIn(b'HTTP routed',result.stdout)
        self.assertEqual(received[0]['model'],'http-test')
        self.assertEqual(self.policies(),[])

    def test_explicit_socket_route_is_used_without_automatic_broker(self):
        directory=self.home/'endpoint';directory.mkdir(mode=0o700)
        path=directory/'inference.sock'
        listener=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM);listener.bind(str(path));listener.listen(1);listener.settimeout(10)
        self.addCleanup(listener.close)
        received=[];errors=[]
        def read(stream,n):
            result=b''
            while len(result)<n:
                chunk=stream.recv(n-len(result))
                if not chunk:raise EOFError('incomplete frame')
                result+=chunk
            return result
        def serve():
            try:
                while True:
                    stream,_=listener.accept()
                    with stream:
                        size=struct.unpack('!I',read(stream,4))[0]
                        request=json.loads(read(stream,size))
                        if request.get('hrns_control')=='budget_status':
                            body=json.dumps(dict(hrns_control='budget_status',requests_remaining=8,
                                token_threshold_remaining=10000,estimated_total_tokens=False)).encode()
                        else:
                            received.append(request)
                            body=json.dumps(dict(status='completed',error=None,output=[dict(type='message',role='assistant',
                                content=[dict(type='output_text',text='Socket routed')])],usage=dict(total_tokens=1))).encode()
                        stream.sendall(struct.pack('!I',len(body))+body)
                        if request.get('hrns_control')!='budget_status':break
            except Exception as error:errors.append(type(error).__name__)
        thread=threading.Thread(target=serve,daemon=True);thread.start()
        config=self.home/'config.json';config.write_text(json.dumps(dict(broker_socket=str(path),model='socket-test')))
        result=self.run_worker(['--config',str(config),'-p','Inspect.']);thread.join(timeout=2)
        self.assertEqual(result.returncode,0,result.stderr.decode())
        self.assertEqual(errors,[])
        self.assertEqual(received[0]['model'],'socket-test')
        self.assertIn(b'Socket routed',result.stdout)
        self.assertEqual(self.policies(),[])

    def test_budget_stop_returns_nonzero_without_model_request(self):
        path=self.home/'budget.sock'
        listener=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
        listener.bind(str(path));listener.listen(4);listener.settimeout(5)
        self.addCleanup(listener.close)
        received=[];errors=[]
        def read(stream,n):
            data=b''
            while len(data)<n:
                part=stream.recv(n-len(data))
                if not part:raise EOFError('incomplete frame')
                data+=part
            return data
        def serve():
            try:
                for _ in range(2):
                    stream,_=listener.accept()
                    with stream:
                        size=struct.unpack('!I',read(stream,4))[0]
                        received.append(json.loads(read(stream,size)))
                        body=json.dumps(dict(hrns_control='budget_status',requests_remaining=0,
                            token_threshold_remaining=0,estimated_total_tokens=False)).encode()
                        stream.sendall(struct.pack('!I',len(body))+body)
            except Exception as error:errors.append(type(error).__name__)
        thread=threading.Thread(target=serve,daemon=True);thread.start()
        config=self.home/'config.json'
        config.write_text(json.dumps(dict(broker_socket=str(path),max_requests=8,max_total_tokens=10000)))
        result=self.run_worker(['--config',str(config),'-p','Do the task.'])
        json_result=self.run_worker(['--config',str(config),'--json','Do the task.'])
        thread.join(timeout=2)
        self.assertEqual(errors,[])
        self.assertEqual(received,[{'hrns_control':'budget_status'}]*2)
        self.assertNotEqual(result.returncode,0)
        self.assertIn(b'incomplete or unverified',result.stdout)
        self.assertIn(b'broker budget exhausted',result.stderr)
        self.assertNotEqual(json_result.returncode,0)
        events=[json.loads(line) for line in json_result.stdout.splitlines()]
        outcomes=[event for event in events if event.get('type')=='agent_outcome']
        self.assertEqual(len(outcomes),1)
        self.assertEqual(outcomes[0]['status'],'partial')
        self.assertEqual(outcomes[0]['reason'],'quota_exhausted')
        self.assertIn('incomplete or unverified',outcomes[0]['response'])

    def test_broker_refusal_after_positive_status_returns_durable_partial(self):
        path=self.home/'budget-mid-request.sock'
        listener=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
        listener.bind(str(path));listener.listen(4);listener.settimeout(5)
        self.addCleanup(listener.close)
        received=[];errors=[]
        def read(stream,n):
            data=b''
            while len(data)<n:
                part=stream.recv(n-len(data))
                if not part:raise EOFError('incomplete frame')
                data+=part
            return data
        def serve():
            try:
                while True:
                    stream,_=listener.accept()
                    with stream:
                        size=struct.unpack('!I',read(stream,4))[0]
                        request=json.loads(read(stream,size));received.append(request)
                        if request.get('hrns_control')=='budget_status':
                            reply=dict(hrns_control='budget_status',requests_remaining=4,
                                token_threshold_remaining=50000,estimated_total_tokens=False)
                        else:
                            reply=dict(error=dict(kind='budget',message='synthetic admission refusal',
                                retryable=False))
                        body=json.dumps(reply).encode()
                        stream.sendall(struct.pack('!I',len(body))+body)
                        if 'error' in reply:break
            except Exception as error:errors.append(type(error).__name__)
        thread=threading.Thread(target=serve,daemon=True);thread.start()
        config=self.home/'config.json'
        config.write_text(json.dumps(dict(broker_socket=str(path),model='socket-test',max_requests=8,
            max_total_tokens=70000)))
        result=self.run_worker(['--config',str(config),'--json','-p','Edit source.'])
        thread.join(timeout=2)
        self.assertEqual(errors,[])
        self.assertTrue(any(item.get('hrns_control')=='budget_status' for item in received))
        self.assertEqual(sum(item.get('hrns_control')!='budget_status' for item in received),1,
            (received,result.stdout[-400:],result.stderr[-400:]))
        self.assertNotEqual(result.returncode,0)
        outcomes=[json.loads(line) for line in result.stdout.splitlines()
            if b'"type":"agent_outcome"' in line]
        self.assertEqual(len(outcomes),1)
        self.assertEqual(outcomes[0]['status'],'partial')
        self.assertEqual(outcomes[0]['reason'],'admission_refused')
        self.assertNotIn('synthetic admission refusal',result.stdout.decode())

    def test_json_runtime_error_reports_unknown_effects(self):
        fixture=self.home/'empty.json';fixture.write_text('[]')
        result=self.run_worker(['--fixture',str(fixture),'--json','-p','Inspect.'])
        self.assertNotEqual(result.returncode,0)
        events=[json.loads(line) for line in result.stdout.splitlines()]
        outcomes=[event for event in events if event.get('type')=='agent_outcome']
        self.assertEqual(outcomes,[dict(type='agent_outcome',status='unknown',reason='runtime_error')])
        self.assertEqual(self.policies(),[])


if __name__=='__main__':unittest.main()
