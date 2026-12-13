import json,unittest
from readiness import MARKER,completed
class CompletionTests(unittest.TestCase):
 def test_final_marker_requires_native_completion(self):
  self.assertFalse(completed('hrns',json.dumps(dict(type='user',content=MARKER)).encode()))
  self.assertFalse(completed('hrns',json.dumps(dict(type='done',status='partial',text=MARKER)).encode()))
  self.assertTrue(completed('hrns',json.dumps(dict(type='done',status='answered',text=MARKER)).encode()))
  self.assertTrue(completed('hrns',json.dumps(dict(event=dict(type='done',status='answered',text=MARKER))).encode()))
  self.assertFalse(completed('hrns',json.dumps(dict(event=dict(type='done',status='partial',text=MARKER))).encode()))
  self.assertTrue(completed('claude_code',json.dumps(dict(type='result',is_error=False,result=MARKER)).encode()))
  self.assertFalse(completed('claude_code',json.dumps(dict(type='result',is_error=True,result=MARKER)).encode()))
  pi=dict(type='agent_end',messages=[dict(role='assistant',stopReason='stop',content=[dict(type='text',text=MARKER)])])
  self.assertTrue(completed('pi',json.dumps(pi).encode()));pi['messages'][-1]['stopReason']='error'
  self.assertFalse(completed('pi',json.dumps(pi).encode()))
