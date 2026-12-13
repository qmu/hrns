"""Cumulative native goal events/owner loss/tool failure, scripted inference only."""
import hashlib,http.server,json,os,re,signal,subprocess,threading,time,unittest
from pathlib import Path
import test_native_daemon as native
from test_native_web import call

class NativeGoalEvents(unittest.TestCase):
 setUp=native.NativeDaemonTests.setUp
 stop_all=native.NativeDaemonTests.stop_all
 enqueue=native.NativeDaemonTests.enqueue
 state=native.NativeDaemonTests.state
 until=native.NativeDaemonTests.until
 launch=native.NativeDaemonTests.launch
 def test_json_event_goal_preserves_identity_budget_and_effects(self):self.scenario(False)
 def test_slots_event_goal_preserves_identity_budget_and_effects(self):self.scenario(True)
 def test_json_notes_wake_without_replenishing_goal(self):self.scenario(False,notes=True)
 def test_slots_notes_wake_without_replenishing_goal(self):self.scenario(True,notes=True)
 def test_json_compaction_recall_after_owner_loss(self):self.scenario(False,notes=True,compact=True)
 def test_slots_compaction_recall_after_owner_loss(self):self.scenario(True,notes=True,compact=True)
 def scenario(self,slots,notes=False,compact=False):
  requests=[];main_requests=[];errors=[];opening='LARCH-17'
  objective='Maintain audit.json for this one goal. Read inbox.json on each stage, preserve opening_fact and all prior accepted entries, and wait when the registered next event is not yet available. Events add requirements, not new goals.'
  inbox=[dict(stage=i,entry=f'entry-{i}',**({'opening_fact':opening} if i==0 else {})) for i in range(3)]
  expected=[dict(opening_fact=opening,entries=[f'entry-{j}' for j in range(i+1)]) for i in range(3)]
  def publish(index):
   temporary=self.root/'incoming.tmp'
   with temporary.open('w') as stream:json.dump(inbox[index],stream);stream.flush();os.fsync(stream.fileno())
   temporary.replace(self.root/'inbox.json')
  def waiting():
   response=call('goal',dict(next_status='waiting',reason='Await the next registered inbox event.',wait_seconds=60 if notes else 3))
   response['choices'][0]['message']['tool_calls']+=call('plan',dict(finish='Current stage applied; future event pending.',finish_status='partial'))['choices'][0]['message']['tool_calls']
   return response
  replies=[call('read',dict(path='inbox.json')),call('write',dict(path='audit.json',content=json.dumps(expected[0]))),waiting(),
   call('read',dict(path='inbox.json')),call('write',dict(path='audit.json',content=json.dumps(expected[1]))),waiting(),
   call('read',dict(path='registered-missing.json')),call('read',dict(path='inbox.json')),
   call('write',dict(path='audit.json',content=json.dumps(expected[2]))),call('plan',dict(finish='All three synthetic stages preserved.',finish_status='completed'))]
  class Handler(http.server.BaseHTTPRequestHandler):
   def log_message(self,*_):pass
   def do_POST(self):
    request=json.loads(self.rfile.read(int(self.headers['Content-Length'])));requests.append(request)
    if location:=os.environ.get('HRNS_GOAL_EVENTS_EVIDENCE'):
     trace=Path(location)/(('slots' if slots else 'json')+('-notes' if notes else '')+('-compact' if compact else '')+'-request-trace')
     trace.mkdir(parents=True,exist_ok=True)
     with (trace/f'{len(requests):03}-request.json').open('x') as stream:json.dump(request,stream,indent=2)
    messages=request['messages']
    summary=compact and len(messages)>=2 and all(m['role']=='system' for m in messages[2:]) and messages[0]['role']=='system' and messages[1]['role']=='user' and messages[0]['content'].startswith('Write a plain-text handoff within ') and 'Summarize conversation data for a coding agent.' in messages[0]['content']
    if summary:
     response={'choices':[{'message':{'role':'assistant','content':'Earlier work applied. Use recorded history for omitted original facts.'},'finish_reason':'stop'}]}
    else:
     main_requests.append(request);index=len(main_requests)-1
     text=json.dumps(request['messages'])
     if compact and index in [2,3]:
      if opening in text:errors.append('opening fact was not removed from active context')
      if 'history_read id=' not in text:errors.append('source reference missing')
     if compact and index==3:
      match=re.search(r'history_read id=([0-9a-f]{64})',text)
      response=call('history_read',dict(id=match.group(1) if match else '0'*64,offset=0))
     else:
      index=index-1 if compact and index>3 else index
      if index in [4,8]:
       if f'entry-{1 if index==4 else 2}' not in text:errors.append('event content missing')
       if opening not in text:errors.append('original fact missing from retained history')
      if index>=len(replies):
       errors.append('unexpected inference');self.send_error(429);return
      response=replies[index]
    response=dict(response,usage=dict(prompt_tokens=5,completion_tokens=10,total_tokens=15));body=json.dumps(response).encode()
    if os.environ.get('HRNS_GOAL_EVENTS_EVIDENCE'):
     with (trace/f'{len(requests):03}-response.json').open('x') as stream:json.dump(response,stream,indent=2)
    self.send_response(200);self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
  server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler);thread=threading.Thread(target=server.serve_forever);thread.start()
  self.addCleanup(server.server_close);self.addCleanup(thread.join,5);self.addCleanup(server.shutdown)
  config=self.base/'events.json';config.write_text(json.dumps(dict(recoverable_compaction=compact,base_url=f'http://127.0.0.1:{server.server_port}/v1',model='scripted',max_retries=0,max_requests=4,max_total_tokens=1000)))
  def notify(index):
   if not notes:return
   file=self.base/f'note-{index}.json';file.write_text(json.dumps(dict(id=f'event-{index}',text=f'Registered inbox stage {index} is now available.')))
   result=subprocess.run([str(native.BIN),'queue',str(self.queue),'note','event-goal',str(file)],capture_output=True,env=self.env,timeout=10)
   self.assertEqual(result.returncode,0,result.stderr)
  total=12 if compact else 10
  publish(0);limits=dict(max_iterations=3,max_requests=total,token_threshold=5000,iteration_seconds=60,deadline=int(time.time())+300)
  self.assertEqual(self.enqueue('event-goal',objective,goal=limits).returncode,0)
  args=['--config',str(config),*(['--checkpoint-slots'] if slots else [])]
  if compact:
   plugin=self.base/'compact.lua';plugin.write_text(COMPACT_POLICY);args+=['--plugin',str(plugin)]
  first=self.launch(args,fixture=False)
  self.until(lambda:self.state()['jobs'][0].get('goal_progress',{}).get('status')=='waiting')
  before=self.state();session=before['jobs'][0]['session'];checkpoint=self.root/'.hrns'/f'{session}.json';saved=checkpoint.read_bytes()
  self.assertEqual(len(requests),4 if compact else 3);self.assertEqual(json.loads((self.root/'audit.json').read_text()),expected[0])
  first.kill();first_out,first_err=first.communicate(timeout=5);self.assertEqual(first.returncode,-signal.SIGKILL)
  self.assertEqual(checkpoint.read_bytes(),saved);self.assertEqual(self.state(),before)
  publish(1);notify(1);replacement=self.launch(args,fixture=False)
  self.until(lambda:self.state()['jobs'][0].get('goal_progress',{}).get('iterations')==2 and self.state()['jobs'][0]['goal_progress']['revision']==2 and self.state()['jobs'][0]['goal_progress']['status']=='waiting')
  middle=self.state();self.assertEqual(len(requests),8 if compact else 6);self.assertEqual(json.loads((self.root/'audit.json').read_text()),expected[1])
  publish(2);notify(2)
  self.until(lambda:self.state()['jobs'][0].get('goal_progress',{}).get('status')=='claimed_completed',seconds=18)
  final=self.state();job=final['jobs'][0];replacement.terminate();last_out,last_err=replacement.communicate(timeout=8)
  self.assertEqual(replacement.returncode,0,last_err);self.assertEqual(len(requests),total);self.assertEqual(errors,[])
  if notes:self.assertEqual(job['goal_notes_delivered'],2)
  self.assertEqual(job['session'],session);self.assertEqual(job['goal'],limits)
  self.assertEqual(job['goal_progress']['iterations'],3);self.assertEqual(job['goal_progress']['revision'],3)
  self.assertEqual(job['usage']['requests'],total);self.assertEqual(job['usage']['tokens'],total*15)
  self.assertNotEqual(job['owner_epoch'],before['jobs'][0]['owner_epoch'])
  self.assertEqual(json.loads((self.root/'audit.json').read_text()),expected[2])
  self.assertEqual(sum(m.get('role')=='user' and m.get('content')==objective for m in requests[-1]['messages']),1)
  journal=self.root/'.hrns'/f'{session}.jsonl';events=[json.loads(l) for l in journal.read_text().splitlines()]
  writes=[e for e in events if e.get('type')=='tool_end' and e.get('name')=='write'];self.assertEqual(len(writes),3);self.assertTrue(all(not e['is_error'] for e in writes))
  failed=[e for e in events if e.get('type')=='tool_end' and e.get('is_error')];self.assertEqual(len(failed),1);self.assertEqual(failed[0]['name'],'read')
  if compact:
   compactions=[e for e in events if e.get('type')=='compaction'];self.assertEqual(len(compactions),1)
   recalls=[e for e in events if e.get('type')=='tool_end' and e.get('name')=='history_read'];self.assertEqual(len(recalls),1)
   page=json.loads(recalls[0]['result']);self.assertTrue(page['sha256_verified']);self.assertTrue(page['eof']);self.assertIn(opening,page['content'])
  if location:=os.environ.get('HRNS_GOAL_EVENTS_EVIDENCE'):
   out=Path(location)/(('slots' if slots else 'json')+('-notes' if notes else '')+('-compact' if compact else ''));out.mkdir(parents=True,exist_ok=False)
   for name,value in [('before',before),('middle',middle),('final',final),('requests',requests),('events',inbox),('expected',expected),('configuration',dict(config=json.loads(config.read_text()),goal=limits,objective=objective))]:
    (out/(name+'.json')).write_text(json.dumps(value,indent=2)+'\n')
   (out/'before-checkpoint.bin').write_bytes(saved);(out/'final-checkpoint.bin').write_bytes(checkpoint.read_bytes());(out/'journal.jsonl').write_bytes(journal.read_bytes());(out/'audit.json').write_bytes((self.root/'audit.json').read_bytes())
   for name,content in [('first.stdout',first_out),('first.stderr',first_err),('replacement.stdout',last_out),('replacement.stderr',last_err)]: (out/name).write_bytes(content)
   if compact:
    (out/'compact.lua').write_text(COMPACT_POLICY)
    for source in (self.root/'.hrns').glob('recall-*'):
     if source.is_file():(out/source.name).write_bytes(source.read_bytes())
   (out/'binary.json').write_text(json.dumps(dict(path=str(native.BIN),sha256=hashlib.sha256(native.BIN.read_bytes()).hexdigest()))+'\n')


# Parent-selected test policy; runs in the native worker and shares its counters.
COMPACT_POLICY = r"""
hrns.on('before_request',function(request,state)
 if not state.compaction_probe_done and (state.tool_sequence or 0)==2 then
  state.compaction_probe_done=true
  local messages=state.messages
  local last=#messages
  while last>1 and messages[last].role~='user' do last=last-1 end
  local required=#hrns.encode({role='system',content=state.system or messages[1].content})+256
  if last>1 then required=required+#hrns.encode(messages[last]) end
  if state.task_prompt and (last<=1 or messages[last].content~=state.task_prompt) then
   required=required+#hrns.encode({role='user',content=state.task_prompt})
  end
  hrns.compact(state,required+1024,{explicit=true})
  request.messages=state.messages
 end
end)
"""
