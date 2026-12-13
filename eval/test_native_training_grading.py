"""Independent negative controls for generated-candidate scoring, no inference."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from run_native_pipeline import grade_training


class NativeTrainingGradingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.run = self.root / 'training/main-1'
        self.plan = {'training': {'output_prefix': 'training', 'rounds': 2,
            'cases': [{'outputs': [{'path': 'out', 'expected': 'correct'}]}]}}
        self.report = {'status': 'finished', 'accepted': True, 'best': {'round': 1}, 'rounds': []}
        for n, text in enumerate(['correct', 'wrong'], 1):
            directory = self.run / f'round-{n}'
            (directory / 'case-1').mkdir(parents=True)
            (directory / 'case-1/output-1').write_text(text)
            (directory / 'candidate.lua').write_text('-- candidate ' + str(n))
            self.report['rounds'].append({'passed': int(n == 1), 'cases': [
                {'index': 1, 'child_status': 'completed', 'artifacts_complete': True}]})
        source = (self.run / 'round-1/candidate.lua').read_bytes()
        (self.run / 'best.lua').write_bytes(source)
        self.pipeline = {'steps': [{'id': 'extract', 'deployment': {'plugins': [
            {'sha256': hashlib.sha256(source).hexdigest()}]}}]}

    def check(self):
        (self.run / 'report.json').write_text(json.dumps(self.report))
        return grade_training(self.root, self.plan, self.pipeline)[0]

    def test_correct_candidate_and_deployment_pass(self):
        self.assertTrue(self.check())

    def test_browser_binary_digest_and_selected_stage_are_independently_checked(self):
        payload=b'%PDF-binary\x00\xff'
        self.plan['generated_step']='download'
        self.plan['training']['cases'][0]['outputs']=[{'path':'invoice.pdf',
            'expected_sha256':hashlib.sha256(payload).hexdigest()}]
        self.pipeline['steps'][0]['id']='download'
        path=self.run/'round-1/case-1/output-1';path.write_bytes(payload)
        self.assertTrue(self.check())
        path.write_bytes(payload+b'corruption')
        self.assertFalse(self.check())

    def test_report_cannot_claim_incorrect_training_artifact_passed(self):
        (self.run / 'round-1/case-1/output-1').write_text('forged')
        self.assertFalse(self.check())

    def test_report_cannot_select_later_worse_candidate(self):
        self.report['best']['round'] = 2
        self.assertFalse(self.check())

    def test_changed_export_or_deployment_cannot_pass(self):
        (self.run / 'best.lua').write_text('-- replaced')
        self.assertFalse(self.check())
        (self.run / 'best.lua').write_bytes((self.run / 'round-1/candidate.lua').read_bytes())
        self.pipeline['steps'][0]['deployment']['plugins'][0]['sha256'] = '0' * 64
        self.assertFalse(self.check())

    def test_declared_input_observation_is_verified_independently(self):
        sample = b'Invoice no. INV-1\nDate 2026-10-12\n'
        (self.root / 'sample.pdf').write_bytes(sample)
        self.plan['expected_observation'] = {'from': 'sample.pdf', 'to': 'pdfs/sample.pdf',
            'contains': ['Invoice no. INV-1', 'Date 2026-10-12']}
        self.plan['training']['input_observations'] = [{'from': 'sample.pdf', 'to': 'pdfs/sample.pdf'}]
        self.report['input_observations'] = [{'from': 'sample.pdf', 'to': 'pdfs/sample.pdf',
            'input_sha256': hashlib.sha256(sample).hexdigest(),
            'stdout': sample.decode(), 'stdout_sha256': hashlib.sha256(sample).hexdigest()}]
        self.assertTrue(self.check())
        self.report['input_observations'][0]['stdout'] = 'Date 2026-10-12\n'
        self.assertFalse(self.check())


if __name__ == '__main__':
    unittest.main()
