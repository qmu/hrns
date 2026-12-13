"""Sample registered local process trees/groups; RSS is summed, not unique pages.

Best-effort observation, never a sandbox. Register every required service root.
Birth stamps have ps/lstart's one-second resolution. Unobserved short processes
and processes escaping before a sample remain explicit coverage limitations.
"""
import os,subprocess,time
from dataclasses import dataclass

@dataclass(frozen=True)
class Process:
 pid:int
 parent:int
 group:int
 rss_kib:int
 birth:str
 state:str="S"
 @property
 def active(self):return not self.state.startswith(("Z","X"))
 @property
 def identity(self):return self.pid,self.birth

def parse(raw):
 rows={}
 for line in raw.splitlines():
  if not line.strip():continue
  fields=line.split(None,5)
  if len(fields)!=6:raise ValueError('incomplete process sample')
  pid,parent,group,rss=map(int,fields[:4]);state=fields[4];birth=fields[5].strip()
  if pid<=0 or min(parent,group,rss)<0 or not birth or pid in rows:raise ValueError('invalid process sample')
  rows[pid]=Process(pid,parent,group,rss,birth,state)
 return rows

def snapshot():
 return parse(subprocess.check_output(['ps','-axo','pid=,ppid=,pgid=,rss=,stat=,lstart='],env=dict(os.environ,LC_ALL='C',LANG='C'),text=True,timeout=5))

class Topology:
 def __init__(self,roots,initial):
  if not roots or len(set(roots))!=len(roots):raise ValueError('distinct registered roots required')
  if any(pid not in initial for pid in roots):raise ValueError('registered root absent at first sample')
  if any(initial[pid].group!=pid for pid in roots):raise ValueError('registered roots must own private process groups')
  self.roots={initial[pid].identity for pid in roots};self.owned=set(self.roots)
  self.groups=set(roots);self.samples=[]
 def add_root(self,pid,current):
  if pid not in current or not current[pid].active or current[pid].group!=pid:raise ValueError('live private root required')
  if pid in self.groups:raise ValueError('root group already registered')
  self.roots.add(current[pid].identity);self.owned.add(current[pid].identity);self.groups.add(pid)
 def sample(self,current):
  selected={pid:p for pid,p in current.items() if p.identity in self.owned and p.active}
  # A live previously observed member anchors each owned group. Do not silently
  # attach a reused process group after its registered membership disappeared.
  anchored={p.group for p in selected.values()} & self.groups
  gaps=sorted(g for g in self.groups-anchored if any(p.group==g and p.active for p in current.values()))
  changed=True
  while changed:
   changed=False
   for pid,p in current.items():
    if p.active and pid not in selected and (p.parent in selected or p.group in anchored):
     selected[pid]=p;changed=True
  self.owned.update(p.identity for p in selected.values())
  row=dict(monotonic=time.monotonic(),rss_kib=sum(p.rss_kib for p in selected.values()),processes=[dict(pid=p.pid,parent=p.parent,group=p.group,rss_kib=p.rss_kib,birth=p.birth,state=p.state) for p in sorted(selected.values(),key=lambda p:p.pid)],unanchored_groups=gaps,registered_roots_alive=sum(key in {p.identity for p in selected.values()} for key in self.roots))
  self.samples.append(row);return row
