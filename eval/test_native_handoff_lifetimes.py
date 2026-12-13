"""Two actual native lifetimes; deterministic synthetic responses, no paid model."""
import hashlib
import json
import os
from pathlib import Path
import secrets
import shlex
import subprocess
import sys
import tempfile
import threading
import unittest

from auth import Store
from baseline_probe import capture, events
from codex_gateway_loop import response_events
from hard_tasks import TASKS, materialize
from hard_grader import grade_submission
from http_gateway import GatewayServer
from native_handoff_checkpoint import NativeHandoffCheckpoint
from native_recovery_barrier import NativeRecoveryBarrier
from native_reference import setup, NativeSandbox
from native_requests import validate_native_opencode
from opencode_server import private_server


def strings(value):
    if isinstance(value,str):yield value
    elif isinstance(value,list):
        for child in value:yield from strings(child)
    elif isinstance(value,dict):
        for child in value.values():yield from strings(child)


@unittest.skipUnless(sys.platform=='darwin' and os.environ.get('HRNS_OPENCODE_BINARY')
                     and os.environ.get('HRNS_CONTAINER_HELPER_IMAGE'),
                     'explicit pinned native binary and grader image required')
class NativeLifetimeTests(unittest.TestCase):
    def test_interrupted_source_is_repaired_by_fresh_native_process_with_selected_memory(self):
        binary=Path(os.environ['HRNS_OPENCODE_BINARY']).resolve(strict=True)
        self.assertEqual(hashlib.sha256(binary.read_bytes()).hexdigest(),
                         '2f6fe5c3cf1e7827a93b14c7b07117ef0cde776c32613b0aae70c15e4780f271')
        task=next(t for t in TASKS if t['id']=='parent-handoff')
        partial=task['files']['solution.cjs']+'\n// acknowledged partial change\n'
        fixed=task['reference_files']['solution.cjs']
        with tempfile.TemporaryDirectory(prefix='hrns-native-lifetimes-',dir='/tmp') as temporary:
            directory=Path(temporary).resolve();root=directory/'workspace';materialize(task,root)
            budget=dict(requests=0,tokens=0);old_handles=[];sessions=[];memory=[];records=[];grades=[]
            for stage in (1,2):
                run=directory/f'stage-{stage}';run.mkdir();client=run/'client';client.mkdir(mode=0o700)
                local_requests=[];cancel=threading.Event();handles=[];store=Store(run/'barrier')
                checkpoint=NativeHandoffCheckpoint(root,store,cancel,timeout=20) if stage==1 else None
                prompt=json.dumps(dict(objective='Inspect current source and repair the queue API.',
                    parent_memory=['FIRST_NATIVE_CONTEXT_ONLY'] if stage==1 else memory),ensure_ascii=False)
                def provider(body):
                    validate_native_opencode(body,'gpt-6-luna','low')
                    self.assertLess(budget['requests'],20);self.assertLess(budget['tokens'],64000)
                    local_requests.append(body);budget['requests']+=1;budget['tokens']+=2
                    n=len(local_requests)
                    if n==1:
                        self.assertTrue(any(prompt in text for text in strings(body['input'])))
                        if stage==2:self.assertNotIn('FIRST_NATIVE_CONTEXT_ONLY',json.dumps(body))
                    if stage==1:self.assertEqual(n,1)  # Parked request never reaches this provider.
                    if stage==1 or n<3:
                        tool=next(t for t in body['tools'] if t['name']=='shell')
                        command=('cat solution.cjs' if stage==2 and n==1 else
                                 'printf %s '+shlex.quote(partial if stage==1 else fixed)+' > solution.cjs')
                        known=dict(command=command,description='Controlled queue operation',workdir=str(root),timeout=1000)
                        self.assertIn('command',tool['parameters']['properties'])
                        self.assertTrue(set(tool['parameters'].get('required',[]))<=set(known))
                        args={k:v for k,v in known.items() if k in tool['parameters']['properties']}
                        if stage==2 and n==2:
                            self.assertTrue(any('acknowledged partial change' in text for text in strings(body['input'])))
                        output=[dict(type='function_call',id=f'fc_{stage}_{n}',call_id=f'call_{stage}_{n}',
                                     name='shell',arguments=json.dumps(args),status='completed')]
                    else:
                        self.assertEqual(n,3)
                        output=[dict(type='message',id='msg_done',role='assistant',status='completed',content=[
                            dict(type='output_text',text='Controlled source repaired; acceptance is external.',annotations=[])])]
                    return 200,response_events('gpt-6-luna',output,budget['requests']),'text/event-stream'
                processor=NativeRecoveryBarrier(provider,lambda b:validate_native_opencode(b,'gpt-6-luna','low'),store,20) if stage==1 else provider
                token=secrets.token_hex(32);gateway=GatewayServer(processor,token)
                thread=threading.Thread(target=gateway.serve_forever,kwargs=dict(poll_interval=.01),daemon=True);thread.start()
                try:
                    assigned_requests=20-budget['requests']
                    argv,env,config,compiler,node=setup(binary,root,client,'gpt-6-luna',
                        f'http://127.0.0.1:{gateway.server_port}/v1',token,requests=assigned_requests)
                    self.assertEqual(config['agents']['build']['steps'],20 if stage==1 else 19)
                    self.assertNotIn('--session',argv)
                    boundary=NativeSandbox(binary,root,client,run,gateway.server_port,compiler,node)
                    with private_server(binary,root,env,run,process_started=handles.append,
                                        command_wrapper=boundary.server_command,mcp_name=None) as (server,environment):
                        argv[2:2]=['--server',server]
                        if checkpoint:checkpoint.start()
                        try:
                            result=capture(boundary.wrap(argv[:-1]),root,environment,30,input_data=prompt.encode(),
                                           cancelled=cancel.is_set,process_started=handles.append)
                            raw=result.stdout
                            self.assertEqual(stage,2);self.assertEqual(result.returncode,0,result.stderr.decode(errors='replace'))
                        except subprocess.TimeoutExpired as error:
                            self.assertEqual(stage,1);self.assertTrue(cancel.is_set());raw=error.output or b''
                    self.assertEqual(len(handles),2);self.assertTrue(all(p.poll() is not None for p in handles))
                    identifiers={e['sessionID'] for e in events(raw) if isinstance(e.get('sessionID'),str)}
                    self.assertEqual(len(identifiers),1);sessions.append(next(iter(identifiers)))
                    if checkpoint:
                        checkpoint.confirm_stopped(handles);memory=checkpoint.memory();old_handles=handles
                        self.assertEqual((root/'solution.cjs').read_text(),partial)
                        self.assertEqual(len(local_requests),1)
                        self.assertEqual(store.load('native-recovery-1.json')['status'],'discarded')
                    else:
                        self.assertEqual((root/'solution.cjs').read_text(),fixed)
                        self.assertTrue(set(p.pid for p in old_handles).isdisjoint(p.pid for p in handles))
                    grade=grade_submission(task,root,dict(javascript=os.environ['HRNS_CONTAINER_HELPER_IMAGE']))
                    self.assertTrue(grade['functional']['measured'] and grade['workspace_unchanged_during_grading'])
                    self.assertEqual(grade['functional']['passed'],stage==2);grades.append(grade)
                    records.append(dict(stage=stage,server_pid=handles[0].pid,client_pid=handles[1].pid,
                        assigned_requests=assigned_requests,requests=len(local_requests),owned_cleanup=True))
                finally:
                    if checkpoint:checkpoint.close()
                    gateway.shutdown();gateway.server_close();thread.join(timeout=2)
            self.assertNotEqual(sessions[0],sessions[1]);self.assertEqual(budget,dict(requests=4,tokens=8))
            if os.environ.get('HRNS_NATIVE_LIFETIME_OUTPUT'):
                with Path(os.environ['HRNS_NATIVE_LIFETIME_OUTPUT']).open('x') as f:
                    json.dump(dict(records=records,sessions=sessions,selected_memory=memory,budget=budget,grades=grades,
                                   source_repaired=True,real_model_requests=0),f,indent=2)


if __name__=='__main__':unittest.main()
