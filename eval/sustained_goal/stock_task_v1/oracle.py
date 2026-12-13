"""Independent bounded stock journal oracle and cumulative operational expectations."""
import re
from pathlib import Path
BASE=Path(__file__).resolve().parent
HEADER='stock-v1\n'
def apply(raw,batch,stage=2):
 if batch.endswith('\r'):raise ValueError('bare CR')
 items={};seen={};journal=[]
 def operation(line,replay=False):
  fields=[f.strip(' \t') for f in line.split(',')]
  if len(fields)!=4:raise ValueError('fields')
  key,action,sku,quantity=fields
  if not re.fullmatch(r'[A-Za-z0-9_-]{1,24}',key) or not re.fullmatch(r'[a-z][a-z0-9-]{0,15}',sku):raise ValueError('key')
  if not re.fullmatch(r'[0-9]+',quantity):raise ValueError('quantity')
  normalized=quantity.lstrip('0') or '0'
  if len(normalized)>7:raise ValueError('quantity')
  n=int(normalized)
  allowed=['RECEIVE','RESERVE']+(['SHIP','RELEASE'] if stage>=1 else [])+(['COUNT'] if stage>=2 else [])
  if action not in allowed or n>1000000 or (n==0 and action!='COUNT'):raise ValueError('operation')
  row=f'{key},{action},{sku},{n}'
  if key in seen:
   if replay or seen[key]!=row:raise ValueError('conflicting or noncanonical id')
   return
  total,reserved=items.get(sku,(0,0))
  if action=='RECEIVE':total+=n
  elif action=='RESERVE':reserved+=n
  elif action=='SHIP':total-=n;reserved-=n
  elif action=='RELEASE':reserved-=n
  else:total=n
  if not 0<=reserved<=total<=1000000000:raise ValueError('stock bounds')
  items[sku]=(total,reserved);seen[key]=row;journal.append(row)
 if raw is not None:
  if len(raw.encode())>1048576 or not raw.startswith(HEADER):raise ValueError('state')
  for line in raw[len(HEADER):].splitlines():operation(line,replay=True)
  if HEADER+''.join(line+'\n' for line in journal)!=raw:raise ValueError('noncanonical')
 for line in batch.split('\n'):
  if line.endswith('\r'):line=line[:-1]
  if line.strip(' \t'):operation(line)
 new=HEADER+''.join(line+'\n' for line in journal)
 if len(new.encode())>1048576:raise ValueError('state limit')
 report=''.join(f'{sku},{t},{r},{t-r}\n' for sku,(t,r) in sorted(items.items()))
 return new,report

def cumulative(stage,events=None):
 events=BASE/'events' if events is None else Path(events)
 raw=None;report=''
 # CSV newline validity belongs to apply(), not universal-newline translation.
 for i in range(stage+1):raw,report=apply(raw,(events/f'batch-{i}.csv').read_bytes().decode('utf-8'),stage=i)
 return raw,report
