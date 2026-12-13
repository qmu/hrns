"""Parent-only bounded receipt preservation. Not a grader or execution attestation.

Caller must hold quiescence and retain the returned manifest hash independently.
Existing live plans and the factual-review reader are deliberately unchanged.
"""
import hashlib,json,os,re,stat,math
from pathlib import Path
from contextlib import contextmanager
from operational_acceptance import unique

ROW=2*1024*1024
PAGE=8*1024*1024
TOTAL=64*1024*1024
COUNT=1000

def sha(raw):return hashlib.sha256(raw).hexdigest()
def encode(value):return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def reject_constant(value):raise ValueError('non-finite receipt value')
def finite_float(text):
    value=float(text)
    if not math.isfinite(value):raise ValueError('non-finite receipt number')
    return value
def decode(raw):return json.loads(raw,object_pairs_hook=unique,parse_constant=reject_constant,parse_float=finite_float)
def integer(value,low,high):return type(value) is int and low<=value<=high
@contextmanager
def directory(path):
    fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:yield fd
    finally:os.close(fd)
def bounded_names(fd,limit):
    # A separate directory description avoids readdir offsets shared by dup().
    scan=os.open('.',os.O_RDONLY|os.O_DIRECTORY,dir_fd=fd)
    try:
        names=[]
        with os.scandir(scan) as entries:
            for entry in entries:
                if len(names)>=limit:raise ValueError('directory entry bound')
                names.append(entry.name)
        return sorted(names)
    finally:os.close(scan)
def read_file(fd,name,limit):
    source=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd)
    with os.fdopen(source,'rb') as stream:
        before=os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_nlink!=1 or not 0<before.st_size<=limit:
            raise ValueError('bounded single-link regular file required')
        raw=stream.read(limit+1);after=os.fstat(stream.fileno())
    if len(raw)!=before.st_size or (before.st_size,before.st_mtime_ns,before.st_ctime_ns)!=(after.st_size,after.st_mtime_ns,after.st_ctime_ns):
        raise ValueError('receipt changed during read')
    return raw
def receipt(raw,sequence):
    value=decode(raw)
    if (not isinstance(value,dict) or value.get('kind')!='native_executor_command_v1'
        or type(value.get('sequence')) is not int or value['sequence']!=sequence
        or value.get('stage')!='native_result_observed'
        or any(not isinstance(value.get(k),dict) for k in ['request','policy','result'])):
        raise ValueError('incomplete or invalid receipt')
    return value
def write_new(path,raw):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'wb') as stream:stream.write(raw)

def capture(source,output):
    """Exclusive archive, <=1000 rows/64MiB; failure retains partial files, no seal."""
    source=Path(source);output=Path(output)
    if source.is_symlink() or output.exists() or output.is_symlink():raise ValueError('fresh archive and real source required')
    origin=source.resolve(strict=True);destination=output.resolve(strict=False)
    if destination.is_relative_to(origin) or origin.is_relative_to(destination):raise ValueError('separate parent directories required')
    output.mkdir(mode=0o700)
    with directory(source) as fd:
        identity=os.fstat(fd);names=bounded_names(fd,COUNT)
        if not 1<=len(names)<=COUNT or names!=[f'command-{i:06}.json' for i in range(1,len(names)+1)]:
            raise ValueError('bounded contiguous complete receipt set required')
        manifest=dict(kind='native_receipt_archive_v1',count=len(names),total_bytes=0,segments=[])
        segment=None
        for sequence,name in enumerate(names,1):
            raw=read_file(fd,name,ROW);receipt(raw,sequence)
            if manifest['total_bytes']+len(raw)>TOTAL:raise ValueError('archive total byte bound')
            if segment is None or len(segment['records'])==128 or segment['bytes']+len(raw)>PAGE:
                segment=dict(number=len(manifest['segments'])+1,bytes=0,records=[]);manifest['segments'].append(segment)
                (output/f"segment-{segment['number']:04}").mkdir(mode=0o700)
            write_new(output/f"segment-{segment['number']:04}"/name,raw)
            segment['records'].append(dict(sequence=sequence,bytes=len(raw),sha256=sha(raw)))
            segment['bytes']+=len(raw);manifest['total_bytes']+=len(raw)
        # Detect source append/removal or changes to earlier rows before sealing.
        if bounded_names(fd,COUNT)!=names:raise ValueError('source collection changed')
        for segment in manifest['segments']:
            for row in segment['records']:
                if sha(read_file(fd,f"command-{row['sequence']:06}.json",ROW))!=row['sha256']:
                    raise ValueError('source receipt changed before seal')
        current=source.lstat()
        if not stat.S_ISDIR(current.st_mode) or (current.st_dev,current.st_ino)!=(identity.st_dev,identity.st_ino):
            raise ValueError('source directory changed')
    raw=encode(manifest);write_new(output/'manifest.json',raw)
    return dict(manifest_sha256=sha(raw),count=manifest['count'],total_bytes=manifest['total_bytes'],segments=len(manifest['segments']))

