"""Offline end-to-end Minimum dogfood transport control, no model inference."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
import time
from container_worker import Docker, Workspace, run_child

ROOT = Path(__file__).resolve().parents[1]
EXEMPTION = ('  if host.task_mode and (state.depth or 0) == 0 and type(outcome) == "table"\n'
             '    and (outcome.status == "partial" or outcome.status == "blocked"\n'
             '      or outcome.status == "failed" or outcome.status == "cancelled") then return end\n')


def reply(name, arguments):
    return dict(status='completed', output=[dict(type='function_call', namespace='hrns', name=name,
        call_id=name, arguments=json.dumps(arguments))], usage=dict(total_tokens=1))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--images', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('new output path required')
    images = json.loads(args.images.read_text())
    good = (ROOT/'lua/workflow.lua').read_text()
    if good.count(EXEMPTION) != 1:
        raise ValueError('unexpected baseline workflow')
    bootstrap = (ROOT/'eval/fixtures/minimum_workflow_dogfood.lua').read_text()
    directory = Path(tempfile.mkdtemp(prefix='hrns-workflow-dogfood-', dir='/tmp')).resolve()
    source = directory/'source'
    source.mkdir(mode=0o700)
    (source/'workflow.lua').write_text(good.replace(EXEMPTION, ''))
    workspace = None
    report = dict(kind='offline_minimum_workflow_dogfood_transport_v1', passed=False,
                  real_model_requests=0, images=images, protected_directory=str(directory),
                  cleanup_confirmed=False, validator_receipts=[], revision_notice_seen=False)
    approved = None
    requests = 0
    deadline = time.monotonic()+90
    try:
        workspace = Workspace(Docker(), images['helper_image'], directory)
        workspace.seed(source)

        def execute(body):
            nonlocal approved
            if len(body.get('argv', [])) != 2 or body['argv'][0] != '/hrns-validator/workflow-check':
                raise ValueError('only fixed workflow validator execution allowed')
            result = workspace.tool(body, images['validator_image'], deadline=deadline)
            receipt = json.loads(result['stdout'])
            report['validator_receipts'].append(receipt)
            if result['cleanup_confirmed'] and receipt['accepted']:
                approved = receipt['id']
            return result

        def complete(body):
            nonlocal requests
            requests += 1
            text = json.dumps(body)
            if 'Live harness change: initial -> ' in text and 'validated activation' in text:
                report['revision_notice_seen'] = True
            if requests == 1:
                return reply('write', dict(path='workflow.lua', content=good))
            if requests == 2:
                return reply('check_candidate', dict(path='workflow.lua'))
            if requests == 3 and approved:
                return reply('activate_candidate', dict(id=approved))
            if requests == 4:
                return reply('observe_workflow', {})
            if requests == 5:
                return reply('finish', dict(status='partial', reason_code='offline_workflow_repaired',
                    summary='Fixed workflow and observed active version.', handoff='Original pending work remains.',
                    changed_paths=['workflow.lua', 'workflow-observation.json']))
            raise ValueError('unexpected synthetic model request')

        task = dict(version=1, id='minimum-workflow-dogfood', invocation_id='one',
                    objective='Repair workflow without resetting selected memory or pending work.',
                    memory=['DOGFOOD_PARENT_MEMORY'], capabilities=dict(write=True, exec=True))
        report['worker'] = run_child(workspace, images['worker']['image'], task, complete,
            deadline=deadline, execute_callback=execute,
            config_overrides=dict(max_requests=5, max_total_tokens=1000, max_subagents=0),
            harness=dict(bootstrap=bootstrap, live_plugin='workflow.lua', validator='/hrns-validator/workflow-check'))
        workspace.export(directory/'submission')
        observation = json.loads((directory/'submission/workflow-observation.json').read_text())
        report['observation'] = observation
        result = report['worker']['transport']['task_result']
        report['passed'] = (requests == 5 and result['status'] == 'partial'
            and result['usage']['requests'] == 5 and result['usage']['tokens'] == 5
            and result['usage']['usage_complete'] and report['worker']['cleanup_confirmed']
            and report['revision_notice_seen'] and len(report['validator_receipts']) == 1
            and observation['live']['active'] == approved and observation['live']['epoch'] == 1
            and observation['memory_preserved'] and observation['budget']['requests_remaining'] == 1
            and [(p['id'], p['status']) for p in observation['plan']] == [('alpha', 'pending'), ('beta', 'in_progress')]
            and (directory/'submission/workflow.lua').read_text() == good
            and not (directory/'submission/.hrns').exists())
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
        report['synthetic_requests'] = requests
        report['source_sha256'] = {p: hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in [
            'eval/container_worker.py', 'eval/fixtures/minimum_workflow_dogfood.lua',
            'eval/probe_workflow_dogfood.py', 'examples/workflow-validator.js', 'lua/workflow.lua']}
        args.output.write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(dict(passed=report['passed'], output=str(args.output), error_type=report.get('error_type'))))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
