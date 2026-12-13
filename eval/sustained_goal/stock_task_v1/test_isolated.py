"""Bounded grader lease admission, no Docker or candidate execution."""
import unittest
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from unittest.mock import Mock
from stock_task_v1.isolated import Workspace
class GraderLeaseBounds(unittest.TestCase):
 def test_invalid_lease_memory_fails_before_any_docker_operation(self):
  for value in [None,True,0,15,129,1000000]:
   docker=Mock()
   with self.subTest(value=value),self.assertRaisesRegex(ValueError,'bounded lease memory'):
    Workspace(docker,'sha256:'+'0'*64,'/unused',lease_memory_mib=value)
   docker.inspect.assert_not_called();docker.run.assert_not_called()

class ProtectedSubmission(unittest.TestCase):
 def test_modified_or_linked_public_inputs_never_start_isolated_subject(self):
  import shutil,tempfile
  from pathlib import Path
  from unittest.mock import patch
  from stock_task_v1.oracle import BASE
  from stock_task_v1.grade_submission import assess
  for mode in ['manifest','test','symlink','parent-symlink','hardlink']:
   with self.subTest(mode=mode),tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)/'source';shutil.copytree(BASE/'seed',root)
    target=root/('Cargo.toml' if mode=='manifest' else 'tests/public.rs')
    if mode=='parent-symlink':shutil.rmtree(root/'tests');(root/'tests').symlink_to(BASE/'seed/tests')
    elif mode=='hardlink':
     import os
     other=Path(tmp)/'public-copy';other.write_bytes(target.read_bytes());target.unlink();os.link(other,target)
    elif mode=='symlink':target.unlink();target.symlink_to(BASE/'seed/tests/public.rs')
    else:target.write_text(target.read_text()+'\nchanged')
    with patch('stock_task_v1.grade_submission.IsolatedStock') as execution:
     result=assess(root,Path(tmp)/'grade',0,'unused','unused')
    execution.assert_not_called();self.assertFalse(result['accepted']);self.assertTrue(result['measured'])
    self.assertTrue(result['cleanup_confirmed']);self.assertEqual(result['reason'],'protected_inputs_changed')
