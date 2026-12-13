"""Exercise frozen launch adapters using existing native test parents, no vendor auth."""
import argparse
import hashlib
import json
from pathlib import Path
import time
from .comparison import CLIENTS
from .frontends import create
from probe_portable_codex_pipeline import execute
from probe_claude_native_parent import run as claude_run
from test_frontend_memory import FakeWorkspace

ROOT=Path(__file__).resolve().parents[2]
ARTIFACT=ROOT/'eval/evidence/hrns-linux-frame-current-20261115/build.json'


def runtime_inputs(plan, artifact=ARTIFACT):
    inputs=dict(plan)
    current=json.loads(Path(artifact).read_text())
    if not current['passed'] or hashlib.sha256(Path(current['binary']).read_bytes()).hexdigest()!=current['binary_sha256']:
        raise ValueError('unqualified current Full binary')
    inputs['hrns']=current['binary']
    prior=json.loads((ROOT/'eval/evidence/file-goal-comparison-20261113/plan.json').read_text())
    inputs['pi_modules']=str(Path(prior['pi_native_package']).parents[1])
    for client,record in [('claude','claude-linux-artifact-20261113/artifact.json'),('opencode','hrns-linux-current-20261113/opencode-artifact.json')]:
        artifact=json.loads((ROOT/'eval/evidence'/record).read_text())
        if hashlib.sha256(Path(artifact['path']).read_bytes()).hexdigest()!=artifact['sha256']:
            raise ValueError('changed pinned client')
        inputs[client]=artifact['path']
    return inputs


def run(output, clients=CLIENTS, *, usage_mode="uncached"):
    if usage_mode not in ('uncached','cached'):raise ValueError('explicit synthetic usage mode required')
    if len(set(clients))!=len(clients) or any(c not in CLIENTS for c in clients):
        raise ValueError('explicit unique qualified clients required')
    output.mkdir(mode=0o700)
    rows=[]
    for client in clients:
        capture=output/(client+'-capture');capture.mkdir()
        def factory(plan,cell,workspace,directory,deadline,**_):
            if cell['frontend']!=client:raise ValueError('unexpected qualification client')
            inputs=runtime_inputs(plan)
            recorder=create(inputs,client,FakeWorkspace(),capture,0,capture_only=True)
            recorder.candidate_args('SYNTHETIC_RENDER_ONLY')
            bundle=json.loads((capture/'effective-frame-frontend.json').read_text())
            native=create(inputs,client,workspace,directory,deadline,expected_bundle=bundle)
            (directory/'actual-frame-runtime.json').write_text(json.dumps(dict(
                hrns=inputs['hrns'],hrns_sha256=hashlib.sha256(Path(inputs['hrns']).read_bytes()).hexdigest(),
                client=client,launch_bundle=bundle,external_model_requests=0),indent=2)+'\n')
            return native
        start=time.monotonic()
        if client=='claude':
            result=claude_run(output/client,'frame-repair',ARTIFACT,frontend_factory=factory,usage_mode=usage_mode)
            passed=result['status']=='qualified_synthetic_native_pipeline'
        else:
            result=execute(output/client,client,True,False,False,'frame-repair',ARTIFACT,frontend_factory_override=factory,usage_mode=usage_mode)
            passed=result['status']=='qualified_synthetic_pipeline'
        from .qualify_accounting import audit_cell
        accounting=audit_cell(client,output/client)
        passed=passed and accounting['matched']
        rows.append(dict(client=client,passed=passed,status=result['status'],accounting=accounting,elapsed_secs=time.monotonic()-start))
        (output/'result.json').write_text(json.dumps(dict(qualified=all(r['passed'] for r in rows) and len(rows)==len(clients),
            rows=rows,external_model_requests=0,synthetic_usage_mode=usage_mode,scope='frozen frontend launch; synthetic parent retains its separate policy'),indent=2)+'\n')
        print(client,result['status'],flush=True)
        if not passed:break
    return rows


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--client',choices=CLIENTS,action='append')
    parser.add_argument('--usage-mode',choices=['uncached','cached'],default='uncached')
    args=parser.parse_args();selected=args.client or CLIENTS
    rows=run(args.output.resolve(),selected,usage_mode=args.usage_mode)
    raise SystemExit(not(len(rows)==len(selected) and all(r['passed'] for r in rows)))
