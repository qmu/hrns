"""Experimental macOS evaluation boundary for the native goal parent.

The parent owns a private queue. Untrusted commands MUST use the separate native
executor, never host children that inherit these queue permissions. This profile
allows exec only of registered trusted binaries and does not map workspace code.
"""
import hashlib
from pathlib import Path
import stat
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from macos_client_sandbox import profile, quoted, command


class NativeParentSandbox:
    def __init__(self, transport, path, *, probe_binaries=()):
        self.path = Path(path).resolve()
        sockets = []
        for key in ('broker_socket', 'executor_socket'):
            raw = transport.config.get(key)
            if not raw: raise ValueError('native parent requires budget and executor sockets')
            endpoint = Path(raw).resolve(strict=True)
            if not stat.S_ISSOCK(endpoint.stat().st_mode): raise ValueError('registered Unix socket required')
            sockets.append(endpoint)
        transport.queue.mkdir(mode=0o700, exist_ok=True)
        temporary = transport.private / 'tmp'; temporary.mkdir(mode=0o700, exist_ok=True)
        transport.env['TMPDIR'] = str(temporary)
        writes = [transport.workspace, transport.queue, Path(transport.env['HOME']), temporary]
        reads = [transport.binary, transport.private / 'worker.json', *map(Path, probe_binaries)]
        protected = [transport.private / name for name in ('profile.json', 'job.json', 'terminal.json', 'submission-intent.json')]
        for allowed in (*reads, *writes):
            resolved = allowed.resolve(strict=True)
            if resolved.is_dir() and any(p.is_relative_to(resolved) for p in protected):
                raise ValueError('parent grant exposes evaluation controller records')
        for endpoint in (*sockets, self.path):
            if any(endpoint.is_relative_to(w.resolve()) for w in writes):
                raise ValueError('parent cannot rewrite a socket or its policy')
        text = profile(reads, writes, unix_sockets=sockets)
        # Do not inherit the generic client profile's host process-exec grant.
        trusted = [transport.binary.resolve(strict=True), *(Path(p).resolve(strict=True) for p in probe_binaries)]
        if any(p.is_relative_to(w.resolve()) for p in trusted for w in writes):
            raise ValueError('trusted executable cannot be candidate-writable')
        rule = '(allow process-exec ' + ' '.join('(literal ' + quoted(str(p)) + ')' for p in trusted) + ')'
        assert text.count('(allow process-exec)') == 1
        text = text.replace('(allow process-exec)', rule)
        if self.path.exists():
            if self.path.read_text() != text: raise ValueError('frozen native parent policy changed')
        else:
            with self.path.open('x') as stream: stream.write(text)
        self.sha256 = hashlib.sha256(text.encode()).hexdigest()
        transport.attach_boundary(self)

    def wrap(self, argv):
        if hashlib.sha256(self.path.read_bytes()).hexdigest() != self.sha256:
            raise ValueError('native parent policy changed')
        return command(argv[0], argv[1:], self.path)
