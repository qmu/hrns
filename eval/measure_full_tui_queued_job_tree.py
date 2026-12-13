"""Offline process-tree RSS for ordinary Full TUI plus its detached queued parent."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import threading
import time

from measure_full_tui_first_turn_topology import descendants, snapshot
from test_native_terminal import Terminal


def measure(binary, output):
    if output.exists():
        raise FileExistsError(output)
    with tempfile.TemporaryDirectory(prefix='hrns-queued-tree-', dir='/tmp') as temporary:
        base = Path(temporary)
        root = base / 'workspace'
        root.mkdir()
        fixture = base / 'fixture.json'
        fixture.write_text(json.dumps([
            {'role': 'assistant', 'tool_calls': [{'id': 'slow', 'type': 'function',
                'function': {'name': 'exec', 'arguments': json.dumps({'argv': ['/bin/sleep', '3']})}}]},
            {'role': 'assistant', 'content': 'QUEUED_TREE_DONE'}]))
        terminal = Terminal(root, fixture, binary=binary)
        stop = threading.Event()
        samples = []
        observer = None
        try:
            terminal.wait('hrns Full')
            rows = snapshot()
            children = [pid for pid, (parent, _, command) in rows.items()
                        if parent == terminal.process.pid
                        and command.split()[0] == str(binary.resolve())]
            if len(children) != 1:
                raise RuntimeError('exactly one TUI child required')
            tui = children[0]
            queue = terminal.default_queue

            def sample():
                while not stop.is_set():
                    rows = snapshot()
                    parents = [pid for pid, (_, _, command) in rows.items()
                               if command.startswith(str(binary.resolve()) + ' --daemon ' + str(queue) + ' ')]
                    roles = {}
                    if tui in rows:
                        for pid in descendants(rows, tui):
                            if pid not in rows:
                                continue
                            role = 'tui' if pid == tui else 'tui_child'
                            roles[role] = roles.get(role, 0) + rows[pid][1]
                    if len(parents) == 1:
                        for pid in descendants(rows, parents[0]):
                            if pid not in rows:
                                continue
                            role = 'queue_parent' if pid == parents[0] else 'queue_child'
                            roles[role] = roles.get(role, 0) + rows[pid][1]
                    if roles:
                        samples.append({'roles_kib': roles, 'rss_sum_kib': sum(roles.values())})
                    stop.wait(.05)

            observer = threading.Thread(target=sample, daemon=True)
            observer.start()
            terminal.send('/queue --id size-probe Run the fixed command.\r')
            terminal.wait('ジョブ size-probe を投入しました')
            record = queue / '.hrns' / 'queue.record'
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                jobs = json.loads(record.read_text())['jobs']
                job = next((row for row in jobs if row['id'] == 'size-probe'), None)
                if job and job['status'] in ('returned', 'failed', 'unknown'):
                    break
                time.sleep(.05)
            else:
                raise RuntimeError('queued job did not settle')
            stop.set()
            observer.join(5)
            terminal.send('/quit\r')
            exit_code = terminal.finish()
            observed = sorted({role for row in samples for role in row['roles_kib']})
            report = {
                'kind': 'full_tui_queued_job_offline_tree_v1',
                'binary_sha256': hashlib.sha256(binary.read_bytes()).hexdigest(),
                'binary_bytes': binary.stat().st_size,
                'target': subprocess.check_output(['file', '-b', str(binary)], text=True).strip(),
                'samples': len(samples), 'target_interval_ms': 50,
                'peak_rss_sum_kib': max(row['rss_sum_kib'] for row in samples),
                'peak_role_rss_kib': {role: max(row['roles_kib'].get(role, 0) for row in samples)
                                      for role in observed},
                'observed_roles': observed, 'job_status': job['status'],
                'job_response_marker': 'QUEUED_TREE_DONE' in job.get('response', ''),
                'terminal_exit_zero': exit_code == 0,
                'terminal_restored': json.loads(terminal.restored.read_text()) is True,
                'limitations': ['Offline fixture, no inference broker or real provider',
                                'macOS RSS sums double-count shared pages',
                                'Single short run; no Pi, Docker, browser or cloud effects']}
            if not (report['job_status'] == 'returned' and report['job_response_marker']
                    and {'tui', 'queue_parent', 'queue_child'} <= set(observed)
                    and report['terminal_exit_zero'] and report['terminal_restored']):
                raise RuntimeError('required topology or completion missing: ' + repr(report))
            output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
            return report
        finally:
            stop.set()
            if observer is not None:
                observer.join(5)
            terminal.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(measure(args.binary.resolve(), args.output)))
