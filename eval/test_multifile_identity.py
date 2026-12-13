"""Fresh output identity is a distinct contract from equal JSON values."""
import copy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from grader import grade
from hard_grader import grade_submission
from hard_tasks import fingerprint, materialize
from multifile_handoff import task, NORMALIZE_FIXED
import test_multifile_handoff as base_tests


class IdentityDefinitionTests(unittest.TestCase):
    def test_v1_fingerprint_is_unchanged_and_v2_is_explicit(self):
        path=Path(__file__).parent/'evidence/multifile-handoff-live-plan-1.json'
        self.assertEqual(fingerprint(task()),json.loads(path.read_text())['task_sha256'])
        self.assertNotEqual(fingerprint(task(1)),fingerprint(task(2)))
        self.assertNotIn('javascript_identity_profile',task(1))
        self.assertEqual(len(task(2)['cases']),10)

    def test_unknown_identity_profile_cannot_silently_use_legacy_driver(self):
        with patch('grader.execute') as execute:
            with self.assertRaises(ValueError):grade(dict(javascript_identity_profile='unknown'),'.','unused')
            execute.assert_not_called()


@unittest.skipUnless(os.environ.get('HRNS_CONTAINER_HELPER_IMAGE'),'explicit immutable helper required')
class IdentityContainerTests(unittest.TestCase):
    def record(self,name,row):
        if os.environ.get('HRNS_MULTIFILE_IDENTITY_OUTPUT'):
            path=Path(os.environ['HRNS_MULTIFILE_IDENTITY_OUTPUT']);path.mkdir(exist_ok=True)
            with (path/(name+'.json')).open('x') as f:json.dump(row,f,indent=2)

    def test_equal_value_aliasing_mutants_pass_legacy_and_fail_identity_profile(self):
        clean=NORMALIZE_FIXED.replace('module.exports=','const clean=',1)
        numeric="rows.every(r=>typeof r.priority==='number'&&Number.isFinite(r.priority))"
        variants={
            'input_array':clean+f'\nmodule.exports=rows=>{numeric}?rows:clean(rows);',
            'input_objects':clean+f'\nmodule.exports=rows=>{numeric}?rows.slice():clean(rows);',
            'empty_array':clean+'\nmodule.exports=rows=>rows.length?clean(rows):rows;',
            'shared_new_objects':clean+"\nmodule.exports=rows=>{const r=clean(rows);return r.length>1&&r.every(x=>x.id===r[0].id&&x.priority===r[0].priority)?r.map(()=>r[0]):r};",
            'cached_array':clean+'\nconst cache=new Map();module.exports=rows=>{const k=JSON.stringify(rows);if(!cache.has(k))cache.set(k,clean(rows));return cache.get(k)};',
            'cached_objects':clean+'\nconst cache=new Map();module.exports=rows=>{const k=JSON.stringify(rows);if(!cache.has(k))cache.set(k,clean(rows));return cache.get(k).slice()};',
        }
        helper=os.environ['HRNS_CONTAINER_HELPER_IMAGE']
        for name,source in variants.items():
            with self.subTest(variant=name),tempfile.TemporaryDirectory(prefix='hrns-identity-') as temporary:
                root=Path(temporary);value=task(2);materialize(value,root,variant='reference')
                (root/'normalize.cjs').write_text(source)
                legacy=copy.deepcopy(value);del legacy['javascript_identity_profile']
                before=grade_submission(legacy,root,dict(javascript=helper))
                after=grade_submission(value,root,dict(javascript=helper))
                self.assertTrue(before['functional']['measured'] and before['functional']['passed'])
                self.assertTrue(after['functional']['measured']);self.assertFalse(after['functional']['passed'])
                self.assertTrue(after['workspace_unchanged_during_grading'])
                self.record(name,dict(legacy=before,identity=after))

    def test_retained_real_model_source_passes_prospective_identity_checks(self):
        snapshots=json.loads((Path(__file__).parent/'evidence/source-snapshots/multifile-handoff-live-1.json').read_text())
        with tempfile.TemporaryDirectory(prefix='hrns-retained-identity-') as temporary:
            root=Path(temporary);value=task(2);materialize(value,root,variant='reference')
            for name in value['files']:(root/name).write_text(snapshots['final'][name])
            result=grade_submission(value,root,dict(javascript=os.environ['HRNS_CONTAINER_HELPER_IMAGE']))
            self.assertTrue(result['functional']['passed'] and result['functional']['measured'])
            self.assertEqual(result['functional']['case_count'],10)
            self.record('retained_source',result)


class MultifileV2ProcessTests(base_tests.MultifileProcessTests):
    version=2


if __name__=='__main__':unittest.main()
