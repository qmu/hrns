"""A finished bench run keeps its full diff against the base, not its working copy."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_pi_bench  # noqa: E402


class CompactRun(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.base, self.out = self.tmp / 'base', self.tmp / 'out'
        self.workspace = self.out / 'workspace'
        self.base.mkdir()
        self.workspace.mkdir(parents=True)
        (self.base / 'a.txt').write_text('base\n')

    def test_patch_holds_changes_and_records_but_not_build_output(self):
        (self.workspace / 'a.txt').write_text('modified\n')
        (self.workspace / '.hrns').mkdir()
        (self.workspace / '.hrns' / 'main.jsonl').write_text('event\n')
        (self.workspace / 'target').mkdir()
        (self.workspace / 'target' / 'big').write_text('x')
        self.assertTrue(run_pi_bench.compact_run(self.base, self.workspace, self.out))
        self.assertFalse(self.workspace.exists())
        patch = (self.out / 'workspace.patch').read_text()
        for expected in ('+modified', 'main.jsonl'):
            self.assertIn(expected, patch)
        self.assertNotIn('target/big', patch)

    def test_failure_keeps_the_working_copy(self):
        (self.workspace / 'kept.txt').write_text('kept\n')
        self.assertFalse(run_pi_bench.compact_run(self.base, self.workspace, self.tmp / 'missing'))
        self.assertTrue((self.workspace / 'kept.txt').exists())


if __name__ == '__main__':
    unittest.main()
