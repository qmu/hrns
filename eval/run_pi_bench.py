"""hrns Full vs the Pi coding-agent harness (and, from run 4, opencode) on the same
tasks, model and gateway. opencode runs in the pinned `hrns-eval/opencode-bench`
image exactly like Pi (copied workspace only; key in the process env only).

Both arms call DeepSeek V4.1 Flash through the Cloudflare AI Gateway `hrns-bench`.
The scoped Cloudflare key is read by this parent from the repository-ignored `.env`
(`KEY=`), passed only to the harness process environment, and never written to
evidence, plans or workspaces. hrns runs on the host with its native macOS command
sandbox and its own request/token budget. Pi runs inside the pinned
`hrns-eval/pi-bench` Docker image (Pi 1.3.0, Rust toolchain) with only the copied
workspace mounted; Pi has no request/token budget, so both arms share a wall bound
and token use is recorded, not capped, for Pi. Every run happens once; results are
graded once on a private copy with a fresh target directory.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'eval' / 'p4_acceptance'))
import grade_c1_generation_loss as c1  # noqa: E402
import grade_c2_exec_cwd as c2  # noqa: E402
import grade_c3_patch_insertion as c3  # noqa: E402
import grade_c6_failing_check as c6  # noqa: E402

ACCOUNT = '71b971190c5a744789cd49f08ab9ff73'
GATEWAY = 'hrns-bench'
BASE = f'https://gateway.ai.cloudflare.com/v1/{ACCOUNT}/{GATEWAY}/workers-ai/v1'
CACHE = Path.home() / 'Library/Caches/agent-worktrees/hrns'


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def key():
    for line in (ROOT / '.env').read_text().splitlines():
        if line.startswith('KEY='):
            return line[4:].strip().strip('"\'')
    raise RuntimeError('KEY missing from .env')


def gateway_usage(token, start, end):
    """Sum gateway log tokens and cost for this run's window (best effort)."""
    url = (f'https://api.cloudflare.com/client/v4/accounts/{ACCOUNT}/ai-gateway/gateways/{GATEWAY}/logs'
           f'?start_date={start}&end_date={end}&per_page=50')
    rows, page = [], 1
    while page <= 400:
        request = urllib.request.Request(url + f'&page={page}', headers={'Authorization': 'Bearer ' + token})
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                body = json.load(response)
        except Exception as error:  # noqa: BLE001 - recorded, never fatal
            return dict(observed=False, error=type(error).__name__)
        batch = body.get('result') or []
        rows += batch
        if len(batch) < 50:
            break
        page += 1
    return dict(observed=True, requests=len(rows),
                tokens_in=sum(int(r.get('tokens_in') or 0) for r in rows),
                tokens_out=sum(int(r.get('tokens_out') or 0) for r in rows),
                cost_usd=round(sum(float(r.get('cost') or 0) for r in rows), 6))


def iso(t):
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(t))


def materialize(commit, dest):
    dest.mkdir(parents=True)
    archive = subprocess.Popen(['git', 'archive', '--format=tar', commit], cwd=ROOT, stdout=subprocess.PIPE)
    subprocess.run(['tar', '-xf', '-', '-C', str(dest)], stdin=archive.stdout, check=True, timeout=120)
    archive.stdout.close()
    if archive.wait(timeout=30):
        raise RuntimeError('git archive failed')


def run_hrns(plan, task, workspace, token, out):
    config = out / 'hrns-config.json'
    config.write_text(json.dumps(dict(base_url=BASE, model=plan['model'], **plan['hrns_envelope'])))
    env = dict(PATH=f"{Path.home()}/.cargo/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin",
               HOME=str(Path.home()), HRNS_API_KEY=token, LANG='en_US.UTF-8')
    command = [plan['hrns_binary'], '--root', str(workspace), '--preset', 'full', '--config', str(config),
               '--allow-exec', '-p', task['prompt']]
    with (out / 'stdout.txt').open('wb') as stdout, (out / 'stderr.txt').open('wb') as stderr:
        return subprocess.run(command, stdout=stdout, stderr=stderr, env=env,
                              timeout=plan['wall_seconds']).returncode


