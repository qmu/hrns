"""One comparison job inside the bench container: run one arm on /workspace, then
grade a private copy with the frozen graders. Prints one JSON row on the last line.
The key arrives only in this process environment; it is never written."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

sys.path.insert(0, '/eval')
import run_pi_bench as bench  # noqa: E402  (graders only)

arm, task_path, wall = sys.argv[1], sys.argv[2], int(sys.argv[3])
task = json.loads(Path(task_path).read_text())
ws, out = Path('/workspace'), Path('/out')
model, key = task['model'], os.environ['CLOUDFLARE_API_KEY']
if arm == 'hrns':
    (out / 'hrns-config.json').write_text(json.dumps(dict(base_url=bench.BASE, model=model, **task['hrns_envelope'])))
    cmd = ['/opt/hrns/hrns', '--root', str(ws), '--preset', 'full', '--config', str(out / 'hrns-config.json'),
           '--allow-exec', '-p', task['prompt']]
    # hrns refuses command execution as root by design, so run it as an
    # unprivileged user (Pi/opencode keep running as root, as before).
    subprocess.run(['chown', '-R', '1000:1000', str(ws), str(out)], check=True)
    os.makedirs('/tmp/hrns-home', exist_ok=True)
    os.chown('/tmp/hrns-home', 1000, 1000)
    env = dict(os.environ, HRNS_API_KEY=key, HOME='/tmp/hrns-home')
    # The task boundary has no network; fetch the locked dependencies first
    # (Pi/opencode run unsandboxed and download them themselves).
    subprocess.run(['cargo', 'fetch', '-q'], cwd=ws, env=env, user=1000, group=1000, extra_groups=[],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=600)
elif arm == 'pi':
    if task.get('pi_settings'):  # e.g. retry parity with hrns, registered in the plan
        Path('/root/.pi/agent').mkdir(parents=True, exist_ok=True)
        Path('/root/.pi/agent/settings.json').write_text(json.dumps(task['pi_settings']))
    cmd = ['pi', '--offline', '--no-session', '--mode', 'json', '--model',
           f'cloudflare-ai-gateway/workers-ai/{model}', '-p', task['prompt']]
    env = dict(os.environ)
else:
    cmd = ['opencode', 'run', '-m', f'cfgw/{model}', task['prompt']]
    # opencode's built-in Cloudflare provider activates on these and then demands
    # its own token, crashing the run; the fixed cfgw provider needs only the key.
    env = {k: v for k, v in os.environ.items() if k not in ('CLOUDFLARE_ACCOUNT_ID', 'CLOUDFLARE_GATEWAY_ID')}
start = time.time()
with (out / 'stdout.txt').open('wb') as so, (out / 'stderr.txt').open('wb') as se:
    try:
        code = subprocess.run(cmd, cwd=ws, stdout=so, stderr=se, env=env, timeout=wall,
                              **(dict(user=1000, group=1000, extra_groups=[]) if arm == 'hrns' else {})).returncode
    except subprocess.TimeoutExpired:
        code = 'timeout'
row = dict(task=task['id'], arm=arm, rep=task['rep'], exit=code, wall_seconds=round(time.time() - start, 1))
if task.get('preflight'):
    row['grade'] = dict(grade_pass=(ws / 'hello.txt').exists())
else:
    base = Path('/base')
    try:
        row['grade'] = bench.grade(task, ws, base, out)
    except Exception as error:  # noqa: BLE001
        row['grade'] = dict(grade_pass=None, inconclusive=f'{type(error).__name__}: {error}'[:500])
print(json.dumps(row))
