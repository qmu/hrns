"""Read-only sampled RSS sums for evaluation; not physical/unique memory."""
import os,subprocess,time

def descendants(rows,root):
 children={}
 for pid,row in rows.items():children.setdefault(row['ppid'],[]).append(pid)
 pending=[root];seen=set()
 while pending:
  pid=pending.pop()
  if pid in seen or pid not in rows:continue
  seen.add(pid);pending.extend(children.get(pid,[]))
 return seen

def snapshot(product_pid,controller_pid=None):
 controller_pid=os.getpid() if controller_pid is None else controller_pid
 before=time.monotonic()
 text=subprocess.check_output(['ps','-axo','pid=,ppid=,rss='],text=True,timeout=3)
 rows={}
 for line in text.splitlines():
  pid,ppid,rss=map(int,line.split())
  if pid in rows or rss<0:raise ValueError('invalid process snapshot')
  rows[pid]=dict(ppid=ppid,rss_kib=rss)
 product=descendants(rows,product_pid);topology=descendants(rows,controller_pid)
 if not product<=topology:raise ValueError('product escaped controller tree during sample')
 selected={str(pid):rows[pid] for pid in sorted(topology)}
 return dict(started=before,finished=time.monotonic(),product_root_present=product_pid in rows,
  product_pids=sorted(product),topology=selected,
  product_rss_kib=sum(rows[pid]['rss_kib'] for pid in product),
  topology_rss_kib=sum(rows[pid]['rss_kib'] for pid in topology))

def summarize(samples):
 return dict(samples=len(samples),valid=bool(samples) and any(r['product_root_present'] for r in samples),
  product_peak_rss_kib=max((r['product_rss_kib'] for r in samples),default=None),
  topology_peak_rss_kib=max((r['topology_rss_kib'] for r in samples),default=None),
  product_peak_processes=max((len(r['product_pids']) for r in samples),default=None),
  topology_peak_processes=max((len(r['topology']) for r in samples),default=None),
  scope='sampled RSS sums; shared mappings double-counted, short peaks may be missed; topology includes Python fixture/observer and ps')
