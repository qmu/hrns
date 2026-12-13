from contextlib import ExitStack,nullcontext
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from common_executor_clients import attach

class CommonGoalTools(unittest.TestCase):
    def case(self,root,arm):
        config=root/'config.json';config.write_text('{}');directory=root/'assembly';directory.mkdir()
        calls=[]
        adapter=SimpleNamespace(arm=arm,binary='/unused/opencode',workspace=root,
            env={'OPENCODE_CONFIG_CONTENT':'{"plugins":[]}'},frozen=lambda *args:calls.append(('frozen',args)),
            attach_private_server=lambda *args:calls.append(('attached',args)))
        return adapter,config,directory,calls

    def test_bool_gate_and_hrns_refuse_external_state_tool(self):
        with tempfile.TemporaryDirectory() as t,ExitStack() as stack:
            root=Path(t);adapter,config,directory,_=self.case(root,'hrns')
            for flag in [1,None,'true']:
                with self.assertRaisesRegex(ValueError,'boolean'):attach(stack,adapter,config,directory,goal_state_tool=flag)
            with self.assertRaises(ValueError):attach(stack,adapter,config,directory,goal_state_tool=True)

    def test_pi_explicit_flag_forwarded(self):
        with tempfile.TemporaryDirectory() as t,ExitStack() as stack,patch('common_executor_clients.PiNativeSandbox') as boundary:
            root=Path(t);adapter,config,directory,_=self.case(root,'pi')
            attach(stack,adapter,config,directory,node='/node',pi_package='/pi',goal_state_tool=True)
            self.assertTrue(boundary.call_args.kwargs['goal_state_tool'])

    def test_opencode_attaches_only_after_both_plugins_active(self):
        for ready in [False,True]:
            with self.subTest(ready=ready),tempfile.TemporaryDirectory() as t,ExitStack() as stack:
                root=Path(t);adapter,config,directory,calls=self.case(root,'opencode')
                plugins=[dict(id='hrns.native-command-evaluation',state={'status':'active'})]
                if ready:plugins.append(dict(id='hrns.explicit-goal-state-evaluation',state={'status':'active'}))
                fake=SimpleNamespace(sha256='fixture',server_command=lambda *args:None)
                with patch('common_executor_clients.OpenCodeNativeSandbox',return_value=fake) as boundary,patch('common_executor_clients.private_server',return_value=nullcontext(('http://127.0.0.1:1',{'OPENCODE_SERVER_PASSWORD':'fixture-only'}))),patch('common_executor_clients.private_get',return_value={'data':plugins}),patch('common_executor_clients.time.monotonic',side_effect=[0,11]):
                    if ready:attach(stack,adapter,config,directory,goal_state_tool=True)
                    else:
                        with self.assertRaisesRegex(RuntimeError,'readiness'):attach(stack,adapter,config,directory,goal_state_tool=True)
                self.assertEqual(any(c[0]=='attached' for c in calls),ready)
                self.assertTrue(boundary.call_args.kwargs['goal_state_tool'])
                selected=json.loads(adapter.env['OPENCODE_CONFIG_CONTENT'])['plugins']
                self.assertEqual(len(selected),2)

    def test_opencode_goal_source_guard_refuses_changed_parent_source(self):
        import hashlib,sys
        from opencode_native_isolation import OpenCodeNativeSandbox
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);policy=root/'policy.sb';policy.write_text('fixture policy')
            source=root/'goal-source';source.write_text('frozen source')
            boundary=object.__new__(OpenCodeNativeSandbox)
            boundary.binary=Path(sys.executable).resolve();boundary.path=policy
            boundary.sha256=hashlib.sha256(policy.read_bytes()).hexdigest()
            boundary.goal_sources={str(source):hashlib.sha256(source.read_bytes()).hexdigest()}
            boundary.wrap([str(boundary.binary),'--version'])
            source.write_text('changed local test source')
            with self.assertRaisesRegex(ValueError,'goal tool source changed'):boundary.wrap([str(boundary.binary),'--version'])

    def test_duplicate_goal_plugin_refuses_before_starting_server(self):
        with tempfile.TemporaryDirectory() as t,ExitStack() as stack,patch('common_executor_clients.private_server') as server:
            root=Path(t);adapter,config,directory,_=self.case(root,'opencode')
            plugin=Path(__file__).parent/'goal_state_tool/opencode'
            adapter.env['OPENCODE_CONFIG_CONTENT']=json.dumps(dict(plugins=[dict(package=str(plugin))]))
            with self.assertRaisesRegex(ValueError,'already configured'):attach(stack,adapter,config,directory,goal_state_tool=True)
            server.assert_not_called()
