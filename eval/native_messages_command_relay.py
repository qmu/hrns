"""Evaluation-only bounded split relay: untouched Messages bytes, existing common commands.
Never loads vendor credentials. The explicit hrns branch unpacks validated Responses SSE into JSON.
"""
import hashlib,http.client,json,threading,time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from probe_linux_filetools import delegated_command
LIMIT=1048576
class Handler(BaseHTTPRequestHandler):
 def log_message(self,*_):pass
 def do_POST(self):
  names=[k.lower() for k,v in self.headers.raw_items()]
  media=(self.headers.get('Content-Type') or '').split(';',1)[0].strip()
  if len(names)!=len(set(names)) or self.headers.get('Origin') or self.headers.get('Host')!='127.0.0.1:'+str(self.server.server_port) or media!='application/json':
   self.send_error(400);return
  length=self.headers.get('Content-Length','')
  if not length.isdigit() or not 0<int(length)<=LIMIT or self.headers.get('Transfer-Encoding') or self.headers.get('Content-Encoding'):
   self.send_error(400);return
  raw=self.rfile.read(int(length))
  if len(raw)!=int(length):self.send_error(400);return
  try:
   if self.path=='/exec':
    body=json.loads(raw)
    status,data=delegated_command(self.server,body);media='application/json'
   elif self.path in self.server.model_paths:
    headers={k:v for k,v in self.headers.raw_items() if k.lower() not in ['host','connection']}
    headers['Host']='127.0.0.1:'+str(self.server.model_port);headers['Connection']='close'
    target=self.path
    if self.server.model_protocol=='hrns-responses':
     target='/v1/responses';headers['Authorization']='Bearer '+self.server.model_capability
    connection=http.client.HTTPConnection('127.0.0.1',self.server.model_port,timeout=self.server.model_timeout)
    try:
     connection.request('POST',target,body=raw,headers=headers)
     response=connection.getresponse();status=response.status;media=response.getheader('Content-Type','application/json')
     if response.getheader('Content-Encoding') not in [None,'identity']:raise ValueError('unsupported response encoding')
     data=response.read(LIMIT+1)
     if len(data)>LIMIT:raise ValueError('response bound')
    finally:connection.close()
    upstream_sha=hashlib.sha256(data).hexdigest()
    if self.server.model_protocol=='hrns-responses' and status==200 and 'event-stream' in media:
     from delivery import completed
     try:data=json.dumps(completed(data)).encode();media='application/json'
     except Exception:
      with self.server.model_lock:
       self.server.model_rows.append(dict(path=self.path,target=target,status=status,delivery_status=502,disposition='invalid_completed_envelope',body_bytes=len(raw),body_sha256=hashlib.sha256(raw).hexdigest(),upstream_response_sha256=upstream_sha))
       (self.server.records/'relay-model.json').write_text(json.dumps(self.server.model_rows,indent=2)+'\n')
      raise
    budget_query=self.server.model_protocol=='hrns-responses' and json.loads(raw)=={'hrns_control':'budget_status'}
    if budget_query:
     self.server.budget_rows.append(json.loads(data))
     (self.server.records/'relay-budgets.json').write_text(json.dumps(self.server.budget_rows,indent=2)+'\n')
    else:
     with self.server.model_lock:
      row=dict(path=self.path,target=target,upstream_response_sha256=upstream_sha,response_encoding='native_responses_json' if self.server.model_protocol=='hrns-responses' else 'passthrough',body_bytes=len(raw),body_sha256=hashlib.sha256(raw).hexdigest(),status=status,response_bytes=len(data),response_sha256=hashlib.sha256(data).hexdigest())
      from frame_task_v1.quota import parsed_input_identity
      try:
       row['parsed_input_sha256']=parsed_input_identity(raw);row['parsed_input_encoding']='serde_json_compact_v1'
      except (ValueError,UnicodeError,TypeError):pass # Unsupported identity cannot prove a refusal.
      self.server.model_rows.append(row)
      (self.server.records/'relay-model.json').write_text(json.dumps(self.server.model_rows,indent=2)+'\n')
   else:self.send_error(400);return
  except Exception:
   self.send_response(502);self.send_header('Content-Length','0');self.end_headers();return
  self.send_response(status);self.send_header('Content-Type',media);self.send_header('Content-Length',str(len(data)));self.send_header('Connection','close');self.end_headers()
  try:self.wfile.write(data)
  except (BrokenPipeError,ConnectionResetError):pass
class SplitRelay(ThreadingHTTPServer):
 daemon_threads=True
 def __init__(self,model_port,backend,records,command_image,*,command_cap=4,model_timeout=50,model_protocol="messages",model_capability=None):
  if model_protocol not in ("messages","responses","hrns-responses"):raise ValueError("explicit relay protocol required")
  if model_protocol=="hrns-responses" and not model_capability:raise ValueError("explicit scoped parent capability required")
  self.active_condition=threading.Condition();self.active_requests=0
  self.model_protocol=model_protocol;self.model_capability=model_capability;self.budget_rows=[]
  self.model_paths=("/v1/messages","/v1/messages?beta=true") if model_protocol=="messages" else (("/native-responses",) if model_protocol=="hrns-responses" else ("/v1/responses",))
  self.model_port=model_port;self.model_timeout=model_timeout;self.backend=backend;self.records=records;self.command_image=command_image
  self.command_cap=command_cap;self.command_wall=20;self.bind_tested_source=True;self.commands=[];self.lock=threading.Lock();self.model_lock=threading.Lock();self.model_rows=[]
  super().__init__(('127.0.0.1',0),Handler)

 def process_request(self,request,address):
  with self.active_condition:self.active_requests+=1
  try:super().process_request(request,address)
  except BaseException:
   with self.active_condition:self.active_requests-=1;self.active_condition.notify_all()
   raise
 def process_request_thread(self,request,address):
  try:super().process_request_thread(request,address)
  finally:
   with self.active_condition:self.active_requests-=1;self.active_condition.notify_all()
 def drain_active(self,seconds):
  deadline=time.monotonic()+seconds
  with self.active_condition:
   while self.active_requests:
    remaining=deadline-time.monotonic()
    if remaining<=0:return False
    self.active_condition.wait(remaining)
  return True
