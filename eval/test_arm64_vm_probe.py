"""Guest telemetry integrity; no VM/toolchain needed."""
import unittest
from arm64_vm_probe import memory_measurements, native_test_measurements, grade_result, validate_node_argv, execution_result, task_limits, plan_finish_fixture, workspace_quota_measurements, density_measurements
import json
from pathlib import Path


class MemoryTelemetryTests(unittest.TestCase):
    def test_density_requires_unique_bounded_peak_and_eight_live_workers(self):
        good = ['HRNS_VM_DENSITY 8 4194304 8 true']
        self.assertEqual(density_measurements(good)['aggregate_peak_bytes'], 4194304)
        for lines in [[], good * 2, ['HRNS_VM_DENSITY skipped'],
                      ['HRNS_VM_DENSITY 8 0 8 true'], ['HRNS_VM_DENSITY 8 67108865 8 true'],
                      ['HRNS_VM_DENSITY 8 4194304 7 true'], ['HRNS_VM_DENSITY 8 4194304 8 false'],
                      ['HRNS_VM_DENSITY 8 '+'9'*10000+' 8 true']]:
            with self.subTest(lines=lines):
                self.assertFalse(density_measurements(lines)['measured'])
                self.assertIsNone(density_measurements(lines)['aggregate_peak_bytes'])

    def test_workspace_quota_receipts_require_unique_successes_for_both_limits(self):
        good = ['HRNS_VM_WORKSPACE_BYTES true', 'HRNS_VM_WORKSPACE_INODES true']
        self.assertTrue(workspace_quota_measurements(good)['measured'])
        for lines in [[], good[:1], good[1:], good + good[:1],
                      [good[0], 'HRNS_VM_WORKSPACE_INODES false'],
                      good + ['HRNS_VM_WORKSPACE_BYTES false'],
                      ['HRNS_VM_WORKSPACE_BYTES true extra', good[1]]]:
            with self.subTest(lines=lines):
                self.assertFalse(workspace_quota_measurements(lines)['measured'])

    def test_explicit_finish_fixture_preserves_actions_and_rejects_malformed_examples(self):
        original = json.loads((Path(__file__).resolve().parents[1] / 'examples/offline.json').read_text())
        updated = json.loads(plan_finish_fixture(json.dumps(original)))
        self.assertEqual(updated[:2], original[:2])
        function = updated[-1]['tool_calls'][0]['function']
        self.assertEqual(function['name'], 'plan')
        self.assertEqual(json.loads(function['arguments'])['finish'], original[-1]['content'])
        contextual = json.loads(plan_finish_fixture(json.dumps(original), context=True))
        self.assertEqual(contextual[1:3], original[:2])
        self.assertEqual(contextual[0]['tool_calls'][0]['function']['name'], 'plan')
        self.assertEqual(len(contextual), 4)
        for invalid in [[], [{}, {}, {}], [dict(original[0], tool_calls=None), *original[1:]],
                        [dict(original[0], tool_calls=[None]), *original[1:]]]:
            with self.assertRaises(ValueError):
                plan_finish_fixture(json.dumps(invalid))

    def test_task_limit_requires_unique_successful_pressure_receipt(self):
        self.assertEqual(task_limits(['HRNS_VM_PIDS true'])['task_limit'], 64)
        for lines in [[], ['HRNS_VM_PIDS false'], ['HRNS_VM_PIDS true'] * 2,
                      ['HRNS_VM_PIDS true', 'HRNS_VM_PIDS false'], ['HRNS_VM_PIDS 64']]:
            self.assertFalse(task_limits(lines)['pids_limit_enforced'])
            self.assertIsNone(task_limits(lines)['task_limit'])

    def test_node_execution_preserves_arguments_and_rejects_other_commands(self):
        argv = ["node", "-e", "process.stdout.write(process.argv[1])", '日本語 " $()\n', ""]
        self.assertEqual(validate_node_argv(argv), argv)
        for invalid in [[], "node", ["sh", "-c", "node"], ["node", "a\0b"],
                        ["node", 1], ["node"] * 129, ["node", "あ" * 11000]]:
            with self.subTest(argv=invalid), self.assertRaises(ValueError):
                validate_node_argv(invalid)

    def test_execution_requires_both_unique_output_channels_and_complete_status(self):
        lines = ["HRNS_VM_GRADE_EXIT 7 0 0 1", "HRNS_VM_GRADE_STDOUT " + b"plain output".hex(),
                 "HRNS_VM_GRADE_STDERR " + b"failure".hex()]
        result = execution_result(lines, True)
        self.assertTrue(result["measured"])
        self.assertTrue(result["complete_output"])
        self.assertEqual(result["exit_code"], 7)
        self.assertEqual(result["stderr"], "failure")
        for invalid in [lines[:-1], lines + [lines[-1]], lines + [lines[0]],
                        [lines[0], lines[1], "HRNS_VM_GRADE_STDERR abc"]]:
            self.assertFalse(execution_result(invalid, True)["measured"])
        self.assertFalse(execution_result(lines, False)["measured"])
        for status in ["0 0 0 0", "-1 0 1 1", "0 1 0 1"]:
            self.assertFalse(execution_result(["HRNS_VM_GRADE_EXIT " + status] + lines[1:], True)["complete_output"])

    def test_command_success_is_separate_from_measured_execution(self):
        channels = ['HRNS_VM_GRADE_STDOUT ', 'HRNS_VM_GRADE_STDERR ']
        for status, expected in [('0 0 0 1', True), ('7 0 0 1', False),
                                 ('0 1 0 1', False), ('-1 0 1 1', False),
                                 ('0 0 0 0', False)]:
            with self.subTest(status=status):
                result = execution_result(['HRNS_VM_GRADE_EXIT '+status] + channels, True)
                self.assertTrue(result['measured'])
                self.assertIs(result['command_succeeded'], expected)
        for lines, probe in [([], True), (['HRNS_VM_GRADE_EXIT 0 0 0 1']+channels, False),
                             (['HRNS_VM_GRADE_EXIT 0 0 0 1']+channels+channels, True)]:
            result = execution_result(lines, probe)
            self.assertFalse(result['measured'])
            self.assertIsNone(result['command_succeeded'])

    def test_grading_uses_external_expected_values_and_rejects_incomplete_or_ambiguous_protocol(self):
        def wire(data, status="0 0 0 1"):
            return ["HRNS_VM_GRADE_EXIT "+status,"HRNS_VM_GRADE_STDOUT "+data.hex()]
        good=wire(b'[1,{"ok":true}]')
        self.assertTrue(grade_result(good,[1,{"ok":True}],True)["passed"])
        self.assertFalse(grade_result(good,[2,{"ok":True}],True)["passed"])
        for data in [b'NaN',b'[{"x":1,"x":2}]',b'[1] trailing']:
            self.assertFalse(grade_result(wire(data),[1],True)["passed"])
        for status in ["1 0 0 1","0 1 0 1","0 0 1 1","0 0 0 0"]:
            self.assertFalse(grade_result(wire(b'[1]',status),[1],True)["passed"])
        for lines in [[],good+good,good+["HRNS_VM_GRADE_EXIT 0 0 0 1"],
                      [good[0],"HRNS_VM_GRADE_STDOUT not-hex"],
                      [good[0],"HRNS_VM_GRADE_STDOUT abc"],
                      ["HRNS_VM_GRADE_EXIT 999 0 0 1",good[1]]]:
            result=grade_result(lines,[1],True)
            self.assertFalse(result["measured"])
            self.assertIsNone(result["passed"])
        self.assertIsNone(grade_result(good,[1],False)["passed"])

    def test_native_tests_require_nonempty_complete_suite_and_bounded_unique_telemetry(self):
        summary=b"test result: ok. 27 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.5s\r\n"
        lines=["HRNS_VM_NATIVE_TEST_MEMORY 4231168","HRNS_VM_NATIVE_TESTS true"]
        self.assertEqual(native_test_measurements(lines,summary),{"passed":True,"test_count":27,"cgroup_peak_bytes":4231168})
        for output in [b"",summary.replace(b"27 passed",b"0 passed"),summary.replace(b"0 failed",b"1 failed"),
                       summary.replace(b"0 ignored",b"1 ignored"),summary+summary]:
            self.assertFalse(native_test_measurements(lines,output)["passed"])
        for invalid in [lines[:-1],lines+["HRNS_VM_NATIVE_TESTS false"],lines+lines,
                        ["HRNS_VM_NATIVE_TEST_MEMORY "+"9"*5000,lines[1]],
                        ["HRNS_VM_NATIVE_TEST_MEMORY 67108865",lines[1]]]:
            self.assertFalse(native_test_measurements(invalid,summary)["passed"])

    def test_complete_records_keep_scope_and_pressure_enforcement_separate(self):
        lines = ["HRNS_VM_MEMORY worker 1556480", "HRNS_VM_MEMORY controller 872448", "HRNS_VM_LIMIT true"]
        result = memory_measurements(lines)
        self.assertTrue(result["measured"])
        self.assertTrue(result["pressure_limit_enforced"])
        self.assertEqual(result["peaks"], {"worker": 1556480, "controller": 872448})
        self.assertEqual(result["component_limit_bytes"], 67108864)
        self.assertFalse(memory_measurements(lines[:-1])["pressure_limit_enforced"])
        self.assertFalse(memory_measurements(lines + ["HRNS_VM_LIMIT false"])["pressure_limit_enforced"])

    def test_missing_duplicate_malformed_and_out_of_limit_values_are_not_measurements(self):
        controller = "HRNS_VM_MEMORY controller 872448"
        for lines in [[], [controller], [controller, controller],
                      [controller, "HRNS_VM_MEMORY worker 0"],
                      [controller, "HRNS_VM_MEMORY worker -1"],
                      [controller, "HRNS_VM_MEMORY worker nan"],
                      [controller, "HRNS_VM_MEMORY worker 67108865"],
                      [controller, "HRNS_VM_MEMORY worker 12 extra"],
                      [controller, "HRNS_VM_MEMORY worker １２"],
                      [controller, "HRNS_VM_MEMORY worker " + "9" * 5000],
                      [controller, "HRNS_VM_MEMORY worker 1556480", "HRNS_VM_MEMORY_FAILED worker"],
                      [controller, "HRNS_VM_MEMORY another 12"]]:
            with self.subTest(lines=lines):
                self.assertFalse(memory_measurements(lines)["measured"])


if __name__ == "__main__":
    unittest.main()
