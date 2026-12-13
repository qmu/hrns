"""Synthetic Codex MCP coding qualification; no upstream inference or ranking."""
import argparse,hashlib,json,subprocess,threading,time
from pathlib import Path
from container_worker import Docker,Workspace
from frontend_memory import NativeFrontend
from probe_linux_filetools import ToolFixture,delegated_command
from codex_gateway_loop import response_events
from qualify_coding_tasks_v1 import grade_submission
from run_coding_comparison_v1 import Script,observed_tests,write,ROOT

def restrict_catalog(plan,output):
    catalog=json.loads(Path(plan['codex_catalog']).read_text())
    if len(catalog.get('models',[]))!=1:raise ValueError('single registered model required')
    changes={}
    for key in ['apply_patch_tool_type','multi_agent_version']:
        changes[key]=dict(before=catalog['models'][0][key],after=None)
        catalog['models'][0][key]=None
    target=output/'restricted-models.json';write(target,catalog);plan['codex_catalog']=str(target)
    write(output/'catalog-changes.json',changes)

class Frontend(NativeFrontend):
    def candidate_args(self,token):
        config,args=super().candidate_args(token)
        at=args.index('--entrypoint');args[at:at]=['--tmpfs',f'/workspace/.hrns:rw,nosuid,nodev,noexec,size=16m,uid={self.workspace.uid},gid={self.workspace.gid},mode=0700']
        settings=dict(command='/bin/sh',args=['-c','exec /hrns mcp --root /workspace --allow-exec --config /mcp.json 2>/proc/1/fd/2'],
            required=True,enabled_tools=['read','write','exec'],startup_timeout_sec=15,tool_timeout_sec=30,
            default_tools_approval_mode='approve')
        at=args.index('exec',args.index('--entrypoint')+1)
        extra=['-c','features.shell_tool=false'] if self.plan.get('disable_native_shell') else []
        for k,v in settings.items():extra+=['-c','mcp_servers.hrns_eval.'+k+'='+json.dumps(v)]
        args[at:at]=extra
        at=args.index('--entrypoint');launch=[args[at+1],*args[at+3:]]
        file=self.directory/'launch.json';write(file,launch)
        mcp=self.directory/'mcp.json';write(mcp,dict(executor_socket='/home/agent/parent/exec.sock',command_timeout_secs=20))
        mounts=[]
        for source,target in [(file,'/launch.json'),(mcp,'/mcp.json'),(Path(self.plan['hrns']),'/hrns'),(ROOT/'eval/fixtures/hrns_loopback_fixture.cjs','/loopback.cjs')]:
            mounts+=['--mount',f'type=bind,src={source.resolve()},dst={target},readonly']
        return config,args[:at]+mounts+['--entrypoint','node',self.image,'/loopback.cjs']

def receipt_valid(output, step):
    if not isinstance(output, list) or not output or any(not isinstance(x,dict) or x.get('type')!='input_text' or not isinstance(x.get('text'),str) for x in output):return False
    texts=[x['text'] for x in output]
    if step==1:return any('Implement pub fn run(input: &str) -> String' in text for text in texts)
    if step==2:
        for text in texts:
            try:value=json.loads(text)
            except (ValueError,TypeError):continue
            if isinstance(value,dict) and value.get('written')=='src/lib.rs' and type(value.get('bytes')) is int and value['bytes']>0:return True
        return False
    if step==3:return any(text.startswith('exit_code=0 timed_out=false truncated=false\n') and 'test result: ok. 2 passed; 0 failed;' in text for text in texts)
    return False

