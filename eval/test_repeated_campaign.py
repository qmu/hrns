import json,tempfile,unittest
from pathlib import Path
from repeated_campaign import run

def schedule():
    return [dict(task=t,client=c,repeat=n) for n in (1,2,3) for t in ('frame','journal','graph','csv','cache') for c in ('hrns','pi','opencode','codex')]
def result(slot,status='accepted'):
    return dict(slot,status=status,known_tokens=10,unresolved_reserved_tokens=0)

class Campaign(unittest.TestCase):
    def test_failed_qualification_stops_with_known_cost_and_remaining_unexercised(self):
        calls=[]
        def execute(slot,directory):
            calls.append(slot)
            return dict(result(slot,'rejected' if len(calls)==2 else 'accepted'),
                known_micro_usd=25,cost_basis='synthetic')
        with tempfile.TemporaryDirectory() as tmp:
            report=run(schedule(),Path(tmp)/'new',verify=lambda:True,execute=execute,qualification_prefix=4)
            self.assertEqual(len(calls),4)
            self.assertEqual(report['stop']['phase'],'qualification')
            self.assertEqual(sum(r['status']=='unexercised' for r in report['rows']),56)
            self.assertEqual(sum(t['known_micro_usd'] for t in report['totals'].values()),100)
    def test_qualification_unknown_keeps_reservation_and_stops(self):
        with tempfile.TemporaryDirectory() as tmp:
            report=run(schedule(),Path(tmp)/'new',verify=lambda:True,qualification_prefix=4,
                execute=lambda s,d:dict(result(s,'inconclusive'),known_tokens=None,unresolved_reserved_tokens=500))
        self.assertEqual(report['executed_slots'],1)
        self.assertEqual(report['totals']['hrns']['unresolved_reserved_tokens'],500)
        self.assertEqual(report['stop']['phase'],'qualification')
    def test_passing_prefix_allows_later_known_failures_without_retry(self):
        calls=[]
        def execute(slot,directory):
            calls.append(slot);return result(slot,'rejected' if len(calls)==5 else 'accepted')
        with tempfile.TemporaryDirectory() as tmp:
            report=run(schedule(),Path(tmp)/'new',verify=lambda:True,execute=execute,qualification_prefix=4)
        self.assertEqual(calls,schedule());self.assertFalse(report['stopped'])
        self.assertEqual(report['rows'][4]['status'],'rejected')
    def test_invalid_prefix_never_creates_output_or_dispatches(self):
        for prefix in [-1,61,True,1.5]:
            with self.subTest(prefix=prefix),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp)/'new'
                with self.assertRaises(ValueError):run(schedule(),root,verify=lambda:True,
                    execute=lambda s,d:self.fail('dispatched'),qualification_prefix=prefix)
                self.assertFalse(root.exists())
    def test_outcome_labels_cannot_hide_unknown_or_unsettled_usage(self):
        variants=[dict(known_tokens=10,unresolved_reserved_tokens=500),
                  dict(known_tokens=None,unresolved_reserved_tokens=0),
                  dict(known_tokens=10,unresolved_reserved_tokens=None)]
        for status,usage in ((status,usage) for status in ('accepted','rejected') for usage in variants):
            calls=[]
            def execute(slot,directory):
                calls.append(slot)
                return {**result(slot,status),**usage,'known_micro_usd':25,'cost_basis':'synthetic'}
            with self.subTest(status=status,usage=usage),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp)/'new'
                report=run(schedule(),root,verify=lambda:True,execute=execute,qualification_prefix=4)
                self.assertEqual(len(calls),1,'unsettled usage must stop before the next client')
                self.assertEqual(report['rows'][0]['status'],'inconclusive')
                self.assertEqual(report['rows'][0]['known_micro_usd'],25)
                self.assertEqual(sum(row['known_micro_usd'] for row in report['totals'].values()),25)
                self.assertEqual(report['rows'][0]['known_tokens'],usage['known_tokens'])
                self.assertEqual(report['rows'][0]['unresolved_reserved_tokens'],usage['unresolved_reserved_tokens'])
                self.assertEqual(json.loads((root/'cell-000/outcome.json').read_text())['status'],status)
                self.assertEqual(sum(row['status']=='unexercised' for row in report['rows']),59)
    def test_known_failure_continues_all_sixty_once(self):
        calls=[]
        def execute(slot,directory):calls.append(slot);return result(slot,'rejected' if len(calls)==1 else 'accepted')
        with tempfile.TemporaryDirectory() as tmp:
            report=run(schedule(),Path(tmp)/'new',verify=lambda:True,execute=execute)
            self.assertEqual(calls,schedule());self.assertEqual(report['executed_slots'],60)
            self.assertEqual(report['totals']['hrns']['known_tokens'],150)
            self.assertFalse(report['stopped'])
    def test_unknown_usage_stops_and_retains_all_remaining_slots(self):
        calls=[]
        def execute(slot,directory):
            calls.append(slot)
            return dict(result(slot,'inconclusive'),known_tokens=None,unresolved_reserved_tokens=500) if len(calls)==2 else result(slot)
        with tempfile.TemporaryDirectory() as tmp:
            report=run(schedule(),Path(tmp)/'new',verify=lambda:True,execute=execute)
            self.assertEqual(len(calls),2);self.assertEqual(len(report['rows']),60)
            self.assertEqual(sum(r['status']=='unexercised' for r in report['rows']),58)
            self.assertEqual(report['totals']['pi']['unresolved_reserved_tokens'],500)
    def test_changed_registration_preserves_original_result_but_stops(self):
        checks=iter([True,False]);calls=[]
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'new'
            report=run(schedule(),root,verify=lambda:next(checks),execute=lambda s,d:(calls.append(s) or result(s)))
            self.assertEqual(len(calls),1);self.assertEqual(report['rows'][0]['status'],'inconclusive')
            self.assertEqual(json.loads((root/'cell-000/outcome.json').read_text())['status'],'accepted')
            self.assertEqual(report['totals']['hrns']['known_tokens'],10)
    def test_preflight_refusal_never_executes_and_existing_output_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'new';calls=[]
            report=run(schedule(),root,verify=lambda:False,execute=lambda s,d:calls.append(s))
            self.assertEqual(calls,[]);self.assertEqual(report['executed_slots'],0)
            self.assertTrue(all(r['status']=='unexercised' for r in report['rows']))
            with self.assertRaises(FileExistsError):run(schedule(),root,verify=lambda:True,execute=lambda s,d:result(s))
    def test_admission_preflight_stops_before_next_cell_without_invalidating_prior_success(self):
        calls=[]
        with tempfile.TemporaryDirectory() as tmp:
            report=run(schedule(),Path(tmp)/'new',verify=lambda:True,
                admit=lambda slot:slot['client']=='hrns',execute=lambda s,d:(calls.append(s) or result(s)))
        self.assertEqual(len(calls),1)
        self.assertEqual(report['rows'][0]['status'],'accepted')
        self.assertEqual(report['stop']['phase'],'before_admission')
        self.assertEqual(sum(r['status']=='unexercised' for r in report['rows']),59)

    def test_exception_or_wrong_identity_cannot_pass_or_retry(self):
        for mode in ('exception','wrong'):
            calls=[]
            def execute(slot,directory):
                calls.append(slot)
                if mode=='exception':raise RuntimeError('private detail is not copied to summary')
                return result(dict(slot,client='wrong'))
            with tempfile.TemporaryDirectory() as tmp:
                report=run(schedule(),Path(tmp)/'new',verify=lambda:True,execute=execute)
                self.assertEqual(len(calls),1);self.assertEqual(report['rows'][0]['status'],'inconclusive')
                self.assertNotIn('private detail',json.dumps(report))

if __name__=='__main__':unittest.main()
