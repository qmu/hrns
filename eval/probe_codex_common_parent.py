"""Replay retained Codex common-MCP frames through actual parent with empty auth."""
import argparse,copy,hashlib,json,os,select,signal,subprocess,tempfile
from pathlib import Path
from sustained_goal.native_upstream import NativeSocket,NativeError
ROOT=Path(__file__).resolve().parents[1]
def run(output,fixture=None,reasoning_summary=None):
 output.mkdir(mode=0o700);(output/'driver.py').write_bytes(Path(__file__).read_bytes())
 binary=ROOT/'target/debug/hrns-control';sha=hashlib.sha256(binary.read_bytes()).hexdigest()
 fixture=fixture or ROOT/'eval/evidence/codex-mcp-restricted-intervals-20261113/requests.json';frames=[r['body'] for r in json.loads(fixture.read_text())]
 (output/'plan.json').write_text(json.dumps(dict(binary_sha256=sha,fixture=str(fixture.relative_to(ROOT)),fixture_sha256=hashlib.sha256(fixture.read_bytes()).hexdigest(),external_model_requests=0,actual_credentials_read=False),indent=2)+'\n')
 rows=[]
 with tempfile.TemporaryDirectory(prefix='hn-cmp-',dir='/tmp') as temporary:
  base=Path(temporary)
  for index,profile in enumerate(['codex-native-v1','codex-common-mcp-v1']):
   private=base/str(index);private.mkdir();auth=private/'auth';auth.mkdir(mode=0o700);directory=private/'run'
   command=[str(binary),'serve','--run-dir',str(directory),'--auth-dir',str(auth),'--model','gpt-6-luna','--effort','low','--verbosity','low','--request-profile',profile,'--max-requests','8','--max-tokens','1000000','--max-output-tokens','4096','--timeout','10']
   if reasoning_summary is not None:command+=['--reasoning-summary',reasoning_summary]
   (output/f'{index}-invocation.json').write_text(json.dumps(command,indent=2)+'\n');record=dict(profile=profile,observations=[])
   with (output/f'{index}-stderr').open('wb') as err:
    process=subprocess.Popen(command,env=dict(PATH='',HOME=str(private)),stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=err,start_new_session=True)
    try:
     assert select.select([process.stdout],[],[],8)[0] and process.stdout.readline()==b'Native inference broker ready\n'
     native=NativeSocket(directory/'inference.sock',10)
     cases=[('legacy_rejects',frames[0],'policy')] if index==0 else []
     if index==1:
      bad=copy.deepcopy(frames[0]);bad['tools'].append(dict(type='function',name='exec_command',parameters={}));cases.append(('restored_native_exec',bad,'policy'))
      bad=copy.deepcopy(frames[-1]);next(i for i in bad['input'] if i.get('type')=='function_call')['name']='delete';cases.append(('foreign_history',bad,'policy'))
      cases += [(f'unchanged_frame_{i}',body,'auth') for i,body in enumerate(frames)]
     for name,body,expected in cases:
      try:response=native.complete(body);kind='unexpected_success'
      except NativeError as error:kind=error.kind
      record['observations'].append(dict(name=name,expected=expected,actual=kind,matched=kind==expected))
      if expected=='policy':assert not (directory/'budget.json').exists() and not list(auth.iterdir())
     record['matched']=all(r['matched'] for r in record['observations'])
    except Exception as error:record['error_type']=type(error).__name__
    finally:
     process.send_signal(signal.SIGTERM)
     try:process.wait(timeout=8)
     except subprocess.TimeoutExpired:os.killpg(process.pid,signal.SIGKILL);process.wait(timeout=3)
     process.stdout.close();record.update(exit_code=process.returncode,socket_removed=not (directory/'inference.sock').exists())
     record['group_absent']=False
     try:os.killpg(process.pid,0)
     except ProcessLookupError:record['group_absent']=True
     for file in directory.glob('*.json'):(output/(str(index)+'-'+file.name)).write_bytes(file.read_bytes())
     record['attempt_receipts_absent']=not list(directory.glob('request-*.json'))
     if (directory/'budget.json').exists():record['budget']=json.loads((directory/'budget.json').read_text())
     rows.append(record)
 result=dict(status='qualified' if all(r.get('matched') and r['exit_code']==0 and r['socket_removed'] and r['group_absent'] and r['attempt_receipts_absent'] for r in rows) else 'inconclusive',rows=rows,binary_unchanged=hashlib.sha256(binary.read_bytes()).hexdigest()==sha,external_model_requests=0,actual_credentials_read=False)
 if not result['binary_unchanged']:result['status']='inconclusive'
 (output/'result.json').write_text(json.dumps(result,indent=2)+'\n');return result
if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--fixture',type=Path);parser.add_argument('--reasoning-summary',choices=['auto']);args=parser.parse_args();r=run(args.output.resolve(),args.fixture.resolve() if args.fixture else None,args.reasoning_summary);print(json.dumps(r));raise SystemExit(r['status']!='qualified')
