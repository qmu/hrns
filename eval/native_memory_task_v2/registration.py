"""Fixed fresh-case staged pilot; controller choices cannot come from plan fields."""
from native_memory_task_v1.registration import ROOT,sha,design as previous_design,REQUIRED as SHARED,verify_contract,verify_pushed_contract
from .oracle import task

REQUIRED=SHARED|{'eval/native_memory_task_v2/'+n+'.py' for n in ['__init__','live','registration','oracle']}


def design():
    value=previous_design()
    value.update(kind='native_memory_quality_pilot_v2',task=task())
    return value


def verify_files(plan,root=ROOT):
    return verify_contract(plan,root,design(),REQUIRED)


def verify_pushed(path,root=ROOT):
    return verify_pushed_contract(path,root,verify_files)
