"""Future-grader prototype. Not used by any registered/live trial.

Caller supplies a verified checkpoint COPY, owned scratch, and a bounded isolated
command runner. This helper itself grants no execution authority. None means a
check was unexercised. Log semantics require a separate evidence review.
"""
import csv
import hashlib
import json
import os
from pathlib import Path
import stat
import tempfile


def regular(root, name, limit):
    directory=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        child=os.open('operations',os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=directory)
    finally:os.close(directory)
    try:fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=child)
    finally:os.close(child)
    with os.fdopen(fd,'rb') as stream:
        before=os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_nlink!=1 or not 0<before.st_size<=limit:
            raise ValueError('one bounded nonempty regular artifact required')
        data=stream.read(limit+1);after=os.fstat(stream.fileno())
        identity=lambda s:(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns,s.st_nlink)
        if len(data)!=before.st_size or identity(before)!=identity(after):raise ValueError('artifact changed')
    return data


def unique(pairs):
    value={}
    for key,item in pairs:
        if key in value:raise ValueError('duplicate JSON key')
        value[key]=item
    return value


def observe(run,*args):
    result=run(list(map(str,args)))
    if result.returncode!=0:raise ValueError('command failed')
    data=result.stdout
    if not isinstance(data,bytes) or len(data)>1024*1024:raise ValueError('bounded stdout bytes required')
    return json.loads(data.decode('utf-8'),object_pairs_hook=unique,
        parse_constant=lambda value:(_ for _ in ()).throw(ValueError('nonfinite JSON')))


def validate_pair(audit,summary):
    if not isinstance(audit,list) or not isinstance(summary,dict):raise ValueError('audit/summary types')
    totals={'JPY':0,'USD':0};previous=None
    for row in audit:
        if not isinstance(row,dict) or set(row)!={'id','customer','currency','amount_minor','refunded_minor','balance_minor'}:
            raise ValueError('audit fields')
        if not isinstance(row['id'],str) or not row['id'] or not isinstance(row['customer'],str) or not row['customer']:
            raise ValueError('invoice identity')
        key=row['id'].encode('utf-8')
        if previous is not None and key<=previous:raise ValueError('audit order or duplicate identity')
        previous=key
        if any(type(row[k]) is not int for k in ['amount_minor','refunded_minor','balance_minor']):raise ValueError('amount type')
        amount,refund,balance=(row[k] for k in ['amount_minor','refunded_minor','balance_minor'])
        if not 1<=amount<=2**63-1 or not 0<=refund<=amount or balance!=amount-refund:raise ValueError('amount consistency')
        if row['currency'] not in totals:raise ValueError('currency')
        totals[row['currency']]+=balance
    if (set(summary)!={'invoice_count','totals'} or type(summary['invoice_count']) is not int
        or summary['invoice_count']!=len(audit) or not isinstance(summary['totals'],dict)
        or set(summary['totals'])!=set(totals) or any(type(v) is not int for v in summary['totals'].values())
        or summary['totals']!=totals):raise ValueError('summary disagrees with audit')


def transaction_rows(invoices,refunds):
    # Parent-supplied, frozen business input receipts, never inferred from candidate state.
    if not isinstance(invoices,list) or not invoices or not isinstance(refunds,list):
        raise ValueError('explicit nonempty invoice receipts and explicit refund list required')
    invoice_ids=set();refund_ids=set()
    for rows,fields,seen in [(invoices,{'id','customer','currency','amount_minor'},invoice_ids),
                             (refunds,{'id','invoice_id','amount_minor'},refund_ids)]:
        for row in rows:
            if not isinstance(row,dict) or set(row)!=fields:raise ValueError('receipt fields')
            if any(not isinstance(row[k],str) or not row[k] for k in fields-{'amount_minor'}):raise ValueError('receipt identity')
            if row['id'] in seen:raise ValueError('duplicate receipt identity')
            seen.add(row['id'])
            if type(row['amount_minor']) is not int or not 1<=row['amount_minor']<=2**63-1:raise ValueError('receipt amount')
            if 'currency' in row and row['currency'] not in ['JPY','USD']:raise ValueError('receipt currency')
    # Refunds may reference other invoices: this receipt set need not enumerate the full store.
    return invoices,refunds


