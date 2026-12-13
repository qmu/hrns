"""Negative controls for supplied-response Full-child operation acceptance."""
import copy,json,tempfile,unittest
from pathlib import Path
from fan_agent_operations import grade,grade_history,seed

class OperationGates(unittest.TestCase):
 def test_artifacts_reject_cross_child_results_changed_input_and_links(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp)
   for i in range(2):
    p=root/f'item-{i:03d}';p.mkdir();(p/'input.txt').write_bytes(seed(i));(p/'output.txt').write_bytes(b''.join(sorted(seed(i).splitlines(keepends=True))))
   self.assertTrue(grade(root,2)['accepted'])
   p=root/'item-001/output.txt';expected=p.read_bytes();p.write_bytes((root/'item-000/output.txt').read_bytes())
   self.assertFalse(grade(root,2)['accepted']);p.write_bytes(expected)
   p.unlink();p.symlink_to(root/'item-000/output.txt');self.assertFalse(grade(root,2)['accepted']);p.unlink();p.write_bytes(expected)
   (root/'item-000/input.txt').write_bytes(b'changed');self.assertFalse(grade(root,2)['accepted'])

 def test_native_completion_and_real_clean_command_receipts_are_required(self):
  ends=[dict(type='tool_end',name=n,call_id=str(i),is_error=False,arguments='{}',result='ok') for i,n in enumerate(['read','exec','plan'])]
  ends[1].update(arguments=json.dumps(dict(argv=['sh','-c','LC_ALL=C sort input.txt > output.txt'])),result='exit_code=0 timed_out=false truncated=false\nstdout:\n')
  starts=[dict(type='tool_start',name=r['name'],call_id=r['call_id']) for r in ends]
  rows=starts+ends+[dict(type='done',status='completed')]
  self.assertTrue(grade_history(rows)['accepted'])
  for mutate in [lambda r:r.pop(),lambda r:r[4].update(is_error=True),lambda r:r[4].update(result='exit_code=1 timed_out=false truncated=false\n'),lambda r:r[4].update(result='exit_code=0 timed_out=true truncated=false\n'),lambda r:r[4].update(call_id='unpaired'),lambda r:r[4].update(arguments='{"argv":["true"]}'),lambda r:r.append(r[4])]:
   bad=copy.deepcopy(rows);mutate(bad);self.assertFalse(grade_history(bad)['accepted'])
