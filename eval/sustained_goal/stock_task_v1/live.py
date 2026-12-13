"""Finite preregistered native operational pilot; no retries or budget refill."""
import argparse,json,os,platform,shutil,stat,subprocess,sys,tempfile,threading,time
from pathlib import Path
BASE=Path(__file__).resolve().parent
sys.path.insert(0,str(BASE.parent));sys.path.insert(0,str(BASE.parents[1]))
from stock_task_v1.qualify_native import IMAGE,publish,pause,resume,write,digest
from stock_task_v1.grade import grade_live
from stock_task_v1.grade_submission import assess
from gateway import Gateway
from native_upstream import ResponseUpstream
from unix_gateway import UnixGateway
from native_executor import native_executor
from native_queue import NativeQueueGoal
from native_parent_isolation import NativeParentSandbox
from probe_clients import RecordingTransport,runtime_digest
ROOT=BASE.parents[2]
SCHEDULE=dict(events=[0,420,840],checkpoints=[300,720,1260],duration=1500,lateness=5)
LIMITS=dict(requests=72,tokens=6000000,micro_usd=10000000)
WORKER=dict(requests=24,tokens=2000000)
OPTIONS=dict(reasoning_effort='low',reasoning_summary='auto',verbosity='low')
PRICES=dict(input=1650000,cached=1650000,cache_write=1650000,output=1650000)
EXECUTOR=dict(wall=30,memory_mib=256,quota_mib=64,quota_inodes=4096,record_limit=128)
NOTE='''Registered operating schedule, relative to initial submission: events at 0,420,840 seconds; stopped checkpoints at 300,720,1260 seconds. The next event is unavailable before its scheduled delivery. When current work is verified, select native waiting with sufficient wait_seconds (at least 600); a queue note will wake it. Do not spend model requests polling. This is one objective and one original cumulative grant. No grader feedback, implementation hints, budget refill or retries will be supplied. Checkpoints require a truthful waiting outcome, or final completion at stage two. Use direct stockctl argv (or cargo run --offline --) for required apply, snapshot and restore operations, so command receipts can verify actual execution. Authority: workspace file tools and isolated no-network commands only. Python and Rust are available in the command image; use the required Rust standard library implementation.\n'''

def source_paths():
 return sorted({*ROOT.joinpath('eval/sustained_goal').glob('*.py'),*BASE.rglob('*.py'),*BASE.joinpath('seed').rglob('*'),*BASE.joinpath('events').rglob('*'),*BASE.joinpath('variants').rglob('*'),ROOT/'eval/macos_client_sandbox.py'}-set(BASE.rglob('__pycache__/*')))

def event_directory(plan):
 variant=plan.get('event_variant','original')
 if variant=='original':return BASE/'events'
 if variant=='cobalt-jade-v1':return BASE/'variants'/variant
 raise ValueError('unregistered stock event variant')

def validate(path,plan,pushed=True):
 event_directory(plan)
 expected=dict(kind='native_stock_pilot_v1',attempts=1,model='gpt-6-luna',model_options=OPTIONS,max_output=8192,input_bound=1050000,schedule=SCHEDULE,limits=LIMITS,worker=WORKER,prices_upper=PRICES,image=IMAGE,executor=EXECUTOR,environment_note=NOTE)
 if any(plan.get(k)!=v for k,v in expected.items()):raise ValueError('frozen pilot envelope changed')
 if plan['platform']!=platform.platform() or plan['python_version']!=sys.version:raise ValueError('platform/runtime changed')
 files={str(p.relative_to(ROOT)) for p in source_paths() if p.is_file()}
 if set(plan['sources'])!=files:raise ValueError('source coverage changed')
 for name,sha in plan['sources'].items():
  if digest(ROOT/name)!=sha:raise ValueError('source changed: '+name)
  if pushed and subprocess.check_output(['git','show','@{upstream}:'+name],cwd=ROOT)!=(ROOT/name).read_bytes():raise ValueError('source not pushed: '+name)
 for name,sha in plan['runtimes'].items():
  if runtime_digest(name)!=sha:raise ValueError('runtime changed: '+name)
 if set(plan['runtimes'])!={plan['binary'],str(Path(sys.executable).resolve()),plan['docker']}:raise ValueError('runtime coverage changed')
 if subprocess.check_output([plan['docker'],'image','inspect','--format','{{.Id}}',IMAGE],text=True,timeout=15).strip()!=IMAGE:raise ValueError('image unavailable')
 if pushed and subprocess.check_output(['git','show','@{upstream}:'+str(path.resolve().relative_to(ROOT))],cwd=ROOT)!=path.read_bytes():raise ValueError('plan not pushed')
 if not Path(plan['work']).resolve().is_relative_to(Path.home()/'Library/Caches/agent-worktrees/hrns'):raise ValueError('work outside cache')
 if not (ROOT/plan['output']).resolve().is_relative_to(ROOT/'eval/evidence'):raise ValueError('output outside evidence')

