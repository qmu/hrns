"""Evaluation-only two-command fixture. Never an arbitrary-code product executor.

The parent freezes all authored source bytes and exact allowed argv. One OS policy
is applied outside the frontend's policy, using the existing executor wire format.
"""
import hashlib
import json
import os
from pathlib import Path
import select
import signal
import socket
import socketserver
import struct
import subprocess
import threading
from baseline_probe import capture, signal_group, reap_group
from macos_client_sandbox import profile, quoted


def unique(pairs):
    result={}
    for key,value in pairs:
        if key in result:raise ValueError('duplicate key')
        result[key]=value
    return result


def validate(value):
    if not isinstance(value,dict) or set(value)-{'argv','timeout_secs','output_limit','stream'}:
        raise ValueError('unknown command fields')
    args=value.get('argv')
    if not isinstance(args,list) or not 1<=len(args)<=128 or any(not isinstance(a,str) or '\0' in a for a in args) or sum(len(a.encode()) for a in args)>32768:
        raise ValueError('bounded argv required')
    for key,maximum in [('timeout_secs',45),('output_limit',65536)]:
        if type(value.get(key)) is not int or not 1<=value[key]<=maximum:raise ValueError('invalid command limits')
    if 'stream' in value and type(value['stream']) is not bool:raise ValueError('invalid stream flag')
    return args


class HostCommandFixture(socketserver.UnixStreamServer):
    def __init__(self,endpoint,workspace,directory,compiler,developer,source_files):
        self.workspace=Path(workspace).resolve(strict=True);self.directory=Path(directory);self.directory.mkdir(mode=0o700)
        self.attempts=0
        self.sources=dict(source_files);self.count=0;self.failed=False;self.results=[]
        self.endpoint=Path(endpoint);self.home=self.directory/'home';self.home.mkdir();self.tmp=self.directory/'tmp';self.tmp.mkdir()
        self.env=dict(PATH=str(compiler/'bin')+':/usr/bin:/bin',HOME=str(self.home),TMPDIR=str(self.tmp),CARGO_HOME=str(self.home/'cargo'),CARGO_NET_OFFLINE='true',RUSTC=str(compiler/'bin/rustc'),RUSTDOC=str(compiler/'bin/rustdoc'))
        public_ssl=[Path(p) for p in ['/private/etc/ssl/openssl.cnf','/private/etc/ssl/cert.pem'] if Path(p).is_file()]
        self.policy=self.directory/'command.sb';text=profile([compiler,developer,*public_ssl],[self.workspace,self.home,self.tmp])
        text+='(allow file-map-executable (subpath '+quoted(str(self.workspace))+'))\n';self.policy.write_text(text)
        self.allowed=[['cargo','build','--offline'],['./target/debug/host-coding-proof']]
        super().__init__(str(endpoint),Handler)
        self.thread=threading.Thread(target=self.serve_forever,daemon=True);self.thread.start()

    def execute(self,value,peer):
        args=validate(value)
        if args[:2]==['/bin/sh','-c'] and len(args)==3:
            matches=[a for a in self.allowed if ' '.join(a)==args[2]]
            if len(matches)!=1:raise ValueError('only exact fixed fixture commands allowed')
            args=matches[0]
        if args not in self.allowed or self.failed or self.count>=4:raise ValueError('fixed command or count bound')
        for path,expected in self.sources.items():
            if (self.workspace/path).read_bytes()!=expected:raise ValueError('fixture source changed')
        # The fixture has no arbitrary user-authored build scripts/configuration.
        allowed=set(self.sources)|{'Cargo.lock'}
        for path in self.workspace.rglob('*'):
            rel=path.relative_to(self.workspace)
            if rel.parts[0] in ['target','.hrns']:continue
            if path.is_symlink() or (path.is_file() and str(rel) not in allowed):raise ValueError('unexpected authored fixture input')
        index=self.count;self.count+=1;record=self.directory/str(index);record.mkdir()
        def save(name,data):
            with (record/name).open('xb') as stream:stream.write(data);stream.flush();os.fsync(stream.fileno())
        save('intent.json',(json.dumps(dict(request=value,effective_argv=args,env=self.env))+'\n').encode())
        owned=[];stdout=stderr=b'';cleanup=True;timed_out=False;code=None;error=None
        def disconnected():
            if not select.select([peer],[],[],0)[0]:return False
            try:return not peer.recv(1,socket.MSG_PEEK)
            except OSError:return True
        try:
            result=capture(['/usr/bin/sandbox-exec','-f',str(self.policy),*args],self.workspace,self.env,value['timeout_secs'],output_limit=value['output_limit']*2,cancelled=disconnected,process_started=owned.append)
            stdout,stderr,code=result.stdout,result.stderr,result.returncode
        except subprocess.TimeoutExpired as exc:
            stdout,stderr=exc.output or b'',exc.stderr or b'';timed_out=True
        except Exception as exc:error=type(exc).__name__
        finally:
            for process in owned:
                try:
                    os.killpg(process.pid,0)
                    reap_group(process)
                    os.killpg(process.pid,0);cleanup=False
                except ProcessLookupError:pass
                except Exception:cleanup=False
            limit=value['output_limit'];truncated=len(stdout)>limit or len(stderr)>limit
            save('stdout',stdout);save('stderr',stderr)
            response=dict(stdout=stdout[:limit].decode('utf-8','replace'),stderr=stderr[:limit].decode('utf-8','replace'),exit_code=code,timed_out=timed_out,truncated=truncated,cleanup_confirmed=cleanup)
            if error:response['error']=error
            if error or not cleanup:self.failed=True
            save('result.json',(json.dumps(dict(response=response,owned_pids=[p.pid for p in owned]))+'\n').encode());self.results.append(response)
        return response

    def close(self):
        self.shutdown();self.server_close();self.thread.join(3)
        self.endpoint.unlink(missing_ok=True)
        receipt=dict(stopped=not self.thread.is_alive(),command_count=self.count,failed=self.failed,cleanup_confirmed=not self.failed and self.count==len(self.results) and not self.thread.is_alive() and all(r['cleanup_confirmed'] for r in self.results))
        (self.directory/'cleanup.json').write_text(json.dumps(receipt,indent=2)+'\n');return receipt


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        self.request.settimeout(5)
        value=None
        try:
            prefix=self.rfile.read(4)
            if len(prefix)!=4:raise ValueError('incomplete prefix')
            size=struct.unpack('!I',prefix)[0]
            if not 0<size<=1024*1024:raise ValueError('frame bound')
            data=self.rfile.read(size)
            if len(data)!=size:raise ValueError('incomplete request')
            value=json.loads(data.decode(),object_pairs_hook=unique,parse_constant=lambda _:(_ for _ in ()).throw(ValueError('nonfinite')))
            attempt=self.server.attempts;self.server.attempts+=1
            if attempt>=8:raise ValueError('fixture attempt cap')
            (self.server.directory/f'attempt-{attempt}.json').write_text(json.dumps(value)+'\n')
            response=self.server.execute(value,self.request)
        except Exception as exc:response=dict(error=type(exc).__name__,cleanup_confirmed=False)
        if isinstance(value,dict) and value.get('stream') is True:response=dict(type='result',result=response)
        encoded=json.dumps(response).encode()
        try:self.wfile.write(struct.pack('!I',len(encoded))+encoded);self.wfile.flush()
        except OSError:pass
