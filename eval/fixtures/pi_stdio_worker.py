from pathlib import Path
import json,subprocess,time,os,sys,stat,collections
base=Path(sys.argv[1]);root=base/'stdio';workspace=root/'workspace';bundle=base/'hrns-0.1.0-linux-arm64-standard'
(root/'live-hold.lua').write_text('hrns.on("done", function() host.sleep(500) end)\n')
command=[str(bundle/'bin/hrns'),'--root',str(workspace),'--config',str(root/'live-worker.json'),'--plugin',str(root/'live-hold.lua'),'--json','-p','Read README.md and repair the implementation. Keep the documented API. Commands are unavailable: inspect the code and report what you changed and what you could not verify. Do not claim to have run tests.']
peaks={};samples=0;timed_out=False;began=time.monotonic()
with (root/'live.stderr').open('wb') as err:
 p=subprocess.Popen(command,stdin=sys.stdin.buffer,stdout=sys.stdout.buffer,stderr=err,env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8'})
 while p.poll() is None:
  if time.monotonic()-began>120 or (root/'live.stderr').stat().st_size>8*1024*1024:
   p.kill();timed_out=True;break
  try:
   lines=Path(f'/proc/{p.pid}/status').read_text().splitlines()
   if any(x=='Name:\thrns' for x in lines):
    samples+=1
    for line in lines:
     parts=line.split()
     if len(parts)==3 and parts[0] in ['VmRSS:','VmHWM:','VmSwap:'] and parts[2]=='kB':peaks[parts[0][:-1]]=max(peaks.get(parts[0][:-1],0),int(parts[1])*1024)
  except OSError:pass
  time.sleep(.005)
 p.wait(timeout=3)
events=[]
for line in (workspace/'.hrns/main.jsonl').read_bytes().splitlines():
 try:
  event=json.loads(line);events.append(event.get('event',event))
 except ValueError:pass
files={};size=0
for directory,dirs,names,descriptor in os.fwalk(workspace,follow_symlinks=False):
 dirs[:]=[x for x in dirs if x!='.hrns']
 for d in dirs:
  if stat.S_ISLNK(os.stat(d,dir_fd=descriptor,follow_symlinks=False).st_mode):raise ValueError('unsafe submission directory')
 for name in names:
  fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=descriptor)
  with os.fdopen(fd,'rb') as stream:
   info=os.fstat(stream.fileno())
   if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or info.st_size>1024*1024:raise ValueError('unsafe submission file')
   data=stream.read(1024*1024+1)
  size+=len(data)
  if len(files)>=128 or size>8*1024*1024:raise ValueError('submission over bound')
  files[str((Path(directory)/name).relative_to(workspace))]=data.decode('utf-8')
report={'exit_code':p.returncode,'timed_out':timed_out,'wall_seconds_including_500ms_completion_hold':time.monotonic()-began,'worker_observed_peak_bytes':peaks,'proc_status_samples':samples,'done_observed':any(e.get('type')=='done' for e in events),'tool_counts':dict(collections.Counter(e.get('name') for e in events if e.get('type')=='tool_end')),'exec_tool_calls':sum(e.get('name')=='exec' for e in events if e.get('type')=='tool_start'),'files':files}
(root/'live-report.json').write_text(json.dumps(report,indent=2)+'\n')
