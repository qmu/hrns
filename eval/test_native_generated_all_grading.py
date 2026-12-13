"""Independent negative controls for all-stage generation grading; no inference."""
import hashlib
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import test_native_training_grading as training
from native_generated_all import grade_all


class NativeAllGeneratedGradingTests(unittest.TestCase):
    def setUp(self):
        self.fixture=training.NativeTrainingGradingTests();self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.root=self.fixture.root;self.run=self.fixture.run;self.report=self.fixture.report
        self.pipeline=self.fixture.pipeline
        self.plan={'trainings':[{'id':'extract','specification':self.fixture.plan['training']} ]}
        self.store=SimpleNamespace(state={'readbacks':[]})

    def check(self):
        (self.run/'report.json').write_text(json.dumps(self.report))
        return grade_all(self.root,self.plan,self.pipeline,self.store)[0]

    def remote(self):
        self.plan['trainings'][0]['specification']['cases'][0]['outputs'][0]['readback']={
            'action':'store','url':'https://fixture.invalid/objects/{{trial}}'}
        for n,row in enumerate(self.report['rounds'],1):
            row['cases'][0]['trial_id']='trial-'+str(n)
            data=(self.run/f'round-{n}/case-1/output-1').read_bytes()
            self.store.state['readbacks'] += [dict(path='/objects/trial-'+str(n),status=404,sha256='unused'),
                dict(path='/objects/trial-'+str(n),status=200,sha256=hashlib.sha256(data).hexdigest())]

    def test_correct_sources_artifacts_and_server_readbacks_pass(self):
        self.remote();self.assertTrue(self.check())

    def test_parent_report_cannot_substitute_for_remote_absence(self):
        self.remote();self.store.state['readbacks'][0]['status']=200
        self.assertFalse(self.check())

    def test_parent_report_cannot_substitute_for_remote_bytes(self):
        self.remote();self.store.state['readbacks'][1]['sha256']='0'*64
        self.assertFalse(self.check())

    def test_media_and_metadata_readbacks_are_distinct(self):
        self.remote()
        output=self.plan['trainings'][0]['specification']['cases'][0]['outputs'][0]
        output['readback']['url']+='?alt=media'
        for receipt in self.store.state['readbacks']:
            receipt['path']+='?alt=media'
        self.store.state['readbacks'].append(dict(path='/objects/trial-1?fields=id,name',status=500,sha256='unrelated'))
        self.assertTrue(self.check())

    def test_different_query_cannot_supply_the_expected_remote_bytes(self):
        self.remote()
        self.plan['trainings'][0]['specification']['cases'][0]['outputs'][0]['readback']['url']+='?alt=media'
        self.assertFalse(self.check())

    def test_fixed_per_round_urls_use_the_matching_server_receipts(self):
        (self.run/'round-2/case-1/output-1').write_text('correct')
        self.report['rounds'][1]['passed']=1
        self.remote()
        rule=self.plan['trainings'][0]['specification']['cases'][0]['outputs'][0]['readback']
        rule.pop('url')
        rule['urls']=[]
        for n in range(1,len(self.report['rounds'])+1):
            path='/reserved/object-'+str(n)
            rule['urls'].append('https://fixture.invalid'+path)
            for row in self.store.state['readbacks']:
                if row['path']=='/objects/trial-'+str(n):row['path']=path
        self.assertTrue(self.check())
        rule['urls'][1]=rule['urls'][0]
        self.assertFalse(self.check())

    def test_exported_source_must_match_the_selected_round(self):
        (self.run/'best.lua').write_text('-- substituted')
        self.assertFalse(self.check())

    def test_semantic_inspector_failure_overrides_claimed_score(self):
        self.plan['trainings'][0]['specification']['cases'][0]['outputs']=[dict(path='out',inspection=dict(argv=['fixed'],expected_stdout='correct'))]
        with patch('native_generated_all.inspect',return_value=False) as inspector:
            self.assertFalse(self.check());self.assertEqual(inspector.call_count,2)


if __name__=='__main__':unittest.main()