def run_pi(plan, task, workspace, token, out):
    env = dict(os.environ, CLOUDFLARE_API_KEY=token)
    command = ['docker', 'run', '--rm', '--name', f'pi-bench-{out.name}', '-e', 'CLOUDFLARE_API_KEY',
               '-e', f'CLOUDFLARE_ACCOUNT_ID={ACCOUNT}', '-e', f'CLOUDFLARE_GATEWAY_ID={GATEWAY}',
               '-v', f'{workspace}:/workspace', '-w', '/workspace', plan['pi_image'],
               'pi', '--offline', '--no-session', '--model', f"cloudflare-ai-gateway/workers-ai/{plan['model']}",
               '-p', task['prompt']]
    with (out / 'stdout.txt').open('wb') as stdout, (out / 'stderr.txt').open('wb') as stderr:
        try:
            return subprocess.run(command, stdout=stdout, stderr=stderr, env=env,
                                  timeout=plan['wall_seconds']).returncode
        except subprocess.TimeoutExpired:
            subprocess.run(['docker', 'rm', '-f', f'pi-bench-{out.name}'], capture_output=True, timeout=60)
            return 'timeout'


def run_opencode(plan, task, workspace, token, out):
    env = dict(os.environ, CLOUDFLARE_API_KEY=token)
    command = ['docker', 'run', '--rm', '--name', f'oc-bench-{out.name}', '-e', 'CLOUDFLARE_API_KEY',
               '-v', f'{workspace}:/workspace', '-w', '/workspace', plan['opencode_image'],
               'opencode', 'run', '-m', f"cfgw/{plan['model']}", task['prompt']]
    with (out / 'stdout.txt').open('wb') as stdout, (out / 'stderr.txt').open('wb') as stderr:
        try:
            return subprocess.run(command, stdout=stdout, stderr=stderr, env=env,
                                  timeout=plan['wall_seconds']).returncode
        except subprocess.TimeoutExpired:
            subprocess.run(['docker', 'rm', '-f', f'oc-bench-{out.name}'], capture_output=True, timeout=60)
            return 'timeout'


ARMS = dict(hrns=run_hrns, pi=run_pi, opencode=run_opencode)


def preflight(plan, token, base_dir):
    """Registered connectivity check per container arm: one trivial file write.
    A failing arm is recorded and skipped, never repaired mid-run."""
    status = {}
    for arm in plan.get('preflight', []):
        out = base_dir / f'preflight-{arm}'
        workspace = out / 'workspace'
        workspace.mkdir(parents=True)
        code = ARMS[arm](plan, dict(prompt='Create a file hello.txt containing exactly: hi. Then reply DONE.'),
                         workspace, token, out)
        ok = code == 0 and (workspace / 'hello.txt').exists()
        status[arm] = dict(exit=code, passed=ok, stderr_tail=(out / 'stderr.txt').read_text(errors='replace')[-800:])
    return status


def grade(task, workspace, base, out):
    copy = out / 'grade-copy'
    shutil.copytree(workspace, copy, ignore=shutil.ignore_patterns('target', '.git', '.hrns'))
    os.environ['CARGO_TARGET_DIR'] = str(out / 'grade-target')
    try:
        kind = task['grader']
        if kind == 'c1':
            result = c1.grade(copy, base)
        elif kind == 'c2':
            result = c2.grade(copy)
        elif kind == 'c3':
            result = c3.grade(copy, base)
        else:  # json_bounds pair tasks, harness-neutral (no hrns event history)
            checks = {}
            paths = c6.changed(copy, base)
            checks['related_changes_only'] = bool(paths) and all(
                p == 'src/json_bounds.rs' or p.startswith('docs/') or ('/' not in p and p.endswith('.md')) for p in paths)
            checks['full_suite'], _ = c6.cargo(copy, 'test', '--all-features')
            checks['minimum_suite'], _ = c6.cargo(copy, 'test', '--no-default-features')
            result = dict(kind='pi_bench_json_bounds_grade_v1', checks=checks, grade_pass=all(checks.values()),
                          changed=paths)
    finally:
        shutil.rmtree(out / 'grade-target', ignore_errors=True)
        shutil.rmtree(copy, ignore_errors=True)
    return result


