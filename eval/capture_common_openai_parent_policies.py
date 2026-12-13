"""Capture current Rust OpenAI grants with empty auth and zero model requests."""
import argparse,hashlib,json,os,signal,subprocess,tempfile,time
from pathlib import Path
from qualify_four_client_openai_cell import configuration


def capture(output,*,binary=None,model=None):
    if (binary is None)!=(model is None):raise ValueError('explicit binary and model must be paired')
    if binary is None:plan,_=configuration()
    else:plan=dict(mac_hrns=str(binary),model=model)
    output.mkdir(mode=0o700);binary=Path(plan['mac_hrns']).resolve()
    digest=hashlib.sha256(binary.read_bytes()).hexdigest();rows=[];policies={}
    for profile in ['strict','codex-common-mcp-v1']:
        record=output/profile;record.mkdir()
        with tempfile.TemporaryDirectory(prefix='hn-policy-',dir='/tmp') as tmp:
            root=Path(tmp);auth=root/'auth';auth.mkdir(mode=0o700);home=root/'home';home.mkdir(mode=0o700)
            run=root/'run'
            argv=[str(binary),'control','serve','--run-dir',str(run),'--auth-dir',str(auth),
                '--model',plan['model'],'--effort','low','--reasoning-summary','auto','--verbosity','low',
                '--max-requests','64','--max-tokens','2000000','--max-output-tokens','4096','--timeout','110']
            if profile!='strict':argv+=['--request-profile',profile]
            (record/'invocation.json').write_text(json.dumps(argv,indent=2)+'\n')
            process=None;forced=False;ready=False;budget=None
            with (record/'stdout').open('xb') as stdout,(record/'stderr').open('xb') as stderr:
                try:
                    process=subprocess.Popen(argv,env=dict(PATH=os.defpath,HOME=str(home)),stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr,start_new_session=True)
                    deadline=time.monotonic()+8
                    while time.monotonic()<deadline and process.poll() is None:
                        if (run/'inference.sock').exists() and (run/'budget.json').exists():ready=True;break
                        time.sleep(.02)
                    if ready:
                        budget=json.loads((run/'budget.json').read_text())
                        (record/'budget.json').write_text(json.dumps(budget,indent=2)+'\n')
                finally:
                    if process is not None and process.poll() is None:
                        process.send_signal(signal.SIGTERM)
                        try:process.wait(timeout=5)
                        except subprocess.TimeoutExpired:os.killpg(process.pid,signal.SIGKILL);process.wait(timeout=3);forced=True
            request_files=list(run.glob('request-*.json')) if run.exists() else []
            auth_empty=not list(auth.iterdir())
            socket_absent=not (run/'inference.sock').exists()
            passed=(ready and budget.get('requests')==0 and budget.get('tokens')==0 and not request_files
                and auth_empty and process.returncode==0 and not forced and socket_absent)
            row=dict(profile=profile,passed=passed,requests=budget.get('requests') if budget else None,
                empty_auth_preserved=auth_empty,exit_code=process.returncode,forced_kill=forced,socket_absent=socket_absent)
            rows.append(row)
            if passed:policies[profile]=budget['policy']
            if not passed:break
    unchanged=hashlib.sha256(binary.read_bytes()).hexdigest()==digest
    if len(policies)==2:
        mapped={client:policies['codex-common-mcp-v1' if client=='codex' else 'strict'] for client in ['hrns','pi','opencode','codex']}
        (output/'parent-policies.json').write_text(json.dumps(mapped,indent=2)+'\n')
    report=dict(qualified=len(rows)==2 and all(r['passed'] for r in rows) and unchanged,rows=rows,binary_sha256=digest,
        binary_unchanged=unchanged,external_model_requests=0,scope='empty-auth grant construction and graceful lifecycle only; no auth/provider compatibility or settled task')
    (output/'result.json').write_text(json.dumps(report,indent=2)+'\n');return report['qualified']

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--binary',type=Path);parser.add_argument('--model');args=parser.parse_args()
    raise SystemExit(not capture(args.output.resolve(),binary=args.binary,model=args.model))
