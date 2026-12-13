import json
import unittest

from execution_observation import ExecutionObservation


class ExecutionObservationTests(unittest.TestCase):
    def test_fixed_metadata_has_no_command_content_and_does_not_parse_wrappers(self):
        observation = ExecutionObservation()
        for argv in (['/secret/bin/rustc', '--test', 'private.rs', '-o', 'secret'],
                     ['sh', '-c', 'rustc private.rs && secret'],
                     ['env', 'TOKEN=secret', 'cargo', 'test'], ['secret', 'private.rs']):
            record = observation.begin(dict(argv=argv))
            observation.returned(record, dict(exit_code=0, timed_out=False, truncated=False,
                                              cleanup_confirmed=True, stdout='secret'))
        records = observation.report['executions']
        self.assertEqual([r['command_family'] for r in records], ['rustc', 'sh', 'env', 'other'])
        self.assertTrue(records[0]['test_flag'])
        for r in records[1:]: self.assertNotIn('rust_source_argument', r)
        self.assertNotIn('secret', json.dumps(observation.report))
        self.assertNotIn('private', json.dumps(observation.report))

    def test_pending_receipts_malformed_values_and_overflow_remain_explicit(self):
        observation = ExecutionObservation()
        for body in (None, {}, {'argv': []}, {'argv': [1]}, {'argv': ['cargo'] * 129}):
            record = observation.begin(body)
            self.assertEqual(record, dict(command_family='invalid', receipt='not_returned'))
        record = observation.begin(dict(argv=['cargo', 'test']))
        observation.returned(record, dict(exit_code=True, timed_out='secret', truncated=0))
        self.assertIsNone(record['exit_code']); self.assertIsNone(record['timed_out'])
        self.assertIsNone(record['truncated']); self.assertIsNone(record['cleanup_confirmed'])
        for _ in range(130): observation.begin(dict(argv=['node', '--check', 'secret.js']))
        self.assertEqual(len(observation.report['executions']), 128)
        self.assertEqual(observation.report['requests'], 136)
        self.assertFalse(observation.report['complete'])
        observation.returned(None, {})

    def test_query_and_direct_subcommand_facts_are_not_test_verdicts(self):
        observation = ExecutionObservation()
        r = observation.begin(dict(argv=['rustc', '--print=cfg', 'secret.rs']))
        self.assertTrue(r['query_flag']); self.assertFalse(r['test_flag'])
        self.assertEqual(observation.begin(dict(argv=['cargo', 'check']))['subcommand'], 'check')
        self.assertEqual(observation.begin(dict(argv=['cargo', '--offline', 'test']))['subcommand'], 'other')
        self.assertTrue(observation.begin(dict(argv=['node', '-c', 'secret.js']))['syntax_flag'])


if __name__ == '__main__': unittest.main()
