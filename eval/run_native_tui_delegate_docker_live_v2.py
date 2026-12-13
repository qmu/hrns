"""One preregistered real-model Full TUI scoped Docker delegation."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

from receipt_io import read_receipt
from run_hrns_selfhost_tui import wait_for_saved_done
from test_native_terminal import Terminal


ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def tui_pid(terminal):
    processes = subprocess.check_output(['ps', '-axo', 'pid=,ppid=,command='], text=True)
    for line in processes.splitlines():
        parts = line.strip().split(None, 2)
        if len(parts) == 3 and parts[0].isdigit() and parts[1].isdigit():
            if (int(parts[1]) == terminal.process.pid and 'hrns' in parts[2]
                    and '--root' in parts[2]):
                return int(parts[0])
    raise RuntimeError('ordinary TUI child process not found')


def broker_budget_path(terminal, base):
    pid = tui_pid(terminal)
    paths = [path for directory in (base, Path('/tmp'))
             for path in directory.glob(f'hrns-terminal-{pid}-*/broker/budget.json')]
    if len(paths) != 1:
        raise RuntimeError(f'expected one native broker for TUI pid {pid}; found {len(paths)}')
    return paths[0]


def grade(root, plan):
    journal = root / '.hrns/main.jsonl'
    rows = [json.loads(line) for line in journal.read_text().splitlines()] if journal.exists() else []
    starts = [row.get('name') for row in rows if row.get('type') == 'tool_start']
    results = []
    for row in rows:
        if row.get('type') == 'tool_end' and row.get('name') == 'delegate_docker' and not row.get('is_error'):
            try:
                results.append(json.loads(row['result']))
            except (ValueError, KeyError, TypeError):
                pass
    child = results[-1] if results else {}
    artifacts = child.get('artifacts', [])
    receipts = child.get('executor_receipts', [])
    finals = [row for row in rows if row.get('type') == 'done']
    answer = finals[-1] if finals else {}
    output = root / plan['output_file']
    return {
        'input_unchanged': (root / plan['input_file']).read_bytes() == plan['input_bytes'].encode(),
        'exact_output': output.is_file() and output.read_bytes() == plan['expected_bytes'].encode(),
        'selected_docker_tool': 'delegate_docker' in starts and len(results) == 1,
        'scoped_child_completed': child.get('workspace_scope') == 'declared_files_docker_exec'
            and child.get('result', {}).get('status') == 'completed',
        'declared_publication': child.get('artifacts_complete') is True
            and len(artifacts) == 1 and artifacts[0].get('path') == plan['output_file'],
        'docker_command_confirmed': any(receipt.get('surface') == 'command'
            and receipt.get('exit_code') == 0 and receipt.get('cleanup_confirmed') is True
            and receipt.get('network') == 'none' for receipt in receipts),
        'parent_read_output': 'read' in starts,
        'durable_completed_answer': answer.get('status', 'completed') == 'completed'
            and plan['expected_bytes'].strip() in answer.get('text', ''),
    }, starts[:32]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', required=True, type=Path)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    if plan['kind'] != 'native_full_tui_scoped_docker_live_v2' or plan['attempts'] != 1:
        parser.error('invalid registered plan')
    for name, expected in plan['source_sha256'].items():
        if digest(ROOT / name) != expected:
            parser.error('frozen source changed: ' + name)
    if digest(plan['binary']) != plan['binary_sha256']:
        parser.error('frozen binary changed')
    if subprocess.check_output(['docker', 'image', 'inspect', plan['image'], '--format', '{{.Id}}'],
                               text=True).strip() != plan['image']:
        parser.error('configured immutable image is unavailable')
    relative = args.plan.resolve().relative_to(ROOT)
    upstream = subprocess.check_output(['git', 'show', '@{upstream}:' + str(relative)], cwd=ROOT)
    if upstream != args.plan.read_bytes():
        parser.error('plan must match pushed upstream bytes')
    report_path = ROOT / plan['evidence']
    with report_path.open('x') as stream:
        json.dump({'status': 'running'}, stream)
    base = Path(tempfile.mkdtemp(prefix='hrns-tui-docker-live-', dir='/tmp')).resolve()
    base.chmod(0o700)
    report = {'kind': plan['kind'], 'status': 'failed', 'passed': False,
              'plan_sha256': digest(args.plan), 'protected_directory': str(base)}
    started = time.monotonic()
    terminal = None
    try:
        root = base / 'workspace'; root.mkdir(mode=0o700)
        (root / plan['input_file']).write_bytes(plan['input_bytes'].encode())
        config = base / 'config.json'
        config.write_text(json.dumps({'model': plan['model'], 'max_requests': plan['max_requests'],
            'max_total_tokens': plan['max_tokens'], 'max_retries': 0,
            'model_options': {'reasoning_effort': plan['effort'], 'verbosity': 'low'},
            'docker': {'program': plan['docker_program'], 'images': [plan['image']]}}))
        config.chmod(0o600)
        terminal = Terminal(root, None, ('--config', str(config)), binary=plan['binary'],
                            home=Path.home(), temp_dir=base)
        terminal.wait('hrns Full', seconds=15)
        terminal.wait('child commands via Docker', seconds=15)
        budget_path = broker_budget_path(terminal, base)
        terminal.send(plan['prompt'] + '\r')
        final = wait_for_saved_done(terminal, root, plan['wall_seconds'])
        final_status = final.get('status', 'completed')
        visible = {'completed':'終了 0', 'partial':'一部完了', 'blocked':'作業保留',
                   'failed':'作業失敗'}.get(final_status)
        if visible:
            terminal.wait(visible, seconds=15)
        receipt = read_receipt(budget_path)
        (base / 'broker-budget.json').write_bytes(budget_path.read_bytes())
        terminal.send('/quit\r')
        report['terminal_exit'] = terminal.finish()
        (base / 'terminal.bytes').write_bytes(terminal.data)
        report['terminal_restored'] = json.loads(terminal.restored.read_text()) is True
        report['broker_count'] = 1
        report['usage'] = {key: receipt.get(key) for key in ('requests', 'tokens', 'estimated')}
        checks, tools = grade(root, plan)
        report['observed_tools'] = tools
        report['durable_final_status'] = final_status
        report['checks'] = {**checks,
            'ordinary_tui_exited': report['terminal_exit'] == 0,
            'terminal_restored': report['terminal_restored'],
            'single_native_broker': True,
            'bounded_usage': 0 < report.get('usage', {}).get('requests', 0) <= plan['max_requests']
                and report.get('usage', {}).get('estimated') is False,
            'no_approval_wait': '承認待ち'.encode() not in terminal.data,
            'wall_budget': time.monotonic() - started <= plan['wall_seconds'],
        }
        report['passed'] = all(report['checks'].values())
        report['status'] = 'passed' if report['passed'] else 'failed'
    except Exception as error:
        report['error'] = f'{type(error).__name__}: {error}'[:1500]
        if terminal is not None:
            (base / 'terminal.bytes').write_bytes(terminal.data)
    finally:
        if terminal is not None:
            terminal.close()
        report['elapsed_seconds'] = round(time.monotonic() - started, 3)
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
