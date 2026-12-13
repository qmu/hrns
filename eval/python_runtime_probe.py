"""Loaded native-file lower bound for the Python OAuth controller, not a full image inventory."""
import hashlib
import importlib
import json
import os
from pathlib import Path
import platform
import stat
import sys
import sysconfig
import tempfile


def inventory(paths):
    paths = list(paths)
    if len(paths) > 1024:
        raise ValueError("runtime inventory exceeds file-count bound")
    seen, files = set(), []
    for path in sorted(set(Path(p).resolve(strict=True) for p in paths)):
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(descriptor, "rb") as stream:
            before = os.fstat(stream.fileno())
            if not stat.S_ISREG(before.st_mode) or before.st_size > 64 * 1024 * 1024:
                raise ValueError("runtime file is not bounded and regular")
            key = before.st_dev, before.st_ino
            if key in seen:
                continue
            digest = hashlib.sha256()
            count = 0
            while chunk := stream.read(65536):
                count += len(chunk)
                if count > 64 * 1024 * 1024:
                    raise ValueError("runtime file grew beyond bound")
                digest.update(chunk)
            after = os.fstat(stream.fileno())
            if (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (after.st_size, after.st_mtime_ns, after.st_ctime_ns) or count != after.st_size:
                raise ValueError("runtime file changed during observation")
        seen.add(key)
        files.append({"path": str(path), "bytes": count, "sha256": digest.hexdigest()})
    return files


def observe():
    sys.path.insert(0, str(Path(__file__).resolve().parent / "legacy_control"))
    # Module imports define the controller; they do not construct a Store,
    # read credentials, refresh a token, or send a network request.
    for name in ("auth", "broker"):
        importlib.import_module(name)
    paths = {Path(sys.executable).resolve()}
    for candidate in (Path(sys.base_prefix) / "Python",
                      Path(sysconfig.get_config_var("LIBDIR") or "") / (sysconfig.get_config_var("LDLIBRARY") or "")):
        if candidate.is_file():
            paths.add(candidate.resolve())
    for module in list(sys.modules.values()):
        path = getattr(module, "__file__", None)
        if isinstance(path, str) and path.endswith((".so", ".dylib")):
            paths.add(Path(path))
    files = inventory(paths)
    total = sum(item["bytes"] for item in files)
    return {"kind": "python_controller_loaded_native_file_lower_bound", "platform": platform.platform(),
            "machine": platform.machine(), "python_version": platform.python_version(), "files": files,
            "native_file_lower_bound_bytes": total, "proposed_distribution_limit_bytes": 10 * 1024 * 1024,
            "host_lower_bound_exceeds_proposed_limit": total > 10 * 1024 * 1024,
            "credentials_read": False, "network_requests": 0, "formal_resource_gate": "inconclusive",
            "limitations": ["host-platform observation, not Linux ARM64 or Pi hardware",
                            "excludes Python sources, additional dependent shared libraries, Rust worker and tool executor",
                            "hardlinked files deduplicated; deployment may duplicate them",
                            "no peak-memory or full deployable-image measurement"]}


def main():
    report = observe()
    directory = Path(tempfile.mkdtemp(prefix="hrns-python-runtime-", dir="/tmp")).resolve()
    descriptor = os.open(directory / "run-report.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w") as stream:
        json.dump(report, stream, indent=2)
        stream.flush()
        os.fsync(stream.fileno())
    print(json.dumps({key: value for key, value in report.items() if key != "files"}, indent=2))
    print("Protected run directory: " + str(directory))


if __name__ == "__main__":
    main()
