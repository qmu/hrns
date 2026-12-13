"""Parent-only expected values; no candidate imports or execution."""
import random,re,struct
from pathlib import Path
BASE=Path(__file__).resolve().parent
MAX=(1<<32)-1

def oracle(jobs,capacity):
 if capacity==0 or len(jobs)>128:return None
 valid=lambda s:re.fullmatch('[A-Za-z][A-Za-z0-9_-]{0,15}',s) is not None
 data={j['id']:j for j in jobs}
 if len(data)!=len(jobs) or any(not valid(j['id']) or not 1<=j['cost']<=capacity for j in jobs):return None
 if any(not valid(d) or d==j['id'] or d not in data for j in jobs for d in j['deps']):return None
 remaining=set(data);finished=set();waves=[]
 while remaining:
  available=sorted(n for n in remaining if set(data[n]['deps'])<=finished)
  if not available:return None
  selected=[];left=capacity
  for n in available:
   if data[n]['cost']<=left:selected.append(n);left-=data[n]['cost']
  if not selected:return None
  waves.append(selected);remaining.difference_update(selected);finished.update(selected)
 return waves

def job(id,cost=1,deps=()):return dict(id=id,cost=cost,deps=list(deps))
def cases():
 rows=[('empty',[],1),('zero-empty',[],0),('same-wave-dependency',[job('a'),job('b',deps=['a']),job('c')],2),('skip-does-not-fit',[job('a',2),job('b',2),job('c')],3),('duplicate-deps',[job('a'),job('b',deps=['a','a'])],2),('self',[job('a',deps=['a'])],2),('cycle-after-valid-wave',[job('free'),job('a',deps=['b']),job('b',deps=['a'])],2),('missing',[job('a',deps=['x'])],3),('duplicate-id',[job('a'),job('a')],3),('zero-cost',[job('a',0)],3),('oversize-cost',[job('a',4)],3),('max-capacity',[job('a',MAX),job('b')],MAX),('sum-overflow',[job('a',1<<31),job('b',1<<31)],MAX),('order-case',[job('b'),job('A'),job('a'),job('Z')],2),('max-id',[job('A'+'1'*15)],1),('limit-128',[job('n'+str(i)) for i in range(128)],MAX),('limit-129',[job('n'+str(i)) for i in range(129)],MAX),('chain-128',[job('n'+str(i),deps=[] if i==0 else ['n'+str(i-1)]) for i in range(128)],2)]
 for i,bad in enumerate(['','1bad','a b',' a','a/','a.','é','雪','a\n','a' *17]):rows.append((f'invalid-id-{i}',[job(bad)],1))
 rows.append(('invalid-dependency-id',[job('a',deps=[' b'])],2))
 rng=random.Random(20261113)
 for i in range(24):
  cap=rng.randint(1,9);jobs=[]
  for n in range(rng.randint(1,9)):
   deps=['n'+str(k) for k in range(n) if rng.random()<.3]
   if deps and rng.random()<.5:deps.append(deps[0])
   jobs.append(job('n'+str(n),rng.randint(1,cap),deps))
  rng.shuffle(jobs);rows.append((f'dag-{i}',jobs,cap))
 return rows

def encode(waves):
 if waves is None:return 'ERR'
 data=bytearray(struct.pack('<Q',len(waves)))
 for wave in waves:
  data.extend(struct.pack('<Q',len(wave)))
  for id in wave:
   b=id.encode();data.extend(struct.pack('<Q',len(b)));data.extend(b)
 return 'OK:'+data.hex()

def seed(name='job-waves'):
 if name!='job-waves':raise ValueError('unknown scheduling task')
 return {str(p.relative_to(BASE/'seed')):p.read_text() for p in (BASE/'seed').rglob('*') if p.is_file()}
