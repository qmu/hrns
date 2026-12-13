"""Experimental Pi evaluation boundary: native Docker commands, no host exec fallback."""
import hashlib
import json
from pathlib import Path
import stat
import sys
from urllib.parse import urlsplit
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from macos_client_sandbox import profile,quoted,command


class PiNativeSandbox:
    def __init__(self,adapter,node,package,config,path,*,goal_state_tool=False,allow_commands=True):
        if type(allow_commands) is not bool:raise ValueError("explicit command capability boolean required")
        self.allow_commands=allow_commands
        if adapter.arm!='pi':raise ValueError('Pi client required')
        if type(goal_state_tool) is not bool:raise ValueError('explicit goal tool boolean required')
        self.goal_extension=Path(__file__).parent/'goal_state_tool/pi.ts' if goal_state_tool else None
        self.goal_sources={}
        if self.goal_extension:
            self.goal_sources={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in [self.goal_extension,self.goal_extension.with_name('state.mjs')]}
        self.node=Path(node).resolve(strict=True);self.package=Path(package).resolve(strict=True)
        self.entry=self.package/'dist/bundle/cli.js'
        self.extension=Path(__file__).parent/'pi_native/extension.ts'
        self.path=Path(path).resolve();config=Path(config).resolve(strict=True)
        settings=json.loads(config.read_text());endpoint=Path(settings['socket']).resolve(strict=True)
        if not stat.S_ISSOCK(endpoint.stat().st_mode):raise ValueError('registered executor socket required')
        if Path(settings['workspace']).resolve()!=adapter.workspace:raise ValueError('registered workspace mismatch')
        address=urlsplit(adapter.endpoint)
        if address.hostname!='127.0.0.1' or address.port is None:raise ValueError('registered loopback gateway required')
        reads=[self.node,self.package.parent.parent,self.extension.parent,config]
        if self.goal_extension:reads.append(self.goal_extension.parent)
        writes=[adapter.workspace,*(Path(adapter.env[key]) for key in ('HOME','TMPDIR','XDG_CONFIG_HOME','XDG_DATA_HOME','XDG_CACHE_HOME','XDG_STATE_HOME')),adapter.private/'pi-agent']
        protected=[adapter.private/name for name in ('profile.json','adapter-state.json','isolation.json')]
        for grant in (*reads,*writes):
            grant=grant.resolve(strict=True)
            if grant.is_dir() and any(p.is_relative_to(grant) for p in protected):raise ValueError('Pi grant exposes controller records')
        for target in (endpoint,self.path,config,self.node,self.entry,self.extension):
            if any(target.is_relative_to(w.resolve()) for w in writes):raise ValueError('candidate can rewrite its capability')
        text=profile(reads,writes,outbound_ports=[address.port],unix_sockets=[endpoint] if allow_commands else [],write_files=[adapter.private/'pi-session.jsonl'])
        assert text.count('(allow process-exec)')==1
        text=text.replace('(allow process-exec)','(allow process-exec (literal '+quoted(str(self.node))+'))')
        if self.path.exists():
            if self.path.read_text()!=text:raise ValueError('frozen Pi policy changed')
        else:
            with self.path.open('x') as stream:stream.write(text)
        self.sha256=hashlib.sha256(text.encode()).hexdigest()
        adapter.frozen(adapter.private/'isolation.json',dict(policy=str(self.path),sha256=self.sha256))
        if self.goal_extension:adapter.frozen(adapter.private/'goal-state-tool.json',dict(sources=self.goal_sources,scope='explicit claims only; not automatic continuation'))
        if allow_commands:adapter.env['HRNS_PI_EXECUTOR_CONFIG']=str(config)
        adapter.command_wrapper=self.wrap
        self.binary=adapter.binary

    def wrap(self,argv):
        if argv[0]!=self.binary or hashlib.sha256(self.path.read_bytes()).hexdigest()!=self.sha256:raise ValueError('Pi policy or command changed')
        if any(hashlib.sha256(Path(p).read_bytes()).hexdigest()!=sha for p,sha in self.goal_sources.items()):raise ValueError('goal tool source changed')
        extras=['-e',str(self.goal_extension)] if self.goal_extension else []
        selected=['-e',str(self.extension)] if self.allow_commands else ['--tools','read,write,edit'+(',goal_state' if self.goal_extension else '')]
        return command(self.node,[str(self.entry),*selected,*extras,*argv[1:]],self.path)
