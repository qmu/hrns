"""Real networkless Chromium + parent mTLS broker. Python is only the test driver."""
import http.server
import http.cookies
import hashlib
import json
import os
import shlex
import signal
import socket
from pathlib import Path
import ssl
import subprocess
import tempfile
import threading
import time
import unittest
from urllib.parse import parse_qs

from test_native_secret_broker import certificates
from test_native_web import Server, call, finish

ROOT=Path(__file__).resolve().parents[1]
BIN=Path(os.environ.get('HRNS_SECRET_BIN',ROOT/'target/debug/hrns'))
IMAGE=os.environ.get('HRNS_NATIVE_PIPELINE_IMAGE')
DOCKER=os.environ.get('HRNS_NATIVE_DOCKER_PROGRAM','/usr/local/bin/docker')
CHROME='/opt/ms-playwright/chromium-1140/chrome-linux/chrome'
PASSWORD='CANARY-browser-password';COOKIE='CANARY-browser-cookie'
PDF=b'%PDF-1.4\n\x00binary browser download\xff\n%%EOF\n'

class Portal(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def do_GET(self): self.handle_request()
    def do_POST(self): self.handle_request()
    def handle_request(self):
        body=self.rfile.read(int(self.headers.get('Content-Length','0')))
        self.server.seen.append((self.command,self.path,body,bool(self.connection.getpeercert())))
        status=200;headers={};kind='text/html; charset=utf-8'
        jar=http.cookies.SimpleCookie(self.headers.get('Cookie',''))
        authenticated='session' in jar and jar['session'].value==COOKIE
        if self.path=='/login' and self.command=='GET':
            if getattr(self.server,'pause_login_get',False):
                self.server.login_get_arrived.set()
                self.server.login_get_release.wait(20)
            data=b'''<form method=post action=/login onsubmit="document.querySelector('#proof').value='dom-executed'">
            <input id=user name=user><input id=password name=password type=password>
            <input id=proof name=proof type=hidden><button id=submit>Sign in</button></form>'''
        elif self.path=='/login':
            form=parse_qs(body.decode())
            if form!=dict(user=['alice'],password=[PASSWORD],proof=['dom-executed']):
                status=403;data=b'login failed'
            else:
                self.server.arrived.set();self.server.release.wait(20)
                headers['Set-Cookie']='session='+COOKIE+'; Path=/; Secure; HttpOnly'
                data=('<a id=reports href=/reports>Reports</a><p>'+PASSWORD+'</p>').encode()
        elif self.path=='/reports' and self.command=='GET' and authenticated:
            data=b'<form method=post action=/reports><input id=period name=period><button id=search>Search</button></form>'
        elif self.path=='/reports' and authenticated and parse_qs(body.decode())==dict(period=['2026-09']):
            data=b'<ul id=results><li><a id=invoice href=/file.pdf>Invoice</a></li></ul><script>document.body.append("cookie-visible:"+document.cookie)</script>'
        elif self.path=='/file.pdf' and authenticated:
            one=getattr(self.server,'download_status_once',None)
            if one is not None:
                self.server.download_status_once=None
                status=one
                headers['Location']='/login'
                data=b'changed session'
            elif getattr(self.server,'download_status',None):
                status=self.server.download_status
                headers['Location']='/login'
                data=b'changed session'
            else:
                data=PDF;kind='application/pdf'
        elif self.path=='/snapshot-scope':
            data=('<div>OUTSIDE-NOISE '+('x'*1000)+'</div><a href=/outside>Outside</a>'
                  '<section id=focus><p>Focus verified 雪</p><input id=private value=hidden-field-value>'
                  '<a href=/inside>Inside</a><button id=focus-button>Choose</button></section>'
                  +''.join('<button>Other</button>' for _ in range(40))+'<p id=emoji>😀X</p>').encode()
        elif self.path=='/computer':
            data=b'<a href="/clicked" style="position:fixed;inset:0">Open</a>'
        elif self.path == '/computer-resources':
            outside = self.server.blocked_origin
            data = (f'<img src="{outside}/private/image?private=query">'
                    '<img src="/broken"><a href="/clicked" style="position:fixed;inset:0">Open</a>').encode()
        elif self.path == '/computer-large':
            data = b'<a href="/large" style="position:fixed;inset:0">Open large</a>'
        elif self.path == '/large':
            # Larger than the ordinary 1 MiB response bound; real article pages are.
            data = b'<!doctype html><title>large</title><p>large page</p><!--' + b'x' * 1_500_000 + b'-->'
        elif self.path == '/computer-outside':
            data = (f'<a href="{self.server.blocked_origin}/private/document?private=query"'
                    ' style="position:fixed;inset:0">Open outside</a>').encode()
        elif self.path == '/computer-post':
            data = (b'<form method="post" action="/broken">'
                    b'<button style="position:fixed;inset:0" name="proof" value="clicked">Submit</button></form>')
        elif self.path == '/broken':
            self.close_connection = True
            self.connection.shutdown(socket.SHUT_RDWR)
            return
        elif self.path=='/clicked':
            data=b'<p>Opened</p>'
        elif self.path=='/escape':
            data=b'<a id=outside href=https://127.0.0.1:1/forbidden>outside</a>'
        elif self.path=='/multipart':
            data=b'<form method=post action=/upload enctype="multipart/form-data"><input name=x value=y><button id=send>Upload</button></form>'
        elif self.path=='/csp':
            headers['Content-Security-Policy']="script-src 'none'"
            data=b'<p id=proof>script blocked</p><script>document.querySelector("#proof").textContent="script executed"</script>'
        else: status=404;data=b'not found'
        self.send_response(status);self.send_header('Content-Type',kind);self.send_header('Content-Length',str(len(data)))
        for key,value in headers.items(): self.send_header(key,value)
        self.end_headers()
        try:self.wfile.write(data)
        except (BrokenPipeError,ConnectionResetError,ssl.SSLError):pass


@unittest.skipUnless(IMAGE,'set HRNS_NATIVE_PIPELINE_IMAGE to the installed browser tool image')
class BrowserFixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.certs=tempfile.TemporaryDirectory(prefix='hrns-browser-certs-');cls.cert_dir=Path(cls.certs.name)
        certificates(cls.cert_dir)
        cls.docker_endpoint=subprocess.check_output([DOCKER,'context','inspect','--format','{{.Endpoints.docker.Host}}'],text=True,timeout=10).strip()
        if not cls.docker_endpoint.startswith('unix:///'):
            raise unittest.SkipTest('native browser control requires a local Docker socket')
    @classmethod
    def tearDownClass(cls):cls.certs.cleanup()
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='hrns-browser-',dir='/tmp');self.addCleanup(self.temp.cleanup)
        self.base=Path(self.temp.name);self.root=self.base/'workspace';self.root.mkdir()
        docker_program=self.base/'docker-test'
        docker_program.write_text('#!/bin/sh\nif [ "$1" = context ]; then printf "%s\\n" '+shlex.quote(self.docker_endpoint)+'; exit 0; fi\nexec '+shlex.quote(DOCKER)+' "$@"\n')
        docker_program.chmod(0o700)
        self.server = self.start_portal(ssl.CERT_REQUIRED)
        self.origin = f'https://127.0.0.1:{self.server.server_port}'
        (self.base/'password').write_text(PASSWORD);(self.base/'password').chmod(0o600)
        policy=dict(version=1,secrets=dict(password=dict(file=str(self.base/'password')),
            certificate=dict(file=str(self.cert_dir/'client-bundle.pem'),kind='client_cert')),
            actions=dict(portal=dict(origins=[self.origin],secrets=['password','certificate'],client_cert='certificate',ca=str(self.cert_dir/'ca.pem'))))
        self.policy=self.base/'policy.json';self.policy.write_text(json.dumps(policy));self.policy.chmod(0o600)
        self.config=self.base/'config.json';self.config.write_text(json.dumps(dict(secret_broker=str(self.policy),
            docker=dict(program=str(docker_program),images=[IMAGE],browser=dict(image=IMAGE,program=CHROME)),max_requests=4,tool_output_bytes=16384)))

    def start_portal(self, verify_mode):
        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Portal)
        self.addCleanup(server.server_close)
        server.seen = []
        server.arrived = threading.Event()
        server.release = threading.Event()
        server.pause_login_get = False
        server.login_get_arrived = threading.Event()
        server.login_get_release = threading.Event()
        server.download_status = None
        server.download_status_once = None
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(self.cert_dir/'server.pem', self.cert_dir/'server.key')
        tls.load_verify_locations(self.cert_dir/'ca.pem')
        tls.verify_mode = verify_mode
        server.socket = tls.wrap_socket(server.socket, server_side=True)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        def stop():
            server.release.set()
            server.shutdown()
            thread.join()

        self.addCleanup(stop)
        return server

    def start(self,steps, messages=None, plugins=(), browser_plugin=True, extensions=None):
        # Core loads only compaction by default; a test names the built-in modules it needs
        # (pipeline, builder) through `extensions`.
        fixture=self.base/'fixture.json';fixture.write_text(json.dumps(messages if messages is not None else [call('browser_run',dict(action='portal',steps=steps)),dict(role='assistant',content='Browser result returned.')]))
        p=subprocess.Popen([str(BIN),'--root',str(self.root),'--preset','full','--config',str(self.config),
            *(['--extensions',extensions] if extensions else []),
            *(['--plugin',str(ROOT/'recipes/browser.lua')] if browser_plugin else []),
            *[x for p in plugins for x in ('--plugin',str(p))],
            '--fixture',str(fixture),'-p','Run the browser workflow'],
            stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=dict(PATH='',HOME=str(self.base)))
        def close():
            if p.poll() is None:p.terminate()
            try:p.communicate(timeout=8)
            except subprocess.TimeoutExpired:p.kill();p.communicate(timeout=5)
        self.addCleanup(close)
        return p
    def returned(self,p):
        stdout,stderr=p.communicate(timeout=80);self.assertEqual(p.returncode,0,stderr.decode()+stdout.decode())
        events=[json.loads(line) for line in (self.root/'.hrns/main.jsonl').read_text().splitlines()]
        event=next(e for e in events if e.get('type')=='tool_end' and e.get('name')=='browser_run')
        self.assertFalse(event['is_error'],event)
        return json.loads(event['result'])
    def login_steps(self):
        return [dict(op='navigate',url=self.origin+'/login'),dict(op='fill',selector='#user',value='alice'),
            dict(op='fill',selector='#password',value='{{password}}'),dict(op='click',selector='#submit'),
            dict(op='wait',selector='#reports'),dict(op='snapshot')]
    def assert_clean(self):
        record=json.loads((self.root/'.hrns/native-executor.record').read_text())
        self.assertEqual(record['status'],'removed')
        found=subprocess.run([DOCKER,'--host',record['endpoint'],'ps','-aq','--filter','id='+record['id']],capture_output=True,timeout=10)
        self.assertEqual(found.returncode,0,found.stderr);self.assertEqual(found.stdout.strip(),b'')
        for path in self.root.rglob('*'):
            if path.is_file():
                self.assertNotIn(PASSWORD.encode(),path.read_bytes(),str(path));self.assertNotIn(COOKIE.encode(),path.read_bytes(),str(path))
