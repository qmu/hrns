"""Finite multi-task native campaign control, supplied responses only.
Public control() is synthetic; the private core is shared with the one-shot registered native entry.
"""
import copy,hashlib,json
from pathlib import Path
from budget import Budget
from four_client_acceptance import contract
from frame_task_v1.task_registry import selected,comparison_profile
from native_coding_trial import execute
from repeated_campaign import run
from repeated_comparison import summarize

CLIENTS={'hrns','pi','opencode','codex'}


def identity(slot):
    return 'synthetic-'+hashlib.sha256(json.dumps(slot,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def control(plan,order,output,*,verify):
    return _control(plan,order,output,verify=verify,executor=execute,mode='synthetic')


def _control(plan,order,output,*,verify,executor,mode):
    if mode not in ('synthetic','live'):raise ValueError('unknown campaign mode')
    # Validate the entire finite schedule and contracts before creating a wallet.
    plan=copy.deepcopy(plan);order=copy.deepcopy(order)
    if not isinstance(order,list) or not 1<=len(order)<=10000:raise ValueError('finite schedule required')
    summarize(order,[])
    if plan.get('qualification_empty_auth',False) is not False:raise ValueError('synthetic control only')
    if set(plan.get('expected_frontend_bundles',{}))!=CLIENTS:raise ValueError('freeze all four launch profiles')
    contracts={}
    for slot in order:
        if set(slot)!={'task','client','repeat'} or slot['client'] not in CLIENTS:raise ValueError('unknown trial identity')
        selected(slot['task'])
        if comparison_profile(slot['task'])['rust_image']!=plan['rust_image']:raise ValueError('task runtime differs')
        contracts[slot['task']]=contract(slot['task'],plan['native_request_limit'],plan['per_run']['tokens'])
    prefix=plan.get('qualification_prefix',0)
    if type(prefix) is not int or not 0<=prefix<=len(order):raise ValueError('bounded qualification prefix required')
    if plan['native_request_limit']!=plan['client_request_limit'] or plan['native_request_limit']!=plan['per_run']['requests']:
        raise ValueError('request limits differ')
    if verify() is not True:raise ValueError('control identities not verified')
    output=Path(output);output.mkdir(mode=0o700)
    (output/'plan.json').write_text(json.dumps(plan,indent=2)+'\n')
    (output/'contracts.json').write_text(json.dumps(contracts,indent=2)+'\n')
    wallet_path=output/'wallet.sqlite'
    wallet=Budget(wallet_path,plan['prices'],plan['campaign'],plan['per_run'])
    wallet.close()
    frozen=json.dumps(plan,sort_keys=True)
    def unchanged():return json.dumps(plan,sort_keys=True)==frozen
    def checked():return unchanged() and verify() is True
    def admit(slot):
        wallet=Budget(wallet_path,plan['prices'],plan['campaign'],plan['per_run'])
        try:return wallet.can_reserve(identity(slot),plan['input_bound'],plan['reservation_output'])
        finally:wallet.close()
    def trial(slot,directory):
        return executor(slot,directory,plan,wallet_path,contracts[slot['task']],run_id=identity(slot),verify=checked,mode=mode)
    # The adapter checks source/runtime identities before and after each native
    # cell. Outer orchestration also guards plan bytes without rehashing the
    # entire installed dependency tree twice at each same boundary.
    report=run(order,output/'campaign',verify=unchanged,execute=trial,admit=admit,qualification_prefix=prefix)
    (output/'control.json').write_text(json.dumps(dict(fully_exercised=report['executed_slots']==len(order),
        all_accepted=all(r['status']=='accepted' for r in report['rows']),external_model_requests=0 if mode=='synthetic' else None,
        live_qualification=False,scope='synthetic multi-task orchestration, shared ledger and prospective contracts' if mode=='synthetic' else 'registered native shared-ledger model observation; no general ranking'),indent=2)+'\n')
    return report