def compact_run(base, workspace, out):
    """Keep the run's full diff against its base; drop the working copy. A failure keeps it."""
    shutil.rmtree(workspace / 'target', ignore_errors=True)  # regenerable
    try:
        diff = subprocess.run(['git', 'diff', '--no-index', '--binary', str(base), str(workspace)],
                              capture_output=True)
        if diff.returncode not in (0, 1):  # --no-index exits 1 when the trees differ
            return False
        (out / 'workspace.patch').write_bytes(diff.stdout)
    except (OSError, subprocess.SubprocessError):
        return False
    shutil.rmtree(workspace)
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', required=True, type=Path)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    if digest(plan['hrns_binary']) != plan['hrns_binary_sha256']:
        parser.error('frozen hrns binary changed')
    relative = args.plan.resolve().relative_to(ROOT)
    if subprocess.check_output(['git', 'show', '@{upstream}:' + str(relative)], cwd=ROOT) != args.plan.read_bytes():
        parser.error('plan must match pushed upstream bytes')
    evidence = ROOT / plan['evidence']
    with evidence.open('x') as stream:
        json.dump({'status': 'running'}, stream)
    token = key()
    base_dir = Path(tempfile.mkdtemp(prefix='pi-bench-', dir=CACHE))
    report = dict(kind='pi_bench_result_v1', plan_sha256=digest(args.plan), retained=str(base_dir), runs=[])
    try:
        report['preflight'] = preflight(plan, token, base_dir)
        evidence.write_text(json.dumps(report, indent=2) + '\n')
        skipped = {arm for arm, row in report['preflight'].items() if not row['passed']}
        for task in plan['tasks']:
            base = base_dir / f"{task['id']}-base"
            materialize(task['commit'], base)
            for arm in plan['order']:
                if arm in skipped:
                    report['runs'].append(dict(task=task['id'], arm=arm, exit='not_exercised_preflight_failed'))
                    continue
                out = base_dir / f"{task['id']}-{arm}"
                workspace = out / 'workspace'
                out.mkdir()
                shutil.copytree(base, workspace)
                start = time.time()
                try:
                    code = ARMS[arm](plan, task, workspace, token, out)
                except subprocess.TimeoutExpired:
                    code = 'timeout'
                end = time.time()
                time.sleep(20)  # let gateway logs land before reading this window
                row = dict(task=task['id'], arm=arm, exit=code, wall_seconds=round(end - start, 1),
                           gateway=gateway_usage(token, iso(start - 5), iso(end + 5)),
                           final_text=(out / 'stdout.txt').read_text(errors='replace')[-1500:])
                row['grade'] = grade(task, workspace, base, out)
                row['workspace_compacted'] = compact_run(base, workspace, out)
                report['runs'].append(row)
                evidence.write_text(json.dumps(report, indent=2) + '\n')
                spent = sum((r.get('gateway') or {}).get('cost_usd', 0) or 0 for r in report['runs'])
                if spent >= plan['stop_cost_usd']:
                    report['stopped'] = f'cost guard reached ({spent} USD)'
                    break
            if report.get('stopped'):
                break
        report['status'] = 'completed'
    except Exception as error:  # noqa: BLE001
        report['status'] = 'failed'
        report['error'] = f'{type(error).__name__}: {error}'[:1000]
    finally:
        evidence.write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    main()