def manifest_at(fd,expected):
    if not isinstance(expected,str) or not re.fullmatch('[0-9a-f]{64}',expected):raise ValueError('independent manifest hash required')
    raw=read_file(fd,'manifest.json',256*1024)
    if sha(raw)!=expected:raise ValueError('manifest changed')
    m=decode(raw)
    if (not isinstance(m,dict) or set(m)!={'kind','count','total_bytes','segments'} or m['kind']!='native_receipt_archive_v1'
        or not integer(m['count'],1,COUNT) or not integer(m['total_bytes'],1,TOTAL)
        or not isinstance(m['segments'],list) or not 1<=len(m['segments'])<=COUNT):raise ValueError('archive bounds')
    sequence=0;total=0
    for number,segment in enumerate(m['segments'],1):
        if (not isinstance(segment,dict) or set(segment)!={'number','bytes','records'} or segment['number']!=number
            or type(segment['number']) is not int or not integer(segment['bytes'],1,PAGE)
            or not isinstance(segment['records'],list) or not 1<=len(segment['records'])<=128):raise ValueError('segment bounds')
        size=0
        for row in segment['records']:
            sequence+=1
            if (not isinstance(row,dict) or set(row)!={'sequence','bytes','sha256'} or type(row['sequence']) is not int
                or row['sequence']!=sequence or not integer(row['bytes'],1,ROW)
                or not isinstance(row['sha256'],str) or not re.fullmatch('[0-9a-f]{64}',row['sha256'])):raise ValueError('record bounds')
            size+=row['bytes']
        if size!=segment['bytes']:raise ValueError('segment byte mismatch')
        total+=size
    if sequence!=m['count'] or total!=m['total_bytes']:raise ValueError('archive total mismatch')
    expected_names=['manifest.json',*[f'segment-{i:04}' for i in range(1,len(m['segments'])+1)]]
    if bounded_names(fd,COUNT+1)!=sorted(expected_names):raise ValueError('unexpected archive content')
    return m

def read_segment(archive,expected_hash,number):
    """Return one bounded page, preserving raw-byte receipt IDs. Not whole-log coverage."""
    with directory(archive) as fd:
        m=manifest_at(fd,expected_hash)
        if not integer(number,1,len(m['segments'])):raise ValueError('segment index')
        segment=m['segments'][number-1]
        child=os.open(f'segment-{number:04}',os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd)
        try:
            names=[f"command-{row['sequence']:06}.json" for row in segment['records']]
            if bounded_names(child,128)!=names:raise ValueError('segment missing or extra receipt')
            rows=[]
            for name,row in zip(names,segment['records']):
                raw=read_file(child,name,ROW)
                if len(raw)!=row['bytes'] or sha(raw)!=row['sha256']:raise ValueError('receipt changed')
                rows.append(dict(id=row['sha256'],receipt=receipt(raw,row['sequence'])))
            return dict(number=number,segments=len(m['segments']),declared_archive_count=m['count'],page_count=len(rows),page_bytes=segment['bytes'],rows=rows)
        finally:os.close(child)
