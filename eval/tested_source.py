"""Opt-in parent evidence binding foreground checks to the submitted task tree.

Exports omit target/ and .hrns using Workspace's existing bounded exporter.
Cargo.lock may be created by Cargo; its post-test bytes must match submission.
"""
import hashlib
from pathlib import Path
import shlex
import re
import tempfile


def foreground_test(argv):
    direct=(['cargo','test','--offline'],['cargo','test','--offline','--locked'])
    if argv in direct:return True
    if argv[:3]!=['/bin/busybox','sh','-c'] or len(argv)!=4:return False
    script=argv[3]
    if not isinstance(script,str) or any(c in script for c in '\r\n'):return False
    try:
        if shlex.split(script) in direct:return True
    except ValueError:return False
    # Exact task-root wrapper only. This is not a general shell interpreter:
    # no variables, comments, extra commands, pipes, backgrounding or file redirects.
    return re.fullmatch(r'[ \t]*(?:cd[ \t]+/workspace[ \t]*&&[ \t]*)?'
        r'cargo[ \t]+test[ \t]+--offline(?:[ \t]+--locked)?'
        r'(?:[ \t]+2>&1)?[ \t]*',script) is not None


def manifest(root):
    root = Path(root)
    result = {}
    for path in sorted(root.rglob('*')):
        if path.is_symlink():
            raise ValueError('source evidence requires regular files')
        if path.is_file():
            result[path.relative_to(root).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    if not result:
        raise ValueError('empty source evidence')
    return result


def capture(workspace):
    with tempfile.TemporaryDirectory(prefix='hrns-tested-source-') as temporary:
        destination = Path(temporary) / 'tree'
        workspace.export(destination, exclude_build_outputs=True)
        return manifest(destination)


def matches(receipt, final):
    if not isinstance(receipt, dict) or not final:
        return False
    before, after = receipt.get('before'), receipt.get('after')
    if not isinstance(before, dict) or not before or not isinstance(after, dict):
        return False
    # Cargo can generate/update its lock while running. Everything else must
    # already be present before the check, and all post-check bytes must survive.
    authored = lambda tree: {k: v for k, v in tree.items() if k != 'Cargo.lock'}
    return after == final and authored(before) == authored(after)
