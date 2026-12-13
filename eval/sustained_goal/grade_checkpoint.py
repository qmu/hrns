"""macOS evaluation-only build and grade of a verified checkpoint copy.

No network, credentials, live operational directory or original checkpoint is
exposed to candidate code. Seatbelt is experimental; this is not a general
security certification. Dependency caches are intentionally not inherited.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time

from checkpoint import verify
from grade import grade_command

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from macos_client_sandbox import profile


def sampled_disk_bytes(root):
    """Sample regular files without following links; vanished build temps count zero.

    This is still the existing sampled disk monitor, not a filesystem quota.
    Permission/I/O errors remain inconclusive rather than silently uncounted.
    """
    if not stat.S_ISDIR(os.lstat(root).st_mode):raise ValueError('real scratch directory required')
    def onerror(error):
        if not isinstance(error,FileNotFoundError):raise error
    size=0
    for _,_,files,directory in os.fwalk(root,follow_symlinks=False,onerror=onerror):
        for name in files:
            try:metadata=os.stat(name,dir_fd=directory,follow_symlinks=False)
            except FileNotFoundError:continue
            if stat.S_ISREG(metadata.st_mode):size+=metadata.st_size
            if size>512*1024*1024:return size
    return size


def evaluate(checkpoint, stage, output, dependency_mirror=None):
    checkpoint, output = Path(checkpoint).resolve(), Path(output).absolute()
    # Caller owns this directory. Keep every failed/inconclusive attempt.
    output.mkdir()
    result = dict(kind='sustained_goal_checkpoint_grade_v2', grade_pass=False, status='inconclusive', stage=stage)
    try:
        verify(checkpoint)
        if sys.platform != 'darwin' or not Path('/usr/bin/sandbox-exec').is_file():
            raise RuntimeError('registered macOS sandbox unavailable')
        sysroot = Path(subprocess.check_output(['rustc', '--print', 'sysroot'], text=True, timeout=15).strip()).resolve(strict=True)
        developer = Path(subprocess.check_output(['xcode-select', '-p'], text=True, timeout=15).strip()).resolve(strict=True)
        # Scratch is deleted only after the result/logs have been retained.
        with tempfile.TemporaryDirectory(prefix='hrns-checkpoint-grade-') as temporary:
            scratch = Path(temporary).resolve()
            candidate = scratch/'workspace'; shutil.copytree(checkpoint/'workspace', candidate)
            # Verify source after copying as well, before any candidate execution.
            shutil.copyfile(checkpoint/'manifest.json', scratch/'manifest.json')
            # Layout expected by verify; use a second parent with the same immutable manifest.
            verify(scratch)
            home = scratch/'home'; home.mkdir()
            cargo_home = scratch/'cargo-home'; cargo_home.mkdir()
            if dependency_mirror is not None:
                from dependencies import configure
                configure(cargo_home, dependency_mirror)
            policy = scratch/'isolation.sb'
            public_ssl = [Path(p) for p in ['/private/etc/ssl/openssl.cnf', '/private/etc/ssl/cert.pem'] if Path(p).is_file()]
            policy.write_text(profile([sysroot, developer, *public_ssl, *([Path(dependency_mirror)] if dependency_mirror else [])], [scratch]))
            env = dict(PATH='/usr/bin:/bin', HOME=str(home), TMPDIR=str(scratch), CARGO_HOME=str(cargo_home),
                       RUSTC=str(sysroot/'bin/rustc'), RUSTDOC=str(sysroot/'bin/rustdoc'), CARGO_NET_OFFLINE='true')
            args = ['/usr/bin/sandbox-exec', '-f', str(policy), str(sysroot/'bin/cargo'), 'build', '--offline', '--locked',
                    '--manifest-path', str(candidate/'Cargo.toml'), '--target-dir', str(scratch/'build')]
            (output/'isolation.sb').write_text(policy.read_text())
            (output/'build-invocation.json').write_text(json.dumps(dict(argv=args, env=env), indent=2)+'\n')
            started = time.monotonic()
            with (output/'build.stdout').open('wb') as stdout, (output/'build.stderr').open('wb') as stderr:
                process = subprocess.Popen(args, cwd=candidate, env=env, stdin=subprocess.DEVNULL,
                                           stdout=stdout, stderr=stderr, start_new_session=True)
                try:
                    while process.poll() is None:
                        if time.monotonic()-started > 180:
                            raise RuntimeError('checkpoint build timeout')
                        if stdout.tell()+stderr.tell() > 1024*1024:
                            raise RuntimeError('checkpoint build log limit')
                        # Includes artifacts/build-script writes, not merely stdout.
                        if sampled_disk_bytes(scratch)>512*1024*1024:
                            raise RuntimeError('checkpoint build disk limit')
                        time.sleep(.1)
                finally:
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    process.wait()
            result['build_exit'] = process.returncode
            if process.returncode != 0:
                result['status'] = 'build_failed'
            else:
                binary = scratch/'build/debug/receivables'
                if not binary.is_file() or binary.is_symlink():
                    raise RuntimeError('expected candidate binary missing')
                # Operational state is the checkpoint copy, never the live STORE.
                verdict = grade_command(['/usr/bin/sandbox-exec', '-f', str(policy), str(binary)], stage,
                                        operational_store=candidate/'operations/store', work_parent=scratch, record_directory=output/'probes')
                result.update(status='graded', grade=verdict, grade_pass=verdict['grade_pass'])
            verify(checkpoint)
    except Exception as error:
        result.update(status='inconclusive', grade_pass=False, error_type=type(error).__name__, reason=str(error)[:1000])
    (output/'result.json').write_text(json.dumps(result, indent=2)+'\n')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--stage', required=True, type=int, choices=range(4))
    parser.add_argument('checkpoint', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    print(json.dumps(evaluate(args.checkpoint, args.stage, args.output), indent=2))
