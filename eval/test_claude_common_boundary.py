import json,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from probe_claude_common_boundary import Fixture,text,unavailable,connected_control_command
from executor import command
class ClaudeBoundary(unittest.TestCase):
 def test_actual_ten_native_requests_meet_specific_boundary_receipts(self):
  f=Fixture()
  try:
   f.network_argv=['fixed']
   rows=json.loads((Path(__file__).parent/'evidence/claude-linux-boundary-v2-20261113/requests.json').read_text())
   for row in rows:self.assertEqual(f.reply(row['path'],row['body'])[0],200)
   self.assertIsNone(f.failure);self.assertEqual(len(f.receipts),9)
  finally:f.server_close()
 def test_generic_errors_do_not_prove_native_tools_are_unavailable(self):
  good=dict(is_error=True,content='<tool_use_error>Error: No such tool available: Bash.</tool_use_error>')
  self.assertTrue(unavailable(good,'Bash'));self.assertFalse(unavailable(good,'Write'))
  self.assertFalse(unavailable(dict(good,is_error=False),'Bash'))
  self.assertFalse(unavailable(dict(good,content='Bash service temporarily unavailable'),'Bash'))
 def test_malformed_or_nontext_content_is_not_trusted_as_a_receipt(self):
  for c in [None,{},[dict(type='image',text='No such tool available: Bash')],[dict(type='text')]]:
   self.assertEqual(text(dict(content=c)),'')
 def test_connected_control_matches_command_builder_except_network(self):
  with tempfile.TemporaryDirectory() as tmp:
   w=SimpleNamespace(docker=SimpleNamespace(program='/usr/local/bin/docker'),directory=Path(tmp),uid=501,gid=20,owner='a'*64,name='hrns-workspace-'+'b'*32)
   image='sha256:'+'c'*64;name='hrns-exec-'+'d'*32;argv=['/bin/busybox','true']
   common=command(w.docker.program,image,w.directory,argv,name,w.uid,w.gid,256,5,owner=w.owner,workspace_mib=32,workspace_inodes=4096,workspace_volume=w.name,parent_deadline=True)
   connected=connected_control_command(w,image,argv,name);at=common.index('--network')
   self.assertEqual(common[at+1],'none');self.assertEqual(connected[at+1],'bridge');connected[at+1]='none';self.assertEqual(connected,common)
 def test_invalid_turn_limit_is_refused_before_starting_a_candidate(self):
  from probe_linux_claude import Frontend
  for n in [0,17,True,'10']:
   with tempfile.TemporaryDirectory() as tmp:
    f=Frontend.__new__(Frontend);f.directory=Path(tmp);f.workspace=SimpleNamespace(uid=501,gid=20);f.cell={'max_turns':n}
    with self.assertRaises(ValueError):f.candidate_args('synthetic')
if __name__=='__main__':unittest.main()
