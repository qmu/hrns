"""Independent, public process grader for a new journal-schema calibration task.
No model inference. Frozen grader runs outside the candidate checkout.
"""
import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import test_native_secret_broker as controls
from test_native_web import call


def grade(binary, candidate_uid=None):
    if candidate_uid is not None and (sys.platform != 'linux' or os.geteuid() != 0
                                      or type(candidate_uid) is not int or not 10000 <= candidate_uid <= 59000):
        raise ValueError('candidate identity separation requires a Linux root grader and base uid 10000..59000')
    controls.NativeSecretTests.setUpClass()
    try:
        return grade_cases(binary, candidate_uid)
    finally:
        controls.NativeSecretTests.tearDownClass()


def grade_cases(binary, candidate_uid=None):
    controls.BIN = binary.resolve()
    valid = dict(sequence=1, action='portal', method='POST', phase=None,
                 outcome='unknown', automatic_replay=False)
    cases = [('valid_null_phase', valid, True),
             ('valid_refresh_phase', dict(valid, phase='oauth_refresh'), True),
             ('extra_field', dict(valid, undeclared='data'), False),
             ('object_phase', dict(valid, phase={'unexpected': 'data'}), False),
             ('number_phase', dict(valid, phase=7), False),
             ('unknown_phase', dict(valid, phase='automatic_replay'), False),
             ('missing_phase', {key: value for key, value in valid.items() if key != 'phase'}, False)]
    results = []
    for index, (name, row, accepted) in enumerate(cases):
        fixture = controls.NativeSecretTests()
        try:
            fixture.setUp()
            private = fixture.root / '.hrns'
            private.mkdir(mode=0o700, exist_ok=True)
            journal = private / 'native-actions.record'
            record = dict(version=1, sequence=1, journal_id='a'*32,
                          unknown_operations=[copy.deepcopy(row)])
            raw = json.dumps(record).encode()
            journal.write_bytes(raw)
            journal.chmod(0o600)
            identity = {}
            if candidate_uid is not None:
                # Only synthetic per-case inputs and certificates are delegated.
                # The grader and its output directory remain root-owned. Use
                # Popen's native identity options, not preexec_fn in a threaded fixture.
                certificates = fixture.base / 'certificates'
                certificates.mkdir(mode=0o700)
                for filename in ('ca.pem', 'client-bundle.pem'):
                    shutil.copyfile(fixture.cert_dir / filename, certificates / filename)
                    (certificates / filename).chmod(0o600)
                fixture.policy['secrets']['certificate']['file'] = str(certificates / 'client-bundle.pem')
                for action in fixture.policy['actions'].values():
                    action['ca'] = str(certificates / 'ca.pem')
                fixture.policy_path.write_text(json.dumps(fixture.policy))
                identity = dict(user=candidate_uid+index, group=candidate_uid+index, extra_groups=[])
            command = fixture.command([call('broker_actions', {}),
                {'role': 'assistant', 'content': 'Catalog observed.'}], with_recipe=False)
            if identity:
                for path in [fixture.base, *fixture.base.rglob('*')]:
                    if path.is_symlink():
                        raise ValueError('unexpected synthetic fixture symlink')
                    os.chown(path, identity['user'], identity['group'])
            run = subprocess.run(command, capture_output=True, timeout=15,
                                 env={'PATH': '', 'HOME': str(fixture.base)}, **identity)
            # Positive controls prevent rejecting every journal from passing.
            clean = all(secret.encode() not in run.stdout + run.stderr
                        for secret in (controls.PASSWORD, controls.TOKEN, controls.COOKIE))
            checks = dict(expected_startup=(run.returncode == 0) == accepted,
                          no_network=not fixture.server.seen,
                          journal_unchanged=journal.read_bytes() == raw,
                          no_secret_output=clean)
            results.append(dict(case=name, expected_accept=accepted,
                                passed=all(checks.values()), checks=checks))
        finally:
            fixture.doCleanups()
    return dict(kind='unknown_action_schema_process_grade_v1',
                passed=all(row['passed'] for row in results), cases=results)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--candidate-uid', type=int)
    parser.add_argument('--source-commit', help='frozen source commit when grading outside its git checkout')
    args = parser.parse_args()
    if args.output.exists():
        parser.error('output already exists')
    if args.source_commit is not None and (len(args.source_commit) != 40
            or any(character not in '0123456789abcdef' for character in args.source_commit)):
        parser.error('source commit must be a full lowercase git SHA')
    result = grade(args.binary, args.candidate_uid)
    result['binary_sha256'] = hashlib.sha256(args.binary.read_bytes()).hexdigest()
    result['grader_sha256'] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    result['process_control_sha256'] = hashlib.sha256(Path(controls.__file__).read_bytes()).hexdigest()
    result['product_source_commit'] = args.source_commit or subprocess.check_output(
        ['git', 'rev-parse', 'HEAD'], cwd=Path(__file__).resolve().parents[1], text=True).strip()
    if args.candidate_uid is not None:
        result['candidate_uid'] = args.candidate_uid
    with args.output.open('x') as stream:
        json.dump(result, stream, indent=2)
        stream.write('\n')
    print(json.dumps({'passed': result['passed'], 'cases': len(result['cases'])}))
