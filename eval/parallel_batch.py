"""Read trusted, preregistered parent results; never execute or regrade candidates."""
import math
from run_coding_comparison_v1 import observed_tests

def summarize(batch):
 jobs=batch['workload'];rows=batch['rows'];seconds=batch['elapsed_seconds']
 def sha(value):return type(value) is str and len(value)==64 and all(c in '0123456789abcdef' for c in value)
 if not sha(batch.get('protocol_sha256')) or any(not sha(j.get('task_sha256')) for j in jobs.values()):raise ValueError('registered protocol/task hashes required')
 if not jobs or len({j['task_sha256'] for j in jobs.values()})!=len(jobs):raise ValueError('distinct workload specifications required')
 if type(seconds) not in [int,float] or not math.isfinite(seconds) or seconds<=0:raise ValueError('positive finite batch wall time required')
 if len({r['job_id'] for r in rows})!=len(rows) or any(r['job_id'] not in jobs for r in rows):raise ValueError('duplicate or unexpected job')
 if any(type(r.get('run_id')) is not str or not r['run_id'] for r in rows) or len({r['run_id'] for r in rows})!=len(rows):raise ValueError('missing or duplicate ledger run')
 accepted=[];known=dict(requests=0,tokens=0,micro_usd=0);unknown=[]
 for job_id,spec in jobs.items():
  minimum=spec['minimum_tests']
  if type(minimum) is not int or minimum<1:raise ValueError('coding test requirement missing')
  row=next((r for r in rows if r['job_id']==job_id),{})
  usage=row.get('usage_upper',{})
  if set(usage)==set(known) and all(type(v) is int and v>=0 for v in usage.values()) and row.get('unresolved')==0:
   for key in known:known[key]+=usage[key]
  else:unknown.append(job_id)
  grade=row.get('grade',{})
  passed=(row.get('status')=='accepted' and row.get('native_completed') is True
   and all(row.get(k) is True for k in ['drained','candidate_cleanup_confirmed','workspace_cleanup_confirmed','bridge_stopped'])
   and row.get('wallet_halted') is False and row.get('unresolved')==0 and row.get('broker_exit')==0 and row.get('broker_forced',False) is False
   and all(grade.get(k) is True for k in ['accepted','measured','cleanup_confirmed'])
   and all(c.get('result',{}).get('cleanup_confirmed') is True for c in row.get('commands',[]))
   and any(n>=minimum for n in observed_tests(row.get('commands',[]),row.get('final_source',{}) if batch.get('bind_tested_source',False) else None)))
  if passed:accepted.append(job_id)
 return dict(scheduled=len(jobs),accepted=accepted,all_accepted=len(accepted)==len(jobs) and not unknown,
  elapsed_seconds=seconds,known_usage=known,usage_complete=not unknown,usage_unknown_jobs=unknown)

def compare(serial,parallel):
 left=summarize(serial);right=summarize(parallel);reasons=[]
 if serial['workload']!=parallel['workload']:reasons.append('different workload or test requirements')
 if serial['protocol_sha256']!=parallel['protocol_sha256']:reasons.append('different registered configuration')
 if serial['inference_kind']!='real' or parallel['inference_kind']!='real':reasons.append('scripted or unsupported inference track')
 if type(serial['concurrency']) is not int or serial['concurrency']!=1 or type(parallel['concurrency']) is not int or not 2<=parallel['concurrency']<=len(parallel['workload']):reasons.append('unmatched concurrency conditions')
 if {r['run_id'] for r in serial['rows']}&{r['run_id'] for r in parallel['rows']}:reasons.append('ledger run reused across conditions')
 if not left['all_accepted'] or not right['all_accepted']:reasons.append('incomplete accepted quality or usage')
 return dict(serial=left,parallel=right,comparable=not reasons,reasons=reasons,
  batch_speedup=left['elapsed_seconds']/right['elapsed_seconds'] if not reasons else None,
  scope='Whole-batch wall ratio at matched accepted quality; not provider reasoning overlap, statistical ranking or native-fan proof. Parent registration/provenance must be validated separately.')
