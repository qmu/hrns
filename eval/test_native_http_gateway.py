"""Native HTTP boundary with empty auth: no provider network or credentials."""
import http.client
import json
import os
from pathlib import Path
import select
import socket
import subprocess
import tempfile
import time
import unittest
from urllib.parse import urlsplit

BIN=Path(os.environ.get('HRNS_NATIVE_HTTP_BIN',Path(__file__).resolve().parents[1]/'target/debug/hrns'))


class NativeHttpGatewayTests(unittest.TestCase):
    def test_explicit_thinking_refuses_child_override_and_cli_fallback(self):
        self.proc.terminate();self.proc.wait(timeout=8);self.proc.stdout.close()
        command=list(self.command)
        command[command.index('--model')+1]='claude-fixture'
        command+=['--anthropic-thinking','adaptive']
        self.proc=subprocess.Popen(command,stdout=subprocess.PIPE,stderr=self.err,env=dict(PATH='',HOME=str(self.base)))
        self.assertTrue(select.select([self.proc.stdout],[],[],8)[0])
        self.assertEqual(self.proc.stdout.readline(),b'Private native gateway ready\n')
        self.access=json.loads((self.run/'http-access.json').read_text());self.url=urlsplit(self.access['base_url'])
        body=dict(model='claude-fixture',input=[],tools=[],reasoning=dict(effort='low'),store=False,
                  stream=True,include=['reasoning.encrypted_content'],max_output_tokens=32)
        body['_hrns_anthropic_thinking']='adaptive'
        self.assertEqual(self.request(json.dumps(body))[0],400)
        self.assertEqual(list(self.auth.iterdir()),[])
        del body['_hrns_anthropic_thinking']
        self.assertEqual(self.request(json.dumps(body))[0],401)
        self.assertFalse((self.run/'inference/budget.json').exists())
        self.assertEqual(list((self.run/'inference').glob('request-*.json')),[])
        self.assertIsNone(self.proc.poll())

    def test_restart_rotates_capability_and_retains_charged_failed_budget(self):
        body=dict(model='fixture',input=[],tools=[],reasoning=dict(effort='low'),store=False,stream=True,include=['reasoning.encrypted_content'],**self.output_limit_field)
        self.assertEqual(self.request(json.dumps(body))[0],401)
        old=self.access['token']
        # Store waits up to 30 s for a busy lock (3c78a74b) before refusing.
        duplicate=subprocess.run(self.command,env=dict(PATH='',HOME=str(self.base)),capture_output=True,timeout=40)
        self.assertNotEqual(duplicate.returncode,0);self.assertIsNone(self.proc.poll())
        self.assertEqual(json.loads((self.run/'http-access.json').read_text())['token'],old)
        self.proc.terminate();self.proc.wait(timeout=8);self.proc.stdout.close()
        self.assertFalse((self.run/'http-access.json').exists())
        self.proc=subprocess.Popen(self.command,stdout=subprocess.PIPE,stderr=self.err,env=dict(PATH='',HOME=str(self.base)))
        self.assertTrue(select.select([self.proc.stdout],[],[],8)[0])
        self.assertEqual(self.proc.stdout.readline(),b'Private native gateway ready\n')
        self.access=json.loads((self.run/'http-access.json').read_text());self.url=urlsplit(self.access['base_url'])
        self.assertNotEqual(self.access['token'],old)
        self.assertEqual(self.request(json.dumps(body),token=old)[0],400)
        self.assertEqual(json.loads((self.run/'inference/budget.json').read_text())['requests'],1)
        self.assertEqual(self.request(json.dumps(body))[0],401)
        self.assertEqual(self.request(json.dumps(body))[0],402)
        self.assertEqual(json.loads((self.run/'inference/budget.json').read_text())['requests'],2)
        log=(self.base/'stderr').read_text()
        self.assertNotIn(old,log);self.assertNotIn(self.access['token'],log)

    # Strict hrns requires an explicit output ceiling; native client profiles
    # (Codex/OpenCode) never send one and reject it as an unsupported field.
    @property
    def output_limit_field(self):
        return {} if getattr(self,'gateway_extra',[]) else dict(max_output_tokens=2048)

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='hrns-native-http-',dir='/tmp')
        self.base=Path(self.temp.name);self.auth=self.base/'auth';self.auth.mkdir(mode=0o700)
        self.run=self.base/'run';self.err=(self.base/'stderr').open('wb')
        self.command=[str(BIN),'control','gateway','--auth-dir',str(self.auth),'--run-dir',str(self.run),
            '--model','fixture','--max-requests','2','--max-tokens','1000']
        self.command+=getattr(self,'gateway_extra',[])
        self.proc=subprocess.Popen(self.command,stdout=subprocess.PIPE,stderr=self.err,
            env=dict(PATH='',HOME=str(self.base)))
        self.addCleanup(self.close)
        self.assertTrue(select.select([self.proc.stdout],[],[],8)[0])
        self.assertEqual(self.proc.stdout.readline(),b'Private native gateway ready\n')
        self.access=json.loads((self.run/'http-access.json').read_text());self.url=urlsplit(self.access['base_url'])

    def close(self):
        if self.proc.poll() is None:self.proc.terminate()
        self.proc.wait(timeout=8);self.proc.stdout.close();self.err.close();self.temp.cleanup()

    def request(self,body,token=None,extra_headers=None):
        conn=http.client.HTTPConnection('127.0.0.1',self.url.port,timeout=8)
        conn.request('POST','/v1/responses',body=body,headers={'Authorization':'Bearer '+(token or self.access['token']),'Content-Type':'application/json',**(extra_headers or {})})
        response=conn.getresponse();data=response.read();conn.close()
        return response.status,json.loads(data)

    def test_budget_query_uses_the_same_ledger_without_auth_or_admission(self):
        query=json.dumps({'hrns_control':'budget_status'})
        budget=self.run/'inference/budget.json'
        before=budget.read_bytes() if budget.exists() else None
        auth_before=list(self.auth.iterdir())
        expected={'hrns_control':'budget_status','requests_remaining':2,
                  'token_threshold_remaining':1000,'estimated_total_tokens':False,
                  'ledger_id':json.loads((self.run/'inference/ledger-identity.json').read_text())['ledger_id'],
                  'in_flight_requests':0,'observed_settlement_state':'settled'}
        for _ in range(3):
            self.assertEqual(self.request(query),(200,expected))
        self.assertEqual(self.request(query,token='untrusted')[0],400)
        self.assertEqual(self.request(query,extra_headers={'Anthropic-Version':'2023-06-01'})[0],400)
        self.assertEqual(budget.read_bytes() if budget.exists() else None,before)
        self.assertEqual(list(self.auth.iterdir()),auth_before)
        self.assertEqual(list((self.run/'inference').glob('request-*.json')),[])
        self.assertIsNone(self.proc.poll())

    def test_scope_control_uses_authenticated_http_without_provider_admission(self):
        request=dict(hrns_control='scope_open',max_requests=1,max_tokens=96,deadline=int(time.time())+60)
        status,unsupported=self.request(json.dumps(request))
        self.assertEqual(status,200);self.assertEqual(unsupported['error']['kind'],'policy')
        self.proc.terminate();self.proc.wait(timeout=8);self.proc.stdout.close()
        self.command[self.command.index('--model')+1]='claude-fixture'
        self.run=self.base/'scoped-run';self.command[self.command.index('--run-dir')+1]=str(self.run)
        self.command+=['--input-token-bound','64','--max-output-tokens','32']
        self.proc=subprocess.Popen(self.command,stdout=subprocess.PIPE,stderr=self.err,env=dict(PATH='',HOME=str(self.base)))
        self.assertTrue(select.select([self.proc.stdout],[],[],8)[0]);self.assertEqual(self.proc.stdout.readline(),b'Private native gateway ready\n')
        self.access=json.loads((self.run/'http-access.json').read_text());self.url=urlsplit(self.access['base_url'])
        status,opened=self.request(json.dumps(request));self.assertEqual(status,200)
        close=dict(hrns_control='scope_close',ledger_id=opened['ledger_id'],scope_id=opened['scope']['scope_id'])
        status,closed=self.request(json.dumps(close));self.assertEqual(status,200);self.assertTrue(closed['usage_complete'])
        self.assertEqual(closed['scope']['requests'],0);self.assertEqual(closed['scope']['tokens'],0)
        self.assertEqual(closed['task_acceptance'],'not_assessed')
        body=dict(model='claude-fixture',input=[],reasoning=dict(effort='low'),store=False,stream=True,include=['reasoning.encrypted_content'],max_output_tokens=32)
        status,rejected=self.request(json.dumps(dict(hrns_scope=dict(ledger_id=opened['ledger_id'],scope_id=opened['scope']['scope_id']),request=body)))
        self.assertEqual(status,400);self.assertEqual(rejected['error']['message'],'scope request rejected; not retried')
        self.assertEqual(list(self.auth.iterdir()),[])
        self.assertEqual(json.loads((self.run/'inference/budget.json').read_text())['requests'],0)
        if os.environ.get('HRNS_SCOPE_HTTP_EVIDENCE'):
            out=Path(os.environ['HRNS_SCOPE_HTTP_EVIDENCE']);out.mkdir(parents=True,exist_ok=False)
            (out/'observations.json').write_text(json.dumps(dict(opened=opened,closed=closed,rejected=rejected,provider_admissions=0),indent=2)+'\n')

    def test_budget_query_retains_the_charged_failed_request(self):
        body=dict(model='fixture',input=[],tools=[],reasoning=dict(effort='low'),store=False,
                  stream=True,include=['reasoning.encrypted_content'],**self.output_limit_field)
        self.assertEqual(self.request(json.dumps(body))[0],401)
        path=self.run/'inference/budget.json'
        before=path.read_bytes();budget=json.loads(before)
        self.assertEqual(budget['requests'],1)
        self.assertTrue(budget['estimated'])
        for _ in range(2):
            status,result=self.request(json.dumps({'hrns_control':'budget_status'}))
            self.assertEqual(status,200)
            self.assertEqual(result['requests_remaining'],1)
            self.assertEqual(result['token_threshold_remaining'],max(0,1000-budget['tokens']))
            self.assertTrue(result['estimated_total_tokens'])
        self.assertEqual(path.read_bytes(),before)

    def test_messages_headers_are_rejected_before_auth_or_budget_admission(self):
        body=json.dumps(dict(model='fixture',input=[],tools=[],reasoning=dict(effort='low'),store=False,
            stream=True,include=['reasoning.encrypted_content'],**self.output_limit_field))
        budget_path=self.run/'inference/budget.json'
        before=budget_path.read_bytes() if budget_path.exists() else None
        auth_before=list(self.auth.iterdir())
        for headers in [{'Anthropic-Version':'2023-06-01'}, {'anthropic-beta':'per-turn-control-2026-07-01'}]:
            status,result=self.request(body,extra_headers=headers)
            self.assertEqual(status,400)
            self.assertEqual(result['error']['kind'],'gateway')
            self.assertEqual(budget_path.read_bytes() if budget_path.exists() else None,before)
            self.assertEqual(list(self.auth.iterdir()),auth_before)
        self.assertEqual(self.request(body)[0],401)
        self.assertEqual(json.loads((self.run/'inference/budget.json').read_text())['requests'],1)

    def test_fixed_native_policy_rejects_before_auth_and_valid_request_reports_missing_auth(self):
        request=dict(model='fixture',input=[],tools=[],reasoning=dict(effort='low'),store=False,stream=True,include=['reasoning.encrypted_content'],**self.output_limit_field)
        self.assertEqual(self.request(json.dumps(request))[0],401)
        request['model']='outside-policy'
        self.assertEqual(self.request(json.dumps(request))[0],400)
        budget=json.loads((self.run/'inference/budget.json').read_text())
        self.assertEqual(budget['requests'],1)
        self.assertTrue(budget['estimated'])
        self.assertEqual(list((self.run/'inference').glob('request-*.json')),[])
        request['model']='fixture'
        self.assertEqual(self.request(json.dumps(request))[0],401)
        self.assertEqual(self.request(json.dumps(request))[0],402)
        self.assertEqual(json.loads((self.run/'inference/budget.json').read_text())['requests'],2)
        self.assertEqual(list(self.auth.iterdir()),[self.auth/'lock'])
        self.proc.terminate();self.proc.wait(timeout=8)
        self.assertFalse((self.run/'http-access.json').exists())

    def test_rejects_ambiguous_headers_routes_json_and_capability(self):
        for body in ['{"x":1,"x":2}','{"x":NaN}','[]']:
            self.assertEqual(self.request(body)[0],400)
        self.assertEqual(self.request('{}',token='untrusted')[0],400)
        for headers,path in [('Content-Length: 2\r\nContent-Length: 2','/v1/responses'),
            ('Content-Length: 2\r\nTransfer-Encoding: chunked','/v1/responses'),
            ('Content-Length: 1048577','/v1/responses'),('Content-Length: 2','/v1/responses?url=evil')]:
            with self.subTest(headers=headers,path=path),socket.create_connection(('127.0.0.1',self.url.port),timeout=8) as conn:
                data=f'POST {path} HTTP/1.1\r\nHost: {self.url.netloc}\r\nAuthorization: Bearer {self.access["token"]}\r\nContent-Type: application/json\r\n{headers}\r\n\r\n{{}}'.encode()
                conn.sendall(data);response=http.client.HTTPResponse(conn);response.begin()
                self.assertEqual(response.status,400)
                self.assertNotIn(b'untrusted',response.read())
        with socket.create_connection(('127.0.0.1',self.url.port),timeout=8) as conn:
            conn.sendall(b'POST /v1/responses HTTP/1.1\r\n')
            time.sleep(0.1)
            conn.sendall(f'Host: {self.url.netloc}\r\nAuthorization: Bearer {self.access["token"]}\r\nContent-Type: application/json\r\nContent-Length: 2\r\n\r\n{{}}'.encode())
            response=http.client.HTTPResponse(conn);response.begin();data=json.loads(response.read())
            self.assertEqual(data['error']['kind'],'policy')

    def test_incomplete_header_has_absolute_input_deadline(self):
        started=time.monotonic()
        with socket.create_connection(('127.0.0.1',self.url.port),timeout=8) as conn:
            conn.sendall(b'POST /v1/responses HTTP/1.1\r\n')
            response=http.client.HTTPResponse(conn);response.begin()
            self.assertEqual(response.status,400)
            self.assertLess(time.monotonic()-started,7.5)
            self.assertNotIn(b'Authorization',response.read())
