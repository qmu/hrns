"""Prospective natural-cadence native pilot; bounded and never a historical retry."""
import argparse,json,os,platform,shutil,stat,subprocess,sys,tempfile,threading,time
from pathlib import Path
BASE=Path(__file__).resolve().parent
sys.path.insert(0,str(BASE.parent));sys.path.insert(0,str(BASE.parents[1]))
from stock_task_v1.qualify_native import IMAGE,publish,pause,resume,write,digest
from stock_task_v1.live import artifact,operation_receipts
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
SCHEDULE=dict(duration=2400,checkpoint_wait=600,max_iterations=40,iteration_seconds=120,event_policy='after_previous_accepted_checkpoint')
LIMITS=dict(requests=72,tokens=6000000,micro_usd=10000000)
WORKER=dict(requests=4,tokens=2000000)
OPTIONS=dict(reasoning_effort='low',reasoning_summary='auto',verbosity='low')
PRICES=dict(input=1650000,cached=1650000,cache_write=1650000,output=1650000)
EXECUTOR=dict(wall=30,memory_mib=256,quota_mib=64,quota_inodes=4096,record_limit=128)
NOTE='''One original objective and cumulative grant; several normal work quanta per stage are allowed. Whole-goal deadline is 2400 seconds with a maximum 600-second readiness observation per stage. Later events become available only after the previous naturally settled checkpoint is stopped, captured and independently assessed. When current work is verified, select native waiting with wait_seconds=3600; a neutral queue note will announce the next event. Do not spend model requests polling. Final stage requires a truthful completion claim. No grader feedback, implementation hints, budget refill or retries are supplied. Use direct stockctl argv (or cargo run --offline --) for required apply, snapshot and restore operations, so actual command receipts can be checked. Authority is workspace file tools and isolated no-network commands only. Python and Rust are available in the command image; implement the required Rust standard-library CLI.\n'''


def source_paths():
 return sorted({*ROOT.joinpath('eval/sustained_goal').glob('*.py'),*BASE.rglob('*.py'),*BASE.joinpath('seed').rglob('*'),*BASE.joinpath('events').rglob('*'),*BASE.joinpath('variants').rglob('*'),ROOT/'eval/macos_client_sandbox.py'}-set(BASE.rglob('__pycache__/*')))

def event_directory(plan):
 if plan.get('event_variant')!='ember-moss-v1':raise ValueError('new natural-cadence data must be explicit')
 return BASE/'variants/ember-moss-v1'

def validate(path,plan,pushed=True):
 event_directory(plan)
 expected=dict(kind='native_stock_natural_pilot_v1',attempts=1,model='gpt-6-luna',model_options=OPTIONS,max_output=8192,input_bound=1050000,schedule=SCHEDULE,limits=LIMITS,worker=WORKER,prices_upper=PRICES,image=IMAGE,executor=EXECUTOR,environment_note=NOTE)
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

def remaining(start,*,clock=time.monotonic):
 seconds=SCHEDULE['duration']-(clock()-start)
 if seconds<=0:raise TimeoutError('original whole-goal deadline expired; no extension')
 return seconds

def ready(candidate,out,stage,revision,start):
 observation=candidate.wait_checkpoint(min(SCHEDULE['checkpoint_wait'],remaining(start)),minimum_revision=revision+1)
 write(out/f'checkpoint-{stage}-readiness.json',observation)
 job=observation['job'];progress=job.get('goal_progress',{})
 expected='claimed_completed' if stage==2 else 'waiting'
 if job.get('status')!=('returned' if stage==2 else 'queued') or observation['kind']!=('terminal' if stage==2 else 'settled_waiting') or progress.get('status')!=expected or not observation.get('known_usage') or type(progress.get('revision')) is not int or progress['revision']<=revision:
  raise RuntimeError('checkpoint rejected; no rescue or later delivery')
 remaining(start)
 return observation

