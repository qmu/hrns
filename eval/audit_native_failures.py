"""Read-only, bounded-vocabulary classification of retained native call failures.

Does not contact a provider, settle usage, regrade a task or print error bodies.
"""
import argparse
import json
from pathlib import Path
from receipt_io import read_receipt

KINDS=frozenset(['policy','auth','budget','usage_limit','provider','transport','timeout',
                 'transient','http','context','output_limit','incomplete','unknown'])


def read(path):
    try:
        value=json.loads(path.read_text())
        return value if isinstance(value,dict) else {}
    except (OSError,ValueError):
        return {}


def audit(root):
    records=[]
    for path in sorted(root.rglob('native-call-*/error.json')):
        suffix=path.parent.name.removeprefix('native-call-')
        if not suffix.isascii() or not suffix.isdigit():continue
        index=int(suffix);error=read(path)
        # Broker requests are one-based, transport calls zero-based. Never use
        # provider-error.json: it is a mutable latest-error alias, not this call.
        try: provider=read_receipt(path.parent.parent/'broker'/f'provider-error-{index+1}.json')
        except (OSError,ValueError): provider={}
        if not isinstance(provider,dict): provider={}
        matched=type(provider.get('request_number')) is int and provider['request_number']==index+1
        status=provider.get('http_status') if matched else None
        status=status if type(status) is int and 100<=status<=599 else None
        parsed=provider.get('body_parsed') if matched else None
        parsed=parsed if type(parsed) is bool else None
        kind=error.get('kind');kind=kind if isinstance(kind,str) and kind in KINDS else 'unknown'
        category=('upstream_http_unparsed' if status is not None and parsed is False else
                  'upstream_http_parsed' if status is not None and parsed is True else
                  'native_transport' if kind in ['transport','timeout'] else 'unresolved_native_failure')
        records.append(dict(cell=str(path.parent.parent.relative_to(root)),call_index=index,
                            kind=kind,category=category,http_status=status,body_parsed=parsed,
                            provider_record_matched=matched,usage_complete=False))
    return dict(scope='Retained error records only; no root-cause, usage settlement or task regrading.',
                failures=records)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('root',type=Path)
    args=parser.parse_args();print(json.dumps(audit(args.root),indent=2))
