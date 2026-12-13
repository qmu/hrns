"""Installed Pi JS on Linux: shared-volume native read/write/shell, scripted only."""
import argparse
import hashlib
import json
from pathlib import Path
import secrets
import threading
import time
from container_worker import Docker, Workspace
from frontend_memory import NativeFrontend
from probe_missing_harnesses import Fixture, MARKER
from codex_gateway_loop import response_events

ROOT=Path(__file__).resolve().parents[1]


def pi_events(raw):
    rows=[json.loads(line) for line in raw.splitlines() if line.strip()]
    tools=[e for e in rows if e.get('type')=='tool_execution_end']
    messages=[e['message'] for e in rows if e.get('type')=='message_end' and e.get('message',{}).get('role')=='assistant']
    final=messages[-1] if messages else {}
    return dict(event_count=len(rows), tool_calls=tools,
                final_text=''.join(p.get('text','') for p in final.get('content',[]) if p.get('type')=='text'),
                turn_completed=any(e.get('type')=='agent_end' for e in rows) and final.get('stopReason')=='stop',
                all_tools_succeeded=len(tools)==3 and all(e.get('isError') is False for e in tools))


class PiFrontend(NativeFrontend):
    def run(self, token, **kwargs):
        result=super().run(token, **kwargs)
        result['events']=pi_events((self.directory/'candidate.stdout').read_bytes())
        return result

    def candidate_args(self, token):
        model=self.plan['model']
        effort=self.plan.get('reasoning_effort','low')
        if effort not in ('low','medium','high'):raise ValueError('unsupported Pi reasoning effort')
        summary=self.plan.get('pi_reasoning_summary','auto')
        if summary not in ('auto',None):raise ValueError('unsupported Pi summary selection')
        model_config=dict(id=model,reasoning=True,contextWindow=self.cell.get('context_window',32768),maxTokens=self.cell.get('max_output',1024))
        if summary is None:
            # Public samplingParams overrides the whole reasoning object before sending.
            model_config['samplingParams']=dict(reasoning=dict(effort=effort))
        config=dict(providers=dict(sustained=dict(api='openai-responses',baseUrl='http://hrns-native-relay:8080/v1',
            apiKey='${HRNS_GATEWAY_TOKEN}',models=[model_config])))
        settings=self.directory/'models.json';settings.write_text(json.dumps(config))
        env=dict(HOME='/home/agent',TMPDIR='/tmp',PI_CODING_AGENT_DIR='/home/agent/pi',PI_OFFLINE='1',PI_TELEMETRY='0',
                 PATH='/usr/local/bin:/usr/bin:/bin',HRNS_GATEWAY_TOKEN=token)
        args=self.common_args(env,[(self.plan['pi_modules'],'/pi_modules'),(settings,'/models.json')])
        disable_retries=self.plan.get('pi_disable_retries')
        if disable_retries is not None and not isinstance(disable_retries,bool):raise ValueError('explicit Pi retry selection required')
        setup=''
        if disable_retries:
            retry_settings=self.directory/'pi-settings.json'
            retry_settings.write_text(json.dumps(dict(retry=dict(enabled=False,maxRetries=0,provider=dict(maxRetries=0)))))
            at=args.index('--mount');args[at:at]=['--mount',f'type=bind,src={retry_settings.resolve()},dst=/pi-settings.json,readonly']
            setup='cp /pi-settings.json /home/agent/pi/settings.json && '
        shell='mkdir -p /home/agent/pi && cp /models.json /home/agent/pi/models.json && '+setup+'exec node /pi_modules/@earendil-works/pi-coding-agent/dist/bundle/cli.js "$@"'
        return dict(model=model,api='openai-responses',offline=True),args+['--entrypoint','/bin/sh',self.image,'-c',shell,'pi-fixture',
            '--offline','--no-extensions','--no-mcp','--no-skills','--no-prompt-templates','--mode','json',
            '--session','/home/agent/session.jsonl','--model','sustained/'+model,'--thinking',effort,'-p','--',self.prompt]


