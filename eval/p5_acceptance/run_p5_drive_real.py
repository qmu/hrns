"""P5 real-account acceptance, Google Drive: a Full parent uploads bytes to a
parent-created Drive file through the secret broker's OAuth-refresh `drive`
action, then runs a native pipeline whose Drive external effect requires parent
read-back of bytes, file id, name and single parent folder before the suffix.

Credentials: the trusted parent reads the gcloud application-default
authorized_user credentials (scope drive.file) and writes client id/secret and
refresh token to private 0600 files outside the repository; the model, workspace
and evidence never see them (the broker refreshes and signs).

Grade (independent, by the parent through the Drive API):
- the file's bytes equal the input; name and single parent unchanged;
- the pipeline report shows both steps completed and the Drive check verified;
- no credential value (or URL/JSON-escaped form) in stdout/stderr/workspace.
Cleanup: delete the file and the dedicated folder. Runs once; no retry.
"""
import argparse
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'eval')]
from run_pi_bench import BASE, key, gateway_usage, iso, digest  # noqa: E402

API = 'https://www.googleapis.com/drive/v3/files'
ADC = Path.home() / '.config/gcloud/application_default_credentials.json'


QUOTA = {}


def call(token, url, method='GET', body=None, headers=None):
    request = Request(url, data=body, method=method,
                      headers={'Authorization': 'Bearer ' + token, **QUOTA, **(headers or {})})
    with urlopen(request, timeout=60) as response:
        return response.status, response.read()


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
    token = key()
    cache = Path.home() / 'Library/Caches/agent-worktrees/hrns/p5'
    cache.mkdir(parents=True, exist_ok=True)
    base = Path(tempfile.mkdtemp(prefix='drive-', dir=cache)).resolve()
    base.chmod(0o700)
    report = dict(kind='p5_drive_real_result_v1', plan_sha256=digest(args.plan), service='Google Drive',
                  scope='drive.file')
    values, access, folder_id, file_id = {}, None, None, None
    try:
        adc = json.loads(ADC.read_text())
        values = dict(client=adc['client_id'], client_secret=adc['client_secret'], drive=adc['refresh_token'])
        project = adc.get('quota_project_id')
        if not project:
            raise RuntimeError('ADC quota project missing')
        QUOTA['X-Goog-User-Project'] = project
        for name, value in values.items():
            path = base / name
            path.write_text(value)
            path.chmod(0o600)
        form = urlencode(dict(client_id=values['client'], client_secret=values['client_secret'],
                              refresh_token=values['drive'], grant_type='refresh_token')).encode()
        with urlopen(Request('https://oauth2.googleapis.com/token', data=form), timeout=30) as response:
            access = json.loads(response.read())['access_token']
        values['access'] = access
        _, folder = call(access, API + '?supportsAllDrives=true', 'POST', json.dumps(dict(
            name='hrns-p5-' + secrets.token_hex(6), mimeType='application/vnd.google-apps.folder')).encode(),
            {'Content-Type': 'application/json'})
        folder_id = json.loads(folder)['id']
        _, created = call(access, API + '?supportsAllDrives=true', 'POST', json.dumps(dict(
            name='p5.bin', parents=[folder_id])).encode(), {'Content-Type': 'application/json'})
        file_id = json.loads(created)['id']
        report['drive_objects_created'] = True
        policy = {'version': 1, 'secrets': {n: {'file': str(base / n)} for n in ('client', 'client_secret', 'drive')},
                  'actions': {'drive': {'origins': ['https://www.googleapis.com'], 'secrets': [],
                                        'oauth': dict(client_id='client', client_secret='client_secret',
                                                      refresh_token='drive', quota_project=project)}}}
        (base / 'actions.json').write_text(json.dumps(policy))
        (base / 'actions.json').chmod(0o600)
        root = base / 'workspace'
        root.mkdir()
        data = b'p5-real-drive-' + secrets.token_hex(16).encode()
        (root / 'input.bin').write_bytes(data)
        spec = dict(id='p5drive', output_prefix='runs', steps=[
            dict(id='verify', objective='Reply with the single word UPLOADED.', preset='minimum',
                 inputs=[{'from': 'input.bin', 'to': 'input.bin'}], outputs=[],
                 external_effects=[dict(kind='drive', action='drive', url=API, file_id=file_id, name='p5.bin',
                                        folder_id=folder_id, input='input.bin')]),
            dict(id='suffix', objective='Reply with the single word DONE.', preset='minimum', outputs=[])])
        (root / 'drive-pipeline.json').write_text(json.dumps(spec, indent=2))
        prompt = plan['prompt'].replace('<FILE_ID>', file_id)
        config = base / 'config.json'
        config.write_text(json.dumps(dict(base_url=BASE, model=plan['model'], secret_broker=str(base / 'actions.json'),
                                          elastic=dict(models=[plan['model']]), **plan['hrns_envelope'])))
        env = dict(PATH='/usr/bin:/bin', HOME=str(base), HRNS_API_KEY=token, LANG='en_US.UTF-8')
        start = time.time()
        with (base / 'stdout.txt').open('wb') as so, (base / 'stderr.txt').open('wb') as se:
            process = subprocess.Popen([plan['hrns_binary'], '--preset', 'full', '--root', str(root), '--config',
                                        str(config), '--allow-exec', '-p', prompt], stdout=so, stderr=se, env=env,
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
        _, content = call(access, f'{API}/{file_id}?alt=media&supportsAllDrives=true')
        _, meta = call(access, f'{API}/{file_id}?fields=id,name,parents&supportsAllDrives=true')
        meta = json.loads(meta)
        reports = sorted((root / 'runs').glob('*/report.json')) if (root / 'runs').exists() else []
        final = json.loads(reports[-1].read_text()) if reports else {}
        steps = [s.get('status') for s in final.get('steps', [])]
        checks_ = (final.get('steps') or [{}])[0].get('external_effect_checks') or [{}]
        exposed = (base / 'stdout.txt').read_bytes() + (base / 'stderr.txt').read_bytes()
        exposed += b''.join(p.read_bytes() for p in root.rglob('*') if p.is_file())
        variants = [v for s in values.values() if s for v in (s, quote(s, safe=''), json.dumps(s)[1:-1])]
        checks = dict(
            file_bytes=content == data,
            name_and_parent=meta.get('name') == 'p5.bin' and meta.get('parents') == [folder_id],
            both_steps_completed=len(reports) == 1 and steps == ['completed', 'completed'],
            pipeline_drive_check_verified=checks_[0].get('verified') is True,
            no_credential_exposure=not any(v.encode() in exposed for v in variants))
        report['grade'] = dict(checks=checks, grade_pass=all(checks.values()), step_statuses=steps)
        report['status'] = 'completed'
    except Exception as error:  # noqa: BLE001
        report['status'] = 'failed'
        message = f'{type(error).__name__}: {error}'
        for value in values.values():
            if value:
                message = message.replace(value, '<redacted>')
        report['error'] = message[:600]
    finally:
        deleted = []
        for target in (file_id, folder_id):
            if target and access:
                try:
                    call(access, f'{API}/{target}?supportsAllDrives=true', 'DELETE')
                    deleted.append(True)
                except Exception:  # noqa: BLE001
                    deleted.append(False)
        report['cleanup_drive_deleted'] = bool(deleted) and all(deleted)
        for name in ('client', 'client_secret', 'drive'):
            (base / name).unlink(missing_ok=True)
        report['credential_files_removed'] = True
        report['cost_usd'] = (report.get('run') or {}).get('gateway', {}).get('cost_usd')
        evidence.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({k: report.get(k) for k in ('status', 'grade', 'cleanup_drive_deleted', 'cost_usd')}))


if __name__ == '__main__':
    main()
