"""Fan a registered same-model comparison out to idle tailnet workers in parallel.
The parent reads the scoped key and sends it over ssh stdin only; each job runs in
the pinned bench image (eval/Dockerfile.bench-remote). Runs once, no retries."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import threading
import time

import run_pi_bench as bench

ROOT = Path(__file__).resolve().parents[1]
LOCK = threading.Lock()


def ssh(host, command, data=None, timeout=None):
    return subprocess.run(['ssh', '-o', 'BatchMode=yes', host, command], input=data, capture_output=True,
                          timeout=timeout)


def job(plan, host, spec, key, slots):
    with slots[host], slots['*']:  # '*': gateway-wide cap, so no arm meets avoidable 429s
        name = f"{spec['id']}-{spec['arm']}-{spec['rep']}-{host.split('-')[0]}"
        d = f"hrns-bench/runs/{Path(plan['evidence']).stem}/{name}"
        podman = plan['hosts'][host]
        tar = subprocess.run(['git', 'archive', '--format=tar', spec['commit']], cwd=ROOT, capture_output=True,
                             check=True).stdout
        ssh(host, f'mkdir -p {d}/base {d}/out && tar -xf - -C {d}/base && cp -a {d}/base {d}/workspace', tar)
        ssh(host, f'cat > {d}/task.json', json.dumps(spec).encode())
        ssh(host, f'mkdir -p {d}/oc-data')
        mounts = ' '.join(f'-v $HOME/{d}/{a}:{b}' for a, b in
                          (('workspace', '/workspace'), ('base', '/base'), ('out', '/out'),
                           ('oc-data', '/root/.local/share/opencode')))
        command = (f'read -r CLOUDFLARE_API_KEY; export CLOUDFLARE_API_KEY; {podman} run --rm --name hb-{name} {plan.get("podman_opts", "")} '
                   f'-e CLOUDFLARE_API_KEY -e CLOUDFLARE_ACCOUNT_ID={bench.ACCOUNT} -e CLOUDFLARE_GATEWAY_ID={bench.GATEWAY} '
                   f'{mounts} -v $HOME/{d}/task.json:/task.json:ro -v $HOME/hrns-bench/eval:/eval:ro '
                   f'-v $HOME/hrns-bench/{plan.get("bin_dir", "bin")}:/opt/hrns:ro -w /workspace {plan["image"]} '
                   f'python3 /eval/bench_job.py {spec["arm"]} /task.json {plan["wall_seconds"]}')
        try:
            done = ssh(host, command, (key + '\n').encode(), timeout=plan['wall_seconds'] + 2400)
            lines = done.stdout.decode(errors='replace').strip().splitlines()
            row = json.loads(lines[-1]) if lines else dict(exit='no_output')
            if not lines:
                row['stderr_tail'] = done.stderr.decode(errors='replace')[-800:]
        except Exception as error:  # noqa: BLE001
            row = dict(task=spec['id'], arm=spec['arm'], rep=spec['rep'], exit=f'driver: {type(error).__name__}')
        row.update(host=host, remote_dir=d)
        return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', required=True, type=Path)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    relative = args.plan.resolve().relative_to(ROOT)
    if subprocess.check_output(['git', 'show', '@{upstream}:' + str(relative)], cwd=ROOT) != args.plan.read_bytes():
        parser.error('plan must match pushed upstream bytes')
    evidence = ROOT / plan['evidence']
    with evidence.open('x') as stream:
        json.dump({'status': 'running'}, stream)
    key = bench.key()
    for host in plan['hosts']:
        for f in ('bench_job.py', 'run_pi_bench.py'):
            ssh(host, f'mkdir -p hrns-bench/eval && cat > hrns-bench/eval/{f}', (ROOT / 'eval' / f).read_bytes())
        ssh(host, 'mkdir -p hrns-bench/eval/p4_acceptance && tar -xf - -C hrns-bench/eval/p4_acceptance',
            subprocess.run(['tar', '-cf', '-', '-C', str(ROOT / 'eval/p4_acceptance'), '.'], capture_output=True).stdout)
    slots = {h: threading.Semaphore(plan['per_host']) for h in plan['hosts']}
    slots['*'] = threading.Semaphore(plan.get('max_concurrent', 1000))
    report = dict(kind='bench_fanout_result_v1', plan_sha256=bench.digest(args.plan), runs=[])
    start = time.time()
    specs = []
    for rep in range(1, plan['replicates'] + 1):
        for task in plan['tasks']:
            for arm in plan['arms']:
                if 'only' in plan and f"{task['id']}-{arm}-{rep}" not in plan['only']:
                    continue
                specs.append(dict(task, arm=arm, rep=rep, model=plan['model'], hrns_envelope=plan['hrns_envelope'],
                                  pi_settings=plan.get('pi_settings')))
    hosts = list(plan['hosts'])
    # Registered preflight: one trivial job per host and arm; a failing pair is
    # recorded and its jobs are not exercised, never repaired mid-run.
    pre = [dict(id='preflight', commit=plan['tasks'][0]['commit'], grader='none', preflight=True, arm=a, rep=0,
                prompt='Create a file hello.txt containing exactly: hi. Then reply DONE.', model=plan['model'],
                hrns_envelope=plan['hrns_envelope']) for a in plan['arms']]
    with ThreadPoolExecutor(max_workers=len(pre) * len(hosts)) as pool:
        checks = list(pool.map(lambda hs: job(plan, hs[0], hs[1], key, slots), [(h, s) for h in hosts for s in pre]))
    report['preflight'] = checks
    bad = {(c['host'], c.get('arm')) for c in checks if (c.get('grade') or {}).get('grade_pass') is not True}
    evidence.write_text(json.dumps(report, indent=2) + '\n')
    with ThreadPoolExecutor(max_workers=len(specs)) as pool:
        futures = []
        for i, s in enumerate(specs):
            host = hosts[i % len(hosts)]
            if (host, s['arm']) in bad:
                report['runs'].append(dict(task=s['id'], arm=s['arm'], rep=s['rep'], host=host,
                                           exit='not_exercised_preflight_failed'))
                continue
            futures.append(pool.submit(job, plan, host, s, key, slots))
        for future in futures:
            row = future.result()
            with LOCK:
                report['runs'].append(row)
                evidence.write_text(json.dumps(report, indent=2) + '\n')
    end = time.time()
    time.sleep(30)
    report['wall_seconds'] = round(end - start, 1)
    report['gateway_total'] = bench.gateway_usage(key, bench.iso(start - 5), bench.iso(end + 5))
    report['status'] = 'completed'
    evidence.write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    main()
