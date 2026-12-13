"""One registered release-binary observation of ordinary Full TUI plain-chat RSS."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import threading

from measure_full_tui_first_turn_topology import snapshot, descendants, summarize
from test_native_terminal import Terminal


def measure(binary, plan_path, output):
    if output.exists():
        raise FileExistsError(output)
    plan = json.loads(plan_path.read_text())
    if hashlib.sha256(Path(__file__).read_bytes()).hexdigest() != plan['measurement_script_sha256']:
        raise RuntimeError('measurement script differs from registered plan')
    if hashlib.sha256(binary.read_bytes()).hexdigest() != plan['release_binary_sha256']:
        raise RuntimeError('release binary differs from registered plan')
    if subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip() != plan['source_revision']:
        raise RuntimeError('source revision differs from registered plan')
    with tempfile.TemporaryDirectory(prefix='hrns-plain-turn-tree-', dir='/tmp') as temporary:
        base = Path(temporary)
        workspace = base / 'workspace'; workspace.mkdir()
        fixture = base / 'fixture.json'
        fixture.write_text(json.dumps([
            {'role': 'assistant', 'tool_calls': [{'id': 'slow', 'type': 'function',
                'function': {'name': 'exec', 'arguments': json.dumps({
                    'argv': ['/bin/sh', '-c', '/bin/sleep 3']})}}]},
            {'role': 'assistant', 'content': 'OFFLINE_PLAIN_TOPOLOGY_DONE'}]))
        terminal = Terminal(workspace, fixture, binary=binary)
        samples = []
        failures = []
        stop = threading.Event()
        observer = None
        try:
            terminal.wait('hrns Full')
            rows = snapshot()
            matches = [pid for pid, (parent, _, command) in rows.items()
                       if parent == terminal.process.pid and command.split()[0] == str(binary.resolve())]
            if len(matches) != 1:
                raise RuntimeError(f'exactly one TUI required, found {matches}')
            root = matches[0]
            queue = terminal.default_queue
            idle = summarize(rows, {root}, root, queue)
            if idle['roles'] != ['tui']:
                raise RuntimeError(f'unexpected idle topology: {idle}')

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
            terminal.send('Run the three-second command, then reply.\r')
            terminal.wait('OFFLINE_PLAIN_TOPOLOGY_DONE', seconds=20)
            terminal.wait('終了 0', seconds=10)
            stop.set(); observer.join(5)
            post_turn_rows = snapshot()
            post_turn = summarize(post_turn_rows, descendants(post_turn_rows, root), root, queue)
            terminal.send('/quit\r')
            exit_code = terminal.finish()
            after = snapshot()
            parents = [pid for pid, (_, _, command) in after.items()
                       if '--daemon' in command and str(queue) in command and 'hrns' in command]
            roles = sorted({role for item in samples for role in item['roles']})
            restored = json.loads(terminal.restored.read_text()) is True
            if not samples or not {'tui', 'foreground_worker', 'command'} <= set(roles):
                raise RuntimeError(f'incomplete process observation: {roles}')
            if 'native_queue_parent' in roles or 'native_queue_parent' in post_turn['roles'] or parents:
                raise RuntimeError('plain turn unexpectedly started a queue parent')
            if exit_code != 0 or not restored or failures:
                raise RuntimeError(f'run failed: exit={exit_code}, restored={restored}, errors={failures}')
            report = {
                'kind': 'full_tui_plain_turn_topology_development_v1',
                'plan_sha256': hashlib.sha256(plan_path.read_bytes()).hexdigest(),
                'source_revision': plan['source_revision'],
                'release_binary_sha256': plan['release_binary_sha256'],
                'samples': len(samples), 'idle_tui': idle,
                'active_peak_rss_sum_kib': max(item['rss_sum_kib'] for item in samples),
                'active_max_processes': max(item['processes'] for item in samples),
                'active_roles': roles, 'post_turn': post_turn,
                'detached_queue_parents': len(parents),
                'terminal_exit_zero': True, 'terminal_restored': restored,
                'sampling_errors': failures, 'limitations': plan['limitations'],
            }
            with output.open('x') as stream:
                json.dump(report, stream, ensure_ascii=False, indent=2)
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
    args = parser.parse_args()
    print(json.dumps(measure(args.binary, args.plan, args.output)))
