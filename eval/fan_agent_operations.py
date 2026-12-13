"""Bounded real Full-child operations under supplied local model responses.

Not model quality, paid inference or comparative efficiency. Full process operations only.
"""
import argparse,hashlib,http.server,json,os,re,shutil,signal,subprocess,tempfile,threading,time
from process_tree_resources import snapshot,summarize
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
WORKER="""return { roles = { item = function(job)
 return agent.run { dir=job.dir, objective=job.id..": read input.txt, sort it using LC_ALL=C, write output.txt and finish." }
 end }, run = function(args)
 local jobs={} for i=0,args.count-1 do jobs[#jobs+1]={role="item",dir=string.format("item-%03d",i),id=string.format("fixture-item-%03d",i)} end
 return {children=fan.map(jobs)} end }"""

def write(path,value):path.write_text(json.dumps(value,indent=2)+'\n')
def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def seed(index):return ''.join(f'{(j*37+index*13)%101:03d}:item-{index:03d}:row-{j:03d}\n' for j in range(127)).encode()
def grade(root,count):
 rows=[]
 for i in range(count):
  base=root/f'item-{i:03d}';raw=seed(i);expected=b''.join(sorted(raw.splitlines(keepends=True)))
  checks={}
  for name,value in [('input.txt',raw),('output.txt',expected)]:
   p=base/name
   checks[name]=p.is_file() and not p.is_symlink() and p.stat().st_nlink==1 and p.read_bytes()==value
  rows.append(dict(index=i,accepted=all(checks.values()),checks=checks))
 return dict(accepted=all(r['accepted'] for r in rows),rows=rows)

def grade_history(messages):
 ends=[m for m in messages if m.get('type')=='tool_end']
 starts=[m for m in messages if m.get('type')=='tool_start']
 done=[m for m in messages if m.get('type')=='done']
 checks=dict(ordered_tools=[m.get('name') for m in ends]==['read','exec','plan'],
  paired=[m.get('call_id') for m in starts]==[m.get('call_id') for m in ends],
  tool_success=all(m.get('is_error') is False for m in ends),
  completed=len(done)==1 and done[0].get('status')=='completed')
 commands=[m for m in ends if m.get('name')=='exec']
 checks['actual_sort']=len(commands)==1 and json.loads(commands[0]['arguments'])==dict(argv=['sh','-c','LC_ALL=C sort input.txt > output.txt']) and commands[0].get('result','').startswith('exit_code=0 timed_out=false truncated=false\n')
 return dict(accepted=all(checks.values()),checks=checks,tool_results=ends)

class Model(http.server.ThreadingHTTPServer):
 daemon_threads=True
 def __init__(self,record,handler=None):
  self.record=record;self.lock=threading.Lock();self.steps={};self.rows=[];self.active=0;self.peak=0
  super().__init__(('127.0.0.1',0),handler or Handler)
 def record_value(self,path,value):write(path,value)
class Handler(http.server.BaseHTTPRequestHandler):
 def log_message(self,*args):pass
 def do_POST(self):
  s=self.server;index=None
  timing=getattr(self,'timing',None)
  def mark(name):
   if timing is not None:timing[name]=dict(wall=time.monotonic(),thread_cpu=time.thread_time())
  mark('post_enter')
  try:
   length=int(self.headers.get('Content-Length','0'))
   if not 0<length<=1048576:raise ValueError('request bound')
   raw=self.rfile.read(length);mark('body_read')
   body=json.loads(raw);mark('body_parsed')
   matches=set(re.findall(r'fixture-item-[0-9]{3}',json.dumps(body['messages'])))
   if len(matches)!=1:raise ValueError('one candidate identity required')
   identity=matches.pop();mark('identity_scanned')
   with s.lock:
    mark('identity_lock_acquired')
    index=len(s.rows);step=s.steps.get(identity,0);s.steps[identity]=step+1
    s.active+=1;s.peak=max(s.peak,s.active);s.rows.append(dict(index=index,identity=identity,step=step,started=time.monotonic()))
   mark('identity_lock_released')
   s.record_value(s.record/f'request-{index}.json',body);mark('request_record_written')
   if step==0:name,args='read',dict(path='input.txt')
   elif step==1:
    if not any(m.get('role')=='tool' for m in body['messages']):raise ValueError('missing read result')
    name,args='exec',dict(argv=['sh','-c','LC_ALL=C sort input.txt > output.txt'])
   elif step==2:
    if len([m for m in body['messages'] if m.get('role')=='tool'])<2:raise ValueError('missing command result')
    name,args='plan',dict(finish='Supplied operation complete; independent acceptance is external.',finish_status='completed')
   else:raise ValueError('unexpected model call; no scripted rescue')
   message=dict(role='assistant',content=None,tool_calls=[dict(id=f'{identity}-{step}',type='function',function=dict(name=name,arguments=json.dumps(args)))])
   response=dict(choices=[dict(message=message,finish_reason='tool_calls')],usage=dict(prompt_tokens=5,completion_tokens=7,total_tokens=12))
   mark('response_generated')
   s.record_value(s.record/f'response-{index}.json',response);mark('response_record_written')
   data=json.dumps(response).encode()
   self.send_response(200);self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data);mark('response_written')
  except Exception as e:
   data=json.dumps(dict(error=dict(kind='fixture_failure',message=type(e).__name__))).encode()
   self.send_response(500);self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
   with s.lock:s.rows.append(dict(fixture_error=type(e).__name__))
  finally:
   if index is not None:
    mark('finish_lock_wait')
    with s.lock:
     mark('finish_lock_acquired')
     s.active-=1;s.rows[index]['finished']=time.monotonic()
     if timing is not None:s.rows[index]['timing']=timing

