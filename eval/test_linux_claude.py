import json,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from probe_linux_claude import close_workspace,LinuxFixture
class LinuxClaude(unittest.TestCase):
 def test_void_close_success_is_not_misclassified_and_failure_is_preserved(self):
  report={};method=Mock(return_value=None);close_workspace(SimpleNamespace(close=method),report)
  method.assert_called_once();self.assertIs(report['workspace_cleanup_confirmed'],True)
  failed={};method=Mock(side_effect=RuntimeError('SYNTHETIC_SECRET'))
  close_workspace(SimpleNamespace(close=method),failed)
  self.assertIs(failed['workspace_cleanup_confirmed'],False);self.assertEqual(failed['cleanup_error_type'],'RuntimeError');self.assertNotIn('SYNTHETIC_SECRET',json.dumps(failed))
 def test_actual_four_linux_messages_are_accepted_by_same_tool_contract(self):
  import threading
  f=LinuxFixture.__new__(LinuxFixture);f.requests=[];f.stop_requested=threading.Event();f.failure=None;f.lock=threading.Lock()
  rows=json.loads((Path(__file__).parent/'evidence/claude-linux-common-v2-20261113/requests.json').read_text())
  for r in rows:self.assertEqual(f.reply(r['path'],r['body'])[0],200)
  self.assertIsNone(f.failure)
 def test_parent_executor_route_is_not_counted_as_model_inference(self):
  from unittest.mock import patch
  f=LinuxFixture.__new__(LinuxFixture)
  with patch('probe_linux_claude.delegated_command',return_value=(200,b'fixed')) as route:
   self.assertEqual(f.reply('/exec',{'argv':['true']}),(200,b'fixed'));route.assert_called_once()
if __name__=='__main__':unittest.main()
