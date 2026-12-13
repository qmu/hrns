"""One preregistered physical Full Web -> native queue -> conversation attempt."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

from playwright.sync_api import sync_playwright
from test_native_web import Server

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    relative = args.plan.resolve().relative_to(ROOT)
    if subprocess.check_output(['git', 'show', '@{upstream}:' + str(relative)], cwd=ROOT) != args.plan.read_bytes():
        parser.error('plan must match upstream before inference')
    for name, expected in plan['source_sha256'].items():
        if digest(ROOT / name) != expected:
            parser.error('frozen source changed: ' + name)
    if digest(plan['binary']) != plan['binary_sha256']:
        parser.error('frozen binary changed')
    if os.environ.get('HRNS_WEB_BROWSER') != plan['ui_chromium']:
        parser.error('UI Chromium differs from frozen plan')
    evidence = ROOT / plan['evidence']
    with evidence.open('x') as stream:
        json.dump({'status': 'running', 'plan_sha256': digest(args.plan)}, stream)
    report = {'status': 'failed', 'passed': False, 'plan_sha256': digest(args.plan),
              'limitations': plan['limitations']}
    start = time.monotonic()
    stage = 'setup'
    web = None
    with tempfile.TemporaryDirectory(prefix='hrns-web-queue-live-', dir='/tmp') as tmp:
        base = Path(tmp)
        queue = base / 'queue'
        config = base / 'config.json'
        config.write_text(json.dumps(plan['config']))
        try:
            web = Server(base, extra=['--web-queue', str(queue), '--config', str(config)],
                         binary=plan['binary'], home=Path.home())
            stage = 'ui_run'
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(executable_path=plan['ui_chromium'], headless=True)
                try:
                    page = browser.new_page(viewport={'width': 1280, 'height': 900})
                    errors = []
                    page.on('pageerror', lambda error: errors.append(type(error).__name__))
                    page.goto(web.url.geturl())
                    page.locator('#prompt').fill(plan['prompt'])
                    page.get_by_role('button', name='Run', exact=True).click()
                    stage = 'observe'
                    deadline = time.monotonic() + plan['wall_seconds']
                    events = []
                    queue_state = {}
                    while time.monotonic() < deadline:
                        events = web.api('/api/events?session=main')['events']
                        queue_state = web.api('/api/queue')
                        if (any(e.get('type') == 'tui_queue_followup_start' for e in events)
                                and sum(e.get('type') == 'assistant' for e in events) >= 2
                                and not web.api('/api/sessions')['status']['active']):
                            break
                        time.sleep(.15)
                    status = web.api('/api/sessions')['status']
                    jobs = queue_state.get('jobs', [])
                    job = next((j for j in jobs if j.get('id') == plan['job_id']), {})
                    calls = [e for e in events if e.get('type') == 'tool_end' and e.get('name') == 'queue_job']
                    followups = [e for e in events if e.get('type') == 'tui_queue_followup_start']
                    continuations = [e for e in events if e.get('type') == 'user' and
                                     e.get('text', '').startswith('Automatic hrns queue completion')]
                    replies = [e.get('message', {}).get('content', '') for e in events
                               if e.get('type') == 'assistant']
                    output = web.root / plan['output_path']
                    usage = [json.loads(p.read_text()) for p in base.glob('hrns-terminal-*/broker/budget.json')]
                    checks = {
                        'physical_ui_started': any(e.get('type') == 'run_start' for e in events),
                        'one_queue_call': len(calls) == 1,
                        'one_saved_job': len(jobs) == 1 and job.get('status') == 'returned',
                        'one_followup': len(followups) == 1 and len(continuations) == 1,
                        'exact_output': output.is_file() and output.read_text() == plan['output_content'],
                        'final_reply': len(replies) >= 2 and plan['output_content'].strip() in replies[-1],
                        'worker_finished': status.get('active') is False and status.get('exit_code') == 0,
                        'no_approval': not any(e.get('type') == 'approval_needed' for e in events),
                        'model_measured': len(usage) >= 2 and all(u.get('requests', 0) > 0 and
                            u.get('policy', {}).get('model') == plan['model'] for u in usage),
                        'no_ui_errors': not errors,
                        'source_unchanged': all(digest(ROOT / n) == h for n, h in plan['source_sha256'].items()),
                    }
                    report.update(checks=checks, event_types=[e.get('type') for e in events],
                                  job_status=job.get('status'), worker_exit=status.get('exit_code'),
                                  usage=[{k: u.get(k) for k in ('requests', 'tokens', 'estimated')} for u in usage],
                                  final_answer=replies[-1][:500] if replies else None)
                    report['passed'] = all(checks.values())
                    report['status'] = 'passed' if report['passed'] else 'failed'
                finally:
                    browser.close()
        except Exception as error:
            report['error_stage'] = stage
            report['error_type'] = type(error).__name__
        finally:
            if web:
                web.close()
    report['wall_seconds'] = round(time.monotonic() - start, 3)
    evidence.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report))


if __name__ == '__main__':
    main()
