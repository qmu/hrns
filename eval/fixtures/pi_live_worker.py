"""Run one task-mode worker over SSH stdio on the Pi and sample its memory; never touches credentials."""
from pathlib import Path
import json,os,subprocess,sys,time
base=Path(sys.argv[1]).resolve(strict=True)
command=[str(base/'hrns'),'--root',str(base/'workspace'),'--task',str(base/'task.json'),'--config',str(base/'config.json'),'-p']
peaks={};samples=0;timed_out=False;began=time.monotonic();writes=0
support={}  # sampler itself and its sshd session parent, separately
def rss(pid):
    for line in Path(f'/proc/{pid}/status').read_text().splitlines():
        if line.startswith('VmRSS:'):return int(line.split()[1])*1024
    return 0
with (base/'worker.stderr').open('wb') as err:
    p=subprocess.Popen(command,stdin=sys.stdin.buffer,stdout=sys.stdout.buffer,stderr=err,env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8'})
    while p.poll() is None:
        if time.monotonic()-began>180 or (base/'worker.stderr').stat().st_size>1024*1024:
            p.kill();timed_out=True;break
        try:
            for line in Path(f'/proc/{p.pid}/status').read_text().splitlines():
                parts=line.split()
                if len(parts)==3 and parts[0] in ('VmRSS:','VmHWM:','VmSwap:') and parts[2]=='kB':
                    peaks[parts[0][:-1]]=max(peaks.get(parts[0][:-1],0),int(parts[1])*1024)
            for line in Path(f'/proc/{p.pid}/io').read_text().splitlines():
                if line.startswith('write_bytes:'):writes=max(writes,int(line.split()[1]))
            samples+=1
            for name,pid in (('sampler',os.getpid()),('ssh_session',os.getppid())):
                support[name]=max(support.get(name,0),rss(pid))
        except (OSError,ValueError):pass
        time.sleep(.005)
    code=p.wait(timeout=5)
(base/'peaks.json').write_text(json.dumps(dict(peaks_bytes=peaks,samples=samples,timed_out=timed_out,exit_code=code,
    max_observed_write_bytes=writes,support_peak_rss_bytes=support,wall_seconds=time.monotonic()-began)))
sys.exit(code)
