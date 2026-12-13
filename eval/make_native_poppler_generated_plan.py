"""Prepare a distinct registered generated-extractor condition using native Poppler.

This is evaluation/build tooling. It never performs model inference.
"""
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
OLD = ROOT / 'eval/evidence/native-generated-pipeline-plan-1.json'
NEW = ROOT / 'eval/evidence/native-poppler-generated-plan-1.json'
FIXTURE = ROOT / 'eval/fixtures/native_poppler_generated.json'
NATIVE_IMAGE = 'sha256:a73ed4267b5aef46c40ec69894fad5dbef181937f325ffd330b3c2dc1ef885bd'


def main():
    fixed_source = (ROOT / 'eval/fixtures/native_invoice_extract.lua').read_text()
    fixed_source = fixed_source.replace(
        "  parameters = hrns.object({pdfs = {type = 'array', items = {type = 'string'}}}, {'pdfs'}),\n  run = function(args)\n    local saved = {}\n    for _, path in ipairs(args.pdfs) do",
        "  parameters = hrns.object({}, {}),\n  run = function()\n    local listing = host.files('pdfs')\n    assert(not listing.truncated, 'PDF listing truncated')\n    local saved = {}\n    for _, path in ipairs(listing.paths) do"
    )
    assert "ipairs(listing.paths)" in fixed_source and "ipairs(args.pdfs)" not in fixed_source
    fixed_source = fixed_source.replace(
        '-- Fixed-response evaluation source, not a generated candidate.',
        '-- Scripted offline preflight candidate; live evaluation has no candidate fixture.'
    )
    fixture = json.loads((ROOT / 'eval/fixtures/native_generated_pipeline.json').read_text())
    for index in (1, 6):
        fixture[index]['content'] = '```lua\n' + fixed_source + '\n```'
    FIXTURE.write_text(json.dumps(fixture, indent=2) + '\n')
    plan = json.loads(OLD.read_text())
    plan.update(
        kind='native_poppler_generated_extractor_live_plan_v1',
        product_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        binary=str(ROOT / 'target/release/hrns'),
        generated_image=NATIVE_IMAGE,
        additional_images=[NATIVE_IMAGE],
        native_generated_no_python=True,
        evidence='eval/evidence/native-poppler-generated-development-1.json',
    )
    plan['training']['image'] = NATIVE_IMAGE
    plan['training']['objective'] = (
        'Generate a reusable hrns Lua plugin registering extract_invoices with no arguments. '
        'Use host.files("pdfs") to discover every supplied PDF and host.exec with pdftotext '
        '-layout to read each PDF in the configured Python-free task image. Check exit_code, '
        'timed_out, truncated and cleanup_confirmed. From each PDF parse Invoice no., Date, '
        'Bill to, Subtotal, Tax (10%), Total. Write exactly number, date, customer, net, tax, '
        'total to json/<invoice number>.json, with integer money values. Use hrns.encode for '
        'compact canonical JSON with alphabetically sorted keys and no newline. Verify the '
        'invoice number matches the input filename and net + tax = total. Do not hardcode '
        'invoice values, filenames or customers. No Python, pip, Playwright, load-time effects, '
        'direct HTTP or credentials. Report errors honestly. The source must work unchanged '
        'on the held-out September PDFs. Return a bounded saved-file summary.'
    )
    plan['specification']['steps'][1]['image'] = NATIVE_IMAGE
    plan['acceptance'] += [
        'The generated extract source runs in the hash-pinned Python-free native tool image.',
        'Its retained source has no Python reference and exact held-out six-field JSON passes independently.'
    ]
    plan['limitations'] = [
        'Only extraction is generated in a Python-free image; the other five pipeline stages still use the legacy optional task image.',
        'One synthetic invoice template and fixed training cases do not prove general extraction reliability.',
        'This is a one-shot parent run, not always-on owner recovery or distributed coordination.',
        'S3 and Drive are local protocol mocks; whole-product cost and memory advantages are unmeasured.'
    ]
    plan['source_sha256'].pop('fleet/images/pipeline/Dockerfile', None)
    plan['source_sha256'].update({
        'eval/legacy_pipeline_image/Dockerfile': '',
        'eval/make_native_poppler_generated_plan.py': '',
        'eval/fixtures/native_invoice_extract.lua': '',
        'eval/fixtures/native_poppler_generated.json': '',
        'fleet/images/native-tools/Dockerfile': '',
    })
    plan['source_sha256'] = {
        name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
        for name in plan['source_sha256']
    }
    plan['binary_sha256'] = hashlib.sha256(Path(plan['binary']).read_bytes()).hexdigest()
    NEW.write_text(json.dumps(plan, indent=2) + '\n')


if __name__ == '__main__':
    main()
