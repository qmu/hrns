import json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from selected_parent_connection import capture,auth_directory
from provider_pause import observe
from run_coding_comparison_v1 import parent_auth_directory

class SelectedConnectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.home=Path(self.tmp.name)
        self.auth=self.home/'.local/share/hrns-control/auth';self.auth.mkdir(parents=True,mode=0o700)
        self.selected=self.auth/'selected-connection.json';self.id='1'*32
        self.profile=self.home/'.local/share/hrns-control/connections'/self.id;self.profile.mkdir(parents=True,mode=0o700)
        self.save(dict(id=self.id,model=''))
    def save(self,value):
        self.selected.write_text(json.dumps(value));self.selected.chmod(0o600)
    def test_frozen_profile_does_not_inherit_legacy_pause_or_read_credentials(self):
        (self.auth/'inference-pause.json').write_text('{"paused":true}');(self.auth/'inference-pause.json').chmod(0o600)
        # No credentials exist; metadata resolution must not require/read any.
        binding=capture(self.home)
        self.assertEqual(auth_directory(binding,self.home),self.profile)
        self.assertFalse(observe(self.profile)['blocked']);self.assertTrue(observe(self.auth)['blocked'])
        with patch('pathlib.Path.home',return_value=self.home):
            self.assertEqual(parent_auth_directory({'kind':'four_client_native_repeated_v4','parent_connection':binding}),self.profile)
            self.assertEqual(parent_auth_directory({'kind':'full_guidance_ab_v1','parent_connection':binding}),self.profile)
            self.assertEqual(parent_auth_directory({'kind':'concise_fan_discovery_v1','parent_connection':binding}),self.profile)
            self.assertEqual(parent_auth_directory({}),self.auth)
    def test_changed_selection_stops_instead_of_following_new_account(self):
        binding=capture(self.home);self.save(dict(id='2'*32,model=''))
        with self.assertRaises((ValueError,OSError)):auth_directory(binding,self.home)
    def test_model_metadata_changes_also_invalidate_registration(self):
        binding=capture(self.home);self.save(dict(id=self.id,model='gpt-other'))
        with self.assertRaises(ValueError):auth_directory(binding,self.home)
    def test_profile_pause_is_independent_and_never_cleared(self):
        f=self.profile/'inference-pause.json';f.write_text('{"paused":true}');f.chmod(0o600)
        binding=capture(self.home);self.assertTrue(observe(auth_directory(binding,self.home))['blocked']);self.assertEqual(json.loads(f.read_text()),{'paused':True})
    def test_old_kinds_and_empty_auth_cannot_inject_new_binding(self):
        for plan in [dict(kind='four_client_native_v3'),dict(kind='four_client_native_repeated_v4',qualification_empty_auth=True)]:
            with self.assertRaises(ValueError):parent_auth_directory(dict(plan,parent_connection=capture(self.home)))
    def test_bad_metadata_and_unsafe_paths_are_refused(self):
        for value in [[],dict(id='../escape'),dict(id='legacy'),dict(id='claude-code'),dict(id='A'*32)]:
            self.save(value)
            with self.assertRaises(ValueError):capture(self.home)
        self.save(dict(id=self.id));self.selected.chmod(0o644)
        with self.assertRaises(ValueError):capture(self.home)
        self.selected.unlink();self.selected.symlink_to(self.auth/'missing')
        with self.assertRaises(OSError):capture(self.home)
    def test_profile_symlink_or_public_directory_refused(self):
        self.profile.chmod(0o755)
        with self.assertRaises(ValueError):capture(self.home)
        self.profile.chmod(0o700);self.profile.rmdir();self.profile.symlink_to(self.auth,target_is_directory=True)
        with self.assertRaises(ValueError):capture(self.home)
    def test_extra_binding_fields_and_boolean_version_refused(self):
        b=capture(self.home)
        for bad in [dict(b,auth_directory='/tmp/elsewhere'),dict(b,version=True),dict(b,id='2'*32)]:
            with self.assertRaises((ValueError,OSError)):auth_directory(bad,self.home)

if __name__=='__main__':unittest.main()
