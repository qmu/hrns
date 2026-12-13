import copy,json,tempfile,unittest
from pathlib import Path
from budget import Budget,Refused
from gateway import normalized_usage,Gateway
from messages_usage import normalized_messages_usage

def usage():return dict(input_tokens=100,cache_read_input_tokens=200,cache_creation_input_tokens=300,cache_creation=dict(ephemeral_5m_input_tokens=180,ephemeral_1h_input_tokens=120),output_tokens=50)
def message(u=None):return dict(id='msg_test',type='message',role='assistant',model='fixture-only',content=[],stop_reason='end_turn',usage=u or usage())
def encode(rows):return ''.join('event: '+r['type']+'\ndata: '+json.dumps(r)+'\n\n' for r in rows).encode()
def stream():
 start=message();start['stop_reason']=None;start['usage']['output_tokens']=1
 return [dict(type='message_start',message=start),dict(type='content_block_start',index=0,content_block=dict(type='thinking',thinking='')),dict(type='content_block_delta',index=0,delta=dict(type='thinking_delta',thinking='private')),dict(type='content_block_delta',index=0,delta=dict(type='signature_delta',signature='OPAQUE_SIGNATURE')),dict(type='content_block_stop',index=0),dict(type='message_delta',delta=dict(stop_reason=None),usage=dict(output_tokens=10)),dict(type='message_delta',delta=dict(stop_reason='end_turn'),usage=dict(output_tokens=50,output_tokens_details=dict(thinking_tokens=30))),dict(type='message_stop')]
