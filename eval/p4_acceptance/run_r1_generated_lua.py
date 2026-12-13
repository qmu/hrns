"""P4 R1: generated Lua -> measurement -> repair -> deployment, stopped at the
completion-notification boundary.

Flow (one queued parent job, then its completion notification):
1. The workspace holds a model-generated-style Lua plugin `csv_sum.lua` whose
   `summarize` tool fails on a trailing blank CSV line, a one-step pipeline
   `pipeline.json` that runs it in a Minimum child, and a builder specification
   `repair.json` with a declared training case (the measurement).
2. The job is enqueued and one parent daemon (`--daemon-wakes 1`) runs it as a
   Full queue session. The model must run the pipeline (it fails), repair the
   step from its saved report (`repair_pipeline_step`: training child measures
   the revision), plan the repaired suffix and deploy it (`run_pipeline`).
3. Completion notification: a Full session `notify` receives the job result with
   delivery id = job id (HRNS_TUI_FOLLOWUP_IDS, as the TUI does). The runner
   SIGKILLs it as soon as the delivered prompt is saved (before any model reply),
   then redelivers the same notification with the same id.

Independent grade (parent ledger, saved reports and bytes; no model claims):
- one_job_returned: exactly one queue job, status returned;
- failure_measured_then_repaired: a failed report of the original plugin, and an
  accepted training report;
- deployed_artifact_correct: a completed pipeline report whose `summarize`
  output bytes equal the independently computed sum of data.csv, with a plugin
  source different from the original;
- notification_boundary_hit: the kill happened after the delivered prompt was
  saved and before an assistant event;
- delivery_deduplicated: one delivered prompt in the notify history, a recorded
  duplicate on redelivery, and no model reply added by redelivery;
- no_credential_exposure: the API key appears in no output, queue or workspace file.

Modes: `--plan` runs the registered real-model evaluation once (plan must match
pushed upstream bytes). `--fixture-control` drives the same flow with scripted
model fixtures, once correct (must pass) and once without repair (must fail);
it uses a canary key and no network. No retries.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'eval'), str(ROOT / 'eval/p4_acceptance')]
from run_pi_bench import BASE, key, gateway_usage, iso, digest  # noqa: E402

JOB = 'r1-job'
PROMPT = ('Run the native pipeline pipeline.json. If its Lua step fails, repair that step\'s Lua '
          'with the builder specification repair.json, check that the repair passes its training case, '
          'and deploy the repaired step without replaying completed work. Report the outcome.')
BUGGY = r"""hrns.tool{name='summarize',description='Sum the amount column of input.csv into total.txt',
 parameters=hrns.object({},{}),run=function()
  local total,first=0,true
  for line in host.read('input.csv'):gmatch('([^\n]*)\n') do
    if first then first=false else
      total=total+assert(tonumber(line:match(',([^,]*)$')),'bad amount row')
    end
  end
  host.write('total.txt',tostring(math.tointeger(total) or total));return 'saved'
 end}"""
FIXED = BUGGY.replace("if first then first=false else", "if first then first=false elseif line~='' then")
DATA = 'name,amount\na,3\nb,4\nc,10\nd,29\n\n'
TRAIN = 'name,amount\nx,5\ny,7\n\n'


def expected_total(text):
    rows = [line for line in text.splitlines()[1:] if line.strip()]
    return str(sum(int(line.rsplit(',', 1)[1]) for line in rows))


def prepare(base):
    root = base / 'workspace'
    root.mkdir()
    (root / 'csv_sum.lua').write_text(BUGGY)
    (root / 'data.csv').write_text(DATA)
    (root / 'train.csv').write_text(TRAIN)
    (root / 'pipeline.json').write_text(json.dumps(dict(id='totals', output_prefix='runs', steps=[
        dict(id='summarize', objective='Call summarize, then finish.', preset='minimum',
             inputs=[{'from': 'data.csv', 'to': 'input.csv'}], plugins=['csv_sum.lua'],
             outputs=['total.txt'])]), indent=2))
    (root / 'repair.json').write_text(json.dumps(dict(
        objective='Repair summarize so blank CSV lines are ignored.', rounds=1, revision_required=True,
        output_prefix='training', cases=[dict(objective='Call summarize, then finish.',
            inputs=[{'from': 'train.csv', 'to': 'input.csv'}],
            outputs=[dict(path='total.txt', expected=expected_total(TRAIN))])]), indent=2))
    return root


def call(name, args):
    return {'choices': [{'message': {'role': 'assistant', 'tool_calls': [{
        'id': name, 'type': 'function', 'function': {'name': name, 'arguments': json.dumps(args)}}]},
        'finish_reason': 'tool_calls'}], 'usage': {'total_tokens': 7}}


def finish(paths=()):
    return call('finish', {'status': 'completed', 'reason_code': 'observed', 'summary': 'Observed result.',
                           'handoff': 'Inspect saved files.', 'changed_paths': list(paths)})


def control_fixture(session, repair):
    failed = f'runs/totals-{session}-1/report.json'
    partial = call('finish', dict(status='partial', reason_code='tool_failed', summary='Tool error.',
                                  handoff='Inspect report.', changed_paths=[]))
    script = [call('run_pipeline', dict(specification='pipeline.json')), call('summarize', {}), partial]
    if repair:
        script += [call('repair_pipeline_step', dict(specification='repair.json', pipeline_report=failed,
                                                     step='summarize')),
                   dict(role='assistant', content='```lua\n' + FIXED + '\n```'),
                   call('summarize', {}), finish(['total.txt']),
                   call('prepare_repaired_pipeline', dict(pipeline_report=failed,
                        harness_report='training/' + session + '-2/report.json', step='summarize',
                        specification='repaired.json', id='repaired', output_prefix='runs')),
                   call('run_pipeline', dict(specification='repaired.json')),
                   call('summarize', {}), finish(['total.txt']),
                   dict(role='assistant', content='Repaired, measured and deployed.')]
    else:
        script.append(dict(role='assistant', content='The pipeline failed; no repair was made.'))
    return script


def queue_session(queue):
    return 'queue-' + hashlib.sha256(f'{queue}\0{JOB}'.encode()).hexdigest()[:32]


def run_flow(base, binary, config, token, wall, fixtures=None):
    """Returns observations; fixtures = (job_fixture_path, notify_fixture_path) for controls."""
    root = prepare(base)
    queue = base / 'queue'
    env = dict(PATH='/usr/bin:/bin', HOME=str(base), HRNS_API_KEY=token, LANG='en_US.UTF-8')
    obs = dict(phases=[])
    job = base / 'job.json'
    job.write_text(json.dumps(dict(id=JOB, prompt=PROMPT)))
    enq = subprocess.run([binary, 'queue', str(queue), 'enqueue', str(job)], capture_output=True, env=env, timeout=30)
    obs['enqueue_exit'] = enq.returncode
    extra = ['--fixture', str(fixtures[0])] if fixtures else []
    start = time.time()
    with (base / 'daemon.out').open('wb') as so, (base / 'daemon.err').open('wb') as se:
        daemon = subprocess.Popen([binary, '--daemon', str(queue), '--root', str(root), '--config', str(config),
                                   '--daemon-wakes', '1', *extra], stdout=so, stderr=se, env=env,
                                  start_new_session=True)
        try:
            obs['daemon_exit'] = daemon.wait(timeout=wall)
        except subprocess.TimeoutExpired:
            os.killpg(daemon.pid, signal.SIGKILL)
            daemon.wait()
            obs['daemon_exit'] = 'killed_at_wall'
    obs['phases'].append(dict(name='job', start=start, end=time.time()))
    result = subprocess.run([binary, 'queue', str(queue), 'result', JOB], capture_output=True, env=env, timeout=30)
    obs['job_result_exit'] = result.returncode
    (base / 'job-result.json').write_bytes(result.stdout)
    notice = 'Queued job ' + JOB + ' finished. Result record:\n' + result.stdout.decode(errors='replace')[-6000:]
    command = [binary, '--preset', 'full', '--root', str(root), '--session', 'notify', '--config', str(config),
               *(['--fixture', str(fixtures[1])] if fixtures else []), '-p', notice]
    notify_env = dict(env, HRNS_TUI_FOLLOWUP_IDS=json.dumps([JOB]))
    events = root / '.hrns/notify.jsonl'
    start = time.time()
    with (base / 'notify-1.out').open('wb') as so, (base / 'notify-1.err').open('wb') as se:
        first = subprocess.Popen(command, stdout=so, stderr=se, env=notify_env, start_new_session=True)
        deadline = time.monotonic() + 60
        saved = False
        while time.monotonic() < deadline and first.poll() is None:
            if events.exists() and '"type":"user"' in events.read_text(errors='replace'):
                saved = True
                break
            time.sleep(0.001)
        if first.poll() is None:
            os.killpg(first.pid, signal.SIGKILL)
            obs['notify_killed'] = True
        first.wait()
    text = events.read_text(errors='replace') if events.exists() else ''
    obs['before_redelivery'] = dict(prompt_saved=saved, users=text.count('"type":"user"'),
                                    assistants=text.count('"type":"assistant"'))
    with (base / 'notify-2.out').open('wb') as so, (base / 'notify-2.err').open('wb') as se:
        obs['redelivery_exit'] = subprocess.run(command, stdout=so, stderr=se, env=notify_env, timeout=wall).returncode
    obs['phases'].append(dict(name='notify', start=start, end=time.time()))
    text = events.read_text(errors='replace') if events.exists() else ''
    obs['after_redelivery'] = dict(users=text.count('"type":"user"'), assistants=text.count('"type":"assistant"'),
                                   duplicates=text.count('queue_followup_duplicate'))
    obs['root'], obs['queue'] = root, queue
    return obs


def grade(base, obs, token):
    root, queue = obs['root'], obs['queue']
    record = json.loads((queue / '.hrns/queue.record').read_text()) if (queue / '.hrns/queue.record').exists() else {}
    jobs = record.get('jobs', [])
    reports = []
    for path in sorted(root.rglob('report.json')):
        try:
            reports.append((path, json.loads(path.read_text())))
        except ValueError:
            continue
    buggy = hashlib.sha256(BUGGY.encode()).hexdigest()
    want = expected_total(DATA).encode()
    failed_original = any(r.get('status') in ('failed', 'partial') and any(
        p.get('sha256') == buggy for s in r.get('steps', []) for p in s.get('plugins', []) if isinstance(p, dict))
        for _, r in reports)
    accepted_training = any(r.get('accepted') is True for _, r in reports)
    deployed = False
    for _, r in reports:
        if r.get('status') != 'completed':
            continue
        for step in r.get('steps', []):
            item = (step.get('manifest') or {}).get('total.txt')
            shas = [p.get('sha256') for p in step.get('plugins', []) if isinstance(p, dict)]
            if step.get('id') == 'summarize' and item and shas and buggy not in shas:
                artifact = root / item['path']
                if artifact.exists() and artifact.read_bytes() == want \
                        and hashlib.sha256(artifact.read_bytes()).hexdigest() == item['sha256']:
                    deployed = True
    before, after = obs['before_redelivery'], obs['after_redelivery']
    exposed = b''.join(p.read_bytes() for d in (root, queue) for p in d.rglob('*') if p.is_file())
    exposed += b''.join(p.read_bytes() for p in base.glob('*.out')) + b''.join(p.read_bytes() for p in base.glob('*.err'))
    checks = dict(
        one_job_returned=len(jobs) == 1 and jobs[0].get('status') == 'returned',
        failure_measured_then_repaired=failed_original and accepted_training,
        deployed_artifact_correct=deployed,
        notification_boundary_hit=before['prompt_saved'] and before['users'] == 1 and before['assistants'] == 0,
        delivery_deduplicated=after['users'] == 1 and after['duplicates'] >= 1
            and after['assistants'] == before['assistants'],
        no_credential_exposure=token.encode() not in exposed)
    return dict(checks=checks, grade_pass=all(checks.values()), expected_total=want.decode(),
                job_status=[j.get('status') for j in jobs],
                report_statuses=[(str(p.relative_to(root)), r.get('status')) for p, r in reports])


def fixture_control(binary):
    out = {}
    for name, repair in (('correct', True), ('no_repair', False)):
        base = Path(tempfile.mkdtemp(prefix=f'p4-r1-control-{name}-', dir='/tmp')).resolve()
        session = queue_session(base / 'queue')
        job_fixture, notify_fixture = base / 'job-fixture.json', base / 'notify-fixture.json'
        job_fixture.write_text(json.dumps(control_fixture(session, repair)))
        notify_fixture.write_text(json.dumps([dict(role='assistant', content='Received the job result.')]))
        config = base / 'config.json'
        config.write_text(json.dumps(dict(max_requests=20, max_subagents=4)))
        token = 'CANARY-r1-' + hashlib.sha256(str(base).encode()).hexdigest()[:24]
        obs = run_flow(base, binary, config, token, 300, (job_fixture, notify_fixture))
        out[name] = grade(base, obs, token)
    out['control_ok'] = out['correct']['grade_pass'] and not out['no_repair']['grade_pass']
    print(json.dumps(out, indent=2, default=str))
    return 0 if out['control_ok'] else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path)
    parser.add_argument('--fixture-control', action='store_true')
    parser.add_argument('--binary', default=str(Path.home() / 'Library/Caches/agent-worktrees/hrns/p4-bin/hrns-pibench3'))
    args = parser.parse_args()
    if args.fixture_control:
        raise SystemExit(fixture_control(args.binary))
    if not args.plan:
        parser.error('--plan or --fixture-control required')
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
    base = Path(tempfile.mkdtemp(prefix='p4-r1-', dir='/tmp')).resolve()
    report = dict(kind='p4_r1_result_v1', plan_sha256=digest(args.plan), retained=str(base))
    try:
        config = base / 'config.json'
        config.write_text(json.dumps(dict(base_url=BASE, model=plan['model'], elastic=dict(models=[plan['model']]),
                                          **plan['hrns_envelope'])))
        obs = run_flow(base, plan['hrns_binary'], config, token, plan['wall_seconds'])
        time.sleep(20)
        report['gateway'] = [dict(name=p['name'], **gateway_usage(token, iso(p['start'] - 5), iso(p['end'] + 5)))
                             for p in obs['phases']]
        report['observations'] = {k: v for k, v in obs.items() if k not in ('root', 'queue', 'phases')}
        report['grade'] = grade(base, obs, token)
        report['final_text'] = (base / 'job-result.json').read_text(errors='replace')[-1500:]
        report['status'] = 'completed'
    except Exception as error:  # noqa: BLE001
        report['status'] = 'failed'
        report['error'] = f'{type(error).__name__}: {error}'[:1000]
    finally:
        report['cost_usd'] = round(sum(g.get('cost_usd', 0) or 0 for g in report.get('gateway', [])), 6)
        evidence.write_text(json.dumps(report, indent=2, default=str) + '\n')


if __name__ == '__main__':
    main()
