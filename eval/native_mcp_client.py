"""Bounded evaluator-side consumer of native hrns MCP; no tool/provider service."""
import json
import os
from pathlib import Path
import select
import signal
import subprocess
import time
from receipt_io import unique

LIMIT=1024*1024

def reject_constant(_):raise ValueError('nonfinite native MCP JSON')


class NativeMcpCleanupError(RuntimeError):pass


class NativeMcpClient:
    def __init__(self,binary,root,read_only=False,*,config=None,exec_image=None,timeout=10):
        if type(timeout) is not int or not 1<=timeout<=60:raise ValueError('bounded native MCP timeout required')
        if (config is None)!=(exec_image is None) or (read_only and exec_image is not None):raise ValueError('native Docker requires config and explicit image with writable tools')
        self.timeout=timeout;self.counter=0;self.pending=b''
        command=[str(Path(binary).resolve(strict=True)),'mcp','--root',str(Path(root).resolve(strict=True))]
        if read_only:command+=['--read-only']
        if exec_image is not None:command+=['--config',str(Path(config).resolve(strict=True)),'--allow-exec','--exec-image',exec_image]
        environment={key:os.environ[key] for key in ('PATH','LANG','LC_ALL','TMPDIR') if key in os.environ}
        if config is not None:environment['HOME']=str(Path(config).resolve(strict=True).parent)
        self.process=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
            env=environment,bufsize=0,start_new_session=True)
        try:
            os.set_blocking(self.process.stdin.fileno(),False);os.set_blocking(self.process.stdout.fileno(),False)
            reply=self._rpc('initialize',dict(protocolVersion='2025-06-18'))
            if 'error' in reply:raise ValueError('native MCP initialization failed')
            self._rpc('notifications/initialized',notification=True)
            self.tools=self._rpc('tools/list')['result']['tools']
        except BaseException:
            self.close();raise

    def _rpc(self,method,params=None,notification=False):
        self.counter+=1;request=dict(jsonrpc='2.0',method=method,params=params or {})
        if not notification:request['id']=self.counter
        encoded=json.dumps(request).encode()+b'\n'
        if len(encoded)>LIMIT:raise ValueError('native MCP request exceeds limit')
        deadline=time.monotonic()+self.timeout
        while encoded:
            remaining=deadline-time.monotonic()
            if remaining<=0 or not select.select([],[self.process.stdin],[],remaining)[1]:raise subprocess.TimeoutExpired('native MCP input',self.timeout)
            try:count=os.write(self.process.stdin.fileno(),encoded)
            except BlockingIOError:continue
            if not count:raise RuntimeError('native MCP input closed')
            encoded=encoded[count:]
        if notification:return None
        while b'\n' not in self.pending:
            remaining=deadline-time.monotonic()
            if remaining<=0 or not select.select([self.process.stdout],[],[],remaining)[0]:raise subprocess.TimeoutExpired('native MCP response',self.timeout)
            try:part=os.read(self.process.stdout.fileno(),4096)
            except BlockingIOError:continue
            if not part:raise RuntimeError('native MCP output closed')
            self.pending+=part
            if len(self.pending)>LIMIT:raise ValueError('native MCP response exceeds limit')
        line,self.pending=self.pending.split(b'\n',1)
        response=json.loads(line,object_pairs_hook=unique,parse_constant=reject_constant)
        if response.get('jsonrpc')!='2.0' or response.get('id')!=self.counter:raise ValueError('native MCP response correlation failed; not retried')
        return response

    def invoke(self,request):
        if request.get('operation')=='list':return dict(tools=self.tools)
        if request.get('operation')!='call':raise ValueError('unsupported evaluation tool request')
        response=self._rpc('tools/call',dict(name=request['name'],arguments=request['arguments']))
        if 'error' in response:
            return dict(content=[dict(type='text',text='native MCP rejected the tool request')],isError=True)
        return response['result']

    def close(self):
        if self.process.poll() is None:
            try:os.killpg(self.process.pid,signal.SIGTERM)
            except ProcessLookupError:pass
            try:self.process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                try:os.killpg(self.process.pid,signal.SIGKILL)
                except ProcessLookupError:pass
                try:self.process.wait(timeout=3)
                except subprocess.TimeoutExpired:raise NativeMcpCleanupError('native MCP cleanup unconfirmed') from None
        for stream in (self.process.stdin,self.process.stdout):stream.close()
