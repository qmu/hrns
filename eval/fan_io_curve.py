"""No-model fan I/O curve with independent receiver and a1000-pending barrier."""
import argparse,asyncio,hashlib,json,os,signal,subprocess,tempfile,threading,time
from pathlib import Path

def digest(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def write(p,r):p.write_text(json.dumps(r,indent=2)+'\n')

class Receiver:
 def __init__(self):
  self.loop=asyncio.new_event_loop();self.thread=threading.Thread(target=self.loop.run_forever);self.thread.start()
  self.call(self.start())
 def call(self,coro):return asyncio.run_coroutine_threadsafe(coro,self.loop).result(10)
 async def start(self):
  self.servers=[await asyncio.start_server(self.client,'127.0.0.1',0,backlog=4096) for _ in range(10)]
  self.ports=[s.sockets[0].getsockname()[1] for s in self.servers];self.tasks=set();await self.reset(False)
 async def reset(self,barrier):
  assert not self.tasks
  self.state=dict(received=[],completed=[],peak=0,active=0,read_errors=0,write_errors=0,barrier_timeouts=0)
  self.barrier=barrier;self.ready=asyncio.Event();self.started=time.monotonic()
 async def client(self,reader,writer):
  task=asyncio.current_task();self.tasks.add(task);active=False;index=None
  try:
   header=await asyncio.wait_for(reader.readuntil(b'\r\n\r\n'),5)
   line=header.split(b'\r\n',1)[0].decode();index=int(line.split(' ')[1].removeprefix('/job/'))
   assert 0<=index<1000 and line.startswith('GET /job/')
   self.state['received'].append(index);self.state['active']+=1;active=True
   self.state['peak']=max(self.state['peak'],self.state['active'])
   if self.state['active']==1000:self.ready.set()
   if self.barrier:
    try:await asyncio.wait_for(self.ready.wait(),3)
    except TimeoutError:self.state['barrier_timeouts']+=1
   await asyncio.sleep(.2 if self.barrier else .1)
   body=f'ok:{index}'.encode();writer.write(b'HTTP/1.1 200 OK\r\nConnection: close\r\nContent-Length: '+str(len(body)).encode()+b'\r\n\r\n'+body)
   try:await writer.drain();self.state['completed'].append(index)
   except (OSError,ConnectionError):self.state['write_errors']+=1
  except Exception:self.state['read_errors']+=1
  finally:
   if active:self.state['active']-=1
   writer.close()
   try:await writer.wait_closed()
   except (OSError,ConnectionError):pass
   self.tasks.discard(task)
 async def snapshot(self):return json.loads(json.dumps(self.state))
 async def stop(self):
  for s in self.servers:s.close();await s.wait_closed()
  tasks=list(self.tasks)
  for t in tasks:t.cancel()
  if tasks:await asyncio.gather(*tasks,return_exceptions=True)
 def close(self):
  self.call(self.stop());self.loop.call_soon_threadsafe(self.loop.stop);self.thread.join(5);assert not self.thread.is_alive();self.loop.close()

async def reference(port):
 async def request(index):
  reader,writer=await asyncio.open_connection('127.0.0.1',port)
  try:
   writer.write(f'GET /job/{index} HTTP/1.1\r\nHost: localhost\r\n\r\n'.encode());await writer.drain()
   wire=await asyncio.wait_for(reader.read(),8);assert wire.split(b'\r\n\r\n',1)[1]==f'ok:{index}'.encode();return index
  finally:writer.close();await writer.wait_closed()
 tasks=[]
 for start in range(0,1000,32):
  tasks.extend(asyncio.create_task(request(i)) for i in range(start,min(start+32,1000)));await asyncio.sleep(.01)
 return await asyncio.gather(*tasks)

def tree_rss(root):
 raw=subprocess.check_output(['ps','-axo','pid=,ppid=,rss='],text=True);children={};rss={}
 for line in raw.splitlines():
  pid,parent,kib=map(int,line.split());children.setdefault(parent,[]).append(pid);rss[pid]=kib
 pending=[root];total=0;count=0
 while pending:
  pid=pending.pop();total+=rss.get(pid,0);count+=1;pending.extend(children.get(pid,[]))
 return total,count

def run(plan,out):
 out.mkdir(mode=0o700);write(out/'configuration.json',plan)
 assert digest(plan['binary'])==plan['binary_sha256'] and digest(__file__)==plan['driver_sha256']
 receiver=Receiver();rows=[]
 try:
  receiver.call(receiver.reset(True));start=time.monotonic();indices=receiver.call(reference(receiver.ports[0]));stats=receiver.call(receiver.snapshot())
  qualified=sorted(indices)==list(range(1000)) and stats['peak']==1000 and stats['barrier_timeouts']==0
  write(out/'receiver-qualification.json',dict(passed=qualified,wall=time.monotonic()-start,stats=stats));assert qualified
  for cell in plan['cells']:
   directory=out/cell['name'];directory.mkdir();receiver.call(receiver.reset(cell['barrier']))
   with tempfile.TemporaryDirectory(prefix='hrns-fan-curve-',dir='/tmp') as temporary:
    root=Path(temporary);jobs=directory/'jobs.jsonl'
    jobs.write_text(''.join(json.dumps(dict(id=i,url=f'http://127.0.0.1:{receiver.ports[i%cell["listeners"]]}/job/{i}'))+'\n' for i in range(1000)))
    argv=[plan['binary'],'fan','--root',str(root),'--worker',plan['worker'],'--jobs',str(jobs.resolve()),'--nodes',f'local:{cell["window"]}','--out',str((directory/'run').resolve()),'--model','fixture:0','--http','loopback','--retries','0','--deadline','150','--memory-mib','64']
    if cell['batch']:argv+=['--http-start-batch',str(cell['batch'])]
    write(directory/'command.json',argv);started=time.monotonic();peak_rss=peak_processes=0;reason=None
    with (directory/'stdout').open('wb') as stdout,(directory/'stderr').open('wb') as stderr:
     process=subprocess.Popen(argv,cwd=root,env=dict(HOME=str(root),TMPDIR=str(root),PATH='/usr/bin:/bin'),stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr,start_new_session=True)
     while process.poll() is None:
      rss,count=tree_rss(os.getpid());peak_rss=max(peak_rss,rss);peak_processes=max(peak_processes,count)
      if rss>524288 or time.monotonic()-started>160:
       reason='sampled_memory_stop' if rss>524288 else 'outer_timeout';os.killpg(process.pid,signal.SIGKILL);break
      time.sleep(.02)
     process.wait(timeout=5)
    try:os.killpg(process.pid,0);os.killpg(process.pid,signal.SIGKILL);absent=False
    except ProcessLookupError:absent=True
    stats=receiver.call(receiver.snapshot());raw=directory/'run/results.jsonl';results=[json.loads(l) for l in raw.read_text().splitlines()] if raw.exists() else []
    exact=len(results)==1000 and all(r.get('id')==i and r.get('ok') is True and r.get('output')==dict(id=i,body=f'ok:{i}') for i,r in enumerate(results))
    row=dict(cell=cell,exit_code=process.returncode,wall_seconds=time.monotonic()-started,peak_topology_rss_kib=peak_rss,peak_topology_processes=peak_processes,stop_reason=reason,process_group_absent=absent,receiver=stats,exact_results=exact,result_records=len(results))
    row['accepted']=exact and absent and reason is None and stats['active']==0 and sorted(stats['received'])==list(range(1000)) and sorted(stats['completed'])==list(range(1000)) and all(stats[k]==0 for k in ['read_errors','write_errors','barrier_timeouts'])
    if cell['barrier']:row['accepted']=row['accepted'] and stats['peak']==1000
    rows.append(row);write(directory/'result.json',row);write(out/'result.json',dict(status='running',rows=rows));print(cell['name'],row['accepted'],round(row['wall_seconds'],3),stats['peak'],flush=True)
    if not absent or reason is not None:break
 finally:receiver.close()
 assert digest(plan['binary'])==plan['binary_sha256'] and digest(__file__)==plan['driver_sha256']
 write(out/'result.json',dict(status='closed',rows=rows,receiver_stopped=True,model_requests=0))
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--plan',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();run(json.loads(a.plan.read_text()),a.out.resolve())
