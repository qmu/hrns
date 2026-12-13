"""Bound local refusals to parent policy/ledger and ordered relay observations."""
import hashlib
import json
import re


def parsed_input_identity(raw):
    """Only the integer/string JSON subset whose Python and serde bytes agree.

    Floats, huge integers, duplicate keys and lone surrogates are deliberately
    unsupported. Missing identity must never justify a local-refusal exclusion.
    """
    def unique(pairs):
        result=dict(pairs)
        if len(result)!=len(pairs):raise ValueError('duplicate keys')
        return result
    value=json.loads(raw,object_pairs_hook=unique,parse_constant=lambda _:(_ for _ in ()).throw(ValueError('constant')))
    def supported(v):
        if v is None or type(v) in (bool,str):return True
        if type(v) is int:return -(2**63)<=v<2**64
        if type(v) is list:return all(supported(x) for x in v)
        if type(v) is dict:return all(type(k) is str and supported(x) for k,x in v.items())
        return False
    if not supported(value):raise ValueError('unsupported parsed identity')
    encoded=json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode('utf-8')
    return hashlib.sha256(encoded).hexdigest()


def quota_refusals(budget, receipt, relay_rows):
    """Return verified exclusions; absence retains the old strict all-200 rule."""
    requests=budget['requests'];tokens=budget['tokens'];policy=budget['policy']
    if type(requests) is not int or requests<1 or type(tokens) is not int or tokens<0:
        raise ValueError('invalid_parent_counts')
    if budget.get('estimated') is not False or budget.get('halted') is not False:
        raise ValueError('unknown_or_halted_parent_usage')
    if not isinstance(relay_rows,list):raise ValueError('missing_relay_evidence')
    entries=[]
    if receipt is not None:
        if (not isinstance(receipt,dict) or set(receipt)!={'kind','entries','observed_at_least','overflowed'}
            or receipt['kind']!='pre_provider_refusals_v1' or receipt['overflowed'] is not False
            or not isinstance(receipt['entries'],list) or not 1<=len(receipt['entries'])<=64
            or type(receipt['observed_at_least']) is not int or receipt['observed_at_least']!=len(receipt['entries'])):
            raise ValueError('invalid_or_incomplete_refusal_evidence')
        if requests<policy['max_requests'] and tokens<policy['max_tokens']:
            raise ValueError('refusal_without_exhausted_quota')
        entries=receipt['entries']
    if len(relay_rows)!=requests+len(entries):raise ValueError('relay_admission_count_mismatch')
    if any(type(r.get('status')) is not int or r['status']!=200 or r.get('delivery_status',200)!=200 for r in relay_rows[:requests]):
        raise ValueError('relay_admission_status_mismatch')
    policy_sha=parsed_input_identity(json.dumps(policy,ensure_ascii=False)) if entries else None
    for index,(entry,row) in enumerate(zip(entries,relay_rows[requests:]),1):
        if (not isinstance(entry,dict) or set(entry)!={'index','reason','provider_attempted','input_sha256','input_encoding','policy_sha256','ledger'}
            or type(entry['index']) is not int or entry['index']!=index
            or entry['reason']!='quota_exhausted' or entry['provider_attempted'] is not False
            or entry['input_encoding']!='serde_json_compact_v1' or entry['policy_sha256']!=policy_sha
            or not isinstance(entry['input_sha256'],str) or re.fullmatch('[0-9a-f]{64}',entry['input_sha256']) is None
            or entry['ledger']!={k:budget[k] for k in ('requests','tokens','estimated','halted')}
            or type(entry['ledger'].get('requests')) is not int or type(entry['ledger'].get('tokens')) is not int
            or entry['ledger'].get('estimated') is not False or entry['ledger'].get('halted') is not False):
            raise ValueError('refusal_policy_or_ledger_mismatch')
        if (type(row.get('status')) is not int or row['status']!=402 or row.get('delivery_status',402)!=402
            or row.get('parsed_input_encoding')!='serde_json_compact_v1'
            or row.get('parsed_input_sha256')!=entry['input_sha256']):
            raise ValueError('refusal_relay_binding_mismatch')
    return len(entries)
