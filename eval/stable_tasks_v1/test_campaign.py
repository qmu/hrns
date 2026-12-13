import unittest
from .campaign import summarize

class CampaignSummaryTests(unittest.TestCase):
    def test_only_equally_accepted_pairs_receive_cost_ratios(self):
        rows=[{'status':'accepted','budget':{'tokens':n}} for n in [100,80,60,120]]
        pairs=summarize(rows);self.assertEqual([p['stable_to_baseline_tokens'] for p in pairs],[.8,.5])
        for status in ['rejected','inconclusive','unexercised']:
            bad=[dict(r) for r in rows];bad[1]={'status':status}
            self.assertFalse(summarize(bad)[0]['equally_accepted'])
            self.assertNotIn('stable_to_baseline_tokens',summarize(bad)[0])
