"""Current cached OpenCode Linux transport control, no upstream model."""
import argparse
import hashlib
import json
from pathlib import Path
import threading
import time
from container_worker import Docker, Workspace
from frontend_memory import NativeFrontend
from probe_missing_harnesses import Fixture, MARKER

ROOT=Path(__file__).resolve().parents[1]


def native_completion(raw):
    rows=[json.loads(line) for line in raw.splitlines() if line.strip()]
    finishes=[e.get('part',{}) for e in rows if e.get('type')=='step_finish']
    return bool(finishes) and finishes[-1].get('reason')=='stop' and not any(e.get('type')=='error' for e in rows)


def run(output, artifact):
    output.mkdir(mode=0o700);(output/'driver.py').write_bytes(Path(__file__).read_bytes())
    artifact=json.loads(artifact.read_text());binary=Path(artifact['path'])
    assert artifact['version']=='2.2.6' and hashlib.sha256(binary.read_bytes()).hexdigest()==artifact['sha256']
    plan=json.loads((ROOT/'eval/evidence/frontend-memory-compare-plan-5.json').read_text());plan['opencode']=str(binary)
    report=dict(status='inconclusive',external_model_requests=0,version=artifact['version'],binary_sha256=artifact['sha256'])
    workspace=native=fixture=None;thread=None
    try:
        private=output/'private';private.mkdir(mode=0o700)
        source=output/'source';source.mkdir();(source/'README.md').write_text('Local transport control only.\n')
        docker=Docker(plan['docker']);workspace=Workspace(docker,plan['helper_image'],private);workspace.seed(source)
        fixture=Fixture('codex',model=plan['model']);thread=threading.Thread(target=fixture.serve_forever,daemon=True);thread.start()
        native=NativeFrontend(plan,dict(frontend='opencode',max_requests=4,candidate_memory_mib=1024,candidate_pids=128),workspace,output,time.monotonic()+45,prompt='Reply with exactly '+MARKER+'.')
        native.start_route(fixture.server_port);candidate=native.run('synthetic-local-only');report['candidate']=candidate
        report.update(requests=len(fixture.requests),binary_unchanged=hashlib.sha256(binary.read_bytes()).hexdigest()==artifact['sha256'])
        report['status']='qualified' if (report['requests']==1 and report['binary_unchanged'] and candidate['candidate_exit_code']==0
            and not any(candidate[k] for k in ['candidate_timed_out','candidate_output_truncated','candidate_oom_killed'])
            and native_completion((output/'candidate.stdout').read_bytes()) and candidate['events']['final_text']==MARKER) else 'failed'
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
        report['scope']='OpenCode2.2.6 Linux configured transport only, explicit openai-compatible provider. No native tools, task quality, default routing or performance ranking.'
        (output/'result.json').write_text(json.dumps(report,indent=2)+'\n')
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--artifact',type=Path,required=True);args=parser.parse_args()
    report=run(args.output.resolve(),args.artifact);print(json.dumps(report,indent=2));raise SystemExit(0 if report['status']=='qualified' else 1)
