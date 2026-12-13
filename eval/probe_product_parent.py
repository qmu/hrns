"""Offline real product-parent/child observation control; no model inference."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
import time
from container_worker import Docker, Workspace, run_child
from probe_workflow_dogfood import reply, ROOT


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--images', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('new output required')
    images = json.loads(args.images.read_text())
    directory = Path(tempfile.mkdtemp(prefix='hrns-product-parent-control-', dir='/tmp')).resolve()
    source = directory/'source'
    source.mkdir(mode=0o700)
    (source/'finding.txt').write_text('Observed child diagnosis input.\n')
    observer = (ROOT/'eval/fixtures/product_parent_observer.lua').read_text()
    report = dict(kind='offline_product_parent_observer_control_v1', passed=False, real_model_requests=0,
                  images=images, protected_directory=str(directory), cleanup_confirmed=False,
                  root_requests=0, child_requests=0, selected_memory_observed=False)
    workspace = None
    try:
        workspace = Workspace(Docker(), images['helper_image'], directory)
        workspace.seed(source)
        def complete(body):
            payloads = []
            for item in body.get('input', []):
                if item.get('role') == 'user' and isinstance(item.get('content'), str):
                    try:
                        payloads.append(json.loads(item['content']))
                    except ValueError:
                        pass
            child = any(isinstance(p, dict) and p.get('objective') == 'CHILD_ONLY: inspect finding.txt and return partial.' for p in payloads)
            if child:
                report['child_requests'] += 1
                assert any(p.get('parent_memory') == ['CHILD_SELECTED_MEMORY'] for p in payloads if isinstance(p, dict))
                assert 'PRODUCT_PARENT_MEMORY' not in json.dumps(body), 'unselected parent memory leaked to child'
                report['selected_memory_observed'] = True
                if report['child_requests'] == 1:
                    return reply('read', dict(path='finding.txt'))
                if report['child_requests'] == 2:
                    return reply('finish', dict(status='partial', reason_code='diagnosis_only',
                        summary='Read finding.txt; diagnosis only.', handoff='Parent must verify acceptance.', changed_paths=[]))
                raise ValueError('unexpected child request')
            report['root_requests'] += 1
            assert any(p.get('parent_memory') == ['PRODUCT_PARENT_MEMORY'] for p in payloads if isinstance(p, dict))
            if report['root_requests'] == 1:
                return reply('delegate', dict(objective='CHILD_ONLY: inspect finding.txt and return partial.',
                    memory=['CHILD_SELECTED_MEMORY'], write=False, exec=False, max_requests=2, max_total_tokens=100))
            if report['root_requests'] == 2:
                returned = next(json.loads(i['output']) for i in body['input']
                    if i.get('type') == 'function_call_output' and i.get('call_id') == 'delegate')
                assert returned['cleanup_confirmed'] and returned['result']['status'] == 'partial'
                assert returned['model_receipt']['requests'] == 2
                return reply('finish', dict(status='partial', reason_code='child_observed',
                    summary='Observed real child partial; acceptance remains unverified.',
                    handoff='Verify acceptance before claiming completion.', changed_paths=[]))
            raise ValueError('unexpected root request')

        report['worker'] = run_child(workspace, images['worker']['image'],
            dict(version=1, id='product-parent-control', invocation_id='one', objective='Observe the real delegated diagnosis.',
                 memory=['PRODUCT_PARENT_MEMORY'], capabilities=dict(write=True, exec=False)), complete,
            deadline=time.monotonic()+45, config_overrides=dict(max_requests=4, max_total_tokens=1000, max_subagents=1),
            plugins=[observer])
        workspace.export(directory/'submission')
        observed = json.loads((directory/'submission/parent-observation.json').read_text())
        report['observation'] = observed
        result = report['worker']['transport']['task_result']
        delegation = observed['delegations'][0]
        report['passed'] = (report['root_requests'] == 2 and report['child_requests'] == 2
            and report['selected_memory_observed'] and observed['phase'] == 'done'
            and observed['parent_memory_preserved'] and observed['budget']['requests_remaining'] == 0
            and len(observed['delegations']) == 1 and delegation['task']['memory'] == ['CHILD_SELECTED_MEMORY']
            and delegation['returned']['result']['status'] == 'partial' and delegation['returned']['cleanup_confirmed']
            and result['status'] == 'partial' and result['usage']['requests'] == 4 and result['usage']['tokens'] == 4
            and result['usage']['usage_complete'] and report['worker']['cleanup_confirmed']
            and report['worker']['transport']['exit_code'] == 0 and not (directory/'submission/.hrns').exists())
    except Exception as error:
        report.update(error_type=type(error).__name__, error=str(error))
    finally:
        if workspace is not None:
            try:
                workspace.close()
                report['cleanup_confirmed'] = workspace.closed
            except Exception as error:
                report['cleanup_error_type'] = type(error).__name__
        report['passed'] = report['passed'] and report['cleanup_confirmed']
        report['source_sha256'] = {p: hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in [
            'eval/probe_product_parent.py', 'eval/fixtures/product_parent_observer.lua', 'eval/container_worker.py']}
        args.output.write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(dict(passed=report['passed'], error_type=report.get('error_type'))))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
