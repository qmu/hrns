import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from host_command_fixture import HostCommandFixture,validate,unique
from adapters import Adapter


class FixedHostCommands(unittest.TestCase):
    def test_invalid_protocol_and_ambiguous_json_are_not_commands(self):
        valid=dict(argv=['cargo','build','--offline'],timeout_secs=45,output_limit=65536)
        self.assertEqual(validate(valid),valid['argv'])
        for changed in [dict(timeout_secs=True),dict(timeout_secs=46),dict(output_limit=False),dict(stream=1),dict(argv=['x\0']),dict(extra='x')]:
            with self.subTest(changed=changed),self.assertRaises(ValueError):validate(valid|changed)
        with self.assertRaises(ValueError):unique([('argv',[]),('argv',[])])

    def test_nonfixed_commands_and_source_changes_never_spawn(self):
        with tempfile.TemporaryDirectory(prefix='hrns-fixed-exec-',dir='/tmp') as temporary:
            root=Path(temporary).resolve();workspace=root/'workspace';workspace.mkdir()
            (workspace/'Cargo.toml').write_bytes(b'known')
            fixture=HostCommandFixture(root/'exec.sock',workspace,root/'records',root,root,{'Cargo.toml':b'known'})
            request=dict(argv=['cargo','build','--offline'],timeout_secs=1,output_limit=1024)
            try:
                with patch('host_command_fixture.capture') as spawn:
                    with self.assertRaises(ValueError):fixture.execute(request|dict(argv=['/bin/sh','-c','touch unauthorized']),None)
                    (workspace/'Cargo.toml').write_bytes(b'changed')
                    with self.assertRaises(ValueError):fixture.execute(request,None)
                    (workspace/'Cargo.toml').write_bytes(b'known');(workspace/'build.rs').write_text('unregistered build hook')
                    with self.assertRaises(ValueError):fixture.execute(request,None)
                    spawn.assert_not_called()
                self.assertEqual(fixture.count,0)
                fixture.count=1  # Simulate an intent that never acquired a final receipt.
            finally:receipt=fixture.close()
            self.assertFalse(receipt['cleanup_confirmed'])
            self.assertFalse((workspace/'unauthorized').exists())

    def test_native_command_timeout_is_explicit_frozen_and_not_a_bool(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);workspace=root/'workspace';workspace.mkdir()
            for cap in [True,0,3601,'45']:
                with self.assertRaises(ValueError):Adapter('hrns','/unused',workspace,root/'bad','http://127.0.0.1:1/v1','fixture',command_timeout_secs=cap)
            Adapter('hrns','/unused',workspace,root/'client','http://127.0.0.1:1/v1','fixture',command_timeout_secs=45)
            config=root/'client/hrns.json';before=config.read_bytes();self.assertEqual(json.loads(before)['command_timeout_secs'],45)
            with self.assertRaisesRegex(ValueError,'changed'):Adapter('hrns','/unused',workspace,root/'client','http://127.0.0.1:1/v1','fixture',command_timeout_secs=30)
            self.assertEqual(config.read_bytes(),before)
