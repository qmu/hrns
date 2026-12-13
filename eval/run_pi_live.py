"""One registered real-model task on the physical Pi worker; controller and credentials stay on the Mac."""
import argparse
import io
import json
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile
import time

from container_worker import extract_project
from hard_tasks import TASKS, materialize, fingerprint
from hard_grader import grade_submission
from model_evidence import model_completion_evidence
from route_evidence import attempted_route_evidence
from receipt_io import read_receipt
from run_child_development import NativeBridge, digest, worker_limits
from worker_transport import pump
import threading

ROOT = Path(__file__).resolve().parents[1]
REMOTE = re.compile(r'/home/[a-z0-9_-]+/hrns-pi-live\.[A-Za-z0-9]{6}')


def ssh(host, script, **kwargs):
    return subprocess.run(['ssh', '-o', 'BatchMode=yes', host, script], check=True, timeout=60, **kwargs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('new output required; no retry')
    plan = json.loads(args.plan.read_text())
    if (plan.get('kind') != 'physical_pi_live_task_v1' or plan['model'] not in ('gpt-6-luna', 'gpt-6.2-sol') or plan['attempts'] != 1
            or plan['max_requests'] != 12 or plan['token_threshold'] != 48000 or plan['wall_seconds'] != 180
            or digest(plan['worker']) != plan['worker_sha256']
            or digest(plan['native_controller']) != plan['native_controller_sha256']):
        parser.error('registered envelope differs')
    for name, sha in plan['source_sha256'].items():
        if digest(ROOT/name) != sha:
            parser.error('registered source changed: '+name)
    task = next(t for t in TASKS if t['id'] == plan['task'])
    if fingerprint(task) != plan['task_sha256']:
        parser.error('registered task changed')
    host = plan['host']
    directory = Path(tempfile.mkdtemp(prefix='hrns-pi-live-', dir='/tmp')).resolve()
    report = dict(kind=plan['kind'], plan_sha256=digest(args.plan), task=task['id'], passed=False,
                  credentials_transferred=False, worker_exec_enabled=False, formal_comparison_eligible=False,
                  controller_cleanup_confirmed=False, remote_cleanup_confirmed=False)
    bridge = remote = None
    started = time.monotonic()
    deadline = started+plan['wall_seconds']
    try:
        materialize(task, directory/'source')
        stream = io.BytesIO()
        with tarfile.open(fileobj=stream, mode='w') as archive:
            archive.add(directory/'source', arcname='.')
        remote = ssh(host, 'mktemp -d "$HOME/hrns-pi-live.XXXXXX"', capture_output=True).stdout.decode().strip()
        if not REMOTE.fullmatch(remote):
            raise RuntimeError('unexpected remote directory')
        work = directory/'remote-input'
        work.mkdir()
        (work/'task.json').write_text(json.dumps(dict(version=1, id=task['id'], invocation_id='one',
            objective=plan['objective'], memory=[], capabilities=dict(write=True, exec=False),
            limits=dict(max_requests=12, max_total_tokens=48000))))
        (work/'config.json').write_text(json.dumps(dict(broker_stdio=True, executor_stdio=False, model=plan['model'],
            max_retries=0, http_timeout_secs=30, max_requests=12, max_total_tokens=48000,
            model_options=dict(reasoning_effort='low', verbosity='low'), **worker_limits(plan))))
        subprocess.run(['scp', '-q', plan['worker'], f'{host}:{remote}/hrns'], check=True, timeout=120)
        subprocess.run(['scp', '-q', str(ROOT/'eval/fixtures/pi_live_worker.py'), str(work/'task.json'),
                        str(work/'config.json'), f'{host}:{remote}/'], check=True, timeout=60)
        ssh(host, f'chmod 500 {remote}/hrns && mkdir {remote}/workspace && tar -xf - -C {remote}/workspace',
            input=stream.getvalue())
        report['remote_worker_sha256'] = ssh(host, f'sha256sum {remote}/hrns', capture_output=True).stdout.decode().split()[0]
        if report['remote_worker_sha256'] != plan['worker_sha256']:
            raise RuntimeError('remote worker differs')
        bridge = NativeBridge(Path(plan['native_controller']), directory, plan['model'], 12, 48000, deadline,
                              auth_dir=plan.get('auth_dir'))
        process = subprocess.Popen(['ssh', '-T', '-o', 'BatchMode=yes', host, f'python3 -B {remote}/pi_live_worker.py {remote}'],
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        stop = threading.Event()
        controller = dict(peak_rss_bytes=0, samples=0)
        def sample():  # Mac-side native controller, sampled at 20 ms
            while not stop.is_set():
                out = subprocess.run(['/bin/ps', '-o', 'rss=', '-p', str(bridge.process.pid)], capture_output=True, text=True)
                if out.returncode == 0 and out.stdout.strip():
                    controller['peak_rss_bytes'] = max(controller['peak_rss_bytes'], int(out.stdout.split()[0])*1024)
                    controller['samples'] += 1
                stop.wait(.02)
        sampler = threading.Thread(target=sample, daemon=True)
        sampler.start()
        try:
            report['transport'] = pump(process, bridge.complete, deadline, expected_task=(task['id'], 'one'))
        finally:
            stop.set()
            sampler.join(timeout=2)
            report['mac_controller'] = controller
            if process.poll() is None:
                process.kill()
            process.wait(timeout=10)
        report['action_trace'] = bridge.action_trace
        bridge.close()
        bridge = None
        report['controller_cleanup_confirmed'] = True
        budget = read_receipt(directory/'inference/budget.json')
        report['budget'] = budget
        report['model_evidence'] = model_completion_evidence(directory/'inference', budget, plan['model'])
        report['route_evidence'] = attempted_route_evidence(directory/'inference', budget, plan['model'], 'low', 'low', 'hrns-strict-v1')
        report['pi'] = json.loads(ssh(host, f'cat {remote}/peaks.json', capture_output=True).stdout)
        archive = directory/'submission.tar'
        archive.write_bytes(ssh(host, f'tar -C {remote}/workspace --exclude=./.hrns -cf - .', capture_output=True).stdout)
        extract_project(archive, directory/'submission')
        report['grading'] = grade_submission(task, directory/'submission', dict(javascript=plan['helper_image']), docker=plan['docker'])
        result = report['transport'].get('task_result') or {}
        report['passed'] = (report['grading']['decision'] == 'pass' and result.get('status') == 'completed'
            and report['transport'].get('exit_code') == 0 and report['model_evidence']['all_requests_match'] is True
            and report['route_evidence']['all_requests_match'] is True and budget['estimated'] is False)
    except Exception as error:
        report['error_type'] = type(error).__name__
    finally:
        if bridge is not None:
            try:
                bridge.close()
                report['controller_cleanup_confirmed'] = True
            except Exception:
                pass
        if remote and REMOTE.fullmatch(remote):
            try:
                ssh(host, f'rm -rf -- {remote} && test ! -e {remote}')
                report['remote_cleanup_confirmed'] = True
            except Exception:
                pass
        report['wall_seconds'] = time.monotonic()-started
        report['passed'] = report['passed'] and report['controller_cleanup_confirmed'] and report['remote_cleanup_confirmed']
        args.output.write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(dict(passed=report['passed'], error_type=report.get('error_type'),
                          requests=report.get('budget', {}).get('requests'), pi=report.get('pi', {}).get('peaks_bytes'))))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
