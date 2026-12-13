import json,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from probe_claude_common_coding import Fixture,receipt,bounds,MODEL
from probe_linux_claude import Frontend
from probe_claude_model_policy import object_absent
class ClaudeCoding(unittest.TestCase):
 def body(self):return dict(model=MODEL,stream=True,tools=[dict(name='mcp__hrns_eval__'+n) for n in ['read','write','exec']],messages=[dict(role='user',content='task')])
 def test_native_beta_query_is_allowed_but_foreign_route_and_builtin_are_not(self):
  for path,expected in [('/v1/messages?beta=true',200),('/v1/responses',400)]:
   f=Fixture('intervals',False)
   try:self.assertEqual(f.reply(path,self.body())[0],expected)
   finally:f.server_close()
  f=Fixture('intervals',False)
  try:
   b=self.body();b['tools'].append(dict(name='Bash'));self.assertEqual(f.reply('/v1/messages',b)[0],400)
  finally:f.server_close()
 def test_tool_receipts_require_actual_positive_tests_and_write_metadata(self):
  def r(text,failed=False):return dict(content=[dict(type='text',text=text)],is_error=failed)
  self.assertTrue(receipt(r('{"written":"src/lib.rs","bytes":200}'),2))
  self.assertTrue(receipt(r('exit_code=0 timed_out=false truncated=false\ntest result: ok. 2 passed; 0 failed;'),3))
  for text in ['claimed tests passed','exit_code=1 timed_out=false truncated=false\ntest result: ok. 2 passed; 0 failed;','exit_code=0 timed_out=false truncated=false\ntest result: ok. 0 passed; 0 failed;']:
   self.assertFalse(receipt(r(text),3))
  self.assertFalse(receipt(r('{"written":"src/lib.rs","bytes":200}',True),2))
 def test_requested_prompt_and_read_permission_reach_actual_launch(self):
  with tempfile.TemporaryDirectory() as t:
   f=Frontend.__new__(Frontend);f.directory=Path(t);f.cell={'allowed_tools':['read','write','exec']};f.workspace=SimpleNamespace(uid=501,gid=20);f.plan={'claude':'/fixed/claude','hrns':'/fixed/hrns'};f.prompt='Actual task prompt';f.image='fixed';f.common_args=lambda env,mounts:[]
   f.candidate_args('synthetic');launch=json.loads((Path(t)/'launch.json').read_text());self.assertEqual(launch[-1],f.prompt);self.assertIn('mcp__hrns_eval__read',launch)
 def test_fixed_native_model_policy_reaches_launch_and_only_public_environment(self):
  with tempfile.TemporaryDirectory() as t:
   f=Frontend.__new__(Frontend);f.directory=Path(t);f.cell=dict(model='claude-sonnet-4-6',effort='high',max_output_tokens=4096,thinking='disabled');f.workspace=SimpleNamespace(uid=501,gid=20);f.plan={'claude':'/fixed/claude','hrns':'/fixed/hrns'};f.prompt='Read-only check';f.image='fixed'
   seen={}
   def args(env,mounts):seen.update(env);return []
   f.common_args=args;f.candidate_args('synthetic')
   launch=json.loads((Path(t)/'launch.json').read_text())
   self.assertEqual(launch[launch.index('--model')+1],'claude-sonnet-4-6');self.assertEqual(launch[launch.index('--effort')+1],'high')
   self.assertEqual(seen['MAX_THINKING_TOKENS'],'0');self.assertEqual(seen['CLAUDE_CODE_MAX_OUTPUT_TOKENS'],'4096');self.assertEqual(seen['CLAUDE_CODE_MAX_RETRIES'],'0')
   self.assertEqual(seen['ANTHROPIC_API_KEY'],'synthetic-local-only')
 def test_invalid_native_policy_is_rejected_before_launch_files(self):
  for field,value in [('model','gpt-6-luna'),('model','claude-'),('model','claude-a\n'),('effort','unbounded'),('max_output_tokens',True),('max_output_tokens',0),('max_output_tokens',128001),('thinking','enabled')]:
   with tempfile.TemporaryDirectory() as t:
    f=Frontend.__new__(Frontend);f.directory=Path(t);f.cell={field:value};f.workspace=SimpleNamespace(uid=501,gid=20);f.plan={};f.prompt='test';f.image='fixed';f.common_args=lambda *_:[]
    with self.assertRaises(ValueError):f.candidate_args('synthetic')
    self.assertFalse((Path(t)/'launch.json').exists())
 def test_cleanup_requires_kind_specific_missing_object_not_an_arbitrary_docker_error(self):
  messages={'container':b'Error response from daemon: No such container: owned', 'network':b'Error response from daemon: network owned not found', 'volume':b'Error response from daemon: get owned: no such volume'}
  for kind,stderr in messages.items():
   self.assertTrue(object_absent(SimpleNamespace(returncode=1,stdout=b'[]\n',stderr=stderr+b'\n'),kind,'owned'))
   for bad in [b'permission denied',b'Cannot connect to the Docker daemon',stderr.replace(b'owned',b'unrelated')]:
    self.assertFalse(object_absent(SimpleNamespace(returncode=1,stdout=b'[]\n',stderr=bad),kind,'owned'))
   self.assertFalse(object_absent(SimpleNamespace(returncode=0,stdout=b'[]',stderr=stderr),kind,'owned'))
 def test_resource_profile_must_match_both_memory_and_workspace_quota(self):
  h=dict(Memory=1073741824,MemorySwap=1073741824,PidsLimit=128,NanoCpus=1000000000,ReadonlyRootfs=True);v=dict(type='tmpfs',o='size=32m,nr_inodes=4096,mode=0700')
  self.assertTrue(bounds(h,v));self.assertFalse(bounds(dict(h,Memory=0),v));self.assertFalse(bounds(h,dict(v,o='size=64m,nr_inodes=4096')))
if __name__=='__main__':unittest.main()
