import unittest
import tempfile,hashlib
from pathlib import Path
from unittest.mock import patch
from .oracle import oracle,task
from .qualify import variants
class JournalOracle(unittest.TestCase):
    def test_replay_is_not_reexecution_against_current_state(self):
        setup='BEGIN a\nPUT x 1\nCOMMIT a\nBEGIN b\nRENAME x y\nCOMMIT b\n'
        self.assertEqual(oracle(setup+'BEGIN b\nRENAME x y\nCOMMIT b\nDUMP'),'y=1')
        self.assertEqual(oracle(setup+'BEGIN b\nPUT y 1\nCOMMIT b'),'ERR')
    def test_abort_reuse_and_checked_limits(self):
        self.assertEqual(oracle('BEGIN a\nDEL missing\nABORT a\nBEGIN a\nPUT x 0\nCOMMIT a\nDUMP'),'x=0')
        self.assertEqual(oracle('DUMP\nBEGIN a\nPUT x 9223372036854775807\nADD x 1\nCOMMIT a'),'ERR')
        self.assertEqual(oracle('BEGIN a\nPUT x +1\nABORT a'),'ERR')
    def test_syntax_and_open_transactions(self):
        for text in ['DUMP\r','GET\tx','GET  x','BEGIN a','BEGIN a\nGET x\nABORT a']:
            self.assertEqual(oracle(text),'ERR')
        self.assertEqual(oracle('\r\nDUMP\r\n'),'-')
        self.assertEqual(oracle(''),'')
        self.assertEqual(oracle('BEGIN a\nDUMP\nABORT a'),'ERR')
        self.assertEqual(oracle('BEGIN a\nPUT x 1\nPUT y 2\nCOMMIT a\nBEGIN a\nPUT y 2\nPUT x 1\nCOMMIT a'),'ERR')
    def test_batch_output_counts_cannot_compensate_across_batches(self):
        from .qualify import grade_submission
        from .oracle import BASE
        expected=[v for _,v in task()['cases']];groups=[expected[:95],expected[95:]]
        headers=[hashlib.sha256((BASE/'seed'/p).read_bytes()).hexdigest()+'  /workspace/'+p for p in ['Cargo.toml','tests/public.rs']]
        def execute(*args,**kw):
            values=groups.pop(0)
            return dict(exit_code=0,cleanup_confirmed=True,timed_out=False,truncated=False,
                stdout='\n'.join(headers+[v.encode().hex() for v in values])+'\n')
        with tempfile.TemporaryDirectory() as d,patch('journal_task_v1.qualify.execute',execute):
            result=grade_submission('journal-repair',Path(d),Path(d)/'grade')
        self.assertEqual(result['matching_cases'],len(expected))
        self.assertEqual(result['actual_count'],len(expected))
        self.assertFalse(result['accepted'])

    def test_deterministic_cases_and_mutation_anchors(self):
        self.assertEqual(task(),task());self.assertGreater(len(task()['cases']),100)
        self.assertEqual(len(variants()),12)
if __name__=='__main__':unittest.main()
