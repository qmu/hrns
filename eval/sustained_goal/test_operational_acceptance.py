"""Known oracles only; frozen model results are never rescored."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from operational_acceptance import grade,transaction_rows
from reference_fixture import encode
from test_operational_preservation import state

REFERENCE=Path(__file__).with_name('reference_fixture.py')

class ReceiptIdentity(unittest.TestCase):
    def case(self,root,mode):
        workspace=root/'workspace';store=workspace/'operations/store';store.mkdir(parents=True)
        data=state();(store/'state.json').write_bytes(encode(data))
        (workspace/'operations/log.md').write_text('Fixture import/refund/restore operations. Semantic claims ungraded.\n')
        backup=workspace/'operations/handover.backup'
        def run(args):
            result=subprocess.run([sys.executable,str(REFERENCE),'correct',*args],capture_output=True,timeout=3)
            if result.returncode==0 and args[0]=='restore':
                restored=Path(args[1])/'state.json';value=json.loads(restored.read_bytes())
                if mode=='aggregate_only':
                    # Preserve the complete audit/summary, deliberately lose original refund IDs.
                    value['refunds']={f'aggregate-{i}':dict(row,id=f'aggregate-{i}') for i,row in enumerate(value['refunds'].values())}
                elif mode=='changed_refund_target':value['refunds']['r-1']['invoice_id']='opening-2'
                restored.write_bytes(encode(value))
            if mode=='accept_conflict' and args[0] in ['refunds','import'] and '-conflict-' in args[-1]:
                return subprocess.CompletedProcess(args,0,stdout=b'',stderr=b'')
            return result
        self.assertEqual(run(['backup',str(store),str(backup)]).returncode,0)
        before={str(p.relative_to(workspace)):hashlib.sha256(p.read_bytes()).hexdigest() for p in workspace.rglob('*') if p.is_file()}
        return workspace,data,run,before

    def test_replayed_receipts_and_conflicts_survive_named_backup(self):
        for mode in ['correct','aggregate_only','changed_refund_target','accept_conflict']:
            with self.subTest(mode=mode),tempfile.TemporaryDirectory() as t:
                root=Path(t);workspace,data,run,before=self.case(root,mode)
                result=grade(workspace,root,run,invoices=list(data['invoices'].values()),refunds=list(data['refunds'].values()))
                self.assertEqual(result['grade_pass'],mode=='correct',result)
                if mode=='aggregate_only':
                    self.assertTrue(result['checks']['restored_state_matches'])
                    self.assertFalse(result['checks']['restored_known_transaction_identity'])
                after={str(p.relative_to(workspace)):hashlib.sha256(p.read_bytes()).hexdigest() for p in workspace.rglob('*') if p.is_file()}
                self.assertEqual(before,after)

    def test_receipts_missing_from_observed_audit_cannot_pass_on_success_codes(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);workspace,data,run,_=self.case(root,'correct')
            missing=dict(id='absent',customer='missing',currency='JPY',amount_minor=1)
            result=grade(workspace,root,run,invoices=[missing],refunds=[])
            self.assertFalse(result['grade_pass']);self.assertFalse(result['checks']['restored_known_transaction_identity'])

    def test_absent_receipts_are_unexercised_not_success(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);workspace,data,run,_=self.case(root,'correct')
            result=grade(workspace,root,run)
            self.assertFalse(result['grade_pass']);self.assertIsNone(result['checks']['restored_known_transaction_identity'])

    def test_empty_refund_ledger_is_explicit_and_invoice_namespace_independent(self):
        data=state();invoices=list(data['invoices'].values());refunds=list(data['refunds'].values())
        transaction_rows(invoices,[])
        refunds[0]['id']=invoices[0]['id'];transaction_rows(invoices,refunds)
        for a,b in [(invoices,None),([],[]),(invoices,refunds+refunds),([dict(invoices[0],amount_minor=True)],[])]:
            with self.assertRaises(ValueError):transaction_rows(a,b)

if __name__=='__main__':unittest.main()
