"""Actual Claude Code/native test parent/synthetic Messages coding qualification."""
import argparse,hashlib,json,os,signal,subprocess,time
from pathlib import Path
from probe_claude_split_coding import cell,ROOT

class Parent:
    def __init__(self,model,output,usage_mode="uncached"):
        if usage_mode not in ("uncached","cached"):raise ValueError("explicit synthetic usage mode required")
        model.cached_usage=usage_mode=="cached"
        model.thinking='disabled';model.explicit_cache_usage=True
        self.directory=output/'native-parent';self.directory.mkdir(mode=0o700)
        self.stdout=(self.directory/'stdout').open('wb');self.stderr=(self.directory/'stderr').open('wb')
        command=['cargo','test','--all-features','--bin','hrns-control','controller::portable_fixture::pinned_claude_native_messages_roundtrip','--','--exact','--ignored','--nocapture']
        (self.directory/'invocation.json').write_text(json.dumps(command)+'\n')
        env=dict(os.environ,HRNS_MESSAGES_FIXTURE_DIR=str(self.directory),HRNS_MESSAGES_FIXTURE_USAGE=usage_mode,HRNS_MESSAGES_FIXTURE_UPSTREAM=f'http://127.0.0.1:{model.server_port}/v1/messages')
        self.process=subprocess.Popen(command,cwd=ROOT,env=env,stdout=self.stdout,stderr=self.stderr,start_new_session=True)
        try:
            deadline=time.monotonic()+90
            while not (self.directory/'ready.json').exists():
                if self.process.poll() is not None or time.monotonic()>deadline:raise RuntimeError('native Messages fixture startup')
                time.sleep(.05)
            self.port=int(json.loads((self.directory/'ready.json').read_text())['host'].rsplit(':',1)[1])
        except BaseException:
            self.close();raise
    def close(self):
        (self.directory/'stop').write_text('stop\n')
        try:self.process.wait(timeout=20)
        except subprocess.TimeoutExpired:
            os.killpg(self.process.pid,signal.SIGTERM)
            try:self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:os.killpg(self.process.pid,signal.SIGKILL);self.process.wait(timeout=5)
        self.stdout.close();self.stderr.close()
        record=dict(exit_code=self.process.returncode)
        try:os.killpg(self.process.pid,0);record['process_group_absent']=False
        except ProcessLookupError:record['process_group_absent']=True
        result=self.directory/'fixture-result.json'
        if result.exists():record.update(json.loads(result.read_text()))
        return record

def run(output,task_name="intervals",hrns_artifact=None,*,frontend_factory=None,usage_mode="uncached"):
    if usage_mode not in ("uncached","cached") or usage_mode=="cached" and task_name!="frame-repair":raise ValueError("explicit frame-only usage mode required")
    output.mkdir(mode=0o700)
    for source in [Path(__file__),ROOT/'eval/probe_claude_split_coding.py',ROOT/'eval/native_messages_command_relay.py']:
        (output/source.name).write_bytes(source.read_bytes())
    sources=output/'fixture-source';sources.mkdir()
    for name in ['gateway.rs','inference.rs','portable_fixture.rs']:
        (sources/name).write_bytes((ROOT/'src/control'/name).read_bytes())
    plan=json.loads((ROOT/'eval/evidence/coding-catalog-ab-v2-20261113/plan.json').read_text())
    artifact=json.loads((ROOT/'eval/evidence/claude-linux-artifact-20261113/artifact.json').read_text())
    tool=json.loads((hrns_artifact or ROOT/'eval/evidence/hrns-native-linux-20261115/build.json').read_text())
    plan.update(claude=artifact['path'],hrns=tool['binary'])
    for name,expected in [(plan['claude'],artifact['sha256']),(plan['hrns'],tool['binary_sha256'])]:
        assert hashlib.sha256(Path(name).read_bytes()).hexdigest()==expected
    (output/'runtime.json').write_text(json.dumps(dict(claude=artifact,hrns=tool,model='claude-sonnet-4-6',effort='high',thinking='disabled',input_allowance=200000,output=4096,external_model_requests=0),indent=2)+'\n')
    if task_name=='frame-repair':
        from frame_task_v1.qualify import IMAGE
        plan['rust_image']=IMAGE
    result=cell(output/(task_name+'-reference'),task_name,False,plan,parent_factory=lambda model,directory:Parent(model,directory,usage_mode),task_family='frame-v1' if task_name=='frame-repair' else 'v2' if task_name=='build_graph' else 'v1',frontend_factory=frontend_factory)
    parent=result.get('native_parent',{});budget=parent.get('budget',{})
    qualified=(result['status']=='qualified' and parent.get('exit_code')==0 and parent.get('process_group_absent') and parent.get('handled')==4 and budget.get('requests')==4 and budget.get('tokens')==(44 if usage_mode=='cached' else 100) and budget.get('estimated') is False and budget.get('halted') is False)
    report=dict(synthetic_usage_mode=usage_mode,status='qualified_synthetic_native_pipeline' if qualified else 'inconclusive',external_model_requests=0,cell=result)
    (output/'result.json').write_text(json.dumps(report,indent=2)+'\n');return report

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',required=True,type=Path);parser.add_argument('--task',choices=['intervals','build_graph','frame-repair'],default='intervals');parser.add_argument('--hrns-artifact',type=Path);args=parser.parse_args()
    result=run(args.output.resolve(),args.task,args.hrns_artifact);print(json.dumps(dict(status=result['status'],external_model_requests=0)))
    raise SystemExit(result['status']!='qualified_synthetic_native_pipeline')