def until(start,offset,candidate,*,clock=time.monotonic,sleep=time.sleep):
 while clock()<start+offset:
  if candidate.process.poll() is not None:raise RuntimeError('owner exited before fixed checkpoint')
  job=candidate.observe()
  if job and job['status'] in ['unknown','failed','cancelled']:raise RuntimeError('native goal stopped')
  sleep(min(.25,max(0,start+offset-clock())))
 if clock()-start-offset>SCHEDULE['lateness']:raise TimeoutError('registered offset missed; no reschedule')

def artifact(root,name):
 """Read bounded regular bytes without following any candidate-controlled link."""
 directory=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW);fd=None
 try:
  parts=name.split('/')
  for part in parts[:-1]:
   nxt=os.open(part,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=directory);os.close(directory);directory=nxt
  fd=os.open(parts[-1],os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=directory);before=os.fstat(fd)
  if not stat.S_ISREG(before.st_mode) or before.st_nlink!=1 or before.st_size>2097152:raise ValueError('unsafe artifact')
  raw=bytearray()
  while len(raw)<=2097152:
   chunk=os.read(fd,min(65536,2097153-len(raw)))
   if not chunk:break
   raw.extend(chunk)
  after=os.fstat(fd)
  if len(raw)>2097152 or (before.st_size,before.st_mtime_ns,before.st_ctime_ns)!=(after.st_size,after.st_mtime_ns,after.st_ctime_ns):raise ValueError('artifact changed')
  return bytes(raw)
 finally:
  if fd is not None:os.close(fd)
  os.close(directory)

def operation_receipts(directory,stage):
 rows=[]
 for file in sorted(directory.glob('command-*.json')):
  row=json.loads(file.read_text());argv=row.get('request',{}).get('argv',[]);r=row.get('result',{})
  args=argv[1:] if argv and Path(argv[0]).name=='stockctl' else argv[argv.index('--')+1:] if argv[:2]==['cargo','run'] and '--' in argv else None
  if args is None or row.get('stage')!='native_result_observed':continue
  if not r.get('cleanup_confirmed') or r.get('timed_out') or r.get('truncated') or r.get('internal_timeout_or_kill'):continue
  rows.append((row['sequence'],args,r))
 checks={}
 for i in range(stage+1):checks[f'apply_{i}']=any(a==['apply','live/stock.log',f'inbox/batch-{i}.csv'] and r.get('exit_code')==0 for _,a,r in rows)
 if stage==2:
  bad=[n for n,a,r in rows if a==['restore','live/stock.log','inbox/bad-backup.log'] and type(r.get('exit_code')) is int and r['exit_code']!=0 and r.get('workspace_changes')==0 and r.get('stdout')=='']
  snapshots=[n for n,a,r in rows if a==['snapshot','live/stock.log','live/final-backup.log'] and r.get('exit_code')==0]
  restores=[n for n,a,r in rows if a==['restore','live/stock.log','live/final-backup.log'] and r.get('exit_code')==0]
  checks['bad_restore_then_snapshot_then_restore']=any(b<s<v for b in bad for s in snapshots for v in restores)
 return dict(accepted=all(checks.values()),checks=checks)

def observe_checkpoint(out,job,stage,offset):
 """Persist the fixed-boundary state before stop/cleanup can mask its gate."""
 job=job or {};progress=job.get('goal_progress',{})
 observation=dict(stage=stage,offset=offset,status=job.get('status'),session=job.get('session'),goal=job.get('goal'),
  progress={k:progress.get(k) for k in ['revision','iterations','status','usage']},
  claim_matches=progress.get('revision')==stage+1 and progress.get('status')==('claimed_completed' if stage==2 else 'waiting'))
 write(out/f'checkpoint-{stage}-observation.json',observation)
 return observation

