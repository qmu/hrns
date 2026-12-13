"""Fixed offline pairs: identical worker/tool requests with and without tracing."""
import argparse
import hashlib
import json
from pathlib import Path
import time

from container_worker import Docker, Workspace, run_child
from source_read_sidecar import SourceReadGroup
from probe_workflow_dogfood import reply, ROOT
from run_child_development import digest

FILES = {'input.txt': 'abcdefghij', 'lib.rs': 'pub fn answer() -> u32 { 42 }\n'}
COMMANDS = {
    'node': ['node', '-e', "const f=require('fs');if(f.readFileSync('input.txt','utf8')!=='abcdefghij')throw Error('input');console.log('checked')"],
    'rust_metadata': ['/bin/busybox', 'sh', '-c',
                      "rustc --crate-type=lib --emit=metadata /workspace/lib.rs -o /tmp/hrns-check.rmeta && printf 'checked\\n'"],
}
ORDER = [('baseline', 'observed'), ('observed', 'baseline'), ('baseline', 'observed')]


def exercise(plan, directory, workload, variant):
    directory.mkdir(mode=0o700)
    source = directory/'source'; source.mkdir()
    for name, content in FILES.items():
        (source/name).write_text(content)
    row = dict(workload=workload, variant=variant, passed=False, workspace_cleanup_confirmed=False,
               request_sha256=[], delivered_read=False, delivered_command=False)
    workspace = None
    started = time.monotonic()
    deadline = started+45
    responses = [reply('read', {'path': 'input.txt'}), reply('exec', {'argv': COMMANDS[workload]}),
                 reply('finish', dict(status='completed', reason_code='offline', summary='Observed the fixed read and command.',
                                      handoff='', changed_paths=[]))]
    try:
        workspace = Workspace(Docker(plan['docker']), plan['helper_image'], directory)
        workspace.seed(source)
        tool_image = plan['helper_image'] if workload == 'node' else plan['rust_image']

        def complete(body):
            row['request_sha256'].append(hashlib.sha256(json.dumps(body, sort_keys=True, separators=(',', ':')).encode()).hexdigest())
            for item in body.get('input', []):
                if item.get('type') == 'function_call_output':
                    if item.get('call_id') == 'read':
                        row['delivered_read'] |= item.get('output') == '1: abcdefghij'
                    if item.get('call_id') == 'exec':
                        text = item.get('output', '')
                        row['delivered_command'] |= (text.startswith('exit_code=0 timed_out=false truncated=false\n')
                                                     and '\nstdout:\nchecked\n' in text)
            if not responses:
                raise ValueError('unexpected additional request')
            return responses.pop(0)

        task = dict(version=1, id='read-overhead', invocation_id='one', objective='Read input.txt and verify with the fixed command.',
                    memory=['Offline fixed workload; no real model decision.'], capabilities=dict(write=True, exec=True))
        session = time.monotonic()
        if variant == 'observed':
            group = SourceReadGroup(workspace, plan['worker_image'], plan['tracer'], plan['gate'], deadline, tool_image=tool_image)
            row['worker'] = group.run(task, complete)
            row['session_seconds'] = time.monotonic()-session
            row['observations'] = group.entries
            row['facts'] = group.facts()
        else:
            row['worker'] = run_child(workspace, plan['worker_image'], task, complete, deadline=deadline,
                execute_callback=lambda body: workspace.tool(body, tool_image, deadline=deadline))
            row['session_seconds'] = time.monotonic()-session
        workspace.export(directory/'submission')
        result = row['worker']['transport']['task_result']
        usage = result['usage']
        checks = dict(clean_worker=row['worker']['cleanup_confirmed'] and row['worker']['transport']['exit_code'] == 0,
                      completed=result['status'] == 'completed', exact_requests=not responses and len(row['request_sha256']) == 3,
                      delivered_read=row['delivered_read'], delivered_command=row['delivered_command'],
                      known_usage=usage['requests'] == 3 and usage['tokens'] == 3 and usage['usage_complete']
                          and not usage['estimated'] and not usage['unaccounted_requests'],
                      source_unchanged=all((directory/'submission'/name).read_text() == text for name, text in FILES.items()))
        if variant == 'observed':
            checks['complete_read_observation'] = row['facts']['read_audit_complete']
            checks['all_commands_observed'] = [e['role'] for e in row['observations']] == ['worker', 'tool']
            checks['resource_reports'] = all(e['result'].get('source_read_audit', {}).get('report', {})
                .get('observer_resources', {}).get('complete') is True for e in row['observations'])
        row['checks'] = checks
        row['passed'] = all(checks.values())
    except Exception as error:
        row.update(error_type=type(error).__name__, error=str(error))
    finally:
        if workspace is not None:
            try: workspace.close(); row['workspace_cleanup_confirmed'] = workspace.closed
            except Exception as error: row['cleanup_error_type'] = type(error).__name__
        row['total_seconds'] = time.monotonic()-started
        row['passed'] = row['passed'] and row['workspace_cleanup_confirmed']
        (directory/'report.json').write_text(json.dumps(row, indent=2)+'\n')
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists(): parser.error('exclusive output required')
    plan = json.loads(args.plan.read_text())
    for name, expected in plan['source_sha256'].items():
        if digest(ROOT/name) != expected: parser.error('registered source differs: '+name)
    for key in ('tracer', 'gate'):
        if digest(plan[key]) != plan[key+'_sha256']: parser.error('registered binary differs: '+key)
    if plan['pair_orders'] != [list(x) for x in ORDER] or plan['workloads'] != list(COMMANDS):
        parser.error('fixed experiment differs')
    directory = Path(plan['run_directory']); directory.mkdir(mode=0o700)
    report = dict(kind='offline_source_read_overhead_pairs_v1', passed=False, real_model_requests=0,
                  plan_sha256=digest(args.plan), protected_directory=str(directory), pairs=[])
    for workload in COMMANDS:
        for i, order in enumerate(ORDER):
            pair = dict(workload=workload, index=i, order=list(order), rows=[])
            report['pairs'].append(pair)
            for variant in order:
                row = exercise(plan, directory/f'{workload}-{i}-{variant}', workload, variant)
                pair['rows'].append(row)
                args.output.write_text(json.dumps(report, indent=2)+'\n')
                if not row['passed']: return 1
            by_variant = {r['variant']: r for r in pair['rows']}
            a, b = by_variant['baseline'], by_variant['observed']
            pair['identical_upstream_requests'] = a['request_sha256'] == b['request_sha256']
            pair['session_added_seconds'] = b['session_seconds']-a['session_seconds']
            pair['session_ratio'] = b['session_seconds']/a['session_seconds']
            pair['passed'] = pair['identical_upstream_requests']
            args.output.write_text(json.dumps(report, indent=2)+'\n')
            if not pair['passed']: return 1
    report['passed'] = len(report['pairs']) == 6 and all(p['passed'] for p in report['pairs'])
    args.output.write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps({'passed': report['passed'], 'pairs': len(report['pairs']), 'real_model_requests': 0}))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
