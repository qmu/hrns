import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import full_guidance_ab as ab
from registered_four_client_comparison import TASKS

class GuidanceAB(unittest.TestCase):
    def test_two_repetitions_reverse_each_family_pair_without_duplicates(self):
        rows=ab.schedule();self.assertEqual(len(rows),20)
        for task in TASKS:
            selected=[r for r in rows if r['task']==task]
            self.assertEqual(len(selected),4)
            self.assertEqual([r['client'] for r in selected[:2]],[r['client'] for r in selected[2:]][::-1])
            self.assertEqual({(r['client'],r['repeat']) for r in selected},{(a,r) for a in ab.ARMS for r in (1,2)})
    def test_protocol_schedule_keeps_twenty_balanced_cells_and_original_schedule(self):
        from coding_protocol_v2 import ALIASES,PROMPT
        from grading_transport import VOLUME
        rows=ab.schedule(ab.PROTOCOL_KIND)
        self.assertEqual(len(rows),20)
        self.assertEqual({r['task'] for r in rows},set(ALIASES))
        for task in ALIASES:
            selected=[r for r in rows if r['task']==task]
            self.assertEqual([r['client'] for r in selected[:2]],[r['client'] for r in selected[2:]][::-1])
            self.assertEqual({(r['client'],r['repeat']) for r in selected},{(a,r) for a in ab.ARMS for r in (1,2)})
        self.assertEqual({r['task'] for r in ab.schedule()},set(TASKS))
        self.assertEqual(ab.protocol_settings(),dict(prompt=PROMPT,grading_transport=VOLUME))
        with self.assertRaises(ValueError):ab.schedule('unknown')
    def test_protocol_refuses_prompt_transport_and_runtime_overrides_before_execution(self):
        from run_coding_comparison_v1 import ROOT
        for key in ['prompt','grading_transport','coding_plugin','coding_plugins','coding_efforts','qualification_empty_auth']:
            with self.subTest(key=key),tempfile.TemporaryDirectory(dir=ROOT/'eval/evidence') as tmp:
                plan=dict(kind=ab.PROTOCOL_KIND,**ab.protocol_settings());plan[key]='wrong'
                path=Path(tmp)/'plan.json';path.write_text(json.dumps(plan))
                with self.assertRaisesRegex(ValueError,'protocol setting|runtime override'):ab.check(path,pushed=False)
        with tempfile.TemporaryDirectory(dir=ROOT/'eval/evidence') as tmp:
            path=Path(tmp)/'plan.json';path.write_text(json.dumps(dict(kind=ab.KIND,**ab.protocol_settings())))
            with self.assertRaisesRegex(ValueError,'new protocol registration'):ab.check(path,pushed=False)
    def test_protocol_native_adapter_preserves_prompt_transport_and_arm_identity(self):
        tasks=ab.tasks_for(ab.PROTOCOL_KIND)
        plan=dict(order=ab.schedule(ab.PROTOCOL_KIND),prices=dict.fromkeys(('input','cached','cache_write','cache_write_12h','output'),1650000),
            per_run=ab.PER_RUN,campaign=ab.CEILING,input_bound=1050000,reservation_output=128000,
            arm_frontend_bundles={a:{} for a in ab.ARMS},task_contracts=dict.fromkeys(tasks,{}),**ab.protocol_settings())
        calls=[]
        def execute(slot,directory,effective,*args,**kwargs):
            calls.append((slot,effective));self.assertEqual(slot['client'],'hrns')
            for key,value in ab.protocol_settings().items():self.assertEqual(effective[key],value)
            return dict(slot,status='accepted',known_tokens=100,known_micro_usd=165,
                unresolved_reserved_tokens=0,cost_basis='synthetic_fixture_equivalent_not_invoice')
        with tempfile.TemporaryDirectory() as tmp:
            result=ab.control(plan,Path(tmp)/'run',lambda:True,executor=execute)
        self.assertEqual(len(calls),20);self.assertEqual(result['executed_slots'],20)
        self.assertEqual([r['client'] for r in result['rows']],[r['client'] for r in plan['order']])
        self.assertEqual([bool(p['coding_plugins']) for _,p in calls],[r['client']=='concise' for r in plan['order']])
    def test_only_candidate_loads_recipe_and_bundles_are_bound(self):
        plan=dict(arm_frontend_bundles={a:{'arm':a} for a in ab.ARMS},model='same')
        before=copy.deepcopy(plan)
        for arm in ab.ARMS:
            selected=ab.arm_plan(plan,arm)
            self.assertEqual(selected['expected_frontend_bundles'],{'hrns':{'arm':arm}})
            self.assertEqual(len(selected['coding_plugins']),int(arm=='concise'))
            self.assertEqual(selected['model'],'same')
        self.assertEqual(plan,before)
        with self.assertRaises(ValueError):ab.arm_plan(plan,'other')
    def test_native_identity_and_failed_costs_survive_stopping_without_retry(self):
        plan=dict(order=ab.schedule(),prices=dict.fromkeys(('input','cached','cache_write','cache_write_12h','output'),1650000),
            per_run=ab.PER_RUN,campaign=ab.CEILING,input_bound=1050000,reservation_output=128000,
            arm_frontend_bundles={a:{} for a in ab.ARMS},task_contracts=dict.fromkeys(TASKS,{}))
        calls=[]
        def execute(slot,directory,effective,*args,**kwargs):
            calls.append((slot,effective,kwargs))
            self.assertEqual(slot['client'],'hrns')
            return dict(slot,status='rejected' if len(calls)==1 else 'inconclusive',known_tokens=100,
                known_micro_usd=165,unresolved_reserved_tokens=0,cost_basis="synthetic_fixture_equivalent_not_invoice")
        with tempfile.TemporaryDirectory() as tmp:
            result=ab.control(plan,Path(tmp)/'run',lambda:True,executor=execute)
        self.assertEqual(len(calls),2);self.assertEqual(result['executed_slots'],2)
        self.assertEqual(result['rows'][0]['known_tokens'],100)
        self.assertEqual([r['client'] for r in result['rows'][:2]],[r['client'] for r in plan['order'][:2]])
        self.assertTrue(all(r['status']=='unexercised' for r in result['rows'][2:]))
        self.assertEqual(calls[0][2]['mode'],'synthetic')
        self.assertNotEqual(calls[0][2]['run_id'],calls[1][2]['run_id'])
    def test_live_claim_blocks_second_invocation_even_after_crash(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);path=root/'plan.json';path.write_text('{}')
            with patch.object(ab,'check',return_value={}),patch.object(ab,'control',side_effect=RuntimeError('crash')) as start:
                with self.assertRaises(RuntimeError):ab.live(path,root/'one')
                with self.assertRaises(FileExistsError):ab.live(path,root/'two')
                self.assertEqual(start.call_count,1)
                self.assertEqual(start.call_args.kwargs['mode'],'live')

if __name__=='__main__':unittest.main()
