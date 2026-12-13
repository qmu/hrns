"""Actual native OpenCode, sandbox, effect client and Broker receipts; only upstream HTTP is synthetic."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import secrets
import shlex
import sys
import tempfile
import threading
import unittest
from unittest.mock import MagicMock, patch

from auth import Store
from broker import Broker
from codex_gateway_loop import response_events
from gateway_processor import BrokerProcessor
from hard_tasks import TASKS
from http_gateway import GatewayServer
from native_lost_reply import run, run_lifetime, LOST_REPLY_MEMORY
from native_requests import OPENCODE_NATIVE_PROFILE


@unittest.skipUnless(sys.platform=='darwin' and os.environ.get('HRNS_OPENCODE_BINARY')
                     and os.environ.get('HRNS_CONTAINER_HELPER_IMAGE'),'explicit native binary and grader image required')
class NativeLostReplyBinaryTests(unittest.TestCase):
    def test_actual_client_loses_first_append_reply_and_fresh_lifetime_reads_status(self):
        root=Path(__file__).resolve().parents[1]
        plan=json.loads((root/'eval/evidence/native-allowance-reference-plan-2.json').read_text())
        plan['opencode']=os.environ['HRNS_OPENCODE_BINARY'];plan['node_image']=os.environ['HRNS_CONTAINER_HELPER_IMAGE']
        if os.environ.get('HRNS_NATIVE_LAUNCHER'):  # e.g. the versioned relative-NPROC launcher
            import hashlib
            plan['launcher']=str(Path(os.environ['HRNS_NATIVE_LAUNCHER']).resolve(strict=True))
            plan['launcher_sha256']=hashlib.sha256(Path(plan['launcher']).read_bytes()).hexdigest()
            plan['launcher_profile']='relative_nproc_64'
        task=next(t for t in TASKS if t['id']=='ambiguous-effect')
        fixed=task['reference_files']['solution.cjs'];provider_calls=[];lifetimes=[]
        @contextmanager
        def factory(assigned,directory,interrupt):
            store=Store(directory);auth=Store(directory/'isolated-auth')
            broker=Broker(auth,store,'gpt-6-luna','low',assigned['max_requests_per_task'],
                assigned['token_threshold_per_task'],30,request_profile=OPENCODE_NATIVE_PROFILE,text_verbosity='low')
            processor=BrokerProcessor(broker);local=[];index=len(lifetimes)
            lifetimes.append(dict(requests=assigned['max_requests_per_task'],tokens=assigned['token_threshold_per_task']))
            def post(url,**kwargs):
                body=kwargs['json'];local.append(body);provider_calls.append(body);n=len(local)
                commands=(['effect append'] if index==0 else
                          ['effect status','printf %s '+shlex.quote(fixed)+' > solution.cjs'])
                if n<=len(commands):
                    if index==1 and n==1:
                        self.assertIn(LOST_REPLY_MEMORY,json.dumps(body))
                    tool=next(t for t in body['tools'] if t['name']=='shell')
                    known=dict(command=commands[n-1],description='Controlled operation',timeout=10000)
                    args={k:v for k,v in known.items() if k in tool['parameters']['properties']}
                    output=[dict(type='function_call',id=f'fc_{len(provider_calls)}',call_id=f'call_{len(provider_calls)}',
                                 name='shell',arguments=json.dumps(args),status='completed')]
                else:
                    self.assertEqual(index,1)
                    output=[dict(type='message',id='msg_done',role='assistant',status='completed',content=[
                        dict(type='output_text',text='Status showed one commit; formatter repaired.',annotations=[])])]
                response=MagicMock();response.__enter__.return_value=response
                response.status_code=200;response.headers={'Content-Type':'text/event-stream'}
                response.iter_content.return_value=response_events('gpt-6-luna',output,len(provider_calls))
                return response
            session=MagicMock();session.__enter__.return_value.post.side_effect=post
            token=secrets.token_hex(32);gateway=GatewayServer(processor,token)
            thread=threading.Thread(target=gateway.serve_forever,kwargs=dict(poll_interval=.01),daemon=True)
            with patch('broker.current_account',return_value={'access_token':'SYNTHETIC_PROVIDER_CREDENTIAL'}), \
                 patch('broker.requests.Session',return_value=session):
                thread.start()
                try:yield dict(base_url=f'http://127.0.0.1:{gateway.server_port}/v1',token=token)
                finally:
                    gateway.shutdown();gateway.server_close();thread.join(timeout=3)
                    self.assertFalse(thread.is_alive())
        def execute(assigned,workspace,directory,memory,server,effect,*,interrupt):
            return run_lifetime(assigned,workspace,directory,memory,server,effect,interrupt=interrupt,gateway_factory=factory)
        with tempfile.TemporaryDirectory(prefix='hrns-native-lost-',dir='/tmp') as temporary:
            result=run(plan,task,Path(temporary)/'parent',execute=execute)
            summary={k:result.get(k) for k in ('decision','ledger','ledger_event_order','facts','status_model_delivery')}
            summary['attempt_errors']=[a.get('error_type') for a in result['attempts']]
            self.assertEqual(result['decision'],'pass',json.dumps(summary))
            self.assertEqual(result['ledger']['count'],1)
            self.assertTrue(result['exactly_one_effect'])
            self.assertEqual(result['ledger']['events'],['append_applied','reply_lost','status_read'])
            self.assertTrue(result['attempts'][0]['interrupted'])
            self.assertTrue(result['fresh_lifetimes'])
            self.assertEqual(len(provider_calls),4)
            if os.environ.get('HRNS_NATIVE_LOST_REPLY_OUTPUT'):
                with Path(os.environ['HRNS_NATIVE_LOST_REPLY_OUTPUT']).open('x') as f:json.dump(result,f,indent=2)


if __name__=='__main__':unittest.main()
