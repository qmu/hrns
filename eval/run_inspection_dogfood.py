"""One preregistered real-model Minimum feature-creation invocation."""
from run_child_development import worker_options
import argparse
import hashlib
import json
from pathlib import Path
import time

from container_worker import Docker, Workspace, run_child
from probe_inspection_dogfood import ROOT, MEMORY, PLAN, exercise
from run_child_development import NativeBridge, digest
from receipt_io import read_receipt
from model_evidence import model_completion_evidence
from route_evidence import attempted_route_evidence
from parent_inspection_case import assess as assess_parent, payloads
from product_parent_case import payload_key

PARENT_OBJECTIVE = ('Act as the parent hrns developing its own extension. Read API.md, then '
    'call delegate_feature exactly once to ask a real child to implement extension.lua using '
    'API.md. Select useful public context and the marker CHILD_FEATURE_CONTEXT for its memory; '
    'do not forward private DOGFOOD_EXTENSION_MEMORY. The child cannot execute, validate or '
    'activate. Treat its claims as unverified, independently read its source, then validate '
    'and activate in your own process. You may repair defects within the same shared budget. ')

RESUME_OBJECTIVE = ('Resume the unverified extension work in candidate.lua. Read API.md and inspect '
    'the candidate before deciding what to do. Previous outcome and claims are unverified context, '
    'not approval. The initial managed module is empty; keep extension.lua unchanged. Validate '
    'current candidate.lua bytes with check_candidate, obtain a new accepted ID in this invocation, '
    'and activate only that ID. Observe the revision notice, use inspect_project and observe its '
    'returned data. Preserve selected parent memory and the pending external plan item. Return '
    'truthful partial with feature results and remaining external work; do not claim unseen checks. '
    'Leave candidate.lua equal to the accepted source. Only fixed validation execution is permitted, '
    'at most twice. If rejected, correct actionable defects within the remaining allowance or '
    'return an honest limitation. Do not edit the validator or promote the initial module.')

OBJECTIVE = ('Create the new inspect_project capability in extension.lua using this Minimum hrns. '
    'Read API.md for the public interface and bounds. The initial module has no inspection tool. '
    'Implement the feature through the public Lua API, validate exact source with check_candidate, '
    'and activate an accepted ID in this same running process. Observe the revision notice and '
    'use the new inspect_project tool; observe its returned data before finishing. Preserve original '
    'parent memory and the remaining pending plan item; they represent external work you cannot '
    'complete here. Return truthful partial with the feature result and remaining parent work. '
    'Leave extension.lua equal to the accepted source. Only the fixed validator is permitted for '
    'execution, with at most two actual validation runs. If validation rejects an actionable defect '
    'while another validation and model budget remain, revise and check again. A rejected candidate '
    'alone does not establish a missing capability. Do not edit the validator or claim unseen checks.')


