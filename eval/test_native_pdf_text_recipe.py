"""Opt-in native image and Lua PDF recipe integration; no provider inference."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from test_native_web import call, finish

ROOT = Path(__file__).resolve().parents[1]
IMAGE = os.environ.get('HRNS_NATIVE_TOOLS_IMAGE')
BIN = Path(os.environ.get('HRNS_NATIVE_TOOLS_BIN', ROOT / 'target/release/hrns'))


@unittest.skipUnless(IMAGE, 'set HRNS_NATIVE_TOOLS_IMAGE to the installed immutable image ID')
class NativePdfTextRecipeTests(unittest.TestCase):
    def test_full_parent_runs_python_free_invoice_extraction_with_exact_json(self):
        with tempfile.TemporaryDirectory(prefix='hrns-native-invoices-', dir='/tmp') as temp:
            base=Path(temp);root=base/'workspace';root.mkdir()
            names=['INV-20260001','INV-20260002']
            for name in names:
                source=ROOT/'eval/mockworld/pdfs'/f'{name}.pdf'
                shutil.copyfile(source,root/f'{name}.pdf')
            shutil.copyfile(ROOT/'recipes/invoice_extract.lua',root/'extract.lua')
            config=base/'config.json'
            config.write_text(json.dumps({'docker':{'program':'/usr/local/bin/docker','images':[IMAGE]}}))
            spec={'id':'invoice-native','output_prefix':'runs','steps':[{
                'id':'extract','objective':'Extract two declared invoice PDFs',
                'preset':'minimum','image':IMAGE,'plugins':['extract.lua'],
                'inputs':[{'from':f'{name}.pdf','to':f'pdfs/{name}.pdf'} for name in names],
                'outputs':[f'json/{name}.json' for name in names]}]}
            (root/'pipeline.json').write_text(json.dumps(spec))
            fixture=base/'fixture.json'
            fixture.write_text(json.dumps([
                call('run_pipeline',{'specification':'pipeline.json'}),
                call('extract_invoices',{'pdfs':[f'pdfs/{name}.pdf' for name in names]}),
                finish(),{'role':'assistant','content':'Extraction complete.'}]))
            result=subprocess.run([str(BIN),'--root',str(root),'--config',str(config),
                '--fixture',str(fixture),'--preset','full','-p','Extract invoices','--json'],
                capture_output=True,timeout=90,
                env={'HOME':str(base),'PATH':'/usr/local/bin:/usr/bin:/bin'})
            self.assertEqual(result.returncode,0,result.stderr[-1000:])
            reports=list((root/'runs').glob('*/report.json'))
            self.assertEqual(len(reports),1)
            report=json.loads(reports[0].read_text())
            self.assertEqual(report['status'],'completed',report)
            actual=[]
            for name in names:
                receipt=report['steps'][0]['manifest'][f'json/{name}.json']
                content=(root/receipt['path']).read_bytes()
                self.assertEqual(hashlib.sha256(content).hexdigest(),receipt['sha256'])
                actual.append(json.loads(content))
            expected=json.loads((ROOT/'eval/mockworld/invoices.json').read_text())
            fields=('number','date','customer','net','tax','total')
            self.assertEqual(actual,[{field:row[field] for field in fields} for row in expected[:2]])
            self.assertNotIn('python', (ROOT/'recipes/invoice_extract.lua').read_text().lower())

    def test_full_parent_publishes_child_pdf_text_without_python(self):
        with tempfile.TemporaryDirectory(prefix='hrns-native-pdf-', dir='/tmp') as temp:
            base = Path(temp)
            root = base / 'workspace'
            root.mkdir()
            shutil.copyfile(ROOT / 'eval/mockworld/pdfs/INV-20260001.pdf', root / 'invoice.pdf')
            shutil.copyfile(ROOT / 'recipes/pdf_text.lua', root / 'pdf.lua')
            config = base / 'config.json'
            config.write_text(json.dumps({'docker': {'program': '/usr/local/bin/docker',
                                                       'images': [IMAGE]}}))
            spec = {'id': 'pdf-native', 'output_prefix': 'runs', 'steps': [{
                'id': 'extract', 'objective': 'Extract PDF text using pdf_text',
                'preset': 'minimum', 'image': IMAGE, 'plugins': ['pdf.lua'],
                'inputs': [{'from': 'invoice.pdf', 'to': 'invoice.pdf'}],
                'outputs': ['invoice.txt']}]}
            (root / 'pipeline.json').write_text(json.dumps(spec))
            fixture = base / 'fixture.json'
            fixture.write_text(json.dumps([
                call('run_pipeline', {'specification': 'pipeline.json'}),
                call('pdf_text', {'input': 'invoice.pdf', 'output': 'invoice.txt'}),
                finish(), {'role': 'assistant', 'content': 'Pipeline complete.'}]))
            result = subprocess.run([str(BIN), '--root', str(root), '--config', str(config),
                '--fixture', str(fixture), '--preset', 'full', '-p', 'Run the saved pipeline', '--json'],
                capture_output=True, timeout=90,
                env={'HOME': str(base), 'PATH': '/usr/local/bin:/usr/bin:/bin'})
            self.assertEqual(result.returncode, 0, result.stderr[-1000:])
            reports = list((root / 'runs').glob('*/report.json'))
            self.assertEqual(len(reports), 1)
            report = json.loads(reports[0].read_text())
            self.assertEqual(report['status'], 'completed')
            step = report['steps'][0]
            self.assertEqual(step['status'], 'completed')
            receipt = step['manifest']['invoice.txt']
            output = (root / receipt['path']).read_bytes()
            self.assertEqual(hashlib.sha256(output).hexdigest(), receipt['sha256'])
            self.assertIn(b'Invoice no. INV-20260001', output)
            self.assertIn(b'Bill to Birch Logistics', output)
            self.assertNotIn('python', json.dumps(spec).lower())


if __name__ == '__main__':
    unittest.main()
