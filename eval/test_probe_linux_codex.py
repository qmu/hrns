import json
import unittest
import tempfile
from pathlib import Path
from probe_linux_codex import ToolFixture, verify_artifact


class NativeReceiptContract(unittest.TestCase):
    def body(self):
        return dict(model='fixture', stream=True, tools=[dict(type='function', name='exec_command')])

    def test_two_receipts_required_and_exact_call_identity(self):
        with ToolFixture('fixture', 'PUBLIC_RANDOM') as fixture:
            self.assertEqual(fixture.reply('/v1/responses', self.body())[0], 200)
            for number in (1, 2):
                body = self.body()
                body['input'] = [dict(type='function_call_output', call_id=f'fixture_exec_{number}',
                                      output='Process exited with code 0\nPUBLIC_RANDOM')]
                status, stream = fixture.reply('/v1/responses', body)
                self.assertEqual(status, 200)
            self.assertEqual(fixture.verified_receipts, 2)
            self.assertIn(b'SYNTHETIC_TRANSPORT_OK', stream)
            self.assertEqual(fixture.reply('/v1/responses', self.body())[0], 400)

    def test_failed_missing_wrong_and_duplicate_receipts_refused(self):
        for output, call_id, count in [('PUBLIC_RANDOM', 'fixture_exec_1', 1),
                ('Process exited with code 0', 'fixture_exec_1', 1),
                ('Process exited with code 0 PUBLIC_RANDOM', 'wrong', 1),
                ('Process exited with code 0 PUBLIC_RANDOM', 'fixture_exec_1', 2),
                ('Process exited with code 0 PUBLIC_RANDOM', 'fixture_exec_1', 0)]:
            with self.subTest(output=output, call_id=call_id, count=count), ToolFixture('fixture', 'PUBLIC_RANDOM') as fixture:
                self.assertEqual(fixture.reply('/v1/responses', self.body())[0], 200)
                body = self.body()
                body['input'] = [dict(type='function_call_output', call_id=call_id, output=output)] * count
                self.assertEqual(fixture.reply('/v1/responses', body)[0], 400)
                self.assertEqual(fixture.verified_receipts, 0)


class ArtifactContract(unittest.TestCase):
    def test_fresh_export_required_and_both_files_checked(self):
        class Workspace:
            copied = b'PUBLIC\n'
            def export(self, destination):
                destination.mkdir()
                (destination/'source.txt').write_bytes(b'PUBLIC\n')
                (destination/'copied.txt').write_bytes(self.copied)
        for copied, accepted in [(b'PUBLIC\n', True), (b'wrong\n', False)]:
            with tempfile.TemporaryDirectory() as directory:
                workspace = Workspace(); workspace.copied = copied
                root = Path(directory)
                self.assertEqual(verify_artifact(workspace, root, 'PUBLIC'), accepted)
                with self.assertRaises(FileExistsError):
                    verify_artifact(workspace, root, 'PUBLIC')
