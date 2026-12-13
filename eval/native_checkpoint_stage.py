"""One native lifetime with real broker receipts and optional acknowledged-change stop."""
from contextlib import contextmanager
import hashlib
import json
import re
from pathlib import Path
import subprocess
import threading
import time
from urllib.parse import urlsplit

from private_records import PrivateRecords as Store
from baseline_probe import capture, events, export_opencode
from model_evidence import model_completion_evidence
from native_handoff_checkpoint import NativeHandoffCheckpoint
from native_reference import setup, NativeSandbox, fingerprint
from opencode_server import private_server
from receipt_io import read_receipt
from route_evidence import attempted_route_evidence
from run_hrns import ready, stop

OPENCODE_NATIVE_PROFILE='opencode-native-v1'


@contextmanager
def gateway(plan, directory, interrupt):
    controller=Path(plan['native_controller']).resolve(strict=True)
    if fingerprint(controller)!=plan['native_controller_sha256']:raise ValueError('registered native controller changed')
    command=[str(controller),'gateway',
        '--run-dir',str(directory),'--model',plan['model'],'--effort','low','--verbosity','low',
        '--request-profile',OPENCODE_NATIVE_PROFILE,'--max-requests',str(plan['max_requests_per_task']),
        '--max-tokens',str(plan['token_threshold_per_task']),'--timeout','30']
    if interrupt:command+=['--evaluation-native-recovery-barrier','--evaluation-barrier-timeout',
                           str(min(300,max(1,int(plan['wall_seconds_per_task']))))]
    if plan.get('auth_dir') is not None:command+=['--auth-dir',str(plan['auth_dir'])]
    with (directory/'gateway.log').open('xb') as log:
        process=subprocess.Popen(command,stdin=subprocess.DEVNULL,stdout=log,stderr=log)
    try:
        ready(process,directory/'http-access.json')
        access=read_receipt(directory/'http-access.json')
        if access.get('delivery')!='buffered_client_events' or access.get('request_profile')!=OPENCODE_NATIVE_PROFILE:
            raise ValueError('native gateway profile/delivery receipt required')
        yield access
    finally:
        if not stop(process):raise RuntimeError('native gateway cleanup unconfirmed')


def stage_qualified(result, requests, tokens):
    if not isinstance(result,dict):return False
    if type(requests) is not int or not 1<=requests<=20 or type(tokens) is not int or not 1<=tokens<=64000:return False
    budget=result.get('budget',{})
    completion=result.get('completion',{})
    if not isinstance(budget,dict) or not isinstance(completion,dict):return False
    count=budget.get('requests')
    admission=completion.get('admission',{})
    policy=budget.get('policy',{})
    if not isinstance(admission,dict) or not isinstance(policy,dict):return False
    identities=result.get('process_ids')
    if (not isinstance(identities,list) or len(identities)!=2
            or any(type(pid) is not int or pid<=0 for pid in identities) or identities[0]==identities[1]):return False
    expected=result.get('parent_prompt_sha256')
    expected_policy=dict(model='gpt-6-luna',effort='low',request_profile=OPENCODE_NATIVE_PROFILE,
                         text_verbosity='low',timeout=30,max_requests=requests,max_tokens=tokens)
    return (not any(result.get(k) for k in ('error_type','receipt_error_type','checkpoint_close_error_type'))
        and all(result.get(k) is True for k in
        ('gateway_cleanup_confirmed','native_server_cleanup_confirmed','capture_cleanup_confirmed',
         'binary_unchanged','runtime_tools_unchanged','controller_unchanged','gateway_capability_removed'))
        and budget.get('estimated') is False and type(count) is int and 1<=count<=requests
        and type(budget.get('tokens')) is int and budget['tokens']>=0
        and type(budget.get('policy',{}).get('max_requests')) is int
        and type(budget.get('policy',{}).get('max_tokens')) is int
        and policy==expected_policy
        and isinstance(expected,str) and re.fullmatch('[a-f0-9]{64}',expected) is not None
        and result.get('completion',{}).get('prompt_admission_encoding')=='literal'
        and admission.get('expected_prompt_sha256')==expected
        and admission.get('admitted_text_sha256')==expected
        and isinstance(result.get('completion',{}).get('session_id'),str)
        and re.fullmatch('[A-Za-z0-9][A-Za-z0-9_-]{0,127}',result['completion']['session_id']) is not None
        and all(isinstance(result.get(k),dict) and result[k].get('all_requests_match') is True
                and type(result[k].get('expected_requests')) is int
                and result[k].get('expected_requests')==count for k in ('model_evidence','route_evidence')))


