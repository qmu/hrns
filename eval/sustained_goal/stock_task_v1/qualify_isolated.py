"""Bounded isolated stock grader qualification, no model and no host subject exec."""
import argparse,hashlib,json,os,shutil,subprocess,tempfile
from pathlib import Path
if __package__:
 from .grade import grade
 from .qualify import BASE,MUTANTS
 from .isolated import IsolatedStock,SubjectInvalid,SubjectLimit
else:
 from grade import grade
 from qualify import BASE,MUTANTS
 from isolated import IsolatedStock,SubjectInvalid,SubjectLimit
IMAGE='sha256:e42cc2d3fe239dd1e67c6a35165cb1bb77e6ba73571e0f2452221009c1d24426'

def cell(root,out,stage):
 backend=None;result=dict(accepted=False,measured=False,stage=stage)
 try:
  backend=IsolatedStock(root,out,IMAGE,'/usr/local/bin/docker')
  result.update(grade(backend,stage),measured=True)
 except SubjectInvalid as error:result.update(measured=True,accepted=False,reason=str(error))
 except Exception as error:result.update(measured=False,accepted=False,error_type=type(error).__name__)
 finally:
  if backend:
   try:backend.close()
   except SubjectInvalid as error:result.update(accepted=False,reason=str(error))
   except Exception as error:result.update(measured=False,accepted=False,cleanup_error=type(error).__name__)
  result['cleanup_confirmed']=(out/'cleanup.json').exists() and json.loads((out/'cleanup.json').read_text())['confirmed']
  (out/'grade.json').write_text(json.dumps(result,indent=2)+'\n')
 return result

def run(out,profile):
 out.mkdir(mode=0o700);source=(BASE/'reference.rs').read_text();rows=[]
 subjects=[('reference',source,[0,1,2])]
 if profile=='full':
  subjects += [(name,source.replace(old,new),[2]) for name,(old,new) in MUTANTS.items()]
  subjects += [('timeout','fn main(){loop {std::thread::sleep(std::time::Duration::from_secs(1));}}',[0]),('output-flood','fn main(){for _ in 0..10000 {println!("{}", "X".repeat(128));}}',[0])]
 with tempfile.TemporaryDirectory(prefix='hrns-stock-isolated-',dir='/tmp') as tmp:
  base=Path(tmp)
  for name,text,stages in subjects:
   root=base/name;shutil.copytree(BASE/'seed',root);(root/'src/main.rs').write_text(text)
   for stage in stages:
    directory=out/f'{name}-{stage}';result=cell(root,directory,stage);rows.append(dict(name=name,**result))
    (out/'result.json').write_text(json.dumps(dict(status='running',rows=rows,model_requests=0),indent=2)+'\n')
    print(name,stage,result['measured'],result['accepted'],result['cleanup_confirmed'],flush=True)
    assert result['cleanup_confirmed'] and result['measured']
    assert result['accepted']==(name=='reference')
 (out/'result.json').write_text(json.dumps(dict(status='closed',rows=rows,model_requests=0,image=IMAGE,scope='Isolated grader contracts; no native goal/wire/live-model qualification or ranking.'),indent=2)+'\n')
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True);p.add_argument('--profile',choices=['reference','full'],default='full');a=p.parse_args();run(a.out.resolve(),a.profile)
