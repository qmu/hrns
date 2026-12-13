"""Actual parent, synthetic Anthropic-only auth: OpenAI must stop before API ticket."""
import argparse,hashlib,json,os,select,signal,subprocess,tempfile
from pathlib import Path
from sustained_goal.native_upstream import NativeSocket,NativeError
ROOT=Path(__file__).resolve().parents[1]
def run(output):
 output.mkdir(mode=0o700);(output/'driver.py').write_bytes(Path(__file__).read_bytes());binary=ROOT/'target/debug/hrns-control';sha=hashlib.sha256(binary.read_bytes()).hexdigest();report=dict(external_model_requests=0,actual_credentials_read=False)
 with tempfile.TemporaryDirectory(prefix='hn-auth-',dir='/tmp') as temporary:
  base=Path(temporary);auth=base/'auth';auth.mkdir(mode=0o700);file=auth/'anthropic.json';file.write_text(json.dumps(dict(api_key='synthetic-anthropic-route-only')));file.chmod(0o600);before=file.read_bytes();directory=base/'controller'
  command=[str(binary),'serve','--auth-dir',str(auth),'--run-dir',str(directory),'--model','gpt-fixture','--effort','low','--verbosity','low','--max-requests','1','--max-tokens','10000','--timeout','2']
  (output/'invocation.json').write_text(json.dumps(command,indent=2)+'\n')
  with (output/'stderr').open('wb') as err:
   process=subprocess.Popen(command,env=dict(PATH='',HOME=str(base)),stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=err,start_new_session=True)
   try:
    assert select.select([process.stdout],[],[],8)[0] and process.stdout.readline()==b'Native inference broker ready\n'
    body=dict(model='gpt-fixture',input=[dict(role='user',content='Reply briefly.')],tools=[],reasoning=dict(effort='low'),text=dict(verbosity='low'),store=False,stream=True,include=['reasoning.encrypted_content'],max_output_tokens=32)
    try:NativeSocket(directory/'inference.sock',10).complete(body);report['result']='unexpected_success'
    except NativeError as error:report['result']=error.kind
   except Exception as error:report['error_type']=type(error).__name__
   finally:
    process.send_signal(signal.SIGTERM)
    try:process.wait(timeout=8)
    except subprocess.TimeoutExpired:os.killpg(process.pid,signal.SIGKILL);process.wait(timeout=3)
    process.stdout.close();report.update(exit_code=process.returncode,socket_removed=not (directory/'inference.sock').exists(),attempts_absent=not list(directory.glob('request-*.json')),synthetic_key_unchanged=file.read_bytes()==before,openai_account_absent=not (auth/'account.json').exists())
    for path in directory.glob('*.json'):(output/('controller-'+path.name)).write_bytes(path.read_bytes())
    report['group_absent']=False
    try:os.killpg(process.pid,0)
    except ProcessLookupError:report['group_absent']=True
 report['binary_unchanged']=hashlib.sha256(binary.read_bytes()).hexdigest()==sha;report['binary_sha256']=sha
 report['status']='qualified' if report.get('result')=='auth' and report['exit_code']==0 and all(report[k] for k in ['socket_removed','attempts_absent','synthetic_key_unchanged','openai_account_absent','group_absent','binary_unchanged']) else 'inconclusive'
 (output/'result.json').write_text(json.dumps(report,indent=2)+'\n');return report
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args();r=run(a.output.resolve());print(json.dumps(r));raise SystemExit(r['status']!='qualified')
