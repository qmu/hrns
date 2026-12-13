"""Same cell/campaign controller with cfg(test)-only native parents and synthetic HTTP.
No vendor auth, credentials, endpoint override or parent factory is selectable in
registered live.py execution. This driver is qualification only.
"""
import argparse
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from .comparison import CLIENTS, MARKER
from .live import execute_cell, run_campaign
from .parent import policy
from .qualify_live import ROOT, prepare
from .wire import blocks, claude_stream


class Upstream(BaseHTTPRequestHandler):
    def log_message(self,*_):pass
    def do_POST(self):
        try:
            size=int(self.headers['Content-Length']);assert 0<size<=1048576
            body=json.loads(self.rfile.read(size))
            with self.server.lock:
                self.server.requests.append(body);index=len(self.server.requests)
                assert self.path.split('?',1)[0]=='/v1/messages' and index<=4
                key='synthetic-messages-fixture-key' if self.server.client=='claude' else 'synthetic-portable-fixture-key'
                assert self.headers['x-api-key']==key
                assert body['model']=='claude-sonnet-4-6' and body['max_tokens']==4096
                assert body['thinking']=={'type':'disabled'} and body['output_config']=={'effort':'high'}
                if self.server.fault and index==2:
                    self.server.fault_exercised=True
                    self.close_connection=True;self.connection.shutdown(socket.SHUT_RDWR);self.connection.close();return
                contents=blocks(index,body,self.server.client,self.server.relay.commands)
                if self.server.client=='claude':
                    for block in contents:
                        if block['type']=='tool_use':block['name']='mcp__hrns_eval__'+block['name']
                if index==4:
                    if self.server.client=='hrns':contents[0]['input']['finish']=getattr(self.server,'final_text',MARKER)
                    else:contents[0]['text']=getattr(self.server,'final_text',MARKER)
                raw=claude_stream(body['model'],contents,cached=True)
                self.server.responses.append(raw.decode())
            status=200
        except Exception as error:
            self.server.failures.append(type(error).__name__);status=400;raw=b'{"error":"synthetic control refused"}'
        self.send_response(status);self.send_header('Content-Type','text/event-stream' if status==200 else 'application/json')
        self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)


class SyntheticParent:
    def __init__(self,plan,client,output,*,fault=False,quota_boundary=False):
        self.client=client;self.output=output;self.quota_boundary=quota_boundary;output.mkdir(mode=0o700)
        self.temporary=tempfile.TemporaryDirectory(prefix='frame-combined-',dir='/tmp');self.directory=Path(self.temporary.name)
        self.upstream=ThreadingHTTPServer(('127.0.0.1',0),Upstream)
        self.upstream.lock=threading.Lock();self.upstream.client=client;self.upstream.fault=fault
        self.upstream.requests=[];self.upstream.responses=[];self.upstream.failures=[];self.upstream.fault_exercised=False
        self.thread=threading.Thread(target=self.upstream.serve_forever,daemon=True)
        self.process=None;self.report=None;self.streams=[]
    def start(self):
        self.thread.start()
        native=self.client=='claude';prefix='HRNS_MESSAGES_FIXTURE_' if native else 'HRNS_PORTABLE_FIXTURE_'
        name='pinned_claude_native_messages_roundtrip' if native else 'pinned_codex_native_messages_roundtrip'
        args=['cargo','test','--offline','--locked','--all-features','--bin','hrns-control','controller::portable_fixture::'+name,'--','--exact','--ignored','--nocapture']
        (self.output/'invocation.json').write_text(json.dumps(args)+'\n')
        env=dict(os.environ,HRNS_FRAME_FIXTURE_GRANT='memory-invalid-tool' if getattr(self,'memory_invalid_tool',False) else 'memory-double' if getattr(self,'memory_double',False) else 'memory-quality' if getattr(self,'memory_quality',False) else 'quota-boundary' if self.quota_boundary else 'prospective')
        env.update({prefix+'DIR':str(self.directory),prefix+'UPSTREAM':f'http://127.0.0.1:{self.upstream.server_port}/v1/messages',prefix+'USAGE':'cached'})
        if not native:
            from .comparison import PROFILES
            env[prefix+'PROFILE']=PROFILES[self.client]
        self.streams=[(self.output/'stdout').open('xb'),(self.output/'stderr').open('xb')]
        self.process=subprocess.Popen(args,cwd=ROOT,env=env,stdout=self.streams[0],stderr=self.streams[1],start_new_session=True)
        deadline=time.monotonic()+90;ready=self.directory/'ready.json'
        while not ready.exists():
            if self.process.poll() is not None or time.monotonic()>deadline:raise RuntimeError('synthetic parent startup')
            time.sleep(.03)
        value=json.loads(ready.read_text());token=value['token']
        self.dynamic_capability=native and len(token)==64 and token!='synthetic-local-only'
        self.access=dict(base_url='http://'+value['host']+('' if native else '/v1'),token=token)
        budget=json.loads((self.directory/'inference/budget.json').read_text())
        expected=policy(self.client)
        if self.quota_boundary:expected['max_requests']=2
        if budget['policy']!=expected:raise ValueError('prospective fixture policy mismatch')
        return self
    def bind_relay(self,relay):self.upstream.relay=relay
    def close(self):
        if self.report is not None:return self.report
        (self.directory/'stop').write_text('stop\n');forced=False
        if self.process:
            try:self.process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                forced=True;os.killpg(self.process.pid,signal.SIGKILL);self.process.wait(timeout=5)
        for stream in self.streams:stream.close()
        if self.thread.is_alive():self.upstream.shutdown()
        self.upstream.server_close();self.thread.join(3)
        absent=True
        if self.process:
            try:os.killpg(self.process.pid,0);absent=False
            except ProcessLookupError:pass
        retained=False
        try:
            for source in (self.directory/'inference').glob('*.json'):
                destination=self.output/'records/inference'/source.name;destination.parent.mkdir(parents=True,exist_ok=True);destination.write_bytes(source.read_bytes())
            for source in self.directory.glob('fixture-*.json'):(self.output/source.name).write_bytes(source.read_bytes())
            retained=True
        finally:
            if absent and retained:self.temporary.cleanup()
            else:self.temporary._finalizer.detach()
        (self.output/'upstream-requests.json').write_text(json.dumps(self.upstream.requests,indent=2)+'\n')
        (self.output/'upstream-responses.json').write_text(json.dumps(self.upstream.responses,indent=2)+'\n')
        self.report=dict(mode='cfg_test_synthetic_only',exit_code=self.process.returncode if self.process else None,
            process_group_absent=absent,forced_kill=forced,records_retained=retained,upstream_stopped=not self.thread.is_alive(),
            dynamic_local_capability=getattr(self,'dynamic_capability',False),fault_exercised=self.upstream.fault_exercised,upstream_requests=len(self.upstream.requests),upstream_failures=self.upstream.failures,
            clean=bool(self.process and self.process.returncode==0 and absent and retained and not forced and not self.thread.is_alive()),external_model_requests=0)
        (self.output/'result.json').write_text(json.dumps(self.report,indent=2)+'\n');return self.report


