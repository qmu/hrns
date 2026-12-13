"""Native hrns Responses/budget path on Linux; local scripted build control only."""
import argparse
import hashlib
import json
import sys
from pathlib import Path
import secrets
import tempfile
import threading
import time
from container_worker import Docker, Workspace
from probe_linux_filetools import HrnsFrontend, ToolFixture, hrns_events
from probe_missing_harnesses import Fixture
from gateway import Gateway
from unix_gateway import UnixGateway
from native_upstream import ResponseUpstream
from delivery import completed

ROOT=Path(__file__).resolve().parents[1]
OPAQUE='OPAQUE_LINUX_RESPONSE_HISTORY'


class NativeFrontend(HrnsFrontend):
    def candidate_args(self,token):
        config,args=super().candidate_args(token)
        effort=self.plan.get('reasoning_effort','low')
        summary=self.plan.get('reasoning_summary','auto')
        verbosity=self.plan.get('verbosity','low')
        if effort not in ('low','medium','high') or summary not in ('auto',None) or verbosity not in ('low','medium','high',None):
            raise ValueError('unsupported hrns native model settings')
        options=dict(reasoning_effort=effort)
        if summary is not None:options['reasoning_summary']=summary
        if verbosity is not None:options['verbosity']=verbosity
        config.update(broker_socket='/home/agent/parent/inference.sock',model_options=options)
        (self.directory/'hrns.json').write_text(json.dumps(config));return config,args


class Script:
    def __init__(self,model,marker):
        self.fixture=ToolFixture('hrns',model,marker);self.fixture.responses=True;self.history_checks=0
    def complete(self,body):
        if self.fixture.requests:
            history=[i for i in body['input'] if i.get('type')=='reasoning' and i.get('encrypted_content')==OPAQUE]
            if len(history)!=1:raise ValueError('opaque reasoning lost or duplicated')
            self.history_checks+=1
        status,payload=self.fixture.reply('/v1/responses',body)
        if status!=200:raise ValueError('script refused native request')
        response=completed(payload)
        if len(self.fixture.requests)==1:
            response['output'].insert(0,dict(type='reasoning',id='rs_linux_fixture',summary=[],encrypted_content=OPAQUE))
        return response


class Bridge(Fixture):
    def __init__(self,gateway,unix,command_host):
        self.gateway,self.unix,self.command_host=gateway,unix,command_host;self.budgets=[]
        super().__init__('codex',model=gateway.model)
    def handle_error(self, request, client_address):
        # Controller-owned diagnostic only: never emit a traceback, exception
        # message, request body, headers or account details into evidence.
        error=sys.exc_info()[1]
        name=type(error).__name__
        allowed={'ValueError','TypeError','RuntimeError','OSError','TimeoutError',
            'ConnectionResetError','BrokenPipeError','UnicodeDecodeError','NativeError'}
        row=dict(type='bridge_handler_error',error_type=name if name in allowed else 'unknown')
        with self.lock:
            with (self.gateway.directory/'bridge-errors.jsonl').open('a') as stream:
                stream.write(json.dumps(row)+'\n')

    def reply(self,path,body):
        if path=='/exec':return self.command_host.reply(path,body)
        if path=='/v1/responses':
            status,media,payload=self.gateway.dispatch(path,body)
            return status,payload
        if path!='/native-responses':return 404,b'{"error":"unregistered route"}'
        if body=={'hrns_control':'budget_status'}:
            result=self.unix.budget_status();self.budgets.append(result);return 200,json.dumps(result).encode()
        status,media,payload=self.gateway.dispatch('/v1/responses',body)
        if status!=200:return status,payload
        result=completed(payload) if 'event-stream' in media else json.loads(payload)
        return 200,json.dumps(result).encode()


