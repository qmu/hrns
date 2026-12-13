"""Per-workspace Unix executor service; no credentials or inference socket required."""
import argparse
import fcntl
import json
import os
import secrets
from pathlib import Path
import socket
import socketserver
import signal
import stat
import struct
import sys
import tempfile
import time

# Historical evaluator only. Its Python dependencies are evaluation modules.
sys.path.insert(0, str(Path(__file__).resolve().parent / "legacy_control"))

from wire_json import unique_keys, reject_constant
from executor import command, execute, ExecutorError, workspace_limits
from executor_recovery import recover
from evaluation_checkpoint import Checkpoint

LIMIT = 1024 * 1024


def read_exact(client, size, deadline):
    data = bytearray()
    while len(data) < size:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise ExecutorError("executor request deadline exceeded")
        client.settimeout(remaining)
        part = client.recv(size - len(data))
        if not part:
            raise ExecutorError("executor client disconnected")
        data.extend(part)
    return bytes(data)


def disconnected(client):
    try:
        # This protocol permits exactly one request. Extra data also cancels it.
        client.recv(1, socket.MSG_PEEK | socket.MSG_DONTWAIT)
        return True
    except BlockingIOError:
        return False
    except OSError:
        return True


def validate_request(body):
    if not isinstance(body, dict) or set(body) != {"argv", "timeout_secs", "output_limit"}:
        raise ExecutorError("unsupported executor fields")
    if (type(body["timeout_secs"]) is not int or not 1 <= body["timeout_secs"] <= 3600
            or type(body["output_limit"]) is not int or not 1 <= body["output_limit"] <= 1024 * 1024):
        raise ExecutorError("invalid executor request limits")
    argv = body["argv"]
    if (not isinstance(argv, list) or not argv or len(argv) > 128
            or any(not isinstance(a, str) or "\x00" in a for a in argv)
            or sum(len(a.encode()) for a in argv) > 32768):
        raise ExecutorError("invalid executor arguments")


