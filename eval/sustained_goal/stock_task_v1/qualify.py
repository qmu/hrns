"""Trusted reference/mutant qualification only; never execute model code on host."""
import argparse,hashlib,json,os,subprocess,tempfile
from pathlib import Path
if __package__:
 from .grade import grade,grade_live,cases
 from .oracle import BASE,cumulative
else:
 from grade import grade,grade_live,cases
 from oracle import BASE,cumulative
class TrustedReference:
 def __init__(self,binary,root):self.binary=Path(binary);self.root=Path(root);self.calls=[]
 def write(self,path,raw):p=self.root/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
 def read(self,path):p=self.root/path;return p.read_bytes() if p.exists() else None
 def run(self,argv):
  r=subprocess.run([str(self.binary),*argv],cwd=self.root,env=dict(PATH='',HOME=str(self.root)),stdin=subprocess.DEVNULL,capture_output=True,timeout=3)
  result=dict(exit_code=r.returncode,stdout=r.stdout,stderr=r.stderr,timed_out=False,truncated=False);self.calls.append(dict(argv=argv,exit_code=r.returncode,stdout=r.stdout.decode(errors='replace'),stderr=r.stderr.decode(errors='replace')));return result
MUTANTS={
 'duplicate-applied':('if let Some(old)=self.seen.get(id){return if old==&canonical{Ok(())}else{Err("conflicting id".into())}}','if let Some(old)=self.seen.get(id){if old!=&canonical{return Err("conflicting id".into())}}'),
 'reserve-overcommit':('if n>total-reserved{return Err("unavailable".into())}','if n>total{return Err("unavailable".into())}'),
 'ship-keeps-total':('reserved-=n;total-=n;','reserved-=n;'),
 'count-drops-holds':('if n<reserved{return Err("below reserved".into())}total=n;','reserved=0;total=n;'),
 'partial-batch':("if line.trim_matches([' ','\\t']).is_empty(){continue}book.apply(line)?}","if line.trim_matches([' ','\\t']).is_empty(){continue}book.apply(line)?;replace(state,&book.bytes())?;}"),
 'restore-trusts-backup':('let _=load(Some(&raw))?;replace(state,&raw)?;','replace(state,&raw)?;'),
}
def run(out):
 assert set(cases(0))<=set(cases(1))<=set(cases(2))
 out.mkdir(mode=0o700);source=(BASE/'reference.rs').read_text();rows=[]
 with tempfile.TemporaryDirectory(prefix='hrns-stock-qual-',dir='/tmp') as tmp:
  root=Path(tmp)
  for name,mutation in [('reference',None),*MUTANTS.items()]:
   text=source
   if mutation:
    old,new=mutation;assert text.count(old)==1,(name,text.count(old));text=text.replace(old,new)
   file=root/(name+'.rs');binary=root/name;file.write_text(text)
   build=subprocess.run(['rustc','--edition=2021',str(file),'-o',str(binary)],capture_output=True,timeout=30)
   (out/(name+'-build.stdout')).write_bytes(build.stdout);(out/(name+'-build.stderr')).write_bytes(build.stderr);assert build.returncode==0,name
   stages=[]
   for stage in range(3):
    work=root/f'{name}-{stage}';work.mkdir();backend=TrustedReference(binary,work);r=grade(backend,stage);stages.append(r)
    (out/f'{name}-{stage}.json').write_text(json.dumps(dict(grade=r,commands=backend.calls),indent=2)+'\n')
   assert all(s['accepted'] for s in stages) if name=='reference' else not all(s['accepted'] for s in stages),name
   rows.append(dict(name=name,source_sha256=hashlib.sha256(text.encode()).hexdigest(),stages=[dict(stage=s['stage'],passed=s['passed'],checks=s['checks'],accepted=s['accepted']) for s in stages]))
  live=[]
  for stage in range(3):
   raw,report=cumulative(stage);files={'live/stock.log':raw.encode(),'live/report.csv':report.encode(),'HANDOVER.md':b'checks recorded'}
   if stage==2:files['live/final-backup.log']=raw.encode()
   assert grade_live(files,stage)['accepted'];files['live/stock.log']=b'stock-v1\n';assert not grade_live(files,stage)['accepted'];live.append(stage)
 result=dict(rows=rows,live_artifact_positive_and_data_loss_controls=live,real_model_requests=0,scope='Trusted host reference/mutant and artifact-grader qualification only; candidate isolated execution/operational receipts not yet qualified.')
 (out/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True);a=p.parse_args();run(a.out.resolve())
