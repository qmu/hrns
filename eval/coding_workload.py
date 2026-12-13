"""Existing exposed task families, reused without changing seeds or graders."""
import hashlib,json
from pathlib import Path
from coding_tasks_v1 import seed as micro_seed
from run_coding_comparison_v1 import Script as MicroScript
from qualify_coding_tasks_v1 import grade_submission as micro_grade
from coding_debug_lru_v1 import seed as lru_seed
from run_debug_lru_v1 import Script as LruScript
from qualify_debug_lru_v1 import grade_submission as lru_grade
from schedule_task_v1.oracle import seed as schedule_seed
from schedule_task_v1.wire import Script as ScheduleScript
from schedule_task_v1.qualify import grade_submission as schedule_grade

BASE=Path(__file__).resolve().parent
REGISTRY={
 'intervals':(micro_seed,MicroScript,micro_grade,1,['coding_tasks_v1.py','qualify_coding_tasks_v1.py','coding_reference_v1/intervals.rs']),
 'ledger':(micro_seed,MicroScript,micro_grade,1,['coding_tasks_v1.py','qualify_coding_tasks_v1.py','coding_reference_v1/ledger.rs']),
 'lru-repair':(lru_seed,LruScript,lru_grade,5,['coding_debug_lru_v1.py','qualify_debug_lru_v1.py','run_debug_lru_v1.py']),
 'job-waves':(schedule_seed,ScheduleScript,schedule_grade,4,['schedule_task_v1/oracle.py','schedule_task_v1/wire.py','schedule_task_v1/qualify.py','schedule_task_v1/reference.rs']),
}

def specification(name):
 make_seed,_,_,minimum,paths=REGISTRY[name]
 sources={p:hashlib.sha256((BASE/p).read_bytes()).hexdigest() for p in paths}
 data=dict(name=name,seed=make_seed(name),sources=sources)
 return dict(task_sha256=hashlib.sha256(json.dumps(data,sort_keys=True).encode()).hexdigest(),minimum_tests=minimum)

def seed(name):return REGISTRY[name][0](name)
def script(arm,name,model):return REGISTRY[name][1](arm,name,model)

def normalized_grade(result,receipt):
 confirmed=receipt.get('cleanup_confirmed') is True and result.get('cleanup_confirmed',True) is True
 return dict(result,cleanup_confirmed=confirmed,accepted=result.get('accepted') is True and confirmed,measured=result.get('measured') is True and confirmed)

def grade(name,root,out,image,docker):
 result=REGISTRY[name][2](name,root,out,image,docker)
 try:receipt=json.loads((Path(out)/'receipt.json').read_text())
 except (OSError,ValueError):receipt={}
 normalized=normalized_grade(result,receipt)
 with (Path(out)/'normalized-grade.json').open('x') as output:output.write(json.dumps(normalized,indent=2)+'\n')
 return normalized
