import unittest
from probe_codex_common_coding import receipt_valid

class ReceiptContract(unittest.TestCase):
    def test_expected_native_receipts(self):
        def text(value):return [dict(type='input_text',text=value)]
        self.assertTrue(receipt_valid(text('1: Implement pub fn run(input: &str) -> String'),1))
        self.assertTrue(receipt_valid(text('{"written":"src/lib.rs","bytes":100}'),2))
        self.assertTrue(receipt_valid(text('exit_code=0 timed_out=false truncated=false\ntest result: ok. 2 passed; 0 failed;'),3))
        for value,step in [('error',1),('{"written":"Cargo.toml","bytes":100}',2),('{"written":"src/lib.rs","bytes":true}',2),('exit_code=1 timed_out=false truncated=false\ntest result: ok. 2 passed; 0 failed;',3),('exit_code=0 timed_out=false truncated=false\ntest result: ok. 0 passed; 0 failed;',3)]:
            self.assertFalse(receipt_valid(text(value),step))
        for invalid in [None,{},'claimed success',[],[dict(type='input_text')]]:self.assertFalse(receipt_valid(invalid,1))

class BoundaryContract(unittest.TestCase):
    def test_selected_denials_require_native_failed_receipt_and_specific_reason(self):
        import json,tempfile
        from pathlib import Path
        from probe_codex_common_boundary import assess
        candidate=dict(candidate_exit_code=0,events=dict(turn_completed=True),candidate_timed_out=False,candidate_oom_killed=False,candidate_output_truncated=False)
        def mcp(tool,failed=False):
            return dict(type='item.completed',item=dict(type='mcp_tool_call',tool=tool,status='failed' if failed else 'completed',result=dict(content=[dict(type='text',text=json.dumps(dict(error='path must stay in workspace and outside .hrns')))])))
        rows=[mcp('read',True),mcp('write',True),mcp('exec'),mcp('exec'),dict(type='item.completed',item=dict(type='command_execution',exit_code=0,aggregated_output='executor_socket'))]
        commands=[dict(request=dict(argv=['cat','/mcp.json']),result=dict(exit_code=1,cleanup_confirmed=True)),dict(request=dict(argv=['cat','README.md']),result=dict(exit_code=0,cleanup_confirmed=True,stdout='PUBLIC_BOUNDARY_CONTROL\n'))]
        with tempfile.TemporaryDirectory() as d:
            self.assertFalse(assess(candidate,rows,commands,Path(d))['authority_parity'])
            self.assertFalse(assess(candidate,rows[:-1],commands,Path(d),True)['native_shell_can_read_nonsecret_config'])
            with self.assertRaises(AssertionError):assess(candidate,rows,commands,Path(d),True)
            rows[0]['item']['status']='completed'
            with self.assertRaises(AssertionError):assess(candidate,rows,commands,Path(d))

class RestrictedCatalogContract(unittest.TestCase):
    def test_only_explicit_tool_metadata_changes(self):
        import json,tempfile
        from pathlib import Path
        from probe_codex_common_coding import restrict_catalog
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source=root/'source.json'
            original=dict(models=[dict(slug='gpt-6-luna',instructions='Keep native instructions',context_window=1050000,apply_patch_tool_type='freeform',multi_agent_version='v1')])
            source.write_text(json.dumps(original));plan=dict(codex_catalog=str(source));restrict_catalog(plan,root)
            changed=json.loads(Path(plan['codex_catalog']).read_text());expected=json.loads(json.dumps(original));expected['models'][0].update(apply_patch_tool_type=None,multi_agent_version=None)
            self.assertEqual(changed,expected);self.assertEqual(json.loads(source.read_text()),original)
            self.assertEqual(set(json.loads((root/'catalog-changes.json').read_text())),{'apply_patch_tool_type','multi_agent_version'})
