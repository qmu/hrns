"""Actual binary control for Full's larger four-range source result."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest


BIN = Path(__file__).resolve().parents[1] / 'target/debug/hrns'


class FullOutputAllocationTests(unittest.TestCase):
    def test_four_source_ranges_can_use_more_than_standard_allocation(self):
        with tempfile.TemporaryDirectory(prefix='hrns-full-output-') as directory:
            root = Path(directory)
            for index in range(4):
                (root / f'module-{index}.rs').write_text(
                    ''.join(f'fn source_{index}_{line}() {{}}\n' for line in range(200)))
            ranges = [dict(path=f'module-{index}.rs', start_line=1, end_line=150)
                      for index in range(4)]
            (root / 'fixture.json').write_text(json.dumps([
                {'role':'assistant','content':None,'tool_calls':[{'id':'read-four',
                 'type':'function','function':{'name':'read_many',
                 'arguments':json.dumps({'ranges':ranges})}}]},
                {'role':'assistant','content':'Inspected.'}]))
            result = subprocess.run([str(BIN), '--root', str(root), '--fixture',
                str(root / 'fixture.json'), '--preset', 'full', '-p', 'Inspect source.'],
                capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr[-500:])
            state = json.loads((root / '.hrns/main.json').read_text())
            outputs = [row['content'] for row in state['messages'] if row.get('role')=='tool']
            self.assertEqual(len(outputs), 1)
            self.assertGreater(len(outputs[0].encode()), 8192)
            self.assertLessEqual(len(outputs[0].encode()), 16*1024)
            rows = json.loads(outputs[0])
            self.assertEqual(len(rows), 4)
            for index,row in enumerate(rows):
                self.assertIn(f'fn source_{index}_', row['content'])


if __name__ == '__main__':
    unittest.main()
