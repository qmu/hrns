"""Development-only readonly Node VM executor; fixed workspace, no local execution fallback."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import signal
import socketserver
import stat
import struct
import tempfile
import time

from arm64_vm_probe import main as probe
from legacy_executor_server import read_exact, disconnected, receipt, LIMIT, validate_request as validate_frame
from evaluation_checkpoint import Checkpoint
from executor import ExecutorError
from wire_json import unique_keys, reject_constant
from vm_workspace import snapshot
from vm_executor_protocol import validate_request, response


def serve(args):
    root = args.root.resolve(strict=True)
    parent = args.socket.parent.resolve(strict=True)
    endpoint = parent / args.socket.name
    meta = parent.stat()
    if (meta.st_uid != os.getuid() or meta.st_mode & 0o077 or parent.is_relative_to(root)):
        raise ValueError('socket directory must be private and outside workspace')
    lock = os.open(parent / 'vm-executor.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    server = None
    try:
        meta = os.fstat(lock)
        if not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid() or meta.st_nlink != 1 or meta.st_mode & 0o077:
            raise ValueError('unsafe executor lock')
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        # No blind stale-socket removal or PID-based cleanup. A fresh run directory
        # is required after crashes until its processes have been inspected.
        if os.path.lexists(endpoint) or os.path.lexists(parent / 'vm-active.json'):
            raise ValueError('existing endpoint or unfinished VM receipt requires operator inspection')
        stopping = False
        poisoned = False

        checkpoint = Checkpoint(getattr(args, "checkpoint_nonce", None),
                                lambda value: receipt(parent, "checkpoint.json", value),
                                disconnected, lambda: stopping, 10)

        def stop(_signal, _frame):
            nonlocal stopping
            stopping = True

        old_handlers = {sig: signal.signal(sig, stop) for sig in (signal.SIGTERM, signal.SIGINT)}

        class Handler(socketserver.BaseRequestHandler):
            def handle(self):
                nonlocal poisoned
                result = {'error': 'VM executor rejected or failed the request'}
                try:
                    if poisoned or stopping:
                        raise ValueError('VM executor stopped')
                    deadline = time.monotonic() + 5
                    size = struct.unpack('!I', read_exact(self.request, 4, deadline))[0]
                    if size > LIMIT:
                        raise ValueError('executor frame too large')
                    request = json.loads(read_exact(self.request, size, deadline), object_pairs_hook=unique_keys, parse_constant=reject_constant)
                    validate_frame(request)
                    self.request.setblocking(False)
                    checkpoint_result = checkpoint(self.request, request)
                    if checkpoint_result is not None:
                        self.request.settimeout(5)
                        data = json.dumps(checkpoint_result).encode()
                        self.request.sendall(struct.pack('!I', len(data)) + data)
                        return
                    validate_request(request)
                    files = snapshot(root)
                    self.request.setblocking(False)
                    cancelled = lambda: stopping or disconnected(self.request)
                    if cancelled():
                        return
                    poisoned = True
                    receipt(parent, 'vm-active.json', {'status': 'pending'})
                    reports = []
                    with tempfile.TemporaryDirectory(prefix='vm-request-', dir=parent) as temporary:
                        spec = Path(temporary) / 'spec.json'
                        spec.write_text(json.dumps({'argv': request['argv'], 'files': files}, ensure_ascii=False))
                        probe(['--bundle', str(args.bundle), '--zig', str(args.zig),
                               '--node-runtime', str(args.node_runtime), '--exec-spec', str(spec)],
                              cancelled=cancelled, report_sink=lambda report, directory: reports.append((report, directory)))
                    report, directory = reports[0]
                    if report['capture_cleanup_confirmed'] is True:
                        receipt(parent, 'vm-last.json', {'run_directory': str(directory),
                                'qemu_exit_code': report['qemu_exit_code'], 'error_kind': report['error_kind']})
                        (parent / 'vm-active.json').unlink()
                        directory_fd = os.open(parent, os.O_RDONLY | os.O_DIRECTORY)
                        try:
                            os.fsync(directory_fd)
                        finally:
                            os.close(directory_fd)
                        poisoned = False
                    if files != snapshot(root):
                        raise ValueError('workspace changed while VM command ran')
                    result = response(report, request['output_limit'])
                except (OSError, ValueError, TypeError, RecursionError, ExecutorError, IndexError):
                    pass
                except Exception:
                    # Compiler/capture errors leave the pending receipt and stop
                    # further work. No claim that a missing report proves cleanup.
                    poisoned = True
                data = json.dumps(result, ensure_ascii=False).encode()
                if len(data) > LIMIT:
                    data = b'{"error":"VM response exceeds frame limit"}'
                try:
                    self.request.settimeout(5)
                    self.request.sendall(struct.pack('!I', len(data)) + data)
                except OSError:
                    pass

        old_mask = os.umask(0o077)
        try:
            server = socketserver.UnixStreamServer(str(endpoint), Handler)
        finally:
            os.umask(old_mask)
        inode = endpoint.lstat().st_ino
        try:
            print('Readonly Node VM executor ready', flush=True)
            server.timeout = .1
            while not stopping:
                server.handle_request()
        finally:
            server.server_close()
            if endpoint.lstat().st_ino == inode:
                endpoint.unlink()
            for sig, handler in old_handlers.items():
                signal.signal(sig, handler)
    finally:
        os.close(lock)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('root', 'socket', 'bundle', 'zig', 'node-runtime'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument("--checkpoint-nonce", help="trusted evaluation-only checkpoint capability")
    args = parser.parse_args()
    try:
        serve(args)
    except (OSError, ValueError):
        parser.exit(2, 'VM executor could not start with supplied policy\n')


if __name__ == '__main__':
    main()
