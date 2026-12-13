"""Optional explicit lifecycle grant; no models or installed CLI required."""
import json
from pathlib import Path
import socket
import tempfile
import unittest
from adapters import Adapter
from pi_native_isolation import PiNativeSandbox

class OptionalGoalTool(unittest.TestCase):
    def test_default_stays_disabled_and_enabled_source_changes_are_refused(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);workspace=root/'workspace';workspace.mkdir()
            readonly=root/'readonly';readonly.mkdir();node=readonly/'node';node.write_text('fixture')
            package=readonly/'node_modules/@fixture/pi';package.mkdir(parents=True)
            endpoint=root/'exec.sock';sock=socket.socket(socket.AF_UNIX);self.addCleanup(sock.close);sock.bind(str(endpoint))
            config=root/'executor.json';config.write_text(json.dumps(dict(socket=str(endpoint),workspace=str(workspace),wall_seconds=30,output_limit=4096)));config.chmod(0o600)
            for enabled in [False,True]:
                adapter=Adapter('pi','/unused/pi',workspace,root/str(enabled),'http://127.0.0.1:1/v1','fixture')
                boundary=PiNativeSandbox(adapter,node,package,config,root/(str(enabled)+'.sb'),goal_state_tool=enabled)
                command=boundary.wrap(adapter.command('fixture'))
                self.assertEqual(any('goal_state_tool/pi.ts' in value for value in command),enabled)
                self.assertEqual((adapter.private/'goal-state-tool.json').exists(),enabled)
                if enabled:
                    key=next(iter(boundary.goal_sources));boundary.goal_sources[key]='0'*64
                    with self.assertRaisesRegex(ValueError,'goal tool source changed'):boundary.wrap(adapter.command('fixture'))
                else:self.assertEqual(boundary.goal_sources,{})
            with self.assertRaisesRegex(ValueError,'explicit goal tool boolean'):
                PiNativeSandbox(adapter,node,package,config,root/'bad.sb',goal_state_tool=1)

if __name__=='__main__':unittest.main()
