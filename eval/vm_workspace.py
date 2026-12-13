"""Bounded text workspace input for the development-only readonly VM executor."""
import os
import stat
import hashlib


class SnapshotError(ValueError):
    pass


def snapshot(root, *, binary_digests=False):
    """Pin directories/files, reject links, and omit only root .hrns session state.

    This detects changes during collection, not changes after returning. The caller
    must prevent concurrent writers or compare another snapshot after execution.
    """
    if type(binary_digests) is not bool:
        raise SnapshotError('invalid inventory mode')
    # Text mode remains the original VM export contract. The Docker grader needs
    # streamed digests so ordinary compiled artifacts need not be UTF-8 or loaded.
    file_limit = 16 * 1024 * 1024 if binary_digests else 1024 * 1024
    total_limit = 32 * 1024 * 1024 if binary_digests else 8 * 1024 * 1024
    files = {}
    total = 0
    inodes = 0
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK

    def identity(info):
        return (info.st_dev, info.st_ino, info.st_mode, info.st_nlink,
                info.st_size, info.st_mtime_ns, info.st_ctime_ns)

    def directory_names(directory, prefix, available):
        names, admitted = [], 0
        with os.scandir(directory) as entries:
            for entry in entries:
                if not prefix and entry.name == '.hrns':
                    names.append(entry.name)
                    continue
                if admitted >= available:
                    raise SnapshotError('workspace inventory exceeds bound')
                admitted += 1
                names.append(entry.name)
        return sorted(names)

    def walk(directory, prefix):
        nonlocal total, inodes
        before = os.fstat(directory)
        # Do not materialize an unbounded directory before checking its limit.
        available = 256 - inodes
        names = directory_names(directory, prefix, available)
        for name in names:
            if not prefix and name == '.hrns':
                continue
            inodes += 1
            path = prefix + (name,)
            if inodes > 256 or len(path) > 32 or len('/'.join(path).encode()) > 1024:
                raise SnapshotError('workspace inventory exceeds bound')
            observed = os.stat(name, dir_fd=directory, follow_symlinks=False)
            is_directory = stat.S_ISDIR(observed.st_mode)
            if not is_directory and (not stat.S_ISREG(observed.st_mode) or observed.st_nlink != 1):
                raise SnapshotError('workspace requires unlinked regular files and directories')
            fd = os.open(name, flags | (os.O_DIRECTORY if is_directory else 0), dir_fd=directory)
            try:
                current = os.fstat(fd)
                if identity(current) != identity(observed):
                    raise SnapshotError('workspace changed during snapshot')
                if is_directory:
                    walk(fd, path)
                else:
                    if len(files) >= 128 or current.st_size > file_limit:
                        raise SnapshotError('workspace file limit exceeded')
                    data = bytearray()
                    digest = hashlib.sha256() if binary_digests else None
                    size = 0
                    while True:
                        chunk = os.read(fd, min(65536, file_limit + 1 - size))
                        if not chunk:
                            break
                        size += len(chunk)
                        if digest is not None:
                            digest.update(chunk)
                        else:
                            data.extend(chunk)
                        if size > file_limit:
                            raise SnapshotError('workspace file grew beyond bound')
                    total += size
                    if total > total_limit:
                        raise SnapshotError('workspace byte limit exceeded')
                    if digest is not None:
                        files['/'.join(path)] = dict(sha256=digest.hexdigest(), bytes=size)
                    else:
                        try:
                            files['/'.join(path)] = bytes(data).decode('utf8')
                        except UnicodeDecodeError as error:
                            raise SnapshotError('VM text snapshot requires UTF-8') from error
                if identity(os.fstat(fd)) != identity(current):
                    raise SnapshotError('workspace changed during snapshot')
                if identity(os.stat(name, dir_fd=directory, follow_symlinks=False)) != identity(current):
                    raise SnapshotError('workspace entry replaced during snapshot')
            finally:
                os.close(fd)
        if identity(os.fstat(directory)) != identity(before) or directory_names(directory, prefix, available) != names:
            raise SnapshotError('workspace directory changed during snapshot')

    descriptor = os.open(root, flags | os.O_DIRECTORY)
    try:
        walk(descriptor, ())
    finally:
        os.close(descriptor)
    return files