def run(output,*,fault=False,client=None):
    plan=prepare(output)
    factory=lambda plan,name,directory:SyntheticParent(plan,name,directory,fault=fault)
    if client:
        record=execute_cell(plan,client,output/'cell',parent_factory=factory)
        records=[record]
    else:
        runner=lambda plan,name,directory,**_:execute_cell(plan,name,directory,parent_factory=factory)
        report=run_campaign(plan,output/'campaign',cell_runner=runner)
        records=[json.loads((output/'campaign'/f'cell-{i}-{name}/result.json').read_text()) for i,name in enumerate(CLIENTS) if (output/'campaign'/f'cell-{i}-{name}/result.json').exists()]
        (output/'campaign-summary.json').write_text(json.dumps(report,indent=2)+'\n')
    if fault:
        qualified=len(records)==1 and records[0]['status']=='inconclusive' and records[0].get('parent_shutdown',{}).get('fault_exercised') is True and records[0]['parent_shutdown'].get('upstream_requests')==2 and records[0]['parent_shutdown'].get('upstream_failures')==[]
        budget=records[0].get('budget',{}) if records else {}
        qualified=qualified and budget.get('requests')==2 and budget.get('tokens')==69643 and budget.get('estimated') is True and budget.get('halted') is True
    else:qualified=len(records)==(1 if client else 5) and all(r['status']=='accepted' for r in records)
    qualified=qualified and all(r.get('parent_shutdown',{}).get('process_group_absent') is True and r.get('parent_shutdown',{}).get('upstream_stopped') is True and r.get('parent_shutdown',{}).get('records_retained') is True and not r.get('parent_shutdown',{}).get('forced_kill') for r in records)
    qualified=qualified and all(r.get('absence') and all(a['absent'] for a in r['absence']) and r.get('relay_handlers_drained') is True for r in records)
    result=dict(qualified=qualified,fault=fault,clients=[r['client'] for r in records],statuses=[r['status'] for r in records],external_model_requests=0,
        scope='combined supplied-reference or fault qualification; no model quality/efficiency comparison')
    (output/'qualification-result.json').write_text(json.dumps(result,indent=2)+'\n');return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--fault',action='store_true');parser.add_argument('--client',choices=CLIENTS)
    args=parser.parse_args();result=run(args.output.resolve(),fault=args.fault,client=args.client)
    print(json.dumps(result));raise SystemExit(not result['qualified'])
