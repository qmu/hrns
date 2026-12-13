"""Pinned native OpenCode tools, private fake provider, zero upstream inference."""
import hashlib
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
import threading
import time
import unittest

from auth import Store
from baseline_probe import capture
from codex_gateway_loop import response_events
from http_gateway import GatewayServer
from native_recovery_barrier import NativeRecoveryBarrier
from native_reference import setup, NativeSandbox
from native_requests import validate_native_opencode
from opencode_server import private_server


@unittest.skipUnless(sys.platform=='darwin' and os.environ.get('HRNS_OPENCODE_BINARY'),
                     'explicit pinned native OpenCode required')
class NativeAcknowledgementTests(unittest.TestCase):
    def test_native_shell_write_is_parked_before_the_next_synthetic_inference(self):
        binary=Path(os.environ['HRNS_OPENCODE_BINARY']).resolve(strict=True)
        self.assertEqual(hashlib.sha256(binary.read_bytes()).hexdigest(),
                         '2f6fe5c3cf1e7827a93b14c7b07117ef0cde776c32613b0aae70c15e4780f271')
        with tempfile.TemporaryDirectory(prefix='hrns-native-ack-',dir='/tmp') as temporary:
            directory=Path(temporary).resolve();root=directory/'workspace';root.mkdir()
            (root/'source.rs').write_text('before\n')
            client=directory/'client';client.mkdir(mode=0o700)
            store=Store(directory/'barrier');requests=[];errors=[];observed=[]
            def provider(body):
                requests.append(body)
                if len(requests)==1:
                    tool=next(t for t in body['tools'] if t['name']=='shell')
                    known=dict(command="printf 'after\\n' > source.rs",description='Controlled local source edit',
                               workdir=str(root),timeout=1000)
                    self.assertIn('command',tool['parameters']['properties'])
                    self.assertTrue(set(tool['parameters'].get('required',[]))<=set(known))
                    args={k:v for k,v in known.items() if k in tool['parameters']['properties']}
                    output=[dict(type='function_call',id='fc_write',call_id='call_write',name='shell',
                                 arguments=json.dumps(args),status='completed')]
                else:
                    self.assertEqual(len(requests),2)
                    output=[dict(type='message',id='msg_done',role='assistant',status='completed',
                        content=[dict(type='output_text',text='Controlled write observed.',annotations=[])])]
                return 200,response_events('gpt-6-luna',output,len(requests)),'text/event-stream'
            barrier=NativeRecoveryBarrier(provider,lambda b:validate_native_opencode(b,'gpt-6-luna','low'),store,10)
            token=secrets.token_hex(32);gateway=GatewayServer(barrier,token)
            server_thread=threading.Thread(target=gateway.serve_forever,kwargs=dict(poll_interval=.01),daemon=True)
            def supervise():
                try:
                    deadline=time.monotonic()+15
                    while store.load('native-recovery-1.json') is None:
                        if time.monotonic()>deadline:raise TimeoutError('native acknowledgement missing')
                        time.sleep(.01)
                    observed.append((root/'source.rs').read_text())
                    self.assertEqual(observed,['after\n']);self.assertEqual(len(requests),1)
                    store.save('native-recovery-release-1.json',dict(ticket=1,action='continue'))
                except Exception as error:
                    errors.append(str(error))
                    store.save('native-recovery-release-1.json',dict(ticket=1,action='discard'))
            parent=threading.Thread(target=supervise)
            server_thread.start()
            try:
                argv,env,_,compiler,node=setup(binary,root,client,'gpt-6-luna',
                    f'http://127.0.0.1:{gateway.server_port}/v1',token)
                boundary=NativeSandbox(binary,root,client,directory,gateway.server_port,compiler,node)
                with private_server(binary,root,env,directory,command_wrapper=boundary.server_command,
                                    mcp_name=None) as (server,environment):
                    argv[2:2]=['--server',server];parent.start()
                    result=capture(boundary.wrap(argv),root,environment,30)
                parent.join(timeout=16);self.assertFalse(parent.is_alive())
                self.assertEqual(errors,[]);self.assertEqual(result.returncode,0,result.stderr.decode(errors='replace'))
                self.assertEqual(len(requests),2)
                self.assertEqual(store.load('native-recovery-1.json')['status'],'continued')
                self.assertEqual(observed,['after\n'])
            finally:
                if parent.is_alive():
                    store.save('native-recovery-release-1.json',dict(ticket=1,action='discard'))
                    parent.join(timeout=16)
                gateway.shutdown();gateway.server_close();server_thread.join(timeout=2)


if __name__=='__main__':unittest.main()
