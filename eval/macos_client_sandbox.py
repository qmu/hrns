"""Experimental evaluation-only Seatbelt profile; never a production security claim.

sandbox-exec is deprecated. This adapter adds no worker runtime dependency.
Callers must explicitly allow each runtime/source directory and network endpoint.
"""
import json
from pathlib import Path
import sys


def python_runtime_paths():
    paths = [Path(sys.executable).resolve(), Path(sys.base_prefix).resolve(), Path(sys.prefix).resolve()]
    # This host's Homebrew Python framework links this single external dylib.
    # Do not grant all of /opt/homebrew (which may contain service credentials).
    gettext = Path('/opt/homebrew/opt/gettext/lib/libintl.8.dylib')
    if gettext.exists():
        paths.append(gettext.resolve())
    return paths


def quoted(value):
    if not isinstance(value, str) or any(ord(c) < 32 for c in value) or '"' in value or '\\' in value:
        raise ValueError('unsupported sandbox path')
    return json.dumps(value, ensure_ascii=False)


def port(value):
    if type(value) is not int or not 1 <= value <= 65535:
        raise ValueError('invalid sandbox TCP port')
    return str(value)


def profile(read_paths, write_paths, *, outbound_ports=(), listen_port=None, unix_socket=None, unix_sockets=(), write_files=()):
    # A broad sysctl-read rule exposes other processes' argument/environment
    # buffers on this host, even with deny-default and process-info self rules.
    # Use metadata names only and explicitly deny process-info before allowing self.
    rules = ['(version 1)', '(deny default)', '(import "dyld-support.sb")', '(allow process-exec)', '(allow process-fork)',
             '(allow sysctl-read (sysctl-name "kern.ostype" "kern.osrelease" "kern.osversion" '
             '"kern.version" "kern.hostname" "kern.argmax" "kern.boottime" "kern.maxfilesperproc" '
             '"kern.tcsm_available" "kern.hv_vmm_present" "kern.usrstack64" "kern.usrstack" "hw.machine" "hw.model" "hw.memsize" '
             '"hw.pagesize" "hw.pagesize_compat" "hw.ncpu" "hw.activecpu" "hw.logicalcpu" "hw.logicalcpu_max" '
             '"hw.physicalcpu" "hw.physicalcpu_max" "hw.cputype" "hw.cpusubtype" "hw.cpufamily") '
             '(sysctl-name-prefix "hw.optional."))',
             '(deny process-info*)',
             '(allow process-info* (target self))', '(allow file-read-metadata)',
             '(allow file-map-executable (subpath "/System") (subpath "/usr/lib") (subpath "/bin") (subpath "/usr/bin"))',
             '(allow file-read* (subpath "/System") (subpath "/usr/lib") (subpath "/usr/share") '
             '(subpath "/private/var/db/timezone") '
             '(subpath "/bin") (subpath "/usr/bin") '
             '(literal "/dev/null") (literal "/dev/random") (literal "/dev/urandom"))',
             '(allow file-write* (literal "/dev/null"))']
    for paths, action in ((read_paths, 'file-read*'), (write_paths, 'file-read* file-write*')):
        for raw in paths:
            path = Path(raw).resolve(strict=True)
            kind = 'subpath' if path.is_dir() else 'literal'
            rules.append(f'(allow {action} ({kind} {quoted(str(path))}))')
            if action == 'file-read*':
                rules.append(f'(allow file-map-executable ({kind} {quoted(str(path))}))')
    for value in outbound_ports:
        rules.append(f'(allow network-outbound (remote tcp "localhost:{port(value)}"))')
    for raw in write_files:
        path = Path(raw)
        path = path.parent.resolve(strict=True) / path.name
        rules.append(f'(allow file-read* file-write* (literal {quoted(str(path))}))')
    if listen_port is not None:
        address = f'localhost:{port(listen_port)}'
        rules.append(f'(allow network-bind (local tcp "{address}"))')
        rules.append(f'(allow network-inbound (local tcp "{address}"))')
    for endpoint in ([unix_socket] if unix_socket is not None else []) + list(unix_sockets):
        path = Path(endpoint).resolve(strict=True)
        rules.append(f'(allow network-outbound (remote unix-socket (literal {quoted(str(path))})))')
        rules.append(f'(allow file-read* (literal {quoted(str(path))}))')
    return '\n'.join(rules) + '\n'


