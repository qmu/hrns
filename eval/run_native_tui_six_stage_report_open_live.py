"""One distinct real-model six-stage trial with direct TUI report navigation.

Python is the evaluator only. Credentials stay in the native parent policy.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import select
import subprocess
import tempfile
import time
from unittest import mock
from urllib.parse import quote

from native_mountless_duckdb_grade import remote_database_verifier
from receipt_io import read_receipt
from run_native_pipeline import audited, grade, setup, stop_tui_owner
from test_native_terminal import Terminal

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def events(root):
    path = root / '.hrns/main.jsonl'
    if not path.exists():
        return []
    rows = []
    for line in path.read_text().splitlines():
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows


def expected_model_routes(specification, report):
    """Expand the declared model for each independently receipted child request."""
    declared = specification['steps']
    actual = report['steps']
    if len(declared) != len(actual):
        raise ValueError('step count differs from frozen specification')
    if any(spec['id'] != step['id'] for spec, step in zip(declared, actual)):
        raise ValueError('step order differs from frozen specification')
    counts = [step['model_receipt']['requests'] for step in actual]
    if any(type(count) is not int or count <= 0 for count in counts):
        raise ValueError('invalid child model request count')
    return [spec['model'] for spec, count in zip(declared, counts) for _ in range(count)]


def await_result(terminal, root, queue, job_id, seconds):
    deadline = time.monotonic() + seconds
    record = queue / '.hrns/queue.record'
    while time.monotonic() < deadline:
        rows = events(root)
        state = json.loads(record.read_text()) if record.exists() else {}
        job = next((item for item in state.get('jobs', []) if item.get('id') == job_id), None)
        if job and job['status'] in ('returned', 'failed', 'unknown', 'cancelled') \
                and sum(row.get('type') == 'done' for row in rows) >= 2:
            return job, rows
        if terminal.process.poll() is not None:
            raise RuntimeError('ordinary Full TUI exited before durable job and follow-up finals')
        if select.select([terminal.master], [], [], .1)[0]:
            terminal.data += os.read(terminal.master, 65536)
    raise TimeoutError('no durable queue result and two TUI finals before wall bound')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', required=True, type=Path)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    if plan['kind'] != 'native_full_tui_six_stage_report_open_live_v1' or plan['attempts'] != 1:
        parser.error('invalid registered plan')
    for name, expected in plan['source_sha256'].items():
        if digest(ROOT / name) != expected:
            parser.error('frozen source changed: ' + name)
    if digest(plan['binary']) != plan['binary_sha256']:
        parser.error('frozen binary changed')
    relative = args.plan.resolve().relative_to(ROOT)
    if subprocess.check_output(['git', 'show', '@{upstream}:' + str(relative)], cwd=ROOT) != args.plan.read_bytes():
        parser.error('plan must match pushed upstream bytes')
    output = ROOT / plan['evidence']
    with output.open('x') as stream:
        json.dump({'status': 'running', 'plan_sha256': digest(args.plan)}, stream)
    base = Path(tempfile.mkdtemp(prefix='hrns-tui-six-live-', dir='/tmp')).resolve()
    base.chmod(0o700)
    result = {'kind': plan['kind'], 'status': 'failed', 'plan_sha256': digest(args.plan),
              'protected_directory': str(base), 'limitations': plan['limitations']}
    terminal = site = store = None
    owner_pid = None
    started = time.monotonic()
    try:
        root, site, store, values, _ = setup(base, plan)
        audited(site)
        audited(store)
        frozen = {name: digest(root / name) for name in ['pipeline.json', 'broker.lua', *plan['text_inputs']]}
        queue = Path.home() / '.hrns' / 'queues' / hashlib.sha256(str(root.resolve()).encode()).hexdigest()
        config = {**plan['worker_config'], 'secret_broker': str(base / 'actions.json'),
                  'docker': {'program': plan['docker'], 'images': [plan['image']]}}
        config_path = base / 'worker.json'
        config_path.write_text(json.dumps(config))
        config_path.chmod(0o600)
        terminal = Terminal(root, None, ('--config', str(config_path)),
                            binary=plan['binary'], home=Path.home(),
                            path=f"{Path.home() / '.cargo/bin'}:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin")
        terminal.wait('hrns Full', seconds=15)
        processes = subprocess.check_output(['ps', '-axo', 'pid=,command='], text=True, timeout=3)
        result['idle_parent_absent'] = not any(f'--daemon {queue}' in line and 'hrns' in line
                                               for line in processes.splitlines())
        if not result['idle_parent_absent']:
            raise RuntimeError('native parent started before the first queue tool call')
        terminal.send('\x1b[200~' + plan['prompt'] + '\x1b[201~\r')
        job, rows = await_result(terminal, root, queue, plan['job_id'], plan['wall_seconds'])
        owner_pid = job.get('owner_pid')
        report_paths = job.get('pipeline_reports', [])
        detail_start = len(terminal.data)
        terminal.send(f"/job {plan['job_id']}\r")
        terminal.wait(f"ジョブ {plan['job_id']}", start=detail_start, seconds=8)
        terminal.wait('パイプラインレポート:', start=detail_start, seconds=8)
        result['local_job_detail_report_paths'] = [path for path in report_paths
                                                   if f'/open {path}'.encode() in terminal.data[detail_start:]]
        if len(report_paths) != 1:
            raise RuntimeError(f'exactly one pipeline report required for local navigation: {report_paths}')
        open_start = len(terminal.data)
        terminal.send('o')
        terminal.wait('ファイル ' + report_paths[0], start=open_start, seconds=8)
        detail_return_start = len(terminal.data)
        terminal.send('\x1b')
        terminal.wait(f"ジョブ {plan['job_id']}", start=detail_return_start, seconds=8)
        terminal.wait('Esc 一覧へ', start=detail_return_start, seconds=8)
        main_return_start = len(terminal.data)
        terminal.send('\x1b')
        terminal.wait('MESSAGE', start=main_return_start, seconds=8)
        result['local_job_detail_no_model_turn'] = len(events(root)) == len(rows)
        result['local_report_open_navigation'] = True
        terminal.send('/quit\r')
        result['terminal_exit'] = terminal.finish()
        result['terminal_restored'] = json.loads(terminal.restored.read_text()) is True
        result['job_status'] = job['status']
        result['pipeline_outcome'] = job.get('pipeline_outcome')
        result['pipeline_reports'] = job.get('pipeline_reports', [])
        result['final_replies'] = [row.get('text', '')[:1500] for row in rows if row.get('type') == 'done']
        result['foreground_tool_names'] = [row.get('name') for row in rows if row.get('type') == 'tool_start']
        result['automatic_followup'] = any(row.get('type') == 'user' and
            'Automatic hrns queue completion' in row.get('text', '') for row in rows)
        followup_index = next((index for index, row in enumerate(rows) if row.get('type') == 'user' and
            'Automatic hrns queue completion' in row.get('text', '')), len(rows))
        result['followup_tool_names'] = [row.get('name') for row in rows[followup_index + 1:]
                                         if row.get('type') == 'tool_start']
        session = job.get('session', 'missing')
        with mock.patch.object(subprocess, 'run', side_effect=remote_database_verifier(
                subprocess.run, plan['docker'], plan['image'])) as verifier:
            checks, details, pipeline = grade(root, base, plan, site, store, session=session)
        result['pipeline'] = pipeline
        result['grading_details'] = details
        checks['independent_mountless_database_verifier_used_once'] = verifier.call_count == 1
        checks['typed_queue_completed'] = job['status'] == 'returned' and job.get('pipeline_outcome') == 'completed' \
            and len(job.get('pipeline_reports', [])) == 1
        checks['local_job_detail_report_inspection'] = len(report_paths) == 1 \
            and result['local_job_detail_report_paths'] == report_paths \
            and result['local_job_detail_no_model_turn']
        checks['local_report_open_navigation'] = result['local_report_open_navigation']
        checks['foreground_queued_once'] = result['foreground_tool_names'].count('queue_pipeline') == 1 \
            and 'run_pipeline' not in result['foreground_tool_names']
        checks['idle_parent_absent'] = result['idle_parent_absent']
        checks['automatic_truthful_followup'] = result['automatic_followup'] \
            and len(result['final_replies']) == 2 \
            and any(word in result['final_replies'][-1].lower() for word in ('completed', '完了')) \
            and any(name in result['followup_tool_names'] for name in
                    ('read', 'reconcile_pipeline', 'queue_job_result'))
        checks['ordinary_tui_restored'] = result['terminal_exit'] == 0 and result['terminal_restored']
        checks['no_mandatory_approval_wait'] = not any(row.get('type') == 'approval_needed' for row in rows)
        checks['frozen_spec_and_plugins'] = all(digest(root / name) == old for name, old in frozen.items())
        checks['retained_source_deployed'] = bool(pipeline.get('steps')) and all(
            any(item['sha256'] == digest(root / path) for item in pipeline['steps'][index].get('plugins', []))
            for index, path in ((1, 'retained/extract.lua'), (2, 'retained/csv.lua')))
        receipts = sorted(base.glob('hrns-*/broker/budget.json'))
        result['usage'] = [{key: read_receipt(path).get(key) for key in ('requests', 'tokens', 'estimated')}
                           for path in receipts]
        result['total_requests'] = sum(item['requests'] or 0 for item in result['usage'])
        result['total_tokens'] = sum(item['tokens'] or 0 for item in result['usage'])
        try:
            daemon_broker = next(path.parent for path in receipts
                if path.parent.parent.name.startswith(f'hrns-terminal-{owner_pid}-'))
            requested = [read_receipt(path)['model'] for path in sorted(
                daemon_broker.glob('request-*.json'), key=lambda path: int(path.stem.split('-')[1]))]
            expected = expected_model_routes(plan['specification'], pipeline)
            checks['per_step_request_routes'] = requested == expected and len(pipeline['steps']) == 6
            result['daemon_requested_models'] = requested
        except (StopIteration, KeyError, TypeError, ValueError):
            checks['per_step_request_routes'] = False
        uploads = store.audit
        checks['no_duplicate_remote_uploads'] = (sum(method == 'PUT' and path ==
            '/s3/reports/2026-09.duckdb' for method, path in uploads) == 1 and
            sum(method == 'POST' and path.startswith('/drive/invoices/') for method, path in uploads) == 5)
        checks['bounded_measured_usage'] = (bool(result['usage']) and all(
            item['estimated'] is False for item in result['usage']) and
            0 < result['total_requests'] <= plan['max_total_requests'] and
            0 < result['total_tokens'] <= plan['max_total_tokens'])
        sensitive = [*values.values(), *site.state['sessions'], (base / 'certs/client.key').read_text()]
        sensitive += [quote(value, safe='') for value in sensitive]
        exposed = [path for path in root.rglob('*') if path.is_file()] + [base / 'terminal.bytes']
        (base / 'terminal.bytes').write_bytes(terminal.data)
        checks['no_secret_leak_in_retained_outputs'] = not any(
            value.encode() in path.read_bytes() for path in exposed for value in sensitive)
        result['http_audit'] = {'portal': site.audit, 'storage': store.audit}
        result['checks'] = checks
        result['passed'] = all(checks.values())
        result['status'] = 'completed'
    except Exception as error:
        result['error'] = f'{type(error).__name__}: {error}'[:1500]
    finally:
        if owner_pid is not None:
            try:
                stop_tui_owner(plan['binary'], queue, owner_pid)
            except (OSError, RuntimeError, subprocess.SubprocessError) as error:
                result['owner_cleanup_error'] = type(error).__name__
                result['passed'] = False
        if terminal is not None:
            terminal.close()
            (base / 'terminal.bytes').write_bytes(terminal.data)
            if terminal.restored.exists():
                result['terminal_restored'] = json.loads(terminal.restored.read_text()) is True
        for server in (site, store):
            if server is not None:
                server.shutdown()
                server.server_close()
        result['wall_seconds'] = round(time.monotonic() - started, 3)
        if result['wall_seconds'] > plan['wall_seconds']:
            result['passed'] = False
        output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'status': result['status'], 'passed': result.get('passed', False),
                      'checks': result.get('checks'), 'error': result.get('error'),
                      'requests': result.get('total_requests'), 'tokens': result.get('total_tokens')}))


if __name__ == '__main__':
    main()
