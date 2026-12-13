"""Lossless phase/store index over frozen evaluator observations; no judgments.

Exact path identity is scoped per evaluator phase. Do not infer shared state from
matching amounts, basename, binary hash, or checkpoint identity. Epoch counts are
mutation *attempts*, not successful writes or source freshness certifications.
"""
import json
from pathlib import PurePosixPath
from log_review import digest
from operational_acceptance import unique

COMMANDS={'import','refunds','summary','audit','backup','restore'}


def index(observations):
    files=observations['files'];groups={};commands=[]
    def content(name):
        row=files[name]
        if (row['encoding']!='utf-8' or not isinstance(row['content'],str)
            or len(row['content'].encode())!=row['bytes'] or digest(row['content'].encode())!=row['sha256']):
            raise ValueError('unbound trace content')
        return row['content']
    def parsed(name):return json.loads(content(name),object_pairs_hook=unique)
    def add(phase,sequence,record,stdout,stderr,invocation):
        argv=record['argv']
        if (not isinstance(argv,list) or len(argv)<6 or any(not isinstance(a,str) for a in argv)
            or argv[:2]!=['/usr/bin/sandbox-exec','-f'] or argv[4] not in COMMANDS
            or not PurePosixPath(argv[5]).is_absolute()):raise ValueError('unsupported evaluator argv')
        content(stdout);content(stderr)
        exit_code=record.get('exit_code',record.get('exit'))
        timed_out=record.get('timed_out',record.get('timeout'))
        if type(exit_code) is not int or type(timed_out) is not bool:raise ValueError('missing command outcome')
        key=(phase,argv[5])
        if key not in groups:groups[key]=dict(id=f'store-{len(groups)+1:03}',phase=phase,exact_path=argv[5],mutation_attempts=0)
        store=groups[key];before=store['mutation_attempts']
        if argv[4] in ['import','refunds','restore']:store['mutation_attempts']+=1
        commands.append(dict(phase=phase,sequence=sequence,command=argv[4],store_id=store['id'],invocation=invocation,
            mutation_attempts_before=before,mutation_attempts_after=store['mutation_attempts'],
            exit_code=exit_code,timed_out=timed_out,stdout=dict(file=stdout,sha256=files[stdout]['sha256']),
            stderr=dict(file=stderr,sha256=files[stderr]['sha256'])))
    prefixes={name.split('/')[1] for name in files if name.startswith('functional-probes/')}
    if any(not p.isdigit() for p in prefixes):raise ValueError('unsupported probe sequence')
    sequence=sorted(map(int,prefixes))
    if sequence!=list(range(len(sequence))):raise ValueError('functional probe sequence gap')
    for i in sequence:
        prefix=f'functional-probes/{i}'
        add('functional-fixture',i,parsed(prefix+'/invocation.json'),prefix+'/stdout',prefix+'/stderr',dict(file=prefix+'/invocation.json'))
    operations=parsed('operational/commands.json')
    if not isinstance(operations,list) or len(operations)>128:raise ValueError('bounded operational commands required')
    for i,record in enumerate(operations):
        phase=record.get('phase')
        if phase not in ['source-observation','restored']:raise ValueError('unknown operational phase')
        add('operational-'+phase,i,record,f'operational/command-{i}.stdout',f'operational/command-{i}.stderr',dict(file='operational/commands.json',item=i))
    return dict(kind='phase_store_command_index_v1',stores=list(groups.values()),commands=commands,
                scope='All retained commands; distinct phase/path targets; mutation attempts are not confirmed writes; original files remain authoritative')


def indexed_operational_inputs(reviewer):
    """Opt-in future experiment only; original calibration assembly is unchanged."""
    from operational_review_calibration import inputs
    from log_review import canonical
    rows=inputs(reviewer)
    for row in rows:
        context=row['context'];observations=context['observations']
        observations['command_index']=index(observations)
        if len(canonical(observations))>4*1024*1024:raise ValueError('indexed observation bundle bound')
        context['observations_sha256']=digest(canonical(observations))
        row['input_sha256']=digest(canonical(context))
    return rows
