"""Preserve plugin loading order and the existing single-plugin interface."""
import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from run_coding_comparison_v1 import LiveHrns,ResponsesFrontend
class PluginMounts(unittest.TestCase):
    def test_single_and_ordered_plugins(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory).resolve();first=root/'first.lua';second=root/'second.lua'
            first.write_text('-- first');second.write_text('-- second')
            for plan,expected in [({},[]),({'coding_plugin':str(first)},[first]),({'coding_plugins':[str(first),str(second)]},[first,second])]:
                with self.subTest(plan=plan):
                    client=LiveHrns.__new__(LiveHrns);client.directory=root;client.plan=plan
                    base=['docker','run','--entrypoint','/hrns','image','-p','task']
                    with patch.object(ResponsesFrontend,'candidate_args',return_value=({},base)):
                        config,args=client.candidate_args('synthetic')
                    mounts=[args[i+1] for i,a in enumerate(args) if a=='--mount']
                    plugins=[args[i+1] for i,a in enumerate(args) if a=='--plugin']
                    self.assertEqual(plugins,[f'/catalog-{i}.lua' for i in range(len(expected))])
                    self.assertEqual(mounts,[f'type=bind,src={p},dst=/catalog-{i}.lua,readonly' for i,p in enumerate(expected)])
                    self.assertEqual(args[-2:],['-p','task'])
                    self.assertEqual(config['max_requests'],24)
