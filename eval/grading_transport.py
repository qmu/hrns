"""Explicit parent-only transport for unchanged independent Rust graders."""
import json,tempfile
from pathlib import Path
from container_worker import Docker,Workspace
from executor import grading_volume
from vm_workspace import snapshot

HOST='host_bind_v1'
VOLUME='bounded_source_volume_v1'

def validate(plan,name):
    from coding_protocol_v2 import ALIASES
    chosen=plan.get('grading_transport',HOST)
    if chosen not in (HOST,VOLUME):raise ValueError('unknown grading transport')
    if name in ALIASES and 'grading_transport' not in plan:
        raise ValueError('protocol-v2 requires an explicit registered grading transport')
    if chosen==VOLUME and name not in ALIASES:
        raise ValueError('volume grading requires a new protocol-v2 task')
    return chosen

def verified(plan,directory,final_source):
    chosen=plan.get('grading_transport',HOST)
    if chosen==HOST:return True
    if chosen!=VOLUME or not isinstance(final_source,dict) or not final_source:return False
    try:
        receipt=json.loads((Path(directory)/'grading-transport/receipt.json').read_text())
        expected=dict(kind=VOLUME,source_verified=True,cleanup_confirmed=True,source_mib=32,
            source_inodes=4096,grader_memory_mib=256,grader_wall_seconds=20,build_mib=32,
            image=plan['rust_image'],source_read_only=True)
        if any(type(receipt.get(k)) is not type(v) or receipt.get(k)!=v for k,v in expected.items()):return False
        if receipt.get('error_type') is not None:return False
        source=receipt['source']
        if not isinstance(source,dict) or not 1<=len(source)<=128:return False
        total=0
        for item in source.values():
            if (not isinstance(item,dict) or set(item)!={'sha256','bytes'}
                or type(item['bytes']) is not int or not 0<=item['bytes']<=16*1024*1024):return False
            total+=item['bytes']
        return total<=32*1024*1024 and {p:v['sha256'] for p,v in source.items()}==final_source
    except (OSError,ValueError,KeyError,TypeError):return False

def grade(plan,name,root,directory,grader):
    chosen=validate(plan,name)
    if chosen==HOST:return grader(name,root,directory/'grader',plan['rust_image'],plan['docker'])
    record=directory/'grading-transport';record.mkdir(mode=0o700)
    root=Path(root).resolve(strict=True)
    before=snapshot(root,binary_digests=True)
    modes={p:(root/p).stat().st_mode&0o111 for p in before}
    receipt=dict(kind=VOLUME,source=before,source_verified=False,cleanup_confirmed=False,
        source_mib=32,source_inodes=4096,grader_memory_mib=256,grader_wall_seconds=20,build_mib=32,
        image=plan['rust_image'],source_read_only=True)
    workspace=None;result=None
    try:
        # Retain the partially constructed identity if allocation fails.
        workspace=Workspace.__new__(Workspace)
        Workspace.__init__(workspace,Docker(plan['docker']),plan['helper_image'],record,mib=32,inodes=4096)
        receipt.update(volume=workspace.name,lease_container=workspace.anchor)
        workspace.seed(root,binary=True)
        # Verify exactly what the daemon mounted, including binary data and
        # executable modes, without parsing filenames out of shell output.
        with tempfile.TemporaryDirectory(prefix='hrns-grade-copy-') as temporary:
            exported=Path(temporary)/'source';workspace.export(exported)
            if (snapshot(exported,binary_digests=True)!=before
                or any((exported/p).stat().st_mode&0o111!=mode for p,mode in modes.items())):
                raise ValueError('grading volume differs from retained source')
        receipt['source_verified']=True
        with grading_volume(root,plan['rust_image'],workspace.name,workspace.owner):
            result=grader(name,root,directory/'grader',plan['rust_image'],plan['docker'])
        if (snapshot(root,binary_digests=True)!=before
            or any((root/p).stat().st_mode&0o111!=mode for p,mode in modes.items())):
            raise ValueError('retained source changed during grading')
    except Exception as error:
        receipt['error_type']=type(error).__name__
        raise
    finally:
        try:
            if workspace is not None:
                receipt.update(volume=getattr(workspace,'name',None),lease_container=getattr(workspace,'anchor',None))
                if not hasattr(workspace,'name'):
                    receipt['cleanup_confirmed']=True  # No allocation was attempted.
                elif getattr(workspace,'closed',False):receipt['cleanup_confirmed']=True
                elif hasattr(workspace,'containers'):
                    workspace.close();receipt['cleanup_confirmed']=workspace.closed
        finally:(record/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    return result
