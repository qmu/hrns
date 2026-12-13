import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from budget import Budget
from native_coding_trial import ledger_usage,execute
from four_client_acceptance import contract

class Trial(unittest.TestCase):
    def setup_ledger(self,root):
        plan=dict(prices=dict(input=1000000,cached=1000000,cache_write=1000000,output=1000000),
            campaign=dict(tokens=10000,micro_usd=10000,requests=20),per_run=dict(tokens=10000,micro_usd=10000,requests=20))
        path=root/'wallet.sqlite';wallet=Budget(path,plan['prices'],plan['campaign'],plan['per_run'])
        wallet.reserve('one','run',100,50);wallet.settle('one',dict(input=20,cached=3,cache_write=2,output=5))
        wallet.reserve('two','run',100,50)
        raw=dict(usage_upper=wallet.totals('run'),unresolved=1,status='inconclusive',timings_seconds=dict(total_before_result_write=2))
        wallet.close();return plan,path,raw
    def test_mixed_settled_failure_spend_and_unknown_reserve_are_separate(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan,path,raw=self.setup_ledger(Path(tmp));before=path.read_bytes()
            self.assertEqual(ledger_usage(path,'run',plan,raw),dict(known_tokens=30,known_micro_usd=30,unresolved_reserved_tokens=150))
            self.assertEqual(path.read_bytes(),before)
    def test_corrupt_or_missing_ledger_is_unknown_without_creation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);plan,path,raw=self.setup_ledger(root)
            changed=dict(raw,usage_upper=dict(tokens=0,micro_usd=0,requests=0))
            self.assertTrue(all(v is None for v in ledger_usage(path,'run',plan,changed).values()))
            path=root/'absent.sqlite'
            self.assertTrue(all(v is None for v in ledger_usage(path,'run',plan,raw).values()));self.assertFalse(path.exists())
    def test_projection_exception_retains_known_failure_cost_without_retry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);plan,path,raw=self.setup_ledger(root)
            slot=dict(task='csv-record',client='hrns',repeat=1)
            with patch('native_coding_trial.cell',return_value=raw) as native,patch('native_coding_trial.project',side_effect=ValueError('bad evidence')):
                r=execute(slot,root,plan,path,contract('csv-record',64,2000000),run_id='run',verify=lambda:True)
            self.assertEqual(native.call_count,1);self.assertEqual(r['status'],'inconclusive')
            self.assertEqual(r['known_micro_usd'],30);self.assertEqual(r['unresolved_reserved_tokens'],150)
            self.assertTrue((root/'projection-error.json').exists())
    def test_live_or_unverified_execution_refuses_before_native_start(self):
        slot=dict(task='csv-record',client='hrns',repeat=1)
        for options in (dict(mode='live',verify=lambda:True),dict(mode='synthetic',verify=lambda:False)):
            with tempfile.TemporaryDirectory() as tmp,patch('native_coding_trial.cell') as native:
                root=Path(tmp)
                with self.assertRaises(ValueError):execute(slot,root,{},root/'wallet',contract('csv-record',64,2000000),run_id='run',**options)
                native.assert_not_called();self.assertEqual(list(root.iterdir()),[])
if __name__=='__main__':unittest.main()
