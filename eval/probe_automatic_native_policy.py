"""Ordinary Full TUI auto-broker policy with empty private auth; no inference."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from test_native_terminal import BIN, Terminal
from sustained_goal.native_upstream import NativeSocket


def run(output):
    output.mkdir(mode=0o700);(output/'driver.py').write_bytes(Path(__file__).read_bytes());rows=[]
    for mode in ['adaptive','disabled']:
        destination=output/mode;destination.mkdir();record=dict(mode=mode,status='inconclusive',external_model_requests=0)
        terminal=None
        with tempfile.TemporaryDirectory(prefix='hp-',dir='/tmp') as temporary:
            base=Path(temporary);root=base/'work';root.mkdir();auth=base/'.local/share/hrns-control/auth';auth.mkdir(parents=True,mode=0o700)
            config=base/'parent.json';config.write_text(json.dumps(dict(model='claude-sonnet-4-6',
                model_options=dict(reasoning_effort='high'),max_requests=3,max_total_tokens=500000,
                max_output_tokens=2048,context_bytes=65536,broker_anthropic_thinking=mode,broker_input_token_bound=200000)))
            (destination/'config.json').write_bytes(config.read_bytes())
            try:
                terminal=Terminal(root,None,home=base,temp_dir=base,extra_args=['--config',str(config)])
                terminal.wait('| C:');terminal.send('Read the fan tool guide.\r');terminal.wait_wrapped('no fallback',seconds=15);terminal.settle()
                (destination/'screen.txt').write_text(terminal.screen())
                workers=list(base.glob('hrns-terminal-*/worker.json'));assert len(workers)==1
                worker=json.loads(workers[0].read_text());assert worker['broker_anthropic_thinking']==mode and worker['broker_input_token_bound']==200000
                (destination/'worker.json').write_bytes(workers[0].read_bytes());socket=Path(worker['broker_socket'])
                budget=NativeSocket(socket,5).complete(dict(hrns_control='budget_status'))
                assert budget['registered_input_token_bound']==200000 and budget['requests_remaining']==3 and budget['estimated_total_tokens'] is False
                (destination/'budget-status.json').write_text(json.dumps(budget,indent=2))
                processes=subprocess.check_output(['ps','-axo','pid=,command='],text=True)
                controller=next(line.strip() for line in processes.splitlines() if 'control serve' in line and '--run-dir '+str(socket.parent) in line)
                assert '--anthropic-thinking '+mode in controller and '--input-token-bound 200000' in controller and '--models' not in controller
                record['controller_command']=controller
                attempts=list(base.rglob('request-*.json'));assert not attempts
                record.update(status='qualified',requests_remaining=3,attempt_receipts_absent=True)
                terminal.close();(destination/'first-terminal.pty').write_bytes(terminal.data)
                record['first_terminal_exit']=terminal.process.returncode
                record['first_terminal_restored']=json.loads(terminal.restored.read_text())
                try:os.killpg(terminal.process.pid,0);record['first_group_absent']=False
                except ProcessLookupError:record['first_group_absent']=True
                terminal=None
                original_active={str(f.relative_to(base)):f.read_bytes() for f in (base/'.hrns/budget-grants').rglob('active.json')}
                assert len(original_active)==1
                for name,data in original_active.items():
                    (destination/'active-grant-before.json').write_bytes(data)
                    policy=json.loads(data)['policy'];assert policy['broker_input_token_bound']==200000 and policy['broker_anthropic_thinking']==mode
                changed=json.loads(config.read_text())
                if mode=='adaptive':changed['broker_input_token_bound']=200001
                else:changed['broker_anthropic_thinking']='adaptive'
                config.write_text(json.dumps(changed));(destination/'changed-config.json').write_bytes(config.read_bytes())
                terminal=Terminal(root,None,home=base,temp_dir=base,extra_args=['--config',str(config),'--continue','--session','main'])
                terminal.wait('| C:');terminal.send('\x1b\x15/continue\r');terminal.wait_wrapped('saved budget grant or policy differs',seconds=15);terminal.settle()
                (destination/'changed-policy-screen.txt').write_text(terminal.screen())
                assert all((base/name).read_bytes()==data for name,data in original_active.items())
                assert len(list(base.glob('hrns-terminal-*/worker.json')))==1
                record['changed_continuation_rejected']=True
                record['active_grant_unchanged']=True
            except Exception as error:record.update(status='inconclusive',error_type=type(error).__name__,reason=str(error)[:400])
            finally:
                if terminal:
                    terminal.close();(destination/'terminal.pty').write_bytes(terminal.data)
                    record['terminal_exit']=terminal.process.returncode
                    record['terminal_restored']=json.loads(terminal.restored.read_text()) if terminal.restored.exists() else False
                    try:os.killpg(terminal.process.pid,0);record['group_absent']=False
                    except ProcessLookupError:record['group_absent']=True
                if (root/'.hrns').exists():shutil.copytree(root/'.hrns',destination/'session',ignore=shutil.ignore_patterns('*.sock','*.lock','lock'))
                for path in base.glob('hrns-terminal-*'):
                    shutil.copytree(path,destination/path.name,ignore=shutil.ignore_patterns('*.sock','*.lock','lock'))
                record['auth_contains_no_credential_files']=all(f.name=='lock' for f in auth.iterdir())
                remaining=[line.strip() for line in subprocess.check_output(['ps','-axo','pid=,command='],text=True).splitlines() if str(base) in line and 'hrns' in line]
                record['owned_processes_remaining']=remaining
                if not (record.get('terminal_exit')==0 and record.get('terminal_restored') and record.get('group_absent') and not remaining and record['auth_contains_no_credential_files'] and record.get('first_terminal_exit')==0 and record.get('first_terminal_restored') and record.get('first_group_absent')):record['status']='inconclusive'
        rows.append(record);(destination/'result.json').write_text(json.dumps(record,indent=2))
    result=dict(status='qualified' if all(r['status']=='qualified' for r in rows) else 'inconclusive',rows=rows,
        binary_sha256=hashlib.sha256(BIN.read_bytes()).hexdigest(),external_model_requests=0,actual_credentials_read=False)
    (output/'result.json').write_text(json.dumps(result,indent=2));return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    result=run(args.output.resolve());print(json.dumps(result));raise SystemExit(result['status']!='qualified')
