"""Actual Full cancellation and process-loss recovery of routed exec; offline."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest

from test_native_terminal import BIN, Terminal


def routed_exec(seconds):
    return {'role':'assistant','tool_calls':[{'id':'effect-once','type':'function',
        'function':{'name':'tool_call','arguments':json.dumps({'name':'exec','arguments':{
            'argv':['/bin/sh','-c',f'printf once >> starts; /bin/sleep {seconds}']}})}}]}


def await_effect(root, process=None):
    deadline=time.monotonic()+8
    while not (root/'starts').exists():
        if process is not None and process.poll() is not None:
            raise AssertionError('worker exited before effect boundary')
        if time.monotonic()>deadline:raise AssertionError('effect boundary not reached')
        time.sleep(.02)
    assert (root/'starts').read_text()=='once'


def save_evidence(root, base, name, extra):
    if not os.environ.get('HRNS_ROUTING_INTERRUPT_EVIDENCE'):return
    out=Path(os.environ['HRNS_ROUTING_INTERRUPT_EVIDENCE'])/name;out.mkdir(parents=True)
    for file in ['main.json','main.jsonl']:
        (out/file).write_bytes((root/'.hrns'/file).read_bytes())
    (out/'plugin.lua').write_text((root/'route.lua').read_text())
    (out/'fixture.json').write_text((base/'fixture.json').read_text())
    (out/'effect.txt').write_text((root/'starts').read_text())
    (out/'observations.json').write_text(json.dumps(extra,indent=2)+'\n')


class RoutedInterruptTests(unittest.TestCase):
    def test_escape_and_plain_comment_do_not_replay_routed_exec(self):
        with tempfile.TemporaryDirectory(prefix='hrns-route-escape-',dir='/tmp') as tmp:
            base=Path(tmp);root=base/'workspace';root.mkdir()
            plugin=root/'route.lua';plugin.write_text("hrns.register_tool_router{targets={'exec'}}")
            fixture=base/'fixture.json';fixture.write_text(json.dumps([routed_exec(10)]))
            terminal=Terminal(root,fixture,extra_args=('--plugin',str(plugin)))
            try:
                terminal.wait('| C:');terminal.send('Apply once, then wait.\r')
                mark=terminal.wait('▶ exec');await_effect(root)
                terminal.send('\x1b');terminal.wait('終了',mark,seconds=8)
                before=json.loads((root/'.hrns/main.json').read_text())
                fixture.write_text(json.dumps([{'role':'assistant','content':'ROUTED_CONTINUED_WITHOUT_REPLAY'}]))
                terminal.send('Continue the interrupted work.\r');terminal.wait('ROUTED_CONTINUED_WITHOUT_REPLAY',seconds=15)
                terminal.send('/quit\r');self.assertEqual(terminal.finish(),0)
                self.assertTrue(json.loads(terminal.restored.read_text()))
                self.assertEqual((root/'starts').read_text(),'once')
                events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
                starts=[e for e in events if e.get('type')=='tool_start' and e.get('call_id')=='effect-once']
                self.assertEqual(len(starts),1);self.assertEqual(starts[0]['name'],'exec')
                self.assertEqual(starts[0]['invoked_as'],'tool_call')
                state=json.loads((root/'.hrns/main.json').read_text())
                results=[m for m in state['messages'] if m.get('tool_call_id')=='effect-once']
                self.assertEqual(len(results),1)
                self.assertTrue(any(m.get('role')=='user' and m.get('content')=='Continue the interrupted work.' for m in state['messages']))
                self.assertIn('interrupted; execution status unknown',results[0]['content'])
                calls=[c for m in state['messages'] for c in m.get('tool_calls',[])]
                self.assertEqual(next(c for c in calls if c['id']=='effect-once')['function']['name'],'tool_call')
                save_evidence(root,base,'escape',{'before_comment':before,'terminal':terminal.data.decode(errors='replace')})
            finally:terminal.close()

    def test_killed_process_marks_unknown_and_fresh_resume_does_not_replay(self):
        with tempfile.TemporaryDirectory(prefix='hrns-route-kill-',dir='/tmp') as tmp:
            base=Path(tmp);root=base/'workspace';root.mkdir()
            plugin=root/'route.lua';plugin.write_text("hrns.register_tool_router{targets={'exec'}}")
            fixture=base/'fixture.json';fixture.write_text(json.dumps([routed_exec(2)]))
            command=[str(BIN),'--root',str(root),'--preset','full','--plugin',str(plugin),'--fixture',str(fixture)]
            env={'HOME':tmp,'PATH':'/usr/bin:/bin','TMPDIR':tmp}
            process=subprocess.Popen(command+['-p','Apply once, then wait.'],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)
            try:
                await_effect(root,process);process.kill()
            finally:
                if process.poll() is None:process.kill()
                stdout,stderr=process.communicate(timeout=5)
            before=json.loads((root/'.hrns/main.json').read_text())
            fixture.write_text(json.dumps([{'role':'assistant','content':'ROUTED_FRESH_RESUME_WITHOUT_REPLAY'}]))
            result=subprocess.run(command+['--continue'],env=env,capture_output=True,text=True,timeout=15)
            self.assertEqual(result.returncode,0,result.stdout+'\n'+result.stderr)
            self.assertIn('ROUTED_FRESH_RESUME_WITHOUT_REPLAY',result.stdout)
            self.assertEqual((root/'starts').read_text(),'once')
            state=json.loads((root/'.hrns/main.json').read_text())
            calls=[c for m in state['messages'] for c in m.get('tool_calls',[])]
            self.assertEqual(next(c for c in calls if c['id']=='effect-once')['function']['name'],'tool_call')
            results=[m for m in state['messages'] if m.get('tool_call_id')=='effect-once']
            self.assertEqual(len(results),1)
            self.assertIn('interrupted; execution status unknown',results[0]['content'])
            events=[json.loads(line) for line in (root/'.hrns/main.jsonl').read_text().splitlines()]
            self.assertEqual(sum(e.get('type')=='tool_start' and e.get('call_id')=='effect-once' for e in events),1)
            save_evidence(root,base,'kill',{'before_resume':before,'killed_returncode':process.returncode,
                'initial_stdout':stdout.decode(errors='replace'),'initial_stderr':stderr.decode(errors='replace'),
                'resume_stdout':result.stdout,'resume_stderr':result.stderr})


if __name__=='__main__':unittest.main()
