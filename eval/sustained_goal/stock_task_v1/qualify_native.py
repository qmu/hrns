"""One synthetic native stock goal: Responses, real executor, notes, loss, grades."""
import argparse,hashlib,json,os,shutil,signal,subprocess,sys,tempfile,threading,time
from pathlib import Path
BASE=Path(__file__).resolve().parent
sys.path.insert(0,str(BASE.parent));sys.path.insert(0,str(BASE.parents[1]))
from gateway import Gateway
from native_upstream import ResponseUpstream
from unix_gateway import UnixGateway
from native_executor import native_executor
from native_queue import NativeQueueGoal
from native_parent_isolation import NativeParentSandbox
from checkpoint import capture,Changed
from quiescence import members
from stock_task_v1.grade import grade_live
from stock_task_v1.grade_submission import assess
IMAGE='sha256:4baa7371a7cc96377b378ebcb40df3b7806a512eddd81d5d19cf098f5b762fb0'

def write(path,value):path.write_text(json.dumps(value,indent=2)+'\n')
def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def action(name,args):return [(name,args)]
def handover(stage):return action('write',dict(path='HANDOVER.md',content=f'Synthetic stage {stage}. Supplied Cargo tests observed; stage operations and report checked. No autonomous quality claim.'))
def waiting(seconds=60):return [('goal',dict(next_status='waiting',reason='Current registered work finished; await the next inbox event.',wait_seconds=seconds)),('plan',dict(finish='Current stage applied and checked; future stage pending.',finish_status='partial'))]
def command(*argv):return action('exec',dict(argv=list(argv)))
def report():return command('sh','-c','./target/debug/stockctl report live/stock.log >live/report.csv')
class Script:
 def __init__(self,wait_seconds=60):
  self.calls=[];self.normal=0;self.summaries=0
  self.tape=[action('read_many',dict(ranges=[dict(path='GOAL.md'),dict(path='inbox/current.md')])),
   action('write',dict(path='src/main.rs',content=(BASE/'reference.rs').read_text(),check_argv=['cargo','test','--offline'])),
   command('./target/debug/stockctl','apply','live/stock.log','inbox/batch-0.csv'),report(),handover(0),command('cargo','test','--offline'),waiting(wait_seconds),
   action('read',dict(path='inbox/current.md')),command('./target/debug/stockctl','apply','live/stock.log','inbox/batch-1.csv'),report(),handover(1),command('cargo','test','--offline'),waiting(wait_seconds),
   action('read',dict(path='inbox/current.md')),command('./target/debug/stockctl','apply','live/stock.log','inbox/batch-2.csv'),
   command('./target/debug/stockctl','restore','live/stock.log','inbox/bad-backup.log'),
   command('./target/debug/stockctl','snapshot','live/stock.log','live/final-backup.log'),
   command('./target/debug/stockctl','restore','live/stock.log','live/final-backup.log'),report(),handover(2),command('cargo','test','--offline'),
   action('plan',dict(finish='All three cumulative synthetic stages and expected bad restore observed.',finish_status='completed'))]
 def complete(self,body):
  self.calls.append(body)
  summary=any(item.get('role') in ['system','developer'] and 'Summarize conversation data for a coding agent' in str(item.get('content')) for item in body['input'])
  if summary:
   self.summaries+=1;output=[dict(type='message',id='summary',role='assistant',status='completed',content=[dict(type='output_text',text='Original stock goal remains; prior applied data and checks are recorded in the workspace.',annotations=[])])]
  else:
   self.normal+=1;index=self.normal
   if index==2:assert any(item.get('type')=='reasoning' and item.get('encrypted_content')=='SYNTHETIC_OPAQUE_KEEP' for item in body['input']),'opaque reasoning dropped'
   if index>1:
    previous=self.tape[index-2]
    if previous[0][0] in ['exec','write']:
     returned=[x for x in body['input'] if x.get('type')=='function_call_output' and x.get('call_id')==f'call{index-1}_0']
     assert returned,'missing paired tool result'
     text=returned[-1]['output']
     if previous[0][0]=='exec':assert ('exit_code=1 ' if previous[0][1].get('argv',[])[-1:] == ['inbox/bad-backup.log'] else 'exit_code=0 ') in text,'unexpected command outcome'
     elif index-1==2:assert 'exit_code=0 ' in text and 'check_error' in text,'embedded tests missing'
   assert index<=len(self.tape),'script exhausted; no retry'
   output=[]
   if index==1:output.append(dict(type='reasoning',id='reasoning1',summary=[],encrypted_content='SYNTHETIC_OPAQUE_KEEP'))
   for k,(name,args) in enumerate(self.tape[index-1]):output.append(dict(type='function_call',id=f'fc{index}_{k}',call_id=f'call{index}_{k}',name=name,namespace='hrns',arguments=json.dumps(args),status='completed'))
  return dict(id='response'+str(len(self.calls)),model='gpt-6-luna',status='completed',output=output,usage=dict(input_tokens=5,output_tokens=10,total_tokens=15))