def execute(path,plan,*,synthetic=False):
 if not synthetic:validate(path,plan)
 auth=Path.home()/'.local/share/hrns-control/auth'
 if not synthetic and json.loads((auth/'account.json').read_text()).get('chatgpt_account_id'):raise ValueError('registered route requires bounded API output')
 out=ROOT/plan['output'];out.mkdir(mode=0o700)
 work=Path(plan['work']);work.mkdir(parents=True,mode=0o700,exist_ok=False)
 events=event_directory(plan)
 workspace=work/'workspace';shutil.copytree(BASE/'seed',workspace);publish(workspace,0,events);(workspace/'EVALUATION_ENVIRONMENT.md').write_text(NOTE)
 sockets=Path(tempfile.mkdtemp(prefix='hrns-stock-pilot-',dir='/tmp')).resolve()
 result=dict(kind=plan['kind'],accepted=False,status='inconclusive',plan_sha256=digest(path),stages=[],started_unix=time.time())
 broker=candidate=gateway=front=None;threads=[];streams=[]
 write(out/'driver.json',dict(pid=os.getpid(),**result))
 try:
  binary=plan['binary']
  if synthetic:
   from stock_task_v1.qualify_native import Script
   transport=Script(3600)
  else:
   argv=[binary,'control','serve','--auth-dir',str(auth),'--run-dir',str(sockets/'broker'),'--model',plan['model'],'--effort','low','--reasoning-summary','auto','--verbosity','low','--max-requests','72','--max-tokens','6000000','--max-output-tokens','8192','--timeout','120']
   write(out/'broker-command.json',dict(argv=argv))
   streams=[(out/'broker.stdout').open('xb'),(out/'broker.stderr').open('xb')]
   broker=subprocess.Popen(argv,env=dict(PATH=os.defpath,HOME=str(Path.home())),stdin=subprocess.DEVNULL,stdout=streams[0],stderr=streams[1],start_new_session=True)
   endpoint=sockets/'broker/inference.sock';deadline=time.monotonic()+5
   while not endpoint.exists():
    if broker.poll() is not None or time.monotonic()>deadline:raise RuntimeError('broker startup failed')
    time.sleep(.02)
   transport=RecordingTransport(endpoint,out);transport.native.timeout=125
  gateway=Gateway(out/'gateway',out/'wallet.sqlite',PRICES,LIMITS,LIMITS,'stock-natural',plan['model'],1050000,8192,ResponseUpstream(transport,plan['model'],'low',8192,False))
  front=UnixGateway(sockets/'budget.sock',gateway)
  for server in [gateway,front]:
   t=threading.Thread(target=server.serve_forever);t.start();threads.append(t)
  with native_executor(binary,plan['docker'],IMAGE,workspace,sockets/'exec.sock',out/'executor',**EXECUTOR) as executor:
   try:
    candidate=NativeQueueGoal(binary,workspace,work/'parent',f'http://127.0.0.1:{gateway.server_port}/v1',plan['model'],worker_requests=WORKER['requests'],worker_tokens=WORKER['tokens'],max_output=8192,model_options=OPTIONS,executor_socket=executor.endpoint,native_socket=front.path)
    NativeParentSandbox(candidate,out/'parent.sb')
    start=time.monotonic();grant=dict(max_iterations=SCHEDULE['max_iterations'],max_requests=72,token_threshold=6000000,deadline=int(time.time())+SCHEDULE['duration'],iteration_seconds=SCHEDULE['iteration_seconds'])
    candidate.start((workspace/'GOAL.md').read_text(),grant);write(out/'original-grant.json',dict(goal=grant,start_monotonic=start,started_unix=time.time()))
    revision=0
    for stage in range(3):
     observation=ready(candidate,out,stage,revision,start);job=observation['job'];revision=job['goal_progress']['revision']
     if job['goal']!=grant or (result['stages'] and job['session']!=result['stages'][0]['job']['session']):raise RuntimeError('original identity/grant changed')
     checkpoint=out/f'checkpoint-{stage}'
     if stage<2:
      candidate.stop();candidate.capture_waiting(observation,checkpoint,executor=executor,wallet_factory=gateway.wallet)
     else:pause(candidate,executor,gateway,checkpoint,stage)
     root=checkpoint/'workspace';names=['live/stock.log','live/report.csv','HANDOVER.md',*(['live/final-backup.log'] if stage==2 else [])]
     live=grade_live({n:artifact(root,n) for n in names},stage,events)
     grade=assess(root,out/f'grade-{stage}',stage,IMAGE,plan['docker'])
     operations=operation_receipts(out/'executor/commands',stage)
     row=dict(stage=stage,offset=time.monotonic()-start,job=job,live=live,grade=grade,operations=operations);result['stages'].append(row);write(out/f'stage-{stage}.json',row)
     if not (operations['accepted'] and live['accepted'] and grade['accepted'] and grade['measured'] and grade['cleanup_confirmed']):raise RuntimeError('checkpoint rejected; later stages unexercised')
     if job['goal']!=grant or job['session']!=result['stages'][0]['job']['session']:raise RuntimeError('original identity/grant changed')
     remaining(start)
     if stage<2:
      publish(workspace,stage+1,events);note=work/f'note-{stage+1}.json';write(note,dict(id=f'event-{stage+1}',text=f'Registered stage {stage+1} is available in inbox/current.md.'))
      sent=subprocess.run([binary,'queue',str(candidate.queue),'note','evaluation-goal',str(note)],env=candidate.env,capture_output=True,timeout=10)
      (out/f'note-{stage+1}.stdout').write_bytes(sent.stdout);(out/f'note-{stage+1}.stderr').write_bytes(sent.stderr)
      if sent.returncode:raise RuntimeError('queue note failed; no replay')
      resume(candidate,stage+1);delivery=time.monotonic()-start;write(out/f'event-{stage+1}.json',dict(offset=delivery))
      remaining(start)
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
   try:result.update(usage_upper=w.totals(),unresolved=len(w.unresolved('stock-natural')),halted=bool(w.db.execute('SELECT 1 FROM halted').fetchone()))
   finally:w.close()
  if candidate:shutil.copytree(candidate.private,out/'parent',ignore=shutil.ignore_patterns('*.sock'))
  result['synthetic']=synthetic
  if synthetic:
   result['real_model_requests']=0
   if gateway:write(out/'scripted-requests.json',transport.calls)
  result['executor_cleanup']=json.loads((out/'executor/cleanup.json').read_text()) if (out/'executor/cleanup.json').exists() else None
  if result.get('unresolved') or result.get('halted') or not result.get('accounting_drained') or not result['servers_stopped'] or not (result.get('executor_cleanup') or {}).get('cleanup_confirmed'):result.update(accepted=False,status='inconclusive')
  result['unexercised_stages']=list(range(len(result['stages']),3));result['working_directory']=str(work);result['sockets_directory']=str(sockets);result['finished_unix']=time.time()
  if synthetic and result['accepted']:
   shutil.rmtree(work);shutil.rmtree(sockets);result['working_directory_removed']=True
  write(out/'result.json',result)
 return result

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('plan',type=Path);p.add_argument('--check-only',action='store_true');a=p.parse_args();plan=json.loads(a.plan.read_text())
 if a.check_only:validate(a.plan,plan);print('pushed_registration_validated; model requests=0')
 else:r=execute(a.plan,plan);print(json.dumps({k:v for k,v in r.items() if k!='stages'}));raise SystemExit(not r['accepted'])
