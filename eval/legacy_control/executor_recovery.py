"""Recover only a durably recorded executor container, never scan global names."""
import json
import os
from pathlib import Path
import re
import stat
import subprocess

from wire_json import unique_keys, reject_constant
from executor import ExecutorError


def recover(parent, docker, save):
    path = parent / "active.json"
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return
    with os.fdopen(fd, "rb") as stream:
        meta = os.fstat(stream.fileno())
        if (not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid()
                or meta.st_nlink != 1 or meta.st_mode & 0o077 or meta.st_size > 1024):
            raise ExecutorError("unsafe executor recovery record")
        try:
            record = json.loads(stream.read(1025), object_pairs_hook=unique_keys,
                                parse_constant=reject_constant)
        except (ValueError, UnicodeError) as error:
            raise ExecutorError("invalid executor recovery record") from error
    if (not isinstance(record, dict) or set(record) != {"container", "owner", "status"}
            or not isinstance(record["container"], str)
            or not re.fullmatch(r"hrns-exec-[a-f0-9]{32}", record["container"])
            or not isinstance(record["owner"], str)
            or not re.fullmatch(r"[a-f0-9]{64}", record["owner"])
            or record["status"] not in ("pending", "removed")):
        raise ExecutorError("invalid executor recovery record")
    if record["status"] == "removed":
        return
    environment = {"PATH": os.defpath, "HOME": str(Path.home())}
    try:
        inspected = subprocess.run(
            [docker, "container", "inspect", "--format",
             '{{ index .Config.Labels "io.hrns.executor.owner" }}', record["container"]],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            env=environment, timeout=10)
        if inspected.returncode or inspected.stdout != (record["owner"] + "\n").encode():
            # Absence is ambiguous: the killed supervisor may have had a create
            # request in flight. Never declare it safe merely from "not found".
            raise ExecutorError("executor recovery ownership or creation unresolved")
        removed = subprocess.run([docker, "rm", "--force", record["container"]],
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, env=environment, timeout=10)
        if removed.returncode:
            raise ExecutorError("executor recovery cleanup unconfirmed")
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ExecutorError("executor recovery unavailable") from error
    save(parent, "active.json", record | {"status": "removed"})
