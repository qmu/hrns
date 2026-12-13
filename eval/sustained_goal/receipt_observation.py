"""Guarded receipt preservation only. No task grading or inference originates here."""
import re
from pathlib import Path
from receipt_archive import capture,read_segment,read_file,directory,decode,encode,sha,write_new,COUNT,TOTAL

def label(value):return isinstance(value,str) and re.fullmatch('[a-zA-Z0-9_.:-]{1,128}',value)

def observe(executor,output,*,observation_guard,guard_id,scope_id):
    """Caller owns the registered exclusive executor and freezes every known writer.

    The association is published only after guard exit. A raw archive left after
    failed release is not an accepted observation. Guard IDs are labels, not auth.
    """
    if not callable(observation_guard) or not label(guard_id) or not label(scope_id):raise ValueError('registered guard and scope labels required')
    if executor.command_records is None:raise ValueError('native command recording required')
    if Path(executor.command_records).is_symlink():raise ValueError('real parent receipt directory required')
    source=Path(executor.command_records).resolve(strict=True);workspace=Path(executor.workspace).resolve(strict=True)
    output=Path(output)
    if source.is_relative_to(workspace) or output.resolve(strict=False).is_relative_to(workspace):raise ValueError('candidate cannot own observation data')
    output.mkdir(mode=0o700)
    phase='guard_enter';completed=False
    try:
        with observation_guard():
            phase='quiescence_before';executor.require_quiescent()
            phase='capture';result=capture(source,output/'archive')
            phase='verify_archive';seen=0
            for number in range(1,result['segments']+1):
                page=read_segment(output/'archive',result['manifest_sha256'],number);seen+=page['page_count']
            if seen!=result['count']:raise ValueError('archive coverage mismatch')
            phase='quiescence_after';executor.require_quiescent()
            completed=True;phase='guard_exit'
        if not completed:raise RuntimeError('observation body was suppressed by guard')
        association=dict(kind='guarded_receipt_observation_v1',status='observed_after_guard_release',guard_id=guard_id,scope_id=scope_id,
            source_path_sha256=sha(str(source).encode()),manifest_sha256=result['manifest_sha256'],count=result['count'],total_bytes=result['total_bytes'],segments=result['segments'])
        raw=encode(association);receipt=dict(observation_sha256=sha(raw),**result)
        write_new(output/'observation.json',raw)
        return receipt
    except BaseException as error:
        failure=dict(kind='guarded_receipt_observation_failure_v1',status='failed',guard_id=guard_id,scope_id=scope_id,phase=phase,error_type=type(error).__name__[:128])
        try:write_new(output/'observation.json',encode(failure))
        except OSError:pass  # No returned hash, so partial/failed output cannot be promoted.
        raise

def read_observed_segment(output,expected_observation_hash,number):
    """Require an independently retained successful association, not archive alone."""
    if not isinstance(expected_observation_hash,str) or not re.fullmatch('[0-9a-f]{64}',expected_observation_hash):raise ValueError('independent observation hash required')
    output=Path(output)
    with directory(output) as fd:raw=read_file(fd,'observation.json',65536)
    if sha(raw)!=expected_observation_hash:raise ValueError('observation changed')
    value=decode(raw)
    fields={'kind','status','guard_id','scope_id','source_path_sha256','manifest_sha256','count','total_bytes','segments'}
    if (not isinstance(value,dict) or set(value)!=fields or value['kind']!='guarded_receipt_observation_v1'
        or value['status']!='observed_after_guard_release' or not label(value['guard_id']) or not label(value['scope_id'])
        or any(not isinstance(value[k],str) or not re.fullmatch('[0-9a-f]{64}',value[k]) for k in ['source_path_sha256','manifest_sha256'])
        or type(value['count']) is not int or not 1<=value['count']<=COUNT
        or type(value['total_bytes']) is not int or not 1<=value['total_bytes']<=TOTAL
        or type(value['segments']) is not int or not 1<=value['segments']<=COUNT):raise ValueError('successful bounded observation required')
    page=read_segment(output/'archive',value['manifest_sha256'],number)
    if page['declared_archive_count']!=value['count'] or page['segments']!=value['segments']:raise ValueError('association/archive mismatch')
    return page
