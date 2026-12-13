"""Negative controls for the fixed native pipeline grader, no inference."""
import csv
import hashlib
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from run_native_pipeline import ROOT, FIELDS, grade


class NativePipelineGradingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.root = self.base / 'workspace'
        self.root.mkdir()
        self.expected = [{f: r[f] for f in FIELDS} for r in json.loads((ROOT / 'eval/mockworld/invoices.json').read_text()) if r['date'].startswith('2026-09')]
        self.names = [r['number'] for r in self.expected]
        files = {'download': {f'pdfs/{n}.pdf': (ROOT / f'eval/mockworld/pdfs/{n}.pdf').read_bytes() for n in self.names},
                 'extract': {f"json/{r['number']}.json": json.dumps(r).encode() for r in self.expected},
                 'csv': {}, 'database': {'invoices.duckdb': b'synthetic database fixture'}, 's3': {}, 'drive': {}}
        text = io.StringIO()
        writer = csv.DictWriter(text, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(self.expected)
        files['csv']['invoices.csv'] = text.getvalue().encode()
        self.plan = {'period': '2026-09', 'docker': 'unused', 'image': 'unused', 'specification': {'steps': []}}
        self.report = {'status': 'completed', 'steps': []}
        for step, outputs in files.items():
            self.plan['specification']['steps'].append({'id': step, 'outputs': list(outputs)})
            manifest = {}
            for n, (name, data) in enumerate(outputs.items(), 1):
                path = f'runs/invoices-main-1/{step}/output-{n}'
                (self.root / path).parent.mkdir(parents=True, exist_ok=True)
                (self.root / path).write_bytes(data)
                manifest[name] = {'path': path, 'sha256': hashlib.sha256(data).hexdigest()}
            self.report['steps'].append({'id': step, 'status': 'completed', 'manifest': manifest})
        self.save()
        self.site = SimpleNamespace(audit=[['POST', '/login'], ['GET', '/reports'], ['POST', '/reports']])
        self.store = SimpleNamespace(state={'s3': {'reports/2026-09.duckdb': files['database']['invoices.duckdb']},
            'drive': {'invoices': {n + '.pdf': files['download'][f'pdfs/{n}.pdf'] for n in self.names}}})

    def save(self):
        (self.root / 'runs/invoices-main-1/report.json').write_text(json.dumps(self.report))

    def checks(self, remote_rows=None):
        rows = remote_rows if remote_rows is not None else [[r[f] for f in FIELDS] for r in self.expected]
        with patch('run_native_pipeline.subprocess.run', return_value=SimpleNamespace(returncode=0, stdout=json.dumps(rows).encode())):
            return grade(self.root, self.base, self.plan, self.site, self.store)[0]

    def test_correct_fixture_passes_and_wrong_remote_rows_do_not(self):
        self.assertTrue(all(self.checks().values()))
        self.assertFalse(self.checks(remote_rows=[])['remote_database_exact_rows'])

    def test_matching_numeric_float_is_not_an_integer_schema(self):
        row = {**self.expected[0], 'total': float(self.expected[0]['total'])}
        receipt = self.report['steps'][1]['manifest'][f'json/{self.names[0]}.json']
        data = json.dumps(row).encode()
        (self.root / receipt['path']).write_bytes(data)
        receipt['sha256'] = hashlib.sha256(data).hexdigest()
        self.save()
        self.assertFalse(self.checks()['json_exact_schema_and_values'])

    def test_names_alone_cannot_certify_pdf_upload(self):
        self.store.state['drive']['invoices'][self.names[0] + '.pdf'] = b'wrong bytes'
        self.assertFalse(self.checks()['all_remote_pdfs_exact_bytes'])

    def test_receipt_cannot_redirect_grader_to_another_file(self):
        self.report['steps'][1]['manifest'][f'json/{self.names[0]}.json']['path'] = '../outside.json'
        self.save()
        self.assertFalse(self.checks()['json_exact_schema_and_values'])

    def test_native_remote_database_query_uses_duckdb_cli_and_exact_rows(self):
        self.plan['native_database_verifier'] = True
        text = io.StringIO()
        csv.writer(text).writerows([[row[field] for field in FIELDS] for row in self.expected])
        with patch('run_native_pipeline.subprocess.run', return_value=SimpleNamespace(
            returncode=0, stdout=text.getvalue().encode())) as run:
            checks = grade(self.root, self.base, self.plan, self.site, self.store)[0]
        self.assertTrue(all(checks.values()))
        argv = run.call_args.args[0]
        self.assertIn('duckdb', argv)
        self.assertNotIn('python', argv)
        with patch('run_native_pipeline.subprocess.run', return_value=SimpleNamespace(
            returncode=0, stdout=b'')):
            self.assertFalse(grade(self.root, self.base, self.plan, self.site, self.store)[0]['remote_database_exact_rows'])


if __name__ == '__main__':
    unittest.main()
