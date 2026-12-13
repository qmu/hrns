"""Read-only bounded admission check, not proof that a workload will succeed."""
import hashlib
import os
from pathlib import Path
import socket
import subprocess
import time


def require_healthy(docker,timeout=5):
    if type(timeout) not in [int,float] or not 0<timeout<=5:raise ValueError('bounded health timeout required')
    try:
        environment={k:os.environ[k] for k in ['HOME','LANG','LC_ALL','TMPDIR','TERM'] if k in os.environ}
        environment['PATH']=os.environ.get('PATH') or '/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin'
        endpoint=subprocess.check_output([str(docker),'context','inspect','--format','{{.Endpoints.docker.Host}}'],
            text=True,stdin=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=timeout,env=environment).strip()
        if (not endpoint.startswith('unix:///') or len(endpoint)>256 or any(ord(c)<32 for c in endpoint)
            or not Path(endpoint[len('unix://'):]).is_absolute()):raise ValueError('local Docker endpoint required')
        start=time.monotonic();data=b''
        with socket.socket(socket.AF_UNIX) as connection:
            connection.settimeout(timeout);connection.connect(endpoint[len('unix://'):])
            connection.sendall(b'GET /_ping HTTP/1.0\r\nHost: localhost\r\nConnection: close\r\n\r\n')
            while True:
                remaining=start+timeout-time.monotonic()
                if remaining<=0:raise TimeoutError()
                connection.settimeout(remaining);part=connection.recv(2048-len(data)+1)
                if not part:break
                data+=part
                if len(data)>2048:raise ValueError('health response bound')
                if b'\r\n\r\n' in data:
                    header,body=data.split(b'\r\n\r\n',1)
                    lengths=[line.split(b':',1)[1].strip() for line in header.split(b'\r\n')[1:] if line.lower().startswith(b'content-length:')]
                    if lengths:
                        if len(lengths)!=1 or not lengths[0].isdigit() or int(lengths[0])>64:raise ValueError('health body bound')
                        if len(body)>=int(lengths[0]):break
        header,body=data.split(b'\r\n\r\n',1)
        lines=header.split(b'\r\n')
        if (lines[0].split()[0:1] not in [[b'HTTP/1.0'],[b'HTTP/1.1']] or lines[0].split()[1:2]!=[b'200'] or body!=b'OK'
            or any(line.lower().startswith(b'transfer-encoding:') for line in lines[1:])):raise ValueError('unsupported or failed health reply')
        return dict(kind='native_daemon_ping_v1',status='responsive',endpoint_sha256=hashlib.sha256(endpoint.encode()).hexdigest(),seconds=time.monotonic()-start)
    except (OSError,ValueError,subprocess.SubprocessError):
        raise ValueError('native Docker health unavailable; no inference admitted') from None
