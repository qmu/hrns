"""Register a distinct post-lock-fix real-model Full TUI queued job condition."""
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
OLD = ROOT / 'eval/evidence/hrns-full-tui-queue-live-plan-1.json'
NEW = ROOT / 'eval/evidence/hrns-full-tui-queue-lock-recovery-plan-1.json'


def main():
    if NEW.exists():
        raise SystemExit('plan already exists; refusing overwrite')
    plan = json.loads(OLD.read_text())
    plan.update(
        kind='hrns_full_tui_native_queue_lock_recovery_live_v1',
        source_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        binary_sha256=hashlib.sha256(Path(plan['binary']).read_bytes()).hexdigest(),
        evidence='eval/evidence/hrns-full-tui-queue-lock-recovery-development-1.json',
        preflight_evidence='eval/evidence/hrns-full-tui-queue-lock-recovery-preflight-1.json',
        previous_condition='eval/evidence/hrns-full-tui-queue-live-interpretation-1.json',
        comparison='Distinct post-lock-fix integration, not a rerun or regrade: same bounded task and models, but the daemon now waits for the foreground workspace lock before claiming a job or reserving a request grant.',
        limitations=[
            'One small real-model integration does not prove self-development reliability, six-stage live TUI behavior, distributed ownership, physical Pi resource use or whole Full v1.',
            'The previous failed condition is frozen. This plan permits one live attempt only, with no retry-until-pass.'
        ],
    )
    plan['source_sha256']['eval/make_hrns_queue_lock_recovery_plan.py'] = ''
    plan['source_sha256']['src/harness_queue.rs'] = ''
    plan['source_sha256'] = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                             for name in plan['source_sha256']}
    NEW.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + '\n')


if __name__ == '__main__':
    main()
