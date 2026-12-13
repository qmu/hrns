"""Current hrns/OpenCode native Linux file/exec qualification; scripted only."""
import argparse
import hashlib
import json
from pathlib import Path
import secrets
import threading
import time
from container_worker import Docker, Workspace
from sustained_goal.host_command_fixture import validate
from frontend_memory import NativeFrontend
from probe_missing_harnesses import Fixture, MARKER
from codex_gateway_loop import response_events

ROOT=Path(__file__).resolve().parents[1]


def hrns_events(rows):
    events=[row.get('event',{}) for row in rows]
    tools=[e for e in events if e.get('type')=='tool_end']
    done=[e for e in events if e.get('type')=='done']
    success=([e.get('name') for e in tools]==['read','write','exec']
             and all(e.get('is_error') is False for e in tools)
             and str(tools[-1].get('result','')).startswith('exit_code=0 timed_out=false truncated=false'))
    final=bool(done) and done[-1].get('status')=='answered' and done[-1].get('text')==MARKER
    return dict(native_tool_success=success,native_final_event=final)


class HrnsFrontend(NativeFrontend):
    def candidate_args(self, token):
        config=dict(model=self.plan['model'],base_url='http://127.0.0.1:8080/v1',max_requests=4,max_output_tokens=1024,
                    max_total_tokens=200000,command_timeout_secs=5,executor_socket='/home/agent/parent/exec.sock')
        settings=self.directory/'hrns.json';settings.write_text(json.dumps(config))
        env=dict(HOME='/home/agent',TMPDIR='/tmp',PATH='/usr/local/bin:/usr/bin:/bin')
        args=self.common_args(env,[(self.plan['hrns'],'/hrns'),(settings,'/hrns.json'),(ROOT/'eval/fixtures/hrns_loopback_fixture.cjs','/loopback.cjs')])
        args += ['--tmpfs', f'/workspace/.hrns:rw,nosuid,nodev,noexec,size=16m,uid={self.workspace.uid},gid={self.workspace.gid},mode=0700']
        return config,args+['--entrypoint','node',self.image,'/loopback.cjs','--root','/workspace','--preset','full','--json',
                           '--config','/hrns.json','--session','linux-qualification','--allow-exec','-p',self.prompt]


def delegated_command(fixture,body):
    with fixture.lock:
        if fixture.backend is None or len(fixture.commands)>=getattr(fixture,'command_cap',4):return 400,b'{"error":"command authority absent or exhausted"}'
        validate(body)
        if body['timeout_secs']>getattr(fixture,'command_wall',5):return 400,b'{"error":"command time bound"}'
        index=len(fixture.commands);fixture.commands.append(dict(request=body))
        (fixture.records/f'command-{index}-intent.json').write_text(json.dumps(body,indent=2)+'\n')
        audit=None
        if getattr(fixture,'bind_tested_source',False):
            from tested_source import foreground_test,capture
            if foreground_test(body['argv']):
                audit=dict(before=capture(fixture.backend))
                fixture.commands[index]['tested_source']=audit
        result=fixture.backend.tool({k:body[k] for k in ['argv','timeout_secs','output_limit']},getattr(fixture, 'command_image', fixture.backend.helper_image),deadline=time.monotonic()+getattr(fixture,'command_wall',5)+10)
        fixture.commands[index]['result']=result
        (fixture.records/f'command-{index}-result.json').write_text(json.dumps(result,indent=2)+'\n')
        if audit is not None:
            audit['after']=capture(fixture.backend)
            (fixture.records/f'command-{index}-tested-source.json').write_text(json.dumps(audit,indent=2)+'\n')
        return 200,json.dumps(result).encode()


class ToolFixture(Fixture):
    def __init__(self, arm, model, marker):
        self.client=arm;self.marker=marker;self.receipts=0;self.commands=[];self.backend=None;self.records=None
        super().__init__('codex',model=model)

    def reply(self,path,body):
        if path=='/exec':return delegated_command(self,body)
        with self.lock:
            self.requests.append(dict(path=path,body=body));i=len(self.requests)
            chat=self.client=='hrns' and not getattr(self,'responses',False);failure=(400,b'{"error":"native roundtrip contract refused"}')
            if i>4:
                self.stop_requested.set();return failure
            if path!=('/v1/chat/completions' if chat else '/v1/responses') or body.get('model')!=self.model:return failure
            if i>1:
                if chat:returned=[m for m in body.get('messages',[]) if m.get('role')=='tool' and m.get('tool_call_id')==f'fixture_{i-1}']
                else:returned=[m for m in body.get('input',[]) if m.get('type')=='function_call_output' and m.get('call_id')==f'fixture_{i-1}']
                if len(returned)!=1:return failure
                receipt=returned[0].get('content') if chat else returned[0].get('output')
                if i in (2,4) and self.marker not in json.dumps(receipt):return failure
                if i==4 and self.client=='hrns' and 'exit_code=0' not in str(receipt):return failure
                self.receipts+=1
            if i==1:name,args='read',dict(path='source.txt' if self.client=='hrns' else '/workspace/source.txt')
            elif i==2:
                if self.client=='hrns':name,args='write',dict(path='copied.txt',content=getattr(self,'write_content',self.marker+'\n'))
                else:name,args='patch',dict(patchText='*** Begin Patch\n*** Add File: /workspace/copied.txt\n'+''.join('+'+line+'\n' for line in getattr(self,'write_content',self.marker+'\n').splitlines())+'*** End Patch')
            elif i==3:
                name,args=('exec',dict(argv=getattr(self,'exec_argv',['/bin/busybox','cat','copied.txt']))) if self.client=='hrns' else ('shell',dict(command=getattr(self,'command','cat /workspace/copied.txt'),timeout=5000))
            if chat:
                message=dict(role='assistant',content=MARKER) if i==4 else dict(role='assistant',content=None,tool_calls=[dict(id=f'fixture_{i}',type='function',function=dict(name=name,arguments=json.dumps(args)))])
                return 200,json.dumps(dict(id=f'fixture_{i}',object='chat.completion',model=self.model,choices=[dict(index=0,message=message,finish_reason='stop' if i==4 else 'tool_calls')],usage=dict(prompt_tokens=20,completion_tokens=5,total_tokens=25))).encode()
            item=(dict(type='message',id='msg_final',role='assistant',status='completed',content=[dict(type='output_text',text=MARKER,annotations=[])]) if i==4 else dict(type='function_call',id=f'fc_{i}',call_id=f'fixture_{i}',name=name,arguments=json.dumps(args),status='completed'))
            if self.client=='hrns' and item.get('type')=='function_call':item['namespace']='hrns'
            return 200,b''.join(response_events(self.model,[item],i))