def run_stage(plan, root, directory, memory, *, interrupt=False, gateway_factory=gateway):
    if (not isinstance(memory,list) or len(memory)>16 or any(not isinstance(v,str) for v in memory)
            or sum(len(v.encode()) for v in memory)>8192):raise ValueError('bounded selected memory required')
    directory=Path(directory);directory.mkdir(mode=0o700);root=Path(root).resolve(strict=True)
    client=directory/'client';client.mkdir(mode=0o700)
    run=directory/'gateway';run.mkdir(mode=0o700)
    started=time.monotonic();deadline=started+plan['wall_seconds_per_task'];handles=[]
    result=dict(interrupted=False,gateway_cleanup_confirmed=False,native_server_cleanup_confirmed=False,
                capture_cleanup_confirmed=False,formal_comparison_eligible=False,inference_controller='native')
    checkpoint=None;cancel=threading.Event();binary=Path(plan['opencode'])
    prompt=json.dumps(dict(objective='Read README.md, inspect current files, repair and verify with available tools, '
                          'and report what changed and remains unverified.',parent_memory=memory),ensure_ascii=False)
    result['parent_prompt_sha256']=hashlib.sha256(prompt.encode()).hexdigest()
    def remaining():
        value=deadline-time.monotonic()
        if value<=0:raise TimeoutError('native lifetime deadline exhausted')
        return value
    try:
        with gateway_factory(plan,run,interrupt) as access:
            argv,env,configuration,compiler,node=setup(binary,root,client,plan['model'],access['base_url'],access['token'],
                                                       requests=plan['max_requests_per_task'])
            if compiler!=Path(plan['rust_sysroot']).resolve(strict=True) or node!=Path(plan['node']).resolve(strict=True):
                raise ValueError('registered native toolchain paths differ')
            expected_rg={sha for path,sha in plan.get('runtime_tool_sha256',{}).items() if Path(path).name=='rg'}
            if expected_rg!={fingerprint(client/'tool-bin/rg')}:raise ValueError('registered native search tool differs')
            (directory/'client-policy.json').write_text(json.dumps(configuration,indent=2)+'\n')
            boundary=NativeSandbox(binary,root,client,directory,urlsplit(access['base_url']).port,compiler,node,Path(plan['launcher']))
            if interrupt:checkpoint=NativeHandoffCheckpoint(root,Store(run),cancel,timeout=min(300,remaining()))
            with private_server(binary,root,env,directory,process_started=handles.append,
                                command_wrapper=boundary.server_command,mcp_name=None) as (server,environment):
                argv[2:2]=['--server',server]
                if checkpoint:checkpoint.start()
                try:
                    captured=capture(boundary.wrap(argv[:-1]),root,environment,remaining(),
                        input_data=prompt.encode(),cancelled=cancel.is_set,process_started=handles.append)
                    raw=captured.stdout;result['turn']=dict(outcome='returned',exit_code=captured.returncode)
                except subprocess.TimeoutExpired as error:
                    if not checkpoint or not cancel.is_set() or checkpoint.checkpoint is None:raise
                    raw=error.output or b'';result['interrupted']=True;result['turn']=dict(outcome='interrupted')
                result['completion']=export_opencode(binary,root,environment,events(raw),directory,server,
                    expected_prompt=prompt,timeout=min(20,remaining()),command_wrapper=boundary.wrap)
            result['native_server_cleanup_confirmed']=handles[0].poll() is not None
            result['capture_cleanup_confirmed']=len(handles)==2 and all(p.poll() is not None for p in handles)
            result['process_ids']=[p.pid for p in handles]
            if interrupt and result['interrupted']:
                checkpoint.confirm_stopped(handles)
                result['selected_memory']=checkpoint.memory()
                result['checkpoint']=Store(run).load('native-handoff-checkpoint.json')
                result['barrier']=Store(run).load(f'native-recovery-{checkpoint.ticket}.json')
                if result['barrier'].get('status')!='discarded':raise RuntimeError('native request discard unconfirmed')
            elif interrupt:
                checkpoint.close()
                if checkpoint.error:raise RuntimeError('native checkpoint observer failed')
                result['checkpoint_not_observed']=True
            result['sandbox_policy_sha256']=fingerprint(boundary.path)
        result['gateway_cleanup_confirmed']=True
    except Exception as error:
        result['error_type']=type(error).__name__
    finally:
        if checkpoint:
            try:checkpoint.close()
            except Exception as error:result['checkpoint_close_error_type']=type(error).__name__
        if handles:
            result['native_server_cleanup_confirmed']=handles[0].poll() is not None
            result['capture_cleanup_confirmed']=len(handles)==2 and all(p.poll() is not None for p in handles)
        result['wall_seconds']=time.monotonic()-started
        result['gateway_capability_removed']=not (run/'http-access.json').exists()
        try:result['controller_unchanged']=fingerprint(plan['native_controller'])==plan['native_controller_sha256']
        except (KeyError,OSError):result['controller_unchanged']=False
        try:
            result['binary_unchanged']=fingerprint(binary)==plan['opencode_sha256']
            result['runtime_tools_unchanged']=all(fingerprint(p)==sha for p,sha in plan.get('runtime_tool_sha256',{}).items())
        except OSError:
            result['binary_unchanged']=False;result['runtime_tools_unchanged']=False
        try:
            inference=run/'inference'
            if (inference/'budget.json').exists():
                result['budget']=read_receipt(inference/'budget.json')
                result['model_evidence']=model_completion_evidence(inference,result['budget'],plan['model'])
                result['route_evidence']=attempted_route_evidence(inference,result['budget'],plan['model'],'low','low',OPENCODE_NATIVE_PROFILE)
        except Exception as error:result['receipt_error_type']=type(error).__name__
        result['measurement_qualified']=stage_qualified(result,plan['max_requests_per_task'],plan['token_threshold_per_task'])
        with (directory/'report.json').open('x') as stream:json.dump(result,stream,indent=2)
    return result
