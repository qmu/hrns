"""Run the unchanged offline research controls on Pi; Python stays in this parent.

Only synthetic payloads and the immutable binary are transferred. No real model,
credentials, package/service changes, or cross-host daemon takeover are involved.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import shlex
import subprocess
import tarfile
import time
import unittest

import test_native_research_token_scope as controls

ROOT = Path(__file__).resolve().parents[1]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build-report', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--host', default='rpi-zero2-01', choices=['rpi-zero2-01'])
    args = parser.parse_args()
    if args.output.exists():
        parser.error('output exists')
    build = json.loads(args.build_report.read_text())
    binary = Path(build['binary'])
    if not build['passed'] or build['configuration'] != 'full' or sha(binary.read_bytes()) != build['binary_sha256']:
        parser.error('successful immutable Full build required')
    hashes = {}
    for name in ['eval/test_native_research_token_scope.py', 'eval/test_native_decision_authority.py']:
        committed = subprocess.check_output(['git', 'show', build['source_commit'] + ':' + name], cwd=ROOT)
        if committed != (ROOT / name).read_bytes():
            parser.error('control differs from committed source: ' + name)
        hashes[name] = sha(committed)
    ssh_options = ['-o', 'BatchMode=yes', '-o', 'ConnectTimeout=8', '-o', 'ForwardAgent=no',
                   '-o', 'ClearAllForwardings=yes', '-o', 'RequestTTY=no',
                   '-o', 'ServerAliveInterval=10', '-o', 'ServerAliveCountMax=2']
    ssh = ['ssh', *ssh_options, args.host]
    def remote(command, data=None, timeout=20):
        return subprocess.run([*ssh, command], input=data, capture_output=True, timeout=timeout)
    report = dict(kind='native_research_pi_development_v1', source_commit=build['source_commit'],
                  binary_sha256=build['binary_sha256'], control_sha256=hashes,
                  driver_sha256=sha(Path(__file__).read_bytes()), host=args.host,
                  model_inference=False, credentials_transferred=False,
                  product_python_runtime=False, attempts_per_condition=1, runs=[], cleanup_confirmed=False)
    owned = None
    started = time.monotonic()
    try:
        created = remote('mktemp -d /var/tmp/hrns-research-native-XXXXXXXX')
        created.check_returncode()
        owned = created.stdout.decode().strip()
        if not re.fullmatch(r'/var/tmp/hrns-research-native-[A-Za-z0-9]+', owned):
            raise RuntimeError('unexpected owned directory')
        report['remote_directory'] = owned
        subprocess.run(['scp', '-q', *ssh_options, str(binary), args.host + ':' + owned + '/hrns'],
                       capture_output=True, timeout=180, check=True)
        identity = remote('sha256sum ' + shlex.quote(owned + '/hrns'))
        identity.check_returncode()
        if identity.stdout.decode().split()[0] != build['binary_sha256']:
            raise RuntimeError('remote binary identity differs')
        permissions = remote('chmod 500 ' + shlex.quote(owned + '/hrns'))
        permissions.check_returncode()
        class PiResearchControls(controls.NativeResearchTokenScopeTests):
            def invoke(self, source, config, responses, extra=()):
                case = owned + '/case-' + str(len(report['runs']))
                root = case + '/workspace'
                payload = io.BytesIO()
                files = {'config.json': json.dumps(config).encode(), 'fixture.json': json.dumps(responses).encode(),
                         'plugin.lua': source.encode(), 'workspace/input.txt': (self.root / 'input.txt').read_bytes()}
                with tarfile.open(fileobj=payload, mode='w') as archive:
                    for name, data in files.items():
                        member = tarfile.TarInfo(name); member.size = len(data); member.mode = 0o600
                        archive.addfile(member, io.BytesIO(data))
                created = remote('mkdir -m 700 ' + shlex.quote(case))
                created.check_returncode()
                extracted = remote('tar -C ' + shlex.quote(case) + ' -xf -', payload.getvalue())
                extracted.check_returncode()
                command = ['/usr/bin/timeout', '--signal=TERM', '--kill-after=3', '45', '/usr/bin/nice', '-n', '10',
                           'env', '-i', 'PATH=', 'HOME=' + case, 'TMPDIR=' + case, owned + '/hrns',
                           '--root', root, '--preset', 'minimum', '--config', case + '/config.json',
                           '--plugin', case + '/plugin.lua', '--fixture', case + '/fixture.json', *extra]
                result = remote(shlex.join(command), timeout=60)
                logs = remote('tar -C ' + shlex.quote(root) + ' -cf - .hrns')
                record = dict(condition=self._testMethodName, returncode=result.returncode,
                              stdout=result.stdout.decode(errors='replace'), stderr=result.stderr.decode(errors='replace'),
                              payload_sha256={name: sha(data) for name, data in files.items()},
                              event_archive_sha256=sha(logs.stdout), event_archive_returncode=logs.returncode)
                report['runs'].append(record)
                if logs.returncode == 0:
                    with tarfile.open(fileobj=io.BytesIO(logs.stdout), mode='r:') as archive:
                        archive.extractall(self.root, filter='data')
                    record['events'] = {path.name: [json.loads(line) for line in path.read_text().splitlines()]
                                        for path in sorted((self.root / '.hrns').glob('*.jsonl'))}
                return result
        log = io.StringIO()
        outcome = unittest.TextTestRunner(stream=log, verbosity=2).run(
            unittest.defaultTestLoader.loadTestsFromTestCase(PiResearchControls))
        report.update(passed=outcome.wasSuccessful(), tests_run=outcome.testsRun,
                      failures=len(outcome.failures), errors=len(outcome.errors), unittest_log=log.getvalue())
    except Exception as error:
        report.update(passed=False, error=str(error))
    finally:
        if owned and re.fullmatch(r'/var/tmp/hrns-research-native-[A-Za-z0-9]+', owned):
            try:
                cleaned = remote('rm -rf -- ' + shlex.quote(owned))
                checked = remote('test ! -e ' + shlex.quote(owned))
                report['cleanup_confirmed'] = cleaned.returncode == 0 and checked.returncode == 0
            except Exception as error:
                report['cleanup_error'] = str(error)
        report['elapsed_seconds'] = round(time.monotonic() - started, 3)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open('x') as stream:
            json.dump(report, stream, indent=2); stream.write('\n')
    print(json.dumps({key: report.get(key) for key in ['passed', 'tests_run', 'failures', 'errors', 'error',
                                                     'cleanup_confirmed', 'elapsed_seconds']}))
    return 0 if report.get('passed') and report['cleanup_confirmed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