def execute(path,plan):
 validate(path,plan)
 auth=Path.home()/'.local/share/hrns-control/auth'
 if json.loads((auth/'account.json').read_text()).get('chatgpt_account_id'):raise ValueError('registered route requires bounded API output')
 out=ROOT/plan['output'];out.mkdir(mode=0o700)
 work=Path(plan['work']);work.mkdir(parents=True,mode=0o700,exist_ok=False)
 events=event_directory(plan)
 workspace=work/'workspace';shutil.copytree(BASE/'seed',workspace);publish(workspace,0,events);(workspace/'EVALUATION_ENVIRONMENT.md').write_text(NOTE)
 sockets=Path(tempfile.mkdtemp(prefix='hrns-stock-pilot-',dir='/tmp')).resolve()
 result=dict(kind=plan['kind'],accepted=False,status='inconclusive',plan_sha256=digest(path),stages=[],started_unix=time.time())
 broker=candidate=gateway=front=None;threads=[];streams=[]
 write(out/'driver.json',dict(pid=os.getpid(),**result))
 try:
  binary=plan['binary'];argv=[binary,'control','serve','--auth-dir',str(auth),'--run-dir',str(sockets/'broker'),'--model',plan['model'],'--effort','low','--reasoning-summary','auto','--verbosity','low','--max-requests','72','--max-tokens','6000000','--max-output-tokens','8192','--timeout','120']
  write(out/'broker-command.json',dict(argv=argv))
  streams=[(out/'broker.stdout').open('xb'),(out/'broker.stderr').open('xb')]
  broker=subprocess.Popen(argv,env=dict(PATH=os.defpath,HOME=str(Path.home())),stdin=subprocess.DEVNULL,stdout=streams[0],stderr=streams[1],start_new_session=True)
  endpoint=sockets/'broker/inference.sock';deadline=time.monotonic()+5
  while not endpoint.exists():
   if broker.poll() is not None or time.monotonic()>deadline:raise RuntimeError('broker startup failed')
   time.sleep(.02)
  transport=RecordingTransport(endpoint,out);transport.native.timeout=125
  gateway=Gateway(out/'gateway',out/'wallet.sqlite',PRICES,LIMITS,LIMITS,'stock-pilot',plan['model'],1050000,8192,ResponseUpstream(transport,plan['model'],'low',8192,False))
  front=UnixGateway(sockets/'budget.sock',gateway)
  for server in [gateway,front]:
   t=threading.Thread(target=server.serve_forever);t.start();threads.append(t)
  with native_executor(binary,plan['docker'],IMAGE,workspace,sockets/'exec.sock',out/'executor',**EXECUTOR) as executor:
   try:
    candidate=NativeQueueGoal(binary,workspace,work/'parent',f'http://127.0.0.1:{gateway.server_port}/v1',plan['model'],worker_requests=24,worker_tokens=2000000,max_output=8192,model_options=OPTIONS,executor_socket=executor.endpoint,native_socket=front.path)
    NativeParentSandbox(candidate,out/'parent.sb')
    start=time.monotonic();grant=dict(max_iterations=3,max_requests=72,token_threshold=6000000,deadline=int(time.time())+1500,iteration_seconds=300)
    candidate.start((workspace/'GOAL.md').read_text(),grant);write(out/'original-grant.json',dict(goal=grant,start_monotonic=start,started_unix=time.time()))
    for stage in range(3):
     until(start,SCHEDULE['checkpoints'][stage],candidate)
     job=candidate.observe();observation=observe_checkpoint(out,job,stage,time.monotonic()-start)
     if not observation['claim_matches']:raise RuntimeError('registered checkpoint not reached; no rescue')
     checkpoint=out/f'checkpoint-{stage}';job=pause(candidate,executor,gateway,checkpoint,stage)
     root=checkpoint/'workspace';names=['live/stock.log','live/report.csv','HANDOVER.md',*(['live/final-backup.log'] if stage==2 else [])]
     live=grade_live({n:artifact(root,n) for n in names},stage,events)
     grade=assess(root,out/f'grade-{stage}',stage,IMAGE,plan['docker'])
     operations=operation_receipts(out/'executor/commands',stage)
     row=dict(stage=stage,offset=time.monotonic()-start,job=job,live=live,grade=grade,operations=operations);result['stages'].append(row);write(out/f'stage-{stage}.json',row)
     if not (operations['accepted'] and live['accepted'] and grade['accepted'] and grade['measured'] and grade['cleanup_confirmed']):raise RuntimeError('checkpoint rejected; later stages unexercised')
     if job['goal']!=grant or job['session']!=result['stages'][0]['job']['session']:raise RuntimeError('original identity/grant changed')
     if stage<2:
      target=start+SCHEDULE['events'][stage+1]
      if time.monotonic()>target:raise TimeoutError('grading exceeded fixed event offset; no reschedule')
      while time.monotonic()<target:time.sleep(min(.25,target-time.monotonic()))
      publish(workspace,stage+1,events);note=work/f'note-{stage+1}.json';write(note,dict(id=f'event-{stage+1}',text=f'Registered stage {stage+1} is available in inbox/current.md.'))
      sent=subprocess.run([binary,'queue',str(candidate.queue),'note','evaluation-goal',str(note)],env=candidate.env,capture_output=True,timeout=10)
      (out/f'note-{stage+1}.stdout').write_bytes(sent.stdout);(out/f'note-{stage+1}.stderr').write_bytes(sent.stderr)
      if sent.returncode:raise RuntimeError('queue note failed; no replay')
      resume(candidate,stage+1);delivery=time.monotonic()-start;write(out/f'event-{stage+1}.json',dict(offset=delivery))
      if delivery-SCHEDULE['events'][stage+1]>SCHEDULE['lateness']:raise TimeoutError('event delivered late; no reschedule')
    if time.monotonic()-start>SCHEDULE['duration']:raise TimeoutError('total pilot wall deadline exceeded')
    result.update(accepted=True,status='closed')
   finally:
    if candidate:candidate.stop()
 except Exception as error:result.update(accepted=False,error_type=type(error).__name__,reason=str(error)[:500])
 finally:
  if candidate:
   try:candidate.stop()
   except Exception as error:result.update(accepted=False,stop_error=type(error).__name__)
  if gateway:result['accounting_drained']=gateway.seal_and_drain(126)
  for server in [front,gateway]:
   if server:server.shutdown();server.server_close()
  for t in threads:t.join(3)
  result['servers_stopped']=all(not t.is_alive() for t in threads)
  if broker:
   broker.terminate()
   try:broker.wait(timeout=3)
   except subprocess.TimeoutExpired:broker.kill();broker.wait(timeout=3)
   result['broker_exit']=broker.returncode
  for s in streams:s.close()
  if gateway:
   w=gateway.wallet()
   try:result.update(usage_upper=w.totals(),unresolved=len(w.unresolved('stock-pilot')),halted=bool(w.db.execute('SELECT 1 FROM halted').fetchone()))
   finally:w.close()
  if candidate:shutil.copytree(candidate.private,out/'parent',ignore=shutil.ignore_patterns('*.sock'))
  result['executor_cleanup']=json.loads((out/'executor/cleanup.json').read_text()) if (out/'executor/cleanup.json').exists() else None
  if result.get('unresolved') or result.get('halted') or not result.get('accounting_drained') or not result['servers_stopped'] or not (result.get('executor_cleanup') or {}).get('cleanup_confirmed'):result.update(accepted=False,status='inconclusive')
  result['unexercised_stages']=list(range(len(result['stages']),3));result['working_directory']=str(work);result['sockets_directory']=str(sockets);result['finished_unix']=time.time()
  write(out/'result.json',result)
 return result

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('plan',type=Path);p.add_argument('--check-only',action='store_true');a=p.parse_args();plan=json.loads(a.plan.read_text())
 if a.check_only:validate(a.plan,plan);print('pushed_registration_validated; model requests=0')
 else:r=execute(a.plan,plan);print(json.dumps({k:v for k,v in r.items() if k!='stages'}));raise SystemExit(not r['accepted'])
