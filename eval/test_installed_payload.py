import os,tempfile,unittest
from pathlib import Path
from installed_payload import inventory
class PayloadInventory(unittest.TestCase):
 def test_explicit_roots_do_not_follow_external_links_or_double_count_hardlinks(self):
  with tempfile.TemporaryDirectory() as tmp:
   base=Path(tmp);root=base/'payload';root.mkdir();outside=base/'outside';outside.write_bytes(b'x'*100)
   a=root/'a';a.write_bytes(b'123');os.link(a,root/'hardlink');(root/'link').symlink_to(outside)
   result=inventory([root,a]);self.assertEqual(result['logical_file_bytes'],3);self.assertEqual(result['unique_files'],1)
   self.assertEqual(sum(r['kind']=='symlink' for r in result['entries']),1)
   with_external=inventory([root,outside]);self.assertEqual(with_external['logical_file_bytes'],103)
 def test_fifo_is_not_silently_treated_as_a_zero_byte_file(self):
  with tempfile.TemporaryDirectory() as tmp:
   os.mkfifo(Path(tmp)/'pipe')
   with self.assertRaises(ValueError):inventory([tmp])
