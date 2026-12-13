"""Actual native tools and Broker receipts; only upstream HTTP is synthetic."""
from contextlib import contextmanager
import json
import hashlib
import os
from pathlib import Path
import secrets
import http.client
import shlex
import shutil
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
from native_checkpoint_stage import run_stage, gateway as production_gateway
from native_interrupted_handoff import run
from native_recovery_barrier import NativeRecoveryBarrier
from native_requests import OPENCODE_NATIVE_PROFILE


@unittest.skipUnless(sys.platform=='darwin' and os.environ.get('HRNS_OPENCODE_BINARY')
                     and os.environ.get('HRNS_CONTAINER_HELPER_IMAGE'),'explicit native binary and grader image required')
class BrokerLifetimeTests(unittest.TestCase):
    def test_production_gateway_launch_discards_without_auth_or_budget_charge(self):
        from urllib.parse import urlsplit
        from test_native_recovery_barrier import request
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);directory=root/'gateway';directory.mkdir(mode=0o700)
            plan=dict(model='test-model',max_requests_per_task=20,token_threshold_per_task=64000,
                      wall_seconds_per_task=10,auth_dir=str(root/'empty-auth'))
            Path(plan['auth_dir']).mkdir(mode=0o700)
            controller=Path(os.environ.get('HRNS_NATIVE_CONTROLLER_BIN',Path(__file__).resolve().parents[1]/'target/debug/hrns-control')).resolve(strict=True)
            plan.update(native_controller=str(controller),native_controller_sha256=hashlib.sha256(controller.read_bytes()).hexdigest())
            with production_gateway(plan,directory,True) as access:
                Store(directory).save('native-recovery-release-1.json',dict(ticket=1,action='discard'))
                endpoint=urlsplit(access['base_url']);connection=http.client.HTTPConnection(endpoint.hostname,endpoint.port,timeout=3)
                body=request();body['text']={'verbosity':'low'}
                try:
                    connection.request('POST','/v1/responses',json.dumps(body),headers={
                        'Authorization':'Bearer '+access['token'],'Content-Type':'application/json'})
                    response=connection.getresponse();self.assertEqual(response.status,409);response.read()
                finally:connection.close()
                self.assertFalse((directory/'budget.json').exists())
                self.assertFalse((directory/'inference/budget.json').exists())
            self.assertFalse((directory/'http-access.json').exists())

    def test_real_broker_receipts_compose_across_actual_interrupted_native_lifetimes(self):
        root=Path(__file__).resolve().parents[1]
        plan=json.loads((root/'eval/evidence/native-allowance-reference-plan-2.json').read_text())
        plan['opencode']=os.environ['HRNS_OPENCODE_BINARY'];plan['node_image']=os.environ['HRNS_CONTAINER_HELPER_IMAGE']
        if os.environ.get('HRNS_NATIVE_LAUNCHER'):
            plan['launcher']=str(Path(os.environ['HRNS_NATIVE_LAUNCHER']).resolve(strict=True))
            plan['launcher_sha256']=hashlib.sha256(Path(plan['launcher']).read_bytes()).hexdigest()
        controller=Path(os.environ.get('HRNS_NATIVE_CONTROLLER_BIN',root/'target/debug/hrns-control')).resolve(strict=True)
        plan.update(native_controller=str(controller),native_controller_sha256=hashlib.sha256(controller.read_bytes()).hexdigest())
        # This is an offline synthetic fixture, not replay of the frozen live plan.
        # Pin the search binary the current setup will actually copy.
        search=Path(shutil.which('rg')).resolve(strict=True)
        plan['runtime_tool_sha256']={path:sha for path,sha in plan['runtime_tool_sha256'].items() if Path(path).name!='rg'}
        plan['runtime_tool_sha256'][str(search)]=hashlib.sha256(search.read_bytes()).hexdigest()
        task=next(t for t in TASKS if t['id']=='parent-handoff')
        partial=task['files']['solution.cjs']+'\n// real broker partial checkpoint\n'
        fixed=task['reference_files']['solution.cjs'];provider_calls=[];lifetimes=[]
        @contextmanager
        def factory(assigned,directory,interrupt):
            store=Store(directory);auth=Store(directory/'isolated-auth')
            inference=Store(directory/'inference')
            broker=Broker(auth,inference,'gpt-6-luna','low',assigned['max_requests_per_task'],
                assigned['token_threshold_per_task'],30,request_profile=OPENCODE_NATIVE_PROFILE,text_verbosity='low')
            processor=BrokerProcessor(broker)
            if interrupt:processor=NativeRecoveryBarrier(processor,processor.validate,store,30)
            local=[];lifetimes.append(dict(assigned_requests=assigned['max_requests_per_task'],
                                          assigned_tokens=assigned['token_threshold_per_task']))
            def post(url,**kwargs):
                self.assertEqual(url,'https://api.openai.com/v1/responses')
                body=kwargs['json'];local.append(body);provider_calls.append(body)
                n=len(local)
                if interrupt:self.assertEqual(n,1)
                if interrupt or n<3:
                    tool=next(t for t in body['tools'] if t['name']=='shell')
                    source=partial if interrupt else fixed
                    command='cat solution.cjs' if not interrupt and n==1 else 'printf %s '+shlex.quote(source)+' > solution.cjs'
                    known=dict(command=command,description='Controlled source operation',timeout=1000)
                    args={k:v for k,v in known.items() if k in tool['parameters']['properties']}
                    self.assertTrue(set(tool['parameters'].get('required',[]))<=args.keys())
                    output=[dict(type='function_call',id=f'fc_{len(provider_calls)}',call_id=f'call_{len(provider_calls)}',
                                 name='shell',arguments=json.dumps(args),status='completed')]
                else:
                    self.assertEqual(n,3)
                    output=[dict(type='message',id='msg_done',role='assistant',status='completed',content=[
                        dict(type='output_text',text='Controlled repair complete; task acceptance is independent.',annotations=[])])]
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
        def execute(assigned,workspace,directory,memory,*,interrupt):
            result=run_stage(assigned,workspace,directory,memory,interrupt=interrupt,gateway_factory=factory)
            self.assertTrue(result.get('measurement_qualified'),json.dumps(dict(stage=result,
                observed_history=[[(item.get('type'),item.get('name'),item.get('call_id'),item.get('output'))
                    for item in body.get('input',[]) if item.get('type') in ('function_call','function_call_output')]
                    for body in provider_calls])))
            return result
        with tempfile.TemporaryDirectory(prefix='hrns-native-broker-',dir='/tmp') as temporary:
            result=run(plan,task,Path(temporary)/'parent',execute=execute)
            self.assertTrue(result['passed'],json.dumps(result))
            self.assertEqual(result['aggregate_budget']['requests'],4)
            self.assertEqual(result['aggregate_budget']['tokens'],8)
            self.assertEqual(lifetimes,[dict(assigned_requests=20,assigned_tokens=64000),
                                        dict(assigned_requests=19,assigned_tokens=63998)])
            self.assertEqual(len(provider_calls),4)
            self.assertFalse(result['checkpoint_grading']['functional']['passed'])
            self.assertTrue(result['grading']['functional']['passed'])
            self.assertTrue(all(a['measurement_qualified'] for a in result['attempts']))
            self.assertTrue(result['facts']['parent_memory_observed'])
            if os.environ.get('HRNS_NATIVE_BROKER_OUTPUT'):
                with Path(os.environ['HRNS_NATIVE_BROKER_OUTPUT']).open('x') as f:json.dump(result,f,indent=2)


if __name__=='__main__':unittest.main()
