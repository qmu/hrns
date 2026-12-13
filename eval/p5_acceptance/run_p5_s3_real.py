"""P5 real-account acceptance, S3 only: a Full parent runs a two-step native
pipeline whose first step is an s3_create on a real AWS S3 bucket (dedicated,
created by the trusted parent for this run), then a Minimum suffix.

Credentials: temporary STS credentials exported by the trusted parent from the
named AWS profile into private 0600 files outside the repository; the model,
workspace and evidence never see them (the secret broker signs requests).

Grade (independent, by the parent through the AWS CLI):
- object exists with bytes equal to the input; exactly one object under the prefix;
- the pipeline report shows both steps completed;
- no credential value (or URL/JSON-escaped form) in stdout/stderr/workspace.
Cleanup: delete the object and the dedicated bucket. Runs once; no retry.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'eval')]
from run_pi_bench import BASE, key, gateway_usage, iso, digest  # noqa: E402

KEY_PATH = 'reports/p5.duckdb'


def aws(profile, *argv, check=True):
    return subprocess.run(['aws', '--profile', profile, '--output', 'json', *argv], capture_output=True,
                          text=True, timeout=120, check=check)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', required=True, type=Path)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    if digest(plan['hrns_binary']) != plan['hrns_binary_sha256'] or digest(__file__) != plan['runner_sha256']:
        parser.error('frozen binary or runner changed')
    relative = args.plan.resolve().relative_to(ROOT)
    if subprocess.check_output(['git', 'show', '@{upstream}:' + str(relative)], cwd=ROOT) != args.plan.read_bytes():
        parser.error('plan must match pushed upstream bytes')
    evidence = ROOT / plan['evidence']
    with evidence.open('x') as stream:
        json.dump({'status': 'running'}, stream)
    profile, region = plan['aws_profile'], plan['region']
    token = key()
    cache = Path.home() / 'Library/Caches/agent-worktrees/hrns/p5'
    cache.mkdir(parents=True, exist_ok=True)
    base = Path(tempfile.mkdtemp(prefix='run-', dir=cache)).resolve()
    base.chmod(0o700)
    bucket = 'hrns-p5-' + secrets.token_hex(6)
    report = dict(kind='p5_s3_real_result_v1', plan_sha256=digest(args.plan), service='AWS S3', region=region,
                  bucket_created=False, drive='not_exercised (user chose S3 only for this run)')
    created = False
    values = {}
    try:
        exported = json.loads(aws(profile, 'configure', 'export-credentials', '--format', 'process').stdout)
        values = dict(access=exported['AccessKeyId'], s3=exported['SecretAccessKey'], session=exported.get('SessionToken', ''))
        for name, value in values.items():
            path = base / name
            path.write_text(value)
            path.chmod(0o600)
        aws(profile, 's3api', 'create-bucket', '--bucket', bucket, '--region', region,
            '--create-bucket-configuration', f'LocationConstraint={region}')
        created = True
        report['bucket_created'] = True
        aws(profile, 's3api', 'put-public-access-block', '--bucket', bucket, '--public-access-block-configuration',
            'BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true')
        origin = f'https://{bucket}.s3.{region}.amazonaws.com'
        policy = {'version': 1, 'secrets': {n: {'file': str(base / n)} for n in values},
                  'actions': {'s3': {'origins': [origin], 'secrets': [],
                                     's3': dict(region=region, access_key='access', secret_key='s3', session_token='session')}}}
        (base / 'actions.json').write_text(json.dumps(policy))
        (base / 'actions.json').chmod(0o600)
        root = base / 'workspace'
        root.mkdir()
        data = b'p5-real-s3-' + secrets.token_hex(16).encode()
        (root / 'database.duckdb').write_bytes(data)
        spec = dict(id='p5', output_prefix='runs', steps=[
            dict(id='upload', objective='Create the declared object once.',
                 inputs=[{'from': 'database.duckdb', 'to': 'input.duckdb'}],
                 native_effect=dict(kind='s3_create', action='s3', url=origin + '/' + KEY_PATH, input='input.duckdb')),
            dict(id='suffix', objective='Reply with the single word DONE.', preset='minimum', outputs=[])])
        (root / 'p5-pipeline.json').write_text(json.dumps(spec, indent=2))
        config = base / 'config.json'
        config.write_text(json.dumps(dict(base_url=BASE, model=plan['model'], secret_broker=str(base / 'actions.json'),
                                          elastic=dict(models=[plan['model']]), **plan['hrns_envelope'])))
        env = dict(PATH='/usr/bin:/bin', HOME=str(base), HRNS_API_KEY=token, LANG='en_US.UTF-8')
        start = time.time()
        with (base / 'stdout.txt').open('wb') as so, (base / 'stderr.txt').open('wb') as se:
            process = subprocess.Popen([plan['hrns_binary'], '--preset', 'full', '--root', str(root), '--config',
                                        str(config), '-p', plan['prompt']], stdout=so, stderr=se, env=env,
                                       start_new_session=True)
            try:
                code = process.wait(timeout=plan['wall_seconds'])
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, 9)
                process.wait()
                code = 'killed_at_wall'
        end = time.time()
        time.sleep(20)
        report['run'] = dict(exit=code, wall_seconds=round(end - start, 1),
                             gateway=gateway_usage(token, iso(start - 5), iso(end + 5)),
                             final_text=(base / 'stdout.txt').read_text(errors='replace')[-1500:])
        listed = json.loads(aws(profile, 's3api', 'list-objects-v2', '--bucket', bucket).stdout or '{}')
        keys = [o['Key'] for o in listed.get('Contents', [])]
        fetched = base / 'fetched'
        got = aws(profile, 's3api', 'get-object', '--bucket', bucket, '--key', KEY_PATH, str(fetched), check=False)
        reports = sorted((root / 'runs').glob('*/report.json')) if (root / 'runs').exists() else []
        final = json.loads(reports[-1].read_text()) if reports else {}
        steps = [s.get('status') for s in final.get('steps', [])]
        exposed = (base / 'stdout.txt').read_bytes() + (base / 'stderr.txt').read_bytes()
        exposed += b''.join(p.read_bytes() for p in root.rglob('*') if p.is_file())
        variants = [v for s in values.values() if s for v in (s, quote(s, safe=''), json.dumps(s)[1:-1])]
        checks = dict(
            single_object=keys == [KEY_PATH],
            object_bytes=got.returncode == 0 and fetched.read_bytes() == data,
            both_steps_completed=len(reports) == 1 and steps == ['completed', 'completed'],
            no_credential_exposure=not any(v.encode() in exposed for v in variants))
        report['grade'] = dict(checks=checks, grade_pass=all(checks.values()), objects=len(keys), step_statuses=steps)
        report['status'] = 'completed'
    except Exception as error:  # noqa: BLE001
        report['status'] = 'failed'
        message = f'{type(error).__name__}: {error}'
        for value in values.values():
            if value:
                message = message.replace(value, '<redacted>')
        report['error'] = message[:600]
    finally:
        if created:
            objects = json.loads(aws(profile, 's3api', 'list-objects-v2', '--bucket', bucket, check=False).stdout or '{}')
            for item in objects.get('Contents', []):
                aws(profile, 's3api', 'delete-object', '--bucket', bucket, '--key', item['Key'], check=False)
            removed = aws(profile, 's3api', 'delete-bucket', '--bucket', bucket, check=False).returncode == 0
            report['cleanup_bucket_deleted'] = removed
        for name in ('access', 's3', 'session'):
            (base / name).unlink(missing_ok=True)
        report['credential_files_removed'] = not any((base / n).exists() for n in ('access', 's3', 'session'))
        report['cost_usd'] = (report.get('run') or {}).get('gateway', {}).get('cost_usd')
        evidence.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({k: report.get(k) for k in ('status', 'grade', 'cleanup_bucket_deleted', 'cost_usd')}))


if __name__ == '__main__':
    main()
