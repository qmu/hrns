"""Register a distinct observed-input condition after the native builder change.

Evaluation/build helper only. The prior failed plan and result remain immutable.
"""
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
OLD = ROOT / 'eval/evidence/native-poppler-generated-plan-1.json'
NEW = ROOT / 'eval/evidence/native-poppler-observed-plan-1.json'


def main():
    plan = json.loads(OLD.read_text())
    plan.update(
        kind='native_poppler_observed_generated_extractor_live_plan_v1',
        product_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        evidence='eval/evidence/native-poppler-observed-development-1.json',
        previous_condition='eval/evidence/native-poppler-generated-interpretation-1.json',
        changes_from_previous=[
            'The native builder observes one declared training PDF with Poppler before candidate generation, retains the bounded text/digests and supplies the text to each fixed generation round.',
            'The generation guide states the actual host.files listing schema and workspace-relative path behavior.'
        ],
        expected_observation={
            'from': 'training-pdfs/INV-20260006.pdf',
            'to': 'pdfs/INV-20260006.pdf',
            'contains': ['Invoice no. INV-20260006', 'Date 2026-10-12', 'Bill to Dune Studio']
        }
    )
    plan['training']['input_observations'] = [{
        'from': 'training-pdfs/INV-20260006.pdf',
        'to': 'pdfs/INV-20260006.pdf',
        'argv': ['pdftotext', '-layout', 'pdfs/INV-20260006.pdf', '-'],
        'seconds': 20
    }]
    plan['acceptance'].append('The retained builder report records the exact declared PDF input digest and bounded Poppler observation before generation.')
    plan['limitations'].append('Only one training PDF text is exposed as observed data; this is not a general PDF understanding or robustness claim.')
    plan['source_sha256'].update({
        'eval/make_native_poppler_observed_plan.py': '',
        'eval/test_native_builder_input_observation.py': '',
    })
    plan['source_sha256'] = {
        name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
        for name in plan['source_sha256']
    }
    plan['binary_sha256'] = hashlib.sha256(Path(plan['binary']).read_bytes()).hexdigest()
    NEW.write_text(json.dumps(plan, indent=2) + '\n')


if __name__ == '__main__':
    main()
