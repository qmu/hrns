"""One registered native provider handshake; credentials stay in hrns-control."""
import argparse,copy,hashlib,json,os,select,signal,subprocess,tempfile
from pathlib import Path
from sustained_goal.native_upstream import NativeSocket,NativeError
ROOT=Path(__file__).resolve().parents[1]

def run(plan_path,output,empty_auth=False):
 plan=json.loads(plan_path.read_text());binary=ROOT/plan['binary']
 if hashlib.sha256(binary.read_bytes()).hexdigest()!=plan['binary_sha256']:raise ValueError('binary drift')
 if hashlib.sha256(Path(__file__).read_bytes()).hexdigest()!=plan['driver_sha256']:raise ValueError('driver drift')
 output.mkdir(mode=0o700);(output/'driver.py').write_bytes(Path(__file__).read_bytes());(output/'plan.json').write_bytes(plan_path.read_bytes())
 report=dict(status='inconclusive',empty_auth=empty_auth,requests_sent=0,generated=0,signature_blocks=0,known_usage=True)
 with tempfile.TemporaryDirectory(prefix='hn-live-',dir='/tmp') as temporary:
  private=Path(temporary);run=private/'controller'
  command=[str(binary),'serve','--run-dir',str(run),'--model',plan['model'],'--effort',plan['effort'],
    '--anthropic-thinking',plan['thinking'],'--max-requests','2','--max-tokens',str(plan['soft_token_threshold']),
    '--max-output-tokens',str(plan['max_output_tokens']),'--timeout','60']
  if empty_auth:
   auth=private/'empty-auth';auth.mkdir(mode=0o700);command+=['--auth-dir',str(auth)]
  (output/'invocation.json').write_text(json.dumps(command,indent=2)+'\n')
  with (output/'controller.stderr').open('wb') as err:
   process=subprocess.Popen(command,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=err,start_new_session=True,
      env=dict(PATH='',HOME=str(Path.home())))
   try:
    if not select.select([process.stdout],[],[],8)[0] or process.stdout.readline()!=b'Native inference broker ready\n':raise ValueError('startup')
    body=copy.deepcopy(plan['request']);transport=NativeSocket(run/'inference.sock',70)
    usages=[]
    for turn in range(2):
     if len(json.dumps(body).encode())>plan['max_request_json_bytes']:raise ValueError('payload bound')
     (output/f'request-{turn}.json').write_text(json.dumps(body,indent=2)+'\n')
     report['requests_sent']+=1
     response=transport.complete(body)
     (output/f'response-{turn}.json').write_text(json.dumps(response,ensure_ascii=False,indent=2)+'\n')
     report['generated']+=1
     usage=response.get('usage',{});usages.append(usage)
     if not all(type(usage.get(k)) is int for k in ['input_tokens','output_tokens','total_tokens']):
      report['known_usage']=False;raise ValueError('unknown usage; no continuation')
     if usage['input_tokens']+usage['output_tokens']!=usage['total_tokens']:raise ValueError('inconsistent usage')
     if sum(u['total_tokens'] for u in usages)>plan['soft_token_threshold']:raise ValueError('observed threshold exceeded')
     blocks=[i.get('_hrns_anthropic_block',{}).get('block',{}) for i in response['output']]
     report['signature_blocks']+=sum(b.get('type')=='thinking' and bool(b.get('signature')) for b in blocks)
     if turn==0:
      report['first_has_signature']=any(b.get('type')=='thinking' and bool(b.get('signature')) for b in blocks)
      calls=[i for i in response['output'] if i.get('type')=='function_call']
      if len(calls)!=1 or calls[0].get('name')!='read_probe' or json.loads(calls[0]['arguments'])!={}:raise ValueError('tool contract')
      body['input'].extend(response['output']);body['input'].append(dict(type='function_call_output',call_id=calls[0]['call_id'],output=plan['tool_result']))
     else:
      report['terminal_text']='\n'.join(b.get('text','') for b in blocks if b.get('type')=='text')
      report['terminal_matches']=report['terminal_text'].strip()==plan['expected_answer']
      report['second_has_no_tool']=not any(i.get('type')=='function_call' for i in response['output'])
    report['usage']=usages
    report['status']='qualified' if report.get('first_has_signature') and report.get('terminal_matches') and report.get('second_has_no_tool') else 'unexercised_or_rejected'
   except NativeError as error:report['error_kind']=error.kind
   except Exception as error:report['error_type']=type(error).__name__
   finally:
    process.send_signal(signal.SIGTERM)
    try:process.wait(timeout=8)
    except subprocess.TimeoutExpired:os.killpg(process.pid,signal.SIGKILL);process.wait(timeout=3)
    process.stdout.close();report['controller_exit']=process.returncode
    report['socket_removed']=not (run/'inference.sock').exists()
    for file in run.glob('*.json'):(output/('controller-'+file.name)).write_bytes(file.read_bytes())
    report['budget_absent']=not (run/'budget.json').exists()
    report['attempts_absent']=not list(run.glob('request-*.json'))
 report['binary_unchanged']=hashlib.sha256(binary.read_bytes()).hexdigest()==plan['binary_sha256']
 if not report['socket_removed'] or not report['binary_unchanged'] or report['controller_exit']!=0:report['status']='inconclusive'
 (output/'result.json').write_text(json.dumps(report,indent=2)+'\n')
 return report

if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--plan',type=Path,required=True);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--empty-auth',action='store_true');args=parser.parse_args()
 result=run(args.plan,args.output,args.empty_auth);print(json.dumps(result));raise SystemExit(result['status']!='qualified' and not (args.empty_auth and result.get('error_kind')=='auth' and result['budget_absent'] and result['attempts_absent']))