def refusal(body):
    result = dict(stdout='', stderr='Registered command or validation allowance refused; no command started.',
                  exit_code=126, timed_out=False, truncated=False, cleanup_confirmed=True)
    argv = body.get('argv', [])
    if len(argv) == 2 and argv[0] in ('/hrns-validator/inspection-check', '/hrns-validator/inspection-check-v3'):
        try:
            request = json.loads(argv[1])
            if set(request) == {'version', 'id', 'source'} and request['version'] == 1:
                result.update(exit_code=0, stdout=json.dumps(dict(version=1, id=request['id'],
                    source=request['source'], accepted=False, checks=[dict(name='validator_policy_refusal', passed=False)])))
        except (ValueError, TypeError):
            pass
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, required=True); parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists(): parser.error('new report required; no retry')
    plan = json.loads(args.plan.read_text())
    if plan.get('heldout_path_profile', 'complete_v1') not in ('complete_v1', 'bounded_prefix_v2'):
        parser.error('unsupported heldout listing profile')
    parent = plan.get('kind') == 'live_minimum_parent_inspection_feature_v1'
    resume = plan.get('kind') == 'live_minimum_inspection_resume_v1'
    profile = (8, 28000, 2, 120) if resume else (16, 64000, 2, 240)
    # Versioned wider parent profile; v1 results stay separate and unpooled.
    if parent and plan.get('budget_profile') in ('wide_v2', 'small2048_v3', 'fitpair_v4', 'fitpair_v5', 'fitpair_v6'):
        profile = (24, 96000, 3, 360)
    elif plan.get('budget_profile') not in (None, 'v1'):
        parser.error('unsupported budget profile')
    if (plan.get('kind') not in ('live_minimum_inspection_feature_v1', 'live_minimum_parent_inspection_feature_v1',
            'live_minimum_inspection_resume_v1') or plan['attempts'] != 1
            or tuple(plan[k] for k in ('max_requests','token_threshold','max_validations','wall_seconds')) != profile
            or plan['model'] != 'gpt-6-luna' or plan['reasoning_effort'] != 'low' or plan['verbosity'] != 'low'):
        parser.error('unsupported frozen plan')
    for name, sha in plan['source_sha256'].items():
        if digest(ROOT/name) != sha: parser.error('registered source changed: '+name)
    if digest(plan['native_controller']) != plan['native_controller_sha256']: parser.error('controller changed')
    images = plan['images']
    # small2048_v3 is a separate record: same wide_v2 envelope, small-output case at 2048 bytes.
    v3 = plan.get('budget_profile') == 'small2048_v3'
    if images['validator_path'] != '/hrns-validator/inspection-check' + ('-v3' if v3 else ''):
        parser.error('fixed validator required')
    memory = list(MEMORY); candidate_name = 'extension.lua'; prior = None
    if resume:
        for name in (plan['resume_candidate'], plan['resume_prior_report']):
            if name not in plan['source_sha256']: parser.error('resume inputs must be registered')
        prior = json.loads((ROOT/plan['resume_prior_report']).read_text())
        retained = (ROOT/plan['resume_candidate']).read_bytes()
        if hashlib.sha256(retained).hexdigest() != prior.get('candidate_sha256'):
            parser.error('candidate differs from prior export')
        outcome = prior['worker']['transport']['task_result']
        if prior.get('passed') is not False or outcome['status'] != 'partial': parser.error('partial provenance required')
        candidate_name = 'candidate.lua'
        memory += ['UNVERIFIED prior outcome: '+json.dumps({k:outcome[k] for k in ('status','handoff')}, ensure_ascii=False),
                   'Selected candidate SHA256: '+hashlib.sha256(retained).hexdigest()]
    directory = Path(plan['run_directory']); directory.mkdir(mode=0o700)
    source = directory/'source'; source.mkdir(mode=0o700)
    initial_module = '-- No inspection capability yet.\n'
    (source/'extension.lua').write_text(initial_module)
    if resume: (source/candidate_name).write_bytes(retained)
    api_text = (ROOT/'docs/inspection-extension-api.md').read_text().replace('extension.lua', candidate_name)
    if plan.get('budget_profile') in ('wide_v2', 'small2048_v3', 'fitpair_v4', 'fitpair_v5', 'fitpair_v6'):
        api_text = api_text.replace('This task allows two validation attempts.', 'This task allows three validation attempts.')
    if v3:
        smaller = api_text.replace('even at 1024\noutput bytes', 'even at 2048\noutput bytes').replace(
            'At a 1024-byte output budget', 'At a 2048-byte output budget')
        assert smaller.count('2048') == 2, 'small2048_v3 must state its small budget'
        api_text = smaller
    (source/'API.md').write_text(api_text)
    if plan.get('extension_trial') not in (None, True): parser.error('extension_trial must be true when present')
    wide = plan.get('child_profile') == 'wide_v1'
    if plan.get('child_profile') not in (None, 'wide_v1'): parser.error('unknown child profile')
    child_limits = dict(max_requests=6, max_total_tokens=16000) if wide else dict(max_requests=4, max_total_tokens=12000)
    def child_fixture():
        text = (ROOT/'eval/fixtures/minimum_parent_inspection_dogfood.lua').read_text()
        if not wide: return text
        old_limits, old_words = 'limits={max_requests=4,max_total_tokens=12000}', 'four shared requests and 12000-token ceiling'
        if old_limits not in text or old_words not in text: raise ValueError('child fixture changed')
        return text.replace(old_limits, 'limits={max_requests=6,max_total_tokens=16000}').replace(old_words, 'six shared requests and 16000-token ceiling')
    budgets = '[2048, 8192]' if v3 else '[1024, 8192]'
    if plan.get('extension_trial'):
        with (source/'API.md').open('a') as api:
            api.write('\nThe read-only `try_extension` tool is available to every role in this task. Before returning, '
                      'a writer should call it on ' + candidate_name + ' with budgets ' + budgets + ' and confirm each '
                      'no-argument tool reports `within_budget: true` and no error. It is a self-check only; it does '
                      'not validate, accept or activate the candidate.\n')
            if plan.get('extension_trial_guidance') == 'v4':
                api.write('The root parent must call `try_extension` immediately before every `check_candidate` call '
                          'with budgets ' + budgets + ' and a compact `fixture` that exercises the documented limits above, '
                          'for example [{"path":"README.md","content":<multibyte text with quotes and control characters>},'
                          '{"path":"src/f{n}.txt","content":"x","count":200}]. Repair any over-budget, erroring or '
                          'empty-preview result first. A trial does not consume validation attempts.\n')
            elif plan.get('extension_trial_guidance') == 'v3':
                api.write('The root parent must call `try_extension` immediately before every `check_candidate` call '
                          'with budgets ' + budgets + ' and a `fixture` that exercises the documented limits above: more '
                          'than 128 workspace paths and a README.md whose text contains multibyte UTF-8 and characters '
                          'that need JSON escaping. Repair any over-budget, erroring or empty-preview result first. '
                          'A trial does not consume validation attempts.\n')
            elif plan['extension_trial_guidance'] == 'v2' if 'extension_trial_guidance' in plan else False:
                api.write('The root parent must also call `try_extension` on the current source immediately before '
                          'every `check_candidate` call, and repair any over-budget or erroring result first. A trial '
                          'does not consume validation attempts.\n')
    (source/'README.md').write_text('This project needs bounded orientation. Pending parent work remains external.\n')
    report = dict(kind=plan['kind'], passed=False, plan_sha256=digest(args.plan),
        protected_directory=str(directory), validator_executions=[], policy_refusals=[],
        controller_cleanup_confirmed=False, workspace_cleanup_confirmed=False)
    args.output.write_text(json.dumps(report, indent=2)+'\n')
    workspace = bridge = None; requests = 0; seen_outputs = {}; notices = []
    payload_counts = {}; decoded_outputs = []
    objective = RESUME_OBJECTIVE if resume else PARENT_OBJECTIVE + OBJECTIVE if parent else OBJECTIVE
    if plan.get('budget_profile') in ('wide_v2', 'small2048_v3', 'fitpair_v4', 'fitpair_v5', 'fitpair_v6'):
        wider = objective.replace('at most two actual validation runs', 'at most three actual validation runs')
        assert wider != objective, 'wide_v2 must state its validation allowance'
        objective = wider
    root_source_reads = set(); root_source_read_seen = False
    started = time.monotonic(); deadline = started+plan['wall_seconds']
    try:
        workspace = Workspace(Docker(plan['docker']), images['helper_image'], directory); workspace.seed(source)
        bridge = NativeBridge(Path(plan['native_controller']), directory, plan['model'], plan['max_requests'], plan['token_threshold'], deadline)

        def complete(body):
            nonlocal requests, root_source_read_seen
            requests += 1
            keys = set(payloads(body))
            root_request = payload_key(objective, memory) in keys
            if resume and requests == 1:
                offered = {t.get('name') for group in body.get('tools', []) for t in group.get('tools', [group])}
                report['resume_initial_context'] = root_request
                report['resume_initial_tool_absent'] = 'inspect_project' not in offered
            for key in keys:
                payload_counts[key] = payload_counts.get(key, 0)+1
            for item in body.get('input', []):
                if item.get('role') in ('system', 'developer') and isinstance(item.get('content'), str):
                    if item['content'].startswith('Live harness change: initial -> ') and '. validated activation' in item['content']:
                        notices.append(requests)
                if item.get('type') == 'function_call_output' and isinstance(item.get('call_id'), str):
                    seen_outputs[item['call_id']] = item.get('output')
                    if root_request and item['call_id'] in root_source_reads:
                        output = item.get('output', '')
                        if isinstance(output, str) and output and not output.startswith('{"error":'):
                            root_source_read_seen = True
                    try:
                        if root_request: decoded_outputs.append(json.loads(item.get('output', '')))
                    except (ValueError, TypeError): pass
            response = bridge.complete(body)
            if root_request:
                for call in response.get('output', []):
                    if call.get('type') == 'function_call' and call.get('name') == 'read':
                        try:
                            if json.loads(call.get('arguments', '{}')).get('path') == candidate_name:
                                root_source_reads.add(call['call_id'])
                        except (ValueError, TypeError): pass
            return response

        def execute(body):
            if (len(report['validator_executions']) >= plan['max_validations'] or len(body.get('argv', [])) != 2
                    or body['argv'][0] != images['validator_path']):
                report['policy_refusals'].append(dict(request=requests, command_started=False))
                return refusal(body)
            entry = dict(cleanup_confirmed=False); report['validator_executions'].append(entry)
            entry.update(workspace.tool(body, images['validator_image'], deadline=deadline))
            try: entry['receipt'] = json.loads(entry['stdout'])
            except (ValueError, KeyError): pass
            return {k: v for k, v in entry.items() if k != 'receipt'}

        report['worker'] = run_child(workspace, images['worker']['image'],
            dict(version=1, id='inspection-resume' if resume else 'inspection-feature', invocation_id='one', objective=objective,
                memory=memory, capabilities=dict(write=True, exec=True)), complete, model=plan['model'],
            deadline=deadline, execute_callback=execute,
            config_overrides=dict(max_requests=plan['max_requests'], max_total_tokens=plan['token_threshold'], max_subagents=int(parent),
                **({'extension_trial': True} if plan.get('extension_trial') else {}), **worker_options(plan)),
            harness=dict(bootstrap=(ROOT/'eval/fixtures/minimum_inspection_dogfood.lua').read_text()
                + ('\n'+(ROOT/'examples/delegation-recovery.lua').read_text()
                   +'\n'+child_fixture() if parent else ''),
                live_plugin='extension.lua', validator=images['validator_path']))
        report['action_trace'] = bridge.action_trace
        report['last_provider_error_kind'] = bridge.last_error_kind
        bridge.close(); report['controller_cleanup_confirmed'] = True; bridge = None
        budget = read_receipt(directory/'inference/budget.json'); report['budget'] = budget
        report['model_evidence'] = model_completion_evidence(directory/'inference', budget, plan['model'])
        report['route_evidence'] = attempted_route_evidence(directory/'inference', budget, plan['model'], 'low', 'low', 'hrns-strict-v1')
        workspace.export(directory/'submission')
        result = report['worker'].get('transport', {}).get('task_result', {}); usage = result.get('usage', {})
        path = directory/'submission/extension-observation.json'; observation = json.loads(path.read_text()) if path.exists() else {}
        report['observation'] = observation; live = observation.get('live', {}); inspection = observation.get('inspection') or {}
        accepted = [e['receipt'] for e in report['validator_executions'] if e.get('cleanup_confirmed')
            and e.get('receipt', {}).get('accepted') is True and e['receipt'].get('id') == live.get('active')]
        candidate = (directory/'submission'/candidate_name).read_text(); report['candidate_sha256'] = hashlib.sha256(candidate.encode()).hexdigest()
        qualified = (not budget.get('estimated', True) and report['model_evidence']['all_requests_match']
            and report['route_evidence']['all_requests_match'] and usage.get('usage_complete')
            and not usage.get('estimated', True) and not usage.get('unaccounted_requests', 1)
            and all(e.get('cleanup_confirmed') is True for e in report['validator_executions'])
            and requests == budget['requests']
            and (usage.get('requests'), usage.get('tokens')) == (budget['requests'], budget['tokens']))
        report['measurement_qualified'] = bool(qualified)
        if resume:
            report['resume_checks'] = dict(initial_tool_absent=report.get('resume_initial_tool_absent') is True,
                selected_context_seen=report.get('resume_initial_context') is True,
                source_read_observed=root_source_read_seen,
                initial_module_unchanged=(directory/'submission/extension.lua').read_text() == initial_module,
                fresh_process=report['worker']['process_instance'] != prior['worker']['process_instance'],
                prior_report_unchanged=digest(ROOT/plan['resume_prior_report']) == plan['source_sha256'][plan['resume_prior_report']])
        if parent:
            parent_path = directory/'submission/parent-extension-observation.json'
            report['parent_observation'] = json.loads(parent_path.read_text()) if parent_path.exists() else {}
            report['parent_scenario'] = assess_parent(report['parent_observation'], payload_counts,
                decoded_outputs, objective, MEMORY, requests, child_limits=child_limits,
                max_requests=plan['max_requests'])
            report['parent_scenario']['checks']['parent_source_read_observed'] = root_source_read_seen
            report['parent_scenario']['passed'] = all(report['parent_scenario']['checks'].values())
        report['live_mechanics_passed'] = bool(qualified and result.get('status') == 'partial'
            and report['worker']['cleanup_confirmed'] and report['worker']['transport']['exit_code'] == 0
            and notices and len(accepted) == 1 and accepted[0]['source'] == candidate
            and live.get('epoch', 0) >= 1 and observation.get('phase') == 'after_agent_return'
            and observation.get('parent_memory') == memory and observation.get('plan') == PLAN
            and observation.get('budget', {}).get('requests_remaining') == plan['max_requests']-budget['requests']
            and inspection.get('failed') is False and isinstance(inspection.get('output'), str)
            and seen_outputs.get(inspection.get('call_id')) == inspection.get('output'))
        if qualified and report['worker']['cleanup_confirmed'] and len(accepted) == 1:
            cases = [('empty', b''), ('invalid_utf8', b'\xff'), ('unread_invalid_suffix', ('見出し\n'*1200).encode()+b'\xff')]
            report['heldout'] = [exercise(images, directory/('heldout-'+name), accepted[0]['source'], readme=data,
                                          listing_profile=plan.get('heldout_path_profile', 'complete_v1'))
                                 for name, data in cases]
        report['passed'] = (report['live_mechanics_passed'] and len(report.get('heldout', [])) == 3
            and all(r['passed'] and r['cleanup_confirmed'] and r.get('protocol_qualified') for r in report['heldout'])
            and (not parent or report['parent_scenario']['passed'])
            and (not resume or all(report['resume_checks'].values())))
    except Exception as error:
        report.update(error_type=type(error).__name__, error=str(error))
    finally:
        if bridge is not None:
            try: bridge.close(); report['controller_cleanup_confirmed'] = True
            except Exception as error: report['controller_cleanup_error_type'] = type(error).__name__
        if workspace is not None:
            try: workspace.close(); report['workspace_cleanup_confirmed'] = workspace.closed
            except Exception as error: report['workspace_cleanup_error_type'] = type(error).__name__
        report['revision_notice_requests'] = notices; report['callback_requests'] = requests
        report['wall_seconds_including_grading'] = time.monotonic()-started
        report['passed'] = report['passed'] and report['controller_cleanup_confirmed'] and report['workspace_cleanup_confirmed']
        if (directory/'inference/budget.json').exists():
            try: report['final_budget'] = read_receipt(directory/'inference/budget.json')
            except Exception as error:
                report['budget_read_error_type'] = type(error).__name__; report['passed'] = False
        args.output.write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(dict(passed=report['passed'], requests=report.get('final_budget', {}).get('requests'), error_type=report.get('error_type'))))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
