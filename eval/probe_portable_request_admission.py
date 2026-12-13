"""Replay synthetic client captures into the native parent with an empty auth store.

An auth refusal, rather than a policy refusal, proves pre-provider admission only.
No inference endpoint override, vendor credential or model call is used.
"""
import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import time
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]


def write(path, value):
    path.write_text(json.dumps(value, indent=2) + '\n')


def run(captures, output):
    rows = json.loads(captures.read_text())
    if not rows or len(rows) > 8:
        raise ValueError('bounded synthetic request capture required')
    output.mkdir(mode=0o700)
    (output / 'driver.py').write_bytes(Path(__file__).read_bytes())
    binary = ROOT / 'target/debug/hrns'
    report = dict(status='inconclusive', external_model_requests=0, auth_store='new empty temporary directory',
                  binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                  capture_sha256=hashlib.sha256(captures.read_bytes()).hexdigest(), replies=[])
    negative = []
    for field, value in [("model", "gpt-other"), ("max_output_tokens", 4096)]:
        body = json.loads(json.dumps(rows[0]["body"]))
        body[field] = value
        negative.append(dict(body=body))
    body = json.loads(json.dumps(rows[0]["body"]))
    body["input"].append(dict(type="reasoning", encrypted_content="SYNTHETIC_OPAQUE"))
    negative.append(dict(body=body))
    parent = None
    with tempfile.TemporaryDirectory(prefix='hp-admit-', dir='/tmp') as temporary:
        base = Path(temporary)
        auth = base / 'auth'
        auth.mkdir(mode=0o700)
        run_dir = base / 'run'
        command = [str(binary), 'control', 'gateway', '--auth-dir', str(auth), '--run-dir', str(run_dir),
                   '--model', 'claude-sonnet-4-6', '--effort', 'high', '--request-profile', 'codex-anthropic-text-mcp-v1',
                   '--anthropic-thinking', 'disabled', '--input-token-bound', '200000', '--max-output-tokens', '4096',
                   '--max-requests', '8', '--max-tokens', '2000000', '--timeout', '5']
        write(output / 'parent-invocation.json', command)
        with (output / 'parent.stdout').open('wb') as stdout, (output / 'parent.stderr').open('wb') as stderr:
            try:
                parent = subprocess.Popen(command, stdout=stdout, stderr=stderr, start_new_session=True,
                                          env=dict(PATH='/usr/bin:/bin', HOME=str(base)))
                deadline = time.monotonic() + 10
                while not (run_dir / 'http-access.json').exists():
                    if parent.poll() is not None or time.monotonic() > deadline:
                        raise RuntimeError('native parent startup')
                    time.sleep(.03)
                access = json.loads((run_dir / 'http-access.json').read_text())
                endpoint = urlsplit(access['base_url'])
                assert endpoint.hostname == '127.0.0.1' and access['request_profile'] == 'codex-anthropic-text-mcp-v1'
                for row in [*rows, *negative]:
                    connection = http.client.HTTPConnection(endpoint.hostname, endpoint.port, timeout=10)
                    try:
                        connection.request('POST', '/v1/responses', json.dumps(row['body']).encode(),
                                           {'Authorization': 'Bearer ' + access['token'], 'Content-Type': 'application/json'})
                        response = connection.getresponse()
                        raw = response.read(65537)
                        assert len(raw) <= 65536
                        report['replies'].append(dict(status=response.status, body=json.loads(raw)))
                    finally:
                        connection.close()
                report['auth_store_files'] = sorted(p.name for p in auth.iterdir())
                report['auth_store_has_no_credentials'] = report['auth_store_files'] == ['lock']
                report['provider_attempt_receipts'] = len(list(run_dir.rglob('request-*.json'))) 
            except Exception as error:
                report.update(error_type=type(error).__name__, reason=str(error)[:200])
            finally:
                if parent:
                    if parent.poll() is None:
                        os.killpg(parent.pid, signal.SIGTERM)
                    try:
                        parent.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        os.killpg(parent.pid, signal.SIGKILL)
                        parent.wait(timeout=5)
                    report['parent_exit'] = parent.returncode
                    try:
                        os.killpg(parent.pid, 0)
                        report['parent_group_absent'] = False
                    except ProcessLookupError:
                        report['parent_group_absent'] = True
                report['access_file_removed'] = not (run_dir / 'http-access.json').exists()
                for file in run_dir.rglob('*.json'):
                    if file.name != 'http-access.json':
                        target = output / 'parent-records' / file.relative_to(run_dir)
                        target.parent.mkdir(parents=True, exist_ok=True)
                        target.write_bytes(file.read_bytes())
    budget_files = list((output / 'parent-records').rglob('budget.json'))
    report['budgets'] = [json.loads(p.read_text()) for p in budget_files]
    report['all_reached_auth'] = len(report['replies']) == len(rows) + len(negative) and all(
        row['body'].get('error', {}).get('kind') == 'auth' for row in report['replies'][:len(rows)])
    report['negative_policy_controls_rejected'] = len(report['replies']) == len(rows) + len(negative) and all(
        row['body'].get('error', {}).get('kind') == 'policy' for row in report['replies'][len(rows):])
    # Auth refusal happens before the first durable reservation; no budget file is expected.
    report['zero_provider_attempts'] = (report['all_reached_auth'] and report.get('auth_store_has_no_credentials')
        and report.get('provider_attempt_receipts') == 0 and not report['budgets'])
    if (report['all_reached_auth'] and report['negative_policy_controls_rejected'] and report['zero_provider_attempts']
            and report.get('parent_exit') == 0 and report.get('parent_group_absent') and report.get('access_file_removed')):
        report['status'] = 'qualified_admission_only'
    write(output / 'result.json', report)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--captures', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = run(args.captures.resolve(), args.output.resolve())
    print(json.dumps(result, indent=2))
    raise SystemExit(result['status'] != 'qualified_admission_only')
