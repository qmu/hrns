"""One registered ordinary Full TUI issue-fix run; Python is evaluation-only."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import time

from hard_tasks import fingerprint, materialize
from practice_tasks import practice_task
from receipt_io import read_receipt
from test_native_terminal import Terminal

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def hidden_test(root, task):
    tests = root / 'tests'
    tests.mkdir(exist_ok=True)
    destination = tests / 'hidden_hrns.rs'
    with destination.open('x') as stream:
        for index, (source, expected) in enumerate(task['cases']):
            stream.write(f'#[test]\nfn case_{index}() {{\n    assert_eq!(tally::run('
                         f'{json.dumps(source, ensure_ascii=False)}), '
                         f'{json.dumps(expected, ensure_ascii=False)});\n}}\n')


def grade(root, task, cargo, base):
    hidden_test(root, task)
    environment = {
        'PATH': f'{Path(cargo).parent}:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin',
        'HOME': str(base),
        'CARGO_HOME': str(base / 'cargo-home'),
        'RUSTUP_HOME': str(Path.home() / '.rustup'),
        'CARGO_TARGET_DIR': str(base / 'target'),
    }
    result = subprocess.run([cargo, 'test', '--offline', '-q'], cwd=root,
                            env=environment, capture_output=True, timeout=90)
    return {'pass': result.returncode == 0, 'exit_code': result.returncode,
            'stdout_tail': result.stdout.decode('utf-8', 'replace')[-1200:],
            'stderr_tail': result.stderr.decode('utf-8', 'replace')[-1200:]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--preflight', action='store_true')
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    if plan['kind'] != 'full_tui_practice_issue_fix_v1' or plan['attempts'] != 1:
        parser.error('invalid registered condition')
    task = practice_task(plan['task'])
    if task['id'] != 'practice-tally-issue-fix' or fingerprint(task) != plan['task_sha256']:
        parser.error('task changed after registration')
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
    base = Path(tempfile.mkdtemp(prefix='full-practice-', dir='/tmp')).resolve()
    base.chmod(0o700)
    report = {'kind': plan['kind'], 'status': 'failed', 'passed': False,
              'preflight': args.preflight, 'plan_sha256': digest(args.plan),
              'protected_directory': str(base), 'limitations': plan['limitations']}
    terminal = None
    try:
        cargo = str(Path(plan['cargo']))
        if digest(cargo) != plan['cargo_sha256']:
            raise ValueError('cargo executable changed')
        if args.preflight:
            observations = {}
            for variant in ('initial', 'reference', 'duration-only', 'report-only'):
                workspace = base / variant
                materialize(task, workspace, variant=variant)
                observations[variant] = grade(workspace, task, cargo, base / variant)
            report['grader_controls'] = observations
            workspace = base / 'tui-control'
            materialize(task, workspace)
            fixture = base / 'fixture.json'
            fixture.write_text(json.dumps([{'role': 'assistant', 'content': 'DRY_RUN_DONE'}]))
            terminal = Terminal(workspace, fixture, binary=plan['binary'], home=base,
                                path=f'{Path(cargo).parent}:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin')
            terminal.wait('hrns Full', seconds=10)
            terminal.send(plan['prompt'] + '\r')
            terminal.wait('終了 0', seconds=20)
            terminal.send('/quit\r')
            exited = terminal.finish()
            events = [json.loads(line) for line in (workspace / '.hrns/main.jsonl').read_text().splitlines()]
            report['tui_control'] = {'exit_zero': exited == 0,
                'restored': json.loads(terminal.restored.read_text()) is True,
                'prompt_once': sum(event.get('type') == 'user' and event.get('text') == plan['prompt']
                                   for event in events) == 1,
                'fixed_reply': any(event.get('type') == 'done' and event.get('text') == 'DRY_RUN_DONE'
                                   for event in events)}
            terminal.close()
            terminal = None
            report['passed'] = (not observations['initial']['pass']
                                and observations['reference']['pass']
                                and not observations['duration-only']['pass']
                                and not observations['report-only']['pass']
                                and all(report['tui_control'].values()))
        else:
            workspace = base / 'workspace'
            materialize(task, workspace)
            config = base / 'policy.json'
            config.write_text(json.dumps({'model': plan['model'],
                'max_requests': plan['max_requests'], 'max_total_tokens': plan['max_tokens'],
                'max_retries': 0,
                'model_options': {'reasoning_effort': plan['effort'], 'verbosity': 'low'}}))
            config.chmod(0o600)
            path = f'{Path(cargo).parent}:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin'
            terminal = Terminal(workspace, None, ('--config', str(config)),
                                binary=plan['binary'], home=Path.home(), path=path)
            terminal.wait('hrns Full', seconds=10)
            terminal.send(plan['prompt'] + '\r')
            terminal.wait('終了', seconds=plan['wall_seconds'])
            terminal.send('/quit\r')
            report['terminal_exit'] = terminal.finish()
            (base / 'terminal.bytes').write_bytes(terminal.data)
            broker_dirs = list(base.glob('hrns-terminal-*'))
            report['broker_count'] = len(broker_dirs)
            budget = read_receipt(broker_dirs[0] / 'broker/budget.json') if len(broker_dirs) == 1 else None
            if budget is not None:
                report['usage'] = {name: budget[name] for name in ('requests', 'tokens', 'estimated')}
            events = [json.loads(line) for line in (workspace / '.hrns/main.jsonl').read_text().splitlines()]
            tools = [event.get('name') for event in events if event.get('type') == 'tool_start']
            report['observed_tools'] = tools[:64]
            report['final_reply'] = next((event['text'][:2048] for event in reversed(events)
                                          if event.get('type') == 'done'), None)
            report['grading'] = grade(workspace, task, cargo, base)
            report['checks'] = {
                'ordinary_tui_exited': report['terminal_exit'] == 0,
                'terminal_restored': json.loads(terminal.restored.read_text()) is True,
                'one_automatic_broker': len(broker_dirs) == 1,
                'registered_budget': budget is not None and 0 < budget['requests'] <= plan['max_requests']
                    and budget['tokens'] <= plan['max_tokens'] and budget['policy']['model'] == plan['model'],
                'used_code_tools': bool(tools),
                'hidden_grader': report['grading']['pass'],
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
        report['error'] = str(error)[:300]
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
