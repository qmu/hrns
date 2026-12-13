"""Ordinary OpenCode native-tool reference on a larger isolated macOS host.

No common-MCP replacement. Existing installed compilers are explicitly readable;
provider credentials and evaluator code are outside the Seatbelt authority.
"""
import hashlib
import json
import os
import shutil
from pathlib import Path
import subprocess

from native_client_config import environment_for
from macos_client_sandbox import profile,command


def toolchain_paths():
    compiler=subprocess.run(["rustc","--print","sysroot"],capture_output=True,text=True,check=True,timeout=10).stdout.strip()
    node=subprocess.run(["/usr/bin/which","node"],capture_output=True,text=True,check=True,timeout=5).stdout.strip()
    compiler=Path(compiler).resolve(strict=True);node=Path(node).resolve(strict=True)
    return compiler,node


def setup(binary,root,client,model,url,token,*,requests=12):
    if type(requests) is not int or not 1 <= requests <= 20:
        raise ValueError("bounded native reference step count required")
    environment=environment_for(client,token)
    compiler,node=toolchain_paths()
    # Fresh PATH must include the search tool too. Otherwise native glob/grep
    # attempt a download, which is deliberately forbidden by the boundary.
    search=shutil.which("rg")
    if search is None:raise RuntimeError("native reference requires an installed ripgrep")
    tools=client/"tool-bin";tools.mkdir(mode=0o700)
    shutil.copyfile(Path(search).resolve(strict=True),tools/"rg")
    (tools/"rg").chmod(0o500)
    environment["PATH"]=f"{tools}:{compiler}/bin:{node.parent}:/usr/bin:/bin"
    temporary=client/"tmp";temporary.mkdir(mode=0o700)
    environment["TMPDIR"]=str(temporary)
    config=dict(agents=dict(build=dict(steps=requests,permissions=[dict(action="*",resource="*",effect="allow"),
        dict(action="external_directory",resource="*",effect="deny"),dict(action="question",resource="*",effect="deny")])),
        providers={"openai":{"settings":{"baseURL":url},"models":{
            model:{"variants":[{"id":"hrns_low","settings":{"reasoningEffort":"low"}}]}}}})
    environment.update(OPENCODE_CONFIG_CONTENT=json.dumps(config),OPENCODE_CONFIG_PROJECT_DISABLE="true",
                       OPENCODE_DISABLE_PROJECT_CONFIG="true",OPENAI_API_KEY=token)
    argv=[str(binary),"run","--agent","build","--title","hrns-native-reference","--model",f"openai/{model}#hrns_low","--format","json",
          "Read README.md and repair the implementation if needed. Preserve the documented API, verify with relevant local checks, and report what changed and what remains unverified."]
    return argv,environment,config,compiler,node


class NativeSandbox:
    def __init__(self,binary,root,client,directory,gateway_port,compiler,node,launcher=None):
        self.path=directory/"native-reference.sb"
        self.root,self.client,self.gateway_port=root,client,gateway_port
        self.launcher=launcher
        self.read_paths=[binary,compiler,node.parent.parent,client/"tool-bin/rg"]
        for name in ("/Library/Developer/CommandLineTools","/private/etc/ssl/cert.pem","/private/etc/ssl/openssl.cnf"):
            path=Path(name)
            if path.exists():self.read_paths.append(path)

    def server_command(self,argv,port):
        text=profile(self.read_paths,[self.root,self.client],outbound_ports=[self.gateway_port,port],listen_port=port)
        with self.path.open("x") as stream:stream.write(text)
        self.path.chmod(0o600)
        # Fail before provider inference if the explicitly supplied executable
        # cannot run within the exact same policy as the native server.
        subprocess.run(self.wrap([str(self.client/"tool-bin/rg"),"--version"]),
                       cwd=self.root,env={"PATH":"/usr/bin:/bin"},
                       stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL,check=True,timeout=5)
        # exec-only probes can succeed while inherited RLIMIT_NPROC prevents
        # actual tool children. Exercise a child before any paid model request.
        subprocess.run(self.wrap(['/bin/sh','-c','/usr/bin/true && /usr/bin/true']),
                       cwd=self.root,env={'PATH':'/usr/bin:/bin'},stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=True,timeout=5)
        return self.wrap(argv)

    def wrap(self,argv):
        wrapped=command(argv[0],argv[1:],self.path)
        return [str(self.launcher),*wrapped] if self.launcher else wrapped


def fingerprint(binary):
    with Path(binary).open("rb") as stream:return hashlib.file_digest(stream,"sha256").hexdigest()
