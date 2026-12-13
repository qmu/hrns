"""Read-only native parent/client accounting reconciliation. No credential access."""
import json
from pathlib import Path
import re
from receipt_io import read_receipt, list_receipt_names

CLIENTS = ('pi','codex','hrns','claude','opencode')
HRNS_USAGE_EVENTS = {'assistant','compaction_inference','length_retry','cut_reply_discarded','oversized_reply_discarded'}


def count(value):
    if type(value) is not int or not 0 <= value < 2**64:
        raise ValueError('invalid_usage_count')
    return value


def optional(mapping, name):
    return count(mapping[name]) if name in mapping else None


def normalize_usage(client, usage):
    if not isinstance(usage,dict):raise ValueError('missing_usage_object')
    if client in ('pi','opencode'):
        fresh=count(usage.get('input'));output=count(usage.get('output'))
        cache=usage if client=='pi' else usage.get('cache',{})
        read=count(cache.get('cacheRead' if client=='pi' else 'read'))
        write=count(cache.get('cacheWrite' if client=='pi' else 'write'))
        total=count(fresh+read+write+output)
        if client=='pi' and count(usage.get('totalTokens'))!=total:raise ValueError('client_total_mismatch')
        return dict(input_tokens=fresh+read+write,output_tokens=output,total_tokens=total,
                    cache_read_tokens=read,cache_write_tokens=write)
    if client=='claude':
        fresh=count(usage.get('input_tokens'));output=count(usage.get('output_tokens'))
        read=count(usage.get('cache_read_input_tokens'));write=count(usage.get('cache_creation_input_tokens'))
        return dict(input_tokens=fresh+read+write,output_tokens=output,total_tokens=count(fresh+read+write+output),
                    cache_read_tokens=read,cache_write_tokens=write)
    if client not in ('codex','hrns'):raise ValueError('unsupported_usage_client')
    # Responses input includes cache hits/writes. Adding those again double-counts.
    input_tokens=count(usage.get('input_tokens'));output=count(usage.get('output_tokens'))
    if client=='codex':
        read=optional(usage,'cached_input_tokens');write=optional(usage,'cache_write_input_tokens')
    else:
        details=usage.get('input_tokens_details',{})
        if not isinstance(details,dict):raise ValueError('invalid_input_details')
        read=optional(details,'cached_tokens');write=optional(details,'cache_write_tokens')
    if sum(n for n in [read,write] if n is not None)>input_tokens:raise ValueError('cache_exceeds_input')
    total=count(input_tokens+output)
    if 'total_tokens' in usage and count(usage['total_tokens'])!=total:raise ValueError('client_total_mismatch')
    return dict(input_tokens=input_tokens,output_tokens=output,total_tokens=total,
                cache_read_tokens=read,cache_write_tokens=write)


def client_usage(client, raw, *, verified_quota_refusals=0):
    if client not in CLIENTS:raise ValueError('unsupported_usage_client')
    rows=[]
    for line in raw.decode('utf-8',errors='strict').splitlines():
        if line.strip():
            value=json.loads(line)
            if not isinstance(value,dict):raise ValueError('invalid_client_event')
            rows.append(value)
    usages=[];excluded=0
    for row in rows:
        if client=='pi' and row.get('type')=='message_end' and row.get('message',{}).get('role')=='assistant':
            message=row['message']
            usage=message.get('usage')
            if (verified_quota_refusals and message.get('stopReason')=='error'
                and message.get('errorMessage')=='sustained API error (402): {"kind":"budget","message":"broker run budget exhausted","retryable":false}'
                and all(v==0 for v in normalize_usage(client,usage).values() if v is not None)):
                excluded+=1
            else:usages.append(usage)
        elif client=='codex' and row.get('type')=='turn.completed':usages.append(row.get('usage'))
        elif client=='claude' and row.get('type')=='result':usages.append(row.get('usage'))
        elif client=='opencode' and row.get('type')=='step_finish':usages.append(row.get('part',{}).get('tokens'))
        elif client=='hrns' and row.get('event',{}).get('type') in HRNS_USAGE_EVENTS:
            usages.append(row['event'].get('usage'))
    if excluded>verified_quota_refusals:raise ValueError('unbound_sdk_quota_event')
    aggregate=client in ('codex','claude')
    if not usages or aggregate and len(usages)!=1:raise ValueError('missing_or_duplicate_aggregate_usage')
    normalized=[normalize_usage(client,u) for u in usages]
    totals={name:count(sum(row[name] for row in normalized)) for name in ['input_tokens','output_tokens','total_tokens']}
    for name in ['cache_read_tokens','cache_write_tokens']:
        totals[name]=None if any(row[name] is None for row in normalized) else count(sum(row[name] for row in normalized))
    return dict(**totals,usage_records=len(usages),excluded_local_quota_events=excluded,granularity='aggregate' if aggregate else 'per_call')


def load(path):
    path=Path(path)
    if not path.is_file() or path.is_symlink() or path.stat().st_size>16*1024*1024:
        raise ValueError('missing_or_oversized_record')
    return json.loads(path.read_bytes())


