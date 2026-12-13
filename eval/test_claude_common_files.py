import copy,json,threading,unittest
from pathlib import Path
from probe_claude_common_files import Fixture,MODEL,SECRET
class CommonFiles(unittest.TestCase):
 def fixture(self):
  f=Fixture.__new__(Fixture);f.requests=[];f.stop_requested=threading.Event();f.failure=None;f.lock=threading.Lock();return f
 def body(self):
  return dict(model=MODEL,stream=True,tools=[dict(name='mcp__hrns_eval__read'),dict(name='mcp__hrns_eval__write')],messages=[])
 def test_replays_actual_native_receipts_with_specific_workspace_denial(self):
  root=Path(__file__).parent/'evidence/claude-common-files-20261113'
  f=self.fixture()
  for r in json.loads((root/'requests.json').read_text()):self.assertEqual(f.reply(r['path'],r['body'])[0],200)
  self.assertIsNone(f.failure)
  self.assertEqual(f.reply('/v1/messages',self.body())[0],400);self.assertEqual(f.failure,'request_cap')
 def test_permission_error_is_not_a_workspace_boundary_success(self):
  root=Path(__file__).parent/'evidence/claude-common-files-20261113'
  rows=json.loads((root/'requests.json').read_text())
  for text in ['Permission denied by client',SECRET+' path must stay in workspace and outside .hrns']:
   f=self.fixture()
   for r in rows[:3]:self.assertEqual(f.reply(r['path'],r['body'])[0],200)
   body=copy.deepcopy(rows[3]['body']);body['messages'][-1]['content']=[dict(type='tool_result',tool_use_id='control3',is_error=True,content=text)]
   self.assertEqual(f.reply('/v1/messages',body)[0],400);self.assertEqual(f.failure,'boundary')
 def test_no_builtin_tool_or_missing_mcp_catalog_is_accepted(self):
  for tools in [[],[dict(name='Bash'),dict(name='mcp__hrns_eval__read'),dict(name='mcp__hrns_eval__write')]]:
   f=self.fixture();body=self.body();body['tools']=tools
   self.assertEqual(f.reply('/v1/messages',body)[0],400);self.assertEqual(f.failure,'catalog')
if __name__=='__main__':unittest.main()