def receipt(parent, name, data):
    descriptor, path = tempfile.mkstemp(prefix=".executor-", dir=parent)
    try:
        with os.fdopen(descriptor, "w") as stream:
            json.dump(data, stream)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(path, parent / name)
        directory = os.open(parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if os.path.exists(path):
            os.unlink(path)


def serve(args):
    args.root = args.root.resolve(strict=True)
    args.socket = args.socket.absolute()
    parent = args.socket.parent
    metadata = parent.lstat()
    if (not stat.S_ISDIR(metadata.st_mode) or metadata.st_uid != os.getuid()
            or stat.S_IMODE(metadata.st_mode) & 0o077
            or parent.resolve().is_relative_to(args.root)):
        raise ExecutorError("executor socket requires a private directory outside workspace")
    workspace_mib = getattr(args, "workspace_mib", None)
    workspace_inodes = getattr(args, "workspace_inodes", None)
    workspace_limits(workspace_mib, workspace_inodes)
    command(str(args.docker), args.image, args.root, ["true"], "hrns-exec-" + "0" * 32,
            args.uid, args.gid, args.memory, args.wall)
    lock = os.open(parent / "executor.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        meta = os.fstat(lock)
        if not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid() or meta.st_nlink != 1 or meta.st_mode & 0o077:
            raise ExecutorError("executor lock is unsafe")
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        recover(parent, str(args.docker), receipt)
        try:
            old_socket = args.socket.lstat()
        except FileNotFoundError:
            pass
        else:
            if not stat.S_ISSOCK(old_socket.st_mode) or old_socket.st_uid != os.getuid():
                raise ExecutorError("unsafe stale executor socket")
            args.socket.unlink()
        owner = secrets.token_hex(32)
        poisoned = False
        stopping = False
        try:
            checkpoint = Checkpoint(getattr(args, "checkpoint_nonce", None),
                                    lambda value: receipt(parent, "checkpoint.json", value),
                                    disconnected, lambda: stopping, args.wall)
        except ValueError as error:
            raise ExecutorError(str(error)) from error

        def stop(_signal, _frame):
            nonlocal stopping
            stopping = True

        signal.signal(signal.SIGTERM, stop)
        signal.signal(signal.SIGINT, stop)

        class Handler(socketserver.BaseRequestHandler):
            def handle(self):
                nonlocal poisoned
                self.request.settimeout(5)
                try:
                    if poisoned:
                        raise ExecutorError("executor stopped after unconfirmed cleanup")
                    deadline = time.monotonic() + 5
                    size = struct.unpack("!I", read_exact(self.request, 4, deadline))[0]
                    if size > LIMIT:
                        raise ExecutorError("executor frame exceeds limit")
                    body = json.loads(read_exact(self.request, size, deadline),
                                      object_pairs_hook=unique_keys, parse_constant=reject_constant)
                    validate_request(body)
                    # Timeout mode would make MSG_DONTWAIT run through Python's timeout
                    # machinery; use a genuinely nonblocking socket for disconnect checks.
                    self.request.setblocking(False)
                    result = checkpoint(self.request, body)
                    if result is None:
                        poisoned = True
                        result = execute(str(args.docker), args.image, args.root, body["argv"],
                                         uid=args.uid, gid=args.gid, memory=args.memory,
                                         wall=min(body["timeout_secs"], args.wall),
                                         output_limit=min(body["output_limit"], 65536),
                                         cancelled=lambda: stopping or disconnected(self.request),
                                         on_container=lambda name: receipt(parent, "active.json", {
                                             "container": name, "owner": owner, "status": "pending"}),
                                         owner=owner, workspace_mib=workspace_mib,
                                         workspace_inodes=workspace_inodes)
                        if result["cleanup_confirmed"]:
                            receipt(parent, "active.json", {"container": result["container"],
                                    "owner": owner, "status": "removed"})
                            poisoned = False
                        receipt(parent, "last-result.json", {
                            key: result.get(key) for key in
                            ("container", "cleanup_confirmed", "exit_code", "timed_out", "wall_seconds")})
                        if poisoned:
                            result = {"error": "executor cleanup unconfirmed; service stopped"}
                except (OSError, ExecutorError, ValueError, TypeError, RecursionError):
                    result = {"error": "executor rejected or failed the request"}
                data = json.dumps(result, ensure_ascii=False).encode()
                if len(data) > LIMIT:
                    data = b'{"error":"executor response exceeded limit"}'
                try:
                    self.request.settimeout(5)
                    self.request.sendall(struct.pack("!I", len(data)) + data)
                except OSError:
                    pass

        old_mask = os.umask(0o077)
        try:
            server = socketserver.UnixStreamServer(str(args.socket), Handler)
        finally:
            os.umask(old_mask)
        try:
            print("Executor ready", flush=True)
            with server:
                server.timeout = 0.1
                while not stopping:
                    server.handle_request()
        finally:
            args.socket.unlink(missing_ok=True)
    finally:
        os.close(lock)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--socket", type=Path, required=True)
    parser.add_argument("--docker", type=Path, required=True)
    parser.add_argument("--image", required=True)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--uid", type=int, default=os.getuid() or 65532)
    parser.add_argument("--gid", type=int, default=os.getgid() or 65532)
    parser.add_argument("--memory", type=int, default=128)
    parser.add_argument("--wall", type=int, default=30)
    parser.add_argument("--workspace-mib", type=int, help="require a capacity-bounded tmpfs workspace")
    parser.add_argument("--workspace-inodes", type=int, help="require an inode-bounded tmpfs workspace")
    parser.add_argument("--checkpoint-nonce", help="trusted evaluation hook capability; absent in normal deployment")
    args = parser.parse_args()
    try:
        serve(args)
    except (OSError, ExecutorError):
        parser.exit(2, "executor could not start with the supplied policy\n")


if __name__ == "__main__":
    main()
