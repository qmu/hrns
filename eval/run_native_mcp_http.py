"""Single preregistered native HTTP / real model / OpenCode / native MCP run."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import select
import subprocess
import sys
import tempfile
import time
from native_client_config import environment_for, setup
from opencode_server import private_server
from opencode_turns import Turns
from receipt_io import read_receipt

ROOT=Path(__file__).resolve().parents[1]
def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--preflight',action='store_true')
    args=parser.parse_args();plan=json.loads(args.plan.read_text())
    for name,sha in plan['source_sha256'].items():
        if digest(ROOT/name)!=sha:parser.error('frozen source changed: '+name)
    for name in ['binary','opencode']:
        if digest(plan[name])!=plan[name+'_sha256']:parser.error('frozen binary changed: '+name)
    if not args.preflight:
        relative=args.plan.resolve().relative_to(ROOT)
        if subprocess.check_output(['git','show','@{upstream}:'+str(relative)],cwd=ROOT)!=args.plan.read_bytes():parser.error('plan must match upstream')
    output=ROOT/(plan['preflight_evidence'] if args.preflight else plan['evidence'])
    with output.open('x') as stream:json.dump(dict(status='running'),stream)
    base=Path(tempfile.mkdtemp(prefix='hmh-live-',dir='/tmp')).resolve();base.chmod(0o700)
    started=time.monotonic();report=dict(status='failed',passed=False,preflight=args.preflight,protected_directory=str(base),plan_sha256=digest(args.plan),limitations=plan['limitations'])
    gateway=None;log=None
    try:
        if args.preflight:
            env=dict(os.environ,HRNS_OPENCODE_BINARY=plan['opencode'],HRNS_TEST_BINARY=plan['binary'],HRNS_MCP_TEST_EVENTS='native')
            result=subprocess.run([sys.executable,'-m','unittest','discover','-s','eval','-p','test_native_mcp_opencode.py'],cwd=ROOT,env=env,capture_output=True,timeout=60)
            (base/'preflight.stdout').write_bytes(result.stdout);(base/'preflight.stderr').write_bytes(result.stderr)
            report.update(passed=result.returncode==0,fixture_exit=result.returncode)
        else:
            root=base/'workspace';root.mkdir(mode=0o700)
            client=base/'client';client.mkdir(mode=0o700)
            (root/plan['input_file']).write_text(plan['input'])
            policy=base/'tools.json';policy.write_text('{}');policy.chmod(0o600)
            run=base/'gateway';log=(base/'gateway.stderr').open('wb')
            parent_env={name:os.environ[name] for name in ['HOME','LANG','LC_ALL'] if name in os.environ};parent_env.update(PATH='',TMPDIR=str(base))
            gateway=subprocess.Popen([plan['binary'],'control','gateway','--run-dir',str(run),'--model',plan['model'],
                '--request-profile','opencode-mcp-v2','--effort','low','--max-requests',str(plan['max_requests']),
                '--max-tokens',str(plan['token_threshold']),'--timeout',str(plan['request_timeout'])],
                stdout=subprocess.PIPE,stderr=log,stdin=subprocess.DEVNULL,env=parent_env)
            if not select.select([gateway.stdout],[],[],10)[0] or gateway.stdout.readline()!=b'Private native gateway ready\n':raise RuntimeError('native gateway startup failed')
            access=read_receipt(run/'http-access.json')
            environment=environment_for(client,access['token'])
            command,config=setup(Path(plan['opencode']),Path(plan['binary']),root,base,environment,access['base_url'],policy,plan['model'],plan['max_requests'],native_mcp=True)
            config['mcp']['servers']['hrns_eval']['command'].remove('--allow-exec')
            config['agents']['build']['permissions']=[dict(action='*',resource='*',effect='deny'),*[dict(action='hrns_eval_'+name,resource='*',effect='allow') for name in ['read','write']]]
            environment['OPENCODE_CONFIG_CONTENT']=json.dumps(config)
            with private_server(Path(plan['opencode']),root,environment,base) as (server,environment):
                command[2:2]=['--server',server]
                turns=Turns(command,Path(plan['opencode']),root,environment,base,server,started+plan['wall_seconds'],
                            initial_permissions=config['agents']['build']['permissions'])
                result=turns.invoke(plan['prompt'],0,max(1,started+plan['wall_seconds']-time.monotonic()))
            budget=read_receipt(run/'inference/budget.json')
            report['usage']={name:budget[name] for name in ['requests','tokens','estimated']}
            report['outcome']=result.get('outcome')
            audit=[json.loads(line) for line in (base/'mcp-audit.jsonl').read_text().splitlines()]
            attempts=[read_receipt(path) for path in (run/'inference').glob('request-*.json')]
            completions=[read_receipt(path) for path in (run/'inference').glob('completion-*.json')]
            checks=dict(client_completed=result.get('outcome')=='completed' and turns.last.get('completion_record_verified') is True,
                exact_artifact=(root/plan['output_file']).is_file() and (root/plan['output_file']).read_bytes()==plan['expected'].encode(),
                input_unchanged=(root/plan['input_file']).read_text()==plan['input'],
                native_mcp_command=config['mcp']['servers']['hrns_eval']['command'][:2]==[plan['binary'],'mcp'],
                no_command_authority='--allow-exec' not in config['mcp']['servers']['hrns_eval']['command'],
                tool_calls=sum(row.get('method')=='tools/call' for row in audit)>=3,
                mcp_stopped=bool(audit) and audit[-1].get('event')=='stopped',
                positive_registered_requests=0<budget['requests']<=plan['max_requests'],
                registered_policy=budget['policy']['model']==plan['model'] and budget['policy']['max_requests']==plan['max_requests'] and budget['policy']['max_tokens']==plan['token_threshold'] and budget['policy']['request_profile']=='opencode-mcp-v2',
                attempted_routes=len(attempts)==budget['requests'] and all(row['model']==plan['model'] and row['request_profile']=='opencode-mcp-v2' for row in attempts),
                completed_receipts=len(completions)==budget['requests'],
                no_tool_auth_store=not (client/'home/.local/share/hrns-control/auth').exists(),
                no_automatic_extra_broker=not list(base.glob('hrns-terminal-*')),
                wall_budget=time.monotonic()-started<=plan['wall_seconds'])
            report['checks']=checks;report['passed']=all(checks.values())
        report['sources_unchanged']=all(digest(ROOT/name)==sha for name,sha in plan['source_sha256'].items())
        report['passed']=report['passed'] and report['sources_unchanged']
        report['status']='passed' if report['passed'] else 'failed'
    except Exception as error:
        report['error_type']=type(error).__name__
    finally:
        if gateway is not None:
            gateway.terminate()
            try:gateway.wait(timeout=10)
            except subprocess.TimeoutExpired:gateway.kill();gateway.wait(timeout=5);report.update(passed=False,status='failed',forced_gateway_kill=True)
            if gateway.stdout is not None:gateway.stdout.close()
            if not args.preflight:
                report['gateway_capability_removed']=not (base/'gateway/http-access.json').exists()
                if not report['gateway_capability_removed']:report.update(passed=False,status='failed')
        if gateway is not None and 'usage' not in report:
            try:
                budget=read_receipt(base/'gateway/inference/budget.json')
                report['usage']={name:budget[name] for name in ['requests','tokens','estimated']}
            except (OSError,ValueError,KeyError):report['usage_unavailable']=True
        if log is not None:log.close()
        report['wall_seconds']=round(time.monotonic()-started,3)
        output.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report))
if __name__=='__main__':main()
