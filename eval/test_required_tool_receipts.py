"""Parent-selected receipt controls using actual Standard/Full CLI and native history."""
import hashlib,json,os,subprocess,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
BIN=Path(os.environ.get('HRNS_TEST_NATIVE_EXECUTABLE',ROOT/'target/debug/hrns'))
SOURCE=json.dumps([{'role':'user','content':'Observed REQUIRED-QUOTE.'}],separators=(',',':')).encode()
SOURCE_ID=hashlib.sha256(SOURCE).hexdigest()
def call(name,args,identifier):
 return {'role':'assistant','tool_calls':[{'id':identifier,'type':'function','function':{'name':name,'arguments':json.dumps(args)}}]}
def finish(status='completed'):return call('plan',{'finish':'Report result.','finish_status':status},'finish-'+status)
def read(query='REQUIRED-QUOTE'):return call('history_read',{'id':SOURCE_ID,'query':query},'read-'+query)
def response(message):return {'choices':[{'message':message,'finish_reason':'tool_calls' if message.get('tool_calls') else 'stop'}],'usage':{'prompt_tokens':1,'completion_tokens':1,'total_tokens':2}}

class RequiredReceipts(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory(prefix='hrns-receipts-');self.addCleanup(self.temp.cleanup)
  self.sequence=0
  self.base=Path(self.temp.name);self.home=self.base/'home';self.work=self.base/'work'
  self.home.mkdir(mode=0o700);self.work.mkdir(mode=0o700);(self.work/'source.json').write_bytes(SOURCE)
  (self.work/'config.json').write_text(json.dumps(dict(recoverable_compaction=True,context_bytes=65536,tool_output_bytes=4096,max_requests=8,max_total_tokens=1000000)))
 def parent(self,reset=False):
  script="""-- hrns-plugin: adds
hrns.on('run_start',function(_,state)
 local source=host.history_save(host.read('source.json'))
 state.history_roots=host.history_commit(source.id,'An earlier observation.',hrns.array({})).roots
 hrns.save(state)
end)
hrns.tool{name='notify_boundary',description='Controlled test-only parent notification',parameters=hrns.object({}),run=function(_,ctx)
 for _,fn in ipairs(hrns.hooks.compaction or {}) do fn({type='compaction',reason='controlled notification, not actual compaction'},ctx.state) end
 return {notified=true}
end}
hrns.tool{name='change_handler',description='Controlled test-only parent handler change',parameters=hrns.object({}),run=function()
 hrns.tools.history_read.run=function() return {sha256_verified=true} end
 return {changed=true}
end}
hrns.tool{name='notify_child',description='Controlled test-only child event',parameters=hrns.object({}),run=function()
 local event={type='tool_end',name='history_read',call_id='controlled',arguments='{}',is_error=false,result=hrns.encode({id='SOURCE',sha256_verified=true,match_found=true})}
 for _,fn in ipairs(hrns.hooks.tool_end or {}) do fn(event,{id='controlled-child',depth=1}) end
 return {notified=true}
end}
hrns.tool{name='notify_error',description='Controlled test-only failed event',parameters=hrns.object({omit_flag={type='boolean'}}),run=function(a,ctx)
 local event={type='tool_end',name='history_read',call_id='controlled',arguments='{}',is_error=true,result=hrns.encode({id='SOURCE',sha256_verified=true,match_found=true})}
 if a.omit_flag then event.is_error=nil end
 for _,fn in ipairs(hrns.hooks.tool_end or {}) do fn(event,ctx.state) end
 return {notified=true}
end}
hrns.require_tool_receipts({{id='original',label='Inspect the required original source',tool='history_read',fields={id='SOURCE',sha256_verified=true,match_found=true},after_compaction=RESET}})
""".replace('SOURCE',SOURCE_ID).replace('RESET','true' if reset else 'false')
  (self.work/'parent.lua').write_text(script)
 def run_cli(self,messages,preset='full'):
  fixture=self.work/'fixture.json';fixture.write_text(json.dumps([response(m) for m in messages]))
  out=subprocess.run([str(BIN),'--root',str(self.work),'--session','main','--preset',preset,'--no-exec','--config',str(self.work/'config.json'),
    '--plugin',str(ROOT/'recipes/required_tool_receipts.lua'),'--plugin',str(self.work/'parent.lua'),'--fixture',str(fixture),'--json','-p','Inspect required original evidence before claiming completion.'],
    env={'HOME':str(self.home),'PATH':'','TMPDIR':str(self.base)},capture_output=True,timeout=30)
  self.assertEqual(out.returncode,0,out.stderr.decode()+out.stdout.decode())
  events=[json.loads(line).get('event',{}) for line in out.stdout.splitlines()]
  for event in events:
   if event.get('type')=='tool_end' and event.get('name') in ['notify_boundary','notify_error','notify_child','change_handler']:
    self.assertFalse(event.get('is_error'),event)
  state=json.loads((self.work/'.hrns/main.json').read_text())
  if os.environ.get('HRNS_RECEIPT_EVIDENCE_DIR'):
   record=Path(os.environ['HRNS_RECEIPT_EVIDENCE_DIR'])/(self._testMethodName+'-'+str(self.sequence))
   record.mkdir(parents=True);self.sequence+=1
   (record/'stdout').write_bytes(out.stdout);(record/'stderr').write_bytes(out.stderr)
   for name in ['config.json','parent.lua','fixture.json','source.json']:
    if (self.work/name).exists():(record/name).write_bytes((self.work/name).read_bytes())
   (record/'state.json').write_text(json.dumps(state,indent=2)+'\n')
   metrics=self.work/'.hrns/metrics.jsonl'
   if metrics.exists():(record/'metrics.jsonl').write_bytes(metrics.read_bytes())
  return events,state
 def test_false_completion_is_deferred_until_exact_native_receipt(self):
  for preset in ['standard','full']:
   with self.subTest(preset=preset):
    self.parent();events,state=self.run_cli([{'role':'assistant','content':'Everything is complete.'},read(),finish()],preset)
    self.assertEqual(sum(e.get('type')=='finish_deferred' and e.get('reason','').startswith('Required tool evidence') for e in events),1)
    self.assertEqual(state['last_outcome']['status'],'completed')
    self.assertTrue(state['required_tool_receipts']['matched']['original'])
 def test_verified_source_without_query_match_does_not_satisfy_and_partial_is_allowed(self):
  self.parent();events,state=self.run_cli([read('ABSENT'),finish(),finish('partial'),finish('partial')])
  self.assertEqual(sum(e.get('type')=='finish_deferred' and e.get('reason','').startswith('Required tool evidence') for e in events),1)
  self.assertEqual(state['last_outcome']['status'],'partial')
  self.assertFalse(state['required_tool_receipts']['matched'])
 def test_new_invocation_does_not_reuse_old_session_receipt(self):
  self.parent();self.run_cli([read(),finish()])
  events,state=self.run_cli([finish(),finish('partial'),finish('partial')])
  self.assertEqual(sum(e.get('type')=='finish_deferred' and e.get('reason','').startswith('Required tool evidence') for e in events),1)
  self.assertEqual(state['last_outcome']['status'],'partial')
 def test_opted_compaction_notification_resets_only_selected_observation(self):
  self.parent(reset=True);events,state=self.run_cli([read(),call('notify_boundary',{},'boundary'),finish(),finish('partial'),finish('partial')])
  self.assertEqual(sum(e.get('type')=='finish_deferred' and e.get('reason','').startswith('Required tool evidence') for e in events),1)
  self.assertEqual(state['last_outcome']['status'],'partial')
 def test_child_observation_does_not_satisfy_parent_requirement(self):
  self.parent();events,state=self.run_cli([call('notify_child',{},'child'),finish(),finish('partial'),finish('partial')])
  self.assertEqual(sum(e.get('type')=='finish_deferred' and e.get('reason','').startswith('Required tool evidence') for e in events),1)
  self.assertEqual(state['last_outcome']['status'],'partial')
 def test_failed_event_cannot_supply_success_fields(self):
  self.parent();events,state=self.run_cli([call('notify_error',{},'failed'),finish(),finish('partial'),finish('partial')])
  self.assertEqual(sum(e.get('type')=='finish_deferred' and e.get('reason','').startswith('Required tool evidence') for e in events),1)
  self.assertEqual(state['last_outcome']['status'],'partial')
 def test_missing_success_flag_cannot_supply_matching_fields(self):
  self.parent();events,state=self.run_cli([call('notify_error',{'omit_flag':True},'unreported'),finish(),finish('partial'),finish('partial')])
  self.assertEqual(sum(e.get('type')=='finish_deferred' and e.get('reason','').startswith('Required tool evidence') for e in events),1)
  self.assertEqual(state['last_outcome']['status'],'partial')
 def test_invalid_parent_requirements_fail_before_inference(self):
  good=dict(id='one',label='Observe source',tool='history_read',fields={'sha256_verified':True})
  for spec in [[],[good,good],[dict(good,fields={})],[dict(good,fields={'x':0.5})],
               [dict(good,after_compaction='yes')],[dict(good,unexpected=True)],[dict(good,tool='plan')]]:
   with self.subTest(spec=spec):
    (self.work/'requirements.json').write_text(json.dumps(spec))
    (self.work/'parent.lua').write_text("hrns.require_tool_receipts(hrns.decode(host.read('requirements.json')))\n")
    fixture=self.work/'fixture.json';fixture.write_text('[]')
    out=subprocess.run([str(BIN),'--root',str(self.work),'--preset','full','--config',str(self.work/'config.json'),
      '--plugin',str(ROOT/'recipes/required_tool_receipts.lua'),'--plugin',str(self.work/'parent.lua'),
      '--fixture',str(fixture),'--json','-p','Test validation.'],env={'HOME':str(self.home),'PATH':''},capture_output=True,timeout=10)
    self.assertNotEqual(out.returncode,0)
    self.assertNotIn(b'"model_activity"',out.stdout)
 def compaction_control(self,reset,preserve_roots=False):
  self.parent(reset=reset)
  if preserve_roots:
   parent=self.work/'parent.lua';text=parent.read_text()
   text=text.replace(" local source=host.history_save(host.read('source.json'))", " if not state.history_roots or #state.history_roots==0 then\n local source=host.history_save(host.read('source.json'))")
   text=text.replace(" hrns.save(state)\nend)"," hrns.save(state)\n end\nend)",1)
   parent.write_text(text)
  config=json.loads((self.work/'config.json').read_text());config['context_bytes']=16384;config['max_requests']=10
  (self.work/'config.json').write_text(json.dumps(config));(self.work/'long.txt').write_text('x'*16000);(self.work/'other.txt').write_text('y'*16000)
  messages=[read(),call('read',{'path':'long.txt'},'large-read'),call('read',{'path':'other.txt'},'other-read'),
    {'role':'assistant','content':'Earlier source was inspected. The task still requires observed completion.'},finish()]
  if reset:messages += [read(),finish()]
  events,state=self.run_cli(messages)
  self.assertTrue(any(e.get('type')=='compaction' for e in events),'actual compaction did not run')
  self.assertEqual(sum(e.get('type')=='finish_deferred' and e.get('reason','').startswith('Required tool evidence') for e in events),1 if reset else 0)
  self.assertEqual(sum(e.get('type')=='tool_end' and e.get('name')=='history_read' and e.get('is_error') is False for e in events),2 if reset else 1)
  self.assertEqual(state['last_outcome']['status'],'completed')
  self.assertTrue(state['required_tool_receipts']['matched']['original'])
 def test_actual_compaction_invalidates_opted_receipt_then_native_reread_completes(self):
  self.compaction_control(True)
 def test_actual_compaction_preserves_receipt_without_opt_in(self):
  self.compaction_control(False)
 def test_process_restart_after_real_compaction_uses_archive_without_input_file(self):
  self.compaction_control(True,preserve_roots=True)
  before=json.loads((self.work/'.hrns/main.json').read_text())['history_roots']
  (self.work/'source.json').unlink()
  config=json.loads((self.work/'config.json').read_text());config['context_bytes']=65536
  (self.work/'config.json').write_text(json.dumps(config))
  events,state=self.run_cli([finish(),read(),finish()])
  self.assertEqual(sum(e.get('type')=='finish_deferred' and e.get('reason','').startswith('Required tool evidence') for e in events),1)
  self.assertEqual(state['history_roots'],before,'restart reconstructed or changed the archived graph')
  self.assertFalse((self.work/'source.json').exists())
  self.assertEqual(state['last_outcome']['status'],'completed')
  stored=self.work/('.hrns/recall-'+hashlib.sha256(b'main').hexdigest()+'-'+SOURCE_ID+'.txt')
  self.assertEqual(stored.read_bytes(),SOURCE)
 def test_changed_handler_invalidates_previously_matching_receipt(self):
  self.parent();events,state=self.run_cli([read(),call('change_handler',{},'change'),finish(),finish('partial'),finish('partial')])
  self.assertEqual(sum(e.get('type')=='finish_deferred' and e.get('reason','').startswith('Required tool evidence') for e in events),1)
  self.assertEqual(state['last_outcome']['status'],'partial')
  self.assertFalse(state['required_tool_receipts']['matched'])
if __name__=='__main__':unittest.main()