class PiFixture(Fixture):
    def __init__(self,model,marker):
        self.marker=marker;self.verified_receipts=0
        super().__init__('codex',model=model)

    def reply(self,path,body):
        with self.lock:
            self.requests.append(dict(path=path,body=body));i=len(self.requests)
            if i>4 or path!='/v1/responses' or body.get('model')!=self.model or body.get('stream') is not True:
                self.stop_requested.set();return 400,b'{"error":"fixture contract"}'
            if i==1:
                names={t.get('name') for t in body.get('tools',[]) if t.get('type')=='function'}
                if not {'read','write','bash'}<=names:return 400,b'{"error":"native tools absent"}'
            else:
                receipts=[v for v in body.get('input',[]) if isinstance(v,dict) and v.get('type')=='function_call_output' and v.get('call_id')==f'pi_{i-1}']
                expected=self.marker if i in (2,4) else 'Successfully wrote'
                if len(receipts)!=1 or expected not in json.dumps(receipts[0].get('output')):
                    return 400,b'{"error":"matching successful receipt required"}'
                self.verified_receipts+=1
            if i<4:
                name,args=[('read',dict(path='/workspace/source.txt')),('write',dict(path='/workspace/copied.txt',content=getattr(self,'write_content',self.marker+'\n'))),
                           ('bash',dict(command=getattr(self,'command','cat /workspace/copied.txt')))][i-1]
                item=dict(type='function_call',id=f'fc_pi_{i}',call_id=f'pi_{i}',name=name,arguments=json.dumps(args),status='completed')
            else:item=dict(type='message',id='msg_pi_final',role='assistant',status='completed',content=[dict(type='output_text',text=MARKER,annotations=[])])
            return 200,b''.join(response_events(self.model,[item],i))


def run(output):
    output.mkdir(mode=0o700);(output/'driver.py').write_bytes(Path(__file__).read_bytes())
    plan=json.loads((ROOT/'eval/evidence/frontend-memory-compare-plan-5.json').read_text())
    prior=json.loads((ROOT/'eval/evidence/file-goal-comparison-20261113/plan.json').read_text())
    package=Path(prior['pi_native_package']);plan['pi_modules']=str(package.parents[1])
    metadata=json.loads((package/'package.json').read_text());assert metadata['version']=='1.3.0'
    # Only distribution dependencies are mounted; no agent home/auth/configuration.
    report=dict(status='inconclusive',external_model_requests=0,package_version=metadata['version'])
    workspace=native=fixture=None;thread=None
    try:
        private=output/'private';private.mkdir(mode=0o700)
        source=output/'source';source.mkdir();marker='PUBLIC_PI_'+secrets.token_hex(16);(source/'source.txt').write_text(marker+'\n')
        docker=Docker(plan['docker']);workspace=Workspace(docker,plan['helper_image'],private);workspace.seed(source)
        fixture=PiFixture(plan['model'],marker);thread=threading.Thread(target=fixture.serve_forever,daemon=True);thread.start()
        native=PiFrontend(plan,dict(frontend='pi',candidate_memory_mib=1024,candidate_pids=128),workspace,output,time.monotonic()+45,
                          prompt='Perform the prescribed native file and shell operations.')
        native.start_route(fixture.server_port);candidate=native.run('synthetic-local-only');report['candidate']=candidate
        raw=[json.loads(line) for line in (output/'candidate.stdout').read_text().splitlines() if line.strip()]
        texts=[p.get('text','') for e in raw if e.get('type')=='message_end' for p in e.get('message',{}).get('content',[]) if p.get('type')=='text']
        exported=output/'exported';workspace.export(exported)
        report.update(requests=len(fixture.requests),verified_receipts=fixture.verified_receipts,final_marker=MARKER in texts,
                      artifact_verified=all((exported/n).read_bytes()==(marker+'\n').encode() for n in ['source.txt','copied.txt']))
        report['status']='qualified' if (report['artifact_verified'] and report['final_marker'] and report['requests']==4 and report['verified_receipts']==3
            and candidate['events']['turn_completed'] and candidate['events']['all_tools_succeeded']
            and candidate['candidate_exit_code']==0 and not any(candidate[k] for k in ['candidate_oom_killed','candidate_timed_out','candidate_output_truncated'])) else 'failed'
    except Exception as error:report['error_type']=type(error).__name__
    finally:
        if native:report['candidate_cleanup_confirmed']=native.close()
        if workspace:
            try:workspace.close();report['workspace_cleanup_confirmed']=True
            except Exception as error:report.update(workspace_cleanup_confirmed=False,cleanup_error_type=type(error).__name__)
        if fixture:
            fixture.shutdown();fixture.server_close();thread.join(3);report['fixture_stopped']=not thread.is_alive()
            (output/'requests.json').write_text(json.dumps(fixture.requests,indent=2)+'\n')
        if not all(report.get(k) for k in ['candidate_cleanup_confirmed','workspace_cleanup_confirmed','fixture_stopped']):report['status']='inconclusive'
        report['scope']='Installed Pi1.3.0 distribution in Linux helper image. Scripted native file/shell and shared volume only; not coding/model quality or resource ranking. Candidate uses internal relay network, not command-backend network none.'
        (output/'result.json').write_text(json.dumps(report,indent=2)+'\n')
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    report=run(args.output.resolve());print(json.dumps(report,indent=2));raise SystemExit(0 if report['status']=='qualified' else 1)
