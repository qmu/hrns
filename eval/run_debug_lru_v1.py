"""Prospective new repair family; qualification by default, live requires pushed registration."""
import argparse,hashlib,json,platform,subprocess,os,sys
from pathlib import Path
from coding_debug_lru_v1 import task,seed,REPAIRS
from qualify_debug_lru_v1 import grade_submission
from run_coding_comparison_v1 import ROOT,cell,write,uncertain
from probe_clients import runtime_digest
from container_worker import Docker

def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def task_digest():return hashlib.sha256(json.dumps(dict(task=task(),seed=seed()),sort_keys=True).encode()).hexdigest()

class Script:
    def __init__(self,arm,name,model):self.arm=arm;self.model=model;self.calls=[]
    def complete(self,body):
        self.calls.append(body);i=len(self.calls);name=None;args=None
        if i in [1,2]:name,args='read',dict(path='README.md' if i==1 else 'src/cache.rs')
        elif i in [3,4]:
            path='src/cache.rs' if i==3 else 'src/command.rs';text=REPAIRS[path]
            if self.arm=='opencode':name,args='patch',dict(patchText='*** Begin Patch\n*** Delete File: /workspace/'+path+'\n*** Add File: /workspace/'+path+'\n'+''.join('+'+l+'\n' for l in text.splitlines())+'*** End Patch')
            else:name,args='write',dict(path=path,content=text)
        elif i==5:name,args=('exec',dict(argv=['cargo','test','--offline'])) if self.arm=='hrns' else ('bash' if self.arm=='pi' else 'shell',dict(command='cargo test --offline'))
        elif i==6 and self.arm=='hrns':name,args='plan',dict(finish='Synthetic repair and five local tests verified.',finish_status='completed')
        elif i!=6:raise ValueError('script exhausted')
        output=[dict(type='function_call',id=f'fc{i}',call_id=f'call{i}',name=name,namespace='hrns',arguments=json.dumps(args),status='completed')] if name else [dict(type='message',id='final',role='assistant',status='completed',content=[dict(type='output_text',text='Synthetic repair verified.',annotations=[])])]
        return dict(id=f'resp{i}',model=self.model,status='completed',output=output,usage=dict(input_tokens=20,output_tokens=5,total_tokens=25))

def validate(plan,path,live):
    assert plan['kind']=='coding_debug_lru_v1' and plan['order']==['pi','hrns','opencode'] and plan['model']=='gpt-6-luna'
    assert plan['per_run']==dict(requests=24,tokens=2000000,micro_usd=5000000) and plan['campaign']==dict(requests=72,tokens=6000000,micro_usd=15000000)
    assert plan['attempts_per_cell']==1 and plan['python_version']==sys.version
    assert plan['max_output']==4096 and plan['input_bound']==1050000 and plan['wall']==300 and plan['minimum_tests']==5
    assert plan['prices']==dict.fromkeys(['input','cached','cache_write','cache_write_12h','output'],1650000)
    assert plan['task_sha256']==task_digest() and plan['platform']==platform.platform()
    required={'eval/run_debug_lru_v1.py','eval/coding_debug_lru_v1.py','eval/qualify_debug_lru_v1.py','eval/run_coding_comparison_v1.py'}
    assert required<=set(plan['sources'])
    for name,expected in plan['sources'].items():assert digest(ROOT/name)==expected,name
    for name,expected in plan['runtimes'].items():assert runtime_digest(name)==expected,name
    for key in ['helper_image','rust_image']:Docker(plan['docker']).inspect(plan[key])
    if live:
        assert path.parent/'run-1'==Path(plan['live_output'])
        for name in [*plan['sources'],str(path.resolve().relative_to(ROOT))]:assert subprocess.check_output(['git','show','@{upstream}:'+name],cwd=ROOT)==(ROOT/name).read_bytes(),name

def run(plan,path,output,live=False):
    validate(plan,path,live)
    if live:assert output==Path(plan['live_output'])
    output.mkdir(mode=0o700);write(output/'driver.json',dict(pid=os.getpid(),external_model=live,plan_sha256=digest(path)));(output/'driver.py').write_bytes(Path(__file__).read_bytes())
    rows=[];halt=False
    for index,arm in enumerate(plan['order']):
        if halt:rows.append(dict(arm=arm,status='unexercised'));continue
        row=cell(plan,output/f'{index}-{arm}',output/'wallet.sqlite','lru-repair',arm,not live,script_factory=Script,seed_factory=seed,grader=grade_submission,minimum_tests=5)
        rows.append(row);halt=uncertain(row) or row['status']=='inconclusive';write(output/'result.json',dict(rows=rows,status='running',external_model=live));print(arm,row['status'],flush=True)
    validate(plan,path,live);report=dict(status='closed',rows=rows,external_model=live);write(output/'result.json',report);return report

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--plan',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--live',action='store_true');a=p.parse_args();r=run(json.loads(a.plan.read_text()),a.plan.resolve(),a.output.resolve(),a.live)
