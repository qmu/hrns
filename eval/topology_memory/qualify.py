"""One bounded trusted sampler control; no harness/model/network measurement."""
import argparse,hashlib,json,os,shutil,signal,subprocess,sys,tempfile,time
from pathlib import Path
from sampler import Topology,snapshot
CHILD='''import os,sys,time
from pathlib import Path
root=Path(sys.argv[1]);prefix=sys.argv[2];size=int(sys.argv[3])
allocation=bytearray(size*1024*1024)
for i in range(0,len(allocation),4096):allocation[i]=1
(root/(prefix+'.ready')).write_text(str(os.getpid()))
while not (root/(prefix+'.stop')).exists():time.sleep(.02)
'''
PARENT='''import subprocess,sys,time
from pathlib import Path
root=Path(sys.argv[1])
child=subprocess.Popen([sys.executable,'-c',sys.argv[2],str(root),'child','32'],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
(root/'child.pid').write_text(str(child.pid))
while not (root/'parent.stop').exists():time.sleep(.02)
'''

def run(out):
 out.mkdir(mode=0o700,parents=True);processes=[];result=dict(qualified=False,model_requests=0,scope='Trusted sampler controls only; no product memory, startup or comparative result.')
 root=Path(tempfile.mkdtemp(prefix='hrns-topology-control-',dir='/tmp'));result['temporary_directory']=str(root)
 try:
  env=dict(HOME=str(root),PATH=os.defpath,LANG='C')
  owner=subprocess.Popen([sys.executable,'-c',PARENT,str(root),CHILD],env=env,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True);processes.append(owner)
  other=subprocess.Popen([sys.executable,'-c',CHILD,str(root),'other','16'],env=env,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True);processes.append(other)
  (out/'processes.json').write_text(json.dumps(dict(owner=owner.pid,other=other.pid))+'\n')
  initial=snapshot();client=Topology([owner.pid],initial);whole=Topology([owner.pid,other.pid],initial)
  deadline=time.monotonic()+5
  while not all((root/n).exists() for n in ['child.ready','other.ready']):
   if time.monotonic()>deadline or owner.poll() is not None or other.poll() is not None:raise RuntimeError('trusted allocation control failed')
   time.sleep(.02)
  child=int((root/'child.ready').read_text());other_pid=int((root/'other.ready').read_text());assert other_pid==other.pid
  for _ in range(10):
   rows=snapshot();client.sample(rows);whole.sample(rows);time.sleep(.05)
  first=client.samples[-1];all_roots=whole.samples[-1]
  ids={p['pid'] for p in first['processes']};assert owner.pid in ids and child in ids and other.pid not in ids
  child_rss=next(p['rss_kib'] for p in first['processes'] if p['pid']==child)
  assert child_rss>=28*1024,'touched allocation not observable'
  assert all_roots['rss_kib']-first['rss_kib']>=12*1024,'required second service omitted'
  (root/'parent.stop').touch();owner.wait(timeout=3)
  for _ in range(3):client.sample(snapshot());time.sleep(.05)
  after=client.samples[-1];assert child in {p['pid'] for p in after['processes']} and after['registered_roots_alive']==0
  assert not any(s['unanchored_groups'] for s in client.samples)
  result.update(qualified=True,owner_pid=owner.pid,child_pid=child,unrelated_pid=other.pid,child_rss_kib=child_rss,client_rss_kib=first['rss_kib'],two_root_rss_kib=all_roots['rss_kib'],child_retained_after_parent_exit=True,unrelated_excluded=True,second_registered_service_counted=True)
 except Exception as error:result.update(error_type=type(error).__name__,reason=str(error)[:300])
 finally:
  for n in ['parent.stop','child.stop','other.stop']:(root/n).touch()
  (out/'pre-cleanup.json').write_text(json.dumps(result,indent=2)+'\n')
  deadline=time.monotonic()+3
  while time.monotonic()<deadline:
   for proc in processes:proc.poll()
   rows=snapshot()
   if all(not any(p.group==proc.pid and p.active for p in rows.values()) for proc in processes):break
   time.sleep(.05)
  forced=[]
  for proc in processes:
   if any(p.group==proc.pid and p.active for p in snapshot().values()):
    os.killpg(proc.pid,signal.SIGKILL);forced.append(proc.pid)
   proc.wait(timeout=3)
  rows=snapshot();result['groups_absent']=all(not any(p.group==proc.pid and p.active for p in rows.values()) for proc in processes);result['forced_groups']=forced
  result['qualified']=result['qualified'] and result['groups_absent'] and not forced
  for name,tracker in [('client',locals().get('client')),('whole',locals().get('whole'))]:
   if tracker:(out/(name+'-samples.json')).write_text(json.dumps(tracker.samples,indent=2)+'\n')
 if result.get('groups_absent'):shutil.rmtree(root)
 result['temporary_directory_removed']=not Path(result['temporary_directory']).exists()
 (out/'result.json').write_text(json.dumps(result,indent=2)+'\n');return result
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True);a=p.parse_args();r=run(a.out.resolve());print(json.dumps(r));raise SystemExit(not r['qualified'])
