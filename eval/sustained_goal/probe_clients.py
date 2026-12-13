"""Preregistered one-shot live tools probe; never an endurance/task ranking."""
import argparse
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import tempfile
import threading
import time

from adapters import Adapter
from gateway import Gateway
from isolation import CandidateSandbox
from native_upstream import NativeSocket, ResponseUpstream, NATIVE_ERROR_KINDS
from unix_gateway import UnixGateway
from opencode_server import private_server

ROOT=Path(__file__).resolve().parents[2]


def digest(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def runtime_digest(path):
    """Hash exact runtime tree, including symlink targets; no parent/auth traversal."""
    path=Path(path)
    if path.is_file():return digest(path)
    records=[]
    for item in sorted(path.rglob('*')):
        relative=str(item.relative_to(path))
        if item.is_symlink():
            if not item.resolve().is_relative_to(path.resolve()):raise ValueError('runtime symlink escapes frozen tree')
            records.append([relative,'link',os.readlink(item)])
        elif item.is_file():records.append([relative,'file',digest(item)])
        elif not item.is_dir():raise ValueError('unexpected runtime object')
    return hashlib.sha256(json.dumps(records,separators=(',',':')).encode()).hexdigest()


def validate(path,plan):
    if (plan['kind']!='sustained_live_clients_probe_v1' or plan['arms']!=['hrns','pi','opencode']
        or plan['model']!='gpt-6-luna' or plan['max_output']!=2048 or plan['input_bound']!=1050000
        or plan['per_run']!=dict(requests=2,tokens=2104096,micro_usd=2400000)
        or plan['campaign']!=dict(requests=6,tokens=6312288,micro_usd=7200000)
        or plan['wall_per_arm']!=90 or plan['attempts_per_arm']!=1):
        raise ValueError('fixed probe envelope changed')
    for name,expected in plan['sources'].items():
        if digest(ROOT/name)!=expected:raise ValueError('frozen source changed: '+name)
    for name,expected in plan['runtimes'].items():
        if runtime_digest(name)!=expected:raise ValueError('frozen runtime changed: '+name)
    if plan['platform']!=platform.platform():raise ValueError('platform changed')
    if str(Path(shutil.which('node')).resolve())!=plan['node']:raise ValueError('Node selection changed')
    relative=path.resolve().relative_to(ROOT)
    if subprocess.check_output(['git','show','@{upstream}:'+str(relative)],cwd=ROOT)!=path.read_bytes():
        raise ValueError('plan must match pushed upstream')


class RecordingTransport:
    def __init__(self,endpoint,directory):
        self.native=NativeSocket(endpoint,30);self.directory=directory;self.calls=[];self.lock=threading.Lock()
    def complete(self,body):
        with self.lock:
            index=len(self.calls);record=self.directory/('native-call-'+str(index));record.mkdir()
            item=dict(request=body);self.calls.append(item)
        (record/'request.json').write_text(json.dumps(body,indent=2)+'\n')
        try:
            response=self.native.complete(body)  # One submission; no retries.
        except Exception as error:
            kind=getattr(error,'kind','timeout' if isinstance(error,TimeoutError) else 'transport' if isinstance(error,OSError) else 'unknown')
            if not isinstance(kind,str) or kind not in NATIVE_ERROR_KINDS:kind='unknown'
            diagnostic=dict(error_type=type(error).__name__,kind=kind,usage_complete=False)
            # Never serialize exception text, credentials or untrusted error payloads.
            item['error']=diagnostic
            (record/'error.json').write_text(json.dumps(diagnostic,indent=2)+'\n')
            raise
        item['response']=response
        (record/'response.json').write_text(json.dumps(response,indent=2)+'\n')
        return response


def grade(calls,marker,result):
    first=calls[0].get('response',{}) if calls else {}
    actions=[item for item in first.get('output',[]) if item.get('type')=='function_call']
    second=calls[1]['request'].get('input',[]) if len(calls)>1 else []
    matched=[item for item in second if item.get('type')=='function_call_output'
        and item.get('call_id') in [action.get('call_id') for action in actions]
        and marker in json.dumps(item)]
    opaque=[item for item in first.get('output',[]) if item.get('type')=='reasoning' and item.get('encrypted_content')]
    final=calls[-1].get('response',{}) if calls else {}
    text=''.join(part.get('text','') for item in final.get('output',[]) if item.get('type')=='message'
        for part in item.get('content',[]) if part.get('type')=='output_text')
    checks=dict(cli_exited=result.get('exit_code')==0 and result.get('status')=='exited',
        exactly_two_requests=len(calls)==2,tool_result_returned=bool(matched),final_contains_marker=marker in text,
        initial_input_without_marker=bool(calls) and marker not in json.dumps(calls[0]['request']),
        emitted_reasoning_preserved=all(item in second for item in opaque))
    return dict(passed=all(checks.values()),checks=checks,reasoning_items_emitted=len(opaque))


def run(path,check_only=False):
    plan=json.loads(path.read_text());validate(path,plan)
    if check_only:return dict(status='pushed_registration_validated',model_requests=0)
    auth=Path.home()/'.local/share/hrns-control/auth'
    account=json.loads((auth/'account.json').read_text())
    if account.get('chatgpt_account_id'):raise ValueError('Codex binding incompatible with registered hard output cap')
    output=ROOT/plan['output'];output.mkdir()  # Refuse all replay/overwrite.
    report=dict(kind=plan['kind'],plan_sha256=digest(path),arms={},scope='Live tools/usage wiring only, no endurance or task ranking.')
    stopped=False
    for arm in plan['arms']:
        if stopped:
            report['arms'][arm]=dict(status='unexercised_after_campaign_stop');continue
        directory=output/arm;directory.mkdir()
        with tempfile.TemporaryDirectory(prefix='hrns-live-tools-',dir='/tmp') as temporary:
            scratch=Path(temporary);workspace=scratch/'workspace';workspace.mkdir()
            (workspace/'proof.txt').write_text(plan['marker']+'\n')
            broker=None;gateway=None;unix=None;threads=[];stack=ExitStack();transport=None
            arm_report=dict(status='inconclusive');started=time.monotonic()
            try:
                argv=[plan['binaries']['hrns'],'control','serve','--run-dir',str(scratch/'broker'),
                    '--auth-dir',str(auth),'--model',plan['model'],'--effort','low','--reasoning-summary','auto','--verbosity','low',
                    '--max-requests','2','--max-tokens',str(plan['per_run']['tokens']),
                    '--max-output-tokens',str(plan['max_output']),'--timeout','30']
                (directory/'invocation.json').write_text(json.dumps(dict(broker=argv),indent=2)+'\n')
                stdout=stack.enter_context((directory/'broker.stdout').open('wb'))
                stderr=stack.enter_context((directory/'broker.stderr').open('wb'))
                broker=subprocess.Popen(argv,stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr,
                    env=dict(PATH=os.defpath,HOME=str(Path.home())),start_new_session=True)
                endpoint=scratch/'broker/inference.sock'
                while not endpoint.exists():
                    if broker.poll() is not None or time.monotonic()-started>5:raise RuntimeError('broker startup failed')
                    time.sleep(.02)
                transport=RecordingTransport(endpoint,directory)
                gateway=Gateway(directory/'gateway',output/'wallet.sqlite',plan['prices_upper'],plan['campaign'],plan['per_run'],arm,
                    plan['model'],plan['input_bound'],plan['max_output'],
                    ResponseUpstream(transport,plan['model'],'low',plan['max_output'],flat_tools=arm!='hrns'))
                unix=UnixGateway(scratch/'budget.sock',gateway)
                for server in [gateway,unix]:
                    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();threads.append(thread)
                adapter=Adapter(arm,plan['binaries'][arm],workspace,scratch/'adapter',
                    'http://127.0.0.1:'+str(gateway.server_port)+'/v1',plan['model'],responses_profile=True,
                    native_socket=scratch/'budget.sock' if arm=='hrns' else None)
                runtimes=plan['pi_runtime_paths'] if arm=='pi' else []
                if arm=='opencode':
                    def wrap_server(argv,port):
                        return CandidateSandbox(adapter,directory/'candidate.sb',runtime_paths=runtimes,listen_port=port).wrap(argv)
                    url,environment=stack.enter_context(private_server(Path(plan['binaries'][arm]),workspace,adapter.env,directory,
                        command_wrapper=wrap_server,mcp_name=None))
                    adapter.attach_private_server(url,environment['OPENCODE_SERVER_PASSWORD'])
                else:CandidateSandbox(adapter,directory/'candidate.sb',runtime_paths=runtimes)
                result=adapter.invoke(plan['prompt'],timeout=max(1,plan['wall_per_arm']-(time.monotonic()-started)))
                arm_report.update(status='returned',result=result,grade=grade(transport.calls,plan['marker'],result))
            except Exception as error:
                arm_report['error_type']=type(error).__name__  # Never serialize credential-bearing exceptions.
            finally:
                stack.close()  # Ends private server before copying its state.
                # Close listeners; native transport has its own fixed 30s deadline.
                for server in [unix,gateway]:
                    if server:server.shutdown();server.server_close()
                for thread in threads:thread.join(timeout=2)
                if broker:
                    broker.terminate()
                    try:broker.wait(timeout=3)
                    except subprocess.TimeoutExpired:broker.kill();broker.wait(timeout=3)
                    arm_report['broker_exit']=broker.returncode
                for source,name in [(scratch/'broker','broker'),(scratch/'adapter','adapter'),(workspace,'workspace')]:
                    if source.exists():shutil.copytree(source,directory/name,ignore=shutil.ignore_patterns('*.sock','lock','*.lock'))
                if gateway:
                    wallet=gateway.wallet()
                    try:
                        arm_report['usage_upper']=wallet.totals(arm)
                        arm_report['campaign_halted']=bool(wallet.db.execute('SELECT reason FROM halted').fetchone())
                        arm_report['unresolved_requests']=len(wallet.unresolved(arm))
                    finally:wallet.close()
                arm_report['elapsed_s']=time.monotonic()-started
                arm_report['submitted_requests']=len(transport.calls) if transport else 0
                stopped=(arm_report['status']!='returned' or arm_report.get('campaign_halted',False)
                    or arm_report.get('unresolved_requests',0)>0)
                report['arms'][arm]=arm_report
                (directory/'result.json').write_text(json.dumps(arm_report,indent=2)+'\n')
        (output/'result.json').write_text(json.dumps(report,indent=2)+'\n')
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--plan',required=True,type=Path);parser.add_argument('--check-only',action='store_true')
    args=parser.parse_args();print(json.dumps(run(args.plan,args.check_only),indent=2))
