"""Prospective grading must admit exactly the documented bounded sorted prefix."""
import json
import os
from pathlib import Path
import tempfile
import unittest

from probe_inspection_dogfood import exercise, valid_listing, ROOT


class ListingContractTests(unittest.TestCase):
    def test_legacy_requires_complete_listing_but_v2_accepts_truthful_prefix(self):
        paths=['README.md','extension.lua','nested/note']
        for n in range(1,4):
            value=dict(paths=paths[:n],paths_truncated=n<3)
            self.assertEqual(valid_listing(value,paths,'complete_v1'),n==3)
            self.assertTrue(valid_listing(value,paths,'bounded_prefix_v2'))

    def test_v2_rejects_missing_fabricated_unsorted_duplicate_or_misreported_paths(self):
        expected=['a','b','c']
        for paths,flag in [([],True),(['x'],True),(['b','a'],True),(['a','a'],True),
                           (['a'],False),(['a','b','c'],True),(['a'],1),('a',True)]:
            with self.subTest(paths=paths,flag=flag):
                self.assertFalse(valid_listing(dict(paths=paths,paths_truncated=flag),expected,'bounded_prefix_v2'))

    def test_unknown_profile_refused_before_creating_workspace(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)/'case'
            with self.assertRaises(ValueError):exercise({},root,'',listing_profile='unknown')
            self.assertFalse(root.exists())


@unittest.skipUnless(os.environ.get('HRNS_INSPECTION_IMAGES'),'explicit immutable images required')
class RetainedModelContractTests(unittest.TestCase):
    def test_retained_source_on_three_prospective_inputs(self):
        images=json.loads(Path(os.environ['HRNS_INSPECTION_IMAGES']).read_text())
        source=(ROOT/'eval/evidence/candidates/inspection-feature-retained-8.lua').read_text()
        rows=[]
        with tempfile.TemporaryDirectory(prefix='hrns-listing-profile-') as temporary:
            for name,data in [('empty',b''),('invalid_utf8',b'\xff'),
                              ('unread_invalid_suffix',('見出し\n'*1200).encode()+b'\xff')]:
                result=exercise(images,Path(temporary)/name,source,readme=data,listing_profile='bounded_prefix_v2')
                self.assertTrue(result['passed'] and result['cleanup_confirmed'] and result['protocol_qualified'])
                rows.append(dict(name=name,result=result))
        if os.environ.get('HRNS_LISTING_PROFILE_OUTPUT'):
            with Path(os.environ['HRNS_LISTING_PROFILE_OUTPUT']).open('x') as f:json.dump(rows,f,indent=2)


if __name__=='__main__':unittest.main()
