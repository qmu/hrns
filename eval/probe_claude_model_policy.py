"""Pinned actual Claude Code native Messages policy capture; synthetic provider only."""
import argparse,hashlib,json,subprocess,threading,time
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from container_worker import Docker,Workspace
from probe_linux_claude import Frontend,close_workspace,ROOT
from probe_missing_harnesses import claude_stream
from probe_claude_common_commands import MARKER

def object_absent(result,kind,name):
 if type(result.returncode) is not int or result.returncode!=1 or not isinstance(result.stdout,bytes) or not isinstance(result.stderr,bytes) or result.stdout.strip()!=b'[]':return False
 ident=name.encode();messages={
  'container':b'error response from daemon: no such container: '+ident,
  'network':b'error response from daemon: network '+ident+b' not found',
  'volume':b'error response from daemon: get '+ident+b': no such volume'}
 raw=result.stderr.strip();prefix=b'error response from daemon: '
 if kind not in messages or len(raw)>4096:return False
 if raw.lower()==messages[kind]:return True
 if not raw.lower().startswith(prefix):return False
 def unique(pairs):
  value=dict(pairs)
  if len(value)!=len(pairs):raise ValueError('duplicate Docker error field')
  return value
 try:value=json.loads(raw[len(prefix):],object_pairs_hook=unique)
 except (ValueError,UnicodeError):return False
 if not (isinstance(value,dict) and set(value)=={'message'} and isinstance(value['message'],str)):return False
 try:canonical=prefix+value['message'].encode().lower()
 except UnicodeError:return False
 return canonical==messages[kind]

class Handler(BaseHTTPRequestHandler):
 def log_message(self,*_):pass
 def do_POST(self):
  length=self.headers.get('Content-Length','')
  if not length.isdigit() or not 0<int(length)<=2*1024*1024:self.send_error(413);return
  raw=self.rfile.read(int(length))
  try:body=json.loads(raw)
  except (ValueError,UnicodeError):self.send_error(400);return
  with self.server.lock:
   index=len(self.server.rows)+1
   headers={k:self.headers.get_all(k) for k in ['anthropic-version','anthropic-beta','content-type'] if self.headers.get_all(k)}
   row=dict(path=self.path,headers=headers,header_names=sorted(self.headers.keys()),body=body,raw_sha256=hashlib.sha256(raw).hexdigest());self.server.rows.append(row)
   (self.server.output/f'wire-{index}.json').write_bytes(raw)
   good=(index==1 and self.path.split('?',1)[0]=='/v1/messages' and body.get('model')=='claude-sonnet-4-6' and body.get('max_tokens')==4096 and body.get('stream') is True and body.get('output_config',{}).get('effort')=='high' and body.get('thinking',{}).get('type')==self.server.mode)
   data=claude_stream('claude-sonnet-4-6',dict(type='text',text=MARKER)) if good else b'{"error":"frozen native policy differs"}'
   self.send_response(200 if good else 400);self.send_header('Content-Type','text/event-stream' if good else 'application/json');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)

def run_cell(output,mode,plan):
 output.mkdir();fixture=ThreadingHTTPServer(('127.0.0.1',0),Handler);fixture.rows=[];fixture.lock=threading.Lock();fixture.output=output;fixture.mode=mode
 thread=threading.Thread(target=fixture.serve_forever,daemon=True);thread.start();workspace=native=None
 report=dict(status='inconclusive',mode=mode,external_model_requests=0)
 try:
  private=output/'private';private.mkdir(mode=0o700);workspace=Workspace(Docker(plan['docker']),plan['helper_image'],private,mib=32,inodes=4096)
  source=output/'seed';source.mkdir();(source/'README.md').write_text('Native model policy capture.\n');workspace.seed(source)
  native=Frontend(plan,dict(frontend='claude',candidate_memory_mib=1024,candidate_pids=128,allowed_tools=['read'],max_turns=2,model='claude-sonnet-4-6',effort='high',max_output_tokens=4096,thinking=mode),workspace,output,time.monotonic()+60,prompt='Return the fixed local control marker. Do not call tools.')
  report['objects']=[('container',n) for n in [native.candidate,native.relay,native.observer.name,workspace.anchor]]+[('network',native.network),('volume',workspace.name)]
  native.start_route(fixture.server_port);report['candidate']=native.run('synthetic-local-only')
  assert report['candidate']['candidate_exit_code']==0 and report['candidate']['events']['completed']
  assert len(fixture.rows)==1
  body=fixture.rows[0]['body'];headers=fixture.rows[0]['headers']
  assert headers.get('anthropic-version')==['2023-06-01'] and headers.get('anthropic-beta')
  tools={t.get('name') for t in body.get('tools',[])};assert 'mcp__hrns_eval__read' in tools and not {'Read','Write','Bash'}&tools
  report.update(status='qualified',model=body['model'],effort=body['output_config']['effort'],max_output_tokens=body['max_tokens'],thinking=body['thinking'],message_fields=[list(m) for m in body['messages']],top_level_fields=list(body),tool_names=sorted(tools))
 except Exception as error:report.update(error_type=type(error).__name__,reason=str(error)[:300])
 finally:
  if native:report['native_cleanup_confirmed']=native.close()
  if workspace:close_workspace(workspace,report)
  fixture.shutdown();fixture.server_close();thread.join(3);report['fixture_stopped']=not thread.is_alive()
  (output/'requests.json').write_text(json.dumps(fixture.rows,indent=2)+'\n')
  absent=[]
  for kind,name in report.get('objects',[]):
   result=subprocess.run([plan['docker'],kind,'inspect',name],capture_output=True,timeout=10)
   absent.append(dict(kind=kind,name=name,absent=object_absent(result,kind,name)))
  report['absence']=absent
  if not (report.get('native_cleanup_confirmed') and report.get('workspace_cleanup_confirmed') and report['fixture_stopped'] and absent and all(r['absent'] for r in absent)):report['status']='inconclusive'
  (output/'result.json').write_text(json.dumps(report,indent=2)+'\n')
 return report

if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',required=True,type=Path);args=parser.parse_args();output=args.output.resolve();output.mkdir(mode=0o700)
 (output/'driver.py').write_bytes(Path(__file__).read_bytes())
 plan=json.loads((ROOT/'eval/evidence/coding-catalog-ab-v2-20261113/plan.json').read_text());artifact=json.loads((ROOT/'eval/evidence/claude-linux-artifact-20261113/artifact.json').read_text());tool=json.loads((ROOT/'eval/evidence/feedback-review-linux-build-20261113/build.json').read_text());plan.update(claude=artifact['path'],hrns=tool['binary'])
 assert hashlib.sha256(Path(plan['claude']).read_bytes()).hexdigest()==artifact['sha256']
 assert hashlib.sha256(Path(plan['hrns']).read_bytes()).hexdigest()==tool['binary_sha256']
 (output/'runtime.json').write_text(json.dumps(dict(claude=artifact,hrns=tool,helper_image=plan['helper_image']),indent=2)+'\n')
 rows=[]
 for mode in ['disabled','adaptive']:
  row=run_cell(output/mode,mode,plan);rows.append(row);print(mode,row['status'],row.get('error_type'),flush=True)
  (output/'result.json').write_text(json.dumps(dict(rows=rows,external_model_requests=0),indent=2)+'\n')
 raise SystemExit(any(r['status']!='qualified' for r in rows))
