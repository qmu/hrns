"""New native parent runner qualification; never calls a real model."""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace
import unittest

from live_native_parent import execute,validate
from probe_clients import ROOT


class Envelope(unittest.TestCase):
    def test_wrong_kind_refuses_before_platform_or_model_work(self):
        with self.assertRaises(ValueError):validate(Path('/unused'),dict(kind='unsupported'))


@unittest.skipUnless(sys.platform=='darwin' and os.environ.get('HRNS_NATIVE_PARENT_IMAGE'), 'explicit native macOS/Docker qualification')
class NativeParentPilot(unittest.TestCase):
    def test_one_submission_product_resume_external_failure_and_closed_wallet(self):
        artifact=os.environ.get('HRNS_NATIVE_PARENT_PILOT_EVIDENCE')
        with tempfile.TemporaryDirectory(prefix='hrns-parent-pilot-',dir='/tmp') as temporary:
            root=Path(temporary).resolve();auth=root/'auth';auth.mkdir(mode=0o700)
            account=dict(client_id='synthetic',subject='synthetic',access_token='SYNTHETIC_CONTROLLER_ONLY',
                refresh_token='SYNTHETIC_REFRESH',expires_at=__import__('time').time()+3600,
                scopes=['openid','resource.invoke','chatgpt.tokens.use.direct'])
            (auth/'account.json').write_text(json.dumps(account));(auth/'account.json').chmod(0o600)
            calls=[]
            class Scripted:
                def __init__(self,*args):self.native=SimpleNamespace(timeout=1)
                def complete(self,body):
                    calls.append(body);args=dict(items=[dict(id='work',description='Fixture inspection',status='pending' if len(calls)==1 else 'done',evidence='Fixture only')])
                    if len(calls)>1:args['finish']='Synthetic completion; business task unimplemented.'
                    return dict(id='resp_'+str(len(calls)),model='gpt-6-luna',status='completed',
                        output=[dict(type='function_call',id='fc_'+str(len(calls)),call_id='call_'+str(len(calls)),name='plan',namespace='hrns',arguments=json.dumps(args))],
                        usage=dict(input_tokens=5,output_tokens=10,total_tokens=15))
            plan=dict(kind='fixture_only',output=str(root/'output'),working_directory=str(root/'work'),
                seed='eval/sustained_goal/task-development-native-goal/seed',environment_note='Scripted runner qualification only.',
                binary=str(ROOT/'target/debug/hrns'),model='gpt-6-luna',limits=dict(requests=6,tokens=3000000,micro_usd=10000000),
                prices_upper=dict(input=100000,cached=10000,cache_write=125000,output=500000),input_bound=1050000,max_output=128,
                native_timeout=5,transport_timeout=6,executor=dict(docker=shutil.which('docker'),image=os.environ['HRNS_NATIVE_PARENT_IMAGE'],wall=45,memory_mib=1024,quota_mib=256,quota_inodes=20000),
                worker=dict(requests=1,tokens=1000),model_options=dict(reasoning_effort='low',reasoning_summary='auto',verbosity='low'),
                goal=dict(max_iterations=3,max_requests=6,token_threshold=3000000,duration=120,iteration_seconds=60),grade_stage=3,dependency_mirror=None)
            registration=root/'fixture-plan.json';registration.write_text(json.dumps(plan))
            result=execute(registration,plan,upstream_factory=Scripted,auth_directory=auth)
            self.assertEqual(result['status'],'not_accepted',result)
            self.assertFalse(result['accepted']);self.assertEqual(result['terminal']['goal_progress']['iterations'],2)
            self.assertEqual(len(calls),2);self.assertEqual(result['usage_upper']['tokens'],30)
            self.assertEqual(result['unresolved_requests'],0);self.assertTrue(result['final_accounting_drained'])
            cleanup=json.loads((root/'output/executor/cleanup.json').read_text())
            self.assertTrue(cleanup['cleanup_confirmed'])
            self.assertFalse(json.loads((root/'output/assessment/grade/result.json').read_text())['grade_pass'])
            with self.assertRaises(FileExistsError):execute(registration,plan,upstream_factory=Scripted,auth_directory=auth)
            self.assertEqual(len(calls),2)
            for file in (root/'output').rglob('*'):
                if file.is_file():self.assertNotIn(b'SYNTHETIC_CONTROLLER_ONLY',file.read_bytes(),str(file))
            if artifact:
                target=Path(artifact);shutil.copytree(root/'output',target)
                (target/'scripted-requests.json').write_text(json.dumps(calls,indent=2))
                (target/'qualification.json').write_text(json.dumps(dict(real_model_requests=0,model_requests=2,
                    native_iterations=2,accepted=False,fixture_prices=True),indent=2))
