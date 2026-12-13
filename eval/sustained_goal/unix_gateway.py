"""Unix frame frontend for the SAME evaluator Gateway admission/settlement path."""
from contextlib import contextmanager
import math
import threading
import time
import json
import os
from pathlib import Path
import socketserver
import struct

from delivery import completed


class UnixGateway(socketserver.ThreadingUnixStreamServer):
    daemon_threads=True
    def __init__(self,path,gateway):
        self.path=Path(path);self.gateway=gateway
        self.deadline_lock=threading.Lock();self.invocation_deadline=None
        if self.path.exists() or self.path.is_symlink(): raise FileExistsError(self.path)
        super().__init__(str(self.path),Handler)
        self.path.chmod(0o600);self.identity=(self.path.stat().st_dev,self.path.stat().st_ino)

    @contextmanager
    def deadline_scope(self, deadline):
        """Parent-owned invocation clock, matching Adapter's hard timeout."""
        if type(deadline) not in [int,float] or not math.isfinite(deadline):
            raise ValueError('finite monotonic deadline required')
        with self.deadline_lock:
            if self.invocation_deadline is not None:
                raise RuntimeError('overlapping invocation deadline')
            self.invocation_deadline=deadline
        try:
            yield
        finally:
            with self.deadline_lock:
                self.invocation_deadline=None

    def budget_status(self):
        wallet=self.gateway.wallet()
        try:
            scopes=[(wallet.totals(),self.gateway.campaign),(wallet.totals(self.gateway.run_id),self.gateway.per_run)]
            halted=wallet.db.execute('SELECT reason FROM halted LIMIT 1').fetchone() is not None
            unresolved=wallet.db.execute('SELECT id FROM requests WHERE usage IS NULL LIMIT 1').fetchone() is not None
            status=dict(hrns_control='budget_status',
                requests_remaining=0 if halted else min(max(0,cap['requests']-used['requests']) for used,cap in scopes),
                token_threshold_remaining=0 if halted else min(max(0,cap['tokens']-used['tokens']) for used,cap in scopes),
                estimated_total_tokens=unresolved)
            with self.deadline_lock:
                if self.invocation_deadline is not None:
                    status['wall_time_remaining_ms']=max(0,int((self.invocation_deadline-time.monotonic())*1000))
            return status
        finally:wallet.close()

    def server_close(self):
        super().server_close()
        try:
            info=self.path.lstat()
            if (info.st_dev,info.st_ino)==self.identity: self.path.unlink()
        except FileNotFoundError: pass


class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.settimeout(30)
        def exact(size):
            data=bytearray()
            while len(data)<size:
                part=self.request.recv(size-len(data))
                if not part: raise RuntimeError('incomplete client frame')
                data.extend(part)
            return bytes(data)
        try:
            size=struct.unpack('>I',exact(4))[0]
            if not 0<size<=1024*1024: raise ValueError('client frame bound')
            body=json.loads(exact(size))
            if not isinstance(body,dict): raise ValueError('object required')
            if body=={'hrns_control':'budget_status'}:
                response=self.server.budget_status()
            else:
                status,content_type,data=self.server.gateway.dispatch('/v1/responses',body)
                if status==200:
                    response=completed(data) if 'event-stream' in content_type else json.loads(data)
                else:
                    decoded=json.loads(data)
                    error=decoded.get('error')
                    response=(decoded if isinstance(error,dict) else dict(error=dict(
                        kind='policy' if status in [400,404] else 'controller_stop',message='Controller rejected the request.')))
        except Exception:
            response=dict(error=dict(kind='transport',message='Controller frame failed; do not retry this request.'))
        encoded=json.dumps(response,separators=(',',':')).encode()
        if len(encoded)>1024*1024:
            encoded=b'{"error":{"kind":"transport","message":"reply size bound"}}'
        try: self.request.sendall(struct.pack('>I',len(encoded))+encoded)
        except (BrokenPipeError,ConnectionResetError): pass