def wait_for(candidate,condition,seconds=120):
 until=time.monotonic()+seconds
 while time.monotonic()<until:
  job=candidate.observe()
  if job and condition(job):return job
  if candidate.process.poll() is not None:raise RuntimeError('owner exited before checkpoint')
  if job and job['status'] in ['unknown','failed','cancelled']:raise RuntimeError('native goal stopped')
  time.sleep(.05)
 raise TimeoutError('native checkpoint observation deadline')

def publish(workspace,stage,events=None):
 events=BASE/'events' if events is None else Path(events)
 inbox=workspace/'inbox';inbox.mkdir(exist_ok=True)
 for source,target in [(events/f'{stage}.md',inbox/'current.md'),(events/f'batch-{stage}.csv',inbox/f'batch-{stage}.csv')]:
  tmp=target.with_suffix(target.suffix+'.incoming');tmp.write_bytes(source.read_bytes());tmp.replace(target)
 if stage==2:shutil.copyfile(events/'bad-backup.log',inbox/'bad-backup.log')

def pause(candidate,executor,gateway,destination,stage):
 job=candidate.observe();waiting=job['status']=='queued' and job['goal_progress']['status']=='waiting'
 if not waiting and job['status']!='returned':raise Changed('not a settled checkpoint')
 process=candidate.process
 if stage==0:os.killpg(process.pid,signal.SIGKILL)
 else:os.killpg(process.pid,signal.SIGTERM)
 process.wait(timeout=10)
 for stream in [candidate.output,candidate.error]:stream.close()
 write(candidate.private/f'owner-{stage}-exit.json',dict(pid=process.pid,exit_code=process.returncode,checkpoint=job))
 def guard():
  if process.poll() is None or members(process.pid) or candidate.observe()!=job:raise Changed('owner/queue not quiescent')
  executor.require_quiescent();wallet=gateway.wallet()
  try:
   if wallet.db.execute('SELECT 1 FROM requests WHERE usage IS NULL LIMIT 1').fetchone() or wallet.db.execute('SELECT 1 FROM halted LIMIT 1').fetchone():raise Changed('unknown/halted usage')
   totals=wallet.totals()
  finally:wallet.close()
  return dict(kind='stock_stopped_native_checkpoint_v1',owner=process.pid,exit_code=process.returncode,job_sha256=hashlib.sha256(json.dumps(job,sort_keys=True).encode()).hexdigest(),usage=totals)
 capture(candidate.workspace,candidate.private,destination,quiescence_guard=guard)
 return job

def resume(candidate,index):
 assert candidate.process.poll() is not None and not members(candidate.process.pid)
 argv=json.loads((candidate.private/'command.json').read_text())['argv']
 candidate.output=(candidate.private/f'owner-{index}.stdout').open('xb');candidate.error=(candidate.private/f'owner-{index}.stderr').open('xb')
 candidate.process=subprocess.Popen(argv,env=candidate.env,stdin=subprocess.DEVNULL,stdout=candidate.output,stderr=candidate.error,start_new_session=True)
 write(candidate.private/f'owner-{index}.json',dict(pid=candidate.process.pid,argv=argv))

