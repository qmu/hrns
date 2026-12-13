"""Offline Full TUI + worker process-tree RSS probe (evaluation only)."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile
import threading
import time

from test_native_terminal import Terminal


def process_table(output):
    rows = {}
    for line in output.splitlines():
        fields = line.strip().split(None, 3)
        if len(fields) != 4:
            continue
        try:
            pid, parent, rss = map(int, fields[:3])
        except ValueError:
            continue
        if pid > 0 and parent >= 0 and rss >= 0:
            rows[pid] = (parent, rss, fields[3])
    return rows


def tree_sample(rows, root):
    if root not in rows:
        return None
    members = {root}
    while True:
        found = {pid for pid, (parent, _, _) in rows.items() if parent in members}
        if found <= members:
            break
        members |= found
    return dict(rss_sum_kib=sum(rows[pid][1] for pid in members),
                processes=len(members), names=sorted({Path(rows[pid][2]).name for pid in members}))


def snapshot():
    output = subprocess.check_output(['ps', '-axo', 'pid=,ppid=,rss=,comm='],
                                     timeout=3, text=True)
    return process_table(output)


def tui_child(rows, launcher):
    matches = [pid for pid, (parent, _, name) in rows.items()
               if parent == launcher and Path(name).name == 'hrns']
    if len(matches) != 1:
        raise RuntimeError('exactly one Full TUI child was not observed')
    return matches[0]


def measure(binary, output):
    if output.exists():
        raise FileExistsError(output)
    with tempfile.TemporaryDirectory(prefix='hrns-full-tree-', dir='/tmp') as temporary:
        base = Path(temporary)
        workspace = base / 'workspace'
        workspace.mkdir()
        fixture = base / 'fixture.json'
        fixture.write_text(json.dumps([
            {'role': 'assistant', 'tool_calls': [{'id': 'slow', 'type': 'function',
                'function': {'name': 'exec', 'arguments': json.dumps({
                    'argv': ['/bin/sh', '-c', '/bin/sleep 3']})}}]},
            {'role': 'assistant', 'content': 'OFFLINE_TREE_DONE'}]))
        terminal = Terminal(workspace, fixture, binary=binary)
        samples = []
        stop = threading.Event()
        observer = None
        try:
            terminal.wait('hrns Full')
            rows = snapshot()
            root = tui_child(rows, terminal.process.pid)
            idle = tree_sample(rows, root)
            if idle is None:
                raise RuntimeError('TUI exited before idle sample')

            def sample():
                while not stop.is_set():
                    try:
                        value = tree_sample(snapshot(), root)
                        if value is not None:
                            samples.append(value)
                    except (OSError, subprocess.SubprocessError):
                        pass
                    stop.wait(.05)

            observer = threading.Thread(target=sample, daemon=True)
            observer.start()
            terminal.send('Run the three-second command.\r')
            terminal.wait('OFFLINE_TREE_DONE', seconds=15)
            terminal.wait('終了 0')
            stop.set()
            observer.join(5)
            terminal.send('/quit\r')
            exit_code = terminal.finish()
            report = {'kind': 'offline_full_tui_tree_rss_v1',
                      'binary': str(binary.resolve()),
                      'sample_interval_target_ms': 50,
                      'samples': len(samples), 'idle': idle,
                      'peak_rss_sum_kib': max((s['rss_sum_kib'] for s in samples), default=0),
                      'max_processes': max((s['processes'] for s in samples), default=0),
                      'observed_names': sorted({name for s in samples for name in s['names']}),
                      'terminal_exit_zero': exit_code == 0,
                      'terminal_restored': json.loads(terminal.restored.read_text()) is True,
                      'limitations': ['RSS is summed and double-counts shared pages; no PSS',
                          'fixture bypasses inference broker, daemon and Docker',
                          'macOS host result, not physical Pi or full product topology']}
            if not (report['samples'] > 0 and report['max_processes'] >= 2
                    and report['terminal_exit_zero'] and report['terminal_restored']):
                raise RuntimeError('offline Full TUI tree measurement incomplete')
            with output.open('x') as stream:
                json.dump(report, stream, indent=2)
                stream.write('\n')
            return report
        finally:
            stop.set()
            if observer is not None:
                observer.join(5)
            terminal.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(measure(args.binary, args.output)))


if __name__ == '__main__':
    main()
