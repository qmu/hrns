"""Offline PTY acceptance checks for Full ordinary startup; no provider calls."""
import fcntl
import hashlib
import http.server
import json
import os
from pathlib import Path
import pty
import re
import select
import shlex
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import termios
import time
import threading
import unicodedata
import unittest

ROOT = Path(__file__).resolve().parents[2]
BIN = Path(os.environ.get("HRNS_TUI_BIN", ROOT / "target/debug/hrns"))
_checked_full_binaries = set()


def argv_command(argv):
    """Core exec takes one shell command string run by /bin/sh -c; convert a former argv list."""
    argv = [str(part) for part in argv]
    if len(argv) == 3 and argv[0] in ("/bin/sh", "sh") and argv[1] == "-c":
        return {"command": argv[2]}
    return {"command": shlex.join(argv)}


def require_full_binary(binary, root, home):
    binary = Path(binary).resolve()
    stat = binary.stat()
    identity = (str(binary), stat.st_mtime_ns, stat.st_size)
    if identity in _checked_full_binaries:
        return
    result = subprocess.run([str(binary), '--preset', 'full', '--list-tools',
                             '--root', str(root)], capture_output=True, timeout=15,
                            env={'PATH': '', 'HOME': str(home), 'TMPDIR': str(root.parent)})
    if result.returncode != 0:
        reason = result.stderr.decode(errors='replace')[:300].strip()
        raise RuntimeError(f'{binary} is not a usable Full TUI test binary; '
                           f'build with cargo build --features full --bin hrns: {reason}')
    _checked_full_binaries.add(identity)


def stop_test_daemon(pid):
    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        state = subprocess.run(['ps', '-p', str(pid), '-o', 'stat='],
                               capture_output=True, text=True, check=False)
        if state.returncode == 1 or state.stdout.strip().startswith('Z'):
            return
        state.check_returncode()
        time.sleep(0.05)
    raise AssertionError(f'test daemon {pid} did not stop before workspace cleanup')


