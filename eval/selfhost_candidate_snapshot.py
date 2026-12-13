"""Copy candidate source as data for a fresh isolated build, with no candidate Git calls."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import stat


def copy_candidate_source(source, destination, max_bytes, max_entries):
    source, destination = Path(source), Path(destination)
    if not 0 < max_bytes <= 1024*1024*1024 or not 16 <= max_entries <= 1048576:
        raise ValueError('invalid candidate snapshot bounds')
    if destination.resolve().is_relative_to(source.resolve(strict=True)):
        raise ValueError('grade snapshot must stay outside candidate')
    source_fd = os.open(source, os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
    manifest, directories = {}, []
    total = entries = 0
    try:
        fcntl.flock(source_fd, fcntl.LOCK_EX|fcntl.LOCK_NB)
        destination.mkdir(mode=0o700)
        for directory, names, files, directory_fd in os.fwalk('.', dir_fd=source_fd, follow_symlinks=False):
            relative = Path(directory)
            names[:] = sorted(name for name in names if name not in ('.hrns','.git')
                and not (relative == Path('.') and name == 'target'))
            if len(relative.parts) >= 32:
                raise ValueError('candidate snapshot depth exceeds bound')
            for name in [*names, *sorted(files)]:
                if name in ('.hrns','.git') or (relative == Path('.') and name == 'target'):
                    continue
                path = relative/name
                if len(str(path).encode('utf-8')) > 1024:
                    raise ValueError('candidate snapshot path exceeds bound')
                entries += 1
                if entries > max_entries:
                    raise ValueError('candidate snapshot entry bound exceeded')
                before = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
                if stat.S_ISDIR(before.st_mode):
                    (destination/path).mkdir(mode=0o700)
                    directories.append((destination/path, before.st_mode&0o777))
                    continue
                if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
                    raise ValueError('candidate snapshot requires independent regular files')
                total += before.st_size
                if total > max_bytes:
                    raise ValueError('candidate snapshot byte bound exceeded')
                descriptor = os.open(name, os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC, dir_fd=directory_fd)
                with os.fdopen(descriptor, 'rb') as reader, (destination/path).open('xb') as writer:
                    opened = os.fstat(reader.fileno())
                    identity = lambda meta:(meta.st_dev,meta.st_ino,meta.st_size,meta.st_mtime_ns,meta.st_ctime_ns,meta.st_nlink)
                    if not stat.S_ISREG(opened.st_mode) or identity(opened) != identity(before):
                        raise ValueError('candidate file changed before snapshot')
                    digest = hashlib.sha256(); copied = 0
                    while chunk := reader.read(65536):
                        copied += len(chunk)
                        if copied > before.st_size:
                            raise ValueError('candidate file grew during snapshot')
                        digest.update(chunk); writer.write(chunk)
                    if copied != before.st_size or identity(os.fstat(reader.fileno())) != identity(before):
                        raise ValueError('candidate file changed during snapshot')
                (destination/path).chmod(before.st_mode&0o777)
                manifest[str(path)] = dict(bytes=copied,mode=before.st_mode&0o777,sha256=digest.hexdigest())
        for path, mode in reversed(directories):
            path.chmod(mode)
        encoded = json.dumps(manifest,sort_keys=True,separators=(',',':')).encode()
        return dict(kind='candidate_source_snapshot_v1',bytes=total,entries=entries,
                    files=manifest,sha256=hashlib.sha256(encoded).hexdigest())
    finally:
        fcntl.flock(source_fd, fcntl.LOCK_UN)
        os.close(source_fd)