def command(executable, arguments, policy):
    if sys.platform != 'darwin' or not Path('/usr/bin/sandbox-exec').is_file():
        raise ValueError('explicit macOS sandbox capability unavailable')
    return ['/usr/bin/sandbox-exec', '-f', str(Path(policy).resolve(strict=True)), str(executable), *arguments]


class OpenCodeSandbox:
    """Fixed evaluation authority; the server, CLI, exports and children share it."""
    def __init__(self, binary, tool_binary, root, client, directory, tool_policy, executor_socket, gateway_port):
        import os
        self.binary = Path(binary).resolve(strict=True)
        self.tool_binary = Path(tool_binary).resolve(strict=True)
        self.root, self.client = Path(root).resolve(strict=True), Path(client).resolve(strict=True)
        self.directory = Path(directory).resolve(strict=True)
        self.tool_policy = Path(tool_policy).resolve(strict=True)
        self.executor_socket = Path(executor_socket).resolve(strict=True)
        self.gateway_port = gateway_port
        self.path = self.directory / 'client-sandbox.sb'
        self.repository = Path(__file__).resolve().parents[1]
        self.read_paths = [self.binary, self.tool_binary, self.repository / 'control',
                           self.repository / 'lua', self.repository / 'eval/fixtures/readonly_vm.lua',
                           self.tool_policy, *python_runtime_paths()]
        package = self.binary.parent.parent
        payload = package / 'bin/opencode.exe'
        if (package.name == 'cli' and package.parent.name == '@opencode'
                and payload.exists() and os.path.samefile(payload, self.binary)):
            self.read_paths.append(package.resolve(strict=True))
        for path in ('/private/etc/ssl/openssl.cnf', '/private/etc/ssl/cert.pem'):
            if Path(path).is_file():
                self.read_paths.append(Path(path))
        if any(self.root == p or self.root.is_relative_to(p) for p in self.read_paths if p.is_dir()):
            raise ValueError('trusted runtime trees must not contain the workspace')

    def server_command(self, argv, server_port):
        import os
        text = profile(self.read_paths, [self.root, self.client],
                       outbound_ports=[self.gateway_port, server_port], listen_port=server_port,
                       unix_socket=self.executor_socket, write_files=[self.directory / 'mcp-audit.jsonl'])
        descriptor = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        with os.fdopen(descriptor, 'w') as stream:
            stream.write(text)
        return self.wrap(argv)

    def wrap(self, argv):
        return command(argv[0], argv[1:], self.path)


class WorkerSandbox:
    """Broker-only worker authority: workspace, trusted inputs, named Unix endpoints."""
    def __init__(self, binary, root, config, directory, *, unix_sockets=(), trusted_files=()):
        import os
        self.root = Path(root).resolve(strict=True)
        self.path = Path(directory).resolve(strict=True) / 'worker-sandbox.sb'
        read_paths = [Path(path).resolve(strict=True) for path in (binary, config, *trusted_files)]
        if self.path.is_relative_to(self.root) or any(path.is_relative_to(self.root) for path in read_paths):
            raise ValueError('trusted worker policy and inputs must live outside workspace')
        text = profile(read_paths, [self.root], unix_sockets=unix_sockets)
        descriptor = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        with os.fdopen(descriptor, 'w') as stream:
            stream.write(text)

    def wrap(self, argv):
        return command(argv[0], argv[1:], self.path)
