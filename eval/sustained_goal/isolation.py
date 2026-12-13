"""Experimental macOS candidate boundary for evaluation, not product runtime.

Candidate-owned client state is writable; controller receipts, wallet, future
messages and grades are NOT. Caller must register exact runtime paths and port.
"""
import hashlib
from pathlib import Path
import sys
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from macos_client_sandbox import profile, command


class CandidateSandbox:
    def __init__(self, adapter, policy, runtime_paths=(), compiler_root=None, developer_root=None, listen_port=None):
        self.path = Path(policy).absolute()
        if self.path.is_relative_to(adapter.workspace):
            raise ValueError('policy must be outside candidate workspace')
        address = urlsplit(adapter.endpoint)
        if address.hostname != '127.0.0.1' or not address.port:
            raise ValueError('registered IPv4 loopback gateway required')
        reads = [Path(adapter.binary).resolve(strict=True), *map(Path, runtime_paths)]
        writes = [adapter.workspace, *(Path(adapter.env[key]) for key in
                  ['HOME','XDG_CONFIG_HOME','XDG_DATA_HOME','XDG_CACHE_HOME','XDG_STATE_HOME','TMPDIR'])]
        write_files = []
        if adapter.arm == 'hrns':
            reads.append(adapter.private/'hrns.json')
            if getattr(adapter,'goal_plugin',None) is not None:reads.append(adapter.goal_plugin)
        elif adapter.arm == 'pi':
            writes.append(adapter.private/'pi-agent')
            write_files.append(adapter.private/'pi-session.jsonl')
        if compiler_root is not None:
            compiler_root = Path(compiler_root).resolve(strict=True)
            reads.append(compiler_root)
            adapter.env.update(RUSTC=str(compiler_root/'bin/rustc'), RUSTDOC=str(compiler_root/'bin/rustdoc'))
            cargo_home = Path(adapter.env['HOME'])/'.cargo'; cargo_home.mkdir(exist_ok=True)
            adapter.env.update(CARGO_HOME=str(cargo_home), CARGO_NET_OFFLINE='true')
            adapter.env['PATH'] = str(compiler_root/'bin')+':'+adapter.env['PATH']
        if developer_root is not None:
            reads.append(Path(developer_root).resolve(strict=True))
        reads.extend(Path(path) for path in ['/private/etc/ssl/openssl.cnf','/private/etc/ssl/cert.pem'] if Path(path).is_file())
        protected = [adapter.private/'adapter-state.json', adapter.private/'profile.json']
        for allowed in [*reads, *writes]:
            allowed = allowed.resolve(strict=True)
            if allowed.is_dir() and any(path.is_relative_to(allowed) for path in protected):
                raise ValueError('runtime grant exposes controller-owned adapter records')
        sockets=[p for p in [adapter.native_socket,adapter.executor_socket] if p]
        if any(Path(endpoint).is_relative_to(path.resolve()) for endpoint in sockets for path in writes):
            raise ValueError('candidate must not replace a parent socket')
        if any(self.path.resolve().is_relative_to(path.resolve()) for path in writes):
            raise ValueError('candidate must not be able to rewrite its policy')
        text = profile(reads, writes, outbound_ports=[address.port]+([listen_port] if listen_port else []),
                       listen_port=listen_port, write_files=write_files,
                       unix_sockets=sockets)
        # Executables built inside the task/client directories must run too.
        from macos_client_sandbox import quoted
        text += ''.join('(allow file-map-executable (subpath '+quoted(str(path.resolve()))+'))\n' for path in writes)
        if self.path.exists():
            if self.path.read_text() != text:
                raise ValueError('frozen candidate policy changed')
        else:
            with self.path.open('x') as stream:
                stream.write(text)
        self.sha256 = hashlib.sha256(text.encode()).hexdigest()
        adapter.frozen(adapter.private/'isolation.json', dict(policy=str(self.path), sha256=self.sha256))
        adapter.command_wrapper = self.wrap

    def wrap(self, argv):
        return command(argv[0], argv[1:], self.path)