class Fixture(ToolFixture):
    def __init__(self,model,task_name):
        super().__init__('codex',model,'unused');self.command_wall=20;self.command_cap=4;self.script=Script('hrns',task_name,model)
    def reply(self,path,body):
        if path=='/exec':return delegated_command(self,body)
        with self.lock:
            self.requests.append(dict(path=path,body=body));i=len(self.requests)
            if path!='/v1/responses' or body.get('model')!=self.model or i>4:return 400,b'{"error":"fixture contract"}'
            if i>1:
                outputs=[x for x in body.get('input',[]) if x.get('type')=='function_call_output' and x.get('call_id')==f'call{i-1}']
                if len(outputs)!=1 or not receipt_valid(outputs[0].get('output'),i-1):return 400,b'{"error":"missing or failed receipt"}'
            if i<4:
                original=self.script.complete({})['output'][0];tool=original['name']
                names=[(t['name'],None) for t in body.get('tools',[]) if t.get('type')=='function' and t.get('name','').endswith('__'+tool)]
                names += [(tool,t['name']) for t in body.get('tools',[]) if t.get('type')=='namespace' and t.get('name')=='mcp__hrns_eval' and any(x.get('name')==tool for x in t.get('tools',[]))]
                if len(names)!=1:return 400,b'{"error":"MCP tool missing"}'
                original.pop('namespace',None);original['name']=names[0][0]
                if names[0][1]:original['namespace']=names[0][1]
                item=original
            else:item=dict(type='message',id='final',role='assistant',status='completed',content=[dict(type='output_text',text='Synthetic coding complete.',annotations=[])])
            return 200,b''.join(response_events(self.model,[item],i))

