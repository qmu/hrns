"""Registered one-attempt actual Full native-provider file loop."""
import argparse,difflib,hashlib,json,os,select,signal,subprocess,tempfile
from pathlib import Path
from baseline_probe import capture
ROOT=Path(__file__).resolve().parents[1]

def run(plan_path,output):
 plan=json.loads(plan_path.read_text());binaries={name:ROOT/name for name in plan['binary_sha256']}
 if any(hashlib.sha256(p.read_bytes()).hexdigest()!=plan['binary_sha256'][n] for n,p in binaries.items()):raise ValueError('binary drift')
 if hashlib.sha256(Path(__file__).read_bytes()).hexdigest()!=plan['driver_sha256']:raise ValueError('driver drift')
 output.mkdir(mode=0o700);(output/'driver.py').write_bytes(Path(__file__).read_bytes());(output/'plan.json').write_bytes(plan_path.read_bytes())
 cache=Path.home()/'Library/Caches/agent-worktrees/hrns';cache.mkdir(parents=True,exist_ok=True)
 report=dict(status='inconclusive',actual_credentials_read_by_driver=False);owned=[]
 with tempfile.TemporaryDirectory(prefix='native-live-full-',dir=cache) as work,tempfile.TemporaryDirectory(prefix='hn-full-',dir='/tmp') as private:
  root=Path(work);parent=Path(private);home=parent/'home';home.mkdir(mode=0o700);(root/'README.md').write_text(plan['seed'])
  run=parent/'controller';command=[str(ROOT/'target/debug/hrns-control'),'serve','--run-dir',str(run),'--model',plan['model'],
   '--effort',plan['effort'],'--anthropic-thinking','adaptive','--max-requests',str(plan['max_requests']),
   '--max-tokens',str(plan['soft_token_threshold']),'--max-output-tokens',str(plan['max_output_tokens']),'--timeout','60']
  (output/'controller-invocation.json').write_text(json.dumps(command,indent=2)+'\n')
  with (output/'controller.stderr').open('wb') as err:
   controller=subprocess.Popen(command,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=err,start_new_session=True,env=dict(PATH='',HOME=str(Path.home())))
   try:
    if not select.select([controller.stdout],[],[],8)[0] or controller.stdout.readline()!=b'Native inference broker ready\n':raise ValueError('startup')
    config=dict(model=plan['model'],model_options=dict(reasoning_effort=plan['effort']),broker_socket=str(run/'inference.sock'),
      max_requests=plan['max_requests'],max_total_tokens=plan['soft_token_threshold'],context_bytes=131072,max_output_tokens=plan['max_output_tokens'])
    path=parent/'config.json';path.write_text(json.dumps(config));(output/'config.json').write_text(json.dumps(config,indent=2)+'\n')
    command=[str(ROOT/'target/debug/hrns'),'--root',str(root),'--preset','full','--config',str(path),'--session','live-full','--json','-p',plan['prompt']]
    (output/'candidate-invocation.json').write_text(json.dumps(command,indent=2)+'\n')
    result=capture(command,root,dict(PATH='/usr/bin:/bin',HOME=str(home),LANG='en_US.UTF-8',TERM='dumb'),plan['wall_seconds'],output_limit=2*1024*1024,process_started=owned.append)
    (output/'candidate.stdout').write_bytes(result.stdout);(output/'candidate.stderr').write_bytes(result.stderr);report['candidate_exit']=result.returncode
   except Exception as error:
    report['error_type']=type(error).__name__
    for name,attr in [('candidate.stdout','output'),('candidate.stderr','stderr')]:
     if not (output/name).exists():(output/name).write_bytes(getattr(error,attr,None) or b'')
   finally:
    controller.send_signal(signal.SIGTERM)
    try:controller.wait(timeout=8)
    except subprocess.TimeoutExpired:os.killpg(controller.pid,signal.SIGKILL);controller.wait(timeout=3)
    controller.stdout.close();report['controller_exit']=controller.returncode;report['socket_removed']=not (run/'inference.sock').exists()
    for file in run.glob('*.json'):(output/('controller-'+file.name)).write_bytes(file.read_bytes())
    final=(root/'README.md').read_text();(output/'README.final.txt').write_text(final)
    (output/'candidate.patch').write_text(''.join(difflib.unified_diff(plan['seed'].splitlines(True),final.splitlines(True),fromfile='a/README.md',tofile='b/README.md')))
    report['artifact_matches']=final==plan['expected']
    state=root/'.hrns/live-full.json'
    if state.exists():
     (output/'candidate-state.json').write_bytes(state.read_bytes());saved=json.loads(state.read_bytes());report['last_outcome']=saved.get('last_outcome')
     report['terminal_answer']=saved.get('completed') is True and saved.get('last_outcome',{}).get('status') in ['answered','completed']
     calls=[c for m in saved['messages'] for c in m.get('tool_calls',[])]
     report['calls']=[c['function']['name'] for c in calls]
     blocks=[i.get('_hrns_anthropic_block',{}).get('block',{}) for m in saved['messages'] for i in m.get('_hrns_responses_output',[])]
     report['signature_blocks']=sum(b.get('type')=='thinking' and bool(b.get('signature')) for b in blocks)
     selected=[c for c in calls if c['function']['name'] in ['read','write'] and json.loads(c['function']['arguments']).get('path')=='README.md']
     report['file_tool_order']=[c['function']['name'] for c in selected]
    budget=run/'budget.json'
    if budget.exists():report['budget']=json.loads(budget.read_text())
    report['groups_absent']=True
    for pid in [controller.pid]+[p.pid for p in owned]:
     try:os.killpg(pid,0);report['groups_absent']=False
     except ProcessLookupError:pass
 report['binary_unchanged']=all(hashlib.sha256(p.read_bytes()).hexdigest()==plan['binary_sha256'][n] for n,p in binaries.items())
 if (report.get('candidate_exit')==0 and report['artifact_matches'] and report.get('terminal_answer') and report.get('signature_blocks',0)>=2
     and report.get('file_tool_order')==['read','write','read'] and report.get('budget',{}).get('estimated') is False
     and report['groups_absent'] and report['socket_removed'] and report['controller_exit']==0 and report['binary_unchanged']):report['status']='qualified'
 (output/'result.json').write_text(json.dumps(report,indent=2)+'\n');return report

if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--plan',type=Path,required=True);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
 result=run(args.plan,args.output);print(json.dumps(result));raise SystemExit(result['status']!='qualified')
