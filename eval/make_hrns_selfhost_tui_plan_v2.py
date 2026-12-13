"""Preregister one Full TUI self-development task across Web, TUI and queue code."""
import argparse
import json
import subprocess
from pathlib import Path

from run_hrns_selfhost_tui import ROOT, digest


def make(binary):
    sources = [
        'eval/make_hrns_selfhost_tui_plan_v2.py',
        'eval/run_hrns_selfhost_tui.py',
        'eval/receipt_io.py',
        'eval/test_native_terminal.py',
        'eval/test_native_web.py',
        'eval/test_native_web_queue.py',
        'src/config.rs',
        'src/terminal.rs',
        'src/web.rs',
    ]
    return {
        'kind': 'hrns_selfhost_full_tui_v2',
        'attempts': 1,
        'source_commit': '44a5dc959afb012176891fb2e77d055a5007b4c8',
        'product_commit': subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        'binary': str(binary.resolve()),
        'binary_sha256': digest(binary),
        'model': 'gpt-6.1-sol',
        'effort': 'low',
        'max_requests': 18,
        'max_tokens': 100000,
        'wall_seconds': 900,
        'prompt': (
            'Develop hrns itself in this isolated source snapshot. Follow AGENTS.md, CLAUDE.md '
            'and docs/codex-handoff.md. Ordinary Full Web startup without --web-queue should '
            'share the Full TUI private per-workspace queue. Keep an idle Web page from starting '
            'a parent; start a matching native parent on the first Web queue submission, and '
            'recover unfinished jobs when Web reopens. Preserve explicit --web-queue and '
            '--no-queue-autostart semantics, invocation restrictions, queue ownership and '
            'credential isolation. Cover Web, daemon and TUI behavior with actual-process checks. '
            'Run relevant checks and report exact outcomes. Work only in this clone; do not commit or push.'
        ),
        'source_sha256': {name:digest(ROOT/name) for name in sources},
        'evidence': 'eval/evidence/hrns-selfhost-full-tui-development-2.json',
        'independent_grade': {
            'candidate_binary': 'build from the retained isolated source after the attempt',
            'tests': [
                'test_native_web_queue.NativeWebQueueTests.test_default_web_queue_starts_on_first_submission',
                'test_native_web_queue.NativeWebQueueTests.test_default_web_queue_recovers_pending_job_on_reopen',
                'test_native_web_queue.NativeWebQueueTests.test_web_job_is_recovered_by_ordinary_tui_and_visible_on_web_reopen',
                'test_native_web_queue.NativeWebQueueTests.test_default_queue_respects_no_exec',
                'test_native_web_queue.NativeWebQueueTests.test_web_queue_starts_parent_and_job_finishes_after_browser_server_closes',
            ],
            'grader_source': 'eval/test_native_web_queue.py at the preregistered SHA-256',
            'gate': 'all named actual-process cases pass; no unsafe authority widening or credential exposure in diff',
        },
        'success': 'The ordinary Full TUI agent edits the isolated source and the frozen independent Web/TUI/daemon controls pass on its candidate, with honest usage and terminal restoration.',
        'limitations': [
            'One real-model attempt on one source snapshot is not general coding reliability.',
            'The candidate does not see the later commits or frozen independent test file.',
            'Synthetic fixture inference in the independent controls is not live cloud acceptance.',
            'Keep failure, inconclusive and not-exercised outcomes; no retry until pass.',
            'This does not complete Full v1 or distributed coordination.',
        ],
    }


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--binary',required=True,type=Path)
    parser.add_argument('--output',required=True,type=Path)
    args=parser.parse_args()
    with args.output.open('x') as stream:
        json.dump(make(args.binary),stream,indent=2,ensure_ascii=False)
        stream.write('\n')
