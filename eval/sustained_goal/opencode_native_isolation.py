"""Evaluation-only OpenCode boundary with native commands and no host exec fallback."""
import hashlib
import json
from pathlib import Path
import stat
import sys
from urllib.parse import urlsplit
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from macos_client_sandbox import profile, quoted, command


class OpenCodeNativeSandbox:
    def __init__(self, adapter, config, path, *, trusted_plugins=(), goal_state_tool=False, allow_commands=True):
        if type(allow_commands) is not bool:raise ValueError("explicit command capability boolean required")
        self.allow_commands=allow_commands
        if adapter.arm != 'opencode':
            raise ValueError('OpenCode client required')
        if type(goal_state_tool) is not bool:raise ValueError('explicit goal tool boolean required')
        self.goal_sources={}
        if goal_state_tool:
            base=Path(__file__).resolve().parent/'goal_state_tool'
            self.goal_sources={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in [base/'state.mjs',base/'opencode/index.ts',base/'opencode/schema.json',base/'opencode/package.json']}
        self.adapter = adapter
        self.binary = Path(adapter.binary).resolve(strict=True)
        self.path = Path(path).resolve()
        config = Path(config).resolve(strict=True)
        settings = json.loads(config.read_text())
        endpoint = Path(settings['socket']).resolve(strict=True)
        if not stat.S_ISSOCK(endpoint.stat().st_mode):
            raise ValueError('registered native socket required')
        if Path(settings['workspace']).resolve() != adapter.workspace:
            raise ValueError('registered workspace mismatch')
        address = urlsplit(adapter.endpoint)
        if address.hostname != '127.0.0.1' or address.port is None:
            raise ValueError('registered loopback gateway required')
        self.gateway_port = address.port
        self.endpoint = endpoint
        base = Path(__file__).resolve().parent
        self.reads = [self.binary, base/'opencode_native', base/'pi_native', config,
                      *(Path(p).resolve(strict=True) for p in trusted_plugins)]
        if goal_state_tool:self.reads.append(base/'goal_state_tool')
        self.writes = [adapter.workspace, *(Path(adapter.env[key]).resolve(strict=True) for key in
            ('HOME', 'TMPDIR', 'XDG_CONFIG_HOME', 'XDG_DATA_HOME', 'XDG_CACHE_HOME', 'XDG_STATE_HOME'))]
        protected = [adapter.private/name for name in ('profile.json', 'adapter-state.json', 'isolation.json')]
        for grant in (*self.reads, *self.writes):
            if grant.is_dir() and any(p.is_relative_to(grant) for p in protected):
                raise ValueError('grant exposes controller records')
        for target in (*self.reads, endpoint, self.path):
            if any(target.is_relative_to(w) for w in self.writes):
                raise ValueError('candidate can rewrite trusted capability')
        if goal_state_tool:adapter.frozen(adapter.private/'goal-state-tool.json',dict(sources=self.goal_sources,scope='explicit claims only; not automatic continuation'))
        self.sha256 = None

    def server_command(self, argv, server_port):
        text = profile(self.reads, self.writes, outbound_ports=[self.gateway_port, server_port],
                       listen_port=server_port, unix_sockets=[self.endpoint] if self.allow_commands else [])
        # Bun realpath opens the socket parent. A literal directory grant allows
        # listing/canonicalization, never reading its controller-owned children.
        text += '(allow file-read* (literal '+quoted(str(self.endpoint.parent))+'))\n'
        if text.count('(allow process-exec)') != 1:
            raise ValueError('unexpected execution policy')
        text = text.replace('(allow process-exec)', '(allow process-exec (literal '+quoted(str(self.binary))+'))')
        with self.path.open('x') as stream:
            stream.write(text)
        self.sha256 = hashlib.sha256(text.encode()).hexdigest()
        self.adapter.frozen(self.adapter.private/'isolation.json', dict(policy=str(self.path), sha256=self.sha256))
        self.adapter.command_wrapper = self.wrap
        return self.wrap(argv)

    def wrap(self, argv):
        if (Path(argv[0]).resolve() != self.binary or self.sha256 is None
                or hashlib.sha256(self.path.read_bytes()).hexdigest() != self.sha256):
            raise ValueError('registered OpenCode command or policy changed')
        if any(hashlib.sha256(Path(p).read_bytes()).hexdigest()!=sha for p,sha in self.goal_sources.items()):raise ValueError('goal tool source changed')
        return command(self.binary, argv[1:], self.path)
