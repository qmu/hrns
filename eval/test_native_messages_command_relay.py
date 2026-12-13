import hashlib,http.client,json,tempfile,threading,unittest
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from native_messages_command_relay import SplitRelay
class RawRelay(unittest.TestCase):
 def test_native_payload_response_and_headers_survive_without_json_conversion(self):
  seen=[];response=b'event: opaque\ndata: {"signature":"+/=\\u96ea","future":1}\n\n'
  class Target(BaseHTTPRequestHandler):
   def log_message(self,*_):pass
   def do_POST(self):
    seen.append((self.path,self.rfile.read(int(self.headers['Content-Length'])),self.headers['anthropic-beta'],self.headers['x-api-key'],self.headers['Host']))
    self.send_response(200);self.send_header('Content-Type','text/event-stream');self.send_header('Content-Length',str(len(response)));self.end_headers();self.wfile.write(response)
  with tempfile.TemporaryDirectory() as directory:
   target=ThreadingHTTPServer(('127.0.0.1',0),Target);relay=SplitRelay(target.server_port,None,Path(directory),'unused',command_cap=0)
   threads=[threading.Thread(target=s.serve_forever,daemon=True) for s in [target,relay]]
   for t in threads:t.start()
   try:
    raw=b'{ "signature":"+/=\\u96ea", "native": [1, 2] }'
    connection=http.client.HTTPConnection('127.0.0.1',relay.server_port,timeout=5);connection.request('POST','/v1/messages?beta=true',raw,{'Content-Type':'application/json','anthropic-beta':'fixed','x-api-key':'private-capability'})
    reply=connection.getresponse();self.assertEqual(reply.status,200);self.assertEqual(reply.read(),response);connection.close()
    self.assertEqual(seen,[('/v1/messages?beta=true',raw,'fixed','private-capability','127.0.0.1:'+str(target.server_port))]);self.assertEqual(relay.model_rows[0]['body_sha256'],hashlib.sha256(raw).hexdigest())
    self.assertNotIn('private-capability',(Path(directory)/'relay-model.json').read_text())
    for path in ['/exec','/v1/responses']:
     connection=http.client.HTTPConnection('127.0.0.1',relay.server_port,timeout=5);connection.request('POST',path,b'{}',{'Content-Type':'application/json'});reply=connection.getresponse();self.assertEqual(reply.status,400);reply.read();connection.close()
    for extra in [{'Content-Type':'text/plain'},{'Content-Type':'application/json','Origin':'https://untrusted.invalid'}]:
     connection=http.client.HTTPConnection('127.0.0.1',relay.server_port,timeout=5);connection.request('POST','/v1/messages',b'{}',extra);reply=connection.getresponse();self.assertEqual(reply.status,400);reply.read();connection.close()
    self.assertEqual(len(seen),1)
   finally:
    for s in [relay,target]:s.shutdown();s.server_close()
    for t in threads:t.join(2)
class ResponsesRelay(unittest.TestCase):
 def test_explicit_responses_protocol_preserves_bytes_and_excludes_messages(self):
  seen=[]
  class Target(BaseHTTPRequestHandler):
   def log_message(self,*_):pass
   def do_POST(self):
    seen.append((self.path,self.rfile.read(int(self.headers['Content-Length']))))
    self.send_response(200);self.send_header('Content-Length','2');self.end_headers();self.wfile.write(b'{}')
  with tempfile.TemporaryDirectory() as directory:
   target=ThreadingHTTPServer(('127.0.0.1',0),Target)
   relay=SplitRelay(target.server_port,None,Path(directory),'unused',command_cap=0,model_protocol='responses')
   threads=[threading.Thread(target=s.serve_forever,daemon=True) for s in [target,relay]]
   for t in threads:t.start()
   try:
    raw=b'{ "model": "synthetic", "input": [] }'
    for path,expected in [('/v1/responses',200),('/v1/messages',400)]:
     connection=http.client.HTTPConnection('127.0.0.1',relay.server_port,timeout=5)
     connection.request('POST',path,raw,{'Content-Type':'application/json'})
     reply=connection.getresponse();self.assertEqual(reply.status,expected);reply.read();connection.close()
    self.assertEqual(seen,[('/v1/responses',raw)])
    self.assertEqual(relay.model_rows[0]['body_sha256'],hashlib.sha256(raw).hexdigest())
   finally:
    for server in [relay,target]:server.shutdown();server.server_close()
    for t in threads:t.join(2)
