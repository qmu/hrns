"""Single prospective coding trial adapter; synthetic/empty-auth controls only.
Public execute() remains synthetic/empty-auth; registered native campaigns use the shared private core.
"""
import json,sqlite3
from pathlib import Path
from budget import Budget
from frame_task_v1.task_registry import selected,comparison_profile
from frame_openai_fixture import FrameScript
from common_cell_acceptance import project
from run_coding_comparison_v1 import cell,uncertain


def ledger_usage(wallet_path,run_id,plan,raw):
    """Read settled consumption separately from unresolved reservations; fail unknown."""
    missing=dict(known_tokens=None,known_micro_usd=None,unresolved_reserved_tokens=None)
    try:
        connection=sqlite3.connect(Path(wallet_path).resolve().as_uri()+'?mode=ro',uri=True)
        try:
            config=json.loads(connection.execute('SELECT value FROM config').fetchone()[0])
            if config!=[plan['prices'],plan['campaign'],plan['per_run']]:raise ValueError('ledger profile differs')
            rows=connection.execute('SELECT reserved_tokens,reserved_usd,actual_tokens,actual_usd,usage FROM requests WHERE run=?',[run_id]).fetchall()
        finally:connection.close()
        known_tokens=known_usd=reserved_tokens=reserved_usd=unresolved=0
        for rt,ru,at,au,usage in rows:
            if any(type(n) is not int or n<0 for n in (rt,ru)):raise ValueError('invalid reservation')
            if usage is None:
                if at is not None or au is not None:raise ValueError('partial settlement')
                reserved_tokens+=rt;reserved_usd+=ru;unresolved+=1
            else:
                usage=json.loads(usage)
                if (not isinstance(usage,dict) or set(usage)!=set(plan['prices'])
                    or any(type(n) is not int or n<0 for n in usage.values())
                    or type(at) is not int or type(au) is not int or at!=sum(usage.values())
                    or au!=(sum(usage[k]*p for k,p in plan['prices'].items())+999999)//1000000):
                    raise ValueError('invalid settlement')
                known_tokens+=at;known_usd+=au
        if raw.get('usage_upper')!=dict(tokens=known_tokens+reserved_tokens,micro_usd=known_usd+reserved_usd,requests=len(rows)) or raw.get('unresolved')!=unresolved:
            raise ValueError('raw totals differ')
        return dict(known_tokens=known_tokens,known_micro_usd=known_usd,unresolved_reserved_tokens=reserved_tokens)
    except (OSError,ValueError,TypeError,KeyError,IndexError,sqlite3.Error):return missing


def execute(slot,directory,plan,wallet_path,registered,*,run_id,verify,mode='synthetic'):
    # Refuse any real-auth mode before output creation or client/broker startup.
    if mode not in ('synthetic','empty_auth'):raise ValueError('live execution is not qualified')
    return _execute(slot,directory,plan,wallet_path,registered,run_id=run_id,verify=verify,mode=mode)


def _execute(slot,directory,plan,wallet_path,registered,*,run_id,verify,mode):
    # Live callers belong to the pushed-registration campaign entry point.
    if mode not in ('synthetic','empty_auth','live'):raise ValueError('unknown execution mode')
    if type(plan.get('qualification_empty_auth',False)) is not bool:raise ValueError('invalid auth mode')
    if plan.get('qualification_empty_auth',False)!=(mode=='empty_auth'):raise ValueError('explicit auth mode differs')
    if registered['task_name']!=slot['task']:raise ValueError('task contract differs')
    required=comparison_profile(slot['task']).get('required_prompt')
    if required is not None and plan.get('prompt')!=required:
        raise ValueError('protocol-v2 requires its registered common prompt')
    from grading_transport import validate as validate_grading
    validate_grading(plan,slot['task'])
    if verify() is not True:raise ValueError('trial registration not verified')
    directory=Path(directory);client=slot['client']
    oracle,grader,_=selected(slot['task'])
    raw=cell(plan,directory/'native',wallet_path,slot['task'],client,mode=='synthetic',run_id=run_id,
        script_factory=FrameScript,seed_factory=lambda _:oracle.seed(),grader=grader,
        minimum_tests=comparison_profile(slot['task'])['minimum_final_source_tests'])
    status='inconclusive'
    try:
        facts,assessment=project(raw,directory/'native',registered,plan,wallet_path,run_id=run_id,
            runtime_verified=verify(),allow_synthetic=mode=='synthetic',native_parent_policy=plan.get('native_parent_policies',{}).get(client))
        for name,value in [('neutral-facts',facts),('neutral-assessment',assessment)]:
            (directory/(name+'.json')).write_text(json.dumps(value,indent=2)+'\n')
        if raw.get('status') in ('accepted','unaccepted') and not uncertain(raw):status=assessment['status']
    except Exception as error:
        # Raw cell evidence and settled spend survive projection/verification failures.
        (directory/'projection-error.json').write_text(json.dumps(dict(error_type=type(error).__name__))+'\n')
    amounts=ledger_usage(wallet_path,run_id,plan,raw)
    if any(v is None for v in amounts.values()) or amounts['unresolved_reserved_tokens']!=0:status='inconclusive'
    return dict(slot,status=status,**amounts,cost_basis='synthetic_fixture_equivalent_not_invoice' if mode=='synthetic' else ('frozen_uniform_equivalent_not_invoice' if mode=='live' else 'empty_auth_control_equivalent_not_invoice'),
        cell_wall_seconds=raw.get('timings_seconds',{}).get('total_before_result_write'))
