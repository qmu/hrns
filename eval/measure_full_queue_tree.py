"""Offline TUI + native always-on parent + worker RSS probe; no inference."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile
import threading
import time

from measure_full_tui_tree import snapshot, tree_sample, tui_child
from test_native_terminal import Terminal


def measure(binary, output):
    if output.exists():
        raise FileExistsError(output)
    with tempfile.TemporaryDirectory(prefix='hrns-full-queue-tree-', dir='/tmp') as temporary:
        base = Path(temporary)
        workspace = base / 'workspace'; workspace.mkdir()
        queue = base / 'queue'
        fixture = base / 'fixture.json'
        fixture.write_text(json.dumps([
            {'role': 'assistant', 'tool_calls': [{'id': 'slow', 'type': 'function',
                'function': {'name': 'exec', 'arguments': json.dumps({
                    'argv': ['/bin/sh', '-c', '/bin/sleep 3']})}}]},
            {'role': 'assistant', 'content': 'OFFLINE_QUEUE_TREE_DONE'}]))
        daemon = subprocess.Popen([str(binary.resolve()), '--daemon', str(queue), '--root',
            str(workspace), '--fixture', str(fixture)], stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            env={'PATH': '', 'HOME': str(base)})
        terminal = None
        stop = threading.Event()
        observer = None
        samples = []
        try:
            terminal = Terminal(workspace, None, ('--queue', str(queue)), binary=binary)
            terminal.wait('hrns Full')
            tui = tui_child(snapshot(), terminal.process.pid)

            def sample():
                while not stop.is_set():
                    try:
                        rows = snapshot()
                        parts = [tree_sample(rows, pid) for pid in (tui, daemon.pid)]
                        if all(parts):
                            samples.append({'rss_sum_kib': sum(p['rss_sum_kib'] for p in parts),
                                            'processes': sum(p['processes'] for p in parts),
                                            'names': sorted({n for p in parts for n in p['names']})})
                    except (OSError, subprocess.SubprocessError):
                        pass
                    stop.wait(.05)

            observer = threading.Thread(target=sample, daemon=True)
            observer.start()
            terminal.send('/queue --id tree-measure Run the three-second command.\r')
            terminal.wait('ジョブ tree-measure を投入しました')
            record = queue / '.hrns/queue.record'
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                if record.exists():
                    state = json.loads(record.read_text())
                    jobs = [job for job in state['jobs'] if job['id'] == 'tree-measure']
                    if jobs and jobs[0]['status'] in ('returned', 'failed', 'unknown'):
                        break
                time.sleep(.05)
            else:
                raise RuntimeError('queued worker did not reach a terminal result')
            stop.set(); observer.join(5)
            terminal.send('/quit\r')
            tui_exit = terminal.finish()
            daemon.terminate()
            _, error = daemon.communicate(timeout=8)
            report = {'kind': 'offline_full_tui_queue_tree_rss_v1',
                      'binary': str(binary.resolve()), 'sample_interval_target_ms': 50,
                      'samples': len(samples),
                      'peak_rss_sum_kib': max((s['rss_sum_kib'] for s in samples), default=0),
                      'max_processes': max((s['processes'] for s in samples), default=0),
                      'observed_names': sorted({n for s in samples for n in s['names']}),
                      'job_status': jobs[0]['status'],
                      'tui_exit_zero': tui_exit == 0,
                      'daemon_exit_zero': daemon.returncode == 0,
                      'terminal_restored': json.loads(terminal.restored.read_text()) is True,
                      'limitations': ['RSS sum double-counts shared pages; no PSS',
                          'fixture bypasses inference broker and Docker',
                          'macOS host result, not physical Pi or complete product topology']}
            if not (report['samples'] > 0 and report['max_processes'] >= 3
                    and report['job_status'] == 'returned' and report['tui_exit_zero']
                    and report['daemon_exit_zero'] and report['terminal_restored']):
                raise RuntimeError('offline queue topology measurement incomplete: ' +
                                   json.dumps(report)[:500] + error.decode('utf-8', 'replace')[:100])
            with output.open('x') as stream:
                json.dump(report, stream, indent=2)
                stream.write('\n')
            return report
        finally:
            stop.set()
            if observer is not None:
                observer.join(5)
            if terminal is not None:
                terminal.close()
            if daemon.poll() is None:
                daemon.terminate()
                daemon.communicate(timeout=8)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(measure(args.binary, args.output)))


if __name__ == '__main__':
    main()
