"""ABBA orchestration controls; no real provider or candidate launches."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from live_goal_envelope_delta import execute,validate_envelope,ORDER,LIMITS,TOTAL


class EnvelopeDelta(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.registration=self.root/'plan.json';self.registration.write_text('{}')
        self.plan=dict(kind='native_goal_envelope_delta_v1',cells=[dict(id=i,arm=a) for i,a in ORDER],campaign=TOTAL,
            attempts_per_cell=1,common=dict(limits=LIMITS),binaries=dict(baseline='/baseline',candidate='/candidate'),
            output=str(self.root/'out'),working_directory=str(self.root/'work'))

    def test_frozen_order_same_environment_partitioned_budget_and_no_replay(self):
        calls=[]
        def cell(path,config):
            calls.append(config)
            return dict(status='not_accepted',accepted=False,usage_upper=dict(requests=3,tokens=45,micro_usd=100),unresolved_requests=0,campaign_halted=False,accounting_drained=True,final_accounting_drained=True,socket_directory_removed=True,broker_exit=0)
        result=execute(self.registration,self.plan,cell_executor=cell)
        self.assertEqual([c['binary'] for c in calls],['/baseline','/candidate','/candidate','/baseline'])
        self.assertEqual(len(calls),4);self.assertFalse(result['stopped'])
        for c in calls:self.assertEqual(c['limits'],LIMITS)
        for key in TOTAL:self.assertEqual(sum(c['limits'][key] for c in calls),TOTAL[key])
        self.assertEqual(calls[0]['output'],str(self.root/'out/baseline-1'))
        with self.assertRaises(FileExistsError):execute(self.registration,self.plan,cell_executor=cell)
        self.assertEqual(len(calls),4)

    def test_unknown_or_missing_accounting_stops_and_keeps_unexercised_cells(self):
        for mode in ('unknown','missing','excess','missing_cleanup','inconsistent_acceptance','exception'):
            with self.subTest(mode=mode):
                plan=copy.deepcopy(self.plan);plan['output']=str(self.root/mode);calls=[]
                def cell(path,config):
                    calls.append(config)
                    if mode=='exception':raise RuntimeError('uncertain')
                    result=dict(status='not_accepted',accepted=False,usage_upper=dict(requests=3,tokens=45,micro_usd=100),unresolved_requests=0,campaign_halted=False,accounting_drained=True,final_accounting_drained=True,socket_directory_removed=True,broker_exit=0)
                    if mode=='unknown':result['unresolved_requests']=1
                    if mode=='missing':del result['usage_upper']
                    if mode=='missing_cleanup':del result['final_accounting_drained']
                    if mode=='inconsistent_acceptance':result['accepted']=True
                    if mode=='excess':result['usage_upper']['micro_usd']=LIMITS['micro_usd']+1
                    return result
                result=execute(self.registration,plan,cell_executor=cell)
                self.assertTrue(result['stopped']);self.assertEqual(len(calls),1)
                self.assertFalse(result['cells']['baseline-1']['accepted'])
                self.assertEqual(len(result['cells']),4)
                self.assertTrue(all(result['cells'][i]['status']=='unexercised_after_campaign_stop' for i,_ in ORDER[1:]))
                self.assertEqual(json.loads((Path(plan['output'])/'result.json').read_text()),result)

    def test_unregistered_kind_refuses_before_launch(self):
        with self.assertRaises(ValueError):validate_envelope(dict(kind='unsupported',common={}))


import os
import shutil
import sys
from types import SimpleNamespace
from live_native_parent import execute as native_cell
from probe_clients import ROOT


@unittest.skipUnless(sys.platform=='darwin' and os.environ.get('HRNS_NATIVE_PARENT_IMAGE') and os.environ.get('HRNS_ENVELOPE_BASELINE_BINARY'),
                     'explicit two-binary native ABBA qualification')
class NativeABBA(unittest.TestCase):
    def test_both_real_binaries_share_the_same_scripted_runner_without_accepting_stub(self):
        with tempfile.TemporaryDirectory(prefix='hrns-envelope-abba-',dir='/tmp') as temporary:
            root=Path(temporary).resolve();auth=root/'auth';auth.mkdir(mode=0o700)
            account=dict(client_id='synthetic',subject='synthetic',access_token='SYNTHETIC_ABBA_CREDENTIAL',
                refresh_token='SYNTHETIC_REFRESH',expires_at=__import__('time').time()+3600,
                scopes=['openid','resource.invoke','chatgpt.tokens.use.direct'])
            (auth/'account.json').write_text(json.dumps(account));(auth/'account.json').chmod(0o600)
            observations=[]
            class Scripted:
                def __init__(self,*args):self.native=SimpleNamespace(timeout=1);self.calls=[]
                def complete(self,body):
                    self.calls.append(body);observations.append(body)
                    args=dict(items=[dict(id='work',description='Fixture only',status='pending' if len(self.calls)<3 else 'done',evidence='Fixture observation')])
                    if len(self.calls)>2:args['finish']='Synthetic complete claim; business stub still fails.'
                    name='exec' if len(self.calls)==1 else 'plan'
                    if name=='exec':args=dict(argv=['cargo','build','--offline'])
                    return dict(id='resp_'+str(len(self.calls)),model='gpt-6-luna',status='completed',
                        output=[dict(type='function_call',id='fc_'+str(len(self.calls)),call_id='call_'+str(len(self.calls)),name=name,namespace='hrns',arguments=json.dumps(args))],
                        usage=dict(input_tokens=5,output_tokens=10,total_tokens=15))
            common=dict(seed='eval/sustained_goal/task-development-envelope-delta/seed',environment_note='Scripted ABBA qualification only.',
                model='gpt-6-luna',limits=dict(requests=6,tokens=3000000,micro_usd=1000000),
                prices_upper=dict(input=100000,cached=10000,cache_write=125000,output=500000),input_bound=1050000,max_output=128,
                native_timeout=5,transport_timeout=6,executor=dict(docker=shutil.which('docker'),image=os.environ['HRNS_NATIVE_PARENT_IMAGE'],wall=45,memory_mib=1024,quota_mib=256,quota_inodes=20000),
                worker=dict(requests=2,tokens=1000),model_options=dict(reasoning_effort='low',reasoning_summary='auto',verbosity='low'),
                goal=dict(max_iterations=3,max_requests=6,token_threshold=3000000,duration=120,iteration_seconds=60),grade_stage=3,dependency_mirror=None)
            plan=dict(kind='fixture_ABBA',common=common,cells=[dict(id=i,arm=a) for i,a in ORDER],
                binaries=dict(baseline=os.environ['HRNS_ENVELOPE_BASELINE_BINARY'],candidate=str(ROOT/'target/debug/hrns')),
                output=str(root/'out'),working_directory=str(root/'work'))
            registration=root/'fixture.json';registration.write_text(json.dumps(plan))
            def launch(path,config):return native_cell(path,config,upstream_factory=Scripted,auth_directory=auth)
            result=execute(registration,plan,cell_executor=launch)
            self.assertFalse(result['stopped'],result)
            self.assertEqual(len(observations),12)
            for identity,arm in ORDER:
                cell=result['cells'][identity]
                self.assertEqual(cell['status'],'not_accepted');self.assertFalse(cell['accepted'])
                self.assertEqual(cell['terminal']['goal_progress']['iterations'],2)
                self.assertEqual(cell['usage_upper']['requests'],3)
                self.assertTrue(cell['socket_directory_removed'])
                cleanup=json.loads((root/'out'/identity/'executor/cleanup.json').read_text())
                self.assertTrue(cleanup['cleanup_confirmed']);self.assertEqual(cleanup['journal_status'],'removed')
            with self.assertRaises(FileExistsError):execute(registration,plan,cell_executor=launch)
            self.assertEqual(len(observations),12)
            for p in (root/'out').rglob('*'):
                if p.is_file():self.assertNotIn(b'SYNTHETIC_ABBA_CREDENTIAL',p.read_bytes())
            if os.environ.get('HRNS_ENVELOPE_DELTA_EVIDENCE'):
                shutil.copytree(root/'out',os.environ['HRNS_ENVELOPE_DELTA_EVIDENCE'])
