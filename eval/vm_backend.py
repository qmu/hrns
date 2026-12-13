"""Development VM adapter. Expected answers remain outside submitted guest files."""
import json
from pathlib import Path
import sys
import tempfile

from arm64_vm_probe import main as probe
from vm_workspace import snapshot


def execution_command(args, root, endpoint, checkpoint_nonce=None):
    return [sys.executable, str(Path(__file__).with_name('vm_executor_server.py')),
            '--root', str(root), '--socket', str(endpoint), '--bundle', str(args.vm_bundle),
            '--zig', str(args.vm_zig), '--node-runtime', str(args.vm_node_runtime)] + (
                ['--checkpoint-nonce', checkpoint_nonce] if checkpoint_nonce else [])


def grade(task, root, args):
    files = snapshot(root)
    reports = []
    with tempfile.TemporaryDirectory(prefix='hrns-vm-grade-', dir='/tmp') as name:
        submission = Path(name) / 'submission.json'
        submission.write_text(json.dumps({'files': files}, ensure_ascii=False))
        probe(['--bundle', str(args.vm_bundle), '--zig', str(args.vm_zig),
               '--node-runtime', str(args.vm_node_runtime), '--grade-task', task['id'],
               '--submission', str(submission)],
              report_sink=lambda report, directory: reports.append((report, directory)))
    report, directory = reports[0]
    if (not isinstance(report, dict) or report.get('capture_cleanup_confirmed') is not True
            or type(report.get('qemu_exit_code')) is not int or report['qemu_exit_code'] != 0
            or report.get('probe_passed') is not True or not isinstance(report.get('grading'), dict)
            or report['grading'].get('measured') is not True or type(report['grading'].get('passed')) is not bool
            or report.get('report_phase') != 'complete'):
        raise ValueError('independent VM grading was inconclusive')
    if snapshot(root) != files:
        raise ValueError('workspace changed during independent grading')
    return {**report['grading'], 'backend': 'arm64-vm', 'run_directory': str(directory),
            'cleanup_confirmed': True}
