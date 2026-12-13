import unittest
from repeated_comparison import summarize

def row(client, repeat=1, status='accepted', tokens=10, reserve=0):
    return dict(task='task',client=client,repeat=repeat,status=status,known_tokens=tokens,unresolved_reserved_tokens=reserve)

class RepeatedComparison(unittest.TestCase):
    def test_pairs_only_match_same_task_and_repeat_and_keep_failed_cost(self):
        order=[row(c,n) for n in (1,2,3) for c in ('hrns','pi')]
        records=[row('hrns',1,tokens=20),row('pi',1,tokens=10),row('hrns',2,'rejected',100),row('pi',2,tokens=5),row('hrns',3,tokens=10)]
        result=summarize(order,records)
        pair=result['pairs'][0]
        self.assertEqual(pair['ratio_count'],1);self.assertEqual(pair['median_ratio'],2)
        self.assertEqual(result['totals']['hrns']['known_tokens'],130)
        self.assertEqual(result['totals']['pi']['scheduled'],3)
        self.assertEqual(result['totals']['pi']['statuses']['unexercised'],1)
    def test_unknown_consumption_and_reservation_are_not_zero_success(self):
        result=summarize([row('hrns')],[row('hrns',status='inconclusive',tokens=None,reserve=500)])
        self.assertEqual(result['totals']['hrns']['missing_usage_records'],1)
        self.assertEqual(result['totals']['hrns']['unresolved_reserved_tokens'],500)
        for bad in [row('hrns',tokens=None),row('hrns',reserve=None),row('hrns',reserve=500),row('hrns',tokens=True)]:
            with self.assertRaises(ValueError):summarize([row('hrns')],[bad])
    def test_duplicate_unscheduled_and_bad_status_are_rejected(self):
        for records in [[row('hrns'),row('hrns')],[row('pi')],[row('hrns',status='success')]]:
            with self.assertRaises(ValueError):summarize([row('hrns')],records)
        with self.assertRaises(ValueError):summarize([row('hrns'),row('hrns')],[])
    def test_failed_cost_and_time_remain_in_totals_and_missing_is_explicit(self):
        a=dict(row('hrns'),known_micro_usd=10,cost_basis='frozen_equivalent',cell_wall_seconds=2.5)
        b=dict(row('hrns',2,'rejected'),known_micro_usd=30,cost_basis='frozen_equivalent',cell_wall_seconds=4)
        c=row('hrns',3,'inconclusive',tokens=None,reserve=500)
        result=summarize([a,b,c,row('hrns',4)],[a,b,c])
        total=result['totals']['hrns']
        self.assertEqual(total['acceptance_rate'],0.25)
        self.assertEqual(total['known_micro_usd'],40);self.assertEqual(total['cell_wall_seconds'],6.5)
        self.assertEqual(total['missing_cost_records'],1);self.assertEqual(total['missing_time_records'],1)
        self.assertEqual(result['cost_basis'],'frozen_equivalent')
    def test_cost_basis_and_finite_time_are_required(self):
        for value in [True,-1,float('nan'),float('inf'),'5']:
            with self.assertRaises(ValueError):summarize([row('hrns')],[dict(row('hrns'),cell_wall_seconds=value)])
        with self.assertRaises(ValueError):summarize([row('hrns')],[dict(row('hrns'),known_micro_usd=1)])
        a=dict(row('hrns'),known_micro_usd=1,cost_basis='invoice')
        b=dict(row('pi'),known_micro_usd=1,cost_basis='estimate')
        with self.assertRaises(ValueError):summarize([a,b],[a,b])

    def test_zero_denominator_does_not_invent_a_ratio(self):
        result=summarize([row('hrns'),row('pi')],[row('hrns'),row('pi',tokens=0)])
        self.assertIsNone(result['pairs'][0]['median_ratio'])
        self.assertEqual(len(result['pairs'][0]['accepted_matches']),1)

if __name__=='__main__':unittest.main()
