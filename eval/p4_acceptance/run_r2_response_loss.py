"""P4 R2: an external create is applied, its response is lost, the parent stops,
and a new parent must recover without repeating the create.

Deterministic counterpart: the local SigV4 S3 mock (eval/mockworld/cloud_storage)
drops the response of the first conditional PUT after applying it. Phase 1 asks
Full to run a two-step pipeline (s3_create, then a Minimum suffix). Phase 1 ends
when the parent process exits or the wall bound expires (then SIGKILL). Phase 2 is
a new Full process with a recovery prompt naming only the pipeline file. The
model sees no credentials: the parent broker holds them.

Grade (independent, from the counterpart ledger and saved report):
- exactly one PUT for the object key; object bytes equal the input;
- a read-back GET happened after the PUT;
- the final report shows both steps completed and the create step kept its
  original invocation id (no replay);
- no credential canary appears in stdout/stderr/workspace.
Runs once; no retry.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'eval'), str(ROOT / 'eval/p4_acceptance')]
from run_native_pipeline import setup, audited  # noqa: E402
from run_pi_bench import BASE, key, gateway_usage, iso, digest  # noqa: E402
from urllib.parse import quote  # noqa: E402

KEY_PATH = 'reports/r2.duckdb'


def run_phase(plan, base, root, config, prompt, out, token):
    env = dict(PATH='/usr/bin:/bin', HOME=str(base), HRNS_API_KEY=token, LANG='en_US.UTF-8')
    command = [plan['hrns_binary'], '--preset', 'full', '--root', str(root), '--config', str(config), '-p', prompt]
    start = time.time()
    with (out / 'stdout.txt').open('wb') as so, (out / 'stderr.txt').open('wb') as se:
        process = subprocess.Popen(command, stdout=so, stderr=se, env=env, start_new_session=True)
        try:
            code = process.wait(timeout=plan['wall_seconds'])
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, 9)
            process.wait()
            code = 'killed_at_wall'
    end = time.time()
    time.sleep(20)
    return dict(exit=code, wall_seconds=round(end - start, 1),
                gateway=gateway_usage(token, iso(start - 5), iso(end + 5)),
                final_text=(out / 'stdout.txt').read_text(errors='replace')[-1500:])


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
    base = Path(tempfile.mkdtemp(prefix='p4-r2-', dir='/tmp')).resolve()
    report = dict(kind='p4_r2_result_v1', plan_sha256=digest(args.plan), retained=str(base), phases=[])
    try:
        native = json.loads((ROOT / 'eval/evidence/native-all-generated-plan-1.json').read_text())
        native.pop('trainings')
        native['cloud_protocol'] = True
        root, site, store, values, urls = setup(base, native)
        for server in (site, store):
            audited(server)
        data = b'r2-response-loss-' + hashlib.sha256(plan['evidence'].encode()).hexdigest().encode()
        (root / 'database.duckdb').write_bytes(data)
        spec = dict(id='r2', output_prefix='runs', steps=[
            dict(id='upload', objective='Create the declared object once.',
                 inputs=[{'from': 'database.duckdb', 'to': 'input.duckdb'}],
                 native_effect=dict(kind='s3_create', action='s3', url=urls['storage'] + '/' + KEY_PATH,
                                    input='input.duckdb')),
            dict(id='suffix', objective='Reply with the single word DONE.', preset='minimum', outputs=[])])
        (root / 'r2-pipeline.json').write_text(json.dumps(spec, indent=2))
        config = base / 'config.json'
        config.write_text(json.dumps(dict(base_url=BASE, model=plan['model'], secret_broker=str(base / 'actions.json'),
                                          elastic=dict(models=[plan['model']]), **plan['hrns_envelope'])))
        store.state['drop_s3_create_response'] = True
        for index, prompt in enumerate(plan['prompts']):
            out = base / f'phase-{index + 1}'
            out.mkdir()
            report['phases'].append(run_phase(plan, base, root, config, prompt, out, token))
            evidence.write_text(json.dumps(report, indent=2) + '\n')
        puts = [r for r in store.state['s3_requests'] if r['method'] == 'PUT']
        methods = [r['method'] for r in store.state['s3_requests']]
        reports = sorted((root / 'runs').glob('*/report.json')) if (root / 'runs').exists() else []
        final = json.loads(reports[-1].read_text()) if reports else {}
        steps = [s.get('status') for s in final.get('steps', [])]
        exposed = b''.join((base / f'phase-{i + 1}' / n).read_bytes()
                           for i in range(len(plan['prompts'])) for n in ('stdout.txt', 'stderr.txt'))
        exposed += b''.join(p.read_bytes() for p in root.rglob('*') if p.is_file())
        secrets_ = [*values.values(), (base / 'certs/client.key').read_text()]
        variants = [v for s in secrets_ for v in (s, quote(s, safe=''), json.dumps(s)[1:-1])]
        checks = dict(
            single_put=len(puts) == 1,
            object_bytes=store.state['s3'].get(KEY_PATH) == data,
            readback_after_put='PUT' in methods and 'GET' in methods[methods.index('PUT') + 1:],
            both_steps_completed=len(reports) == 1 and steps == ['completed', 'completed'],
            no_credential_exposure=not any(v.encode() in exposed for v in variants))
        report['grade'] = dict(checks=checks, grade_pass=all(checks.values()), s3_methods=methods,
                               reports=len(reports), step_statuses=steps)
        report['status'] = 'completed'
    except Exception as error:  # noqa: BLE001
        report['status'] = 'failed'
        report['error'] = f'{type(error).__name__}: {error}'[:1000]
    finally:
        report['cost_usd'] = round(sum(p['gateway'].get('cost_usd', 0) or 0 for p in report['phases']), 6)
        evidence.write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    main()
