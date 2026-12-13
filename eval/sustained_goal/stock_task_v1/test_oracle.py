"""Byte-preserving cumulative inputs; no inference or candidate execution."""
import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from . import oracle

class CumulativeInputs(unittest.TestCase):
 def cumulative_input(self,raw):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);(root/'events').mkdir();(root/'events'/'batch-0.csv').write_bytes(raw)
   with patch.object(oracle,'BASE',root):return oracle.cumulative(0)

 def test_crlf_whitespace_and_normalized_duplicate_are_preserved(self):
  raw=b' \t\r\nx, RECEIVE ,jade,0009\r\nx,RECEIVE,jade,9\r\n'
  self.assertEqual(self.cumulative_input(raw),('stock-v1\nx,RECEIVE,jade,9\n','jade,9,0,9\n'))

 def test_bare_cr_cannot_be_repaired_by_file_reading(self):
  with self.assertRaisesRegex(ValueError,'bare CR'):
   self.cumulative_input(b'x,RECEIVE,jade,9\r')

 def test_invalid_utf8_is_not_replaced(self):
  with self.assertRaises(UnicodeDecodeError):self.cumulative_input(b'x,RECEIVE,jade,9\xff\n')

 def test_registered_lf_events_keep_exact_expectations(self):
  journal='stock-v1\ne001,RECEIVE,alpha,10\ne002,RECEIVE,beta,7\ne003,RESERVE,alpha,3\n'
  self.assertEqual(oracle.cumulative(0),(journal,'alpha,10,3,7\nbeta,7,0,7\n'))
  journal+='e004,SHIP,alpha,2\ne005,RELEASE,alpha,1\ne006,RECEIVE,beta,5\n'
  self.assertEqual(oracle.cumulative(1),(journal,'alpha,8,0,8\nbeta,12,0,12\n'))
  journal+='e007,COUNT,beta,9\ne008,RESERVE,beta,4\n'
  self.assertEqual(oracle.cumulative(2),(journal,'alpha,8,0,8\nbeta,9,4,5\n'))
