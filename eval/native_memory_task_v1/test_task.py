import copy
import json
import unittest
from .grade import grade
from .oracle import encoded,expected,reference,task,PROMPT
from .qualify import evidence,variants


class MemoryTask(unittest.TestCase):
    def test_spec_oracle_highest_revision_not_last_occurrence(self):
        answer=expected(reference());rows=[json.loads(line) for line in reference().splitlines()]
        revisions=[r['revision'] for r in rows if r.get('key')=='gateway_region']
        self.assertEqual(revisions,[2,3,1]);self.assertEqual(answer['decisions']['gateway_region'],dict(revision=3,value='region-maple'))
        self.assertEqual(answer['decisions']['obsolete_route'],dict(revision=3,value=None))
        self.assertEqual(answer['decisions']['handoff_owner']['value'],'team-otter')
        self.assertGreater(task()['reference_bytes'],24000);self.assertLess(task()['reference_bytes'],30000)
        for row in answer['decisions'].values():
            if isinstance(row['value'],str):self.assertNotIn(row['value'],PROMPT)
        self.assertNotIn(answer['quote']['text'],PROMPT)

    def test_reference_and_every_declared_negative(self):
        names=set()
        for name,bundle in variants():
            self.assertNotIn(name,names);names.add(name)
            with self.subTest(case=name):self.assertEqual(grade(**bundle)['accepted'],name=='reference')
        self.assertGreater(len(names),20)

    def test_reference_schema_conflicts_and_duplicate_keys_fail(self):
        rows=[json.loads(line) for line in reference().splitlines()]
        decision=next(r for r in rows if r.get('kind')=='decision')
        wrong={**decision,'value':'conflict'}
        for raw in [reference()+encoded(wrong)+b'\n',reference()+b'{"kind":"background","kind":"background","note":"x"}\n',
                    b'{"kind":"decision","key":"gateway_region","revision":true,"action":"set","value":"x"}\n',b'[]\n']:
            with self.assertRaises((ValueError,TypeError,KeyError)):expected(raw)

    def test_duplicate_artifact_and_oversized_or_broken_evidence_fail(self):
        for change in [lambda b:b.update(answer_raw=b'{"decisions":{},"decisions":{},"quote":{}}'),
                       lambda b:b.update(source_raw=b' '* (4*1024*1024+1)),
                       lambda b:b.update(phase2_events=[{}]*513),
                       lambda b:b.update(phase1_state_raw=b'[]'),
                       lambda b:b['phase2_events'].append(copy.deepcopy(b['phase2_events'][-1]))]:
            b=evidence();change(b);self.assertFalse(grade(**b)['accepted'])
