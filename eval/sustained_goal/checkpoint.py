"""Bounded task-source/operational checkpoints, not a full agent-memory restore.

Call only after the registered adapter has stopped its process group. This module
refuses an active/unresolved adapter and detects source changes during capture.
It is an evaluator filesystem boundary, not an operating-system sandbox.
"""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import stat


EXCLUDED = {'.git', 'target', 'node_modules'}


class Changed(RuntimeError):
    pass


def signature(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def inventory(directory_fd, prefix='', result=None, exclude=True):
    result = {} if result is None else result
    if prefix.count('/') > 32:
        raise ValueError('checkpoint depth limit exceeded')
    with os.scandir(directory_fd) as iterator:
        for entry in iterator:
            if len(result) >= 25000:
                raise ValueError('checkpoint entry limit exceeded')
            name = entry.name
            if exclude and not prefix and name in EXCLUDED:
                continue
            path = prefix+name
            info = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
            if stat.S_ISDIR(info.st_mode):
                child = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=directory_fd)
                try:
                    result[path+'/'] = signature(os.fstat(child))
                    inventory(child, path+'/', result, exclude)
                finally:
                    os.close(child)
            elif stat.S_ISREG(info.st_mode):
                result[path] = signature(info)
            else:
                raise ValueError('symlink or special file in checkpoint: '+path)
    return result


def read_file(root_fd, relative, expected, limit):
    parts = relative.split('/')
    descriptor = os.dup(root_fd)
    try:
        for part in parts[:-1]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=descriptor)
            os.close(descriptor); descriptor = child
        file = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=descriptor)
        try:
            if not stat.S_ISREG(os.fstat(file).st_mode) or signature(os.fstat(file)) != expected:
                raise Changed('file replaced before read: '+relative)
            data = bytearray()
            while len(data) <= limit:
                chunk = os.read(file, min(65536, limit+1-len(data)))
                if not chunk:
                    break
                data.extend(chunk)
            if len(data) > limit:
                raise ValueError('checkpoint file limit exceeded')
            if signature(os.fstat(file)) != expected:
                raise Changed('file changed during read: '+relative)
            return bytes(data)
        finally:
            os.close(file)
    finally:
        os.close(descriptor)


def capture(workspace, adapter_private, destination, max_files=20000, max_bytes=64*1024*1024, max_file_bytes=8*1024*1024, *, quiescence_guard=None):
    workspace, private, destination = map(lambda p: Path(p).absolute(), [workspace, adapter_private, destination])
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    if destination.resolve().is_relative_to(workspace.resolve()):
        raise ValueError('checkpoint must live outside workspace')
    # Keep the same exclusion lock for the entire capture. No CLI invocation can
    # begin through this adapter until the checkpoint is finished.
    with (private/'adapter.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        profile_path = private/'profile.json'
        native = profile_path.exists() and json.loads(profile_path.read_text()).get('kind') == 'native_queue_goal_transport_v1'
        if native and quiescence_guard is None:
            raise Changed('native goal checkpoint requires parent, executor and wallet quiescence')
        native_receipt = quiescence_guard() if quiescence_guard else None
        state_path = private/'adapter-state.json'
        state = json.loads(state_path.read_text()) if state_path.exists() else {}
        if state.get('active_attempt') is not None:
            raise Changed('active or unresolved adapter attempt')
        root_fd = os.open(workspace, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        pending = destination.with_name(destination.name+'.pending')
        try:
            before = inventory(root_fd)
            files = [path for path in before if not path.endswith('/')]
            if len(files) > max_files or sum(before[path][3] for path in files) > max_bytes:
                raise ValueError('checkpoint aggregate limit exceeded')
            pending.mkdir()  # Preserve incomplete captures; never overwrite one.
            source = pending/'workspace'; source.mkdir()
            records = {}
            total = 0
            for path in files:
                data = read_file(root_fd, path, before[path], max_file_bytes)
                total += len(data)
                if total > max_bytes:
                    raise ValueError('checkpoint aggregate limit exceeded')
                target = source/path; target.parent.mkdir(parents=True, exist_ok=True)
                with target.open('xb') as stream:
                    stream.write(data)
                target.chmod(stat.S_IMODE(before[path][2]) & 0o777)
                records[path] = dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest(),
                                     mode=stat.S_IMODE(before[path][2]) & 0o777)
            after = inventory(root_fd)
            if before != after:
                raise Changed('workspace changed during checkpoint')
            for path in before:
                if path.endswith('/'):
                    (source/path).mkdir(parents=True, exist_ok=True)
            manifest = dict(kind='sustained_goal_checkpoint_v1', files=records, directories=sorted(p for p in before if p.endswith('/')),
                            total_bytes=total, excluded_root_names=sorted(EXCLUDED), adapter_state=state,
                            scope='task source and operational data; excludes build output and git; not full agent-state restore')
            (pending/'manifest.json').write_text(json.dumps(manifest, sort_keys=True, indent=2)+'\n')
            if quiescence_guard and quiescence_guard() != native_receipt:
                raise Changed('native quiescence changed during checkpoint')
            if native_receipt is not None:
                manifest['native_quiescence'] = native_receipt
                (pending/'manifest.json').write_text(json.dumps(manifest, sort_keys=True, indent=2)+'\n')
            # The controller owns destination's parent and serializes capture.
            if destination.exists():
                raise FileExistsError(destination)
            pending.rename(destination)
            return manifest
        finally:
            os.close(root_fd)


def verify(checkpoint):
    checkpoint = Path(checkpoint)
    manifest = json.loads((checkpoint/'manifest.json').read_text())
    descriptor = os.open(checkpoint/'workspace', os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        entries = inventory(descriptor, exclude=False)
        observed = {name for name in entries if not name.endswith('/')}
        if observed != set(manifest['files']):
            raise Changed('checkpoint file inventory mismatch')
        if sorted(name for name in entries if name.endswith('/')) != manifest['directories']:
            raise Changed('checkpoint directory inventory mismatch')
        total = 0
        for path, record in manifest['files'].items():
            data = read_file(descriptor, path, entries[path], record['bytes'])
            if len(data) != record['bytes'] or hashlib.sha256(data).hexdigest() != record['sha256']:
                raise Changed('checkpoint hash mismatch: '+path)
            if stat.S_IMODE(entries[path][2]) & 0o777 != record['mode']:
                raise Changed('checkpoint file mode mismatch: '+path)
            total += len(data)
        if total != manifest['total_bytes']:
            raise Changed('checkpoint byte count mismatch')
    finally:
        os.close(descriptor)
    return manifest
