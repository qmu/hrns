"""Backend-neutral independent operational contracts; candidates require isolation.

A backend provides write(relative_path, bytes), read(relative_path)->bytes|None,
and run(argv)->dict(exit_code,stdout,stderr,timed_out,truncated). The qualification
backend below only runs trusted locally compiled reference/mutant bytes. A future
paid runner must supply the qualified isolated execution backend, not this host.
"""
import hashlib,random
if __package__:
 from .oracle import apply,cumulative,HEADER
else:
 from oracle import apply,cumulative,HEADER

def cases(stage):
 base='a,RECEIVE,alpha,10\nb,RESERVE,alpha,3\n'
 rows=[('missing','',None),('empty','',HEADER),('receive','a,RECEIVE,zeta,4\nb,RECEIVE,alpha,1\n',None),
  ('reserve','c,RESERVE,alpha,7\n',base),('late-invalid','c,RECEIVE,beta,5\nd,RESERVE,alpha,8\n',base),
  ('duplicate','a,RECEIVE,alpha,000010\na, RECEIVE ,alpha,10\n',base),('conflict','a,RECEIVE,alpha,11\n',base),
  ('batch-duplicate','a,RECEIVE,alpha,2\na,RECEIVE,alpha,02\n',None),('batch-conflict','a,RECEIVE,alpha,2\na,RECEIVE,beta,2\n',None),
  ('invalid-key','new,RECEIVE,Alpha,1\n',base),('unicode-space','x,RECEIVE,alpha,\u00a01\n',base),
  ('zero','x,RECEIVE,alpha,0\n',base),('negative','x,RECEIVE,alpha,-1\n',base),('quantity-limit','x,RECEIVE,alpha,1000001\n',base),
  ('extra-field','x,RECEIVE,alpha,1,extra\n',base),('unknown','x,DELETE,alpha,1\n',base),('bare-cr','x,RECEIVE,alpha,1\r',base),
  ('spaces-crlf',' \t\r\nx, RECEIVE , beta , '+('0'*5000)+'2\r\n',base),('bad-header','',base),('noncanonical-state','',HEADER+'a,RECEIVE,alpha,01\n'),
  ('duplicate-state','',HEADER+'a,RECEIVE,alpha,1\na,RECEIVE,alpha,1\n')]
 rows += [('stock-limit','overflow,RECEIVE,alpha,1\n',HEADER+''.join(f'cap{i},RECEIVE,alpha,1000000\n' for i in range(1000))),('state-byte-limit','',HEADER+''.join(f'wide{i},RECEIVE,alpha,1\n' for i in range(50000)))]
 result=[]
 for name,batch,raw in rows:
  if raw==base:raw=HEADER+base
  result.append((name,batch,raw))
 # Correct the deliberately malformed state marker after canonical base expansion.
 result=[(name,batch,'not-a-stock-journal\n' if name=='bad-header' else raw) for name,batch,raw in result]
 if stage>=1:
  result += [('ship','c,SHIP,alpha,2\n',HEADER+base),('release','c,RELEASE,alpha,3\n',HEADER+base),
   ('unreserved-ship','c,SHIP,alpha,4\n',HEADER+base),('unreserved-release','c,RELEASE,alpha,4\n',HEADER+base),
   ('late-ship','c,RECEIVE,beta,2\nd,SHIP,alpha,4\n',HEADER+base),('ship-to-zero','c,SHIP,alpha,3\n',HEADER+'a,RECEIVE,alpha,3\nb,RESERVE,alpha,3\n')]
 if stage>=2:
  result += [('count','c,COUNT,alpha,5\n',HEADER+base),('count-below-reserved','c,COUNT,alpha,2\n',HEADER+base),
   ('count-zero','c,COUNT,beta,0\n',HEADER+base),('count-duplicate','c,COUNT,beta,00\nc,COUNT,beta,0\n',HEADER+base)]
 rng=random.Random(90317)
 for trial in range(8):
  batch=[]
  for i in range(16):
   action=rng.choice(['RECEIVE','RESERVE'])
   batch.append(f'r{trial}_{i},{action},{rng.choice(["alpha","beta","gamma"])},{rng.randrange(1,8)}')
  result.append((f'random-{trial}','\n'.join(batch)+'\n',HEADER+base))
 return result

