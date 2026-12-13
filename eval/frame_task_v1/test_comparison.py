import json
import tempfile
from pathlib import Path
import unittest
from .comparison import CLIENTS, MARKER, classify, design, stable_hash, summarize, validate_design, verify_files


def accepted(client='pi', tokens=100):
    return dict(client=client, budget=dict(requests=4,tokens=tokens,estimated=False,halted=False), settlements=4,
        cleanup_confirmed=True,runtime_unchanged=True,frontend_bundle_matches=True,model_identity_matches=True,
        relay_parent_counts_match=True,parent_policy_matches=True,client_usage_reconciles=True,final_source_test_counts=[5],independent_grade_accepted=True,
        public_inputs_preserved=True,native_completed=True,final_text=MARKER,candidate_exit_code=0,
        timed_out=False,oom_killed=False,output_truncated=False)


class ProspectiveFrameComparison(unittest.TestCase):
    def test_exact_design_and_budget_arithmetic(self):
        plan=design();self.assertTrue(validate_design(plan));limits=plan['limits'];budget=plan['budget']
        self.assertEqual((limits['input_token_bound']+limits['max_output_tokens'])*limits['requests'],limits['max_tokens'])
        self.assertEqual(limits['max_tokens']*5,budget['campaign_token_threshold'])
        self.assertAlmostEqual(budget['campaign_token_threshold']*15/1e6,budget['assumed_bound_accounting_equivalent_usd'])
        self.assertFalse(budget['financial_hard_cap'])
        self.assertEqual(stable_hash(plan),stable_hash(json.loads(json.dumps(plan))))

    def test_changed_order_model_deadline_budget_and_bool_limits_refuse(self):
        for key,value in [('order',list(reversed(CLIENTS))),('attempts_per_client',True),('minimum_final_source_tests',4),('stop_policy','retry')]:
            p=design();p[key]=value
            with self.assertRaises(ValueError):validate_design(p)
        for section,key,value in [('limits','requests',9),('limits','provider_timeout_secs',45),('model','thinking','adaptive'),('budget','financial_hard_cap',True)]:
            p=design();p[section][key]=value
            with self.assertRaises(ValueError):validate_design(p)

    def test_acceptance_requires_every_gate_and_final_source_tests(self):
        self.assertEqual(classify(accepted()),'accepted')
        for key in ['independent_grade_accepted','public_inputs_preserved','native_completed']:
            r=accepted();r[key]=False;self.assertEqual(classify(r),'rejected')
        for checks in [[],[True],[4],['5'],None]:
            r=accepted();r['final_source_test_counts']=checks;self.assertEqual(classify(r),'rejected')
        for key,value in [('candidate_exit_code',False),('candidate_exit_code',1),('final_text',None),('final_text','claimed '+MARKER),('timed_out',True),('oom_killed',True),('output_truncated',True)]:
            r=accepted();r[key]=value;self.assertEqual(classify(r),'rejected')

    def test_unknown_usage_cleanup_or_identity_stop_campaign(self):
        for key in ['cleanup_confirmed','runtime_unchanged','frontend_bundle_matches','model_identity_matches','relay_parent_counts_match','parent_policy_matches','client_usage_reconciles']:
            r=accepted();r[key]=False;self.assertEqual(classify(r),'inconclusive')
        for field,value in [('estimated',True),('halted',True),('requests',True),('tokens',True),('tokens',-1),('tokens',557057)]:
            r=accepted();r['budget'][field]=value;self.assertEqual(classify(r),'inconclusive')
        r=accepted();r['budget']['requests']=1;r['settlements']=True
        self.assertEqual(classify(r),'inconclusive')
        r=accepted();r['settlements']=3
        report=summarize([r]);self.assertTrue(report['campaign_stopped'])
        self.assertEqual([row['status'] for row in report['rows']],['inconclusive']+['unexercised']*4)
        with self.assertRaises(ValueError):summarize([r,accepted('codex')])

    def test_failed_cost_stays_and_only_equally_accepted_pairs_get_ratio(self):
        records=[accepted(client,tokens=100) for client in CLIENTS]
        records[2]['budget']['tokens']=50
        records[0]['independent_grade_accepted']=False
        report=summarize(records);self.assertFalse(report['general_rank_established'])
        self.assertEqual(report['rows'][0]['budget']['tokens'],100)
        self.assertNotIn('hrns_to_peer_tokens',report['comparisons'][0])
        self.assertEqual(report['comparisons'][1]['hrns_to_peer_tokens'],.5)
        with self.assertRaises(ValueError):summarize([accepted('hrns')])
        with self.assertRaises(ValueError):summarize(records+[accepted()])

    def test_draft_without_frozen_launch_sources_and_runtime_cannot_execute(self):
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaisesRegex(ValueError,'not registered'):verify_files(design(),Path(temporary))

    def test_pushed_bytes_cannot_differ_from_frozen_local_plan(self):
        import hashlib
        import io
        import tarfile
        from unittest.mock import patch
        from .comparison import verify_pushed
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);plan_path=root/'plan.json'
            plan=dict(design(),sources={'source.py':hashlib.sha256(b'current').hexdigest()})
            plan_path.write_text(json.dumps(plan))
            def archive(source):
                out=io.BytesIO()
                with tarfile.open(fileobj=out,mode='w') as tree:
                    for name,data in [('source.py',source),('plan.json',plan_path.read_bytes())]:
                        member=tarfile.TarInfo(name);member.size=len(data);tree.addfile(member,io.BytesIO(data))
                return out.getvalue()
            with patch('frame_task_v1.comparison.verify_files'),patch('frame_task_v1.comparison.subprocess.check_output',return_value=archive(b'current')):
                self.assertEqual(verify_pushed(plan_path,root),plan)
            with patch('frame_task_v1.comparison.verify_files'),patch('frame_task_v1.comparison.subprocess.check_output',return_value=archive(b'older')):
                with self.assertRaisesRegex(ValueError,'differs'):verify_pushed(plan_path,root)

    def test_future_launch_requires_each_frozen_input_not_a_readiness_claim(self):
        import hashlib
        from effective_frontend import FILES
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);source=root/'source.py';source.write_text('source')
            runtime=root/'runtime';runtime.write_text('executable placeholder')
            p=dict(design(),status='registered_finite_trial',sources={'source.py':hashlib.sha256(source.read_bytes()).hexdigest()},
                runtimes={str(runtime):hashlib.sha256(runtime.read_bytes()).hexdigest()},
                frontend_bundles={c:dict(kind='rendered_frontend_v1',client=c,files={name:'a'*64 for name in FILES[c]},configuration_sha256='b'*64) for c in CLIENTS},
                implementation_complete=True)
            with self.assertRaisesRegex(ValueError,'runner not frozen'):verify_files(p,root)
            p['sources']['source.py']='0'*64
            with self.assertRaisesRegex(ValueError,'mismatch'):verify_files(p,root)

    def test_runtime_tree_hash_includes_file_names_bytes_and_symlink_targets(self):
        from .comparison import runtime_tree_hash
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)/'tree';root.mkdir();(root/'entry.js').write_text('original')
            before=runtime_tree_hash(root);(root/'entry.js').write_text('changed')
            self.assertNotEqual(runtime_tree_hash(root),before)
            no_link=runtime_tree_hash(root)
            (root/'alias').symlink_to('entry.js');with_link=runtime_tree_hash(root)
            self.assertNotEqual(with_link,no_link)
            (root/'alias').unlink();(root/'outside').symlink_to(Path(temporary)/'external')
            (Path(temporary)/'external').write_text('outside')
            with self.assertRaisesRegex(ValueError,'escapes'):runtime_tree_hash(root)
