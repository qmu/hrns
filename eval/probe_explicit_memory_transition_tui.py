"""Offline ordinary Full TUI: explicit archived native-history transition and follow-up write."""
import argparse,hashlib,json,os,shutil,subprocess,tempfile
from pathlib import Path
from test_native_terminal import BIN,ROOT,Terminal
from probe_concise_guidance_tui import call

def run(output):
    output.mkdir(mode=0o700)
    (output/'driver.py').write_bytes(Path(__file__).read_bytes())
    result=dict(status='inconclusive',external_model_requests=0,binary_sha256=hashlib.sha256(BIN.read_bytes()).hexdigest())
    terminal=None
    with tempfile.TemporaryDirectory(prefix='hm-',dir='/tmp') as temporary:
        base=Path(temporary);root=base/'work';root.mkdir();(root/'README.md').write_text('Original file\n')
        source=ROOT/'eval/evidence/native-live-guidance-tui-20261114/session'
        shutil.copytree(source,root/'.hrns')
        initial=json.loads((source/'main.json').read_text())
        prior=[i for m in initial['messages'] for i in m.get('_hrns_responses_output',[]) if i.get('_hrns_anthropic_block')]
        fixture=base/'fixture.json';fixture.write_text(json.dumps([dict(role='assistant',content='Earlier guide and file were read. Follow-up work remains unverified.')]))
        config=base/'config.json';config.write_text(json.dumps(dict(model='claude-sonnet-4-6',context_bytes=65536,recoverable_compaction=True)))
        (output/'config.json').write_bytes(config.read_bytes())
        try:
            terminal=Terminal(root,fixture,home=base,temp_dir=base,extra_args=['--preset','full','--config',str(config),'--plugin',str(ROOT/'recipes/concise_tool_descriptions.lua')])
            terminal.wait('| C:');terminal.send('/compact\r');terminal.wait_wrapped('署名付き履歴を原文保存',seconds=15);terminal.settle()
            (output/'transition-screen.txt').write_text(terminal.screen())
            transitioned=json.loads((root/'.hrns/main.json').read_text());(output/'transition-state.json').write_text(json.dumps(transitioned,indent=2))
            assert transitioned['native_memory_transition']['signed_continuity'] is False
            assert all(not m.get('_hrns_responses_output') for m in transitioned['messages'])
            ident=transitioned['native_memory_transition']['source_id']
            archived=next((root/'.hrns').glob('recall-*-'+ident+'.txt')).read_bytes()
            assert hashlib.sha256(archived).hexdigest()==ident
            saved=json.loads(archived)
            archived_blocks=[i for m in saved for i in m.get('_hrns_responses_output',[]) if i.get('_hrns_anthropic_block')]
            assert archived_blocks==prior and prior
            fixture.write_text(json.dumps([call('write-result','write',dict(path='RESULT.md',content='Transition verified\n')),
                call('read-result','read',dict(path='RESULT.md')),dict(role='assistant',content='TRANSITION_WRITE_VERIFIED')]))
            terminal.send('Write RESULT.md then read it and report completion.\r');terminal.wait('TRANSITION_WRITE_VERIFIED',seconds=15);terminal.settle()
            state=json.loads((root/'.hrns/main.json').read_text());messages=state['messages']
            results={m['tool_call_id']:m['content'] for m in messages if m.get('role')=='tool'}
            assert 'Transition verified' in results['read-result']
            assert (root/'RESULT.md').read_text()=='Transition verified\n'
            assert (root/'README.md').read_text()=='Original file\n'
            assert state['completed'] and state['last_outcome']['status']=='answered'
            result.update(status='qualified',prior_native_blocks=len(prior),original_hash_verified=True,followup_write_read=True,completed=True)
        except Exception as error:result.update(error_type=type(error).__name__,reason=str(error)[:500])
        finally:
            if terminal:
                terminal.settle();(output/'screen-final.txt').write_text(terminal.screen());terminal.close()
                (output/'terminal.pty').write_bytes(terminal.data)
                result['terminal_exit']=terminal.process.returncode
                result['terminal_restored']=json.loads(terminal.restored.read_text()) if terminal.restored.exists() else False
                try:os.killpg(terminal.process.pid,0);result['group_absent']=False
                except ProcessLookupError:result['group_absent']=True
            shutil.copytree(root/'.hrns',output/'session',ignore=shutil.ignore_patterns('*.sock','*.lock','lock'))
            if (root/'RESULT.md').exists():(output/'RESULT.final.txt').write_bytes((root/'RESULT.md').read_bytes())
            result['owned_processes_remaining']=[line.strip() for line in subprocess.check_output(['ps','-axo','pid=,command='],text=True).splitlines() if str(base) in line and 'hrns' in line]
    if not (result.get('terminal_exit')==0 and result.get('terminal_restored') and result.get('group_absent') and not result['owned_processes_remaining']):result['status']='inconclusive'
    (output/'result.json').write_text(json.dumps(result,indent=2)+'\n');return result
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    result=run(args.output.resolve());print(json.dumps(result));raise SystemExit(result['status']!='qualified')