class Terminal:
    def __init__(self, root, fixture, extra_args=(), *, binary=None, home=None, path="", temp_dir=None,
                 ignore_hup=False, extra_env=None, access="hermetic", default_session="main", extensions=None, queue=False):
        require_full_binary(binary or BIN, root, home or root.parent)
        self.root = str(root.resolve())
        self.invocation_root = str(root)
        self.default_queue = (Path(home or root.parent).resolve() / '.hrns' / 'queues' /
                              hashlib.sha256(str(root.resolve()).encode()).hexdigest())
        # Child commands may not create files outside the workspace (72dc679 and
        # later confinement). Expose existing toolchain homes read-only by link so
        # rustup-managed cargo can run from the synthetic HOME.
        if path and home is None:
            for name in ('.rustup', '.cargo'):
                source, link = Path.home() / name, root.parent / name
                if source.is_dir() and not os.path.lexists(link):
                    os.symlink(source, link)
        self.master, self.slave = pty.openpty()
        fcntl.ioctl(self.slave, termios.TIOCSWINSZ, struct.pack("HHHH", 28, 100, 0, 0))
        self.before = termios.tcgetattr(self.slave)
        self.data = b""

        # Establish a controlling terminal after exec, avoiding Python preexec_fn
        # (which can deadlock after fork on macOS).
        self.restored = root.parent / "terminal-restored.json"
        launcher = (
            "import os,sys,subprocess,termios,json,signal; os.login_tty(int(sys.argv[1])); "
            "signal.signal(signal.SIGHUP,signal.SIG_IGN) if sys.argv[3]=='1' else None; "
            "before=termios.tcgetattr(0); code=subprocess.call(sys.argv[4:]); "
            "open(sys.argv[2],'w').write(json.dumps(termios.tcgetattr(0)==before)); sys.exit(code)"
        )
        args = [str(binary or BIN), "--root", str(root), "--access", access]
        if fixture is not None:
            args += ["--fixture", str(fixture)]
        if extensions:
            args += ["--extensions", extensions]
        args += list(extra_args)
        if queue:
            # Core has no implicit TUI queue; name the former default location explicitly.
            for directory in (self.default_queue.parent.parent, self.default_queue.parent, self.default_queue):
                directory.mkdir(mode=0o700, exist_ok=True)
            args += ["--queue", str(self.default_queue)]
        # These tests read the session log by name; a fresh TUI otherwise names it by time.
        if default_session is not None and "--session" not in args and "--resume" not in args and "--continue" not in args:
            args += ["--session", default_session]
        self.workspace_state = Path(self.root) / ".hrns"
        self.journal_offsets = {p:p.stat().st_size for p in self.workspace_state.glob("*.jsonl")}
        self.turn_events = []
        self.process = subprocess.Popen([sys.executable, "-c", launcher, str(self.slave),
            str(self.restored), '1' if ignore_hup else '0', *args],
            pass_fds=(self.slave,), stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            env={"TERM": "xterm-256color", "PATH": path, "HOME": str(home or root.parent),
                 "TMPDIR": str(temp_dir or root.parent), **(extra_env or {})})

    def wait(self, text, start=0, seconds=10):
        target = text.encode()
        deadline = time.monotonic() + seconds
        # The header no longer names routine states, so read them from the key hint.
        if text in ('終了 0', '待機', '実行中'):
            return self.wait_state(text, start, deadline)
        # Styling escapes can fall inside rendered text; match what the user sees.
        while target not in re.sub(rb"\x1b\[[0-9;?]*[ -/]*[@-~]", b"", self.data[start:]):
            if time.monotonic() >= deadline:
                raise AssertionError(f"missing {text}: {self.data[-1500:]!r}")
            if select.select([self.master], [], [], 0.1)[0]:
                self.data += os.read(self.master, 65536)
        return len(self.data)

    def read_turn_events(self):
        for path in self.workspace_state.glob("*.jsonl"):
            if path.name in ("witness.jsonl", "receipts.jsonl"):
                continue
            offset = self.journal_offsets.get(path, 0)
            try:
                with path.open("rb") as stream:
                    stream.seek(offset if path.stat().st_size >= offset else 0)
                    for line in stream:
                        if not line.endswith(b"\n"):
                            break
                        self.journal_offsets[path] = stream.tell()
                        try:
                            event = json.loads(line)
                        except (ValueError, UnicodeDecodeError):
                            continue
                        if event.get("type") in ("run_start", "done", "queue_yield", "tui_worker_exit"):
                            self.turn_events.append((len(self.data), event))
            except FileNotFoundError:
                continue

    def wait_state(self, state, start, deadline):
        # Use durable turn events; wording, spinner styles and status-line plugins can change.
        while True:
            self.read_turn_events()
            events = [e for mark,e in self.turn_events if mark >= start]
            latest = events[-1] if events else {}
            kind = latest.get("type")
            ready = b"\x1b[?25h" in self.data
            if state == "実行中":
                done = any(e.get("type") == "run_start" for e in events)
            elif state == "待機":
                done = ready and kind != "run_start"
            else:
                if kind == "tui_worker_exit" and latest.get("exit_code") != 0:
                    raise AssertionError(f"worker exited unsuccessfully: {latest.get('exit_code')}")
                done = kind in ("done", "queue_yield") and latest.get("status") not in ("failed", "blocked")
                if done:
                    self.settle(0.12)
            if done:
                return len(self.data)
            if time.monotonic() >= deadline:
                raise AssertionError(f"missing {state}: {self.data[-1500:]!r}")
            if select.select([self.master], [], [], 0.1)[0]:
                self.data += os.read(self.master, 65536)

    def screen(self):
        """The conversation column as currently painted; frames only repaint changed rows."""
        grid = [[' '] * 100 for _ in range(28)]; row = column = 0
        for token in re.finditer(r'\x1b\[([0-9;?]*)([ -/]*[@-~])|([\r\n])|([^\x1b\r\n])',
                                 self.data.decode(errors='replace')):
            if token.group(2) == 'H':
                position = (token.group(1) or '1;1').split(';')
                row, column = int(position[0] or 1) - 1, int(position[1] if len(position) > 1 else 1) - 1
            elif token.group(2) == 'J' and token.group(1) in ('2', '3'):
                grid = [[' '] * 100 for _ in range(28)]
            elif token.group(3): column = 0
            elif token.group(4):
                wide = unicodedata.east_asian_width(token.group(4)) in 'WF'
                if row < 28 and column < 100:
                    grid[row][column] = token.group(4)
                    if wide and column + 1 < 100: grid[row][column + 1] = ''
                column += 2 if wide else 1
        rows = []
        for cells in grid:
            sidebar = next((i for i in range(99, 59, -1) if cells[i] == '│'), None)
            rows.append(''.join(cells[:sidebar]).rstrip())
        return '\n'.join(rows)

    def settle(self, seconds=0.3):
        """Read for a moment so screen() is not taken in the middle of a frame."""
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if select.select([self.master], [], [], 0.05)[0]:
                self.data += os.read(self.master, 65536)

    def wait_wrapped(self, text, seconds=10):
        """Wait for text on screen even when the conversation column wraps it."""
        target = re.sub(r'\s', '', text)
        deadline = time.monotonic() + seconds
        while target not in re.sub(r'[\s▏]', '', self.screen()):
            if time.monotonic() >= deadline:
                raise AssertionError(f"missing {text} on screen:\n{self.screen()}")
            if select.select([self.master], [], [], 0.1)[0]:
                self.data += os.read(self.master, 65536)

    def send(self, text):
        if text.endswith("\r"):
            self.read_turn_events()
            self.turn_events.clear()
        data = text.encode()
        sent = 0
        deadline = time.monotonic() + 30
        flags = fcntl.fcntl(self.master, fcntl.F_GETFL)
        fcntl.fcntl(self.master, fcntl.F_SETFL, flags | os.O_NONBLOCK)
        try:
            while sent < len(data):
                if time.monotonic() >= deadline:
                    raise AssertionError(f"terminal input stalled after {sent}/{len(data)} bytes")
                readable, writable, _ = select.select([self.master], [self.master], [], 0.1)
                if readable:
                    try:
                        self.data += os.read(self.master, 65536)
                    except BlockingIOError:
                        pass
                if writable:
                    try:
                        sent += os.write(self.master, data[sent:sent + 128])
                    except BlockingIOError:
                        pass
        finally:
            fcntl.fcntl(self.master, fcntl.F_SETFL, flags)

    def finish(self):
        deadline = time.monotonic() + 8
        while self.process.poll() is None:
            if time.monotonic() >= deadline:
                raise AssertionError(f"terminal did not exit: {self.data[-1500:]!r}")
            if select.select([self.master], [], [], 0.05)[0]:
                self.data += os.read(self.master, 65536)
        return self.process.returncode

    def close(self):
        if self.process.poll() is None:
            try:
                self.send("\x1b\x15/quit\r")
                self.finish()
            except (OSError, AssertionError):
                try: os.killpg(self.process.pid, signal.SIGTERM)
                except OSError: pass
        # Closing the PTY first releases a child blocked during terminal teardown
        # even if a failed assertion left unread terminal output.
        os.close(self.master)
        os.close(self.slave)
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                try: os.killpg(self.process.pid, signal.SIGKILL)
                except OSError: self.process.kill()
                self.process.wait(timeout=8)
        # The Python launcher can exit before its hrns child. Reap only the
        # process group and workspace created by this Terminal instance.
        processes = subprocess.check_output(['ps', '-axo', 'pid=,pgid=,command='], text=True)
        for line in processes.splitlines():
            fields = line.strip().split(maxsplit=2)
            if len(fields) != 3: continue
            pid, group, command = fields
            if group == str(self.process.pid) and any(f'--root {path}' in command
                    for path in (self.root,self.invocation_root)) \
                    and ('target/debug/hrns' in command or 'target/release/hrns' in command):
                try: os.kill(int(pid), signal.SIGKILL)
                except ProcessLookupError: pass
        # Every test HOME is private. Clean up only that test's default parent;
        # explicit queue lifecycle tests manage their selected daemon themselves.
        if self.default_queue.exists():
            processes = subprocess.check_output(['ps', '-axo', 'pid=,command='], text=True)
            for line in processes.splitlines():
                if f'--daemon {self.default_queue}' in line and 'hrns' in line:
                    stop_test_daemon(int(line.strip().split(None, 1)[0]))
