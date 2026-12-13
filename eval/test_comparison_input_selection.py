import hashlib,json,tempfile,unittest,copy
from pathlib import Path
from unittest.mock import patch
from qualify_four_client_openai_cell import configuration
from registered_four_client_comparison import prepare,policy_directory,NATIVE_KIND,NATIVE_REPEATED_KIND,verify,ROOT,RUNTIMES
from capture_common_openai_parent_policies import capture

class Inputs(unittest.TestCase):
 def test_explicit_build_is_used_and_exact_binary_is_checked(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);binary=root/'binary';binary.write_bytes(b'controlled-build')
   record=root/'build.json';record.write_text(json.dumps(dict(passed=True,binary=str(binary),binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest())))
   plan,artifact=configuration(record)
   self.assertEqual(plan['hrns'],str(binary));self.assertEqual(artifact['binary'],str(binary))
   binary.write_bytes(b'changed')
   with self.assertRaisesRegex(ValueError,'Linux build binary differs'):configuration(record)
 def test_failed_build_is_not_a_qualified_candidate(self):
  with tempfile.TemporaryDirectory() as tmp:
   record=Path(tmp)/'build.json';record.write_text('{"passed":false}')
   with self.assertRaisesRegex(ValueError,'successful Linux build'):configuration(record)
 def test_new_registration_requires_explicit_inputs_before_output_or_configuration(self):
  for options in [{},{'build_record':'missing'},{'parent_policy':'missing'}]:
   with self.subTest(options=options),tempfile.TemporaryDirectory() as tmp,patch('registered_four_client_comparison.configuration') as config:
    output=Path(tmp)/'output'
    with self.assertRaisesRegex(ValueError,'explicit build record and parent policy'):prepare(output,kind=NATIVE_REPEATED_KIND,**options)
    self.assertFalse(output.exists());config.assert_not_called()
 def test_outside_or_legacy_policy_override_is_rejected(self):
  with tempfile.TemporaryDirectory() as tmp:
   with self.assertRaises(ValueError):policy_directory(NATIVE_REPEATED_KIND,tmp)
   with self.assertRaises(ValueError):policy_directory(NATIVE_KIND,'eval/evidence/example')
 def test_verification_hashes_the_plan_itself_after_build_validation(self):
  original=json.loads((ROOT/'eval/evidence/native-repeated-registration-v4-20261116/plan.json').read_text())
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp).resolve();evidence=root/'eval/evidence';evidence.mkdir(parents=True)
   binary=evidence/'binary';binary.write_bytes(b'controlled-runtime')
   digest=hashlib.sha256(binary.read_bytes()).hexdigest();p=copy.deepcopy(original)
   p.update(sources_sha256={},runtime_sha256={k:digest for k in RUNTIMES})
   for key in RUNTIMES:p[key]=str(binary)
   build=evidence/'build.json';build.write_text(json.dumps(dict(passed=True,binary=str(binary),binary_sha256=digest)))
   policy=evidence/'policy';policy.mkdir();policies=policy/'parent-policies.json'
   policies.write_text(json.dumps(p['native_parent_policies']))
   p.update(hrns_build_record='eval/evidence/build.json',parent_policy_directory='eval/evidence/policy',
     inputs_sha256={'eval/evidence/build.json':hashlib.sha256(build.read_bytes()).hexdigest(),
       'eval/evidence/policy/parent-policies.json':hashlib.sha256(policies.read_bytes()).hexdigest()})
   plan=evidence/'plan.json';plan.write_text(json.dumps(p))
   with patch('registered_four_client_comparison.platform.platform',return_value=p['platform']),patch('registered_four_client_comparison.ROOT',root),patch('registered_four_client_comparison.source_paths',return_value=[]),patch('registered_four_client_comparison.runtime_digest',return_value=digest),patch('registered_four_client_comparison.subprocess.check_output',side_effect=lambda args,**kwargs:args[-1]+'\n'),patch('registered_four_client_comparison.observe',return_value={'blocked':True}):
    _,status=verify(plan,pushed=False)
    p['parent_connection']=dict(version=1,id='1'*32,selection_sha256='controlled')
    p['execution_hold']=False;plan.write_text(json.dumps(p))
    selected_auth=root/'private-selected-profile'
    with patch('registered_four_client_comparison.auth_directory',return_value=selected_auth) as resolved,patch('registered_four_client_comparison.observe',return_value={'blocked':False}) as pause:
     _,selected_status=verify(plan,pushed=False)
     resolved.assert_called_once_with(p['parent_connection']);pause.assert_called_once_with(selected_auth)
     self.assertTrue(selected_status['registration_gates_clear'])
    with patch('registered_four_client_comparison.auth_directory',side_effect=ValueError('selected connection changed')):
     with self.assertRaisesRegex(ValueError,'selected connection changed'):verify(plan,pushed=False)
   self.assertTrue(status['frozen_inputs_verified']);self.assertFalse(status['registration_gates_clear'])
 def test_capture_requires_paired_binary_and_model_before_side_effects(self):
  for options in [{'binary':Path('unused')},{'model':'unused'}]:
   with self.subTest(options=options),tempfile.TemporaryDirectory() as tmp,patch('capture_common_openai_parent_policies.configuration') as config:
    output=Path(tmp)/'output'
    with self.assertRaises(ValueError):capture(output,**options)
    self.assertFalse(output.exists());config.assert_not_called()
if __name__=='__main__':unittest.main()
