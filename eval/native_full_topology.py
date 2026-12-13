"""Evaluation-only process RSS samples for an ordinary Full TUI queue run."""
import json
from pathlib import Path
import re
import subprocess
import threading

from measure_full_tui_first_turn_topology import descendants, snapshot


def summarize(rows, tui_pid, daemon_pid):
    roots = {pid for pid in (tui_pid, daemon_pid) if pid in rows}
    members = set()
    for root in roots:
        members.update(descendants(rows, root))
    roles = {}
    for pid in members:
        _, rss, command = rows[pid]
        if pid == tui_pid:
            role = 'tui'
        elif pid == daemon_pid:
            role = 'native_queue_parent'
        elif ' control serve --run-dir ' in command:
            role = 'native_inference_broker'
        elif '--json' in command and ' -p' in command:
            role = 'foreground_worker'
        elif '--child' in command or '--task' in command:
            role = 'specialized_child'
        elif 'docker' in Path(command.split()[0]).name:
            role = 'docker_client'
        else:
            role = 'other_product_process'
        roles[role] = roles.get(role, 0) + rss
    return {'rss_sum_kib': sum(roles.values()), 'roles_kib': roles,
            'process_count': len(members)}


def recorded_owner_pid(state):
    for job in state.get('jobs', []):
        if job.get('status') == 'running' and type(job.get('owner_pid')) is int:
            return job['owner_pid']
    return state.get('recovery', {}).get('owner_pid')


def memory_kib(value):
    match = re.fullmatch(r'([0-9]+(?:\.[0-9]+)?)(B|kB|MB|GB|KiB|MiB|GiB)', value.strip())
    if not match:
        raise ValueError('unsupported Docker memory unit')
    units = {'B': 1/1024, 'kB': 1000/1024, 'MB': 1000**2/1024,
             'GB': 1000**3/1024, 'KiB': 1, 'MiB': 1024, 'GiB': 1024**2}
    return round(float(match[1]) * units[match[2]])


class HostTopologyObserver:
    def __init__(self, terminal, queue, binary):
        self.terminal, self.queue, self.binary = terminal, Path(queue), str(Path(binary).resolve())
        self.stop = threading.Event()
        self.thread = None
        self.samples = []
        self.errors = []

    def start(self):
        rows = snapshot()
        roots = [pid for pid, (parent, _, command) in rows.items()
                 if parent == self.terminal.process.pid and command.split()[0] == self.binary]
        if len(roots) != 1:
            raise RuntimeError(f'expected one TUI process, found {len(roots)}')
        tui_pid = roots[0]

        def observe():
            while not self.stop.is_set():
                try:
                    current = snapshot()
                    record = self.queue / '.hrns/queue.record'
                    daemon_pid = None
                    if record.exists():
                        state = json.loads(record.read_text())
                        daemon_pid = recorded_owner_pid(state)
                        if daemon_pid in current:
                            command = current[daemon_pid][2]
                            if '--daemon' not in command or str(self.queue) not in command:
                                daemon_pid = None
                    if tui_pid in current:
                        self.samples.append(summarize(current, tui_pid, daemon_pid))
                except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
                    self.errors.append(type(error).__name__)
                self.stop.wait(.05)

        self.thread = threading.Thread(target=observe, daemon=True)
        self.thread.start()

    def finish(self):
        self.stop.set()
        if self.thread:
            self.thread.join(5)
            if self.thread.is_alive():
                self.errors.append('observer_thread_still_running')
        roles = sorted({role for sample in self.samples for role in sample['roles_kib']})
        return {'metric': 'sampled_host_process_rss_sum_v1',
                'samples': len(self.samples), 'sample_errors': self.errors[:8],
                'observed_roles': roles,
                'peak_rss_sum_kib': max((s['rss_sum_kib'] for s in self.samples), default=0),
                'peak_role_rss_kib': {role: max((s['roles_kib'].get(role, 0) for s in self.samples), default=0)
                                      for role in roles},
                'peak_process_count': max((s['process_count'] for s in self.samples), default=0),
                'coverage': 'TUI, queue owner and their observed descendants; excludes Docker container processes and evaluation servers'}


class DockerTopologyObserver:
    """Sample only containers whose native owner matches this workspace journal."""
    def __init__(self, workspace, program):
        self.workspace, self.program = Path(workspace), program
        self.stop = threading.Event()
        self.thread = None
        self.samples = []
        self.errors = []
        self.transient_disappearances = 0

    def start(self):
        def observe():
            while not self.stop.is_set():
                try:
                    journal = self.workspace / '.hrns/native-executor.record'
                    if journal.exists():
                        owner = json.loads(journal.read_text()).get('owner')
                        if isinstance(owner, str) and re.fullmatch(r'[0-9a-f]{64}', owner):
                            names = subprocess.check_output([self.program, 'ps',
                                '--filter', 'label=io.hrns.native.owner='+owner,
                                '--format', '{{.ID}}'], text=True, timeout=5).splitlines()
                            if names:
                                try:
                                    data = subprocess.check_output([self.program, 'stats', '--no-stream',
                                        '--format', '{{json .}}', *names], text=True, timeout=10,
                                        stderr=subprocess.DEVNULL)
                                except subprocess.CalledProcessError:
                                    remaining = subprocess.check_output([self.program, 'ps',
                                        '--filter', 'label=io.hrns.native.owner='+owner,
                                        '--format', '{{.ID}}'], text=True, timeout=5).splitlines()
                                    if set(names).isdisjoint(remaining):
                                        self.transient_disappearances += 1
                                        continue
                                    raise
                                memory = 0
                                count = 0
                                for line in data.splitlines():
                                    row = json.loads(line)
                                    memory += memory_kib(row['MemUsage'].split('/')[0])
                                    count += 1
                                self.samples.append((memory, count))
                except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
                    self.errors.append(type(error).__name__)
                self.stop.wait(.5)

        self.thread = threading.Thread(target=observe, daemon=True)
        self.thread.start()

    def finish(self):
        self.stop.set()
        if self.thread:
            self.thread.join(12)
            if self.thread.is_alive():
                self.errors.append('observer_thread_still_running')
        return {'metric': 'sampled_owned_docker_container_memusage_v1',
                'samples': len(self.samples), 'sample_errors': self.errors[:8],
                'transient_disappearances': self.transient_disappearances,
                'peak_memory_kib': max((memory for memory, _ in self.samples), default=0),
                'peak_container_count': max((count for _, count in self.samples), default=0),
                'coverage': 'Owned running native Docker containers observed by non-streaming Docker stats; short-lived containers may be missed'}
