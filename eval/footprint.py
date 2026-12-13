"""Footprint of each installed harness, with no model call.

For hrns, Codex, Claude Code, opencode and the Pi harness: version, executable size, wall time of
`--version`, and the peak resident memory of the process tree while the interactive UI sits idle in a
pseudo-terminal for a few seconds in an empty scratch directory. A harness that is not installed is
recorded as missing, never skipped silently.

    python3 eval/footprint.py --out FILE [--hrns PATH] [--idle-seconds 6]
"""
import argparse, json, os, pty, select, shutil, signal, subprocess, tempfile, time
from pathlib import Path

HARNESSES = {
    'hrns': ['hrns'],
    'codex': ['codex'],
    'claude': ['claude'],
    'opencode': ['opencode'],
    'pi': ['pi'],
}


def tree_rss_kb(root):
    table = subprocess.run(['ps', '-axo', 'pid=,ppid=,rss='], capture_output=True, text=True).stdout
    kids, rss = {}, {}
    for line in table.splitlines():
        pid, ppid, kb = (int(x) for x in line.split())
        kids.setdefault(ppid, []).append(pid)
        rss[pid] = kb
    total, stack = 0, [root]
    while stack:
        pid = stack.pop()
        total += rss.get(pid, 0)
        stack.extend(kids.get(pid, []))
    return total


def measure(name, exe, idle_seconds):
    real = os.path.realpath(exe)
    row = dict(path=exe, size_bytes=os.path.getsize(real))
    with open(real, 'rb') as stream:
        if stream.read(2) == b'#!':
            # A launcher script: count the installation it starts instead.
            install = Path(real).parent.parent
            row['launcher_script'] = True
            row['size_bytes'] = sum(p.lstat().st_size for p in install.rglob('*') if p.is_file() and not p.is_symlink())
    walls = []
    for _ in range(3):  # the first call may include a one-time update check; keep every sample
        start = time.monotonic()
        out = subprocess.run([exe, '--version'], capture_output=True, text=True, timeout=60)
        walls.append(round(time.monotonic() - start, 3))
    row['version_wall_s_samples'] = walls
    row['version_wall_s'] = sorted(walls)[1]
    row['version'] = (out.stdout or out.stderr).strip().splitlines()[0] if (out.stdout or out.stderr).strip() else ''
    with tempfile.TemporaryDirectory(prefix=f'footprint-{name}-') as work:
        subprocess.run(['git', 'init', '-q'], cwd=work)
        primary, secondary = pty.openpty()
        env = dict(os.environ, TERM='xterm-256color', COLUMNS='120', LINES='40')
        process = subprocess.Popen([exe], cwd=work, stdin=secondary, stdout=secondary, stderr=secondary,
                                   env=env, start_new_session=True)
        os.close(secondary)
        peak, deadline = 0, time.monotonic() + idle_seconds
        while time.monotonic() < deadline and process.poll() is None:
            try:
                if select.select([primary], [], [], 0)[0]:
                    os.read(primary, 65536)
            except OSError:
                pass
            peak = max(peak, tree_rss_kb(process.pid))
            time.sleep(0.2)
        row['idle_exited_early'] = process.poll() is not None
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait()
        os.close(primary)
    row['idle_peak_rss_kb'] = peak
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--hrns', help='hrns executable to measure (default: the one on PATH)')
    parser.add_argument('--idle-seconds', type=float, default=6)
    args = parser.parse_args()
    report = dict(kind='footprint_v1', measured_at=time.strftime('%Y-%m-%dT%H:%M:%S%z'), idle_seconds=args.idle_seconds,
                  harnesses={})
    for name, (binary,) in HARNESSES.items():
        exe = args.hrns if name == 'hrns' and args.hrns else shutil.which(binary)
        if not exe:
            report['harnesses'][name] = dict(missing=True)
            continue
        try:
            report['harnesses'][name] = measure(name, os.path.abspath(exe), args.idle_seconds)
        except (OSError, subprocess.SubprocessError) as error:
            report['harnesses'][name] = dict(path=exe, error=f'{type(error).__name__}: {error}')
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=1) + '\n')
    for name, row in report['harnesses'].items():
        print(name, {k: row.get(k) for k in ('version', 'size_bytes', 'version_wall_s', 'idle_peak_rss_kb', 'missing', 'error')})


if __name__ == '__main__':
    main()
