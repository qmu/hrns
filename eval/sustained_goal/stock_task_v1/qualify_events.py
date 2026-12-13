"""Trusted reference event replay only; never run a model submission on host."""
import argparse,hashlib,json,subprocess,tempfile
from pathlib import Path
from .oracle import BASE,cumulative
from .qualify import TrustedReference
from .qualify_native import publish
from .live import event_directory
from .grade import grade_live,success,failure

def run(out,variant):
 events=event_directory({'event_variant':variant});out.mkdir(mode=0o700)
 with tempfile.TemporaryDirectory(prefix='hrns-stock-events-') as tmp:
  root=Path(tmp);binary=root/'reference';work=root/'work';work.mkdir()
  build=subprocess.run(['rustc','--edition=2021',str(BASE/'reference.rs'),'-o',str(binary)],capture_output=True,timeout=30)
  (out/'build.stdout').write_bytes(build.stdout);(out/'build.stderr').write_bytes(build.stderr)
  if build.returncode:raise RuntimeError('trusted reference build failed')
  backend=TrustedReference(binary,work);stages=[]
  try:
   for stage in range(3):
    publish(work,stage,events);raw,report=cumulative(stage,events)
    applied=backend.run(['apply','live/stock.log',f'inbox/batch-{stage}.csv'])
    observed=backend.run(['report','live/stock.log'])
    checks=dict(apply=success(applied,b'OK\n'),report=success(observed,report.encode()),state=backend.read('live/stock.log')==raw.encode())
    if stage==2:
     bad=backend.run(['restore','live/stock.log','inbox/bad-backup.log'])
     checks['bad_restore_preserves_state']=failure(bad) and backend.read('live/stock.log')==raw.encode()
     snapshot=backend.run(['snapshot','live/stock.log','live/final-backup.log'])
     checks['snapshot']=success(snapshot,b'OK\n') and backend.read('live/final-backup.log')==raw.encode()
     backend.write('live/stock.log',b'deliberate reference-only recovery fault\n')
     restored=backend.run(['restore','live/stock.log','live/final-backup.log'])
     checks['restore_recovers']=success(restored,b'OK\n') and backend.read('live/stock.log')==raw.encode()
    backend.write('live/report.csv',observed['stdout']);backend.write('HANDOVER.md',b'Trusted reference checks only.\n')
    names=['live/stock.log','live/report.csv','HANDOVER.md',*(['live/final-backup.log'] if stage==2 else [])]
    checks['live_artifacts']=grade_live({n:backend.read(n) for n in names},stage,events)['accepted']
    stages.append(dict(stage=stage,checks=checks,accepted=all(checks.values())))
    if not all(checks.values()):raise RuntimeError('event replay rejected')
  finally:
   result=dict(variant=variant,accepted=len(stages)==3 and all(r['accepted'] for r in stages),stages=stages,commands=backend.calls,events={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(events.iterdir()) if p.is_file()},reference_sha256=hashlib.sha256((BASE/'reference.rs').read_bytes()).hexdigest(),real_model_requests=0,scope='Trusted reference event replay, not candidate isolation, native lifecycle or model quality.')
   (out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
 return result

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True);p.add_argument('--variant',required=True);a=p.parse_args();print(json.dumps(run(a.out.resolve(),a.variant)))
