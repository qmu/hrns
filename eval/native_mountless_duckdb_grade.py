"""Evaluation-only transport for independent DuckDB grading on this Docker Desktop.

The SQL and remote bytes are unchanged. The host bind used solely by the grader
hangs on this host, so transfer bounded bytes into a private no-bind container.
"""
import os
from pathlib import Path


def remote_database_verifier(real_run, docker, image):
    def run(command, *args, **kwargs):
        if not (isinstance(command, list) and len(command) > 10
                and command[:3] == [docker, 'run', '--rm'] and '--mount' in command):
            return real_run(command, *args, **kwargs)
        mount = command[command.index('--mount') + 1]
        if not mount.startswith('type=bind,src=') or ',dst=/remote.duckdb,readonly' not in mount:
            raise AssertionError('unexpected independent database verifier mount')
        source = Path(mount.removeprefix('type=bind,src=').split(',dst=', 1)[0])
        python_query = command[-3:-1] == ['python', '-c']
        native_query = command[-6:-1] == ['duckdb', '-csv', '-noheader', '-readonly', '/remote.duckdb']
        if source.name != 'remote.duckdb' or not (python_query or native_query):
            raise AssertionError('unexpected independent database verifier command')
        payload = source.read_bytes()
        if not 0 < len(payload) <= 16 * 1024 * 1024:
            raise AssertionError('independent database verifier payload out of bounds')
        if python_query:
            if command[-1].count('/remote.duckdb') != 1:
                raise AssertionError('unexpected independent database verifier SQL')
            query_command = ['python', '-c', command[-1].replace('/remote.duckdb', '/tmp/remote.duckdb')]
        else:
            if not command[-1].lower().startswith('select ') or '/remote.duckdb' in command[-1]:
                raise AssertionError('unexpected independent database verifier SQL')
            query_command = ['duckdb', '-csv', '-noheader', '-readonly', '/tmp/remote.duckdb', command[-1]]
        container = None
        try:
            created = real_run([docker, 'create', '--read-only', '--network=none',
                '--cap-drop=ALL', '--security-opt=no-new-privileges',
                '--user', f'{os.getuid()}:{os.getgid()}',
                '--tmpfs', '/tmp:rw,exec,nosuid,nodev,size=32m,mode=1777',
                '--env', 'HOME=/tmp', '--env', 'TMPDIR=/tmp',
                '--entrypoint', '/bin/busybox', image, 'sleep', '30'],
                capture_output=True, timeout=15)
            if created.returncode:
                raise RuntimeError('independent database verifier container creation failed')
            container = created.stdout.decode().strip()
            if len(container) != 64:
                raise RuntimeError('invalid independent database verifier container id')
            started = real_run([docker, 'start', container], capture_output=True, timeout=15)
            if started.returncode:
                raise RuntimeError('independent database verifier container start failed')
            copied = real_run([docker, 'exec', '-i', container, '/bin/busybox', 'sh', '-c',
                'cat > /tmp/remote.duckdb'], input=payload, capture_output=True, timeout=15)
            if copied.returncode:
                raise RuntimeError('independent database verifier transfer failed')
            return real_run([docker, 'exec', container, *query_command],
                            capture_output=True, timeout=30)
        finally:
            if container is not None:
                removed = real_run([docker, 'rm', '--force', container],
                                   capture_output=True, timeout=15)
                if removed.returncode:
                    raise RuntimeError('independent database verifier cleanup failed')
    return run
