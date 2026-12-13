"""One preregistered, two-turn installed Codex CLI session through native gateway."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import select
import subprocess
import tempfile
import time

from baseline_probe import capture, events, setup
from native_client_config import environment_for
from receipt_io import read_receipt
from run_native_codex_code import configure

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def tool_items(rows):
    return [row['item'] for row in rows if row.get('type') == 'item.completed'
            and isinstance(row.get('item'), dict)
            and row['item'].get('type') in ('command_execution', 'file_change')]


def last_message(rows):
    messages = [row['item'].get('text') for row in rows if row.get('type') == 'item.completed'
                and isinstance(row.get('item'), dict) and row['item'].get('type') == 'agent_message']
    return messages[-1] if messages else None


def thread_id(rows):
    starts = [row.get('thread_id') for row in rows if row.get('type') == 'thread.started']
    return starts[0] if len(starts) == 1 and isinstance(starts[0], str) else None


def commands(codex, model, root, url, prompts):
    first = setup('codex', Path(codex), model, root)
    first.remove('--ephemeral')
    index = first.index('--disable')
    if first[index + 1] != 'shell_tool':
        raise RuntimeError('installed client shell-tool setting changed')
    del first[index:index + 2]
    first[first.index('--sandbox') + 1] = 'workspace-write'
    first = configure(first, url)
    first[-1] = prompts[0]
    second = first.copy()
    second.remove('--skip-git-repo-check')
    index = second.index('exec')
    second[index + 1:index + 1] = ['--skip-git-repo-check', 'resume', '--last']
    for flag in ('--sandbox', '--color'):
        index = second.index(flag)
        del second[index:index + 2]
    second[-1:-1] = ['-c', 'sandbox_mode="workspace-write"']
    second[-1] = prompts[1]
    return first, second


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--preflight', action='store_true')
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    if plan['kind'] != 'native_codex_multiturn_v1' or plan['attempts'] != 1:
        parser.error('invalid registered condition')
    for name, expected in plan['source_sha256'].items():
        if digest(ROOT / name) != expected:
            parser.error('frozen source changed: ' + name)
    for name in ('binary', 'codex'):
        if digest(plan[name]) != plan[name + '_sha256']:
            parser.error('frozen executable changed: ' + name)
    if not args.preflight:
        relative = args.plan.resolve().relative_to(ROOT)
        pushed = subprocess.check_output(['git', 'show', '@{upstream}:' + str(relative)], cwd=ROOT)
        if pushed != args.plan.read_bytes():
            parser.error('plan must match pushed upstream bytes')
    evidence = ROOT / (plan['preflight_evidence'] if args.preflight else plan['evidence'])
    with evidence.open('x') as stream:
        json.dump({'status': 'running'}, stream)
    started = time.monotonic()
    base = Path(tempfile.mkdtemp(prefix='hrns-codex-multiturn-', dir='/tmp')).resolve()
    base.chmod(0o700)
    report = {'kind': plan['kind'], 'status': 'failed', 'passed': False,
              'preflight': args.preflight, 'plan_sha256': digest(args.plan),
              'protected_directory': str(base), 'limitations': plan['limitations']}
    gateway = None
    gateway_log = None
    try:
        root = base / 'workspace'; root.mkdir(mode=0o700)
        client = base / 'client'; client.mkdir(mode=0o700)
        if args.preflight:
            first, second = commands(plan['codex'], plan['model'], root,
                                     'http://127.0.0.1:1/v1', plan['prompts'])
            report['checks'] = {'first_exec': first[first.index('exec') + 1] == '--ignore-user-config',
                                'second_resume': second[second.index('exec') + 1:second.index('exec') + 4] == ['--skip-git-repo-check', 'resume', '--last'],
                                'persistent_client': '--ephemeral' not in first and '--ephemeral' not in second,
                                'no_shell_disable': 'shell_tool' not in first and 'shell_tool' not in second}
            report['passed'] = all(report['checks'].values())
        else:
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
            first, second = commands(plan['codex'], plan['model'], root, access['base_url'], plan['prompts'])
            turns = []
            for index, command in enumerate((first, second), 1):
                if index == 2 and not turns[0]['completed']:
                    break
                remaining = plan['wall_seconds'] - (time.monotonic() - started)
                if remaining <= 0:
                    raise TimeoutError('registered wall clock exhausted')
                result = capture(command, root, environment, remaining)
                (base / f'client-{index}.stdout').write_bytes(result.stdout)
                (base / f'client-{index}.stderr').write_bytes(result.stderr)
                rows = events(result.stdout)
                turns.append({'exit': result.returncode, 'thread_id': thread_id(rows),
                              'completed': result.returncode == 0 and any(row.get('type') == 'turn.completed' for row in rows),
                              'last_message': last_message(rows), 'tools': len(tool_items(rows))})
            budget = read_receipt(run / 'inference/budget.json')
            report['turns'] = turns
            report['usage'] = {name: budget[name] for name in ('requests', 'tokens', 'estimated')}
            report['checks'] = {
                'two_completed_turns': len(turns) == 2 and all(turn['completed'] for turn in turns),
                'same_session': len(turns) == 2 and turns[0]['thread_id'] is not None
                    and turns[0]['thread_id'] == turns[1]['thread_id'],
                'tool_use_each_turn': len(turns) == 2 and all(turn['tools'] > 0 for turn in turns),
                'final_reply': len(turns) == 2 and turns[1]['last_message'] == plan['expected_final'],
                'exact_file': (root / plan['file']).is_file()
                    and (root / plan['file']).read_bytes() == plan['content'].encode(),
                'workspace_exact': sorted(p.name for p in root.iterdir()) == [plan['file']],
                'registered_requests': 0 < budget['requests'] <= plan['max_requests'],
                'registered_policy': budget['policy']['model'] == plan['model']
                    and budget['policy']['request_profile'] == 'codex-native-v1',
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
        evidence.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
