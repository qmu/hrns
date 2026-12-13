import unittest
from run_codex_native_coding import terminal


class TerminalContract(unittest.TestCase):
    def test_exact_final_message_and_completed_turn_required(self):
        def message(text):
            return dict(type='item.completed', item=dict(type='agent_message', text=text))
        good=[message('DONE'),dict(type='turn.completed')]
        self.assertTrue(terminal(good,'DONE'))
        for rows in [[],[message('DONE')],good+[dict(type='turn.failed')],
                     [message('DONE'),message('extra'),dict(type='turn.completed')],
                     [message('extra DONE'),dict(type='turn.completed')]]:
            self.assertFalse(terminal(rows,'DONE'))


class RegisteredFrontendContract(unittest.TestCase):
    def test_registered_native_tool_switch_is_required_and_reaches_actual_launch(self):
        import json
        import tempfile
        from pathlib import Path
        from probe_codex_common_coding import Frontend
        from run_codex_native_coding import verify, ROOT
        from test_frontend_memory import FakeWorkspace
        frozen=json.loads((ROOT/'eval/evidence/codex-portable-real-registration-20261115/plan.json').read_text())
        with self.assertRaisesRegex(AssertionError,'explicitly disable native shell'):
            verify(Path('not-read'),frozen)
        with tempfile.TemporaryDirectory() as temporary:
            output=Path(temporary)
            fixed=dict(frozen,disable_native_shell=True)
            frontend=Frontend(fixed,dict(frontend='codex',candidate_memory_mib=1024,candidate_pids=128),
                              FakeWorkspace(),output,0)
            config,args=frontend.candidate_args('synthetic-only')
            launch=json.loads((output/'launch.json').read_text())
            self.assertIn('features.shell_tool=false',launch)
            self.assertIn('model_reasoning_effort="high"',launch)
            self.assertIn('model_reasoning_summary="none"',launch)
            enabled=[value for value in launch if value.startswith('mcp_servers.hrns_eval.enabled_tools=')]
            self.assertEqual(len(enabled),1)
            self.assertEqual(json.loads(enabled[0].split('=',1)[1]),['read','write','exec'])


class EffectiveBundleContract(unittest.TestCase):
    def test_bundle_matches_fresh_render_and_catches_dropped_switch_before_start(self):
        import json,tempfile
        from pathlib import Path
        from probe_codex_common_coding import Frontend
        from run_codex_native_coding import RegisteredFrontend,ROOT
        from effective_frontend import rendered_bundle
        from test_frontend_memory import FakeWorkspace
        frozen=json.loads((ROOT/'eval/evidence/codex-portable-real-registration-20261115/plan.json').read_text())
        fixed=dict(frozen,disable_native_shell=True)
        cell=dict(frontend='codex',candidate_memory_mib=1024,candidate_pids=128)
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            render=root/'render';render.mkdir()
            config,_=Frontend(fixed,cell,FakeWorkspace(),render,0,prompt=fixed['prompt']).candidate_args('synthetic-only')
            fixed['frontend_bundle']=rendered_bundle(config,render,'codex','synthetic-only')
            actual=root/'actual';actual.mkdir()
            RegisteredFrontend(fixed,cell,FakeWorkspace(),actual,0,prompt=fixed['prompt']).candidate_args('synthetic-only')
            self.assertTrue((actual/'effective-frontend.json').exists())
            bad=root/'bad';bad.mkdir()
            with self.assertRaisesRegex(ValueError,'candidate not started'):
                RegisteredFrontend(dict(fixed,disable_native_shell=False),cell,FakeWorkspace(),bad,0,prompt=fixed['prompt']).candidate_args('synthetic-only')


if __name__ == '__main__':
    unittest.main()
