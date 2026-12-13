import argparse
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from vm_backend import execution_command, grade


class BackendTests(unittest.TestCase):
    def args(self):
        return argparse.Namespace(vm_bundle=Path('/bundle'), vm_zig=Path('/zig'), vm_node_runtime=Path('/node'))

    def test_execution_command_carries_no_auth_or_inference_endpoint(self):
        command = execution_command(self.args(), Path('/workspace'), Path('/private/exec.sock'))
        self.assertIn('/workspace', command)
        self.assertNotIn('--auth-dir', command)
        self.assertNotIn('--model', command)
        self.assertIn('vm_executor_server.py', command[1])

    def test_checkpoint_is_only_forwarded_when_explicitly_enabled(self):
        command = execution_command(self.args(), Path('/workspace'), Path('/private/exec.sock'))
        self.assertNotIn('--checkpoint-nonce', command)
        command = execution_command(self.args(), Path('/workspace'), Path('/private/exec.sock'), 'a' * 64)
        self.assertEqual(command[-2:], ['--checkpoint-nonce', 'a' * 64])

    def test_grading_sends_only_sources_and_fails_on_unconfirmed_cleanup(self):
        for clean in (True, False):
            with self.subTest(clean=clean), tempfile.TemporaryDirectory() as name:
                root = Path(name)
                (root / 'solution.cjs').write_text('module.exports = x => x;')
                task = {'id': 'fixture', 'cases': [(['SECRET_EXPECTED'], 'SECRET_EXPECTED')]}
                def fake_probe(argv, report_sink):
                    payload = json.loads(Path(argv[argv.index('--submission') + 1]).read_text())
                    self.assertEqual(set(payload), {'files'})
                    self.assertNotIn('SECRET_EXPECTED', json.dumps(payload))
                    report_sink({'report_phase': 'complete', 'capture_cleanup_confirmed': clean, 'qemu_exit_code': 0,
                                 'probe_passed': True, 'grading': {'measured': True, 'passed': True}}, Path('/private/grade'))
                with patch('vm_backend.probe', side_effect=fake_probe):
                    if clean:
                        result = grade(task, root, self.args())
                        self.assertTrue(result['passed'])
                        self.assertEqual(result['backend'], 'arm64-vm')
                    else:
                        with self.assertRaises(ValueError):
                            grade(task, root, self.args())


    def test_pending_runtime_housekeeping_report_cannot_be_used_for_grading(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            (root / 'solution.cjs').write_text('module.exports=x=>x;')
            def pending(argv, report_sink):
                report_sink({'capture_cleanup_confirmed': True, 'qemu_exit_code': 0, 'probe_passed': True,
                             'grading': {'measured': True, 'passed': True},
                             'report_phase': 'runtime_copy_cleanup_pending'}, Path('/private/pending'))
            with patch('vm_backend.probe', side_effect=pending), self.assertRaises(ValueError):
                grade({'id': 'fixture'}, root, self.args())


    def test_boolean_exit_codes_and_truthy_non_boolean_verdicts_are_inconclusive(self):
        invalid = [dict(qemu_exit_code=False), dict(grading={'measured': 'yes', 'passed': True}),
                   dict(grading={'measured': True, 'passed': 'yes'})]
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            (root / 'solution.cjs').write_text('module.exports=x=>x;')
            for fields in invalid:
                def malformed(argv, report_sink):
                    report_sink({'capture_cleanup_confirmed': True, 'qemu_exit_code': 0, 'probe_passed': True,
                                 'grading': {'measured': True, 'passed': True}, 'report_phase': 'complete',
                                 **fields}, Path('/private/malformed'))
                with self.subTest(fields=fields), patch('vm_backend.probe', side_effect=malformed), self.assertRaises(ValueError):
                    grade({'id': 'fixture'}, root, self.args())
