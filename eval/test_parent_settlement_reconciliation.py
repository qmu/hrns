import json,tempfile,unittest
from pathlib import Path
from frame_task_v1.accounting import reconcile_parent_settlements

class ParentSettlements(unittest.TestCase):
    def seed(self,root):
        (root/'budget.json').write_text(json.dumps(dict(requests=2,tokens=30,estimated=False,halted=False)))
        for n,total in [(1,10),(2,20)]:
            (root/f'settlement-{n}.json').write_text(json.dumps(dict(kind='provider_usage_observation_v1',request_number=n,
                request_total_known=True,usage=dict(input_tokens=total-2,output_tokens=2,total_tokens=total,input_tokens_details=dict(cached_tokens=5)),
                ledger_tokens=30 if n==1 else 1000,ledger_estimated=n==2,delivery='not_established_by_this_receipt')))
    def test_cache_subsets_and_out_of_order_ledger_snapshots_are_not_added(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.seed(root);r=reconcile_parent_settlements(root)
            self.assertTrue(r['verified']);self.assertEqual(r['tokens'],30)
    def test_append_only_journal_preserves_settlements_and_rejects_torn_tail(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.seed(root)
            rows=[]
            for n in (1,2):
                path=root/f'settlement-{n}.json'
                rows.append(dict(name=path.name,value=json.loads(path.read_text())))
                path.unlink()
            journal=root/'receipts.jsonl'
            journal.write_text(''.join(json.dumps(row)+'\n' for row in rows))
            self.assertTrue(reconcile_parent_settlements(root)['verified'])
            (root/'settlement-1.json').write_text(json.dumps(rows[0]['value']))
            self.assertFalse(reconcile_parent_settlements(root)['verified'])
            (root/'settlement-1.json').unlink()
            with journal.open('a') as stream: stream.write('{"name":"completion-1.json"')
            self.assertFalse(reconcile_parent_settlements(root)['verified'])
    def test_missing_extra_wrong_unknown_or_inconsistent_receipts_refuse(self):
        for change in ['missing','extra','number','unknown','bool','sum','budget','estimated','symlink']:
            with self.subTest(change=change),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);self.seed(root);p=root/'settlement-1.json';r=json.loads(p.read_text())
                if change=='missing':p.unlink()
                elif change=='extra':(root/'settlement-3.json').write_bytes(p.read_bytes())
                elif change=='symlink':p.rename(root/'original.json');p.symlink_to(root/'original.json')
                elif change in ['budget','estimated']:
                    b=json.loads((root/'budget.json').read_text());b['tokens' if change=='budget' else 'estimated']=31 if change=='budget' else True
                    (root/'budget.json').write_text(json.dumps(b))
                else:
                    if change=='number':r['request_number']=True
                    elif change=='unknown':r['request_total_known']=False
                    elif change=='bool':r['usage']['total_tokens']=True
                    else:r['usage']['output_tokens']=9
                    p.write_text(json.dumps(r))
                self.assertFalse(reconcile_parent_settlements(root)['verified'])

if __name__=='__main__':unittest.main()
