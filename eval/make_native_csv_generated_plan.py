"""Prepare one preregistered Python-free generated CSV stage and six-step trial.

Evaluation/build helper only; it does not call a model or mutate old plans.
"""
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
OLD = ROOT / 'eval/evidence/native-poppler-observed-plan-1.json'
CLOUD = ROOT / 'eval/evidence/native-cloud-generated-plan-1.json'
NEW = ROOT / 'eval/evidence/native-csv-generated-plan-1.json'
FIXTURE = ROOT / 'eval/fixtures/native_csv_generated.json'
IMAGE = 'sha256:a73ed4267b5aef46c40ec69894fad5dbef181937f325ffd330b3c2dc1ef885bd'


def set_tool(messages, index, name, args):
    call = messages[index]['choices'][0]['message']['tool_calls'][0]
    call['id'] = name
    call['function'] = {'name': name, 'arguments': json.dumps(args)}


def main():
    plan = json.loads(OLD.read_text())
    cloud = json.loads(CLOUD.read_text())
    candidate = (ROOT / 'eval/fixtures/native_csv_generated.lua').read_text()
    fixture = json.loads((ROOT / 'eval/fixtures/native_poppler_generated.json').read_text())
    # This CSV training has one case per round; the extraction fixture had two.
    fixture = [message for index, message in enumerate(fixture) if index not in (4, 5, 9, 10)]
    for index in (1, 4):
        fixture[index]['content'] = '```lua\n' + candidate + '\n```'
    for index in (2, 5, 23):
        set_tool(fixture, index, 'bundle_csv', {})
    set_tool(fixture, 25, 'csv_to_duckdb',
             {'input': 'invoices.csv', 'output': 'invoices.duckdb', 'table': 'invoices'})
    FIXTURE.write_text(json.dumps(fixture, indent=2) + '\n')

    plan.update(
        kind='native_csv_generated_six_stage_live_plan_v1',
        product_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        evidence='eval/evidence/native-csv-generated-development-1.json',
        image=IMAGE, generated_image=IMAGE, additional_images=[],
        generated_step='csv', native_generated_no_python=True,
        native_database_verifier=True,
        previous_condition='eval/evidence/native-poppler-observed-interpretation-1.json',
        comparison='New generated CSV condition, not a controlled cost comparison: two rounds on three October JSON training invoices, with the accepted Poppler extractor retained for five September PDFs.',
        changes_from_previous=[
            'Generate and score CSV Lua instead of extraction Lua; retain the earlier accepted Poppler extractor unchanged.',
            'Run all six stages in the native Python-free image and independently query remote DuckDB with its CLI.',
            'Observe one declared October JSON input before generation; replay the selected CSV source on separate September JSON inputs.'
        ],
    )
    plan.pop('expected_observation', None)
    training = cloud['trainings'][2]['specification']
    training['image'] = IMAGE
    training['objective'] = (
        'Generate one reusable hrns Lua tool bundle_csv with no arguments. '
        'Use host.files("json") and its paths array (workspace-relative names; reject truncated listings) '
        'to read all supplied json/INV-<digits>.json invoices. Validate exactly the six fields '
        'number,date,customer,net,tax,total, integer amounts and net+tax=total. '
        'Sort rows by number and write invoices.csv with that exact header and LF line endings. '
        'Quote CSV fields when needed; values come from input JSON, never hardcoded. '
        'Use Lua host.read/host.write only, no Python, shell, external interpreter, load-time work, '
        'credentials or network. Check filename/record identity and fail honestly on bad input. '
        'The plugin must work unchanged for other invoice files.'
    )
    training['cases'][0]['outputs'][0]['expected'] = training['cases'][0]['outputs'][0]['expected'].replace('\r\n', '\n')
    training['input_observations'] = [{
        'from': 'training/json/INV-20260006.json', 'to': 'json/INV-20260006.json',
        'argv': ['busybox', 'cat', 'json/INV-20260006.json'], 'seconds': 10
    }]
    plan['training'] = training
    plan['expected_observation'] = {'from': 'training/json/INV-20260006.json',
        'to': 'json/INV-20260006.json', 'contains': ['INV-20260006', '2026-10-12']}
    plan['text_inputs'] = {
        'retained/extract.lua': (ROOT / 'eval/evidence/native-poppler-observed-development-1-sources/round-1.lua').read_text(),
        'database.lua': (ROOT / 'recipes/csv_duckdb.lua').read_text(),
        **{key: value for key, value in cloud['text_inputs'].items() if key.startswith('training/json/')}
    }
    for step in plan['specification']['steps']:
        step['image'] = IMAGE
        step['memory'] = [
            'Commands run in an isolated native task image with Chromium, Poppler, DuckDB CLI and BusyBox. '
            'It has no network or Python. Use the declared Lua tools and broker_http for HTTPS; '
            'never request secret values. Publish declared outputs and report actual status.'
        ]
        if step['id'] == 'extract':
            step['plugins'] = ['retained/extract.lua']
            step['objective'] = 'Call the retained extract_invoices tool once, inspect its result and finish.'
        elif step['id'] == 'csv':
            step['plugins'] = ['csv-training/main-1/best.lua']
            step['objective'] = 'Call generated bundle_csv once, inspect its result and finish.'
        elif step['id'] == 'database':
            step['plugins'] = ['database.lua']
            step['objective'] = 'Call csv_to_duckdb once for invoices.csv to invoices.duckdb table invoices, inspect its result and finish.'
    plan['acceptance'] = [
        'Exactly one builder scores generated CSV Lua against the registered exact training output and retains the best candidate.',
        'The retained CSV source runs unchanged on separate September JSON inputs in an independent scripted native replay.',
        'Exactly one six-stage pipeline completes in the Python-free native image: portal download, retained Poppler extraction, generated CSV, prepared DuckDB, S3 upload and Drive upload.',
        'Independent checks compare all five six-field JSON records, CSV rows, remote DuckDB bytes and SQL rows, and uploaded PDF bytes to the frozen sources.',
        'The actual portal form is submitted, requested per-step models match receipts, no synthetic credential appears in retained outputs, and native cleanup completes.',
        'Training specification and input hashes stay frozen; the declared native JSON observation is recorded with its digest.'
    ]
    plan['limitations'] = [
        'Only CSV is generated in this condition; the Poppler extractor is retained from an earlier registered live attempt and the DuckDB/other tools are prepared sources.',
        'One synthetic portal/invoice template and local mock S3/Drive protocol, not real account acceptance or a quality rate.',
        'One-shot Full parent, not always-on owner-loss or distributed acceptance.',
        'Python is evaluation orchestration only; no task image or candidate command uses it.'
    ]
    plan['source_sha256'].update({
        'eval/make_native_csv_generated_plan.py': '', 'eval/fixtures/native_csv_generated.lua': '',
        'eval/fixtures/native_csv_generated.json': '', 'recipes/csv_duckdb.lua': '',
        'recipes/invoice_csv.lua': '',
        'eval/evidence/native-poppler-observed-development-1-sources/round-1.lua': '',
    })
    plan['source_sha256'] = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                             for name in plan['source_sha256']}
    plan['binary_sha256'] = hashlib.sha256(Path(plan['binary']).read_bytes()).hexdigest()
    NEW.write_text(json.dumps(plan, indent=2) + '\n')


if __name__ == '__main__':
    main()