def run(output, task_name='intervals', disable_native_shell=False, restrict_native_tools=False, fixture_factory=None, *, client_settings=None, frontend_factory=Frontend, frontend_kind="codex", task_family="v1"):
    if task_family=="v1":
        if task_name not in ('intervals','ledger'):raise ValueError('known v1 task required')
        from coding_tasks_v1 import seed as task_seed
        submission_grader=grade_submission
    elif task_family=="v2" and task_name=="build_graph" and fixture_factory is not None:
        from coding_tasks_v2 import seed as task_seed
        from qualify_coding_tasks_v2 import grade_submission as submission_grader
    elif task_family=="frame-v1" and task_name=="frame-repair" and fixture_factory is not None:
        from frame_task_v1.oracle import seed as frame_seed
        from frame_task_v1.qualify import grade_submission as submission_grader
        task_seed=lambda name:frame_seed()
    else:raise ValueError('explicit qualified task family and fixture required')
    output.mkdir(mode=0o700);(output/'driver.py').write_bytes(Path(__file__).read_bytes())
    plan=json.loads((ROOT/'eval/evidence/coding-catalog-ab-v2-20261113/plan.json').read_text())
    if task_family=='frame-v1':
        from frame_task_v1.qualify import IMAGE
        plan['rust_image']=IMAGE
    cache=Path.home()/'Library/Caches/agent-worktrees/hrns/codex-linux-arm64-0.167.1'
    plan.update(disable_native_shell=disable_native_shell,codex=str(cache/'codex'),codex_rg=str(cache/'rg'),codex_catalog=str(ROOT/'eval/evidence/codex-linux-tools-v2-20261113/compat-models.json'))
    if client_settings is not None:
        if set(client_settings) != {'model','reasoning_effort','codex_reasoning_summary'}:
            raise ValueError('explicit synthetic model/effort/summary settings required')
        if client_settings['reasoning_effort'] not in ('low','medium','high') or client_settings['codex_reasoning_summary'] != 'none':
            raise ValueError('unsupported synthetic client settings')
        catalog=json.loads(Path(plan['codex_catalog']).read_text())
        if len(catalog.get('models',[])) != 1:raise ValueError('single synthetic model required')
        before=catalog['models'][0]['slug'];catalog['models'][0]['slug']=client_settings['model']
        path=output/'synthetic-models.json';write(path,catalog);plan.update(client_settings,codex_catalog=str(path))
        write(output/'client-settings.json',dict(settings=client_settings,catalog_slug_before=before,
            catalog_slug_after=client_settings['model'],other_model_metadata='inherited; not a vendor support claim'))
    if restrict_native_tools:
        if not disable_native_shell:raise ValueError('restricted profile requires native shell disabled')
        restrict_catalog(plan,output)
    report=dict(status='inconclusive',task=task_name,disable_native_shell=disable_native_shell,restrict_native_tools=restrict_native_tools,external_model_requests=0,track='common MCP tools; native Codex agent, hrns read/write/exec service; not default product')
    report['frontend_kind']=frontend_kind
    report['task_family']=task_family
    if frontend_kind!='codex':report['track']='native '+frontend_kind+' tools; common command extension/backend; not default product'
    # Additional clients provide their own actual runtime inventory; these are Codex registry artifacts.
    report['runtime_sha256']={k:hashlib.sha256(Path(plan[k]).read_bytes()).hexdigest() for k in ['codex','codex_rg','codex_catalog','hrns']}
    fixture=(fixture_factory or Fixture)(plan['model'],task_name);workspace=native=None
    thread=threading.Thread(target=fixture.serve_forever,daemon=True);thread.start()
    try:
        source=output/'seed';source.mkdir()
        for name,text in task_seed(task_name).items():
            p=source/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text)
        private=output/'private';private.mkdir(mode=0o700)
        workspace=Workspace(Docker(plan['docker']),plan['helper_image'],private,mib=32,inodes=4096);workspace.seed(source)
        fixture.backend=workspace;fixture.records=output;fixture.command_image=plan['rust_image']
        native=frontend_factory(plan,dict(frontend=frontend_kind,candidate_memory_mib=1024,candidate_pids=128),workspace,output,time.monotonic()+90,prompt='Use the configured MCP tools for the scripted coding control.')
        native.start_route(fixture.server_port);candidate=native.run('synthetic-only');report['candidate']=candidate
        exported=output/'exported';workspace.export(exported,exclude_build_outputs=True)
        grade=submission_grader(task_name,exported,output/'grader',plan['rust_image'],plan['docker']);report['grade']=grade
        tests=observed_tests(fixture.commands);report['observed_positive_test_runs']=tests
        family_qualified=True
        if task_family=='frame-v1':
            from tested_source import manifest
            final_source=manifest(exported)
            bound_tests=observed_tests(fixture.commands,final_source)
            report['final_source']=final_source;report['source_bound_positive_test_runs']=bound_tests
            family_qualified=bound_tests==[5]
        native_completed=candidate['events'].get('turn_completed')
        if frontend_kind=='opencode':
            from probe_linux_opencode import native_completion
            native_completed=native_completion((output/'candidate.stdout').read_bytes())
        report['status']='qualified' if candidate['candidate_exit_code']==0 and native_completed and not any(candidate[k] for k in ['candidate_timed_out','candidate_oom_killed','candidate_output_truncated']) and grade['accepted'] and tests and family_qualified and len(fixture.requests)==4 else 'failed'
    except Exception as e:report.update(error_type=type(e).__name__,reason=str(e)[:300])
    finally:
        report['resources']=(list(native.created)+list(getattr(native,'extra_resources',[]))) if native else []
        if native:report['resources'].append(('container',native.observer.name))
        if workspace:report['resources'].extend([('container',workspace.anchor),('volume',workspace.name)])
        for command in fixture.commands:
            if command.get('result',{}).get('container'):report['resources'].append(('container',command['result']['container']))
        receipt=output/'grader/receipt.json'
        if receipt.exists():report['resources'].append(('container',json.loads(receipt.read_text())['container']))
        if native:report['candidate_cleanup_confirmed']=native.close()
        if workspace:
            try:workspace.close();report['workspace_cleanup_confirmed']=True
            except Exception as e:report['workspace_cleanup_confirmed']=False
        fixture.shutdown();fixture.server_close();thread.join(3)
        report['fixture_stopped']=not thread.is_alive();report['requests']=len(fixture.requests)
        report['commands']=fixture.commands;write(output/'requests.json',fixture.requests)
        if not all(report.get(k) for k in ['candidate_cleanup_confirmed','workspace_cleanup_confirmed','fixture_stopped']):report['status']='inconclusive'
        report['absence']=[]
        from probe_claude_model_policy import object_absent
        for kind,name in report['resources']:
            check=subprocess.run([plan['docker'],kind,'inspect',name],capture_output=True,timeout=10)
            report['absence'].append(dict(kind=kind,name=name,absent=object_absent(check,kind,name)))
        if not report['absence'] or not all(row['absent'] for row in report['absence']):report['status']='inconclusive'
        write(output/'result.json',report)
    return report

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--task',choices=['intervals','ledger'],default='intervals');p.add_argument('--disable-native-shell',action='store_true');p.add_argument('--restrict-native-tools',action='store_true');a=p.parse_args();r=run(a.output.resolve(),a.task,a.disable_native_shell,a.restrict_native_tools);print(json.dumps(r,indent=2));raise SystemExit(r['status']!='qualified')
