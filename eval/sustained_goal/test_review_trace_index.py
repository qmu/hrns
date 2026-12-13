import copy
import json
from pathlib import Path
import unittest
from review_trace_index import index

RECORD=Path(__file__).resolve().parents[1]/'evidence/same-checkpoint-review-input-20261112/native-final/correct/review-observations.json'

class TraceIndex(unittest.TestCase):
    def test_retained_native_trace_separates_all_commands_and_targets(self):
        observations=json.loads(RECORD.read_text());before=copy.deepcopy(observations);trace=index(observations)
        self.assertEqual(observations,before)
        self.assertEqual(len(trace['commands']),62)
        source=[c for c in trace['commands'] if c['phase']=='operational-source-observation']
        self.assertEqual([c['command'] for c in source],['audit','summary'])
        self.assertEqual(source[0]['store_id'],source[1]['store_id'])
        functional=[c for c in trace['commands'] if c['phase']=='functional-fixture']
        self.assertTrue(all(c['store_id']!=source[0]['store_id'] for c in functional))
        # Even a failed mutation attempt gets a distinct attempt boundary.
        failed=[c for c in functional if c['command'] in ['import','refunds','restore'] and c['exit_code']!=0]
        self.assertTrue(failed)
        self.assertTrue(all(c['mutation_attempts_after']==c['mutation_attempts_before']+1 for c in failed))
        for c in trace['commands']:
            self.assertEqual(c['stdout']['sha256'],observations['files'][c['stdout']['file']]['sha256'])
        self.assertGreater(len(trace['stores']),3)

    def test_bad_binding_unknown_argv_and_gaps_refuse(self):
        base=json.loads(RECORD.read_text())
        cases=[lambda o:o['files']['operational/command-0.stdout'].update(content='tampered'),
               lambda o:o['files'].pop('functional-probes/0/invocation.json'),
               lambda o:o['files'].pop('operational/command-0.stderr')]
        for mutate in cases:
            changed=copy.deepcopy(base);mutate(changed)
            with self.assertRaises((ValueError,KeyError)):index(changed)

    def test_opt_in_preserves_all_raw_files_and_rebinds_new_context(self):
        from operational_review_calibration import inputs
        from review_trace_index import indexed_operational_inputs
        from log_review import canonical,digest
        original=inputs('fixture-reviewer');indexed=indexed_operational_inputs('fixture-reviewer')
        for old,new in zip(original,indexed):
            self.assertEqual(old['context']['observations']['files'],new['context']['observations']['files'])
            self.assertEqual(old['context']['log'],new['context']['log'])
            self.assertEqual(old['policy_sha256'],new['policy_sha256'])
            self.assertNotEqual(old['input_sha256'],new['input_sha256'])
            self.assertEqual(new['input_sha256'],digest(canonical(new['context'])))
            self.assertEqual(new['context']['observations_sha256'],digest(canonical(new['context']['observations'])))
        self.assertNotIn('command_index',inputs('fixture-reviewer')[0]['context']['observations'])

    def test_same_spelling_in_different_phases_never_merges_store_identity(self):
        from log_review import digest
        observations=json.loads(RECORD.read_text());files=observations['files']
        functional=json.loads(files['functional-probes/0/invocation.json']['content'])
        operations=json.loads(files['operational/commands.json']['content'])
        operations[0]['argv'][5]=functional['argv'][5]
        row=files['operational/commands.json'];row['content']=json.dumps(operations)
        row['bytes']=len(row['content'].encode());row['sha256']=digest(row['content'].encode())
        trace=index(observations)
        func=trace['commands'][0];op=next(c for c in trace['commands'] if c['phase']=='operational-source-observation')
        self.assertNotEqual(func['store_id'],op['store_id'])
        operations[0]['argv'][4]='unsupported'
        row['content']=json.dumps(operations);row['bytes']=len(row['content'].encode());row['sha256']=digest(row['content'].encode())
        with self.assertRaisesRegex(ValueError,'unsupported evaluator argv'):index(observations)