def run(output,arm):
    output.mkdir(mode=0o700);(output/'driver.py').write_bytes(Path(__file__).read_bytes())
    plan=json.loads((ROOT/'eval/evidence/frontend-memory-compare-plan-5.json').read_text())
    artifacts=ROOT/'eval/evidence/hrns-linux-current-20261113'
    registration=json.loads((artifacts/('build-cargo-cache-finalized.json' if arm=='hrns' else 'opencode-artifact.json')).read_text())
    binary=Path(registration['binary' if arm=='hrns' else 'path']);sha=registration['binary_sha256' if arm=='hrns' else 'sha256'];assert hashlib.sha256(binary.read_bytes()).hexdigest()==sha;plan[arm]=str(binary)
    report=dict(arm=arm,status='inconclusive',external_model_requests=0,binary_sha256=sha)
    workspace=native=fixture=None;thread=None
    try:
        private=output/'private';private.mkdir(mode=0o700);source=output/'source';source.mkdir();marker='PUBLIC_LINUX_'+secrets.token_hex(16);(source/'source.txt').write_text(marker+'\n')
        docker=Docker(plan['docker']);workspace=Workspace(docker,plan['helper_image'],private);workspace.seed(source)
        fixture=ToolFixture(arm,plan['model'],marker);fixture.backend=workspace;fixture.records=output;fixture.command_image=plan['rust_image']
        thread=threading.Thread(target=fixture.serve_forever,daemon=True);thread.start()
        frontend=HrnsFrontend if arm=='hrns' else NativeFrontend
        native=frontend(plan,dict(frontend=arm,max_requests=4,candidate_memory_mib=1024,candidate_pids=128),workspace,output,time.monotonic()+40,prompt='Perform the prescribed native read, write and command operations.')
        native.start_route(fixture.server_port);candidate=native.run('synthetic-local-only');report['candidate']=candidate
        raw=[json.loads(l) for l in (output/'candidate.stdout').read_text().splitlines() if l.strip()]
        exported=output/'exported';workspace.export(exported)
        report.update(requests=len(fixture.requests),matching_receipts=fixture.receipts,delegated_commands=len(fixture.commands),
            artifact_verified=all((exported/n).is_file() and (exported/n).read_bytes()==(marker+'\n').encode() for n in ['source.txt','copied.txt']))
        if arm=='hrns':
            parsed=hrns_events(raw)
            final=parsed['native_final_event'];success=parsed['native_tool_success']
        else:
            tools=[e.get('part',{}) for e in raw if e.get('type')=='tool_use']
            final=any(e.get('type')=='step_finish' and e.get('part',{}).get('reason')=='stop' for e in raw)
            success=len(tools)==3 and all(e.get('state',{}).get('status')=='completed' for e in tools)
        report.update(native_tool_success=success,native_final_event=final)
        report['status']='qualified' if (report['artifact_verified'] and success and final and report['requests']==4 and report['matching_receipts']==3 and candidate['candidate_exit_code']==0 and not any(candidate[k] for k in ['candidate_timed_out','candidate_output_truncated','candidate_oom_killed'])) else 'failed'
    except Exception as error:report['error_type']=type(error).__name__
    finally:
        if native:report['candidate_cleanup_confirmed']=native.close()
        if workspace:
            try:workspace.close();report['workspace_cleanup_confirmed']=True
            except Exception as error:report.update(workspace_cleanup_confirmed=False,cleanup_error_type=type(error).__name__)
        if fixture:
            fixture.shutdown();fixture.server_close();thread.join(3);report['fixture_stopped']=not thread.is_alive();(output/'requests.json').write_text(json.dumps(fixture.requests,indent=2)+'\n')
        if not all(report.get(k) for k in ['candidate_cleanup_confirmed','workspace_cleanup_confirmed','fixture_stopped']):report['status']='inconclusive'
        report['scope']='Native Linux file/exec paths on shared volume, scripted inference. hrns uses Chat Completions, OpenCode Responses. Not same-model task comparison, matched offline authority, general sandbox certification or quality ranking.'
        (output/'result.json').write_text(json.dumps(report,indent=2)+'\n')
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--arm',choices=['hrns','opencode'],required=True);args=parser.parse_args()
    report=run(args.output.resolve(),args.arm);print(json.dumps(report,indent=2));raise SystemExit(0 if report['status']=='qualified' else 1)
