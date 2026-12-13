"""Frozen three-client coding comparison. Scripted by default; live requires pushed registration."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import tempfile
import threading
import time

from coding_tasks_v1 import task,seed
from qualify_coding_tasks_v1 import grade_submission
from container_worker import Docker,Workspace
from probe_linux_delegated_clients import DelegatedPi,DelegatedOpenCode
from probe_linux_responses import NativeFrontend as ResponsesFrontend,Bridge
from probe_linux_filetools import ToolFixture
from probe_clients import runtime_digest,RecordingTransport
from gateway import Gateway
from unix_gateway import UnixGateway
from native_upstream import ResponseUpstream

ROOT=Path(__file__).resolve().parents[1]


def write(path,value):path.write_text(json.dumps(value,indent=2)+'\n')
def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def parent_auth_directory(plan):
    if 'parent_connection' not in plan:return Path.home()/'.local/share/hrns-control/auth'
    if plan.get('kind') not in ('four_client_native_repeated_v4','four_client_native_protocol_v5','full_guidance_ab_v1','full_guidance_protocol_ab_v2','full_stable_protocol_ab_v3','concise_fan_discovery_v1') or plan.get('qualification_empty_auth'):
        raise ValueError('selected connection requires a new live repeated registration')
    from selected_parent_connection import auth_directory
    return auth_directory(plan['parent_connection'])


def validate(plan,path,live):
    assert plan['kind']=='linux_coding_microcomparison_v1' and plan['model']=='gpt-6-luna'
    assert plan['per_run']==dict(requests=24,tokens=2000000,micro_usd=5000000)
    assert plan['campaign']==dict(requests=144,tokens=12000000,micro_usd=30000000)
    assert plan['input_bound']==1050000 and plan['max_output']==4096 and plan['wall']==300
    assert plan['prices']==dict.fromkeys(['input','cached','cache_write','cache_write_12h','output'],1650000)
    assert plan['order']==[['intervals','pi'],['intervals','opencode'],['intervals','hrns'],['ledger','hrns'],['ledger','opencode'],['ledger','pi']]
    assert plan['platform']==platform.platform()
    for name,sha in plan['sources'].items():assert digest(ROOT/name)==sha,name
    for name,sha in plan['runtimes'].items():assert runtime_digest(name)==sha,name
    for name in ['helper_image','rust_image']:Docker(plan['docker']).inspect(plan[name])
    if live:
        for name in [*plan['sources'],str(path.resolve().relative_to(ROOT))]:
            assert subprocess.check_output(['git','show','@{upstream}:'+name],cwd=ROOT)==(ROOT/name).read_bytes(),name


def client_request_limit(plan):
    # Preserve historical launch defaults unless a new registration opts in.
    if 'client_request_limit' not in plan:
        return 24
    limit=plan['client_request_limit']
    if type(limit) is not int or not 1<=limit<=10000:
        raise ValueError('finite client request limit required')
    if (type(plan.get('native_request_limit')) is not int or plan['native_request_limit']!=limit
        or type(plan.get('per_run',{}).get('requests')) is not int or plan['per_run']['requests']!=limit):
        raise ValueError('registered client parent and admission request limits must match')
    return limit


class LiveHrns(ResponsesFrontend):
    def candidate_args(self,token):
        config,args=super().candidate_args(token)
        config.update(max_requests=client_request_limit(self.plan),max_output_tokens=4096,max_total_tokens=2000000,command_timeout_secs=20)
        if 'coding_context_bytes' in self.plan:config['context_bytes']=self.plan['coding_context_bytes']
        if 'coding_efforts' in self.plan:config.setdefault('elastic',{})['efforts']=self.plan['coding_efforts']
        write(self.directory/'hrns.json',config)
        plugins=self.plan.get('coding_plugins')
        if plugins is None:plugins=[self.plan['coding_plugin']] if self.plan.get('coding_plugin') else []
        for index,plugin in enumerate(plugins):
            source=Path(plugin).resolve(strict=True);destination=f'/catalog-{index}.lua'
            at=args.index('--entrypoint');args[at:at]=['--mount',f'type=bind,src={source},dst={destination},readonly']
            at=args.index('-p');args[at:at]=['--plugin',destination]
        return config,args


class Script:
    def __init__(self,arm,name,model):self.arm,self.name,self.model=arm,name,model;self.calls=[]
    def complete(self,body):
        self.calls.append(body);i=len(self.calls);name=None;args=None
        reference=(ROOT/'eval/coding_reference_v1'/(self.name+'.rs')).read_text()
        if self.name=='intervals':reference+='\n#[cfg(test)] mod tests { use super::run; #[test] fn touching(){assert_eq!(run(\"1,3\\n3,5\"),\"1,5\");} #[test] fn reversed(){assert_eq!(run(\"3,1\"),\"ERR\");}}\n'
        else:reference+='\n#[cfg(test)] mod tests { use super::run; #[test] fn replay(){assert_eq!(run(\"x a 4\\nx a +04\\ny b -2\"),\"a=4;b=-2\");} #[test] fn conflict(){assert_eq!(run(\"x a 4\\nx b 4\"),\"ERR\");}}\n'
        if i==1:name,args='read',dict(path='README.md')
        elif i==2:
            if self.arm=='opencode':name,args='patch',dict(patchText='*** Begin Patch\n*** Delete File: /workspace/src/lib.rs\n*** Add File: /workspace/src/lib.rs\n'+''.join('+'+l+'\n' for l in reference.splitlines())+'*** End Patch')
            else:name,args='write',dict(path='src/lib.rs',content=reference)
        elif i==3:
            command='cargo test --offline'
            name,args=('exec',dict(argv=['cargo','test','--offline'])) if self.arm=='hrns' else ('bash' if self.arm=='pi' else 'shell',dict(command=command))
        elif i==4 and self.arm=='hrns':name,args='plan',dict(finish='Scripted implementation and two local tests verified.')
        elif i!=4:raise ValueError('script exhausted')
        output=[dict(type='function_call',id=f'fc{i}',call_id=f'call{i}',name=name,namespace='hrns',arguments=json.dumps(args),status='completed')] if name else [dict(type='message',id='msg_final',role='assistant',status='completed',content=[dict(type='output_text',text='Scripted coding control complete.',annotations=[])])]
        return dict(id=f'resp{i}',model=self.model,status='completed',output=output,usage=dict(input_tokens=20,output_tokens=5,total_tokens=25))


def finished(arm,raw):
    if arm=='codex':return any(e.get('type')=='turn.completed' for e in raw) and not any(e.get('type')=='turn.failed' for e in raw)
    if arm=='hrns':return any(e.get('event',{}).get('type')=='done' and e['event'].get('status') in ['answered','completed'] for e in raw)
    if arm=='pi':
        messages=[e.get('message',{}) for e in raw if e.get('type')=='message_end' and e.get('message',{}).get('role')=='assistant']
        return bool(messages) and messages[-1].get('stopReason')=='stop' and any(e.get('type')=='agent_end' for e in raw)
    return any(e.get('type')=='step_finish' and e.get('part',{}).get('reason')=='stop' for e in raw) and not any(e.get('type')=='error' for e in raw)


def observed_tests(commands,final_source=None):
    counts=[]
    for command in commands:
        if final_source is not None:
            from tested_source import matches
            if not matches(command.get('tested_source'),final_source):continue
        args=command['request']['argv'];result=command.get('result',{})
        from tested_source import foreground_test
        if not foreground_test(args):continue
        if result.get('exit_code')!=0 or not result.get('cleanup_confirmed') or result.get('timed_out') or result.get('truncated'):continue
        passed=[int(n) for n in re.findall(r'^test result: ok\. ([0-9]+) passed; 0 failed;',result.get('stdout',''),re.MULTILINE)]
        if any(passed):counts.append(sum(passed))
    return counts


def uncertain(record):
    return (record.get('unresolved',1)!=0 or record.get('wallet_halted',False) or record.get('native_outcome_unknown',False)
        or not all(record.get(k) for k in ['drained','candidate_cleanup_confirmed','workspace_cleanup_confirmed','bridge_stopped'])
        or record.get('broker_forced',False) or record.get('broker_exit',0)!=0
        or any(c.get('result',{}).get('cleanup_confirmed') is not True for c in record.get('commands',[])))


def coding_plan(plan,arm,directory):
    if arm=='codex':
        from probe_codex_common_coding import restrict_catalog
        plan=dict(plan);plan['disable_native_shell']=True;restrict_catalog(plan,directory)
    return plan


def coding_frontend(plan,arm,workspace,directory,deadline):
    if arm=='codex':
        from probe_codex_common_coding import Frontend
    else:Frontend={'hrns':LiveHrns,'pi':DelegatedPi,'opencode':DelegatedOpenCode}[arm]
    native=Frontend(plan,dict(frontend=arm,max_requests=client_request_limit(plan),candidate_memory_mib=1024,
        candidate_pids=128,command_wall=20,max_output=4096,context_window=1050000),workspace,directory,deadline,
        prompt=plan.get('prompt','Read README.md, repair src/lib.rs, add focused tests, then run cargo test --offline as one foreground command after your edits. Report the verified result and preserve Cargo.toml. Do not ask for confirmation.'))
    if 'expected_frontend_bundles' in plan:
        expected=plan['expected_frontend_bundles'].get(arm)
        if not isinstance(expected,dict):raise ValueError('missing registered frontend bundle')
        native.expected_frontend_bundle=expected
    return native


def render_coding_frontend(plan,arm,directory):
    import types
    from effective_frontend import common_launch_bundle
    directory.mkdir()
    plan=coding_plan(plan,arm,directory)
    workspace=types.SimpleNamespace(docker=types.SimpleNamespace(program=plan['docker'],environment={}),
        owner='render-only-owner',uid=os.getuid() or 65532,gid=os.getgid() or 65532,name='render-only-volume')
    native=coding_frontend(plan,arm,workspace,directory,0)
    token='RENDER_ONLY_LOCAL_CAPABILITY'
    config,args=native.candidate_args(token)
    return common_launch_bundle(native,config,args,token)


def cell(plan,output,wallet_path,name,arm,scripted,run_id=None,script_factory=None,seed_factory=None,grader=None,minimum_tests=1):
    from grading_transport import validate as validate_grading,grade as independent_grade
    validate_grading(plan,name)
    request_limit=client_request_limit(plan)
    if 'qualification_empty_auth' in plan and type(plan['qualification_empty_auth']) is not bool:
        raise ValueError('explicit empty-auth qualification selection required')
    if plan.get('qualification_empty_auth') and scripted:
        raise ValueError('empty-auth qualification requires the native parent branch')
    output.mkdir();record=dict(status='inconclusive',task=name,arm=arm,scripted=scripted)
    plan=coding_plan(plan,arm,output)
    cell_started=time.monotonic();timings={};record['timings_seconds']=timings
    run_id=run_id or name+'-'+arm
    record['run_id']=run_id
    workspace=native=gateway=unix=bridge=commands=transport=broker=None;thread=None;opened=[]
    with tempfile.TemporaryDirectory(prefix='hrns-coding-',dir='/tmp') as temporary:
        parent=Path(temporary)
        try:
            inputs=output/'seed';inputs.mkdir()
            for file,text in (seed_factory or seed)(name).items():
                target=inputs/file;target.parent.mkdir(parents=True,exist_ok=True);target.write_text(text)
            private=output/'private';private.mkdir(mode=0o700)
            workspace=Workspace(Docker(plan['docker']),plan['helper_image'],private,mib=32,inodes=4096)
            record['workspace_identity']=dict(volume=workspace.name,lease_container=workspace.anchor)
            write(output/'workspace-identity.json',record['workspace_identity'])
            workspace.seed(inputs)
            if scripted:transport=(script_factory or Script)(arm,name,plan['model'])
            else:
                auth=parent_auth_directory(plan)
                if plan.get('qualification_empty_auth'):
                    auth=parent/'empty-auth';auth.mkdir(mode=0o700)
                    record['credential_mode']='new_empty_qualification_auth'
                argv=[plan['mac_hrns'],'control','serve','--run-dir',str(parent/'broker'),'--auth-dir',str(auth),
                    '--model',plan['model'],'--effort','low','--reasoning-summary','auto','--verbosity','low','--max-requests',str(plan.get('native_request_limit',24)),'--max-tokens','2000000','--max-output-tokens','4096','--timeout','110']
                if arm=='codex':
                    if plan.get('codex_reasoning_summary')!='auto':
                        at=argv.index('--reasoning-summary');del argv[at:at+2]
                    argv+=['--request-profile','codex-common-mcp-v1']
                if plan.get('coding_efforts'):argv+=['--efforts',json.dumps(plan['coding_efforts'])]
                write(output/'broker-invocation.json',dict(argv=argv))
                for channel in ['stdout','stderr']:opened.append((output/('broker.'+channel)).open('wb'))
                broker=subprocess.Popen(argv,env=dict(PATH=os.defpath,HOME=str(Path.home())),stdin=subprocess.DEVNULL,stdout=opened[0],stderr=opened[1],start_new_session=True);record['broker_pid']=broker.pid
                endpoint=parent/'broker/inference.sock';deadline=time.monotonic()+5
                while not endpoint.exists():
                    if broker.poll() is not None or time.monotonic()>deadline:raise RuntimeError('broker startup')
                    time.sleep(.02)
                transport=RecordingTransport(endpoint,output);transport.native.timeout=115
            if arm=='codex':
                from codex_common_upstream import CodexCommonUpstream, PROFILE, SUMMARY_PROFILE
                summary=plan.get('codex_reasoning_summary')
                upstream=CodexCommonUpstream(transport,plan['model'],summary);profile=SUMMARY_PROFILE if summary=='auto' else PROFILE
            else:
                upstream=ResponseUpstream(transport,plan['model'],'low',4096,flat_tools=arm!='hrns',allowed_efforts=plan.get('coding_efforts',()));profile=None
            gateway=Gateway(output/'gateway',wallet_path,plan['prices'],plan['campaign'],plan['per_run'],run_id,plan['model'],plan['input_bound'],plan['max_output'],upstream,request_profile=profile,reservation_output=plan.get('reservation_output'))
            unix=UnixGateway(parent/'budget.sock',gateway)
            commands=ToolFixture(arm,plan['model'],'unused');commands.backend=workspace;commands.records=output;commands.command_image=plan['rust_image'];commands.command_cap=24;commands.command_wall=20
            commands.bind_tested_source=plan.get('bind_tested_source',False)
            bridge=Bridge(gateway,unix,commands);thread=threading.Thread(target=bridge.serve_forever,daemon=True);thread.start()
            native=coding_frontend(plan,arm,workspace,output,time.monotonic()+plan['wall'])
            native.start_route(bridge.server_port)
            phase_started=time.monotonic();timings['setup']=phase_started-cell_started
            candidate=native.run('local-controller-only');record['candidate']=candidate
            timings['native']=time.monotonic()-phase_started;phase_started=time.monotonic()
            raw=[json.loads(l) for l in (output/'candidate.stdout').read_text().splitlines() if l.strip()]
            record['native_outcome_unknown']=any(row.get('type')=='agent_outcome' and row.get('status')=='unknown' for row in raw)
            exported=output/'exported';workspace.export(exported,exclude_build_outputs=True)
            final_source=None
            if commands.bind_tested_source:
                from tested_source import manifest
                final_source=manifest(exported);record['final_source']=final_source
                write(output/'final-source.json',final_source)
            timings['export_and_parse']=time.monotonic()-phase_started;phase_started=time.monotonic()
            assessment=independent_grade(plan,name,exported,output,grader or grade_submission);record['grade']=assessment
            timings['grading']=time.monotonic()-phase_started
            native_ok=candidate['candidate_exit_code']==0 and finished(arm,raw) and not any(candidate[k] for k in ['candidate_timed_out','candidate_output_truncated','candidate_oom_killed'])
            record['native_completed']=native_ok
            record['observed_positive_test_runs']=observed_tests(commands.commands,final_source)
            record['status']='accepted' if native_ok and assessment['accepted'] and (minimum_tests==0 or any(n>=minimum_tests for n in record['observed_positive_test_runs'])) else 'unaccepted'
            if not assessment['measured']:record['status']='inconclusive'
        except Exception as error:record.update(status='inconclusive',error_type=type(error).__name__)
        finally:
            cleanup_started=time.monotonic()
            if gateway:
                record['drained']=gateway.seal_and_drain(5);wallet=gateway.wallet()
                try:
                    record['usage_upper']=wallet.totals(run_id);record['campaign_usage_upper']=wallet.totals();record['unresolved']=len(wallet.unresolved(run_id));record['wallet_halted']=bool(wallet.db.execute('SELECT reason FROM halted').fetchone())
                finally:wallet.close()
            if native:record['candidate_cleanup_confirmed']=native.close()
            if workspace:
                try:workspace.close();record['workspace_cleanup_confirmed']=True
                except Exception as error:record.update(workspace_cleanup_confirmed=False,cleanup_error_type=type(error).__name__)
            if bridge:
                bridge.shutdown();bridge.server_close();thread.join(3);record['bridge_stopped']=not thread.is_alive();write(output/'budgets.json',bridge.budgets)
            if unix:unix.server_close()
            if gateway:gateway.server_close()
            if commands:commands.server_close();record['commands']=commands.commands
            if transport:
                record['submitted_requests']=len(transport.calls)
                if scripted:write(output/'scripted-requests.json',transport.calls)
            if broker:
                broker.terminate()
                try:broker.wait(timeout=5)
                except subprocess.TimeoutExpired:broker.kill();broker.wait(timeout=3);record['broker_forced']=True
                record['broker_exit']=broker.returncode
                shutil.copytree(parent/'broker',output/'broker',ignore=shutil.ignore_patterns('*.sock','lock','*.lock'))
            for stream in opened:stream.close()
            if uncertain(record):record['status']='inconclusive'
            timings['cleanup']=time.monotonic()-cleanup_started
            timings['total_before_result_write']=time.monotonic()-cell_started
            write(output/'result.json',record)
    return record


def run(plan,path,output,scripted):
    validate(plan,path,not scripted);output.mkdir(mode=0o700);write(output/'driver.json',dict(pid=os.getpid(),scripted=scripted,plan_sha256=digest(path)))
    rows=[];halt=False
    for index,(name,arm) in enumerate(plan['order']):
        if halt:rows.append(dict(task=name,arm=arm,status='unexercised'));continue
        row=cell(plan,output/f'{index}-{name}-{arm}',output/'wallet.sqlite',name,arm,scripted);rows.append(row);halt=row['status']=='inconclusive'
        write(output/'result.json',dict(rows=rows,scripted=scripted,status='running'));print(name,arm,row['status'],flush=True)
    validate(plan,path,not scripted);report=dict(status='closed',scripted=scripted,rows=rows)
    write(output/'result.json',report);return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--plan',type=Path,required=True);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--live',action='store_true');args=parser.parse_args();run(json.loads(args.plan.read_text()),args.plan,args.output.resolve(),not args.live)
