import copy,json,tempfile,unittest,platform,sys
from pathlib import Path
from unittest.mock import patch
from registered_native_campaign import checked,run
from registered_four_client_comparison import NATIVE_KIND,NATIVE_REPEATED_KIND,PROTOCOL_KIND,protocol_order,protocol_settings,tasks_for,native_order,native_repeated_order,order,settings,task_inputs,verify as verify_plan,ROOT
from native_coding_trial import _execute,execute
from four_client_acceptance import contract

class RegisteredNative(unittest.TestCase):
    def test_four_clients_same_family_and_existing_sixty_unchanged(self):
        schedule,cap=settings(NATIVE_KIND)
        self.assertEqual(len(schedule),4);self.assertEqual({r['client'] for r in schedule},{'hrns','pi','opencode','codex'})
        self.assertEqual({(r['task'],r['repeat']) for r in schedule},{('ttl-cache',1)})
        self.assertEqual(cap,dict(requests=256,tokens=8000000,micro_usd=20000000))
        self.assertEqual(len(settings('four_client_repeated_v2')[0]),60)
    def test_protocol_campaign_is_twenty_unique_matched_cells_with_fixed_allowance(self):
        from coding_protocol_v2 import ALIASES,PROMPT
        from grading_transport import VOLUME
        schedule,cap=settings(PROTOCOL_KIND)
        self.assertEqual(schedule,protocol_order())
        self.assertEqual(len(schedule),20)
        self.assertEqual(len({(r['task'],r['client'],r['repeat']) for r in schedule}),20)
        self.assertEqual({r['task'] for r in schedule},set(ALIASES))
        self.assertEqual({r['repeat'] for r in schedule},{1})
        self.assertEqual([r['client'] for r in schedule[:4]],['hrns','pi','opencode','codex'])
        self.assertEqual({r['task'] for r in schedule[:4]},{'ttl-cache-protocol-v2'})
        self.assertEqual(cap,dict(requests=1280,tokens=40000000,micro_usd=100000000))
        self.assertEqual(protocol_settings(),dict(prompt=PROMPT,grading_transport=VOLUME))
        self.assertEqual(set(task_inputs(tasks_for(PROTOCOL_KIND))),set(ALIASES))
    def test_protocol_prompt_and_transport_cannot_be_missing_or_overridden(self):
        original=json.loads((ROOT/'eval/evidence/four-client-native-registration-v2-20261116/plan.json').read_text())
        original.update(kind=PROTOCOL_KIND,order=protocol_order(),campaign=settings(PROTOCOL_KIND)[1],
            platform=platform.platform(),python=sys.version,task_inputs=task_inputs(tasks_for(PROTOCOL_KIND)),**protocol_settings())
        for field in ['prompt','grading_transport']:
            for value in [None,'wrong']:
                with self.subTest(field=field,value=value),tempfile.TemporaryDirectory(dir=ROOT/'eval/evidence') as tmp:
                    plan=copy.deepcopy(original)
                    if value is None:plan.pop(field)
                    else:plan[field]=value
                    path=Path(tmp)/'plan.json';path.write_text(json.dumps(plan))
                    with self.assertRaisesRegex(ValueError,'frozen protocol setting differs: '+field):verify_plan(path,pushed=False)
    def test_new_repeated_order_reuses_qualification_without_adding_trials(self):
        schedule,cap=settings(NATIVE_REPEATED_KIND)
        self.assertEqual(schedule[:4],native_order())
        self.assertEqual(len(schedule),60)
        identity=lambda row:(row['task'],row['client'],row['repeat'])
        self.assertEqual(sorted(map(identity,schedule)),sorted(map(identity,order())))
        self.assertEqual(len(set(map(identity,schedule))),60)
        self.assertEqual(cap,dict(requests=3840,tokens=120000000,micro_usd=300000000))
    def test_repeated_kind_uses_the_same_checked_once_only_entry(self):
        p={'kind':NATIVE_REPEATED_KIND,'order':native_repeated_order(),'qualification_prefix':4}
        with tempfile.TemporaryDirectory() as tmp,patch('registered_native_campaign.verify',return_value=(p,{'registration_gates_clear':True})),patch('registered_native_campaign._control',return_value={'executed_slots':0}) as start:
            root=Path(tmp);plan=root/'plan.json';plan.write_text('{}')
            self.assertEqual(run(plan,root/'one'),{'executed_slots':0})
            self.assertEqual(start.call_args.kwargs['mode'],'live')
            self.assertEqual(start.call_args.args[0]['qualification_prefix'],4)
            with self.assertRaises(FileExistsError):run(plan,root/'two')
            self.assertEqual(start.call_count,1)
    def test_repeated_prefix_cannot_be_removed_or_changed(self):
        original=json.loads((ROOT/'eval/evidence/four-client-native-registration-v2-20261116/plan.json').read_text())
        original.update(kind=NATIVE_REPEATED_KIND,order=native_repeated_order(),campaign=settings(NATIVE_REPEATED_KIND)[1],
            platform=platform.platform(),python=sys.version,task_inputs=task_inputs())
        for prefix in [None,0,True,4.0,5]:
            with self.subTest(prefix=prefix),tempfile.TemporaryDirectory(dir=ROOT/'eval/evidence') as tmp:
                p=copy.deepcopy(original)
                if prefix is not None:p['qualification_prefix']=prefix
                path=Path(tmp)/'plan.json';path.write_text(json.dumps(p))
                with self.assertRaisesRegex(ValueError,'fixed four-cell qualification prefix'):
                    verify_plan(path,pushed=False)
    def test_held_or_old_registration_never_starts_or_claims(self):
        for kind,clear in [(NATIVE_KIND,False),(NATIVE_REPEATED_KIND,False),('four_client_repeated_v2',True)]:
            with tempfile.TemporaryDirectory() as tmp,patch('registered_native_campaign.verify',return_value=({'kind':kind},{'registration_gates_clear':clear})),patch('registered_native_campaign._control') as start:
                root=Path(tmp);plan=root/'plan.json';plan.write_text('{}')
                with self.assertRaises(ValueError):run(plan,root/'output')
                start.assert_not_called();self.assertEqual(list(root.iterdir()),[plan])
    def test_one_invocation_even_after_crash_and_different_output(self):
        p={'kind':NATIVE_KIND,'order':native_order()}
        with tempfile.TemporaryDirectory() as tmp,patch('registered_native_campaign.checked',return_value=p),patch('registered_native_campaign._control',side_effect=RuntimeError('crash')) as start:
            root=Path(tmp);plan=root/'plan.json';plan.write_text('{}')
            with self.assertRaises(RuntimeError):run(plan,root/'one')
            with self.assertRaises(FileExistsError):run(plan,root/'two')
            self.assertEqual(start.call_count,1)
            claim=json.loads((root/'native-execution-claim.json').read_text())
            self.assertEqual(claim['output'],str((root/'one').resolve()))
    def test_gate_is_rechecked_during_campaign_and_exact_live_adapter_selected(self):
        p={'kind':NATIVE_KIND,'order':native_order()}
        def campaign(plan,order,output,*,verify,executor,mode):
            self.assertEqual(mode,'live');self.assertIs(executor,_execute)
            self.assertTrue(verify())
            with patch('registered_native_campaign.checked',side_effect=ValueError('new pause')):
                with self.assertRaises(ValueError):verify()
            return {'executed_slots':0}
        with tempfile.TemporaryDirectory() as tmp,patch('registered_native_campaign.checked',return_value=copy.deepcopy(p)),patch('registered_native_campaign._control',side_effect=campaign):
            root=Path(tmp);plan=root/'plan.json';plan.write_text('{}')
            self.assertEqual(run(plan,root/'output'),{'executed_slots':0})
    def test_live_adapter_uses_native_transport_and_keeps_cost_class_separate(self):
        slot=dict(task='ttl-cache',client='hrns',repeat=1)
        with tempfile.TemporaryDirectory() as tmp,patch('native_coding_trial.cell',return_value={'status':'inconclusive'}) as cell,patch('native_coding_trial.project',side_effect=ValueError()),patch('native_coding_trial.ledger_usage',return_value=dict(known_tokens=10,known_micro_usd=20,unresolved_reserved_tokens=30)):
            root=Path(tmp);r=_execute(slot,root,{},root/'wallet',contract('ttl-cache',64,2000000),run_id='one',verify=lambda:True,mode='live')
            self.assertFalse(cell.call_args.args[5]);self.assertEqual(cell.call_count,1)
            self.assertEqual(r['status'],'inconclusive');self.assertEqual(r['known_micro_usd'],20)
            self.assertEqual(r['cost_basis'],'frozen_uniform_equivalent_not_invoice')
            with self.assertRaises(ValueError):execute(slot,root,{},root/'wallet',{},run_id='two',verify=lambda:True,mode='live')
if __name__=='__main__':unittest.main()
