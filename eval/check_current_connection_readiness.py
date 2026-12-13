"""One registered native TUI request; no retries or credential serialization."""
import hashlib,json,os,select,time
from pathlib import Path
from test_native_terminal import Terminal

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'eval/evidence/current-connection-readiness-20261116'
HOME=Path.home()
auth=HOME/'.local/share/hrns-control/auth'
binary=ROOT/'target/debug/hrns'
expected='7af16b8fbc9c7007bf9f2e689913497438533ec615c8467b0c1146f6c1a2afae'
if hashlib.sha256(binary.read_bytes()).hexdigest()!=expected: raise SystemExit('candidate differs')
if (auth/'selected-connection.json').exists(): raise SystemExit('selection changed; no request')
with (OUT/'attempt.json').open('x') as f: json.dump({'attempted':True},f)
base=HOME/'Library/Caches/agent-worktrees/hrns/current-connection-readiness-20261116'
base.mkdir(parents=True,exist_ok=False,mode=0o700)
work=base/'work';work.mkdir(mode=0o700)
config=base/'config.json'
config.write_text(json.dumps(dict(model='gpt-6.1-sol',max_requests=1,max_total_tokens=2000000,max_output_tokens=512,http_timeout_secs=45)))
def paused():
 p=auth/'inference-pause.json'
 return json.loads(p.read_text()).get('paused') if p.exists() else False
result={'workspace':str(base),'binary_sha256':expected,'pause_before':paused(),'submitted':False}
t=None
try:
 t=Terminal(work,None,('--preset','full','--config',str(config),'--queue',str(base/'queue'),'--no-queue-autostart'),binary=binary,home=HOME,path=os.environ.get('PATH',''),temp_dir=base)
 t.wait('| C:')
 if (auth/'selected-connection.json').exists(): raise RuntimeError('selection changed')
 t.send('Reply exactly HRNS_CONNECTION_READY. Do not use tools.\r');result['submitted']=True
 deadline=time.monotonic()+75
 while time.monotonic()<deadline:
  if select.select([t.master],[],[],0.1)[0]:
   try:t.data+=os.read(t.master,65536)
   except OSError:break
  screen=t.screen()
  if '作業プロセスが終了' in screen:break
  if t.process.poll() is not None:break
 else:result['observation_timeout']=True
 result['response_marker_visible']='HRNS_CONNECTION_READY' in t.screen()
 # The prompt contains the marker, so visibility alone never establishes success.
except Exception as e:
 result['driver_error_type']=type(e).__name__
finally:
 if t is not None:t.close()
result['pause_after']=paused()
metrics=work/'.hrns/metrics.jsonl'
rows=[json.loads(s) for s in metrics.read_text().splitlines()] if metrics.exists() else []
result['metrics']=[{k:v for k,v in r.items() if k in ('input_tokens','output_tokens','wall_ms','estimated','halted')} for r in rows]
events=work/'.hrns/main.jsonl'
records=[json.loads(s) for s in events.read_text().splitlines()] if events.exists() else []
result['run_starts']=sum(r.get('type')=='run_start' for r in records)
result['event_types']=sorted({str(r.get('type')) for r in records})
result['status']='requires_private_settlement_review'
(OUT/'result.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result))
