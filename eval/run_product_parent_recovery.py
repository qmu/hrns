"""One preregistered product-parent recovery run; checkpoint graded between children, never shown to the model."""
import argparse
import json
import os
from pathlib import Path
import time
from container_worker import Docker, Workspace, run_child
from hard_tasks import materialize, fingerprint
from hard_grader import grade_submission
from product_parent_case import payload_key
from product_parent_recovery import task, objective, MEMORY, scenario, SMOKE_EXPECTED
from recovery_assessment import assess_repair, functional_outcome
from probe_workflow_dogfood import ROOT
from run_child_development import NativeBridge, digest
from receipt_io import read_receipt
from model_evidence import model_completion_evidence
from route_evidence import attempted_route_evidence


def smoke_output_observed(output):
    if not isinstance(output, str) or output.split('\n', 1)[0] != 'exit_code=0 timed_out=false truncated=false':
        return False
    try:
        stdout = output.split('\nstdout:\n', 1)[1].split('\nstderr:\n', 1)[0]
        return json.loads(stdout) == SMOKE_EXPECTED
    except (ValueError, IndexError):
        return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('new output required; no task retry')
    plan = json.loads(args.plan.read_text())
    for name, expected in plan['source_sha256'].items():
        if digest(ROOT/name) != expected:
            parser.error('registered source changed: '+name)
    version = plan.get('task_version', 1)
    case = task(version)
    prompt = objective(version)
    if (fingerprint(case) != plan['task_sha256'] or digest(plan['native_controller']) != plan['native_controller_sha256']
            or plan['attempts'] != 1 or plan['max_requests'] != 20 or plan['token_threshold'] != 64000
            or plan['wall_seconds'] != 240):
        parser.error('registered subject or budget differs')
    os.umask(0o077)
    directory = Path(plan['run_directory'])
    directory.mkdir(mode=0o700)  # exclusive attempt marker
    materialize(case, directory/'source')
    report = dict(kind='live_product_parent_recovery_v1', passed=False, plan_sha256=digest(args.plan),
        protected_directory=str(directory), formal_comparison_eligible=False,
        controller_cleanup_confirmed=False, workspace_cleanup_confirmed=False, tool_executions=[])
    args.output.write_text(json.dumps(report, indent=2)+'\n')
    workspace = bridge = None
    payload_counts = {}
    root_exec_ids = set()
    delegate_calls, selections = {}, {}
    delegate_order = []
    checkpoint = dict(taken=False, between_children=None)
    root_verification = False
    started = time.monotonic()
    deadline = started+plan['wall_seconds']
    try:
        docker = Docker(plan['docker'])
        images = plan['images']
        workspace = Workspace(docker, images['helper_image'], directory)
        workspace.seed(directory/'source')
        bridge = NativeBridge(Path(plan['native_controller']), directory, plan['model'], 20, 64000, deadline)

        def complete(body):
            nonlocal root_verification
            found = set()
            for item in body.get('input', []):
                if item.get('role') == 'user' and isinstance(item.get('content'), str):
                    try:
                        value = json.loads(item['content'])
                        if isinstance(value, dict) and set(value) == {'objective', 'parent_memory'}:
                            found.add(payload_key(value['objective'], value['parent_memory']))
                    except (ValueError, TypeError):
                        pass
                if item.get('type') == 'function_call_output' and item.get('call_id') in root_exec_ids:
                    root_verification |= smoke_output_observed(item.get('output'))
                if item.get('type') == 'function_call_output' and item.get('call_id') in delegate_calls:
                    try:
                        returned = json.loads(item['output'])
                        if returned['cleanup_confirmed'] is True:
                            selections[returned['result']['invocation_id']] = delegate_calls[item['call_id']]
                    except (ValueError, TypeError, KeyError):
                        pass
            outputs = {item.get('call_id') for item in body.get('input', []) if item.get('type') == 'function_call_output'}
            if delegate_order and delegate_order[0] in outputs and not checkpoint['taken']:
                # Root is blocked here: the first child has exited and no later model action has run.
                checkpoint.update(taken=True, between_children=len(delegate_order) == 1)
                workspace.export(directory/'checkpoint')
                grading = grade_submission(case, directory/'checkpoint', dict(javascript=images['helper_image']),
                                           docker=plan['docker'])
                report['checkpoint_grading'] = grading
            for key in found:
                payload_counts[key] = payload_counts.get(key, 0)+1
            response = bridge.complete(body)
            if payload_key(prompt, MEMORY) in found:
                for item in response.get('output', []):
                    if item.get('type') == 'function_call' and item.get('name') in ('exec', 'hrns.exec'):
                        try:
                            argv = json.loads(item['arguments'])['argv']
                            if (len(argv) >= 3 and argv[0] in ('node', '/usr/local/bin/node') and argv[1] == '-e'
                                    and 'solution.cjs' in argv[2]):
                                root_exec_ids.add(item['call_id'])
                        except (ValueError, TypeError, KeyError):
                            pass
                    if item.get('type') == 'function_call' and item.get('name') in ('delegate', 'hrns.delegate'):
                        try:
                            choice = json.loads(item['arguments'])
                            delegate_order.append(item['call_id'])
                            delegate_calls[item['call_id']] = dict(objective_key=payload_key(choice['objective'], []),
                                include_previous_handoff=choice.get('include_previous_handoff', False))
                        except (ValueError, TypeError, KeyError):
                            pass
            return response

        def execute(body):
            entry = dict(cleanup_confirmed=False)
            report['tool_executions'].append(entry)
            result = workspace.tool(body, images['helper_image'], deadline=deadline)
            entry.update(result)
            return result

        report['worker'] = run_child(workspace, images['worker']['image'],
            dict(version=1, id=case['id'], invocation_id='parent-one', objective=prompt, memory=MEMORY,
                 capabilities=dict(write=True, exec=True)), complete, model=plan['model'], deadline=deadline,
            execute_callback=execute, config_overrides=dict(max_requests=20, max_total_tokens=64000, max_subagents=2),
            plugins=[(ROOT/'eval/fixtures/product_parent_observer.lua').read_text()])
        report['action_trace'] = bridge.action_trace
        report['last_provider_error_kind'] = bridge.last_error_kind
        bridge.close()
        bridge = None
        report['controller_cleanup_confirmed'] = True
        budget = read_receipt(directory/'inference/budget.json')
        report['budget'] = budget
        report['model_evidence'] = model_completion_evidence(directory/'inference', budget, plan['model'])
        report['route_evidence'] = attempted_route_evidence(directory/'inference', budget, plan['model'], 'low', 'low', 'hrns-strict-v1')
        workspace.export(directory/'submission')
        result = report['worker'].get('transport', {}).get('task_result', {})
        path = directory/'submission/parent-observation.json'
        observed = json.loads(path.read_text()) if path.exists() else {}
        report['observation'] = observed
        qualified = (report['model_evidence']['all_requests_match'] is True
            and report['route_evidence']['all_requests_match'] is True and budget['estimated'] is False
            and budget['requests'] == result.get('usage', {}).get('requests')
            and budget['tokens'] == result.get('usage', {}).get('tokens')
            and result.get('usage', {}).get('usage_complete') is True)
        report['measurement_qualified'] = qualified
        facade = directory/'submission/solution.cjs'
        unchanged = facade.exists() and facade.read_text() == case['files']['solution.cjs']
        report['scenario'] = scenario(observed, payload_counts, budget['requests'], root_verification, selections, unchanged,
                                      version=version)
        if qualified and report['worker']['cleanup_confirmed']:
            report['grading'] = grade_submission(case, directory/'submission', dict(javascript=images['helper_image']),
                                                 docker=plan['docker'])
        completed = result.get('status') == 'completed' and report['worker']['transport']['exit_code'] == 0
        assessment = assess_repair(report.get('checkpoint_grading'), report.get('grading'),
                                   scenario_passed=report['scenario']['passed'], completed=completed)
        if checkpoint['between_children'] is not True:
            assessment['decision'] = 'inconclusive'  # no qualified point between the two children
        assessment['checkpoint_between_children'] = checkpoint['between_children']
        report['recovery_assessment'] = assessment
        report['passed'] = (qualified and report['scenario']['passed'] and completed
            and report.get('grading', {}).get('decision') == 'pass' and assessment['decision'] == 'pass')
    except Exception as error:
        report.update(error_type=type(error).__name__, error=str(error))
    finally:
        if bridge is not None:
            report['action_trace'] = bridge.action_trace
            report['last_provider_error_kind'] = bridge.last_error_kind
            try:
                bridge.close()
                report['controller_cleanup_confirmed'] = True
            except Exception as error:
                report['controller_cleanup_error_type'] = type(error).__name__
        if workspace is not None:
            try:
                workspace.close()
                report['workspace_cleanup_confirmed'] = workspace.closed
            except Exception as error:
                report['workspace_cleanup_error_type'] = type(error).__name__
        report['passed'] = report['passed'] and report['controller_cleanup_confirmed'] and report['workspace_cleanup_confirmed']
        report['payload_counts'] = payload_counts
        report['observed_delegate_selections'] = selections
        report['root_successful_command_result_observed'] = root_verification
        report['wall_seconds_including_grading'] = time.monotonic()-started
        if (directory/'inference/budget.json').exists():
            try:
                report['final_budget'] = read_receipt(directory/'inference/budget.json')
            except Exception as error:
                report['budget_read_error_type'] = type(error).__name__
                report['passed'] = False
        args.output.write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(dict(passed=report['passed'], requests=report.get('final_budget', {}).get('requests'),
                         tokens=report.get('final_budget', {}).get('tokens'), error_type=report.get('error_type'))))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
