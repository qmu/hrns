"""Parent-owned immutable UTF-8 artifacts; bounded reads, no child-chosen paths.

Prepare digest-named regular files outside the workspace in a private directory.
The trusted parent must keep granted files immutable and exclude child writers.
Reuse one reader across child restarts to preserve the task's read allowance.
This is a read service, not an artifact writer, garbage collector or sandbox.
"""
import codecs
import hashlib
import os
from pathlib import Path
import re
import stat


class ArtifactReader:
    def __init__(self, directory, allowed, *, max_pages=32, max_bytes=65536):
        ids = list(allowed)
        if (len(ids) > 16 or any(not self.valid_id(i) for i in ids) or len(set(ids)) != len(ids)
                or type(max_pages) is not int or not 1 <= max_pages <= 32
                or type(max_bytes) is not int or not 1 <= max_bytes <= 65536):
            raise ValueError("invalid artifact grant or allowance")
        self.files = {}
        self.pages_remaining, self.bytes_remaining = max_pages, max_bytes
        self.closed = False
        root = os.open(Path(directory), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        try:
            info = os.fstat(root)
            if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
                raise ValueError("private owned artifact directory required")
            for identity in ids:
                fd = os.open(identity, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=root)
                try:
                    before = os.fstat(fd)
                    if (not stat.S_ISREG(before.st_mode) or before.st_uid != os.getuid()
                            or before.st_nlink != 1 or stat.S_IMODE(before.st_mode) != 0o400
                            or not 0 <= before.st_size <= 8 * 1024 * 1024):
                        raise ValueError("invalid immutable artifact")
                    digest = hashlib.sha256()
                    decoder = codecs.getincrementaldecoder("utf-8")()
                    offset = 0
                    while offset < before.st_size:
                        data = os.pread(fd, min(65536, before.st_size - offset), offset)
                        if not data: raise ValueError("artifact ended during verification")
                        digest.update(data)
                        decoder.decode(data)
                        offset += len(data)
                    decoder.decode(b"", final=True)
                    if digest.hexdigest() != identity or self.signature(os.fstat(fd)) != self.signature(before):
                        raise ValueError("artifact integrity mismatch")
                    self.files[identity] = (fd, self.signature(before), before.st_size)
                except BaseException:
                    os.close(fd)
                    raise
        except BaseException:
            self.close()
            raise
        finally:
            os.close(root)

    @staticmethod
    def valid_id(value):
        return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None

    @staticmethod
    def signature(info):
        return (info.st_dev, info.st_ino, info.st_uid, info.st_mode, info.st_nlink,
                info.st_size, info.st_mtime_ns, info.st_ctime_ns)

    def read(self, request):
        if self.closed: raise ValueError("artifact reader closed")
        if (not isinstance(request, dict) or set(request) != {"id", "offset", "limit"}
                or not self.valid_id(request["id"])
                or type(request["offset"]) is not int or request["offset"] < 0
                or type(request["limit"]) is not int or not 4 <= request["limit"] <= 4096):
            raise ValueError("invalid artifact page request")
        if request["id"] not in self.files:
            raise PermissionError("artifact not granted")
        fd, signature, size = self.files[request["id"]]
        offset, limit = request["offset"], request["limit"]
        if offset > size: raise ValueError("artifact offset beyond EOF")
        if self.pages_remaining <= 0 or min(limit, size-offset) > self.bytes_remaining:
            raise ValueError("artifact read allowance exhausted")
        self.pages_remaining -= 1
        if self.signature(os.fstat(fd)) != signature: raise ValueError("artifact changed")
        data = os.pread(fd, min(limit, size-offset), offset)
        if len(data) != min(limit, size-offset): raise ValueError("artifact short read")
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError as error:
            if error.reason != "unexpected end of data" or error.end != len(data):
                raise ValueError("artifact offset is not a UTF-8 boundary") from None
            data = data[:error.start]
            text = data.decode("utf-8")
        if self.signature(os.fstat(fd)) != signature: raise ValueError("artifact changed")
        self.bytes_remaining -= len(data)
        next_offset = offset + len(data)
        return dict(id=request["id"], offset=offset, next_offset=next_offset,
                    total_bytes=size, content=text, eof=next_offset == size)

    def reply(self, request):
        """A bounded tool refusal; do not expose parent paths or storage errors."""
        try:
            return self.read(request)
        except (ValueError, PermissionError, OSError):
            return {"error": "artifact_unavailable"}

    def close(self):
        if not self.closed:
            self.closed = True
            for fd, _, _ in self.files.values(): os.close(fd)
            self.files.clear()

    def __enter__(self): return self
    def __exit__(self, *_): self.close()