def run(output, binary_artifact=None):
    output.mkdir(mode=0o700);(output/'driver.py').write_bytes(Path(__file__).read_bytes());(output/'wrapper.cjs').write_bytes((ROOT/'eval/fixtures/hrns_loopback_fixture.cjs').read_bytes())
    plan=json.loads((ROOT/'eval/evidence/frontend-memory-compare-plan-5.json').read_text());binary=json.loads((binary_artifact or ROOT/'eval/evidence/hrns-linux-current-20261113/build-cargo-cache-finalized.json').read_text());plan['hrns']=binary['binary'];assert hashlib.sha256(Path(plan['hrns']).read_bytes()).hexdigest()==binary['binary_sha256']
    report=dict(status='inconclusive',external_model_requests=0,binary_sha256=binary['binary_sha256'],source_commit=binary.get('source_commit'))
    workspace=native=script=gateway=unix=bridge=None;thread=None
    with tempfile.TemporaryDirectory(prefix='hrns-linux-budget-',dir='/tmp') as temp:
        try:
            private=output/'private';private.mkdir(mode=0o700);source=output/'source';source.mkdir();marker='PUBLIC_RESPONSES_'+secrets.token_hex(16);(source/'source.txt').write_text(marker+'\n')
            workspace=Workspace(Docker(plan['docker']),plan['helper_image'],private);workspace.seed(source)
            script=Script(plan['model'],marker);fixture=script.fixture;fixture.backend=workspace;fixture.records=output;fixture.command_image=plan['rust_image']
            program='fn main(){println!("'+marker+'");}\n';fixture.write_content=program;fixture.exec_argv=['/bin/busybox','sh','-c','rustc --crate-name proof copied.txt -o proof && ./proof']
            (output/'expected-program.rs').write_text(program)
            caps=dict(requests=4,tokens=200000,micro_usd=1000000)
            gateway=Gateway(output/'gateway',output/'wallet.sqlite',dict(input=1650000,cached=1650000,cache_write=1650000,output=1650000),caps,caps,'hrns-linux-responses',plan['model'],32768,1024,ResponseUpstream(script,plan['model'],'low',1024,flat_tools=False,reasoning_summary='auto'))
            unix=UnixGateway(Path(temp)/'budget.sock',gateway)
            bridge=Bridge(gateway,unix,fixture);thread=threading.Thread(target=bridge.serve_forever,daemon=True);thread.start()
            native=NativeFrontend(plan,dict(frontend='hrns',max_requests=4,candidate_memory_mib=1024,candidate_pids=128),workspace,output,time.monotonic()+40,prompt='Perform the prescribed native read, write and command operations.')
            native.start_route(bridge.server_port);candidate=native.run('synthetic-local-only');report['candidate']=candidate
            raw=[json.loads(l) for l in (output/'candidate.stdout').read_text().splitlines() if l.strip()];native_ok=all(hrns_events(raw).values())
            exported=output/'exported';workspace.export(exported);proof=exported/'proof'
            artifact_ok=(exported/'copied.txt').read_text()==program and (exported/'source.txt').read_bytes()==(source/'source.txt').read_bytes() and proof.is_file()
            if proof.is_file():
                data=proof.read_bytes();(output/'binary.json').write_text(json.dumps(dict(sha256=hashlib.sha256(data).hexdigest(),bytes=len(data)))+'\n');proof.unlink()
            budget=unix.budget_status();report['budget_after']=budget
            # Intentional negative admission after the frozen4-request cap; not an inference retry.
            status,_,refusal=gateway.dispatch('/v1/responses',fixture.requests[-1]['body']);report['fifth_admission_status']=status
            (output/'fifth-refusal.json').write_bytes(refusal)
            budget_refused=status==503 and json.loads(refusal).get('error',{}).get('kind')=='budget'
            wallet=gateway.wallet()
            try:report['ledger']=wallet.totals();report['unresolved']=len(wallet.unresolved('hrns-linux-responses'))
            finally:wallet.close()
            command_ok=len(fixture.commands)==1 and fixture.commands[0].get('result',{}).get('exit_code')==0 and fixture.commands[0]['result']['stdout']==marker+'\n' and fixture.commands[0]['result']['cleanup_confirmed']
            report.update(requests=len(fixture.requests),history_checks=script.history_checks,delegated_commands=len(fixture.commands),native_verified=native_ok,artifact_verified=artifact_ok,commands_verified=command_ok,budget_queries=len(bridge.budgets))
            report['status']='qualified' if native_ok and artifact_ok and command_ok and len(fixture.requests)==4 and script.history_checks==3 and budget_refused and budget['requests_remaining']==0 and not budget['estimated_total_tokens'] and report['unresolved']==0 and candidate['candidate_exit_code']==0 and not any(candidate[k] for k in ['candidate_timed_out','candidate_output_truncated','candidate_oom_killed']) else 'failed'
        except Exception as error:report['error_type']=type(error).__name__
        finally:
            if gateway:report['drained']=gateway.seal_and_drain(5)
            if native:report['candidate_cleanup_confirmed']=native.close()
            if workspace:
                try:workspace.close();report['workspace_cleanup_confirmed']=True
                except Exception as error:report.update(workspace_cleanup_confirmed=False,cleanup_error_type=type(error).__name__)
            if bridge:
                bridge.shutdown();bridge.server_close();thread.join(3);report['bridge_stopped']=not thread.is_alive();(output/'budgets.json').write_text(json.dumps(bridge.budgets,indent=2)+'\n')
            if unix:unix.server_close()
            if gateway:gateway.server_close()
            if script:
                (output/'requests.json').write_text(json.dumps(script.fixture.requests,indent=2)+'\n');script.fixture.server_close()
            if not all(report.get(k) for k in ['drained','candidate_cleanup_confirmed','workspace_cleanup_confirmed','bridge_stopped']):report['status']='inconclusive'
            report['scope']='Native Responses with existing evaluator admission/settlement and budget status, synthetic usage only. Opaque history replay and configured build control, not real upstream compatibility, autonomous coding quality or invoice cost.'
            (output/'result.json').write_text(json.dumps(report,indent=2)+'\n')
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--binary-artifact',type=Path);args=parser.parse_args();report=run(args.output.resolve(),args.binary_artifact);print(json.dumps(report,indent=2));raise SystemExit(0 if report['status']=='qualified' else 1)
