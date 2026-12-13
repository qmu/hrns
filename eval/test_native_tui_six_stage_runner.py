"""Pure grader regression controls; never regrade a frozen live attempt."""
import unittest

from run_native_tui_six_stage_live import expected_model_routes


class ModelRoutesTests(unittest.TestCase):
    def test_expands_declared_models_using_measured_step_request_counts(self):
        specification = {'steps': [
            {'id': 'download', 'model': 'gpt-6-luna'},
            {'id': 'extract', 'model': 'gpt-6.1-sol'},
        ]}
        report = {'steps': [
            {'id': 'download', 'model_receipt': {'requests': 3}},
            {'id': 'extract', 'model_receipt': {'requests': 2}},
        ]}
        self.assertEqual(expected_model_routes(specification, report),
                         ['gpt-6-luna'] * 3 + ['gpt-6.1-sol'] * 2)
        report['steps'][1]['id'] = 'different'
        with self.assertRaisesRegex(ValueError, 'step order'):
            expected_model_routes(specification, report)


if __name__ == '__main__':
    unittest.main()
