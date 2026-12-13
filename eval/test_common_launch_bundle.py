import json,tempfile,types,unittest
from pathlib import Path
from unittest.mock import Mock
from effective_frontend import common_launch_bundle,require_registered_bundle
from frontend_memory import NativeFrontend

class LaunchBundle(unittest.TestCase):
    def frontend(self,root,suffix):
        root.mkdir();(root/'hrns.json').write_text('{"model":"fixture"}')
        return types.SimpleNamespace(directory=root,cell=dict(frontend='hrns'),candidate='candidate-'+suffix,
            network='network-'+suffix,relay='relay-'+suffix,owner='owner-'+suffix,
            workspace=types.SimpleNamespace(name='volume-'+suffix),prompt='Read README.md.')
    def args(self,f,token):
        return ['create','--name',f.candidate,'--network',f.network,'--label','owner='+f.owner,
            '--mount','volume='+f.workspace.name,'--mount','file='+str(f.directory/'hrns.json'),
            '--env','TOKEN='+token,'--memory=1024m']
    def test_ephemeral_names_and_capability_do_not_change_registered_launch(self):
        with tempfile.TemporaryDirectory() as tmp:
            a=self.frontend(Path(tmp)/'a','first');b=self.frontend(Path(tmp)/'b','second')
            left=common_launch_bundle(a,{},self.args(a,'cap-first'),'cap-first')
            right=common_launch_bundle(b,{},self.args(b,'cap-second'),'cap-second')
            self.assertEqual(left,right);self.assertNotIn('cap-first',json.dumps(left))
            changed=self.args(b,'cap-second');changed[-1]='--memory=2048m'
            with self.assertRaises(ValueError):require_registered_bundle(left,common_launch_bundle(b,{},changed,'cap-second'))
    def test_mismatch_refuses_before_docker_candidate_create(self):
        with tempfile.TemporaryDirectory() as tmp:
            f=self.frontend(Path(tmp)/'root','case');args=self.args(f,'cap')
            expected=common_launch_bundle(f,{},args,'cap');args[-1]='--memory=2048m'
            native=object.__new__(NativeFrontend);native.__dict__.update(vars(f));native.docker=Mock()
            native.expected_frontend_bundle=expected;native.candidate_args=lambda token:({},args)
            with self.assertRaises(ValueError):native.run('cap')
            native.docker.run.assert_not_called()
    def test_capability_in_settings_is_refused_instead_of_recorded(self):
        with tempfile.TemporaryDirectory() as tmp:
            f=self.frontend(Path(tmp)/'root','case');(f.directory/'hrns.json').write_text('{"token":"cap"}')
            with self.assertRaises(ValueError):common_launch_bundle(f,{},self.args(f,'cap'),'cap')

if __name__=='__main__':unittest.main()
