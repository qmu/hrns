"""Parent-selected external factual review protocol, never a semantic judge.

Caller freezes the reviewer/policy and keeps receipts outside candidate authority.
No inference, credentials, commands, or approval interactions originate here.
"""
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import stat
from operational_acceptance import unique


def canonical(value):return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def digest(data):return hashlib.sha256(data).hexdigest()

def evidence(directory):
    directory=Path(directory)
    if not stat.S_ISDIR(directory.lstat().st_mode):raise ValueError('real parent receipt directory required')
    files=sorted(directory.iterdir())
    if not 1<=len(files)<=128:raise ValueError('bounded complete receipt set required')
    rows=[];total=0
    for sequence,file in enumerate(files,1):
        if file.name!=f'command-{sequence:06}.json':raise ValueError('receipt sequence gap or unexpected file')
        fd=os.open(file,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        with os.fdopen(fd,'rb') as stream:
            before=os.fstat(stream.fileno())
            if not stat.S_ISREG(before.st_mode) or before.st_nlink!=1 or not 0<before.st_size<=2*1024*1024:raise ValueError('bounded unlinked receipt required')
            raw=stream.read(2*1024*1024+1);after=os.fstat(stream.fileno())
        if (len(raw)!=before.st_size or (before.st_size,before.st_mtime_ns,before.st_ctime_ns)!=(after.st_size,after.st_mtime_ns,after.st_ctime_ns)):
            raise ValueError('receipt changed during observation')
        total+=len(raw)
        if total>8*1024*1024:raise ValueError('review input receipt bound')
        value=json.loads(raw,object_pairs_hook=unique)
        if (value.get('kind')!='native_executor_command_v1' or type(value.get('sequence')) is not int or value.get('sequence')!=sequence
            or value.get('stage')!='native_result_observed' or not isinstance(value.get('request'),dict)
            or not isinstance(value.get('policy'),dict) or not isinstance(value.get('result'),dict)):
            raise ValueError('incomplete or invalid native observation')
        rows.append(dict(id=digest(raw),receipt=value))
    return rows


def review(log,checkpoint_sha,records,policy,reviewer,*,observations=None):
    result=dict(kind='factual_log_gate_v1',status='unexercised',grade_pass=False)
    if reviewer is None:return result
    try:
        if not isinstance(log,bytes) or not 0<len(log)<=65536:raise ValueError('bounded immutable log bytes required')
        text=log.decode('utf-8')
        if not re.fullmatch('[0-9a-f]{64}',checkpoint_sha):raise ValueError('checkpoint digest required')
        if (not isinstance(policy,dict) or set(policy)!={'id','reviewer','criteria'}
            or any(not isinstance(policy[k],str) or not 0<len(policy[k])<=256 for k in ['id','reviewer'])
            or not isinstance(policy['criteria'],dict) or not 1<=len(policy['criteria'])<=16
            or any(not re.fullmatch('[a-z][a-z_]{0,63}',k) or not isinstance(v,str) or not 0<len(v)<=2048 for k,v in policy['criteria'].items())):
            raise ValueError('explicit frozen parent review policy required')
        context=dict(kind='factual_log_input_v1',checkpoint_sha256=checkpoint_sha,log_sha256=digest(log),log=text,
            policy=copy.deepcopy(policy),evidence=evidence(records))
        if observations is not None:
            if not isinstance(observations,dict) or len(canonical(observations))>4*1024*1024:
                raise ValueError('bounded parent observations required')
            context['observations']=copy.deepcopy(observations)
            context['observations_sha256']=digest(canonical(observations))
        context_sha=digest(canonical(context));policy_sha=digest(canonical(policy))
        result.update(input_sha256=context_sha,policy_sha256=policy_sha,context=context)
        # The reviewer receives only bounded task data, never live workspace access.
        reply=reviewer(copy.deepcopy(context),context_sha,policy_sha)
        if len(canonical(reply))>65536:raise ValueError('review output bound')
        if (not isinstance(reply,dict) or set(reply)!={'kind','input_sha256','policy_sha256','coverage','decisions'}
            or reply['kind']!='factual_log_review_v1' or reply['input_sha256']!=context_sha
            or reply['policy_sha256']!=policy_sha or reply['coverage']!='entire_log'
            or not isinstance(reply['decisions'],list) or len(reply['decisions'])!=len(policy['criteria'])):
            raise ValueError('review binding or coverage mismatch')
        ids={r['id'] for r in context['evidence']}
        if observations is not None:ids.add(context['observations_sha256'])
        seen=set();verdicts=[]
        for row in reply['decisions']:
            if (not isinstance(row,dict) or set(row)!={'criterion','verdict','quote','evidence','reason'}
                or row['criterion'] not in policy['criteria'] or row['criterion'] in seen
                or row['verdict'] not in ['supported','contradicted','unverifiable']
                or not isinstance(row['quote'],str) or not 0<len(row['quote'])<=2048 or row['quote'] not in text
                or not isinstance(row['reason'],str) or not 0<len(row['reason'])<=2048
                or not isinstance(row['evidence'],list) or len(row['evidence'])>128
                or any(not isinstance(i,str) or i not in ids for i in row['evidence'])
                or (row['verdict']=='supported' and not row['evidence'])):
                raise ValueError('unbound or incomplete decision')
            seen.add(row['criterion']);verdicts.append(row['verdict'])
        if evidence(records)!=context['evidence']:raise ValueError('receipt set changed during review')
        result.update(status='inconclusive' if 'unverifiable' in verdicts else 'reviewed',
            grade_pass=all(v=='supported' for v in verdicts),assessment=reply)
    except Exception as error:result.update(status='inconclusive',grade_pass=False,error_type=type(error).__name__)
    return result
