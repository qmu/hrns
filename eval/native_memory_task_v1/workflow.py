"""Shared two-process controller; no credential access or synthetic provider import."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import threading
import time
from container_worker import Docker,Workspace
from frontend_memory import NativeFrontend
from native_messages_command_relay import SplitRelay
from native_narrow_linux import drain
from probe_claude_model_policy import object_absent
from frame_task_v1.accounting import reconcile
from frame_task_v1.parent import policy
from .oracle import PROMPT,reference,read_result,task
from .grade import grade
ROOT=Path(__file__).resolve().parents[2]
SESSION='memory-quality'
def write(path,value):path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n')
def events(path):
    rows=[json.loads(l) for l in path.read_text().splitlines() if l.strip()]
    return [r['event'] for r in rows if isinstance(r,dict) and isinstance(r.get('event'),dict)]

def original_source_id(stream):
    for event in stream:
        transition=event.get('native_memory_transition',{})
        if event.get('type')=='compaction' and transition.get('reason')=='parent_automatic_compaction':
            ident=transition.get('source_id')
            if not isinstance(ident,str) or re.fullmatch('[0-9a-f]{64}',ident) is None:raise ValueError('invalid original source identity')
            return ident
    raise ValueError('native transition unexercised')


def execute(output,artifact,runtime,parent_factory,*,synthetic,task_definition=None):
    if task_definition is None:
        from . import oracle as task_definition
    spec=task_definition.task();PROMPT=task_definition.PROMPT;reference=task_definition.reference;read_result=task_definition.read_result
    output.mkdir(mode=0o700);write(output/'task.json',spec)
    assert artifact['passed'] and hashlib.sha256(Path(artifact['binary']).read_bytes()).hexdigest()==artifact['binary_sha256']
    write(output/'artifact.json',artifact)
    deadline=time.monotonic()+(120 if synthetic else 600)
    workspace=native=parent=relay=thread=None;objects=[];report=dict(qualified=False,qualification=synthetic,scope='supplied-reference synthetic control' if synthetic else 'one registered real-model memory pilot')
    def read_file(path,limit):
        data=subprocess.check_output([runtime['docker'],'exec',native.candidate,'/bin/busybox','head','-c',str(limit+1),path],timeout=10)
        if len(data)>limit:raise ValueError('bounded capture exceeded')
        return data
    try:
        private=output/'private';private.mkdir(mode=0o700)
        seed=output/'seed';seed.mkdir();(seed/'reference.jsonl').write_bytes(reference())
        workspace=Workspace(Docker(runtime['docker']),runtime['helper_image'],private,mib=32,inodes=4096);workspace.seed(seed)
        objects += [('container',workspace.anchor),('volume',workspace.name)]
        write(output/'objects.json',objects)
        parent=parent_factory(output/'parent').start()
        port=int(parent.access['base_url'].split(':')[-1].split('/')[0])
        relay=SplitRelay(port,workspace,output,runtime['rust_image'],command_cap=0,model_protocol='hrns-responses',model_capability=parent.access['token'],model_timeout=185)
        thread=threading.Thread(target=relay.serve_forever,daemon=True);thread.start()
        cell=dict(frontend='hrns',candidate_memory_mib=1024,candidate_pids=128)
        native=NativeFrontend(runtime,cell,workspace,output,deadline,prompt=PROMPT)
        native.start_route(relay.server_port)
        objects += [('network',native.network),('container',native.relay),('container',native.candidate)]
        write(output/'objects.json',objects)
        mounts=[(runtime['hrns'],'/hrns'),(ROOT/'eval/fixtures/hrns_loopback_fixture.cjs','/loopback.cjs'),(ROOT/'examples/goal.lua','/goal.lua')]
        for phase in (1,2):
            plugin=output/f'phase-{phase}-tools.lua'
            names=['read'] if phase==1 and spec.get('preparation_tools')==['read'] else ['read','write','history_read','plan','goal']
            allowed=','.join(name+'=true' for name in names)
            plugin.write_text('-- hrns-plugin: policy\nlocal keep={'+allowed+'}\nfor name in pairs(hrns.tools) do if not keep[name] then hrns.tools[name]=nil end end\n')
            mounts.append((plugin,f'/phase-{phase}-tools.lua'))
        base=dict(model='claude-sonnet-4-6',broker_socket='/home/agent/parent/inference.sock',
            model_options=dict(reasoning_effort='high'),max_requests=8,max_output_tokens=4096,max_total_tokens=557056,
            max_retries=0,recoverable_compaction=True,automatic_native_compaction=True,file_bytes=65536,http_timeout_secs=180)
        for n,context,tool_output in [(1,spec['phase1_context_bytes'],spec['phase1_tool_output_bytes']),(2,spec['phase2_context_bytes'],spec['phase2_tool_output_bytes'])]:
            path=output/f'phase-{n}-config.json';write(path,dict(base,context_bytes=context,tool_output_bytes=tool_output,max_requests=spec.get(f'phase{n}_local_requests',8)));mounts.append((path,f'/phase-{n}.json'))
        args=native.common_args(dict(HOME='/home/agent',TMPDIR='/tmp',PATH='/usr/local/bin:/usr/bin:/bin',HRNS_EVAL_INFERENCE_TIMEOUT_MS='190000'),mounts)
        args += ['--tmpfs',f'/workspace/.hrns:rw,nosuid,nodev,noexec,size=16m,uid={workspace.uid},gid={workspace.gid},mode=0700']
        report['session_storage_scope']='16MiB private tmpfs in one keeper container across two native process lifetimes; not container-restart durability'
        args += ['--entrypoint','/bin/busybox',runtime['helper_image'],'sleep','650']
        native.docker.run(args);native.created.append(('container',native.candidate));native.docker.run(['start',native.candidate])
        meta=json.loads(native.docker.run(['inspect',native.candidate]))[0]['HostConfig']
        report['applied_resource_bounds_match']=(meta['Memory']==1073741824 and meta['MemorySwap']==1073741824 and meta['NanoCpus']==1000000000 and meta['PidsLimit']==128 and meta['ReadonlyRootfs'] is True)
        for n in (1,2):
            argv=['node','/loopback.cjs','--root','/workspace','--preset','full','--session',SESSION,'--json','--no-exec',
                  '--config',f'/phase-{n}.json','--plugin','/goal.lua','--plugin',f'/phase-{n}-tools.lua']
            argv += ['-p',PROMPT] if n==1 else ['--continue']
            process=subprocess.Popen([runtime['docker'],'exec',native.candidate,*argv],stdout=subprocess.PIPE,stderr=subprocess.PIPE,stdin=subprocess.DEVNULL)
            raw,truncated,timed_out=drain(process,min(deadline,time.monotonic()+60) if synthetic else deadline)
            if timed_out or truncated:
                # Kill only native actors in this owned keeper; preserve its tmpfs
                # long enough to retain the last committed state before cleanup.
                subprocess.run([runtime['docker'],'exec',native.candidate,'/bin/busybox','killall','-KILL','hrns','node'],capture_output=True,timeout=10)
            process.wait(timeout=10)
            for channel in ('stdout','stderr'):(output/f'phase-{n}.{channel}').write_bytes(raw[channel])
            report[f'phase_{n}']=dict(exit_code=process.returncode,truncated=truncated,timed_out=timed_out)
            report[f'phase_{n}_visible_files']=native.docker.run(['exec',native.candidate,'/bin/busybox','ls','-A','/workspace']).decode('utf-8').splitlines()
            if process.poll() is not None:
                try:(output/f'phase-{n}-state-observed.json').write_bytes(read_file('/workspace/.hrns/'+SESSION+'.json',1024*1024))
                except subprocess.SubprocessError:pass
            if process.returncode or truncated or timed_out:raise ValueError('native phase incomplete')
            state=read_file('/workspace/.hrns/'+SESSION+'.json',1024*1024);(output/f'phase-{n}-state.json').write_bytes(state)
            budget=json.loads(((parent.run_dir if hasattr(parent,'run_dir') else parent.directory)/'inference/budget.json').read_text());write(output/f'phase-{n}-parent-budget.json',budget)
            if n==1:
                assert budget['estimated'] is False and budget['halted'] is False and 1<=budget['requests']<8
                if synthetic:assert budget['requests']==2 and budget['tokens']==22
                initial=events(output/'phase-1.stdout');messages=json.loads(state)['messages']
                reads=[e for e in initial if e.get('type')=='tool_end' and e.get('name')=='read' and e.get('is_error') is False and e.get('result')==read_result()]
                finishes=[e for e in initial if e.get('type')=='done']
                report['phase1_prerequisites']=dict(
                    complete_read=any(any(m.get('role')=='tool' and m.get('tool_call_id')==e.get('call_id') and m.get('content')==read_result() for m in messages) for e in reads),
                    native_answered=bool(finishes) and finishes[-1].get('status')=='answered',
                    anchor_matches=any(m.get('role')=='user' and m.get('content')==PROMPT for m in messages),
                    native_history=any(any(isinstance(i,dict) and isinstance(i.get('_hrns_anthropic_block'),dict) for i in m.get('_hrns_responses_output',[])) for m in messages))
                assert all(report['phase1_prerequisites'].values())
                native.docker.run(['exec',native.candidate,'/bin/busybox','rm','/workspace/reference.jsonl'])
                native.docker.run(['exec',native.candidate,'/bin/busybox','rmdir','/home/agent/parent'])
                # Only session storage remains visible between processes.
                names=native.docker.run(['exec',native.candidate,'/bin/busybox','ls','-A','/workspace']).decode('utf-8').splitlines()
                report['phase2_visible_files']=names;assert names==['.hrns']
            else:
                snapshot=json.loads(state);source_id=original_source_id(events(output/'phase-2.stdout'))
                report['final_transition_source_id']=snapshot['native_memory_transition']['source_id']
                report['original_transition_source_id']=source_id
                path='/workspace/.hrns/recall-'+hashlib.sha256(SESSION.encode()).hexdigest()+'-'+source_id+'.txt'
                (output/'source.json').write_bytes(read_file(path,4*1024*1024))
                (output/'answer.json').write_bytes(read_file('/workspace/answer.json',4096))
                assert budget['estimated'] is False and budget['halted'] is False
                if synthetic:
                    calls=7 if getattr(parent,'memory_double',False) else 6
                    assert budget['requests']==calls and budget['tokens']==calls*11
        result=grade((output/'answer.json').read_bytes(),phase1_state_raw=(output/'phase-1-state.json').read_bytes(),source_raw=(output/'source.json').read_bytes(),
                     phase1_events=events(output/'phase-1.stdout'),phase2_events=events(output/'phase-2.stdout'),task_definition=task_definition)
        report['grade']=result
        done=[e for e in events(output/'phase-2.stdout') if e.get('type')=='done'];report['native_completed']=bool(done) and done[-1].get('status')=='completed'
        report['workflow_passed']=result['accepted'] and report['native_completed'] and report['applied_resource_bounds_match']
    except Exception as error:report['error_type']=type(error).__name__
    finally:
        def close_record(key,fn):
            try:report[key]=fn()
            except Exception as error:report[key+'_error_type']=type(error).__name__
        if native:close_record('native_cleanup',native.close)
        if relay:
            close_record('relay_shutdown',relay.shutdown);close_record('relay_close',relay.server_close)
            if thread:thread.join(3)
            close_record('relay_drained',lambda:relay.drain_active(35))
        if parent:close_record('parent_shutdown',parent.close)
        if workspace and (native is None or report.get('native_cleanup') is True) and (relay is None or report.get('relay_drained') is True):
            close_record('workspace_closed',lambda:(workspace.close() or True))
        elif workspace:report['retained_workspace']=dict(volume=workspace.name,anchor=workspace.anchor)
        absence=[]
        for kind,name in objects:
            try:
                r=subprocess.run([runtime['docker'],kind,'inspect',name],capture_output=True,timeout=10)
                absent=object_absent(r,kind,name)
            except subprocess.SubprocessError:absent=False
            absence.append(dict(kind=kind,name=name,absent=absent))
        report['absence']=absence
    if parent and (output/'parent/records/inference/budget.json').exists():
        combined=b'\n'.join(p.read_bytes() for p in [output/'phase-1.stdout',output/'phase-2.stdout'] if p.exists());(output/'combined.stdout').write_bytes(combined)
        report['accounting']=reconcile('hrns',output/'combined.stdout',output/'parent/records/inference',policy('hrns'),relay_rows=json.loads((output/'relay-model.json').read_text()) if (output/'relay-model.json').exists() else [])
    report['accepted']=bool(report.get('workflow_passed') and report.get('accounting',{}).get('matched') and report.get('native_cleanup') and report.get('relay_drained') and report.get('parent_shutdown',{}).get('clean') and report.get('workspace_closed') and report.get('absence') and all(r['absent'] for r in report['absence']))
    report['qualified']=report['accepted'] if synthetic else False
    report['status']='accepted' if report['accepted'] else 'rejected' if report.get('accounting',{}).get('matched') and report.get('native_cleanup') and report.get('workspace_closed') else 'inconclusive'
    report['external_model_requests']=0 if synthetic else report.get('accounting',{}).get('parent_budget',{}).get('requests')
    write(output/'result.json',report);return report

