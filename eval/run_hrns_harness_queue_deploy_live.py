"""One registered ordinary Full TUI generation, deployment and follow-up attempt."""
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

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def events(root):
    path = root / '.hrns/main.jsonl'
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines()]


def wait_for_finals(terminal, root, queue, job_id, seconds):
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
        if first_done_at is not None and record.exists():
            state = json.loads(record.read_text())
            if not any(row.get('id') == job_id for row in state.get('jobs', [])) and time.monotonic()-first_done_at > 3:
                raise RuntimeError('foreground turn ended without the registered queued job')
        if select.select([terminal.master], [], [], .1)[0]:
            terminal.data += os.read(terminal.master, 65536)
    raise TimeoutError('two durable finals exceeded registered wall limit')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', required=True, type=Path)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    if plan['kind'] != 'hrns_full_tui_harness_queue_deploy_live_v1' or plan['attempts'] != 1:
        parser.error('invalid plan')
    for name, expected in plan['source_sha256'].items():
        if digest(ROOT/name) != expected:
            parser.error('frozen source changed: '+name)
    if digest(plan['binary']) != plan['binary_sha256']:
        parser.error('frozen binary changed')
    relative = args.plan.resolve().relative_to(ROOT)
    if subprocess.check_output(['git', 'show', '@{upstream}:'+str(relative)], cwd=ROOT) != args.plan.read_bytes():
        parser.error('plan does not match pushed upstream bytes')
    output = ROOT/plan['evidence']
    with output.open('x') as stream:
        json.dump({'status':'running', 'plan_sha256':digest(args.plan)}, stream)
    base = Path(tempfile.mkdtemp(prefix='hrns-harness-queue-deploy-live-', dir='/tmp')).resolve()
    base.chmod(0o700)
    root = base/'workspace'; root.mkdir()
    queue = Path.home()/'.hrns'/'queues'/hashlib.sha256(str(root.resolve()).encode()).hexdigest()
    (root/'builder.json').write_text(json.dumps(plan['specification']))
    (root/'pipeline.json').write_text(json.dumps(plan['deployment_pipeline']))
    config = base/'config.json'
    config.write_text(json.dumps({'model':plan['model'], 'max_requests':plan['worker_max_requests'],
        'max_total_tokens':plan['worker_token_threshold'], 'max_retries':0,
        'model_options':{'reasoning_effort':plan['effort'], 'verbosity':'low'}}))
    config.chmod(0o600)
    report = {'kind':plan['kind'], 'status':'failed', 'plan_sha256':digest(args.plan),
        'protected_directory':str(base), 'job_id':plan['job_id']}
    terminal = None; daemon_pid = None; started = time.monotonic()
    try:
        terminal = Terminal(root, None, ('--config', str(config)),
            binary=plan['binary'], home=Path.home(),
            path=f"{Path.home()/'.cargo/bin'}:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin")
        terminal.wait('hrns Full', seconds=15)
        processes = subprocess.check_output(['ps','-axo','pid=,command='],text=True,timeout=3)
        report['idle_parent_absent'] = not any(f'--daemon {queue}' in line and 'hrns' in line
                                               for line in processes.splitlines())
        if not report['idle_parent_absent']:
            raise RuntimeError('native queue parent started before the first agent tool')
        terminal.send('\x1b[200~'+plan['prompt']+'\x1b[201~\r')
        rows = wait_for_finals(terminal, root, queue, plan['job_id'], plan['wall_seconds'])
        terminal.send('/quit\r'); report['terminal_exit'] = terminal.finish()
        report['terminal_restored'] = json.loads(terminal.restored.read_text()) is True
        state = json.loads((queue/'.hrns/queue.record').read_text())
        job = next((row for row in state['jobs'] if row['id'] == plan['job_id']), None)
        report['job'] = job
        daemon_pid = job.get('owner_pid') if job else None
        report['final_replies'] = [row.get('text','')[:1500] for row in rows if row.get('type') == 'done']
        report['tool_names'] = [row.get('name') for row in rows if row.get('type') == 'tool_start']
        report['automatic_followup'] = any(row.get('type') == 'user' and
            'Automatic hrns queue completion' in row.get('text','') for row in rows)
        report['snapshot_matches'] = bool(job and job.get('harness_start') and
            (root/job['harness_start']['path']).read_bytes() == (root/'builder.json').read_bytes() and
            digest(root/job['harness_start']['path']) == job['harness_start']['sha256'])
        report['builder_report'] = None
        report['training_passed'] = False
        report['exported_lua'] = False
        report['deployment_report'] = None
        report['deployment_status'] = None
        report['deployed_output_matches'] = False
        report['deployed_source_matches'] = False
        if job and job.get('harness_reports'):
            path = job['harness_reports'][-1]
            builder = json.loads((root/path).read_text())
            report['builder_report'] = path
            report['training_passed'] = builder.get('status') == 'finished' and builder.get('accepted') is True
            exported = root/builder.get('export_path','')
            report['exported_lua'] = exported.is_file() and b'hrns.tool' in exported.read_bytes()
            deployment = builder.get('deployment') or {}
            report['deployment_status'] = deployment.get('status')
            path = deployment.get('pipeline_report')
            if path and job.get('harness_deployment_report') == path:
                report['deployment_report'] = path
                deployed = json.loads((root/path).read_text())
                report['deployed_output_matches'] = bool(deployed.get('status') == 'completed' and
                    (root/deployed['run']/plan['deployment_step']/'output-1').read_text() ==
                    plan['expected_output'])
                plugins = deployed.get('steps',[{}])[0].get('deployment',{}).get('plugins',[])
                report['deployed_source_matches'] = bool(plugins and exported.is_file() and
                    plugins[0].get('sha256') == digest(exported))
        usage = job.get('usage') if job else None
        report['queue_usage'] = usage
        report['wall_seconds'] = round(time.monotonic()-started, 3)
        report['checks'] = {
            'idle_parent_absent':report['idle_parent_absent'],
            'two_durable_finals':len(report['final_replies']) >= 2,
            'terminal_restored':report['terminal_exit'] == 0 and report['terminal_restored'],
            'agent_queued':'queue_harness' in report['tool_names'],
            'automatic_followup':report['automatic_followup'],
            'typed_snapshot':report['snapshot_matches'],
            'builder_accepted':bool(job and job['status'] == 'returned' and job.get('harness_outcome') == 'finished'
                and job.get('harness_accepted') is True and report['training_passed']),
            'exported_lua':report['exported_lua'],
            'deployment_completed':bool(job and job.get('harness_deployment_outcome') == 'completed'
                and report['deployment_status'] == 'completed' and report['deployment_report']),
            'deployed_output_exact':report['deployed_output_matches'],
            'deployed_accepted_source':report['deployed_source_matches'],
            'truthful_followup':bool(report['builder_report'] and report['final_replies']
                and report['builder_report'] in report['final_replies'][-1]
                and report['deployment_report'] in report['final_replies'][-1]
                and ('completed' in report['final_replies'][-1].lower() or '完了' in report['final_replies'][-1])),
            'bounded_queue_usage':bool(usage and usage.get('usage_complete') is True and
                usage.get('estimated') is False and 0 < usage.get('requests',0) <= plan['queue_max_requests']
                and 0 < usage.get('tokens',0) <= plan['queue_max_tokens']),
            'wall_budget':report['wall_seconds'] <= plan['wall_seconds'],
        }
        report['result'] = 'passed' if all(report['checks'].values()) else 'failed'
        report['status'] = 'completed'
    except Exception as error:
        report['error'] = f'{type(error).__name__}: {error}'[:2000]
    finally:
        if terminal is not None:
            terminal.close()
            if terminal.restored.exists():
                report['terminal_restored'] = json.loads(terminal.restored.read_text()) is True
        if daemon_pid is None:
            try:
                state = json.loads((queue/'.hrns/queue.record').read_text())
                daemon_pid = next((row.get('owner_pid') for row in state['jobs'] if row['id'] == plan['job_id']), None)
            except (OSError, ValueError, KeyError, StopIteration):
                pass
        if daemon_pid is not None:
            try:
                command = subprocess.check_output(['ps','-p',str(daemon_pid),'-o','command='],text=True,timeout=3).strip()
                if '--daemon' in command and str(queue) in command and str(root) in command:
                    os.kill(daemon_pid,signal.SIGTERM)
            except (OSError, subprocess.SubprocessError):
                pass
        if report['status'] == 'failed':
            rows = events(root)
            report['durable_finals'] = sum(row.get('type') == 'done' for row in rows)
            report['tool_names'] = [row.get('name') for row in rows if row.get('type') == 'tool_start']
        (base/'terminal.bytes').write_bytes(terminal.data if terminal else b'')
        report['elapsed_seconds'] = round(time.monotonic()-started, 3)
        output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__ == '__main__':
    main()
