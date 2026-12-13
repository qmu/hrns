import copy
import unittest
from vm_executor_protocol import response, validate_request


class ProtocolTests(unittest.TestCase):
    def report(self):
        return {'report_phase': 'complete', 'probe_passed': True, 'qemu_exit_code': 0,
                'capture_cleanup_confirmed': True, 'error_kind': None,
                'execution': {'measured': True, 'truncated': False, 'timed_out': False,
                              'pipes_eof': True, 'complete_output': True,
                              'stdout': 'ok', 'stderr': '', 'exit_code': 0}}

    def test_policy_does_not_silently_relax_requested_limits(self):
        valid = {'argv': ['node', '-e', ''], 'timeout_secs': 10, 'output_limit': 65536}
        validate_request(valid)
        for key, value in [('argv', ['sh']), ('timeout_secs', 1), ('timeout_secs', True),
                           ('output_limit', 65537), ('extra', True)]:
            invalid = dict(valid, **{key: value})
            with self.assertRaises(ValueError):
                validate_request(invalid)

    def test_normal_nonzero_timeout_and_truncation_results(self):
        report = self.report()
        self.assertTrue(response(report)['cleanup_confirmed'])
        report['execution']['exit_code'] = 7
        self.assertEqual(response(report)['exit_code'], 7)
        report['execution'].update(exit_code=-1, timed_out=True, complete_output=False)
        self.assertIsNone(response(report)['exit_code'])
        report['execution'].update(exit_code=0, timed_out=False, truncated=True)
        self.assertTrue(response(report)['truncated'])
        report = self.report()
        report['execution']['stdout'] = 'あいう'
        clipped = response(report, 4)
        self.assertEqual(clipped['stdout'], 'あ')
        self.assertTrue(clipped['truncated'])

    def test_missing_cleanup_incomplete_pipes_and_bad_types_fail_closed(self):
        for key, value in [('probe_passed', False), ('qemu_exit_code', 1), ('qemu_exit_code', False),
                           ('capture_cleanup_confirmed', False), ('error_kind', 'TimeoutExpired'),
                           ('report_phase', 'runtime_copy_cleanup_pending'), ('report_phase', None)]:
            report = self.report()
            report[key] = value
            with self.assertRaises(ValueError):
                response(report)
        missing_phase = self.report()
        del missing_phase['report_phase']
        with self.assertRaises(ValueError):
            response(missing_phase)
        for patch in [{'measured': False}, {'exit_code': True}, {'exit_code': -1},
                      {'pipes_eof': False, 'complete_output': False}, {'stdout': None},
                      {'stdout': 'x' * 196609}, {'complete_output': False}, {'timed_out': 1}]:
            report = copy.deepcopy(self.report())
            report['execution'].update(patch)
            with self.subTest(patch=list(patch)), self.assertRaises(ValueError):
                response(report)
