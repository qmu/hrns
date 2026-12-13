import copy,json,tempfile,unittest
from pathlib import Path
from codex_common_upstream import CodexCommonUpstream,validate_request,PROFILE,SUMMARY_PROFILE,BOUNDED_PROFILE
from gateway import Gateway
from budget import Refused
from delivery import completed
ROOT=Path(__file__).resolve().parents[2]
def frames():return [r['body'] for r in json.loads((ROOT/'eval/evidence/codex-mcp-restricted-intervals-20261113/requests.json').read_text())]
class Transport:
 def __init__(self,unknown=False):self.calls=[];self.unknown=unknown
 def complete(self,body):
  self.calls.append(copy.deepcopy(body))
  return dict(model=body['model'],status='completed',output=[dict(type='reasoning',id='rs',summary=[],encrypted_content='OPAQUE_KEEP'),dict(type='function_call',id='fc',call_id='call',name='read',namespace='mcp__hrns_eval',arguments='{}',status='completed')],usage={} if self.unknown else dict(input_tokens=20,output_tokens=5,total_tokens=25,input_tokens_details=dict(cached_tokens=0)))
class CodexCommonTests(unittest.TestCase):
 def test_bounded_profile_preserves_native_history_and_records_added_limit(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);t=Transport();cap=dict(tokens=10000,micro_usd=10000,requests=8)
   def make(profile):return Gateway(root/'gateway',root/'wallet.sqlite',dict(input=1000,cached=1000,cache_write=1000,output=1000),cap,cap,'run','gpt-6-luna',100,50,CodexCommonUpstream(t,'gpt-6-luna',max_output=50),request_profile=profile)
   g=make(BOUNDED_PROFILE)
   try:
    for explicit in [None,16]:
     body=copy.deepcopy(frames()[0])
     if explicit is not None:body['max_output_tokens']=explicit
     before=copy.deepcopy(body)
     self.assertEqual(g.dispatch('/v1/responses',body)[0],200)
     self.assertEqual(body,before);self.assertEqual(t.calls[-1],dict(before,max_output_tokens=50 if explicit is None else explicit))
    for value in [0,51,True,'50']:
     body=copy.deepcopy(frames()[0]);body['max_output_tokens']=value
     self.assertEqual(g.dispatch('/v1/responses',body)[0],400)
    self.assertEqual(len(t.calls),2)
    records=[p for p in (root/'gateway').iterdir() if p.is_dir()]
    self.assertEqual(len(records),2)
    for record in records:
     original=json.loads((record/'client-request.json').read_text())['body']
     forwarded=json.loads((record/'request.json').read_text())['body']
     self.assertEqual(forwarded,dict(original,max_output_tokens=original.get('max_output_tokens',50)))
    with self.assertRaises(ValueError):CodexCommonUpstream(t,'gpt-6-luna',max_output=50)('/v1/responses',frames()[0])
   finally:g.server_close()
   with self.assertRaises(ValueError):make(PROFILE)

 def test_summary_profile_preserves_native_request_and_is_frozen_across_restart(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);t=Transport();cap=dict(tokens=1000000,micro_usd=1000000,requests=8)
   def make(profile):return Gateway(root/'gateway',root/'wallet.sqlite',dict(input=1,cached=1,cache_write=1,output=1),cap,cap,'run','gpt-6-luna',100,50,CodexCommonUpstream(t,'gpt-6-luna','auto'),request_profile=profile)
   g=make(SUMMARY_PROFILE)
   try:
    body=frames()[0];self.assertEqual(g.dispatch('/v1/responses',body)[0],400)
    body=copy.deepcopy(body);body['reasoning']['summary']='auto';before=copy.deepcopy(body)
    self.assertEqual(g.dispatch('/v1/responses',body)[0],200)
    self.assertEqual(t.calls,[before]);self.assertEqual(body,before)
    with self.assertRaises(ValueError):validate_request(body,'gpt-6-luna')
   finally:g.server_close()
   with self.assertRaises(ValueError):make(PROFILE)

 def test_provider_output_reservation_is_separate_from_requested_limit_and_durable(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);t=Transport(unknown=True);cap=dict(tokens=1000000,micro_usd=1000000,requests=8)
   def make(reservation):return Gateway(root/'gateway',root/'wallet.sqlite',dict(input=1,cached=1,cache_write=1,output=1),cap,cap,'run','gpt-6-luna',100,50,CodexCommonUpstream(t,'gpt-6-luna'),request_profile=PROFILE,reservation_output=reservation)
   g=make(128000)
   try:
    self.assertEqual(g.dispatch('/v1/responses',frames()[0])[0],503)
    w=g.wallet()
    try:self.assertEqual(w.totals()['tokens'],128100);self.assertEqual(len(w.unresolved('run')),1)
    finally:w.close()
    self.assertNotIn('max_output_tokens',t.calls[0])
   finally:g.server_close()
   for changed in [None,64000]:
    with self.assertRaises(ValueError):make(changed)
   with self.assertRaises(ValueError):make(49)

 def gateway(self,root,transport,profile=PROFILE):
  cap=dict(tokens=10000,micro_usd=10000,requests=8)
  return Gateway(root/'gateway',root/'wallet.sqlite',dict(input=1000,cached=1000,cache_write=1000,output=1000),cap,cap,'run','gpt-6-luna',100,50,CodexCommonUpstream(transport,'gpt-6-luna'),request_profile=profile)
 def test_retained_frames_account_without_injecting_output_or_renaming_history(self):
  with tempfile.TemporaryDirectory() as tmp:
   t=Transport();g=self.gateway(Path(tmp),t)
   try:
    inputs=frames()
    for body in inputs:
     before=copy.deepcopy(body);status,media,payload=g.dispatch('/v1/responses',body)
     self.assertEqual(status,200);self.assertEqual(body,before);self.assertEqual(t.calls[-1],before)
     self.assertNotIn('max_output_tokens',t.calls[-1])
     result=completed(payload);self.assertEqual(result['output'][0]['encrypted_content'],'OPAQUE_KEEP');self.assertEqual(result['output'][1]['namespace'],'mcp__hrns_eval')
    w=g.wallet()
    try:self.assertEqual(w.totals('run')['tokens'],100);self.assertFalse(w.unresolved('run'))
    finally:w.close()
   finally:g.server_close()
 def test_default_and_bad_native_requests_are_refused_before_reservation(self):
  for profile in [None,PROFILE]:
   with tempfile.TemporaryDirectory() as tmp:
    t=Transport();g=self.gateway(Path(tmp),t,profile)
    try:
     cases=[frames()[0]] if profile is None else []
     for mutation in ['max_output_tokens','tools','reasoning','history']:
      b=copy.deepcopy(frames()[0])
      if mutation=='max_output_tokens':b[mutation]=50
      elif mutation=='tools':b['tools'].append(dict(type='function',name='exec_command',parameters={}))
      elif mutation=='reasoning':b['reasoning']={'effort':'high'}
      else:b['input'].append(dict(type='function_call',name='delete',namespace='mcp__hrns_eval',arguments='{}'))
      cases.append(b)
     for b in cases:self.assertEqual(g.dispatch('/v1/responses',b)[0],400)
     w=g.wallet()
     try:self.assertEqual(w.totals()['requests'],0)
     finally:w.close()
     self.assertFalse(t.calls)
    finally:g.server_close()
 def test_unknown_usage_halts_keeps_reservation_and_blocks_next_request(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);t=Transport(True);g=self.gateway(root,t)
   try:
    self.assertEqual(g.dispatch('/v1/responses',frames()[0])[0],503)
    self.assertEqual(g.dispatch('/v1/responses',frames()[1])[0],503)
    self.assertEqual(len(t.calls),1)
    w=g.wallet()
    try:self.assertEqual(w.totals()['tokens'],150);self.assertEqual(len(w.unresolved('run')),1)
    finally:w.close()
   finally:g.server_close()
   with self.assertRaises(Refused):self.gateway(root,Transport())
 def test_observed_overrun_is_kept_as_known_cost_and_halts(self):
  class Overrun(Transport):
   def complete(self,body):
    value=super().complete(body);value['usage']=dict(input_tokens=20,output_tokens=200,total_tokens=220,input_tokens_details=dict(cached_tokens=0));return value
  with tempfile.TemporaryDirectory() as tmp:
   t=Overrun();g=self.gateway(Path(tmp),t)
   try:
    self.assertEqual(g.dispatch('/v1/responses',frames()[0])[0],503)
    self.assertEqual(g.dispatch('/v1/responses',frames()[0])[0],503);self.assertEqual(len(t.calls),1)
    w=g.wallet()
    try:self.assertEqual(w.totals()['tokens'],220);self.assertFalse(w.unresolved('run'))
    finally:w.close()
   finally:g.server_close()
 def test_profile_cannot_be_removed_on_restart(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);g=self.gateway(root,Transport());g.server_close()
   with self.assertRaises(ValueError):self.gateway(root,Transport(),None)
 def test_opaque_input_and_metadata_are_preserved(self):
  b=copy.deepcopy(frames()[0]);b['input'].append(dict(type='reasoning',id='opaque',summary=[],encrypted_content='SIGNED_BYTES_+/='));t=Transport()
  CodexCommonUpstream(t,'gpt-6-luna')('/v1/responses',b)
  self.assertEqual(t.calls[0],b)
if __name__=='__main__':unittest.main()
