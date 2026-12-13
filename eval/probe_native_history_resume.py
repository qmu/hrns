"""Scripted Full SIGKILL/resume before synthetic generation, not paid-API retry."""
import argparse,difflib,hashlib,json,os,signal,socketserver,tempfile,threading
from pathlib import Path
from baseline_probe import capture
from probe_native_history_loop import ROOT,SEED,CONTENT,MARKER,Handler,check_controller

def run(output):
 output.mkdir(mode=0o700);(output/'driver.py').write_bytes(Path(__file__).read_bytes())
 (output/'fixture-driver.py').write_bytes((ROOT/'eval/probe_native_history_loop.py').read_bytes())
 binaries=[(ROOT/'target/debug/hrns').resolve(),(ROOT/'target/debug/hrns-control').resolve()]
 hashes={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in binaries}
 plan=dict(track='actual Full headless scripted SIGKILL/resume; synthetic only',binary_sha256=hashes,
   script=['read README.md','write README.md','read README.md','report marker'],max_generations=4,max_lifetimes=2,
   barrier='after committed write, third frame validated, before returning its synthetic generation',
   paid_api_unknown_reconciliation=False,wall_seconds_per_lifetime=60,expected_tool_sequence=[2,3],
   seed=SEED+'\n',expected=CONTENT,external_model_calls=0)
 (output/'plan.json').write_text(json.dumps(plan,indent=2)+'\n')
 cache=Path.home()/'Library/Caches/agent-worktrees/hrns';cache.mkdir(parents=True,exist_ok=True)
 report=dict(status='inconclusive',external_model_calls=0,actual_credentials_read=False,lifetimes=[]);owned=[];operator_report={}
 with tempfile.TemporaryDirectory(prefix='hrns-native-resume-',dir=cache) as work,tempfile.TemporaryDirectory(prefix='hn-res-',dir='/tmp') as private:
  root=Path(work);parent=Path(private);(root/'README.md').write_text(SEED+'\n')
  home=parent/'home';home.mkdir(mode=0o700)
  server=socketserver.UnixStreamServer(str(parent/'model.sock'),Handler)
  server.requests=[];server.controls=[];server.responses=[];server.projections=[];server.failure=None;server.failed=threading.Event()
  parked=threading.Event();release=threading.Event();operator=None;server.discarded=[]
  def barrier(body,step,projection,prefix):
   if step==2 and not parked.is_set():
    server.discarded.append(dict(request_index=len(server.requests)-1,before_generation=step,reason='explicit pre-generation interruption'))
    parked.set()
    if not release.wait(25):raise ValueError('operator barrier deadline')
    return False
   return True
  server.before_generation=barrier
  thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  config=dict(model='claude-fixture',model_options=dict(reasoning_effort='low'),broker_socket=str(parent/'model.sock'),max_requests=8,max_total_tokens=50000,context_bytes=131072,max_output_tokens=2048)
  path=parent/'config.json';path.write_text(json.dumps(config));(output/'config.json').write_text(json.dumps(config,indent=2)+'\n')
  base=[str(binaries[0]),'--root',str(root),'--preset','full','--config',str(path),'--session','native-loop','--json']
  commands=[base+['-p','Read README.md, replace its contents with NATIVE_LOOP_WRITTEN followed by a newline, read it back, then report completion.'],base+['--continue','-p']]
  (output/'invocations.json').write_text(json.dumps(commands,indent=2)+'\n')
  state=root/'.hrns/native-loop.json'
  def interrupt(process):
   owned.append(process)
   def watch():
    try:
     if not parked.wait(20):raise ValueError('checkpoint not reached')
     raw=state.read_bytes();saved=json.loads(raw)
     (output/'checkpoint-state.json').write_bytes(raw)
     (output/'checkpoint-README.txt').write_bytes((root/'README.md').read_bytes())
     operator_report.update(checkpoint_tool_sequence=saved.get('tool_sequence'),checkpoint_completed=saved.get('completed'),
       checkpoint_artifact_matches=(root/'README.md').read_text()==CONTENT,returned_generations=len(server.responses),pid=process.pid)
     if process.poll() is not None:raise ValueError('candidate exited before interruption')
     os.killpg(process.pid,signal.SIGKILL);operator_report['sigkill_sent']=True
    except Exception as error:operator_report['error_type']=type(error).__name__
    finally:release.set()
   nonlocal operator
   operator=threading.Thread(target=watch,daemon=True);operator.start()
  try:
   for index,command in enumerate(commands):
    try:
     result=capture(command,root,dict(PATH='/usr/bin:/bin',HOME=str(home),LANG='en_US.UTF-8',TERM='dumb'),60,output_limit=2*1024*1024,
       process_started=interrupt if index==0 else owned.append,cancelled=server.failed.is_set)
     (output/f'phase-{index}.stdout').write_bytes(result.stdout);(output/f'phase-{index}.stderr').write_bytes(result.stderr)
     report['lifetimes'].append(dict(exit_code=result.returncode,requests_seen=len(server.requests),generations=len(server.responses),pid=owned[-1].pid))
    except Exception as error:
     (output/f'phase-{index}.stdout').write_bytes(getattr(error,'output',None) or b'')
     (output/f'phase-{index}.stderr').write_bytes(getattr(error,'stderr',None) or b'')
     raise
    if index==0:
     if operator:operator.join(3)
     if (result.returncode!=-signal.SIGKILL or operator_report.get('checkpoint_tool_sequence')!=2
         or operator_report.get('checkpoint_completed') is not False or not operator_report.get('checkpoint_artifact_matches')
         or operator_report.get('returned_generations')!=2 or operator_report.get('error_type')):raise ValueError('interruption checkpoint not qualified')
     if not release.is_set():raise ValueError('discard not released')
    else:
     saved=json.loads(state.read_bytes());report['last_outcome']=saved.get('last_outcome');report['final_tool_sequence']=saved.get('tool_sequence')
     report['terminal_answer']=saved.get('completed') is True and saved.get('last_outcome',{}).get('status') in ['answered','completed'] and MARKER in saved.get('last_outcome',{}).get('summary','')
     report['final_marker']=MARKER.encode() in result.stdout
   report['native_controller']=check_controller(binaries[1],server.requests[-1],parent,output)
  except Exception as error:report['error_type']=type(error).__name__
  finally:
   release.set()
   if operator:operator.join(3)
   server.shutdown();server.server_close();thread.join(3)
   report.update(operator=operator_report,fixture_failure=server.failure,fixture_stopped=not thread.is_alive(),
     operator_stopped=operator is not None and not operator.is_alive(),requests=len(server.requests),generations=len(server.responses),
     discarded=server.discarded,control_requests=len(server.controls),artifact_matches=(root/'README.md').read_text()==CONTENT)
   for name,rows in [('requests',server.requests),('responses',server.responses),('controls',server.controls),('native-projections',server.projections)]:
    (output/(name+'.json')).write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n')
   if state.exists():(output/'candidate-state.json').write_bytes(state.read_bytes())
   (output/'README.final.txt').write_bytes((root/'README.md').read_bytes())
   (output/'candidate.patch').write_text(''.join(difflib.unified_diff((SEED+'\n').splitlines(True),(root/'README.md').read_text().splitlines(True),fromfile='a/README.md',tofile='b/README.md')))
   report['candidate_groups_absent']=True
   for process in owned:
    try:os.killpg(process.pid,0);report['candidate_groups_absent']=False
    except ProcessLookupError:pass
   report['binary_unchanged']=all(hashlib.sha256(Path(p).read_bytes()).hexdigest()==value for p,value in hashes.items())
 c=report.get('native_controller',{})
 if (len(report['lifetimes'])==2 and report['lifetimes'][1]['exit_code']==0 and report.get('terminal_answer') and report.get('final_marker')
     and report.get('final_tool_sequence')==3 and report['artifact_matches'] and report['generations']==4 and report['requests']==5
     and len(server.discarded)==1 and not server.failure and report['fixture_stopped'] and report['operator_stopped']
     and report['candidate_groups_absent'] and report['binary_unchanged'] and c.get('response',{}).get('error',{}).get('kind')=='auth'
     and c.get('budget_absent') and c.get('attempts_absent') and c.get('socket_removed')):report['status']='qualified'
 (output/'result.json').write_text(json.dumps(report,indent=2)+'\n');return report

if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',required=True,type=Path);args=parser.parse_args()
 result=run(args.output.resolve());print(json.dumps(result));raise SystemExit(result['status']!='qualified')
