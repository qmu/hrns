"""Native hrns CLI policy for the common Docker-command comparison."""
import hashlib
from pathlib import Path
from macos_client_sandbox import profile, quoted, command


class CommonWorkerSandbox:
    def __init__(self, adapter, path, *, allow_commands=True):
        if type(allow_commands) is not bool:raise ValueError("explicit command capability boolean required")
        self.allow_commands=allow_commands
        if adapter.arm != 'hrns' or not adapter.native_socket or not adapter.executor_socket:
            raise ValueError('native budget and executor capabilities required')
        self.binary=Path(adapter.binary).resolve(strict=True)
        self.path=Path(path).resolve()
        reads=[self.binary,adapter.private/'hrns.json']
        if getattr(adapter,'goal_plugin',None):reads.append(adapter.goal_plugin)
        writes=[adapter.workspace,*(Path(adapter.env[k]) for k in
            ['HOME','XDG_CONFIG_HOME','XDG_DATA_HOME','XDG_CACHE_HOME','XDG_STATE_HOME','TMPDIR'])]
        sockets=[Path(p).resolve(strict=True) for p in ([adapter.native_socket,adapter.executor_socket] if allow_commands else [adapter.native_socket])]
        for target in [*reads,*sockets,self.path]:
            if any(target.is_relative_to(w.resolve()) for w in writes):
                raise ValueError('worker can rewrite a trusted capability')
        text=profile(reads,writes,unix_sockets=sockets)
        if text.count('(allow process-exec)')!=1:raise ValueError('unexpected execution policy')
        text=text.replace('(allow process-exec)','(allow process-exec (literal '+quoted(str(self.binary))+'))')
        with self.path.open('x') as stream:stream.write(text)
        self.sha256=hashlib.sha256(text.encode()).hexdigest()
        adapter.frozen(adapter.private/'isolation.json',dict(policy=str(self.path),sha256=self.sha256))
        adapter.command_wrapper=self.wrap

    def wrap(self,argv):
        if Path(argv[0]).resolve()!=self.binary or hashlib.sha256(self.path.read_bytes()).hexdigest()!=self.sha256:
            raise ValueError('registered worker or policy changed')
        args=list(argv[1:])
        if not self.allow_commands:
            position=args.index('--allow-exec')
            if position>=args.index('-p'):raise ValueError('command flag must precede the prompt')
            args[position]='--no-exec'
        return command(self.binary,args,self.path)
