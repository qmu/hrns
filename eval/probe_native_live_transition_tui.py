"""One registered real ordinary Full explicit memory transition followed by write/read."""
import argparse, hashlib, json, os, select, shutil, subprocess, tempfile, time
from pathlib import Path
from test_native_terminal import BIN, ROOT, Terminal
from tui_observation import worker_terminal_event

def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def run(plan_path, output):
    plan=json.loads(plan_path.read_text())
    for name,digest in plan['files'].items():
        assert sha(ROOT/name)==digest, 'file drift: '+name
        if not name.startswith('target/'):
            committed=subprocess.check_output(['git','show','@{upstream}:'+name],cwd=ROOT)
            assert hashlib.sha256(committed).hexdigest()==digest, 'unpushed: '+name
    assert subprocess.check_output(['git','show','@{upstream}:'+str(plan_path.relative_to(ROOT))],cwd=ROOT)==plan_path.read_bytes()
    output.mkdir(mode=0o700)
    (output/'plan.json').write_bytes(plan_path.read_bytes())
    (output/'driver.py').write_bytes(Path(__file__).read_bytes())
    report=dict(status='inconclusive',driver_reads_credentials=False,financial_hard_cap=False)
    terminal=None
    with tempfile.TemporaryDirectory(prefix='hg-',dir='/tmp') as temporary:
        base=Path(temporary);root=base/'work';root.mkdir();(root/'README.md').write_text(plan['seed'])
        shutil.copytree(ROOT/plan['saved_session'],root/'.hrns')
        initial=json.loads((root/'.hrns/main.json').read_text())
        initial_blocks=[i for m in initial['messages'] for i in m.get('_hrns_responses_output',[]) if i.get('_hrns_anthropic_block')]
        events_path=root/'.hrns/main.jsonl'
        event_offset=events_path.stat().st_size if events_path.exists() else 0
        config=base/'config.json';config.write_text(json.dumps(plan['config']))
        (output/'config.json').write_bytes(config.read_bytes())
        try:
            terminal=Terminal(root,None,home=Path.home(),temp_dir=base,
                extra_args=['--preset','full','--config',str(config),'--plugin',str(ROOT/'recipes/concise_tool_descriptions.lua')],
                extra_env={'HRNS_PLUGIN_LOCK_SNAPSHOT':'{"version":1,"plugins":[]}'})
            terminal.wait('| C:');phase_start=len(terminal.data);terminal.send('/compact\r')
            compact_deadline=time.monotonic()+plan['wall_seconds_per_phase']
            while time.monotonic()<compact_deadline:
                if select.select([terminal.master],[],[],0.2)[0]:terminal.data+=os.read(terminal.master,65536)
                current=json.loads((root/'.hrns/main.json').read_text())
                if current.get('native_memory_transition',{}).get('signed_continuity') is False:
                    terminal.wait('待機',start=phase_start,seconds=10)
                    break
                ended=worker_terminal_event(events_path,event_offset)
                if ended is not None:
                    report['compact_worker_exit']=ended
                    assert ended.get('exit_code')==0, 'compaction worker failed'
                    break
                if terminal.process.poll() is not None:raise RuntimeError('terminal exited during compaction')
            else:raise TimeoutError('registered compaction wall limit')
            terminal.settle();(output/'transition-screen.txt').write_text(terminal.screen())
            transitioned=json.loads((root/'.hrns/main.json').read_text())
            (output/'transition-state.json').write_text(json.dumps(transitioned,indent=2)+'\n')
            transition=transitioned['native_memory_transition']
            assert transition['signed_continuity'] is False
            assert all(not m.get('_hrns_responses_output') for m in transitioned['messages'])
            ident=transition['source_id']
            archived=next((root/'.hrns').glob('recall-*-'+ident+'.txt')).read_bytes()
            assert hashlib.sha256(archived).hexdigest()==ident
            archived_blocks=[i for m in json.loads(archived) for i in m.get('_hrns_responses_output',[]) if i.get('_hrns_anthropic_block')]
            assert archived_blocks==initial_blocks and initial_blocks
            report.update(transition_verified=True,prior_signed_blocks_archived=True)
            event_offset=events_path.stat().st_size
            terminal.send(plan['prompt']+'\r')
            deadline=time.monotonic()+plan['wall_seconds_per_phase']
            state_path=root/'.hrns/main.json'
            while time.monotonic()<deadline:
                if select.select([terminal.master],[],[],0.2)[0]:terminal.data+=os.read(terminal.master,65536)
                if state_path.exists():
                    state=json.loads(state_path.read_text())
                    users=[i for i,m in enumerate(state.get('messages',[])) if m.get('role')=='user' and m.get('content')==plan['prompt']]
                    if state.get('completed') and users and any(m.get('role')=='assistant' for m in state['messages'][users[-1]+1:]):break
                ended=worker_terminal_event(events_path,event_offset)
                if ended is not None:
                    report['worker_exit_event']=ended
                    if ended.get('exit_code')!=0 or ended.get('final_event') is not True:
                        raise RuntimeError('worker ended without successful final event')
                    break
                if terminal.process.poll() is not None:break
            else:raise TimeoutError('registered wall limit')
            terminal.settle();(output/'screen.txt').write_text(terminal.screen())
            state=json.loads(state_path.read_text());messages=state['messages']
            user_index=max(i for i,m in enumerate(messages) if m.get('role')=='user' and m.get('content')==plan['prompt'])
            fresh=messages[user_index+1:]
            calls=[c for m in fresh for c in m.get('tool_calls',[])]
            results={m['tool_call_id']:m.get('content','') for m in fresh if m.get('role')=='tool'}
            help_calls=[c for c in calls if c['function']['name']=='tool_help' and json.loads(c['function']['arguments']).get('name')=='read_many']
            read_calls=[c for c in calls if c['function']['name']=='read' and json.loads(c['function']['arguments']).get('path')=='RESULT.md']
            answer='\n'.join(m.get('content') or '' for m in fresh if m.get('role')=='assistant' and not m.get('tool_calls'))
            write_calls=[c for c in calls if c['function']['name']=='write' and json.loads(c['function']['arguments']).get('path')=='RESULT.md']
            final_blocks=[i for m in messages for i in m.get('_hrns_responses_output',[]) if i.get('_hrns_anthropic_block')]
            report.update(old_signed_blocks_not_selected=all(i not in final_blocks for i in initial_blocks),
                result_exact=(root/'RESULT.md').read_text()==plan['expected'] if (root/'RESULT.md').exists() else False,
                write_observed=bool(write_calls),completed=state.get('completed'),last_outcome=state.get('last_outcome'),calls=[c['function']['name'] for c in calls],
                help_verified=any('range_beyond_eof' in results.get(c['id'],'') for c in help_calls),
                read_verified=any(plan['marker'] in results.get(c['id'],'') for c in read_calls),
                answer_verified=plan['completion_marker'] in answer,
                artifact_unchanged=(root/'README.md').read_text()==plan['seed'])
            report['signature_blocks']=sum(bool(i.get('_hrns_anthropic_block',{}).get('block',{}).get('signature')) for m in messages for i in m.get('_hrns_responses_output',[]))
        except Exception as error:report.update(error_type=type(error).__name__,reason=str(error)[:500])
        finally:
            if terminal:
                terminal.settle();(output/'screen-final.txt').write_text(terminal.screen())
                terminal.close();(output/'terminal.pty').write_bytes(terminal.data)
                report['terminal_exit']=terminal.process.returncode
                report['terminal_restored']=json.loads(terminal.restored.read_text()) if terminal.restored.exists() else False
                try:os.killpg(terminal.process.pid,0);report['group_absent']=False
                except ProcessLookupError:report['group_absent']=True
            if (root/'.hrns').exists():shutil.copytree(root/'.hrns',output/'session',ignore=shutil.ignore_patterns('*.sock','*.lock','lock'))
            for directory in base.glob('hrns-terminal-*'):
                shutil.copytree(directory,output/directory.name,ignore=shutil.ignore_patterns('*.sock','*.lock','lock'))
                for grant in directory.glob('budget-grant.json'):
                    data=json.loads(grant.read_text()); location=data.get('budget_directory')
                    if location and Path(location).is_dir():shutil.copytree(location,output/('native-grant-'+directory.name),ignore=shutil.ignore_patterns('*.sock','*.lock','lock'))
            report['owned_processes_remaining']=[line.strip() for line in subprocess.check_output(['ps','-axo','pid=,command='],text=True).splitlines() if str(base) in line and 'hrns' in line]
            (output/'README.final.txt').write_bytes((root/'README.md').read_bytes())
            if (root/'RESULT.md').exists():(output/'RESULT.final.txt').write_bytes((root/'RESULT.md').read_bytes())
    checks=['completed','transition_verified','prior_signed_blocks_archived','old_signed_blocks_not_selected','result_exact','write_observed','read_verified','answer_verified','artifact_unchanged','terminal_restored','group_absent']
    if all(report.get(k) for k in checks) and report.get('terminal_exit')==0 and not report['owned_processes_remaining']:report['status']='qualified'
    report['signature_gate']='requires receipt review' if report.get('signature_blocks') else 'unexercised'
    (output/'result.json').write_text(json.dumps(report,indent=2)+'\n');return report
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--plan',type=Path,required=True);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    result=run(args.plan.resolve(),args.output.resolve());print(json.dumps(result));raise SystemExit(result['status']!='qualified')