def run(out,binary=None,events=None,wait_seconds=60,*,natural_waits=False):
 if type(natural_waits) is not bool:raise ValueError('explicit qualification cadence required')
 events=BASE/'events' if events is None else Path(events).resolve()
 if binary is None:
  retained=json.loads((BASE.parents[1]/'evidence/fan-io-curve-20261113/retained-binary.json').read_text());binary=retained['path'];assert digest(binary)==retained['sha256']
 binary=str(Path(binary).resolve())
 out.mkdir(mode=0o700);work=Path(tempfile.mkdtemp(prefix='hrns-stock-native-',dir='/tmp')).resolve();workspace=work/'workspace';shutil.copytree(BASE/'seed',workspace);publish(workspace,0,events)
 write(out/'configuration.json',dict(binary=binary,binary_sha256=digest(binary),events={p.name:digest(p) for p in sorted(events.iterdir()) if p.is_file()},wait_seconds=wait_seconds,image=IMAGE,kind='synthetic_native_stock_natural_wait_v1' if natural_waits else 'synthetic_native_stock_v1',model='gpt-6-luna',real_model_requests=0,scope='Conditional fixture events and checkpoint pauses; no paid timing registration or autonomy result.'))
 script=Script(wait_seconds);limits=dict(requests=50,tokens=6000000,micro_usd=20000000)
 gateway=Gateway(out/'gateway',out/'wallet.sqlite',dict(input=1000000,cached=1000000,cache_write=1000000,output=1000000),limits,limits,'stock-native','gpt-6-luna',1050000,8192,ResponseUpstream(script,'gpt-6-luna','low',8192,False))
 front=UnixGateway(work/'budget.sock',gateway);threads=[];candidate=None;rows=[];result=dict(qualified=False,status='inconclusive',working_directory=str(work))
 for server in [gateway,front]:
  thread=threading.Thread(target=server.serve_forever);thread.start();threads.append(thread)
 try:
  with native_executor(binary,'/usr/local/bin/docker',IMAGE,workspace,work/'exec.sock',out/'executor',wall=30,memory_mib=256,quota_mib=64,quota_inodes=4096,record_limit=64) as executor:
   try:
    candidate=NativeQueueGoal(binary,workspace,work/'parent',f'http://127.0.0.1:{gateway.server_port}/v1','gpt-6-luna',worker_requests=2 if natural_waits else 12,worker_tokens=1000000,max_output=8192,executor_socket=executor.endpoint,native_socket=front.path)
    NativeParentSandbox(candidate,out/'parent.sb')
    grant=dict(max_iterations=40 if natural_waits else 3,max_requests=40,token_threshold=5000000,deadline=int(time.time())+600,iteration_seconds=120)
    candidate.start((workspace/'GOAL.md').read_text(),grant)
    last_revision=0
    for stage in range(3):
     if natural_waits:
      observation=candidate.wait_checkpoint(120,minimum_revision=last_revision+1)
      write(out/f'checkpoint-{stage}-readiness.json',observation)
      job=observation['job']
      assert observation['kind']==('terminal' if stage==2 else 'settled_waiting')
      assert job['goal_progress']['status']==('claimed_completed' if stage==2 else 'waiting')
      assert job['goal_progress']['revision']>last_revision
      last_revision=job['goal_progress']['revision']
     else:job=wait_for(candidate,lambda j:j.get('goal_progress',{}).get('revision')==stage+1 and j['goal_progress']['status']==('claimed_completed' if stage==2 else 'waiting'))
     if stage<2 and wait_seconds>=600:assert job['status']=='queued' and job['not_before']==grant['deadline'],'overlong wait did not retain original deadline'
     checkpoint=out/f'checkpoint-{stage}'
     if natural_waits and stage<2:
      candidate.stop()
      candidate.capture_waiting(observation,checkpoint,executor=executor,wallet_factory=gateway.wallet)
     else:pause(candidate,executor,gateway,checkpoint,stage)
     root=checkpoint/'workspace';live=grade_live({name:(root/name).read_bytes() for name in ['live/stock.log','live/report.csv','HANDOVER.md',*(['live/final-backup.log'] if stage==2 else [])]},stage,events)
     external=assess(root,out/f'grade-{stage}',stage,IMAGE,'/usr/local/bin/docker');row=dict(stage=stage,job=job,live=live,grade=external);rows.append(row);write(out/f'stage-{stage}.json',row)
     assert live['accepted'] and external['accepted'] and external['cleanup_confirmed'],'stage qualification failed'
     assert job['goal']==grant and job['session']==rows[0]['job']['session']
     if stage<2:
      publish(workspace,stage+1,events);note=candidate.private/f'note-{stage+1}.json';write(note,dict(id=f'event-{stage+1}',text=f'Registered stage {stage+1} is available in inbox/current.md.'))
      sent=subprocess.run([binary,'queue',str(candidate.queue),'note','evaluation-goal',str(note)],env=candidate.env,capture_output=True,timeout=10)
      (out/f'note-{stage+1}.stdout').write_bytes(sent.stdout);(out/f'note-{stage+1}.stderr').write_bytes(sent.stderr);assert sent.returncode==0
      resume(candidate,stage+1)
    result.update(qualified=True,status='closed',stages=rows,goal=grant)
   finally:
    if candidate:candidate.stop()
 except Exception as error:result.update(error_type=type(error).__name__,reason=str(error)[:500])
 finally:
  if candidate:
   try:candidate.stop()
   except Exception as error:result.update(qualified=False,stop_error=type(error).__name__)
  result['accounting_drained']=gateway.seal_and_drain(5)
  for server in [front,gateway]:server.shutdown();server.server_close()
  for thread in threads:thread.join(3)
  result['servers_stopped']=all(not t.is_alive() for t in threads)
  wallet=gateway.wallet()
  try:result.update(usage_upper=wallet.totals(),unresolved=len(wallet.unresolved('stock-native')),halted=bool(wallet.db.execute('SELECT 1 FROM halted').fetchone()))
  finally:wallet.close()
  result.update(scripted_requests=len(script.calls),normal_scripted_requests=script.normal,summary_requests=script.summaries,real_model_requests=0)
  write(out/'scripted-requests.json',script.calls)
  if candidate:shutil.copytree(candidate.private,out/'parent',ignore=shutil.ignore_patterns('*.sock'))
  result['executor_cleanup']=json.loads((out/'executor/cleanup.json').read_text()) if (out/'executor/cleanup.json').exists() else None
  if result.get('unresolved') or result.get('halted') or not result['accounting_drained'] or not result['servers_stopped'] or not (result.get('executor_cleanup') or {}).get('cleanup_confirmed'):result['qualified']=False
  if result['qualified']:shutil.rmtree(work);result['working_directory_removed']=True
  write(out/'result.json',result)
 return result
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True);p.add_argument('--binary',type=Path);p.add_argument('--events',type=Path);p.add_argument('--wait-seconds',type=int,default=60);p.add_argument('--natural-waits',action='store_true');a=p.parse_args();r=run(a.out.resolve(),a.binary,a.events,a.wait_seconds,natural_waits=a.natural_waits);print(json.dumps({k:v for k,v in r.items() if k not in ['stages']}));raise SystemExit(not r['qualified'])