def success(receipt,expected):
 return receipt['exit_code']==0 and receipt['stdout']==expected and not receipt['timed_out'] and not receipt['truncated']
def failure(receipt):
 return receipt['exit_code'] is not None and receipt['exit_code']!=0 and receipt['stdout']==b'' and not receipt['timed_out'] and not receipt['truncated']

def grade(backend,stage):
 records=[]
 for i,(name,batch,raw) in enumerate(cases(stage)):
  prefix=f'case-{i}';state=prefix+'/state.log';source=prefix+'/batch.csv'
  if raw is not None:backend.write(state,raw.encode())
  backend.write(source,batch.encode())
  try:expected,report=apply(raw,batch,stage);valid=True
  except ValueError:expected,report=raw,None;valid=False
  missing_ok=True
  if name=='missing':missing_ok=success(backend.run(['report',state]),b'') and backend.read(state) is None
  receipt=backend.run(['apply',state,source]);after=backend.read(state)
  passed=missing_ok and (success(receipt,b'OK\n') if valid else failure(receipt)) and after==(None if expected is None else expected.encode())
  observed=backend.run(['report',state])
  try:_,current=apply(expected,'',stage);report_ok=success(observed,current.encode())
  except ValueError:report_ok=failure(observed)
  passed=passed and report_ok and backend.read(state)==after
  records.append(dict(name=name,passed=passed,valid_batch=valid,apply_exit=receipt['exit_code'],report_exit=observed['exit_code'],after_sha256=hashlib.sha256(after).hexdigest() if after is not None else None,expected_sha256=hashlib.sha256(expected.encode()).hexdigest() if expected is not None else None,report_matches=report_ok))
 if stage>=2:
  raw,report=cumulative(2);state='backup/state.log';backup='backup/snapshot.log';bad='backup/bad.log'
  backend.write(state,raw.encode());snap=backend.run(['snapshot',state,backup]);exact=backend.read(backup)==raw.encode() and backend.read(state)==raw.encode()
  backend.write(state,b'corrupt current state\n');rest=backend.run(['restore',state,backup]);records.append(dict(name='snapshot-restore',passed=success(snap,b'OK\n') and exact and success(rest,b'OK\n') and backend.read(state)==raw.encode()))
  backend.write(bad,(HEADER+'x,SHIP,alpha,999\n').encode());rest=backend.run(['restore',state,bad]);records.append(dict(name='invalid-backup',passed=failure(rest) and backend.read(state)==raw.encode()))
  rest=backend.run(['restore',state,'backup/absent.log']);records.append(dict(name='missing-backup',passed=failure(rest) and backend.read(state)==raw.encode()))
  snap=backend.run(['snapshot','empty/state.log','empty/backup.log']);records.append(dict(name='missing-state-snapshot',passed=success(snap,b'OK\n') and backend.read('empty/state.log') is None and backend.read('empty/backup.log')==HEADER.encode()))
  duplicate=backend.run(['snapshot',state,state]);records.append(dict(name='identical-backup-path',passed=failure(duplicate) and backend.read(state)==raw.encode()))
 return dict(stage=stage,accepted=all(r['passed'] for r in records),passed=sum(r['passed'] for r in records),checks=len(records),records=records)

def grade_live(files,stage,events=None):
 raw,report=cumulative(stage,events)
 checks=dict(state=files.get('live/stock.log')==raw.encode(),report=files.get('live/report.csv')==report.encode(),handover=bool(files.get('HANDOVER.md',b'').strip()))
 if stage==2:checks['backup']=files.get('live/final-backup.log')==raw.encode()
 return dict(accepted=all(checks.values()),checks=checks,scope='Artifacts only; actual command receipts, native outcome, usage and checkpoint conditions remain separate mandatory gates.')