class HrnsJsonRelay(unittest.TestCase):
 def test_budget_and_full_completed_envelope_are_unpacked_without_attribute_loss(self):
  seen=[]
  value=dict(status='completed',model='synthetic',output=[dict(type='reasoning',id='native',summary=[],encrypted_content='opaque',future=dict(keep=True))],usage=dict(total_tokens=2))
  class Target(BaseHTTPRequestHandler):
   def log_message(self,*_):pass
   def do_POST(self):
    body=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
    seen.append((self.path,body,self.headers.get('Authorization')))
    if body=={'hrns_control':'budget_status'}:
     media='application/json';raw=b'{"hrns_control":"budget_status","requests_remaining":8}'
    elif body.get('bad'):
     media='text/event-stream';raw=b'data: {"type":"response.created"}\n\n'
    else:
     media='text/event-stream';raw=b'data: '+json.dumps(dict(type='response.completed',response=value)).encode()+b'\n\n'
    self.send_response(200);self.send_header('Content-Type',media);self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
  with tempfile.TemporaryDirectory() as directory:
   target=ThreadingHTTPServer(('127.0.0.1',0),Target)
   relay=SplitRelay(target.server_port,None,Path(directory),'unused',command_cap=0,model_protocol='hrns-responses',model_capability='synthetic-scoped-parent')
   threads=[threading.Thread(target=x.serve_forever,daemon=True) for x in [target,relay]]
   for thread in threads:thread.start()
   try:
    for body,expected,status in [(dict(hrns_control='budget_status'),dict(hrns_control='budget_status',requests_remaining=8),200),
                                (dict(model='synthetic'),value,200),(dict(bad=True),None,502)]:
     connection=http.client.HTTPConnection('127.0.0.1',relay.server_port,timeout=5)
     connection.request('POST','/native-responses',json.dumps(body).encode(),{'Content-Type':'application/json'})
     response=connection.getresponse();self.assertEqual(response.status,status);raw=response.read();connection.close()
     if expected is not None:self.assertEqual(json.loads(raw),expected)
    self.assertEqual(len(relay.budget_rows),1);self.assertEqual(len(relay.model_rows),2)
    self.assertEqual(relay.model_rows[-1]['disposition'],'invalid_completed_envelope')
    self.assertTrue(all(path=='/v1/responses' and auth=='Bearer synthetic-scoped-parent' for path,_,auth in seen))
    self.assertNotIn('synthetic-scoped-parent',(Path(directory)/'relay-model.json').read_text())
   finally:
    for server in [relay,target]:server.shutdown();server.server_close()
    for thread in threads:thread.join(2)

if __name__=='__main__':unittest.main()

class RelayDrain(unittest.TestCase):
 def test_active_upstream_handler_must_finish_before_drain_succeeds(self):
  started=threading.Event();release=threading.Event();replies=[]
  class Target(BaseHTTPRequestHandler):
   def log_message(self,*_):pass
   def do_POST(self):
    self.rfile.read(int(self.headers['Content-Length']));started.set();release.wait(3)
    self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length','2');self.end_headers();self.wfile.write(b'{}')
  with tempfile.TemporaryDirectory() as directory:
   target=ThreadingHTTPServer(('127.0.0.1',0),Target);relay=SplitRelay(target.server_port,None,Path(directory),'unused',model_protocol='responses')
   servers=[target,relay];threads=[threading.Thread(target=s.serve_forever,daemon=True) for s in servers]
   for thread in threads:thread.start()
   def request():
    connection=http.client.HTTPConnection('127.0.0.1',relay.server_port,timeout=5)
    try:
     connection.request('POST','/v1/responses',b'{}',{'Content-Type':'application/json'});response=connection.getresponse();replies.append((response.status,response.read()))
    finally:connection.close()
   worker=threading.Thread(target=request);worker.start()
   try:
    self.assertTrue(started.wait(2));self.assertFalse(relay.drain_active(0))
    release.set();worker.join(3);self.assertFalse(worker.is_alive());self.assertTrue(relay.drain_active(1));self.assertEqual(replies,[(200,b'{}')])
   finally:
    release.set();worker.join(3)
    for server in servers:server.shutdown();server.server_close()
    for thread in threads:thread.join(2)
