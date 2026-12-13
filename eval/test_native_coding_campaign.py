import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from budget import Budget
from native_coding_campaign import control,identity
from registered_four_client_comparison import order
from frame_task_v1.task_registry import comparison_profile


def plan():return dict(model='fixture',client_request_limit=64,native_request_limit=64,input_bound=100,reservation_output=50,
    rust_image=comparison_profile('graph-build')['rust_image'],expected_frontend_bundles={c:{} for c in ['hrns','pi','opencode','codex']},
    prices=dict(input=1000000,cached=1000000,cache_write=1000000,output=1000000),
    per_run=dict(requests=64,tokens=2000,micro_usd=2000),campaign=dict(requests=1000,tokens=100000,micro_usd=100000))

class Campaign(unittest.TestCase):
    def test_qualification_prefix_reaches_shared_wallet_orchestration(self):
        p=plan();p['qualification_prefix']=4;calls=[]
        with tempfile.TemporaryDirectory() as tmp,patch('native_coding_campaign.execute',side_effect=self.executor(calls,reject=True)):
            root=Path(tmp)/'new';report=control(p,order(),root,verify=lambda:True)
            self.assertEqual(len(calls),4)
            self.assertEqual(report['stop']['phase'],'qualification')
            self.assertEqual(sum(row['status']=='unexercised' for row in report['rows']),56)
            self.assertEqual(sum(row['known_tokens'] for row in report['totals'].values()),120)
            self.assertFalse(json.loads((root/'control.json').read_text())['all_accepted'])

    def executor(self,calls,unknown=False,reject=False):
        def execute(slot,directory,p,wallet_path,registered,*,run_id,verify,mode):
            self.assertEqual(mode,'synthetic');self.assertTrue(verify());self.assertEqual(registered['task_name'],slot['task'])
            wallet=Budget(wallet_path,p['prices'],p['campaign'],p['per_run']);wallet.reserve(run_id,run_id,100,50)
            status='accepted';known=30;reserved=0
            if unknown and len(calls)==1:status='inconclusive';known=0;reserved=150
            else:wallet.settle(run_id,dict(input=20,cached=3,cache_write=2,output=5))
            if reject and not calls:status='rejected'
            wallet.close();calls.append(dict(slot))
            return dict(slot,status=status,known_tokens=known,known_micro_usd=known,unresolved_reserved_tokens=reserved,
                cost_basis='synthetic_fixture_equivalent_not_invoice',cell_wall_seconds=1)
        return execute
    def test_all_sixty_use_unique_ids_one_wallet_and_task_contracts(self):
        calls=[];p=plan();original=copy.deepcopy(p)
        with tempfile.TemporaryDirectory() as tmp,patch('native_coding_campaign.execute',side_effect=self.executor(calls,reject=True)):
            root=Path(tmp)/'new';r=control(p,order(),root,verify=lambda:True)
            self.assertEqual(calls,order());self.assertEqual(len(set(map(identity,calls))),60)
            self.assertFalse(r['stopped']);self.assertEqual(r['rows'][0]['status'],'rejected')
            self.assertEqual(sum(t['known_tokens'] for t in r['totals'].values()),1800)
            self.assertEqual(len(json.loads((root/'contracts.json').read_text())),5)
        self.assertEqual(p,original)
    def test_shared_cap_stops_before_fourth_task_or_client_start(self):
        p=plan();p['campaign']['tokens']=210;calls=[]
        with tempfile.TemporaryDirectory() as tmp,patch('native_coding_campaign.execute',side_effect=self.executor(calls)):
            r=control(p,order(),Path(tmp)/'new',verify=lambda:True)
        self.assertEqual(len(calls),3);self.assertEqual(sum(r['status']=='unexercised' for r in r['rows']),57)
        self.assertEqual(r['stop']['phase'],'before_admission')
    def test_unknown_second_preserves_first_cost_and_stops_without_retry(self):
        calls=[]
        with tempfile.TemporaryDirectory() as tmp,patch('native_coding_campaign.execute',side_effect=self.executor(calls,unknown=True)):
            r=control(plan(),order(),Path(tmp)/'new',verify=lambda:True)
        self.assertEqual(len(calls),2);self.assertEqual(r['rows'][0]['known_micro_usd'],30)
        self.assertEqual(r['rows'][1]['unresolved_reserved_tokens'],150)
        self.assertEqual(sum(r['status']=='unexercised' for r in r['rows']),58)
    def test_invalid_or_unverified_control_creates_no_wallet_and_starts_no_cell(self):
        for mode in ('live','duplicate','image','verification'):
            p=plan();schedule=order()
            if mode=='live':p['qualification_empty_auth']=True
            if mode=='duplicate':schedule.append(schedule[0])
            if mode=='image':p['rust_image']='different'
            with tempfile.TemporaryDirectory() as tmp,patch('native_coding_campaign.execute') as start:
                root=Path(tmp)/'new'
                with self.assertRaises(ValueError):control(p,schedule,root,verify=lambda:mode!='verification')
                self.assertFalse(root.exists());start.assert_not_called()
if __name__=='__main__':unittest.main()