class NativeBrowserTests(BrowserFixture):
    def test_computer_use_operates_real_intercepted_page(self):
        from test_native_computer_use import model, start, receipt
        # The button's effect can be independently observed through the portal.
        with model(self.base, 'answer') as (socket, requests):
            p=start(self.base,self.root,json.loads(self.config.read_text()),socket,self.origin+'/computer',4)
            try:
                out,err=p.communicate(timeout=80)
            finally:
                if p.poll() is None:
                    p.kill()
                    p.wait()
            self.assertEqual(p.returncode,0,(out,err))
            result,history=receipt(self.root)
            self.assertEqual(result['status'],'answered',result)
            self.assertEqual(len(requests),2)
            self.assertTrue(any(row[1]=='/clicked' for row in self.server.seen),self.server.seen)
            self.assertNotIn('data:image/png',history)
            self.assert_clean()

    def test_computer_login_steps_fill_command_secret(self):
        from test_native_computer_use import model, start, receipt
        script = self.base / 'fake-password'
        script.write_text('#!/bin/sh\nprintf "run\\n" >> "$1"\nprintf "%s\\n" "$2"\n')
        script.chmod(0o700)
        counter = self.base / 'fetches'
        policy = json.loads(self.policy.read_text())
        policy['secrets']['password'] = dict(command=[str(script), str(counter), PASSWORD])
        self.policy.write_text(json.dumps(policy))
        self.server.release.set()
        with model(self.base, 'answer') as (socket, requests):
            process = start(self.base, self.root, json.loads(self.config.read_text()),
                            socket, self.origin + '/computer', 4, login_steps=self.login_steps())
            try:
                out, error = process.communicate(timeout=80)
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()
            self.assertEqual(process.returncode, 0, (out, error))
            result, history = receipt(self.root)
            self.assertEqual(result['status'], 'answered', result)
            self.assertEqual(len(requests), 2)
            self.assertEqual(counter.read_text(), 'run\n')
            self.assertEqual(sum(row[:2] == ('POST', '/login') for row in self.server.seen), 1)
            self.assertNotIn(str(script), history)
            self.assertNotIn(PASSWORD.encode(), out + error)
            self.assert_clean()

    def test_snapshot_exposes_bounded_button_metadata_without_input_values(self):
        result=self.returned(self.start([dict(op='navigate',url=self.origin+'/login'),dict(op='snapshot')]))
        self.assertEqual(result['exit_code'],0,result)
        report=json.loads(result['report'])
        snapshot=report['steps'][1]['result']
        self.assertEqual(snapshot['buttons'],[dict(id='submit',name='',type='submit',text='Sign in')])
        self.assertEqual(len(snapshot['inputs']),3)
        self.assertNotIn('value',snapshot['inputs'][1])
        self.assertNotIn(PASSWORD,result['report'])
        self.assert_clean()
    def test_scoped_snapshot_reduces_noise_and_marks_clipping_without_values(self):
        result=self.returned(self.start([dict(op='navigate',url=self.origin+'/snapshot-scope'),
            dict(op='snapshot',max_text_chars=32),dict(op='snapshot',selector='#focus',max_text_chars=64),
            dict(op='snapshot',selector='#focus',max_text_chars=0),dict(op='snapshot',selector='#focus',max_text_chars=8),
            dict(op='snapshot',selector='#focus-button',max_text_chars=0),
            dict(op='snapshot',selector='#emoji',max_text_chars=1),dict(op='snapshot',selector='#emoji',max_text_chars=2)]))
        self.assertEqual(result['exit_code'],0,result)
        report=json.loads(result['report']);whole,focused,controls,clipped,button,short_emoji,emoji=[step['result'] for step in report['steps'][1:]]
        self.assertTrue(whole['text_truncated']);self.assertIn('OUTSIDE-NOISE',whole['text'])
        self.assertTrue(whole['buttons_truncated']);self.assertEqual(len(whole['buttons']),32)
        self.assertIn('Focus verified 雪',focused['text']);self.assertFalse(focused['text_truncated'])
        self.assertNotIn('OUTSIDE-NOISE',json.dumps(focused));self.assertEqual(len(focused['links']),1)
        self.assertEqual(focused['buttons'][0]['id'],'focus-button');self.assertFalse(focused['buttons_truncated'])
        self.assertFalse(focused['links_truncated']);self.assertFalse(focused['inputs_truncated'])
        self.assertEqual(button['buttons'][0]['id'],'focus-button');self.assertEqual(button['inputs'],[])
        self.assertEqual(short_emoji['text'],'');self.assertTrue(short_emoji['text_truncated'])
        self.assertEqual(emoji['text'],'😀');self.assertTrue(emoji['text_truncated'])
        self.assertEqual(controls['text'],'');self.assertTrue(controls['text_truncated'])
        self.assertEqual(len(controls['inputs']),1);self.assertNotIn('hidden-field-value',json.dumps(controls))
        self.assertTrue(clipped['text_truncated']);self.assertLessEqual(len(clipped['text']),8)
        self.assert_clean()

    def test_missing_snapshot_scope_stops_without_replaying_navigation(self):
        result=self.returned(self.start([dict(op='navigate',url=self.origin+'/snapshot-scope'),
            dict(op='snapshot',selector='#absent',timeout_ms=100),dict(op='click',selector='#focus-button')]))
        self.assertEqual(result['exit_code'],2,result)
        self.assertEqual(result['failure_kind'],'selector_not_found');self.assertEqual(result['failed_op'],'snapshot')
        self.assertTrue(result['selector_preflight_no_effect']);self.assertEqual(result['completed_ops'],['navigate'])
        self.assertTrue(result['cleanup_confirmed'])
        self.assertEqual(sum(row[:2]==('GET','/snapshot-scope') for row in self.server.seen),1)
        self.assertFalse(any(row[0]=='POST' for row in self.server.seen));self.assert_clean()

    def test_saved_browser_plan_executes_exact_native_steps(self):
        self.server.release.set()
        source=json.dumps({'action':'portal','steps':[
            {'op':'navigate','url':self.origin+'/login'},{'op':'snapshot'}]})
        (self.root/'login.browser.json').write_text(source)
        messages=[call('browser_run',{'plan_path':'login.browser.json','plan_sha256':hashlib.sha256(source.encode()).hexdigest()}),
                  dict(role='assistant',content='Browser plan returned.')]
        result=self.returned(self.start([],messages=messages,browser_plugin=False))
        self.assertEqual(result['exit_code'],0,result)
        self.assertEqual(result['plan_path'],'login.browser.json')
        self.assertEqual(result['plan_sha256'],hashlib.sha256(source.encode()).hexdigest())
        report=json.loads(result['report'])
        self.assertEqual([step['op'] for step in report['steps']],['navigate','snapshot'])
        self.assertEqual(report['steps'][1]['result']['buttons'][0]['id'],'submit')
        self.assert_clean()
    def test_agent_edits_saved_plan_before_one_pinned_browser_run(self):
        self.server.release.set()
        source=json.dumps({'action':'portal','steps':[
            {'op':'navigate','url':self.origin+'/login'},{'op':'snapshot'}]})
        changed=source.replace('{"op": "snapshot"}',
            '{"op": "fill", "selector": "#user", "value": "alice"}, {"op": "snapshot"}')
        self.assertNotEqual(changed,source)
        (self.root/'login.browser.json').write_text(source)
        messages=[call('edit',{'path':'login.browser.json','edits':[{'old':source,'new':changed}]}),
            call('browser_run',{'plan_path':'login.browser.json',
                'plan_sha256':hashlib.sha256(changed.encode()).hexdigest()}),
            dict(role='assistant',content='Revised browser plan ran.')]
        result=self.returned(self.start([],messages=messages,browser_plugin=False))
        self.assertEqual((self.root/'login.browser.json').read_text(),changed)
        self.assertEqual(result['plan_sha256'],hashlib.sha256(changed.encode()).hexdigest())
        self.assertEqual([step['op'] for step in json.loads(result['report'])['steps']],
            ['navigate','fill','snapshot'])
        self.assert_clean()
    def test_expired_daemon_lease_stops_later_browser_step(self):
        self.server.pause_login_get=True
        self.server.release.set()
        queue=self.base/'queue'
        fixture=self.base/'fixture.json'
        fixture.write_text(json.dumps([call('browser_run',{'action':'portal','steps':[
            {'op':'navigate','url':self.origin+'/login'},
            {'op':'click','selector':'#submit'}]}),
            {'role':'assistant','content':'Browser attempt finished.'}]))
        daemon=subprocess.Popen([str(BIN),'--daemon',str(queue),'--root',str(self.root),
            '--config',str(self.config),'--fixture',str(fixture)],
            stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,
            env={'PATH':'','HOME':str(self.base)})
        paused=False
        try:
            record=queue/'.hrns/queue.record'
            deadline=time.monotonic()+10
            while not record.exists() and time.monotonic()<deadline:
                if daemon.poll() is not None:self.fail('daemon exited before queue initialized')
                time.sleep(.05)
            self.assertTrue(record.exists())
            job=self.base/'job.json';job.write_text(json.dumps({'id':'lease-browser','prompt':'Run browser'}))
            submitted=subprocess.run([str(BIN),'queue',str(queue),'enqueue',str(job)],
                capture_output=True,timeout=5)
            self.assertEqual(submitted.returncode,0,submitted.stderr)
            self.assertTrue(self.server.login_get_arrived.wait(20),'browser did not reach first HTTPS request')
            os.kill(daemon.pid,signal.SIGSTOP);paused=True
            workspace_id=json.loads(record.read_text())['workspace_id']
            observed=subprocess.run([str(BIN),'coordinator-status',str(queue),workspace_id],
                capture_output=True,text=True,timeout=5)
            self.assertEqual(observed.returncode,0,observed.stderr)
            lease=json.loads(observed.stdout)
            deadline_ms=lease['deadline_ms']
            while time.time_ns()//1_000_000<=deadline_ms+250:
                time.sleep(.05)
            self.server.login_get_release.set()
            os.kill(daemon.pid,signal.SIGCONT);paused=False
            # Since c3ead3c3c a daemon that loses its lease drops ownership, reconciles the
            # running job to unknown and reacquires under a fresh generation; it does not exit.
            def result():
                found=subprocess.run([str(BIN),'queue',str(queue),'result','lease-browser'],
                    capture_output=True,text=True,timeout=5)
                return json.loads(found.stdout) if found.returncode==0 else {}
            def generation():
                found=subprocess.run([str(BIN),'coordinator-status',str(queue),workspace_id],
                    capture_output=True,text=True,timeout=5)
                return json.loads(found.stdout).get('generation',0) if found.returncode==0 else 0
            deadline=time.monotonic()+25
            while time.monotonic()<deadline and not (
                    result().get('status')=='unknown' and generation()>lease['generation']):
                time.sleep(.1)
            outcome=result()
            self.assertEqual(outcome.get('status'),'unknown',outcome)
            self.assertFalse(outcome['automatic_replay'])
            self.assertGreater(generation(),lease['generation'])
            self.assertIsNone(daemon.poll())
            # The click that would submit the form comes after the expired lease; give the
            # reacquired owner time to show that neither it nor the old browser sends it.
            time.sleep(1.5)
            self.assertFalse(any(method=='POST' for method,_,_,_ in self.server.seen),
                self.server.seen)
            self.assertEqual(result().get('status'),'unknown')
            daemon.terminate()
            stderr=daemon.communicate(timeout=8)[1]
            self.assertIn(b'coordinator lease no longer belongs to this owner',stderr)
            self.assert_clean()
        finally:
            self.server.login_get_release.set()
            if paused:os.kill(daemon.pid,signal.SIGCONT)
            if daemon.poll() is None:daemon.terminate()
            try:daemon.communicate(timeout=8)
            except subprocess.TimeoutExpired:daemon.kill();daemon.communicate(timeout=5)
    def test_changed_saved_plan_stops_before_browser_effect(self):
        source=json.dumps({'action':'portal','steps':[{'op':'navigate','url':self.origin+'/login'}]})
        stale=hashlib.sha256(source.encode()).hexdigest()
        (self.root/'login.browser.json').write_text(source+' ')
        messages=[call('browser_run',{'plan_path':'login.browser.json','plan_sha256':stale}),
                  dict(role='assistant',content='Stopped on changed plan.')]
        result=self.returned(self.start([],messages=messages,browser_plugin=False))
        self.assertIn('Saved browser plan changed',result['error'])
        self.assertEqual(self.server.seen,[])
        self.assertFalse((self.root/'.hrns/native-executor.record').exists())
    def test_web_saved_plan_runs_in_full_session_without_plugin(self):
        self.server.release.set()
        messages=[call('browser_run',{'plan_path':'login.browser.json'}),
                  dict(role='assistant',content='Browser plan returned.')]
        web=Server(self.base,messages=messages,extra=['--config',str(self.config)])
        self.addCleanup(web.close)
        plan={'action':'portal','steps':[{'op':'navigate','url':self.origin+'/login'},
                                          {'op':'snapshot'}]}
        saved=web.api('/api/browser/plan',{'path':'login.browser.json',
                                            'plan':plan,'sha256':None})
        self.assertTrue(saved['saved'])
        self.assertEqual(web.api('/api/browser/plan?path=login.browser.json')['plan'],plan)
        self.assertTrue(web.api('/api/run',{'prompt':f'Use browser_run with plan_path "login.browser.json" and plan_sha256 "{saved["sha256"]}" exactly once.'})['started'])
        self.assertEqual(web.done()['exit_code'],0)
        events=web.api('/api/events?session=main')['events']
        ended=next(event for event in events if event['type']=='tool_end' and event['name']=='browser_run')
        self.assertFalse(ended['is_error'],ended)
        result=json.loads(ended['result'])
        self.assertEqual(result['exit_code'],0,result)
        report=json.loads(result['report'])
        self.assertEqual([step['op'] for step in report['steps']],['navigate','snapshot'])
        self.assertEqual(report['steps'][1]['result']['buttons'][0]['id'],'submit')
        self.assert_clean()
    def test_real_dom_login_form_pdf_and_parent_only_credentials(self):
        steps=self.login_steps()+[dict(op='click',selector='#reports'),dict(op='wait',selector='#period'),
            dict(op='fill',selector='#period',value='2026-09'),dict(op='click',selector='#search'),
            dict(op='wait',selector='#results'),dict(op='snapshot'),dict(op='download',selector='#invoice',save_as='invoice.pdf')]
        p=self.start(steps)
        self.assertTrue(self.server.arrived.wait(25),'browser did not submit JS-dependent login')
        record=json.loads((self.root/'.hrns/native-executor.record').read_text())
        inspected=subprocess.run([DOCKER,'--host',record['endpoint'],'inspect',record['id']],capture_output=True,timeout=10,check=True)
        container=json.loads(inspected.stdout)[0]
        self.assertEqual(container['HostConfig']['NetworkMode'],'none')
        self.assertNotIn(str(self.root),[m.get('Source') for m in container['Mounts']])
        self.assertNotIn(str(self.cert_dir),inspected.stdout.decode())
        self.assertNotIn(PASSWORD,inspected.stdout.decode());self.assertNotIn(COOKIE,inspected.stdout.decode())
        self.server.release.set()
        result=self.returned(p)
        self.assertEqual(result['exit_code'],0,result)
        report=json.loads(result['report']);self.assertEqual(report['status'],'completed',report)
        self.assertEqual((self.root/'invoice.pdf').read_bytes(),PDF)
        self.assertTrue(all(row[3] for row in self.server.seen))
        self.assertEqual(sum(row[:2]==('POST','/login') for row in self.server.seen),1)
        self.assertEqual(sum(row[:2]==('POST','/reports') for row in self.server.seen),1)
        self.assertIn('cookie-visible:',result['report'])
        self.assertIn('[redacted]',result['report'])
        self.assert_clean()
    def test_download_http_redirect_preserves_no_publication_receipt(self):
        self.server.release.set()
        self.server.download_status=302
        steps=self.login_steps()+[dict(op='click',selector='#reports'),dict(op='wait',selector='#period'),
            dict(op='fill',selector='#period',value='2026-09'),dict(op='click',selector='#search'),
            dict(op='wait',selector='#results'),dict(op='download',selector='#invoice',save_as='invoice.pdf')]
        result=self.returned(self.start(steps))
        self.assertTrue(result.get('report'),{k:result.get(k) for k in ('exit_code','failure_kind','stopped_at','error','http_status','publication')})
        report=json.loads(result['report'])
        self.assertEqual(result['failure_kind'],'http_non_success',result)
        self.assertEqual(result['http_status'],302)
        self.assertEqual(result['publication'],'none')
        self.assertEqual(report['failed_step'],{'index':len(steps)-1,'op':'download',
            'http_status':302,'publication':'none'})
        self.assertFalse((self.root/'invoice.pdf').exists())
        self.assertTrue(result['cleanup_confirmed'])
        self.assert_clean()
    def test_download_get_uses_parent_configured_reauthentication(self):
        self.server.release.set()
        self.server.download_status_once=302
        policy=json.loads(self.policy.read_text())
        policy['actions']['portal']['login']={'url':self.origin+'/login','method':'POST',
            'form':{'user':'alice','password':'{{password}}','proof':'dom-executed'}}
        self.policy.write_text(json.dumps(policy))
        steps=self.login_steps()+[dict(op='click',selector='#reports'),dict(op='wait',selector='#period'),
            dict(op='fill',selector='#period',value='2026-09'),dict(op='click',selector='#search'),
            dict(op='wait',selector='#results'),dict(op='download',selector='#invoice',save_as='invoice.pdf')]
        result=self.returned(self.start(steps))
        self.assertEqual(result['exit_code'],0,result)
        report=json.loads(result['report'])
        self.assertEqual(report['status'],'completed')
        self.assertTrue(report['steps'][-1]['result']['reauthentication_attempted'])
        self.assertEqual((self.root/'invoice.pdf').read_bytes(),PDF)
        self.assertEqual(sum(row[:2]==('POST','/login') for row in self.server.seen),2)
        self.assertEqual(sum(row[:2]==('GET','/file.pdf') for row in self.server.seen),2)
        self.assert_clean()
    def test_invalid_selector_stops_without_replaying_login(self):
        self.server.release.set()
        p=self.start([dict(op='navigate',url=self.origin+'/login'),dict(op='click',selector='[')]+self.login_steps())
        result=self.returned(p)
        self.assertEqual(result['exit_code'],2,result)
        report=json.loads(result['report']);self.assertEqual(report['stopped_at'],1)
        self.assertEqual(sum(row[:2]==('GET','/login') for row in self.server.seen),1)
        self.assertFalse(any(row[0]=='POST' for row in self.server.seen));self.assert_clean()

    def test_missing_click_selector_reports_step_failure_before_global_deadline(self):
        self.server.release.set()
        steps=[dict(op='navigate',url=self.origin+'/reports'),
               dict(op='click',selector='#missing',timeout_ms=250)]
        result=self.returned(self.start(steps))
        self.assertEqual(result['exit_code'],2,result)
        self.assertEqual(result['failure_kind'],'selector_not_found')
        self.assertEqual(result['stopped_at'],1)
        self.assertEqual(result['completed_ops'],['navigate'])
        self.assertEqual(result['failed_op'],'click')
        self.assertTrue(result['selector_preflight_no_effect'])
        self.assertFalse(result['timed_out'])
        self.assertTrue(result['cleanup_confirmed'])
        self.assertEqual(sum(row[:2]==('GET','/reports') for row in self.server.seen),1)
        self.assertFalse(any(row[0]=='POST' for row in self.server.seen))
        self.assert_clean()

    def test_unknown_action_returns_bounded_failure_kind(self):
        self.server.release.set()
        messages=[call('browser_run',dict(action='unconfigured',steps=[dict(op='navigate',url=self.origin+'/login')])),
                  dict(role='assistant',content='Browser result returned.')]
        result=self.returned(self.start([],messages=messages))
        self.assertEqual(result['exit_code'],2,result)
        self.assertEqual(result['failure_kind'],'unknown_action')
        self.assertEqual(result['stopped_at'],0)
        self.assert_clean()
    def test_cross_origin_navigation_is_refused_by_parent(self):
        p=self.start([dict(op='navigate',url=self.origin+'/escape'),dict(op='click',selector='#outside'),dict(op='wait',selector='#unreachable')])
        result=self.returned(p)
        self.assertEqual(result['exit_code'],2,result)
        self.assertEqual(result['error'], 'origin not allowed for action')
        self.assertEqual(result['failure_kind'], 'origin_denied')
        self.assert_clean()

    def test_sigkill_during_form_post_cleans_browser_without_replay(self, delegated=False):
        report_path=None;report=None
        if delegated:
            (self.root/'job.json').write_text(json.dumps(dict(action='portal',steps=self.login_steps())))
            (self.root/'acquire.lua').write_text("hrns.tool{name='acquire',description='Browser acquisition',parameters=hrns.object({},{}),run=function() local r=host.exec({'hrns-browser',host.read('job.json')},60);return r.stdout end}")
            (self.root/'pipeline.json').write_text(json.dumps(dict(id='killed-browser',output_prefix='runs',steps=[
                dict(id='login',objective='Call acquire.',preset='minimum',image=IMAGE,plugins=['acquire.lua'],
                     inputs=[{'from':'job.json','to':'job.json'}],outputs=[])])))
            p=self.start([],messages=[call('run_pipeline',dict(specification='pipeline.json')),call('acquire',{}),finish()],
                extensions='+pipeline')
            report_path=self.root/'runs/killed-browser-main-1/report.json'
        else:p=self.start(self.login_steps())
        self.assertTrue(self.server.arrived.wait(25),'browser did not submit login')
        action=json.loads((self.root/'.hrns/native-actions.record').read_text())
        self.assertEqual(action['current']['outcome'],'unknown')
        self.assertEqual(action['current']['method'],'POST')
        if delegated:
            report=json.loads(report_path.read_text());row=report['steps'][0]
            self.assertEqual(row['status'],'running')
            self.assertEqual(action['current']['delegation'],dict(kind='native_delegation_observation_v1',
                task_id=row['id'],invocation_id=row['invocation_id']))
        p.kill();p.communicate(timeout=5);self.server.release.set()
        messages=([call('resume_pipeline',dict(report='runs/killed-browser-main-1/report.json'))] if delegated else [])
        fresh=self.base/'fresh.json';fresh.write_text(json.dumps(messages+[dict(role='assistant',content='Recovery inspected.')]))
        resumed=subprocess.run([str(BIN),'--root',str(self.root),'--preset','full','--config',str(self.config),
            *(['--extensions','+pipeline'] if delegated else []),
            '--fixture',str(fresh),'-p','Inspect recovery'],env=dict(PATH='',HOME=str(self.base)),capture_output=True,timeout=30)
        self.assertEqual(resumed.returncode,0,resumed.stderr)
        self.assertEqual(sum(row[:2]==('POST','/login') for row in self.server.seen),1)
        action=json.loads((self.root/'.hrns/native-actions.record').read_text())
        self.assertEqual(action['current']['method'],'POST')
        self.assertEqual(action['current']['outcome'],'unknown')
        events=[json.loads(line) for line in (self.root/'.hrns/main.jsonl').read_text().splitlines()]
        notice=next(e for e in events if e.get('type')=='secret_recovery')
        self.assertEqual(notice['recovery']['last_unknown']['method'],'POST')
        self.assertFalse(notice['recovery']['automatic_replay'])
        if delegated:
            self.assertEqual(json.loads(report_path.read_text()),report)
            self.assertEqual(notice['recovery']['last_unknown']['delegation'],action['current']['delegation'])
        self.assert_clean()

    def test_delegated_browser_sigkill_preserves_pipeline_identity_without_replay(self):
        self.test_sigkill_during_form_post_cleans_browser_without_replay(delegated=True)

    def test_multipart_is_rejected_before_sending_partial_body(self):
        result=self.returned(self.start([dict(op='navigate',url=self.origin+'/multipart'),
            dict(op='click',selector='#send'),dict(op='wait',selector='#uploaded')]))
        self.assertEqual(result['exit_code'],2,result)
        self.assertIn('multipart browser request unsupported',result['error'])
        self.assertFalse(any(row[0]=='POST' for row in self.server.seen));self.assert_clean()

    def test_builder_revises_browser_candidate_and_deploys_retained_source(self):
        self.server.release.set()
        config=json.loads(self.config.read_text());config['max_requests']=16
        self.config.write_text(json.dumps(config))
        steps=self.login_steps()+[dict(op='click',selector='#reports'),dict(op='wait',selector='#period'),
            dict(op='fill',selector='#period',value='2026-09'),dict(op='click',selector='#search'),
            dict(op='wait',selector='#results'),dict(op='download',selector='#invoice',save_as='invoice.pdf')]
        (self.root/'job.json').write_text(json.dumps(dict(action='portal',steps=steps)))
        expected=hashlib.sha256(PDF).hexdigest()
        (self.root/'training.json').write_text(json.dumps(dict(objective='Generate a browser acquisition plugin that reads job.json.',
            rounds=2,output_prefix='training',image=IMAGE,child_max_requests=2,
            cases=[dict(objective='Use acquire, then finish truthfully.',inputs=[{'from':'job.json','to':'job.json'}],
                outputs=[dict(path='invoice.pdf',expected_sha256=expected)])])))
        source="""hrns.tool{name='acquire',description='Acquire PDFs using the browser',parameters=hrns.object({},{}),run=function()
assert(not pcall(host.read,'training.json'))
local job=hrns.decode(host.read('job.json'))
%s
local r=host.exec({'hrns-browser',hrns.encode(job)},60)
return {exit_code=r.exit_code,report=r.stdout,error=r.stderr,cleanup_confirmed=r.cleanup_confirmed}
end}
"""
        bad=source%"job.steps[4].selector='['"
        good=source%"-- preserve configured selectors"
        hook=self.base/'observe.lua';hook.write_text("""local n=0;local model=hrns.model
hrns.model=function(state,request,...)
if state.id:find('-builder',1,true) then n=n+1;host.write('generation-'..n..'.json',hrns.encode(request.messages)) end
return model(state,request,...)
end
""")
        (self.root/'pipeline.json').write_text(json.dumps(dict(id='acquired',output_prefix='runs',steps=[dict(
            id='download',objective='Use acquire, then finish.',preset='minimum',image=IMAGE,
            plugins=['training/main-1/best.lua'],inputs=[{'from':'job.json','to':'job.json'}],outputs=['invoice.pdf'])])))
        partial=call('finish',dict(status='partial',reason_code='browser_failed',
            summary='Browser DOM operation failed at login submit; invalid selector.',handoff='Correct the submit selector.',changed_paths=[]))
        messages=[call('build_harness',dict(specification='training.json')),
            dict(role='assistant',content='```lua\n'+bad+'```'),call('acquire',{}),partial,
            dict(role='assistant',content='```lua\n'+good+'```'),call('acquire',{}),finish(),
            call('run_pipeline',dict(specification='pipeline.json')),call('acquire',{}),finish(),
            dict(role='assistant',content='Training and deployment returned.')]
        process=self.start([],messages=messages,plugins=[hook],extensions='+builder,+pipeline')
        stdout,stderr=process.communicate(timeout=100)
        self.assertEqual(process.returncode,0,stderr.decode()+stdout.decode())
        report=json.loads((self.root/'training/main-1/report.json').read_text())
        self.assertTrue(report['accepted'],report);self.assertEqual(report['best']['round'],2)
        self.assertEqual([r['passed'] for r in report['rounds']],[0,1])
        feedback=report['rounds'][0]['cases'][0]['child_feedback']
        self.assertFalse(feedback['verified']);self.assertIn('invalid selector',feedback['summary'])
        receipt=report['rounds'][0]['cases'][0]['executor_receipts'][0]
        self.assertEqual(receipt['surface'],'browser')
        self.assertEqual(receipt['exit_code'],2)
        self.assertEqual(receipt['cleanup_confirmed'],True)
        self.assertNotIn('stdout',receipt);self.assertNotIn('stderr',receipt)
        prompts=(self.root/'generation-2.json').read_text()
        self.assertIn('hrns-browser',prompts);self.assertIn('invalid selector',prompts)
        self.assertIn('unverified data',prompts)
        self.assertIn('executor_receipts',prompts)
        self.assertEqual((self.root/'training/main-1/best.lua').read_text(),good)
        saved=list((self.root/'runs').glob('*/download/output-1'))
        self.assertEqual(len(saved),1);self.assertEqual(saved[0].read_bytes(),PDF)
        pipeline=json.loads((saved[0].parent.parent/'report.json').read_text())
        journal=json.loads((self.root/'.hrns/native-actions.record').read_text())
        observations=[round['cases'][0]['executor_receipts'][0] for round in report['rounds']]
        observations.append(pipeline['steps'][0]['executor_receipts'][0])
        previous=0
        for execution in observations:
            self.assertEqual(execution['surface'],'browser')
            self.assertIsInstance(execution.get('action_receipt'),dict,execution)
            observation=execution['action_receipt']
            self.assertEqual(observation['journal_id'],journal['journal_id'])
            self.assertEqual(observation['first_sequence'],previous+1)
            self.assertGreaterEqual(observation['last_sequence'],observation['first_sequence'])
            self.assertEqual(observation['first_operation'],f"{journal['journal_id']}:{observation['first_sequence']}")
            self.assertEqual(observation['last_operation'],f"{journal['journal_id']}:{observation['last_sequence']}")
            self.assertEqual(observation['last_outcome'],'http_response_received')
            self.assertFalse(observation['automatic_replay'])
            self.assertNotIn(PASSWORD,json.dumps(observation))
            self.assertNotIn(COOKIE,json.dumps(observation))
            previous=observation['last_sequence']
        self.assertEqual(previous,journal['sequence'])
        self.assertEqual(sum(row[:2]==('POST','/login') for row in self.server.seen),2)
        self.assert_clean()

    def test_site_content_security_policy_reaches_real_browser(self):
        result=self.returned(self.start([dict(op='navigate',url=self.origin+'/csp'),dict(op='snapshot')]))
        self.assertEqual(result['exit_code'],0,result)
        self.assertIn('script blocked',result['report'])
        self.assertNotIn('script executed',result['report']);self.assert_clean()


if __name__=='__main__':unittest.main()
