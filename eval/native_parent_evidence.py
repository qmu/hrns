"""Read-only Rust parent grant/settlement/model closure; no credentials or inference."""
import json,re
from pathlib import Path
from frame_task_v1.accounting import load,reconcile_parent_settlements

def verify(directory,expected_policy):
    directory=Path(directory);result=dict(verified=False)
    try:
        if not isinstance(expected_policy,dict):raise ValueError('registered native grant missing')
        budget=load(directory/'budget.json')
        if json.dumps(budget.get('policy'),sort_keys=True)!=json.dumps(expected_policy,sort_keys=True):raise ValueError('grant changed')
        usage=reconcile_parent_settlements(directory)
        if not usage['verified']:raise ValueError('unsettled native usage')
        count=usage['requests'];model=expected_policy['model']
        for prefix in ('request','completion'):
            paths=list(directory.glob(prefix+'-*.json'))
            if {p.name for p in paths}!={f'{prefix}-{i}.json' for i in range(1,count+1)}:raise ValueError('native receipt set differs')
            for path in paths:
                row=load(path);number=int(path.stem.split('-')[-1])
                if type(row.get('request_number')) is not int or row['request_number']!=number:raise ValueError('native request identity differs')
                if prefix=='request':
                    if (row.get('model')!=model or row.get('effort')!=expected_policy['effort']
                        or row.get('request_profile')!=expected_policy.get('request_profile','hrns-strict-v1')
                        or row.get('request_stage')!='provider_attempt'
                        or row.get('input_token_bound')!=expected_policy.get('input_token_bound')
                        or row.get('reservation_mode')!=('registered_input_plus_output' if expected_policy.get('input_token_bound') is not None else 'soft_estimate')
                        or not isinstance(row.get('serialized_payload_sha256'),str)
                        or re.fullmatch('[0-9a-f]{64}',row['serialized_payload_sha256']) is None):raise ValueError('native request grant differs')
                else:
                    observation=row.get('model_observation',{})
                    if (observation.get('requested_model')!=model or observation.get('reported_model')!=model
                        or observation.get('reported_model_state')!='match' or observation.get('matches_requested_model') is not True):raise ValueError('native model unknown or differs')
        return dict(verified=True,requests=count,tokens=usage['tokens'],
            reservation_mode='registered_input_plus_output' if expected_policy.get('input_token_bound') is not None else 'soft_estimate',
            scope='known Rust parent consumption and declared grant; not provider invoice or a hard financial guarantee')
    except (OSError,ValueError,TypeError,KeyError):
        return result
