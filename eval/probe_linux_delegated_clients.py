"""Pi/OpenCode public command overrides to the same offline Linux volume backend."""
import argparse
import hashlib
import json
from pathlib import Path
import secrets
import threading
import time
from container_worker import Docker, Workspace
from frontend_memory import NativeFrontend
from probe_linux_pi import PiFrontend, PiFixture
from probe_linux_filetools import ToolFixture, delegated_command, HrnsFrontend, hrns_events
from probe_missing_harnesses import MARKER

ROOT=Path(__file__).resolve().parents[1]
ADAPTERS=ROOT/'eval/sustained_goal'
WRAPPER=ROOT/'eval/fixtures/hrns_loopback_fixture.cjs'


class DelegatedPiFixture(PiFixture):
    def __init__(self,model,marker):
        super().__init__(model,marker);self.commands=[];self.backend=None;self.records=None
    def reply(self,path,body):
        return delegated_command(self,body) if path=='/exec' else super().reply(path,body)


def wrap(frontend,config,args):
    command=frontend.directory/'command.json'
    command.write_text(json.dumps(dict(socket='/home/agent/parent/exec.sock',workspace='/workspace',wall_seconds=frontend.cell.get('command_wall',5),output_limit=65536)));command.chmod(0o644)
    index=args.index('--entrypoint')
    # Preserve the installed client's normal launch and native file tools.
    launch=[args[index+1],*args[index+3:]]
    if frontend.cell['frontend']=='pi':
        at=launch.index('-p');launch[at:at]=['-e','/adapters/pi_native/extension.ts']
    else:
        env=args.index('OPENCODE_CONFIG_CONTENT='+json.dumps(config))
        options=dict(config='/home/agent/parent/command.json')
        if 'opencode_allowed_tools' in frontend.plan:options['allowed_tools']=frontend.plan['opencode_allowed_tools']
        if 'opencode_disable_retries' in frontend.plan:options['disable_retries']=frontend.plan['opencode_disable_retries']
        if frontend.plan.get('opencode_observe_model'):options['observe_model_id']=frontend.plan['model']
        config=dict(config,plugins=[dict(package='/adapters/opencode_native',options=options)])
        args[env]='OPENCODE_CONFIG_CONTENT='+json.dumps(config)
    launch_file=frontend.directory/'launch.json';launch_file.write_text(json.dumps(launch))
    extra=['--env','NODE_PATH=/pi_modules','--env','HRNS_PI_EXECUTOR_CONFIG=/home/agent/parent/command.json']
    for source,target in [(ADAPTERS,'/adapters'),(WRAPPER,'/loopback.cjs'),(command,'/command-template.json'),(launch_file,'/launch.json')]:
        extra+=['--mount',f'type=bind,src={source.resolve()},dst={target},readonly']
    return config,args[:index]+extra+['--entrypoint','node',frontend.image,'/loopback.cjs']


class DelegatedPi(PiFrontend):
    def candidate_args(self,token):return wrap(self,*super().candidate_args(token))


class DelegatedOpenCode(NativeFrontend):
    def candidate_args(self,token):return wrap(self,*super().candidate_args(token))


