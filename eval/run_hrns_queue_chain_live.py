"""One registered Full TUI -> queued two-stage artifact handoff -> follow-up attempt."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import select
import signal
import subprocess
import tempfile
import time

from test_native_terminal import Terminal
from receipt_io import read_receipt

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def events(root):
    path = root / '.hrns/main.jsonl'
    if not path.exists(): return []
    rows = []
    for line in path.read_text().splitlines():
        try: rows.append(json.loads(line))
        except json.JSONDecodeError: pass
    return rows


def check_artifacts(root, pipeline, plan):
    first=root/pipeline['run']/plan['first_step_id']/'output-1'
    second=root/pipeline['run']/plan['second_step_id']/'output-1'
    artifacts=first.is_file() and second.is_file() and (
        first.read_bytes()==plan['expected_first_artifact'].encode() and
        second.read_bytes()==plan['expected_second_artifact'].encode())
    stages={step['id']:step for step in pipeline.get('steps',[])}
    first_receipt=stages.get(plan['first_step_id'],{}).get('manifest',{}).get(plan['first_output'])
    second_inputs=stages.get(plan['second_step_id'],{}).get('inputs',[])
    handoff=bool(first_receipt and first.is_file() and
        first_receipt.get('sha256')==digest(first) and
        any(item.get('sha256')==first_receipt['sha256'] for item in second_inputs))
    return artifacts, handoff


def wait_for_two_finals(terminal, root, queue, job_id, seconds):
    deadline = time.monotonic() + seconds
    record = queue / '.hrns/queue.record'
    first_done_at = None
    while time.monotonic() < deadline:
        rows = events(root)
        if sum(row.get('type') == 'done' for row in rows) >= 2:
            return rows
        if first_done_at is None and any(row.get('type') == 'done' for row in rows):
            first_done_at = time.monotonic()
        if terminal.process.poll() is not None:
            raise RuntimeError('TUI exited before two durable finals')
        job = None
        if record.exists():
            state = json.loads(record.read_text())
            job = next((row for row in state.get('jobs',[]) if row.get('id') == job_id), None)
            if job and job.get('status') in ('failed','unknown','cancelled'):
                # A failed job still triggers the follow-up; retain the same deadline.
                pass
        if first_done_at is not None and job is None and time.monotonic()-first_done_at>3:
            raise RuntimeError('foreground turn ended without the registered queued job')
        if select.select([terminal.master], [], [], .1)[0]:
            terminal.data += os.read(terminal.master,65536)
    raise TimeoutError('no two durable final events before registered wall limit')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan',required=True,type=Path)
    args=parser.parse_args()
    plan=json.loads(args.plan.read_text())
    if plan['kind']!='hrns_full_tui_native_queue_chain_live_v1' or plan['attempts']!=1:
        parser.error('invalid plan')
    for name,expected in plan['source_sha256'].items():
        if digest(ROOT/name)!=expected: parser.error('frozen source changed: '+name)
    if digest(plan['binary'])!=plan['binary_sha256']: parser.error('frozen binary changed')
    relative=args.plan.resolve().relative_to(ROOT)
    if subprocess.check_output(['git','show','@{upstream}:'+str(relative)],cwd=ROOT)!=args.plan.read_bytes():
        parser.error('plan does not match pushed upstream bytes')
    output=ROOT/plan['evidence']
    with output.open('x') as stream:
        json.dump({'status':'running','plan_sha256':digest(args.plan)},stream)
    base=Path(tempfile.mkdtemp(prefix='hrns-queue-chain-live-',dir='/tmp')).resolve();base.chmod(0o700)
    root=base/'workspace';root.mkdir()
    queue=base/'queue'
    (root/'pipeline.json').write_text(json.dumps(plan['specification']))
    config=base/'config.json'
    config.write_text(json.dumps({'model':plan['model'],'max_requests':plan['worker_max_requests'],
        'max_total_tokens':plan['worker_token_threshold'],'max_retries':0,
        'model_options':{'reasoning_effort':plan['effort'],'verbosity':'low'}}));config.chmod(0o600)
    report={'kind':plan['kind'],'status':'failed','plan_sha256':digest(args.plan),
        'protected_directory':str(base),'job_id':plan['job_id']}
    terminal=None;started=time.monotonic();daemon_pid=None
    try:
        terminal=Terminal(root,None,('--config',str(config),'--queue',str(queue)),
            binary=plan['binary'],home=Path.home(),
            path=f"{Path.home()/'.cargo/bin'}:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin")
        terminal.wait('hrns Full',seconds=15)
        terminal.send('\x1b[200~'+plan['prompt']+'\x1b[201~\r')
        rows=wait_for_two_finals(terminal,root,queue,plan['job_id'],plan['wall_seconds'])
        terminal.send('/quit\r');report['terminal_exit']=terminal.finish()
        report['terminal_restored']=json.loads(terminal.restored.read_text()) is True
        record=json.loads((queue/'.hrns/queue.record').read_text())
        job=next((row for row in record['jobs'] if row['id']==plan['job_id']),None)
        report['job']=job
        daemon_pid=job.get('owner_pid') if job else None
        report['final_replies']=[row.get('text','')[:1500] for row in rows if row.get('type')=='done']
        report['tool_names']=[row.get('name') for row in rows if row.get('type')=='tool_start']
        report['automatic_followup']=any(row.get('type')=='user' and
            'Automatic hrns queue completion' in row.get('text','') for row in rows)
        report['snapshot_matches']=bool(job and json.loads((root/job['pipeline_start']['path']).read_text())==plan['specification'])
        report['artifact_matches']=False
        report['handoff_matches']=False
        if job and job.get('pipeline_reports'):
            pipeline=json.loads((root/job['pipeline_reports'][-1]).read_text())
            report['pipeline_report']=job['pipeline_reports'][-1]
            report['artifact_matches'],report['handoff_matches']=check_artifacts(root,pipeline,plan)
        receipts=sorted(base.glob('hrns-*/broker/budget.json'))
        report['receipts']=[{key:read_receipt(path).get(key) for key in ('requests','tokens','estimated')}
            for path in receipts]
        report['total_requests']=sum(x['requests'] or 0 for x in report['receipts'])
        report['total_tokens']=sum(x['tokens'] or 0 for x in report['receipts'])
        report['wall_seconds']=round(time.monotonic()-started,3)
        report['checks']={'two_durable_finals':len(report['final_replies'])>=2,
            'terminal_restored':report['terminal_exit']==0 and report['terminal_restored'],
            'agent_queued': 'queue_pipeline' in report['tool_names'],
            'automatic_followup':report['automatic_followup'],
            'typed_snapshot':report['snapshot_matches'],
            'job_completed':bool(job and job['status']=='returned' and job['pipeline_outcome']=='completed'),
            'artifact_matches':report['artifact_matches'],
            'handoff_matches':report['handoff_matches'],
            'bounded_usage':bool(report['receipts']) and all(x['estimated'] is False for x in report['receipts'])
                and 0<report['total_requests']<=plan['max_requests']
                and 0<report['total_tokens']<=plan['max_tokens'],
            'wall_budget':report['wall_seconds']<=plan['wall_seconds']}
        report['result']='passed' if all(report['checks'].values()) else 'failed'
        report['status']='completed'
    except Exception as error:
        report['error']=f'{type(error).__name__}: {error}'[:2000]
    finally:
        if terminal is not None:
            terminal.close()
            if terminal.restored.exists():
                report['terminal_restored']=json.loads(terminal.restored.read_text()) is True
        if daemon_pid is None:
            try:
                state=json.loads((queue/'.hrns/queue.record').read_text())
                daemon_pid=next((r.get('owner_pid') for r in state['jobs'] if r['id']==plan['job_id']),None)
                if daemon_pid is None: daemon_pid=state.get('recovery',{}).get('owner_pid')
            except (OSError,ValueError,KeyError,StopIteration): pass
        if daemon_pid is not None:
            try:
                command=subprocess.check_output(['ps','-p',str(daemon_pid),'-o','command='],text=True,timeout=3).strip()
                if '--daemon' in command and str(queue) in command and str(root) in command:
                    os.kill(daemon_pid,signal.SIGTERM)
            except (OSError,subprocess.SubprocessError): pass
        if report['status']=='failed':
            rows=events(root)
            report['durable_finals']=sum(row.get('type')=='done' for row in rows)
            report['tool_names']=[row.get('name') for row in rows if row.get('type')=='tool_start']
            report['automatic_followup']=any(row.get('type')=='user' and
                'Automatic hrns queue completion' in row.get('text','') for row in rows)
            receipts=sorted(base.glob('hrns-*/broker/budget.json'))
            report['receipts']=[{key:read_receipt(path).get(key) for key in ('requests','tokens','estimated')}
                for path in receipts]
        (base/'terminal.bytes').write_bytes(terminal.data if terminal else b'')
        report['elapsed_seconds']=round(time.monotonic()-started,3)
        output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__': main()
