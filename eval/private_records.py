"""Bounded private evaluation JSON records; no authentication or provider service."""
import json
import os
from pathlib import Path
import stat
import tempfile
from receipt_io import unique

LIMIT = 1024 * 1024


class PrivateRecords:
    def __init__(self, directory):
        self.directory = Path(directory).absolute()
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        self._directory()

    def _directory(self):
        info = self.directory.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError('unsafe evaluation record directory')

    def _path(self, name):
        if not isinstance(name, str) or not name or Path(name).name != name or name in ('.', '..') or '\0' in name:
            raise ValueError('evaluation record must be a filename')
        self._directory()
        return self.directory / name

    def load(self, name):
        path = self._path(name)
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except FileNotFoundError:
            return None
        with os.fdopen(fd, 'rb') as stream:
            info = os.fstat(stream.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                    or info.st_mode & 0o077 or info.st_nlink != 1 or info.st_size > LIMIT):
                raise ValueError('unsafe evaluation record')
            body = stream.read(LIMIT + 1)
        if len(body) > LIMIT:
            raise ValueError('evaluation record exceeds limit')
        return json.loads(body, object_pairs_hook=unique)

    def save(self, name, value):
        destination = self._path(name)
        body = json.dumps(value, allow_nan=False).encode()
        if len(body) > LIMIT:
            raise ValueError('evaluation record exceeds limit')
        fd, temporary = tempfile.mkstemp(prefix='.evaluation-', dir=self.directory)
        try:
            with os.fdopen(fd, 'wb') as stream:
                stream.write(body);stream.flush();os.fsync(stream.fileno())
            os.replace(temporary, destination)
            descriptor = os.open(self.directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:os.fsync(descriptor)
            finally:os.close(descriptor)
        finally:
            if os.path.lexists(temporary):os.unlink(temporary)