def run(output,arm,build_control=False):
    output.mkdir(mode=0o700);(output/'driver.py').write_bytes(Path(__file__).read_bytes());(output/'wrapper.cjs').write_bytes(WRAPPER.read_bytes())
    plan=json.loads((ROOT/'eval/evidence/frontend-memory-compare-plan-5.json').read_text())
    if arm=='pi':
        prior=json.loads((ROOT/'eval/evidence/file-goal-comparison-20261113/plan.json').read_text());plan['pi_modules']=str(Path(prior['pi_native_package']).parents[1])
    elif arm=='hrns':
        artifact=json.loads((ROOT/'eval/evidence/hrns-linux-current-20261113/build-cargo-cache-finalized.json').read_text());plan['hrns']=artifact['binary'];assert hashlib.sha256(Path(artifact['binary']).read_bytes()).hexdigest()==artifact['binary_sha256']
    else:
        artifact=json.loads((ROOT/'eval/evidence/hrns-linux-current-20261113/opencode-artifact.json').read_text());plan['opencode']=artifact['path'];assert hashlib.sha256(Path(artifact['path']).read_bytes()).hexdigest()==artifact['sha256']
    sources=[Path(__file__),WRAPPER,ROOT/'eval/probe_linux_filetools.py',ROOT/'eval/probe_linux_pi.py',ADAPTERS/'pi_native/extension.ts',ADAPTERS/'pi_native/transport.mjs',ADAPTERS/'opencode_native/index.ts']
    hashes={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sources}
    (output/'sources.json').write_text(json.dumps(hashes,indent=2)+'\n')
    report=dict(arm=arm,status='inconclusive',external_model_requests=0,command_image=plan['rust_image'],build_control=build_control)
    workspace=native=fixture=None;thread=None
    try:
        private=output/'private';private.mkdir(mode=0o700);source=output/'source';source.mkdir();marker='PUBLIC_DELEGATED_'+secrets.token_hex(16);(source/'source.txt').write_text(marker+'\n')
        workspace=Workspace(Docker(plan['docker']),plan['helper_image'],private);workspace.seed(source)
        fixture=DelegatedPiFixture(plan['model'],marker) if arm=='pi' else ToolFixture(arm,plan['model'],marker)
        expected=(marker+'\n').encode()
        if build_control:
            program='fn main(){assert!(std::fs::write("/root-write-probe",b"x").is_err());assert!(std::fs::write("/workspace/.hrns/probe",b"x").is_err());println!("'+marker+'");}\n'
            fixture.write_content=program;fixture.command='rustc --crate-name proof copied.txt -o proof && ./proof'
            fixture.exec_argv=['/bin/busybox','sh','-c',fixture.command];expected=program.encode()
            (output/'expected-program.rs').write_bytes(expected)
        fixture.backend=workspace;fixture.records=output;fixture.command_image=plan['rust_image']
        thread=threading.Thread(target=fixture.serve_forever,daemon=True);thread.start()
        frontend={'pi':DelegatedPi,'opencode':DelegatedOpenCode,'hrns':HrnsFrontend}[arm]
        native=frontend(plan,dict(frontend=arm,max_requests=4,candidate_memory_mib=1024,candidate_pids=128),workspace,output,time.monotonic()+45,prompt='Perform the prescribed native read, write and command operations.')
        native.start_route(fixture.server_port);candidate=native.run('synthetic-local-only');report['candidate']=candidate
        exported=output/'exported';workspace.export(exported)
        report.update(requests=len(fixture.requests),delegated_commands=len(fixture.commands),artifact_verified=(exported/'source.txt').read_bytes()==(marker+'\n').encode() and (exported/'copied.txt').is_file() and (exported/'copied.txt').read_bytes()==expected)
        if build_control:
            proof=exported/'proof';report['binary_produced']=proof.is_file()
            if proof.is_file():
                data=proof.read_bytes();(output/'binary.json').write_text(json.dumps(dict(sha256=hashlib.sha256(data).hexdigest(),bytes=len(data)),indent=2)+'\n');proof.unlink()
            report['artifact_verified']=report['artifact_verified'] and report['binary_produced']
        commands_ok=len(fixture.commands)==1 and all(c.get('result',{}).get('exit_code')==0 and c['result']['cleanup_confirmed'] and c['result']['stdout']==marker+'\n' for c in fixture.commands)
        raw=[json.loads(l) for l in (output/'candidate.stdout').read_text().splitlines() if l.strip()]
        if arm=='pi':events=candidate['events'];native_ok=events['turn_completed'] and events['all_tools_succeeded'] and events['final_text']==MARKER
        elif arm=='hrns':native_ok=all(hrns_events(raw).values())
        else:
            tools=[e.get('part',{}) for e in raw if e.get('type')=='tool_use']
            native_ok=len(tools)==3 and all(t.get('state',{}).get('status')=='completed' for t in tools) and any(e.get('type')=='step_finish' and e.get('part',{}).get('reason')=='stop' for e in raw) and candidate['events']['final_text']==MARKER
        report.update(native_verified=native_ok,commands_verified=commands_ok)
        report['status']='qualified' if (native_ok and commands_ok and report['artifact_verified'] and report['requests']==4 and candidate['candidate_exit_code']==0 and not any(candidate[k] for k in ['candidate_timed_out','candidate_output_truncated','candidate_oom_killed'])) else 'failed'
    except Exception as error:report['error_type']=type(error).__name__
    finally:
        if native:report['candidate_cleanup_confirmed']=native.close()
        if workspace:
            try:workspace.close();report['workspace_cleanup_confirmed']=True
            except Exception as error:report.update(workspace_cleanup_confirmed=False,cleanup_error_type=type(error).__name__)
        if fixture:
            fixture.shutdown();fixture.server_close();thread.join(3);report['fixture_stopped']=not thread.is_alive();(output/'requests.json').write_text(json.dumps(fixture.requests,indent=2)+'\n')
        report['sources_unchanged']=all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==sha for p,sha in hashes.items())
        if not report['sources_unchanged'] or not all(report.get(k) for k in ['candidate_cleanup_confirmed','workspace_cleanup_confirmed','fixture_stopped']):report['status']='inconclusive'
        report['scope']='Public command overrides via same external Linux Workspace.tool/volume and pinned Rust image. Scripted file/command routing only; agent containers still have internal inference connectivity. Not arbitrary hostile-code certification, matched model quality, default behavior or performance ranking.'
        (output/'result.json').write_text(json.dumps(report,indent=2)+'\n')
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--arm',choices=['hrns','pi','opencode'],required=True);parser.add_argument('--build-control',action='store_true');args=parser.parse_args()
    report=run(args.output.resolve(),args.arm,args.build_control);print(json.dumps(report,indent=2));raise SystemExit(0 if report['status']=='qualified' else 1)
