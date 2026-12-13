"""Linux native namespace controls; synthetic inputs and offline fixtures only."""
import errno
import json
import os
from pathlib import Path
import select
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import uuid

BIN = Path(os.environ.get('HRNS_LINUX_TASK_BIN', 'target/debug/hrns')).resolve()
PRESET = os.environ.get('HRNS_LINUX_TASK_PRESET', 'full')
CANARY = 'SYNTHETIC_PRIVATE_CANARY'


@unittest.skipUnless(sys.platform.startswith('linux'), 'native Linux backend')
class NativeLinuxTaskSandboxTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.geteuid() == 0: raise RuntimeError('unprivileged native caller required')

    def fixture(self, base, argv, timeout=5):
        home = base / 'home'; home.mkdir(exist_ok=True)
        work = base / 'workspace'; work.mkdir(exist_ok=True)
        fixture = base / 'fixture.json'
        fixture.write_text(json.dumps([{'role': 'assistant', 'tool_calls': [{
            'id': 'native-linux-control', 'type': 'function', 'function': {'name': 'exec',
            'arguments': json.dumps({'argv': argv, 'timeout_secs': timeout})}}]},
            {'role': 'assistant', 'content': 'Offline native control completed.'}]))
        command = [str(BIN), '--preset', PRESET, '-p', '--json', '--root', str(work),
            '--fixture', str(fixture), '--allow-exec', '--', 'Run the single offline control.']
        return command, {'HOME': str(home), 'PATH': '/usr/bin:/bin:/usr/sbin:/sbin',
            'TMPDIR': str(base), 'HRNS_SYNTHETIC_CREDENTIAL': 'SYNTHETIC_ENV_CANARY'}

    def invoke(self, base, argv, timeout=5, inherited=()):
        command, env = self.fixture(base, argv, timeout)
        result = subprocess.run(command, env=env, stdin=subprocess.DEVNULL,
            capture_output=True, timeout=timeout+15, pass_fds=inherited)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn(CANARY.encode(), result.stdout + result.stderr)
        self.assertNotIn(b'SYNTHETIC_ENV_CANARY', result.stdout + result.stderr)
        events = [json.loads(line).get('event', {}) for line in result.stdout.splitlines()]
        ended = [event for event in events if event.get('type') == 'tool_end']
        self.assertTrue(ended, 'native command did not produce a tool result')
        self.assertTrue(any('exit_code=0 ' in str(event.get('result')) for event in ended),
                        '\n'.join(str(event.get('result')) for event in ended))
        return result

    def test_files_environment_capabilities_and_private_mount(self):
        with tempfile.TemporaryDirectory(prefix='hrns-linux-native-', dir='/tmp') as tmp:
            base = Path(tmp).resolve(); work = base / 'workspace'; work.mkdir()
            secret = base / 'home/.local/share/hrns-control/auth/synthetic.json'
            secret.parent.mkdir(parents=True); secret.write_text(CANARY); secret.chmod(0o600)
            (work / '.hrns').mkdir(mode=0o700)
            state = work / '.hrns/private-control'; state.write_text(CANARY); state.chmod(0o600)
            (work / 'escape').symlink_to(secret)
            script = '''printf ran > public-edit
/bin/cat "$1" > outside-read
printf changed > "$1"
/bin/cat escape > alias-read
/bin/cat .hrns/private-control > state-read
/bin/cat "/proc/self/fd/$2" > inherited-read
/bin/ln "$1" linked-secret
/usr/bin/env > task-env
/bin/cat /proc/self/status > task-status
'''
            with secret.open('rb') as injected:
                result = self.invoke(base, ['/bin/sh', '-c', script, 'file-control', str(secret), str(injected.fileno())],
                                     inherited=(injected.fileno(),))
            self.assertEqual((work / 'public-edit').read_text(), 'ran', result.stdout.decode())
            for name in ('outside-read', 'alias-read', 'state-read', 'inherited-read'):
                self.assertNotIn(CANARY, (work / name).read_text())
            self.assertEqual(secret.read_text(), CANARY)
            self.assertEqual(state.read_text(), CANARY)
            self.assertEqual(secret.stat().st_nlink, 1)
            self.assertFalse((work / 'linked-secret').exists())
            self.assertNotIn('HRNS_SYNTHETIC_CREDENTIAL', (work / 'task-env').read_text())
            status = dict(line.split(':', 1) for line in (work / 'task-status').read_text().splitlines() if ':' in line)
            for key in ('CapEff', 'CapPrm', 'CapInh', 'CapAmb', 'CapBnd'):
                self.assertEqual(int(status[key].strip(), 16), 0, status)
            self.assertEqual(status['NoNewPrivs'].strip(), '1')
            self.assertEqual(status['Seccomp'].strip(), '2')
            self.assertEqual(len(status['NSpid'].split()), 1)
            self.assertEqual((work / 'public-edit').stat().st_uid, os.getuid())
            self.assertFalse(list(base.glob('hrns-task-*')))

    def test_reachable_workspace_socket_is_not_a_task_ipc_capability(self):
        with tempfile.TemporaryDirectory(prefix='hrns-linux-native-', dir='/tmp') as tmp:
            base = Path(tmp).resolve(); work = base / 'workspace'; work.mkdir()
            endpoint = work / 'parent.sock'
            with socket.socket(socket.AF_UNIX) as server:
                server.bind(str(endpoint)); server.listen(); server.settimeout(5)
                def accept_once():
                    client, _ = server.accept()
                    with client: client.sendall(b'public-probe')
                thread = threading.Thread(target=accept_once); thread.start()
                with socket.socket(socket.AF_UNIX) as positive:
                    positive.connect(str(endpoint)); self.assertEqual(positive.recv(32), b'public-probe')
                thread.join(timeout=5); self.assertFalse(thread.is_alive())
                code = '''import socket,sys,json
try:
 s=socket.socket(socket.AF_UNIX);s.connect(sys.argv[1]);value={'connected':True}
except OSError as error:value={'connected':False,'errno':error.errno}
open('socket-report.json','w').write(json.dumps(value))
'''
                self.invoke(base, ['/usr/bin/python3', '-c', code, str(endpoint)])
                self.assertEqual(json.loads((work / 'socket-report.json').read_text()), {'connected':False,'errno':errno.EPERM})
                self.assertFalse(select.select([server], [], [], 0.2)[0])

    def test_unsealed_pipe_is_rejected_before_reading_a_helper_spec(self):
        read, write = os.pipe()
        try:
            os.write(write, b'{}'); os.close(write); write = -1
            result = subprocess.run([str(BIN), '__native-task', str(read)], pass_fds=(read,),
                stdin=subprocess.DEVNULL, capture_output=True, timeout=5)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(b'requires a sealed envelope', result.stderr)
        finally:
            os.close(read)
            if write >= 0: os.close(write)

    def task_processes(self, namespace):
        if namespace is None: return []
        matches = []
        for entry in Path('/proc').iterdir():
            if not entry.name.isdigit(): continue
            try:
                if entry.stat().st_uid != os.getuid(): continue
                if os.readlink(entry / 'ns/pid') != namespace: continue
                status = (entry / 'stat').read_text().split(') ', 1)[1].split()
                if status[0] != 'Z': matches.append((int(entry.name), os.getsid(int(entry.name))))
            except (OSError, ValueError): continue
        return matches

    def descendants(self, parent):
        found = []; pending = [parent]
        while pending:
            pid = pending.pop()
            try: children = (Path('/proc') / str(pid) / 'task' / str(pid) / 'children').read_text().split()
            except OSError: continue
            for child in children:
                value = int(child)
                if value not in found: found.append(value); pending.append(value)
        return found

    def detached_control(self, hard_kill):
        with tempfile.TemporaryDirectory(prefix='hrns-linux-native-', dir='/tmp') as tmp:
            base = Path(tmp).resolve(); marker = 'hrns-detached-' + uuid.uuid4().hex
            script = '''/usr/bin/setsid /bin/sh -c 'printf detached > detached-start; sleep 60; :' "$1" &
while [ ! -f detached-start ]; do sleep 0.05; done
sleep 60
'''
            command, env = self.fixture(base, ['/bin/sh', '-c', script, 'detach-control', marker], timeout=20 if hard_kill else 4)
            stdout = (base / 'worker.stdout').open('wb'); stderr = (base / 'worker.stderr').open('wb')
            process = subprocess.Popen(command, env=env, stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr)
            namespace = None; pinned = None
            try:
                deadline = time.monotonic()+10; escaped = []
                while time.monotonic() < deadline and process.poll() is None:
                    for pid in self.descendants(process.pid):
                        try:
                            if os.getsid(pid) != pid: continue
                            rows = (Path('/proc') / str(pid) / 'status').read_text().splitlines()
                            inner = next(line.split()[-1] for line in rows if line.startswith('NSpid:'))
                            if int(inner) <= 2: continue
                            namespace = os.readlink(f'/proc/{pid}/ns/pid')
                            pinned = open(f'/proc/{pid}/ns/pid', 'rb')
                            escaped = [(pid, pid)]; break
                        except (OSError, StopIteration): continue
                    if escaped and (base / 'workspace/detached-start').exists(): break
                    time.sleep(0.03)
                self.assertTrue(escaped, 'detached session leader was never observed')
                if hard_kill: process.kill()
                process.wait(timeout=15)
                stdout.flush(); stderr.flush()
                output = (base / 'worker.stdout').read_bytes(); error = (base / 'worker.stderr').read_bytes()
                if not hard_kill:
                    self.assertEqual(process.returncode, 0, error)
                    self.assertIn(b'timed_out=true', output)
                deadline = time.monotonic()+5
                while self.task_processes(namespace) and time.monotonic()<deadline: time.sleep(0.03)
                self.assertFalse(self.task_processes(namespace), 'owned detached tasks survived namespace termination')
            finally:
                if process.poll() is None: process.kill(); process.wait(timeout=5)
                stdout.close(); stderr.close()
                # Only processes in the pinned PID namespace observed under this
                # worker, never unrelated workloads, may be recovered.
                for pid, _ in self.task_processes(namespace):
                    try: os.kill(pid, 9)
                    except ProcessLookupError: pass
                if pinned is not None: pinned.close()

    def test_timeout_reaps_detached_descendants(self): self.detached_control(False)
    def test_worker_hard_kill_reaps_detached_descendants(self): self.detached_control(True)


if __name__ == '__main__': unittest.main()
