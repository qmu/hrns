import copy
import json
import unittest
from native_memory_task_v1.grade import grade
from native_memory_task_v1.qualify import evidence
from native_memory_task_v1.workflow import original_source_id
from . import oracle


class StagedMemory(unittest.TestCase):
    def test_fresh_values_varied_revisions_and_answer_free_prompt(self):
        answer=oracle.expected(oracle.reference())
        self.assertEqual(answer['decisions']['gateway_region'],dict(revision=5,value='region-ash-harbor'))
        self.assertEqual(answer['decisions']['retry_mode']['revision'],9)
        self.assertEqual(answer['decisions']['retention_window']['value'],'29h-harbor')
        self.assertEqual(answer['decisions']['obsolete_route']['value'],None)
        for v in answer['decisions'].values():
            if isinstance(v['value'],str):self.assertNotIn(v['value'],oracle.PROMPT)
        self.assertNotIn(answer['quote']['text'],oracle.PROMPT)
        self.assertEqual(oracle.task()['phase1_local_requests'],2)
        self.assertGreater(len(oracle.read_result().encode()),oracle.task()['phase2_context_bytes'])
        self.assertLess(len(oracle.read_result().encode()),oracle.task()['phase1_tool_output_bytes'])

    def test_shared_grader_accepts_new_case_only_and_rejects_corruption(self):
        bundle=evidence(oracle)
        self.assertTrue(grade(**bundle,task_definition=oracle)['accepted'])
        self.assertFalse(grade(**bundle)['accepted'])
        for mutate in [lambda b:b.update(answer_raw=b'{}'),
            lambda b:b['phase2_events'][-1].update(is_error=True),
            lambda b:b['phase2_events'][0]['history'].update(id='0'*64),
            lambda b:b['phase1_events'][-1].update(result='truncated')]:
            b=copy.deepcopy(bundle);mutate(b);self.assertFalse(grade(**b,task_definition=oracle)['accepted'])

    def test_capture_selects_first_original_after_multiple_compactions(self):
        def event(ident):return dict(type='compaction',native_memory_transition=dict(source_id=ident,reason='parent_automatic_compaction'))
        self.assertEqual(original_source_id([event('a'*64),event('b'*64)]),'a'*64)
        for stream in [[],[event('invalid')],[dict(type='compaction')]]:
            with self.assertRaises(ValueError):original_source_id(stream)
