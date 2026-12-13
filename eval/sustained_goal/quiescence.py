"""Suspend the registered private server group during checkpoint/grade only."""
from contextlib import contextmanager
import os
from pathlib import Path
import signal
import subprocess
import time


def members(group):
    text=subprocess.check_output(['/bin/ps','-axo','pid=,pgid=,stat='],text=True,timeout=3)
    return [(int(pid),state) for line in text.splitlines() if len(parts:=line.split())==3
            for pid,pgid,state in [parts] if int(pgid)==group]


@contextmanager
def suspended(process, wallet_factory, receipt):
    if process.poll() is not None:raise RuntimeError('private server already exited')
    os.killpg(process.pid,signal.SIGSTOP)
    try:
        deadline=time.monotonic()+3
        while True:
            observed=members(process.pid)
            if observed and all('T' in state for _,state in observed):break
            if time.monotonic()>deadline:raise RuntimeError('private server group did not suspend')
            time.sleep(.02)
        wallet=wallet_factory()
        try:
            if wallet.db.execute('SELECT id FROM requests WHERE usage IS NULL LIMIT 1').fetchone():
                raise RuntimeError('provider usage outstanding during checkpoint')
        finally:wallet.close()
        import json
        Path(receipt).write_text(json.dumps(dict(process_group=process.pid,members=observed,status='suspended',
            scope='Registered process group only; does not certify absence of escaped malicious descendants.'),indent=2)+'\n')
        yield
    finally:
        os.killpg(process.pid,signal.SIGCONT)
