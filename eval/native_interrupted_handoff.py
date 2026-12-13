"""Registered original native handoff with two lifetimes and one shared allowance."""
import argparse
import json
from pathlib import Path
import tempfile
import time

from hard_tasks import TASKS, materialize, fingerprint
from hard_grader import grade_submission
from native_checkpoint_stage import run_stage, stage_qualified
from native_reference import fingerprint as file_fingerprint
from recovery_assessment import PROFILE, assess_repair, functional_outcome


def run(plan, task, directory, *, execute=run_stage, grade=grade_submission, clock=time.monotonic):
    directory=Path(directory);directory.mkdir(mode=0o700);root=directory/'workspace';materialize(task,root)
    started=clock();deadline=started+300;attempts=[];used_requests=used_tokens=0;memory=[];checkpoint=None
    for index in range(2):
        requests,tokens=20-used_requests,64000-used_tokens;remaining=deadline-clock()
        if min(requests,tokens)<=0 or remaining<=0:break
        assigned=dict(plan,max_requests_per_task=requests,token_threshold_per_task=tokens,wall_seconds_per_task=remaining)
        if 'launcher' in plan:
            assigned['runtime_tool_sha256']=dict(plan.get('runtime_tool_sha256',{}),
                                                **{plan['launcher']:plan['launcher_sha256']})
        result=execute(assigned,root,directory/f'child-{index+1}',memory,interrupt=index==0)
        attempts.append(result)
        with (directory/f'parent-observation-{index+1}.json').open('x') as stream:json.dump(result,stream,indent=2)
        if not stage_qualified(result,requests,tokens):raise RuntimeError('native lifetime receipts/admission/cleanup unqualified')
        used_requests+=result['budget']['requests'];used_tokens+=result['budget']['tokens']
        if index==0:
            if result['interrupted'] is not True:break
            memory=result['selected_memory']  # Produced before independent grading, never grader feedback.
            checkpoint=grade(task,root,dict(javascript=plan['node_image']),docker=plan['docker'])
            if functional_outcome(checkpoint)=='inconclusive':raise RuntimeError('native checkpoint grading unqualified')
    sessions=[a['completion']['session_id'] for a in attempts]
    identities=[a.get('process_ids') for a in attempts]
    valid_ids=all(isinstance(ids,list) and len(ids)==2 and all(type(p) is int and p>0 for p in ids) for ids in identities)
    fresh=(valid_ids and len(attempts)==2 and len(set(sessions))==2
           and len({p for ids in identities for p in ids})==4)
    lifetime_wall=clock()-started
    facts=dict(process_instances=[str(ids[0]) for ids in identities] if valid_ids else [],
               aggregate_budget_enforced=lifetime_wall<=300,injection_applied=bool(attempts and attempts[0]['interrupted']),
               parent_memory_observed=fresh and all(a['measurement_qualified'] for a in attempts))
    final=grade(task,root,dict(javascript=plan['node_image']),docker=plan['docker'],facts=facts)
    completed=bool(attempts and attempts[-1].get('turn',{}).get('exit_code')==0
                   and attempts[-1]['completion'].get('completion_record_verified') is True)
    if checkpoint is not None:
        assessment=assess_repair(checkpoint,final,scenario_passed=final['scenario']['decision']=='pass',completed=completed)
    else:
        outcome=functional_outcome(final)
        assessment=dict(profile=PROFILE,decision='inconclusive' if outcome=='inconclusive' else
            'not_exercised' if outcome=='pass' and completed else 'fail',checkpoint_functional='not_observed',
            final_functional=outcome,scenario_passed=False,completed=completed)
    return dict(attempts=attempts,parent_memory=memory,checkpoint_grading=checkpoint,grading=final,facts=facts,
        native_session_ids=sessions,requests=used_requests,tokens=used_tokens,assessment=assessment,
        decision=assessment['decision'],passed=assessment['decision']=='pass',
        original_contract_passed=final['decision']=='pass' and completed,
        wall_seconds_lifetimes=lifetime_wall,wall_seconds_including_grading=clock()-started,
        aggregate_budget=dict(policy=dict(max_requests=20,max_tokens=64000),requests=used_requests,tokens=used_tokens,
                              estimated=False,terminal_token_overshoot=max(0,used_tokens-64000)),
        formal_comparison_eligible=False,scope='Native tools on larger host; not matched resource topology or hrns task_result.')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if args.output.exists() or args.output.is_symlink():parser.error('new output required; no retry')
    plan=json.loads(args.plan.read_text())
    fixed={'max_requests':20,'token_threshold':64000,'wall_seconds':300,'max_invocations':2,
           'attempts_per_task':1,'max_task_runs':1}
    if any(type(plan.get(key)) is not int or plan[key]!=value for key,value in fixed.items()):
        parser.error('integer registered limits required')
    if (plan.get('kind')!='native_interrupted_handoff_v1' or plan.get('recovery_profile')!=PROFILE
            or plan.get('wall_scope')!='native_lifetimes_including_checkpoint_grading'
            or plan.get('opencode_version')!='2.1.1' or plan.get('opencode_sha256')!=
               '2f6fe5c3cf1e7827a93b14c7b07117ef0cde776c32613b0aae70c15e4780f271'
            or plan.get('model')!='gpt-6-luna' or plan.get('reasoning_effort')!='low' or plan.get('verbosity')!='low'
            or plan.get('max_requests')!=20 or plan.get('token_threshold')!=64000 or plan.get('wall_seconds')!=300
            or plan.get('max_invocations')!=2 or plan.get('attempts_per_task')!=1 or plan.get('max_task_runs')!=1):
        parser.error('invalid registered native interruption envelope')
    required={'eval/native_interrupted_handoff.py','eval/native_checkpoint_stage.py','eval/native_handoff_checkpoint.py',
              'eval/baseline_probe.py','src/control/native_recovery_barrier.rs','src/control/recovery_barrier.rs',
              'src/control/gateway.rs','src/control/inference.rs','eval/private_records.py','eval/native_reference.py',
              'eval/hard_tasks.py','eval/hard_grader.py','eval/grader.py','eval/recovery_assessment.py',
              'eval/model_evidence.py','eval/route_evidence.py','eval/receipt_io.py','eval/vm_workspace.py'}
    if not required<=plan.get('source_sha256',{}).keys():parser.error('native interruption sources must be registered')
    for path,sha in [(plan['opencode'],plan['opencode_sha256']),(plan['launcher'],plan['launcher_sha256']),
                     (plan['native_controller'],plan['native_controller_sha256']),
                     *plan['runtime_tool_sha256'].items()]:
        if file_fingerprint(path)!=sha:parser.error('native runtime changed')
    for path,sha in plan['source_sha256'].items():
        if file_fingerprint(Path(__file__).resolve().parents[1]/path)!=sha:parser.error('evaluator changed')
    task=next(t for t in TASKS if t['id']=='parent-handoff')
    if fingerprint(task)!=plan.get('task_sha256'):parser.error('original parent task changed')
    directory=Path(tempfile.mkdtemp(prefix='hrns-native-interrupted-',dir='/tmp')).resolve()
    report=dict(kind=plan['kind'],protected_directory=str(directory),plan_sha256=file_fingerprint(args.plan),
                passed=False,decision='inconclusive',formal_comparison_eligible=False)
    args.output.write_text(json.dumps(report,indent=2)+'\n')
    try:report.update(run(plan,task,directory/'parent'))
    except Exception as error:
        report['error_type']=type(error).__name__
        report['observations']=[json.loads(p.read_text()) for p in sorted((directory/'parent').glob('parent-observation-*.json'))]
    finally:args.output.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({k:report.get(k) for k in ('passed','decision','requests','error_type')}))
    return 0 if report['passed'] else 1


if __name__=='__main__':raise SystemExit(main())
