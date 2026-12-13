"""Preregister one real-model Full TUI queued six-stage invoice condition."""
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
OLD = ROOT / 'eval/evidence/native-csv-recovery-plan-1.json'
NEW = ROOT / 'eval/evidence/native-tui-six-stage-live-plan-1.json'


def main():
    if NEW.exists():
        raise SystemExit('plan already exists; refusing overwrite')
    old = json.loads(OLD.read_text())
    plan = {key: old[key] for key in ('binary', 'docker', 'image', 'period', 'faults',
                                      'specification', 'source_sha256')}
    source_commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    plan.update(
        kind='native_full_tui_six_stage_queued_live_v1', attempts=1,
        product_commit=source_commit,
        evidence='eval/evidence/native-tui-six-stage-live-development-1.json',
        preflight_evidence='eval/evidence/native-tui-six-stage-live-preflight-1.json',
        binary_sha256=hashlib.sha256(Path(plan['binary']).read_bytes()).hexdigest(),
        job_id='tui-six-live', pipeline_sequence=1,
        native_database_verifier=True,
        worker_config={
            'model': 'gpt-6.1-sol', 'elastic': {'models': ['gpt-6-luna', 'gpt-6.1-sol']},
            'model_options': {'reasoning_effort': 'low', 'verbosity': 'low'},
            'max_requests': 90, 'max_total_tokens': 180000, 'max_turns': 100,
            'max_output_tokens': 4096, 'max_retries': 0,
            'context_bytes': 65536, 'file_bytes': 4194304,
            'command_timeout_secs': 60, 'http_timeout_secs': 130,
        },
        max_total_requests=120, max_total_tokens=220000, wall_seconds=900,
        prompt=(
            'The saved pipeline.json in this isolated workspace is a six-step invoice workflow. '
            'Submit it exactly once through queue_pipeline with specification pipeline.json and job id tui-six-live. '
            'Do not edit its specification or plugins, run it directly, or repeat a failed or unknown effect. '
            'Finish this foreground turn so the always-on parent can execute the queued work. '
            'When hrns automatically resumes you with the persisted job result, inspect the pipeline report '
            'and saved artifacts before reporting which steps completed, the exact output counts, and any limits. '
            'No human approval or additional prompt is required.'
        ),
        text_inputs={
            'retained/extract.lua': (ROOT / 'eval/evidence/native-poppler-observed-development-1-sources/round-1.lua').read_text(),
            'retained/csv.lua': (ROOT / 'eval/evidence/native-csv-recovery-development-1-sources/round-1.lua').read_text(),
            'database.lua': (ROOT / 'recipes/csv_duckdb.lua').read_text(),
        },
        acceptance=[
            'Ordinary Full TUI foreground agent calls queue_pipeline exactly once and saves a truthful first final.',
            'The native always-on parent runs all six real-model child stages in the Python-free native image; the job and pipeline return completed.',
            'TUI automatically resumes after the durable result without another human prompt, inspects it and saves a truthful second final; terminal attributes restore.',
            'Independent grading matches five source PDFs, exact six-field JSON and sorted CSV, remote DuckDB bytes and SQL rows, mock S3/Drive uploads, portal form, model routes and canary isolation.',
            'All source/binary hashes, request/token/wall bounds, and one-attempt rule hold.'
        ],
        limitations=[
            'Both generated Lua sources were selected in previous registered live attempts and are retained unchanged here; this condition does not generate new candidates.',
            'One synthetic portal/template, local mock S3/Drive protocol, and same-host queue; not real cloud or distributed acceptance.',
            'One successful task would not establish general Full TUI coding reliability, physical Pi resource targets or whole Full v1.'
        ],
        previous_conditions=[
            'eval/evidence/native-csv-recovery-interpretation-1.json',
            'eval/evidence/hrns-full-tui-queue-lock-recovery-interpretation-1.json'
        ],
        failure_policy='One live attempt; preserve failed, partial, unknown and not-exercised outcomes. No retry-until-pass or retrospective grading.'
    )
    for step in plan['specification']['steps']:
        if step['id'] == 'csv':
            step['plugins'] = ['retained/csv.lua']
            step['objective'] = 'Call the retained bundle_csv tool once, inspect its result and finish.'
    plan['source_sha256'].update({
        'eval/run_native_tui_six_stage_live.py': '',
        'eval/make_native_tui_six_stage_live_plan.py': '',
        'eval/test_native_tui_generated_pipeline.py': '',
        'eval/evidence/native-csv-recovery-development-1-sources/round-1.lua': '',
        'eval/evidence/native-poppler-observed-development-1-sources/round-1.lua': '',
        'recipes/csv_duckdb.lua': '',
        'recipes/broker_http.lua': '',
        'src/terminal.rs': '', 'src/daemon.rs': '', 'src/secret_broker.rs': '',
    })
    plan['source_sha256'] = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                             for name in plan['source_sha256']}
    NEW.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + '\n')


if __name__ == '__main__':
    main()
