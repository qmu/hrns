import copy,json,threading,unittest
from pathlib import Path
from probe_claude_common_commands import Fixture,MODEL
class CommonCommands(unittest.TestCase):
 def fixture(self):
  f=Fixture.__new__(Fixture);f.requests=[];f.stop_requested=threading.Event();f.failure=None;f.lock=threading.Lock();return f
 def rows(self):return json.loads((Path(__file__).parent/'evidence/claude-common-commands-v3-20261113/requests.json').read_text())
 def test_replays_actual_native_compile_and_second_container_output(self):
  f=self.fixture()
  for r in self.rows():self.assertEqual(f.reply(r['path'],r['body'])[0],200)
  self.assertIsNone(f.failure)
  r=self.rows()[0];self.assertEqual(f.reply(r['path'],r['body'])[0],400);self.assertEqual(f.failure,'request_cap')
 def test_wrong_exit_or_absent_binary_output_does_not_complete(self):
  for text,reason in [('exit_code=1 timed_out=false LINUX_COMMON_EXEC_OK','command_exit'),('exit_code=0 timed_out=false no expected marker','binary_output')]:
   f=self.fixture();rows=self.rows()
   for r in rows[:3]:self.assertEqual(f.reply(r['path'],r['body'])[0],200)
   body=copy.deepcopy(rows[3]['body']);body['messages'][-1]['content']=[dict(type='tool_result',tool_use_id='control3',content=text)]
   self.assertEqual(f.reply('/v1/messages',body)[0],400);self.assertEqual(f.failure,reason)
 def test_builtin_shell_cannot_masquerade_as_native_mcp_command(self):
  f=self.fixture();body=copy.deepcopy(self.rows()[0]['body']);body['tools'].append(dict(name='Bash'))
  self.assertEqual(f.reply('/v1/messages',body)[0],400);self.assertEqual(f.failure,'catalog')

class QuotaControls(unittest.TestCase):
 def report(self):return json.loads((Path(__file__).parent/'evidence/claude-common-quota-v2-20261113/result.json').read_text())
 def test_actual_quota_policy_and_two_dimensions_are_observed(self):
  from probe_claude_common_commands import quota_qualified
  self.assertTrue(quota_qualified(self.report()))
 def test_wrong_dimension_unknown_or_missing_policy_does_not_qualify(self):
  from probe_claude_common_commands import quota_qualified
  for change in ['bytes','inodes','policy','timeout','success']:
   r=copy.deepcopy(self.report())
   if change=='bytes':r['quota_controls'][1]['workspace_bytes']=32*1048576
   if change=='inodes':r['quota_controls'][1]['workspace_files']=10
   if change=='policy':r['command_receipts'][0]['policy']['workspace_quota']=None
   if change=='timeout':r['quota_controls'][1]['result']['timed_out']=True
   if change=='success':r['quota_controls'][0]['result']['exit_code']=0
   with self.subTest(change=change):self.assertFalse(quota_qualified(r))

if __name__=='__main__':unittest.main()
