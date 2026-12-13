"""Independent process grade for bounded native Web queue lock contention."""
import argparse
import fcntl
import http.client
import json
import os
from pathlib import Path
import select
import subprocess
import tempfile
import threading
import time
from urllib.parse import parse_qs, urlsplit


def probe(url, lock, payload, hold_seconds):
    output={}
    sent=threading.Event()
    def send():
        started=time.monotonic()
        try:
            conn=http.client.HTTPConnection('127.0.0.1',url.port,timeout=5)
            body=json.dumps(payload).encode()
            conn.connect()
            conn.request('POST','/api/queue/enqueue?t='+parse_qs(url.query)['t'][0],body=body,
                         headers={'Content-Type':'application/json','Host':url.netloc})
            sent.set()
            response=conn.getresponse()
            output['status']=response.status
            output['body']=json.loads(response.read())
            output['response_seconds']=round(time.monotonic()-started,3)
            conn.close()
        except Exception as error:output['error']=type(error).__name__
        finally:sent.set()
    fcntl.flock(lock,fcntl.LOCK_EX)
    thread=threading.Thread(target=send,daemon=True)
    thread.start()
    sent.wait(2)
    time.sleep(hold_seconds)
    output['responded_while_locked']=not thread.is_alive()
    fcntl.flock(lock,fcntl.LOCK_UN)
    thread.join(timeout=5)
    output['joined']=not thread.is_alive()
    return output


def grade(binary):
    with tempfile.TemporaryDirectory(prefix='hrns-queue-lock-grade-') as name:
        base=Path(name);root=base/'workspace';root.mkdir()
        queue=base/'queue';fixture=base/'fixture.json';fixture.write_text('[]')
        proc=subprocess.Popen([str(binary),'--web','--root',str(root),'--web-queue',str(queue),
            '--no-queue-autostart','--fixture',str(fixture)],stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,env={'HOME':str(base),'PATH':'','TMPDIR':str(base)})
        try:
            if not select.select([proc.stdout],[],[],10)[0]:
                return {'passed':False,'reason':'server_url_timeout'}
            line=proc.stdout.readline().decode()
            if not line.startswith('hrns UI: '):
                return {'passed':False,'reason':'server_start','stderr':proc.stderr.read(400).decode(errors='replace')}
            url=urlsplit(line.removeprefix('hrns UI: ').strip())
            lock_path=queue/'.hrns/queue.lock'
            with lock_path.open('r+') as lock:
                short=probe(url,lock,{'id':'short','prompt':'bounded short contention'},.12)
                long=probe(url,lock,{'id':'long','prompt':'must remain absent'},1.0)
            record=json.loads((queue/'.hrns/queue.record').read_text())
            jobs={row['id']:row for row in record['jobs']}
            checks={
                'short_contention_enqueues':short.get('status')==200 and short.get('body',{}).get('status')=='queued',
                'long_contention_fails_bounded':long.get('status')==400 and long['responded_while_locked'] and long.get('response_seconds',99)<0.9,
                'no_duplicate_or_long_effect':set(jobs)=={'short'},
                'requests_finish':short['joined'] and long['joined'],
                'server_stays_available':proc.poll() is None,
            }
            return {'passed':all(checks.values()),'checks':checks,'short':short,'long':long}
        finally:
            if proc.poll() is None:proc.terminate()
            try:proc.communicate(timeout=5)
            except subprocess.TimeoutExpired:proc.kill();proc.communicate(timeout=5)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('binary',type=Path)
    args=parser.parse_args();result=grade(args.binary.resolve())
    print(json.dumps(result,indent=2))
    raise SystemExit(0 if result['passed'] else 1)
