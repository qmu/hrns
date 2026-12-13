"""Register a distinct CSV trial after the native broker's bounded GET retry.

Evaluation helper only. Never edits the frozen previous plan or report.
"""
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
OLD = ROOT / 'eval/evidence/native-csv-generated-plan-1.json'
NEW = ROOT / 'eval/evidence/native-csv-recovery-plan-1.json'


def main():
    if NEW.exists():
        raise SystemExit('recovery plan already exists; refusing to overwrite it')
    plan = json.loads(OLD.read_text())
    plan.update(
        kind='native_csv_generated_broker_get_recovery_live_plan_v1',
        product_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        evidence='eval/evidence/native-csv-recovery-development-1.json',
        previous_condition='eval/evidence/native-csv-generated-interpretation-1.json',
        comparison='Distinct post-fix condition. Same synthetic CSV task, model, budgets and faulted portal; the native parent now retries a received 502/503/504 GET once. This is not a rerun or regrade of the frozen failed attempt.',
        changes_from_previous=[
            'Native parent secret broker retries one received transient GET response, including after session reauthentication; transport failures and POST/PUT remain unreplayed.',
            'The broker_http Lua tool description explains the bounded parent behavior.',
            'This condition uses the rebuilt Full release binary; previous candidates, results and plan stay frozen.'
        ],
        limitations=[
            'Only CSV is generated; the Poppler extractor is retained from the earlier registered live attempt and DuckDB/other tools are prepared Lua.',
            'One synthetic portal/invoice template and local mock S3/Drive protocol, not real account acceptance or a quality rate.',
            'One-shot Full parent, not always-on owner-loss or distributed acceptance.',
            'Python is evaluation orchestration only; no task image or candidate command uses it.'
        ],
    )
    plan['source_sha256'].update({
        'eval/make_native_csv_recovery_plan.py': '',
        'src/secret_broker.rs': '',
        'eval/test_native_secret_broker.py': '',
        'recipes/broker_http.lua': '',
    })
    plan['source_sha256'] = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                             for name in plan['source_sha256']}
    plan['binary_sha256'] = hashlib.sha256(Path(plan['binary']).read_bytes()).hexdigest()
    NEW.write_text(json.dumps(plan, indent=2) + '\n')


if __name__ == '__main__':
    main()
