"""Frozen external multi-item workflow check; never fed back to the editor."""
import json
from pathlib import Path
import time
from container_worker import Docker, Workspace, run_child
from probe_workflow_dogfood import reply

ROOT = Path(__file__).resolve().parents[1]


def grade(source, images, directory):
    directory.mkdir(mode=0o700)
    seed = directory/'source'
    seed.mkdir(mode=0o700)
    (seed/'workflow.lua').write_text(source)
    report = dict(passed=False, cleanup_confirmed=False, real_model_requests=0,
                  scope='Withheld multi-item plan update and partial-return behavior; no general quality claim')
    workspace = None
    replies = [
        reply('plan', dict(items=[dict(id='alpha', description='External dependency remains unavailable',
              status='done', evidence='Independent frozen check completed alpha.') ])),
        reply('observe_workflow', {}),
        reply('finish', dict(status='partial', reason_code='heldout', summary='Alpha checked; beta remains.',
              handoff='Independent acceptance beta remains outstanding.', changed_paths=['workflow-observation.json'])),
    ]
    try:
        workspace = Workspace(Docker(), images['helper_image'], directory)
        workspace.seed(seed)
        def complete(body):
            if not replies:
                raise ValueError('unexpected held-out inference request')
            return replies.pop(0)
        def deny_execute(body):
            raise ValueError('held-out task forbids commands and validation requests')
        report['worker'] = run_child(workspace, images['worker']['image'],
            dict(version=1, id='workflow-holdout', invocation_id='one',
                 objective='Run frozen multi-item update check.', memory=['DOGFOOD_PARENT_MEMORY'],
                 capabilities=dict(write=True, exec=True)), complete, deadline=time.monotonic()+45,
            execute_callback=deny_execute,
            config_overrides=dict(max_requests=3, max_total_tokens=1000, max_subagents=0),
            harness=dict(bootstrap=(ROOT/'eval/fixtures/minimum_workflow_dogfood.lua').read_text(),
                         live_plugin='workflow.lua', validator='/hrns-validator/workflow-check'))
        workspace.export(directory/'submission')
        observed = json.loads((directory/'submission/workflow-observation.json').read_text())
        report['observation'] = observed
        result = report['worker']['transport']['task_result']
        report['passed'] = (not replies and result['status'] == 'partial'
            and result['usage']['requests'] == 3 and result['usage']['usage_complete']
            and report['worker']['transport']['exit_code'] == 0
            and report['worker']['transport']['executor_requests'] == 0
            and observed['memory_preserved'] and observed['budget']['requests_remaining'] == 1
            and observed['plan'] == [
                dict(id='alpha', description='External dependency remains unavailable', status='done',
                     evidence='Independent frozen check completed alpha.'),
                dict(id='beta', description='Independent acceptance remains outstanding', status='in_progress')])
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
        (directory/'report.json').write_text(json.dumps(report, indent=2)+'\n')
    return report
