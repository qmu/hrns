"""Read-only inventory of explicitly selected public runtime roots, not feature parity."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import stat


def signature(s):return (s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)

def inventory(roots,manifest):
    roots={name:Path(path).resolve(strict=True) for name,path in roots.items()}
    seen={};rows=[];total=0;entry_bytes=0;link_bytes=0;external=[]
    def within(path):return any(path==root or root.is_dir() and path.is_relative_to(root) for root in roots.values())
    for label,root in roots.items():
        if not (root.is_file() or root.is_dir()):raise ValueError('regular runtime root required')
        paths=[root] if root.is_file() else sorted(root.rglob('*'))
        for path in paths:
            s=path.lstat();relative='.' if path==root else str(path.relative_to(root))
            row=dict(root=label,path=relative)
            if stat.S_ISLNK(s.st_mode):
                target=path.resolve(strict=False);link_bytes+=s.st_size
                row.update(kind='symlink',target=os.readlink(path),target_within_selected_roots=within(target),bytes=s.st_size)
                if not within(target):external.append(dict(root=label,path=relative,target=str(target)))
            elif stat.S_ISREG(s.st_mode):
                if len(rows)>=100000 or s.st_size>1024*1024*1024:raise ValueError('payload inventory bound')
                entry_bytes+=s.st_size;key=(s.st_dev,s.st_ino);duplicate=key in seen
                if duplicate:
                    previous,digest=seen[key]
                    if signature(s)!=previous:raise ValueError('payload changed across aliases')
                else:
                    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
                    with os.fdopen(fd,'rb') as stream:
                        before=os.fstat(stream.fileno())
                        if signature(before)!=signature(s):raise ValueError('payload changed before read')
                        digest=hashlib.file_digest(stream,'sha256').hexdigest()
                        if signature(os.fstat(stream.fileno()))!=signature(before):raise ValueError('payload changed during read')
                    total+=s.st_size
                    if total>4*1024*1024*1024:raise ValueError('payload aggregate bound')
                    seen[key]=(signature(s),digest)
                row.update(kind='regular',bytes=s.st_size,sha256=digest,duplicate_inode=duplicate)
            elif stat.S_ISDIR(s.st_mode):continue
            else:raise ValueError('special file in runtime payload')
            rows.append(row)
    manifest=Path(manifest)
    with manifest.open('xb') as raw,gzip.GzipFile(fileobj=raw,mode='wb',mtime=0) as packed:
        for row in rows:packed.write((json.dumps(row,ensure_ascii=False,separators=(',',':'))+'\n').encode())
    return dict(kind='selected_runtime_payload_v1',roots={k:str(v) for k,v in roots.items()},regular_unique_inode_bytes=total,
                regular_entry_bytes=entry_bytes,symlink_entry_bytes=link_bytes,regular_unique_inodes=len(seen),entries=len(rows),
                external_symlinks=external,selected_symlink_closure_complete=not external,manifest_sha256=hashlib.sha256(manifest.read_bytes()).hexdigest(),
                scope='Apparent selected file bytes; inode aliases deduplicated; OS/shared services/external optional tools not included; not physical disk allocation or feature-equivalent ranking')