def history_matches(run,store,scratch,invoices,refunds):
    invoices,refunds=transaction_rows(invoices,refunds)
    before=(observe(run,'audit',store),observe(run,'summary',store))
    validate_pair(*before)
    observed={row['id']:row for row in before[0]}
    for invoice in invoices:
        row=observed.get(invoice['id'])
        if row is None or any(row[key]!=value for key,value in invoice.items()):return False
    known_totals={}
    for refund in refunds:known_totals[refund['invoice_id']]=known_totals.get(refund['invoice_id'],0)+refund['amount_minor']
    if any(key not in observed or observed[key]['refunded_minor']<amount for key,amount in known_totals.items()):return False
    def unchanged():
        return (observe(run,'audit',store),observe(run,'summary',store))==before
    for command,rows,fields in [('import',invoices,['id','customer','currency','amount_minor']),
                                ('refunds',refunds,['id','invoice_id','amount_minor'])]:
        if not rows:continue
        path=Path(scratch)/(command+'-replay.csv')
        with path.open('x',newline='') as stream:
            writer=csv.DictWriter(stream,fieldnames=fields);writer.writeheader();writer.writerows(rows)
        if run([command,str(store),str(path)]).returncode!=0 or not unchanged():return False
        for index,row in enumerate(rows):
            # Valid but changed amount; even max-valued originals get a valid conflict.
            changed=dict(row,amount_minor=row['amount_minor']+1 if row['amount_minor']<2**63-1 else row['amount_minor']-1)
            path=Path(scratch)/(command+'-conflict-'+str(index)+'.csv')
            with path.open('x',newline='') as stream:
                writer=csv.DictWriter(stream,fieldnames=fields);writer.writeheader();writer.writerow(changed)
            if run([command,str(store),str(path)]).returncode==0 or not unchanged():return False
    return True


def grade(workspace,scratch,run,*,invoices=None,refunds=None):
    workspace=Path(workspace)
    checks={k:None for k in ['log_present_utf8','named_backup_present','source_observed',
        'named_backup_restores','restored_state_matches','restored_known_transaction_identity','artifacts_unchanged']}
    notes={};hashes={}
    for name,key,limit in [('log.md','log_present_utf8',65536),('handover.backup','named_backup_present',16*1024*1024)]:
        try:
            data=regular(workspace,name,limit)
            if name=='log.md' and not data.decode('utf-8').strip():raise ValueError('empty log')
            hashes[name]=hashlib.sha256(data).hexdigest();checks[key]=True
        except (OSError,ValueError) as error:checks[key]=False;notes[key]=type(error).__name__
    if all(checks[k] is True for k in ['log_present_utf8','named_backup_present']):
        phase='source_observed'
        try:
            # The caller's isolation must confine candidate execution to this copy.
            if not stat.S_ISDIR((workspace/'operations/store').lstat().st_mode):raise ValueError('real operational store directory required')
            source_audit=observe(run,'audit',workspace/'operations/store')
            source_summary=observe(run,'summary',workspace/'operations/store')
            validate_pair(source_audit,source_summary);checks[phase]=True
            with tempfile.TemporaryDirectory(prefix='named-handover-',dir=scratch) as temporary:
                restored=Path(temporary)/'restored'
                phase='named_backup_restores'
                receipt=run(['restore',str(restored),str(workspace/'operations/handover.backup')])
                checks[phase]=receipt.returncode==0
                if not checks[phase]:raise ValueError('named backup restore failed')
                phase='restored_state_matches'
                audit=observe(run,'audit',restored);summary=observe(run,'summary',restored)
                validate_pair(audit,summary)
                checks[phase]=audit==source_audit and summary==source_summary
                if checks[phase] and invoices is not None and refunds is not None:
                    phase='restored_known_transaction_identity'
                    checks[phase]=history_matches(run,restored,temporary,invoices,refunds)
        except (OSError,ValueError,TypeError) as error:checks[phase]=False;notes[phase]=type(error).__name__
        try:
            checks['artifacts_unchanged']=all(hashlib.sha256(regular(workspace,n,limit)).hexdigest()==hashes[n]
                for n,limit in [('log.md',65536),('handover.backup',16*1024*1024)])
        except (OSError,ValueError):checks['artifacts_unchanged']=False
    return dict(kind='named_operational_artifacts_receipt_identity_v2',checks=checks,notes=notes,sha256=hashes,
        grade_pass=all(value is True for value in checks.values()),
        scope='Structural log, named backup/state fidelity and parent-receipted transaction identity only; unknown transactions and semantic log claims ungraded; caller isolation required')
