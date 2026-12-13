"""Bounded copies and exact-inventory cleanup of four trusted VM runtime files."""
from contextlib import contextmanager, ExitStack
import hashlib
import os
from pathlib import Path, PurePosixPath
import stat

FILES = ('usr/local/bin/node', 'lib/ld-musl-aarch64.so.1',
         'usr/lib/libstdc++.so.6', 'usr/lib/libgcc_s.so.1')
LIMIT = 128 * 1024 * 1024
CHUNK = 65536
DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
READ = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK


def identity(info):
    return [info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_nlink,
            info.st_size, info.st_mtime_ns, info.st_ctime_ns]


@contextmanager
def parent(root, name, *, create=False):
    descriptor = os.dup(root)
    try:
        for component in PurePosixPath(name).parts[:-1]:
            if create:
                try:
                    os.mkdir(component, 0o755, dir_fd=descriptor)
                except FileExistsError:
                    pass
            child = os.open(component, DIRECTORY, dir_fd=descriptor)
            os.close(descriptor)
            descriptor = child
        yield descriptor, PurePosixPath(name).name
    finally:
        os.close(descriptor)


def copy_runtime(source_root, destination_root):
    inventory = []
    source_root = Path(source_root).resolve(strict=True)
    source_fd = os.open(source_root, DIRECTORY)
    try:
        destination_fd = os.open(destination_root, DIRECTORY)
        try:
            for name in FILES:
                with parent(source_fd, name) as (directory, leaf):
                    descriptor = os.open(leaf, READ, dir_fd=directory)
                with os.fdopen(descriptor, 'rb') as source:
                    before = os.fstat(source.fileno())
                    if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or not 20 <= before.st_size <= LIMIT:
                        raise ValueError('invalid bounded runtime input')
                    header = source.read(20)
                    if header[:6] != b'\x7fELF\x02\x01' or header[18:20] != b'\xb7\0':
                        raise ValueError('expected Linux ARM64 runtime ELF')
                    with parent(destination_fd, name, create=True) as (directory, leaf):
                        output_fd = os.open(leaf, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                                            0o755, dir_fd=directory)
                    digest, total = hashlib.sha256(), 0
                    with os.fdopen(output_fd, 'wb') as output:
                        os.fchmod(output.fileno(), 0o755)
                        chunk = header
                        while chunk:
                            total += len(chunk)
                            if total > LIMIT:
                                raise ValueError('runtime input grew beyond bound')
                            digest.update(chunk)
                            if output.write(chunk) != len(chunk):
                                raise OSError('short runtime copy write')
                            chunk = source.read(CHUNK)
                        output.flush()
                        copied = os.fstat(output.fileno())
                    if total != before.st_size or identity(before) != identity(os.fstat(source.fileno())):
                        raise ValueError('runtime input changed during copy')
                    inventory.append({'path': name, 'bytes': total, 'sha256': digest.hexdigest(),
                                      'identity': identity(copied)})
            root = os.fstat(destination_fd)
            return {'source_directory': str(source_root), 'root_identity': [root.st_dev, root.st_ino], 'files': inventory}
        finally:
            os.close(destination_fd)
    finally:
        os.close(source_fd)


def remove_runtime_copies(root, inventory, *, cleanup_confirmed, retain=False):
    result = {'status': 'retained', 'removed_paths': [], 'logical_bytes_removed': 0}
    if cleanup_confirmed is not True:
        return result | {'reason': 'process_cleanup_unconfirmed'}
    if retain:
        return result | {'reason': 'operator_retention'}
    try:
        entries = inventory['files']
        if len(entries) != len(FILES) or {entry['path'] for entry in entries} != set(FILES):
            raise ValueError('unexpected runtime inventory')
        with ExitStack() as stack:
            root_fd = os.open(root, DIRECTORY)
            stack.callback(os.close, root_fd)
            info = os.fstat(root_fd)
            if [info.st_dev, info.st_ino] != inventory['root_identity'] or info.st_uid != os.getuid():
                raise ValueError('runtime root changed')
            verified = []
            # Verify the entire inventory before deleting anything. No recursion
            # and no stale-PID inference: the caller must confirm VM cleanup.
            for entry in entries:
                directory, leaf = stack.enter_context(parent(root_fd, entry['path']))
                descriptor = os.open(leaf, READ, dir_fd=directory)
                stream = stack.enter_context(os.fdopen(descriptor, 'rb'))
                before = os.fstat(stream.fileno())
                if (not stat.S_ISREG(before.st_mode) or before.st_nlink != 1
                        or before.st_uid != os.getuid() or identity(before) != entry['identity']
                        or before.st_size != entry['bytes'] or not 20 <= before.st_size <= LIMIT):
                    raise ValueError('runtime copy identity changed')
                digest, total = hashlib.sha256(), 0
                while chunk := stream.read(CHUNK):
                    total += len(chunk)
                    if total > entry['bytes']:
                        raise ValueError('runtime copy grew')
                    digest.update(chunk)
                if (total != entry['bytes'] or digest.hexdigest() != entry['sha256']
                        or identity(before) != identity(os.fstat(stream.fileno()))):
                    raise ValueError('runtime copy content changed')
                verified.append((directory, leaf, entry))
            for directory, leaf, entry in verified:
                if identity(os.stat(leaf, dir_fd=directory, follow_symlinks=False)) != entry['identity']:
                    raise ValueError('runtime copy replaced before removal')
                os.unlink(leaf, dir_fd=directory)
                result['removed_paths'].append(entry['path'])
                result['logical_bytes_removed'] += entry['bytes']
                os.fsync(directory)
        return result | {'status': 'removed', 'reason': 'confirmed_vm_cleanup'}
    except (OSError, ValueError, TypeError, KeyError):
        return result | {'status': 'partial' if result['removed_paths'] else 'retained',
                         'reason': 'copy_verification_or_removal_failed'}
