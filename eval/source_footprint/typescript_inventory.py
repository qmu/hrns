"""Count verified Git-archive text only; no build, imports or candidate execution."""
import argparse,hashlib,json,os,selectors,shutil,subprocess,tarfile
from pathlib import Path
P=Path(__file__).parent
EXTENSIONS={'.ts','.tsx','.js','.jsx','.mjs','.cjs'}
def measure(repo,inventory,parser):
 records=[];wanted={r['path']:r for r in inventory['files'] if r['category']!='special_entry_not_followed'}
 prefixes=sorted({str(Path(r['path']).parent) for r in inventory['packages'].values()})
 node=str(Path(shutil.which('node')).resolve());env=dict(PATH=os.defpath,HRNS_TS_PARSER=str(parser.resolve()))
 worker=subprocess.Popen([node,'--max-old-space-size=384',str(P/'typescript.cjs')],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,env=env)
 archive=subprocess.Popen(['git','-C',str(repo),'archive',inventory['commit'],*prefixes],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
 poll=selectors.DefaultSelector();poll.register(worker.stdout,selectors.EVENT_READ);total=0
 try:
  with tarfile.open(fileobj=archive.stdout,mode='r|') as tar:
   for entry in tar:
    if entry.name not in wanted:continue
    old=wanted[entry.name];row={k:old[k] for k in ['path','category','sha256','physical_lines']}
    if not entry.isfile():raise ValueError('source entry type changed')
    if entry.size>16*1024*1024:raise ValueError('source allocation exceeded')
    raw=tar.extractfile(entry).read();total+=len(raw)
    if total>64*1024*1024:raise ValueError('campaign source allocation exceeded')
    if hashlib.sha256(raw).hexdigest()!=old['sha256']:raise ValueError('source differs from frozen inventory')
    if Path(entry.name).suffix not in EXTENSIONS:row.update(status='unsupported_language',all_token_lines=None)
    else:
     worker.stdin.write(json.dumps(dict(path=entry.name,source=raw.decode()))+'\n');worker.stdin.flush()
     if not poll.select(15):raise TimeoutError('parser did not return within file deadline')
     result=json.loads(worker.stdout.readline());result.pop('lines',None);row.update(result)
    records.append(row)
  if archive.wait(timeout=15)!=0:raise RuntimeError('source archive failed')
  if len(records)!=len(wanted):raise ValueError('source coverage incomplete')
  worker.stdin.close()
  if worker.wait(timeout=10)!=0:raise RuntimeError('parser exited unsuccessfully')
 finally:
  poll.close()
  for process in [worker,archive]:
   if process.poll() is None:process.kill();process.wait(timeout=5)
   for stream in [process.stdin,process.stdout,process.stderr]:
    if stream and not stream.closed:stream.close()
 totals={}
 for category in sorted({r['category'] for r in records}):
  rows=[r for r in records if r['category']==category];complete=all(r['status']=='parsed' for r in rows)
  totals[category]=dict(files=len(rows),parsed=sum(r['status']=='parsed' for r in rows),complete=complete,all_token_lines=sum(r['all_token_lines'] for r in rows) if complete else None,parsed_subset_token_lines=sum(r.get('all_token_lines',0) or 0 for r in rows))
 return dict(commit=inventory['commit'],parser_sha256=hashlib.sha256(parser.read_bytes()).hexdigest(),counter_sha256=hashlib.sha256((P/'typescript.cjs').read_bytes()).hexdigest(),node=node,node_sha256=hashlib.sha256(Path(node).read_bytes()).hexdigest(),input_bytes=total,totals=totals,files=records,scope='Token-bearing nonblank physical lines, comments/JSDoc excluded; string/data interiors retained. Inline tests retained. No normalized production SLOC, reachability, dependency closure or rank.')
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--repo',type=Path,required=True);p.add_argument('--inventory',type=Path,required=True);p.add_argument('--parser',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
 if a.output.exists():raise ValueError('output already exists')
 result=measure(a.repo,json.loads(a.inventory.read_text()),a.parser)
 with a.output.open('x') as out:out.write(json.dumps(result,indent=2)+'\n')
 print(json.dumps(result['totals']))
