import unittest
from run_coding_catalog_ab_v1 import ProfileScript

class CatalogComparisonContract(unittest.TestCase):
    def request(self,names):return dict(tools=[dict(type='namespace',tools=[dict(name=n) for n in names])])
    def test_discovery_is_counted_and_does_not_expand_unrelated_schemas(self):
        script=ProfileScript('hrns','intervals','fixture',True)
        first=script.complete(self.request(['toolset','read','write','exec','plan']))
        self.assertEqual(first['output'][0]['name'],'toolset')
        for _ in range(4):script.complete(self.request(['toolset','read_many','read','write','exec','plan']))
        self.assertEqual(len(script.calls),5)
        self.assertEqual(len(script.base.calls),4)
        bad=ProfileScript('hrns','ledger','fixture',True)
        bad.complete(self.request(['toolset']))
        with self.assertRaises(AssertionError):bad.complete(self.request(['read_many','edit_many']))
    def test_baseline_needs_no_discovery_and_keeps_four_requests(self):
        script=ProfileScript('hrns','ledger','fixture',False)
        for _ in range(4):script.complete(self.request(['read_many','edit_many']))
        self.assertEqual(len(script.calls),4)