def reconcile(client, stdout_path, inference, expected_policy, *, relay_rows=None):
    """Policy is a separately selected expected grant, not inferred as matching itself."""
    inference=Path(inference);result=dict(client=client,matched=False)
    try:
        budget=load(inference/'budget.json');requests=count(budget.get('requests'));tokens=count(budget.get('tokens'))
        result['parent_budget']=budget
        if json.dumps(budget.get('policy'),sort_keys=True)!=json.dumps(expected_policy,sort_keys=True):
            raise ValueError('parent_policy_mismatch')
        result['parent_policy_matches']=True
        if requests<1:raise ValueError('no_provider_attempt')
        if budget.get('estimated') is not False or budget.get('halted') is not False:
            raise ValueError('unknown_or_halted_parent_usage')
        if requests>count(expected_policy.get('max_requests')) or tokens>count(expected_policy.get('max_tokens')):
            raise ValueError('registered_budget_exceeded')
        for prefix in ['request','completion']:
            paths=list(inference.glob(prefix+'-*.json'))
            expected={f'{prefix}-{i}.json' for i in range(1,requests+1)}
            if {p.name for p in paths}!=expected:raise ValueError('receipt_set_mismatch')
            for path in paths:
                record=load(path);index=int(path.stem.split('-')[-1])
                if type(record.get('request_number')) is not int or record['request_number']!=index:
                    raise ValueError('receipt_number_mismatch')
                if prefix=='request':
                    if (record.get('request_stage')!='provider_attempt'
                        or not isinstance(record.get('serialized_payload_sha256'),str)
                        or re.fullmatch('[0-9a-f]{64}',record['serialized_payload_sha256']) is None
                        or record.get('model')!=expected_policy.get('model') or record.get('effort')!=expected_policy.get('effort')
                        or record.get('request_profile')!=expected_policy.get('request_profile','hrns-strict-v1')
                        or record.get('input_token_bound')!=expected_policy.get('input_token_bound')
                        or record.get('reservation_mode')!='registered_input_plus_output'
                        or record.get('reservation_tokens')!=expected_policy['input_token_bound']+expected_policy['max_output_tokens']):
                        raise ValueError('request_policy_mismatch')
                else:
                    observation=record.get('model_observation',{})
                    if (observation.get('requested_model')!=expected_policy.get('model')
                        or observation.get('reported_model')!=expected_policy.get('model')
                        or observation.get('reported_model_state')!='match' or observation.get('matches_requested_model') is not True):
                        raise ValueError('model_identity_mismatch')
        result.update(settlements=requests,model_identity_matches=True)
        refusal_path=inference/'admission-refusals.json'
        verified_refusals=0
        if refusal_path.exists() or refusal_path.is_symlink() or relay_rows is not None:
            from .quota import quota_refusals
            verified_refusals=quota_refusals(budget,load(refusal_path) if refusal_path.exists() or refusal_path.is_symlink() else None,relay_rows)
            result.update(relay_parent_counts_match=True,verified_quota_refusals=verified_refusals)
        stdout_path=Path(stdout_path)
        if stdout_path.is_symlink() or stdout_path.stat().st_size>16*1024*1024:raise ValueError('invalid_stdout_record')
        usage=client_usage(client,stdout_path.read_bytes(),verified_quota_refusals=verified_refusals);result['client_usage']=usage
        if usage['total_tokens']!=tokens:raise ValueError('client_parent_total_mismatch')
        if usage['granularity']=='per_call' and usage['usage_records']!=requests:raise ValueError('client_parent_call_count_mismatch')
        result.update(matched=True,settlements=requests,parent_policy_matches=True,model_identity_matches=True,client_usage_reconciles=True)
    except (ValueError,TypeError,KeyError,AttributeError,OSError,UnicodeError):
        # Fixed local categories only; no provider content/credential reflection.
        import sys
        error=sys.exception();code=str(error)
        result['reason']=code if re.fullmatch('[a-z_]+',code) else 'invalid_accounting_record'
    return result


def reconcile_parent_settlements(inference):
    """Strict per-request parent usage evidence, independent of client SDK output.

    Settlement means observed consumption, never successful delivery or task acceptance.
    Missing historical settlement files are not reconstructed from SDK counts.
    """
    inference=Path(inference)
    result=dict(verified=False)
    try:
        budget=load(inference/'budget.json')
        requests=count(budget.get('requests'));tokens=count(budget.get('tokens'))
        if not 1<=requests<=10000 or budget.get('estimated') is not False or budget.get('halted') is not False:
            raise ValueError('unknown_or_halted_parent_usage')
        names=list_receipt_names(inference,'settlement')
        if set(names)!={f'settlement-{i}.json' for i in range(1,requests+1)}:
            raise ValueError('settlement_set_mismatch')
        total=0
        for name in names:
            value=read_receipt(inference/name);number=int(name.removeprefix('settlement-').removesuffix('.json'))
            if (value.get('kind')!='provider_usage_observation_v1' or type(value.get('request_number')) is not int
                or value['request_number']!=number or value.get('request_total_known') is not True):
                raise ValueError('invalid_settlement_identity_or_unknown_total')
            usage=value.get('usage')
            if not isinstance(usage,dict):raise ValueError('invalid_settlement_usage')
            current=count(usage.get('total_tokens'))
            if current>1000000000:raise ValueError('invalid_settlement_usage')
            if 'input_tokens' in usage and 'output_tokens' in usage:
                if count(usage['input_tokens'])+count(usage['output_tokens'])!=current:
                    raise ValueError('settlement_usage_inconsistent')
            total+=current
        if total!=tokens:raise ValueError('parent_settlement_total_mismatch')
        result.update(verified=True,requests=requests,tokens=total,scope='known parent consumption, not delivery')
    except (ValueError,TypeError,KeyError,OSError,UnicodeError):
        result['reason']='parent_settlement_evidence_incomplete_or_inconsistent'
    return result
