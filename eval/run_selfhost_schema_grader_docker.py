"""Run the public process grader with no parent credentials or writable candidate mount."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import uuid


FILES = ('selfhost_schema_grader_container.py', 'grade_selfhost_unknown_action_schema.py',
         'test_native_secret_broker.py', 'test_native_web.py', 'probe_selfhost_grader_identity.py')


def digest(path):
    result = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(65536), b''):
            result.update(chunk)
    return result.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', required=True, type=Path)
    parser.add_argument('--image', required=True)
    parser.add_argument('--source-commit', required=True)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('output exists')
    if not args.image.startswith('sha256:') or len(args.image) != 71 or any(
            character not in '0123456789abcdef' for character in args.image[7:]):
        parser.error('pinned image SHA required')
    if len(args.source_commit) != 40 or any(character not in '0123456789abcdef' for character in args.source_commit):
        parser.error('full source commit required')
    binary = args.binary.resolve(strict=True)
    if not binary.is_file() or binary.stat().st_mode & 0o111 == 0:
        parser.error('executable candidate binary required')
    directory = Path(__file__).resolve().parent
    files = [directory / name for name in FILES]
    docker = Path(shutil.which('docker')).resolve(strict=True)
    name = 'hrns-schema-grader-'+uuid.uuid4().hex[:16]
    command = [str(docker), 'run', '--rm', '--name', name, '--network', 'none', '--read-only',
        '--cap-drop', 'ALL', '--cap-add', 'CHOWN', '--cap-add', 'DAC_OVERRIDE',
        '--cap-add', 'SETUID', '--cap-add', 'SETGID', '--security-opt', 'no-new-privileges',
        '--pids-limit', '128', '--memory', '256m', '--memory-swap', '256m', '--cpus', '1',
        '--tmpfs', '/tmp:rw,nosuid,nodev,noexec,size=64m',
        '--env', 'PYTHONDONTWRITEBYTECODE=1',
        '--mount', 'type=bind,src='+str(binary)+',dst=/candidate/hrns,readonly']
    for path in files:
        if ',' in str(path) or ',' in str(binary):
            parser.error('Docker mount paths cannot contain commas')
        command.extend(['--mount', 'type=bind,src='+str(path)+',dst=/grader/'+path.name+',readonly'])
    command.extend([args.image, 'python3', '/grader/selfhost_schema_grader_container.py', args.source_commit])
    report = dict(kind='isolated_public_schema_grade_v1', image=args.image, container=name,
        source_commit=args.source_commit, binary_sha256=digest(binary),
        docker_sha256=digest(docker), runner_sha256=digest(Path(__file__).resolve()),
        trusted_files={path.name:digest(path) for path in files},
        resources=dict(wall_seconds=120,memory_mib=256,pids=128,cpus=1,tmpfs_mib=64), passed=False)
    try:
        run = subprocess.run(command, capture_output=True, timeout=120)
        report['container_exit'] = run.returncode
        if len(run.stdout) > 65536:
            raise ValueError('container output exceeds report bound')
        report['stderr'] = run.stderr.decode(errors='replace')[-2000:]
        if run.returncode == 0:
            report['result'] = json.loads(run.stdout)
            report['binary_unchanged'] = digest(binary) == report['binary_sha256'] == report['result']['grade']['binary_sha256']
            report['passed'] = report['result']['identity_control']['passed'] and report['result']['grade']['passed'] and report['binary_unchanged']
    except (subprocess.TimeoutExpired, ValueError, KeyError, TypeError) as error:
        report['error'] = type(error).__name__+': '+str(error)[:500]
    finally:
        try:
            cleanup = subprocess.run([str(docker), 'rm', '-f', name], capture_output=True, timeout=20)
            report['cleanup_confirmed'] = cleanup.returncode == 0 or b'No such container' in cleanup.stderr
        except (subprocess.TimeoutExpired, OSError) as error:
            report['cleanup_confirmed'] = False
            report['cleanup_error'] = type(error).__name__+': '+str(error)[:500]
        report['passed'] &= report['cleanup_confirmed']
        with args.output.open('x') as stream:
            json.dump(report, stream, indent=2)
            stream.write('\n')
    print(json.dumps(dict(passed=report['passed'],cleanup_confirmed=report['cleanup_confirmed'])))


if __name__ == '__main__':
    main()
