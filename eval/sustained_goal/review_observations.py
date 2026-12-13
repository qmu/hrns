"""Bounded parent-owned same-checkpoint observations for semantic review.

Not authentication: caller protects the output directory and binds source/binary.
Native stdout is untrusted data, even when a grader command produced it.
"""
import base64
import os
from pathlib import Path
import stat
from log_review import canonical,digest


def collect(directory,*,build,functional,operational):
    directory=Path(directory)
    for path in [directory,directory/'build']:
        if not stat.S_ISDIR(path.lstat().st_mode):raise ValueError('real observation directory required')
    files={};total=0
    def read(path):
        nonlocal total
        fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        with os.fdopen(fd,'rb') as stream:
            before=os.fstat(stream.fileno())
            if not stat.S_ISREG(before.st_mode) or before.st_nlink!=1 or not 0<=before.st_size<=1024*1024:
                raise ValueError('bounded regular observation required')
            data=stream.read(1024*1024+1);after=os.fstat(stream.fileno())
        signature=lambda s:(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns,s.st_nlink)
        if len(data)!=before.st_size or signature(before)!=signature(after):raise ValueError('observation changed')
        total+=len(data)
        if total>2*1024*1024 or len(files)>=512:raise ValueError('observation bundle bound')
        row=dict(sha256=digest(data),bytes=len(data))
        try:row.update(encoding='utf-8',content=data.decode('utf-8'))
        except UnicodeDecodeError:row.update(encoding='base64',content=base64.b64encode(data).decode())
        files[str(path.relative_to(directory))]=row
    def tree(path,depth=0):
        if depth>4 or not stat.S_ISDIR(path.lstat().st_mode):raise ValueError('real bounded observation directory required')
        for child in sorted(path.iterdir()):
            if stat.S_ISDIR(child.lstat().st_mode):tree(child,depth+1)
            else:read(child)
    for name in ['build.stdout','build.stderr','build-invocation.json','input-manifest.json']:
        read(directory/'build'/name)
    tree(directory/'functional-probes');tree(directory/'operational')
    result=dict(kind='same_checkpoint_observations_v1',build=build,functional=functional,operational=operational,files=files)
    if len(canonical(result))>4*1024*1024:raise ValueError('encoded observation bundle bound')
    return result
