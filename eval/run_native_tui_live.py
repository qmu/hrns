"""One preregistered ordinary Full TUI edit/read conversation with real inference."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from receipt_io import read_receipt
from test_native_terminal import Terminal

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def session_checks(root, plan):
    session_file = root / '.hrns/main.jsonl'
    rows = [json.loads(line) for line in session_file.read_text().splitlines()] if session_file.exists() else []
    events = [row.get('event', row) for row in rows]
    tools = [event.get('name') for event in events if event.get('type') == 'tool_start']
    second_index = next((index for index, event in enumerate(events)
                         if event.get('text') == plan['second_prompt']), len(events))
    replies = [event['message']['content'] for event in events[second_index + 1:]
               if event.get('type') == 'assistant'
               and isinstance(event.get('message'), dict)
               and isinstance(event['message'].get('content'), str)]
    checks = {
        'exact_file': (root / plan['output_file']).is_file()
            and (root / plan['output_file']).read_bytes() == plan['expected'].encode(),
        'same_session_prompts': sum(e.get('text') == plan['first_prompt'] for e in events) == 1
            and sum(e.get('text') == plan['second_prompt'] for e in events) == 1,
        'native_write_and_read': 'write' in tools and 'read' in tools,
        'second_reply': bool(replies) and replies[-1].strip() == plan['expected'],
    }
    return checks, tools[:32]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--preflight', action='store_true')
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    if plan['kind'] != 'native_full_tui_real_edit_read_v1' or plan['attempts'] != 1:
        parser.error('invalid registered condition')
    for name, expected in plan['source_sha256'].items():
        if digest(ROOT / name) != expected:
            parser.error('frozen source changed: ' + name)
    if digest(plan['binary']) != plan['binary_sha256']:
        parser.error('frozen binary changed')
    if not args.preflight:
        relative = args.plan.resolve().relative_to(ROOT)
        upstream = subprocess.check_output(['git', 'show', '@{upstream}:' + str(relative)], cwd=ROOT)
        if upstream != args.plan.read_bytes():
            parser.error('plan must match pushed upstream bytes')
    output = ROOT / (plan['preflight_evidence'] if args.preflight else plan['evidence'])
    with output.open('x') as stream:
        json.dump({'status': 'running'}, stream)
    started = time.monotonic()
    base = Path(tempfile.mkdtemp(prefix='ht-', dir='/tmp')).resolve()
    base.chmod(0o700)
    report = {'kind': plan['kind'], 'status': 'failed', 'passed': False,
              'preflight': args.preflight, 'plan_sha256': digest(args.plan),
              'protected_directory': str(base), 'limitations': plan['limitations']}
    terminal = None
    try:
        if args.preflight:
            env = dict(os.environ, HRNS_TUI_BIN=plan['binary'],
                       PYTHONPATH=os.pathsep.join([str(ROOT / 'eval'), str(ROOT / 'eval/legacy_control')]))
            result = subprocess.run([sys.executable, '-m', 'unittest',
                                     'test_native_terminal', 'test_native_tui_live', '-v'],
                                    cwd=ROOT, env=env, capture_output=True, timeout=60)
            (base / 'preflight.stdout').write_bytes(result.stdout)
            (base / 'preflight.stderr').write_bytes(result.stderr)
            report.update(passed=result.returncode == 0, fixture_exit=result.returncode)
        else:
            root = base / 'workspace'; root.mkdir(mode=0o700)
            config = base / 'policy.json'
            config.write_text(json.dumps({'model': plan['model'],
                'max_requests': plan['max_requests'], 'max_total_tokens': plan['max_tokens'],
                'max_retries': 0, 'model_options': {'reasoning_effort': plan['effort'], 'verbosity': 'low'}}))
            config.chmod(0o600)
            terminal = Terminal(root, None, ('--config', str(config)),
                                binary=plan['binary'], home=Path.home())
            terminal.wait('hrns Full', seconds=10)
            terminal.send(plan['first_prompt'] + '\r')
            terminal.wait('終了 0', seconds=plan['wall_seconds'])
            second_start = len(terminal.data)
            terminal.send(plan['second_prompt'] + '\r')
            running = terminal.wait('実行中', start=second_start,
                                    seconds=max(1, plan['wall_seconds'] - (time.monotonic() - started)))
            terminal.wait('終了 0', start=running,
                          seconds=max(1, plan['wall_seconds'] - (time.monotonic() - started)))
            terminal.send('/quit\r')
            exit_code = terminal.finish()
            (base / 'terminal.bytes').write_bytes(terminal.data)
            report['terminal_exit'] = exit_code
            broker_dirs = list(base.glob('hrns-terminal-*'))
            report['broker_count'] = len(broker_dirs)
            budget = read_receipt(broker_dirs[0] / 'broker/budget.json') if len(broker_dirs) == 1 else None
            if budget is not None:
                report['usage'] = {name: budget[name] for name in ('requests', 'tokens', 'estimated')}
            measured, tools = session_checks(root, plan)
            report['observed_tools'] = tools
            report['checks'] = {
                'ordinary_tui_exited': exit_code == 0,
                'terminal_restored': json.loads(terminal.restored.read_text()) is True,
                **measured,
                'single_automatic_broker': len(broker_dirs) == 1,
                'registered_budget': budget is not None and 0 < budget['requests'] <= plan['max_requests']
                    and budget['policy']['model'] == plan['model']
                    and budget['policy']['max_requests'] == plan['max_requests']
                    and budget['policy']['max_tokens'] == plan['max_tokens'],
                'no_approval_wait': '承認待ち'.encode() not in terminal.data,
                'wall_budget': time.monotonic() - started <= plan['wall_seconds'],
            }
            report['passed'] = all(report['checks'].values())
        report['sources_unchanged'] = all(digest(ROOT / name) == expected
                                         for name, expected in plan['source_sha256'].items())
        report['passed'] = report['passed'] and report['sources_unchanged']
        report['status'] = 'passed' if report['passed'] else 'failed'
    except Exception as error:
        report['error_type'] = type(error).__name__
        if terminal is not None:
            (base / 'terminal.bytes').write_bytes(terminal.data)
    finally:
        if terminal is not None:
            terminal.close()
        report['wall_seconds'] = round(time.monotonic() - started, 3)
        output.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
