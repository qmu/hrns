"""Evaluation-only RSS observation of ordinary Full TUI and its native queue parent."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import threading
import time

from measure_full_tui_tree import process_table
from test_native_terminal import Terminal


def snapshot():
    text = subprocess.check_output(['ps', '-axo', 'pid=,ppid=,rss=,command='],
                                   text=True, timeout=3)
    return process_table(text)


def descendants(rows, root):
    members = {root}
    while True:
        more = {pid for pid, (parent, _, _) in rows.items() if parent in members}
        if more <= members:
            return members
        members |= more


def summarize(rows, members, root, queue):
    found = {pid: rows[pid] for pid in members if pid in rows}
    roles = set()
    for pid, (_, _, command) in found.items():
        if pid == root:
            roles.add('tui')
        elif '--daemon' in command and str(queue) in command:
            roles.add('native_queue_parent')
        elif '-p' in command and '--json' in command and 'hrns' in command:
            roles.add('foreground_worker')
        elif '/bin/sleep' in command:
            roles.add('command')
        else:
            roles.add('other')
    return {'rss_sum_kib': sum(value[1] for value in found.values()),
            'processes': len(found), 'roles': sorted(roles)}


def measure(binary, output, plan):
    if output.exists():
        raise FileExistsError(output)
    expected = json.loads(plan.read_text())
    binary_sha256 = hashlib.sha256(binary.read_bytes()).hexdigest()
    if binary_sha256 != expected['release_binary_sha256']:
        raise RuntimeError('release binary differs from the registered plan')
    with tempfile.TemporaryDirectory(prefix='hrns-first-turn-tree-', dir='/tmp') as temporary:
        base = Path(temporary)
        workspace = base / 'workspace'
        workspace.mkdir()
        fixture = base / 'fixture.json'
        fixture.write_text(json.dumps([
            {'role': 'assistant', 'tool_calls': [{'id': 'slow', 'type': 'function',
                'function': {'name': 'exec', 'arguments': json.dumps({
                    'argv': ['/bin/sh', '-c', '/bin/sleep 3']})}}]},
            {'role': 'assistant', 'content': 'OFFLINE_TOPOLOGY_DONE'}]))
        terminal = Terminal(workspace, fixture, binary=binary)
        samples = []
        failures = []
        stop = threading.Event()
        observer = None
        try:
            terminal.wait('hrns Full')
            queue = terminal.default_queue
            rows = snapshot()
            matches = [pid for pid, (parent, _, command) in rows.items()
                       if parent == terminal.process.pid and command.split()[0] == str(binary.resolve())]
            if len(matches) != 1:
                raise RuntimeError(f'exactly one Full TUI process required, found {matches}')
            root = matches[0]
            idle = summarize(rows, {root}, root, queue)
            if idle['processes'] != 1 or idle['roles'] != ['tui']:
                raise RuntimeError(f'idle TUI topology differs: {idle}')

            def observe():
                while not stop.is_set():
                    try:
                        current = snapshot()
                        if root in current:
                            samples.append(summarize(current, descendants(current, root), root, queue))
                    except (OSError, subprocess.SubprocessError) as error:
                        failures.append(str(error))
                    stop.wait(.05)

            observer = threading.Thread(target=observe, daemon=True)
            observer.start()
            terminal.send('Run the three-second command.\r')
            terminal.wait('OFFLINE_TOPOLOGY_DONE', seconds=20)
            terminal.wait('終了 0', seconds=10)
            stop.set()
            observer.join(5)
            post_turn_rows = snapshot()
            post_turn = summarize(post_turn_rows, descendants(post_turn_rows, root), root, queue)
            terminal.send('/quit\r')
            exit_code = terminal.finish()
            after = snapshot()
            parents = [(pid, rss) for pid, (_, rss, command) in after.items()
                       if '--daemon' in command and str(queue) in command and 'hrns' in command]
            if len(parents) != 1 or parents[0][1] <= 0:
                raise RuntimeError(f'detached queue parent not observed after TUI exit: {parents}')
            roles = sorted({role for item in samples for role in item['roles']})
            required = set(expected['sampling']['required_roles'])
            if not required <= set(roles) or not samples or exit_code != 0:
                raise RuntimeError(f'first-turn topology incomplete: roles={roles}, samples={len(samples)}, exit={exit_code}')
            restored = json.loads(terminal.restored.read_text()) is True
            if not restored:
                raise RuntimeError('terminal settings were not restored')
            report = {
                'kind': 'full_tui_first_turn_topology_development_v1',
                'source_revision': expected['source_revision'],
                'release_binary_sha256': binary_sha256,
                'host': expected['host'],
                'condition': expected['condition'],
                'sampling_command': expected['sampling']['command'],
                'sample_interval_target_ms': expected['sampling']['target_interval_ms'],
                'samples': len(samples),
                'idle_tui': idle,
                'active_peak_rss_sum_kib': max(item['rss_sum_kib'] for item in samples),
                'active_max_processes': max(item['processes'] for item in samples),
                'active_roles': roles,
                'post_turn': post_turn,
                'detached_parent_rss_kib': parents[0][1],
                'terminal_exit_zero': True,
                'terminal_restored': restored,
                'sampling_errors': failures,
                'limitations': expected['limitations'],
            }
            with output.open('x') as stream:
                json.dump(report, stream, indent=2, ensure_ascii=False)
                stream.write('\n')
            return report
        finally:
            stop.set()
            if observer is not None:
                observer.join(5)
            terminal.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', type=Path, required=True)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    arguments = parser.parse_args()
    print(json.dumps(measure(arguments.binary, arguments.output, arguments.plan)))
