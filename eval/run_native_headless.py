"""One preregistered end-to-end check of automatic headless inference routing."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import time

from receipt_io import read_receipt

ROOT=Path(__file__).resolve().parents[1]
def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan',type=Path,required=True)
    args=parser.parse_args();plan=json.loads(args.plan.read_text())
    relative=args.plan.resolve().relative_to(ROOT)
    if subprocess.check_output(['git','show','@{upstream}:'+str(relative)],cwd=ROOT)!=args.plan.read_bytes():
        parser.error('plan must match upstream')
    for name,expected in plan['source_sha256'].items():
        if digest(ROOT/name)!=expected:parser.error('frozen source changed: '+name)
    if digest(plan['binary'])!=plan['binary_sha256']:parser.error('frozen binary changed')
    output=ROOT/plan['evidence']
    with output.open('x') as stream:json.dump(dict(status='running',plan_sha256=digest(args.plan)),stream)
    base=Path(tempfile.mkdtemp(prefix='hh-live-',dir='/tmp')).resolve();base.chmod(0o700)
    root=base/'workspace';root.mkdir(mode=0o700)
    config=base/'limits.json';config.write_text(json.dumps(plan['worker_config']))
    env=dict(os.environ,PATH='',TMPDIR=str(base))
    for name in ['HRNS_BASE_URL','HRNS_MODEL','HRNS_API_KEY','HRNS_API_KEY_FILE']:env.pop(name,None)
    report=dict(status='failed',plan_sha256=digest(args.plan),protected_directory=str(base),
        limitations=plan['limitations']);started=time.monotonic();worker=None
    try:
        with (base/'stdout').open('wb') as stdout,(base/'stderr').open('wb') as stderr:
            worker=subprocess.Popen([plan['binary'],'--root',str(root),'--preset','full','--config',str(config),
                '-p',plan['prompt']],stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr,env=env,start_new_session=True)
            try:report['worker_exit']=worker.wait(timeout=plan['wall_seconds'])
            except subprocess.TimeoutExpired:
                report['timed_out']=True;os.killpg(worker.pid,signal.SIGTERM)
                try:worker.wait(timeout=10)
                except subprocess.TimeoutExpired:os.killpg(worker.pid,signal.SIGKILL);worker.wait(timeout=5)
                report['worker_exit']=worker.returncode
        paths=list(base.glob('hrns-terminal-*/worker.json'))
        checks=dict(worker_success=report['worker_exit']==0,
            exact_file=(root/plan['file']).is_file() and (root/plan['file']).read_bytes()==plan['expected'].encode(),
            exact_stdout=(base/'stdout').read_bytes().strip()==b'HEADLESS_OK',automatic_private_route=len(paths)==1)
        if len(paths)==1:
            effective=json.loads(paths[0].read_text());budget=read_receipt(paths[0].parent/'broker/budget.json')
            report['usage']={key:budget[key] for key in ['requests','tokens','estimated']}
            report['model']=budget['policy']['model']
            checks['inference_exercised']=0<budget['requests']<=plan['worker_config']['max_requests']
            checks['selected_model']=effective['model']==budget['policy']['model']==plan['model']
            checks['registered_budget']=all(budget['policy'][target]==plan['worker_config'][source]
                for source,target in [('max_requests','max_requests'),('max_total_tokens','max_tokens')])
            checks['broker_stopped']=not Path(effective['broker_socket']).exists()
        events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
        checks['no_confirmation_gate']=not any(row.get('type')=='approval_needed' for row in events)
        checks['inputs_unchanged']=json.loads(config.read_text())==plan['worker_config']
        checks['sources_unchanged']=all(digest(ROOT/name)==expected for name,expected in plan['source_sha256'].items())
        report['checks']=checks;report['passed']=all(checks.values()) and not report.get('timed_out')
        report['status']='passed' if report['passed'] else 'failed'
    except Exception as error:
        report['error_type']=type(error).__name__;report['passed']=False
    finally:
        report['wall_seconds']=round(time.monotonic()-started,3)
        output.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report))


if __name__=='__main__':main()
