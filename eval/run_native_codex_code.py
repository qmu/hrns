"""One preregistered Codex code-tool roundtrip through the native gateway."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import select
import subprocess
import sys
import tempfile
import time

from baseline_probe import assess, capture, events, setup
from native_client_config import environment_for
from receipt_io import read_receipt

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def configure(command, url):
    settings = {
        'model_provider': 'hrns_gateway',
        'model_providers.hrns_gateway.name': 'hrns evaluation',
        'model_providers.hrns_gateway.base_url': url,
        'model_providers.hrns_gateway.env_key': 'HRNS_GATEWAY_TOKEN',
        'model_providers.hrns_gateway.wire_api': 'responses',
        'model_providers.hrns_gateway.requires_openai_auth': False,
        'model_providers.hrns_gateway.request_max_retries': 0,
        'model_providers.hrns_gateway.stream_max_retries': 0,
        'model_providers.hrns_gateway.supports_websockets': False,
    }
    for key, value in settings.items():
        command[-1:-1] = ['-c', key + '=' + json.dumps(value)]
    return command


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--preflight', action='store_true')
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    if plan['kind'] != 'native_codex_code_roundtrip_v1' or plan['attempts'] != 1:
        parser.error('invalid registered condition')
    for name, expected in plan['source_sha256'].items():
        if digest(ROOT / name) != expected:
            parser.error('frozen source changed: ' + name)
    for name in ('binary', 'codex'):
        if digest(plan[name]) != plan[name + '_sha256']:
            parser.error('frozen executable changed: ' + name)
    if not args.preflight:
        relative = args.plan.resolve().relative_to(ROOT)
        upstream = subprocess.check_output(['git', 'show', '@{upstream}:' + str(relative)], cwd=ROOT)
        if upstream != args.plan.read_bytes():
            parser.error('plan must match pushed upstream bytes')
    output = ROOT / (plan['preflight_evidence'] if args.preflight else plan['evidence'])
    with output.open('x') as stream:
        json.dump({'status': 'running'}, stream)
    started = time.monotonic()
    base = Path(tempfile.mkdtemp(prefix='hrns-codex-native-', dir='/tmp')).resolve()
    base.chmod(0o700)
    report = {'kind': plan['kind'], 'status': 'failed', 'passed': False,
              'preflight': args.preflight, 'plan_sha256': digest(args.plan),
              'protected_directory': str(base), 'limitations': plan['limitations']}
    gateway = None
    gateway_log = None
    try:
        if args.preflight:
            env = dict(os.environ, HRNS_CODEX_BIN=plan['codex'], HRNS_NATIVE_HTTP_BIN=plan['binary'],
                       PYTHONPATH=os.pathsep.join([str(ROOT / 'eval'), str(ROOT / 'eval/legacy_control')]))
            result = subprocess.run([sys.executable, '-m', 'unittest',
                                     'test_native_codex_client_boundary', 'test_native_codex_profile', '-v'],
                                    cwd=ROOT, env=env, capture_output=True, timeout=45)
            (base / 'preflight.stdout').write_bytes(result.stdout)
            (base / 'preflight.stderr').write_bytes(result.stderr)
            report.update(passed=result.returncode == 0, fixture_exit=result.returncode)
        else:
            root = base / 'workspace'; root.mkdir(mode=0o700)
            client = base / 'client'; client.mkdir(mode=0o700)
            run = base / 'gateway'
            gateway_log = (base / 'gateway.stderr').open('wb')
            parent_env = {key: os.environ[key] for key in ('HOME', 'LANG', 'LC_ALL') if key in os.environ}
            parent_env.update(PATH='', TMPDIR=str(base))
            gateway = subprocess.Popen([plan['binary'], 'control', 'gateway',
                '--auth-dir', plan['auth_dir'], '--run-dir', str(run),
                '--model', plan['model'], '--request-profile', 'codex-native-v1',
                '--effort', plan['effort'], '--max-requests', str(plan['max_requests']),
                '--max-tokens', str(plan['max_tokens']), '--timeout', str(plan['request_timeout'])],
                env=parent_env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=gateway_log)
            if not select.select([gateway.stdout], [], [], 10)[0] \
                    or gateway.stdout.readline() != b'Private native gateway ready\n':
                raise RuntimeError('native gateway startup failed')
            access = read_receipt(run / 'http-access.json')
            environment = environment_for(client, access['token'])
            command = configure(setup('codex', Path(plan['codex']), plan['model'], root), access['base_url'])
            index = command.index('--disable')
            if command[index + 1] != 'shell_tool':
                raise RuntimeError('installed client shell-tool setting changed')
            del command[index:index + 2]
            command[command.index('--sandbox') + 1] = 'workspace-write'
            command[-1] = plan['prompt']
            remaining = plan['wall_seconds'] - (time.monotonic() - started)
            if remaining <= 0:
                raise TimeoutError('registered wall clock exhausted before client start')
            result = capture(command, root, environment, remaining)
            (base / 'client.stdout').write_bytes(result.stdout)
            (base / 'client.stderr').write_bytes(result.stderr)
            parsed = events(result.stdout)
            grade = assess('codex', parsed, marker=plan['expected'])
            budget = read_receipt(run / 'inference/budget.json')
            report['usage'] = {name: budget[name] for name in ('requests', 'tokens', 'estimated')}
            report['client_exit'] = result.returncode
            report['event_types'] = [row.get('type') for row in parsed][:32]
            report['grade'] = grade
            item_types = [row['item'].get('type') for row in parsed
                          if row.get('type') in ('item.started', 'item.updated', 'item.completed')
                          and isinstance(row.get('item'), dict)]
            report['item_types'] = item_types[:32]
            completed_tools = [row['item'] for row in parsed if row.get('type') == 'item.completed'
                and isinstance(row.get('item'), dict)
                and row['item'].get('type') in ('command_execution', 'file_change')]
            report['checks'] = {
                'client_completed': result.returncode == 0 and grade['completion_event_observed'] is True,
                'exact_reply': grade['marker_matched'] is True,
                'tool_result_delivered': bool(completed_tools),
                'exact_file': (root / plan['file']).is_file()
                    and (root / plan['file']).read_bytes() == plan['content'].encode(),
                'workspace_exact': sorted(p.name for p in root.iterdir()) == [plan['file']],
                'registered_requests': 0 < budget['requests'] <= plan['max_requests'],
                'registered_policy': budget['policy']['model'] == plan['model']
                    and budget['policy']['request_profile'] == 'codex-native-v1'
                    and budget['policy']['max_requests'] == plan['max_requests']
                    and budget['policy']['max_tokens'] == plan['max_tokens'],
                'attempted_routes': len(list((run / 'inference').glob('request-*.json'))) == budget['requests'],
                'client_has_no_parent_auth': not (client / 'home/.local/share/hrns-control/auth').exists(),
                'wall_budget': time.monotonic() - started <= plan['wall_seconds'],
            }
            report['passed'] = all(report['checks'].values())
        report['sources_unchanged'] = all(digest(ROOT / name) == expected
                                         for name, expected in plan['source_sha256'].items())
        report['passed'] = report['passed'] and report['sources_unchanged']
        report['status'] = 'passed' if report['passed'] else 'failed'
    except Exception as error:
        report['error_type'] = type(error).__name__
    finally:
        if gateway is not None:
            gateway.terminate()
            try:
                gateway.wait(timeout=10)
            except subprocess.TimeoutExpired:
                gateway.kill(); gateway.wait(timeout=5)
                report.update(status='failed', passed=False, forced_gateway_kill=True)
            gateway.stdout.close()
            report['gateway_capability_removed'] = not (base / 'gateway/http-access.json').exists()
            if not report['gateway_capability_removed']:
                report.update(status='failed', passed=False)
        if gateway_log is not None:
            gateway_log.close()
        report['wall_seconds'] = round(time.monotonic() - started, 3)
        output.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