def child_exit_code(record):
 output=record.get('output') if isinstance(record,dict) else None
 code=output.get('exit_code') if isinstance(output,dict) else None
 return code if type(code) is int else None

def cell(binary,out,count,parallel,*,sample_resources=False,rss_limit_mib=1024,profile_fixture=False,defer_records=False):
 if not 1<=count<=1000 or not 1<=parallel<=1000 or not 256<=rss_limit_mib<=4096:raise ValueError("operation/resource bounds")
 out.mkdir();work=Path(tempfile.mkdtemp(prefix='hrns-fan-operations-'));root=work/'root';root.mkdir()
 for i in range(count):
  p=root/f'item-{i:03d}';p.mkdir();(p/'input.txt').write_bytes(seed(i))
 worker=work/'worker.lua';worker.write_text(WORKER)
 record=out/'model';record.mkdir()
 if defer_records and not profile_fixture:raise ValueError('deferred records require fixture profiling')
 if profile_fixture:
  from fan_operation_profile import ProfileModel
  server=ProfileModel(record,defer_records=defer_records)
 else:server=Model(record)
 thread=threading.Thread(target=server.serve_forever);thread.start()
 config=work/'agent.json';write(config,dict(base_url=f'http://127.0.0.1:{server.server_port}/v1',model='scripted',max_retries=0,max_requests=4))
 argv=[str(binary),'fan','--worker',str(worker),'--args',json.dumps(dict(count=count)),'--root',str(root),'--nodes',f'local:{parallel}','--out',str(out/'native'),'--model','fixture:1','--allow-agents','--agent-parallel',str(parallel),'--agent-start-interval-ms','0','--agent-checkpoint-slots','--agent-config',str(config),'--retries','0','--deadline','120']
 (work/'home').mkdir(mode=0o700);(work/'tmp').mkdir(mode=0o700)
 env=dict(PATH=os.defpath,HOME=str(work/'home'),TMPDIR=str(work/'tmp'))
 write(out/'command.json',dict(profile_fixture=profile_fixture,defer_records=defer_records,argv=argv,binary_sha256=digest(binary),count=count,parallel=parallel,rss_limit_mib=rss_limit_mib,real_model_requests=0,working_directory=str(work)))
 started=time.monotonic();result=dict(accepted=False)
 try:
  samples=[];stop_reason=None
  if sample_resources:
   with (out/'stdout').open('xb') as stdout,(out/'stderr').open('xb') as stderr:
    process=subprocess.Popen(argv,env=env,stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr,start_new_session=True)
    while process.poll() is None:
     try:samples.append(snapshot(process.pid))
     except Exception as e:stop_reason='sampling_'+type(e).__name__
     if samples and samples[-1]['topology_rss_kib']>rss_limit_mib*1024:stop_reason='sampled_topology_above_selected_limit'
     if time.monotonic()-started>150:stop_reason='outer_timeout'
     if stop_reason:
      os.killpg(process.pid,signal.SIGTERM)
      try:process.wait(timeout=5)
      except subprocess.TimeoutExpired:os.killpg(process.pid,signal.SIGKILL);process.wait(timeout=5)
      break
     time.sleep(.05)
    process.wait(timeout=5);exit_code=process.returncode
   write(out/'resource-samples.json',samples);result['resources']=summarize(samples);result['resource_stop_reason']=stop_reason
  else:
   done=subprocess.run(argv,env=env,capture_output=True,timeout=150)
   (out/'stdout').write_bytes(done.stdout);(out/'stderr').write_bytes(done.stderr);exit_code=done.returncode
  result.update(exit_code=exit_code,elapsed_seconds=time.monotonic()-started,artifacts=grade(root,count))
  rows=[json.loads(x) for x in (out/'native/results.jsonl').read_text().splitlines()];summary=json.loads((out/'native/summary.json').read_text())
  root_output=rows[0].get('output') if rows else None
  children=root_output.get('children',[]) if isinstance(root_output,dict) else []
  result['native_records_accepted']=bool(rows) and all(row.get('ok') is True for row in rows)
  result.update(native_summary=summary,child_count=len(children),child_exit_codes=[child_exit_code(c) for c in children])
  histories=[]
  for i in range(count):
   history_path=root/f'item-{i:03d}/.hrns/main.jsonl'
   messages=[json.loads(x) for x in history_path.read_text().splitlines()] if history_path.exists() else []
   history=grade_history(messages)
   histories.append(dict(index=i,**history))
  write(out/'tool-results.json',histories)
  result['receipts_accepted']=all(h['accepted'] for h in histories)
  result['accepted']=result['native_records_accepted'] and result['receipts_accepted'] and exit_code==0 and stop_reason is None and (not sample_resources or result['resources']['valid']) and result['artifacts']['accepted'] and len(children)==count and all(x==0 for x in result['child_exit_codes']) and len(server.steps)==count and all(x==3 for x in server.steps.values()) and not any('fixture_error' in r for r in server.rows)
 except Exception as e:result.update(error_type=type(e).__name__,reason=str(e)[:300])
 finally:
  server.shutdown();server.server_close();thread.join(3)
  if defer_records:
   result['deferred_records']=server.flush_records()
   if not result['deferred_records']['accepted']:result['accepted']=False
  if profile_fixture:write(out/'fixture-profile.json',server.profile_summary())
  write(out/'model-observations.json',dict(rows=server.rows,steps=server.steps,peak=server.peak))
  shutil.copytree(root,out/'workspace',ignore=shutil.ignore_patterns('target'))
  intervals=[]
  for identity in server.steps:
   records=[r for r in server.rows if r.get('identity')==identity]
   if len(records)==3 and all('finished' in r for r in records):intervals.append(dict(identity=identity,start=records[0]['started'],end=records[-1]['finished']))
  events=sorted([(r['start'],1) for r in intervals]+[(r['end'],-1) for r in intervals]);active=peak=0
  for _,delta in events:active+=delta;peak=max(peak,active)
  ps=subprocess.check_output(['ps','-axo','pid=,command='],text=True)
  surviving=[int(line.split(None,1)[0]) for line in ps.splitlines() if str(work) in line]
  result.update(real_model_requests=0,working_directory=str(work),server_stopped=not thread.is_alive(),model_workflow_intervals=intervals,model_workflow_peak=peak,surviving_owned_processes=surviving)
  if thread.is_alive() or surviving or peak>parallel or len(intervals)!=count:result['accepted']=False
  if result['accepted'] and not thread.is_alive():shutil.rmtree(work);result['working_directory_removed']=True
  result['total_observation_seconds']=time.monotonic()-started
  write(out/'result.json',result)
 return result

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True);p.add_argument('--sample-resources',action='store_true');p.add_argument('--rss-limit-mib',type=int,default=1024);p.add_argument('--count',type=int,default=16);p.add_argument('--windows',type=int,nargs='+',default=[1,4,16]);p.add_argument('--binary',type=Path,default=ROOT/'target/debug/hrns');a=p.parse_args()
 if not 1<=a.count<=1000 or any(not 1<=n<=1000 for n in a.windows) or not 256<=a.rss_limit_mib<=4096:raise SystemExit('count/windows1..1000; RSS sampling stop256..4096MiB required')
 a.out.mkdir();results=[]
 for i,n in enumerate(a.windows):
  r=cell(a.binary.resolve(),a.out/f'cell-{i}-p{n}',a.count,n,sample_resources=a.sample_resources,rss_limit_mib=a.rss_limit_mib);results.append(r)
  if not r['accepted']:break
 write(a.out/'result.json',dict(accepted=len(results)==len(a.windows) and all(r['accepted'] for r in results),cells=results,real_model_requests=0,scope='supplied-response Full-child operation controls, not model quality/speedup'))
 raise SystemExit(not(len(results)==len(a.windows) and all(r['accepted'] for r in results)))