EXPECTED=dict(input=100,cached=200,cache_write_5m=180,cache_write_1h=120,output=50)
class MessagesUsage(unittest.TestCase):
 def test_native_json_and_sse_have_disjoint_input_and_inclusive_output(self):
  raw=json.dumps(message()).encode();self.assertEqual(normalized_messages_usage('application/json',raw,'fixture-only'),EXPECTED)
  raw=encode(stream());before=raw[:];self.assertEqual(normalized_usage('/v1/messages?beta=true','text/event-stream',raw),EXPECTED);self.assertEqual(raw,before);self.assertEqual(sum(EXPECTED.values()),650)
 def test_delta_counters_are_cumulative_not_added_and_nullable_fields_keep_start(self):
  rows=stream();rows[-2]['usage'].update(input_tokens=None,cache_read_input_tokens=None,cache_creation_input_tokens=None)
  self.assertEqual(normalized_messages_usage('text/event-stream',encode(rows)),EXPECTED)
 def test_sparse_transport_fixture_is_not_complete_billing_evidence(self):
  import sys
  sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
  from probe_missing_harnesses import claude_stream
  raw=claude_stream('fixture-only')
  with self.assertRaises(ValueError):normalized_messages_usage('text/event-stream',raw)
  rows=[json.loads(frame.split('data: ',1)[1]) for frame in raw.decode().strip().split('\n\n')]
  rows[0]['message']['usage'].update(cache_read_input_tokens=0,cache_creation_input_tokens=0)
  self.assertEqual(normalized_messages_usage('text/event-stream',encode(rows)),dict(input=20,cached=0,cache_write_5m=0,cache_write_1h=0,output=5))
 def test_missing_conflicting_or_unknown_cache_lifetime_is_not_defaulted(self):
  for kind in ['missing','mismatch','unknown','null','boolean','negative','read_absent','write_absent']:
   u=usage()
   if kind=='missing':del u['cache_creation']
   if kind=='mismatch':u['cache_creation']['ephemeral_1h_input_tokens']=119
   if kind=='unknown':u['cache_creation']['ephemeral_12h_input_tokens']=1
   if kind=='null':u['cache_read_input_tokens']=None
   if kind=='boolean':u['input_tokens']=True
   if kind=='negative':u['output_tokens']=-1
   if kind=='read_absent':del u['cache_read_input_tokens']
   if kind=='write_absent':del u['cache_creation_input_tokens']
   with self.subTest(kind=kind),self.assertRaises(ValueError):normalized_messages_usage('application/json',json.dumps(message(u)).encode())
 def test_incomplete_error_duplicate_and_regressing_streams_are_rejected(self):
  cases=[stream()[:-1],stream()+[dict(type='message_stop')],stream()+[dict(type='error',error={})],stream()+[dict(type='ping',error={})]]
  r=stream();r[-2]['usage']['output_tokens']=9;cases.append(r)
  r=stream();r.insert(1,dict(type='message_start',message=message()));cases.append(r)
  r=stream();del r[4];cases.append(r)
  r=stream();r[-2]['usage'].pop('output_tokens');cases.append(r)
  r=stream();r[2]['type']='unexpected';cases.append(r)
  for rows in cases:
   with self.subTest(rows=rows),self.assertRaises(ValueError):normalized_messages_usage('text/event-stream',encode(rows))
  with self.assertRaises(ValueError):normalized_messages_usage('text/event-stream',encode(stream()).rstrip())
 def test_hosted_fees_nonstandard_tier_region_fallback_and_unknown_usage_stay_unpriced(self):
  for extra in [dict(server_tool_use=dict(web_search_requests=1)),dict(service_tier='priority'),dict(inference_geo='regional'),dict(new_fee_tokens=1),dict(output_tokens_details=dict(thinking_tokens=51))]:
   u=usage();u.update(extra)
   with self.subTest(extra=extra),self.assertRaises(ValueError):normalized_messages_usage('application/json',json.dumps(message(u)).encode())
  rows=stream();rows[1]['content_block']['type']='fallback'
  with self.assertRaises(ValueError):normalized_messages_usage('text/event-stream',encode(rows))
  rows=stream();rows[-3]['usage']['server_tool_use']={'web_search_requests':1};rows[-2]['usage']['server_tool_use']={'web_search_requests':0}
  with self.assertRaises(ValueError):normalized_messages_usage('text/event-stream',encode(rows))
 def test_model_duplicate_json_media_bounds_and_cross_wire_are_rejected(self):
  with self.assertRaises(ValueError):normalized_messages_usage('application/json',json.dumps(message()).encode(),'wrong')
  for raw in [b'{"usage":{},"usage":{}}',b'{"usage":NaN}',b'\xff',b' '*(16*1024*1024+1),json.dumps(dict(status='completed',usage=usage())).encode()]:
   with self.assertRaises((ValueError,UnicodeError)):normalized_messages_usage('application/json',raw)
  with self.assertRaises(ValueError):normalized_messages_usage('text/plain',b'{}')
 def test_messages_prices_are_separate_and_unknown_reservation_is_not_refunded(self):
  prices=dict(input=1000000,cached=100000,cache_write_5m=1250000,cache_write_1h=2000000,output=5000000);cap=dict(tokens=3000,micro_usd=10000,requests=3)
  with tempfile.TemporaryDirectory() as tmp:
   wallet=Budget(Path(tmp)/'wallet.sqlite',prices,cap,cap)
   try:
    wallet.reserve('settled','a',1000,100);wallet.settle('settled',EXPECTED);self.assertEqual(wallet.totals(),dict(tokens=650,micro_usd=835,requests=1))
    wallet.reserve('unknown','a',1000,100)
    with self.assertRaises(Refused):wallet.settle('unknown',None)
    self.assertEqual(wallet.totals(),dict(tokens=1750,micro_usd=3335,requests=2))
    with self.assertRaises(Refused):wallet.reserve('retry','b',1,1)
   finally:wallet.close()
   with self.assertRaises(ValueError):Gateway(Path(tmp)/'route',Path(tmp)/'bad.sqlite',prices,cap,cap,'a','fixture-only',100,50,lambda *_:None)
 def test_existing_gateway_still_refuses_native_messages_before_admission(self):
  prices=dict(input=1,cached=1,cache_write=1,output=1);cap=dict(tokens=1000,micro_usd=1000,requests=1)
  with tempfile.TemporaryDirectory() as tmp:
   called=[];g=Gateway(Path(tmp)/'g',Path(tmp)/'w.sqlite',prices,cap,cap,'a','fixture-only',100,50,lambda *_:called.append(True))
   try:
    self.assertEqual(g.dispatch('/v1/messages',dict(model='fixture-only'))[0],404);self.assertEqual(called,[])
    w=g.wallet()
    try:self.assertEqual(w.totals()['requests'],0)
    finally:w.close()
   finally:g.server_close()
if __name__=='__main__':unittest.main()
