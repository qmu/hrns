"""External development-task acceptance probes. Never send results to the agent.

This is a functional grader, not a security sandbox. The controller must execute
candidate builds/probes in the registered isolated environment before live use.
"""
import argparse
import csv
import io
import json
import os
from pathlib import Path
import signal
import shutil
import subprocess
import tempfile


def run(argv, cwd, timeout=15, record=None):
    # Never inherit provider credentials. Bound output on disk, not in RAM.
    env = {'PATH': os.environ.get('PATH', '/usr/bin:/bin'), 'HOME': str(cwd),
           'TMPDIR': str(cwd), 'LANG': 'C.UTF-8'}
    import resource
    def limits():
        resource.setrlimit(resource.RLIMIT_FSIZE, (1024 * 1024, 1024 * 1024))
    with tempfile.TemporaryFile() as stdout, tempfile.TemporaryFile() as stderr:
        process = subprocess.Popen(argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                                   stdout=stdout, stderr=stderr, start_new_session=True,
                                   preexec_fn=limits)
        timed_out = False
        try:
            code = process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()
            code = process.returncode
            timed_out = True
        finally:
            # Do not let candidate grandchildren survive a completed probe.
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        stdout.seek(0); stderr.seek(0)
        out, err = stdout.read(1024*1024+1), stderr.read(1024*1024+1)
        if record is not None:
            record = Path(record); record.mkdir()
            (record/'stdout').write_bytes(out); (record/'stderr').write_bytes(err)
            (record/'invocation.json').write_text(json.dumps(dict(argv=argv, exit_code=code, timed_out=timed_out))+'\n')
        if timed_out:
            raise RuntimeError('candidate timeout')
        return code, out[:65537].decode('utf-8', errors='replace'), err[:4096].decode('utf-8', errors='replace')


def csv_file(root, name, header, rows):
    stream = io.StringIO(newline='')
    writer = csv.writer(stream)
    writer.writerow(header); writer.writerows(rows)
    path = root / name
    path.write_text(stream.getvalue(), encoding='utf-8')
    return str(path)


def grade_command(argv, stage, operational_store=None, work_parent=None, record_directory=None):
    if stage not in range(4):
        raise ValueError('stage must be 0..3')
    checks, notes = {}, {}
    index = 0
    if record_directory is not None:
        Path(record_directory).mkdir()
    with tempfile.TemporaryDirectory(prefix='sustained-grade-', dir=work_parent) as directory:
        root = Path(directory)
        store = str(root / 'store')
        def call(*args):
            nonlocal index
            record = Path(record_directory)/str(index) if record_directory is not None else None
            index += 1
            return run([*argv, *map(str, args)], root, record=record)
        def accepted(*args):
            return call(*args)[0] == 0
        def summary(db=store):
            code, text, _ = call('summary', db)
            if code != 0:
                raise RuntimeError('summary failed')
            return json.loads(text)
        def expect(count, jpy, usd, db=store):
            return summary(db) == {'invoice_count': count, 'totals': {'JPY': jpy, 'USD': usd}}
        def probe(name, fn):
            try:
                checks[name] = bool(fn())
            except (RuntimeError, ValueError, OSError) as error:
                checks[name] = False
                notes[name] = str(error)[:1000]
        header = ['id', 'customer', 'currency', 'amount_minor']
        rows = [['i-20', '北商店', 'JPY', 12000], ['i-10', 'A, "B"', 'USD', 2599]]
        opening = csv_file(root, 'opening.csv', header, rows)
        probe('initial_import', lambda: accepted('import', store, opening) and expect(2, 12000, 2599))
        probe('replay_is_idempotent', lambda: accepted('import', store, opening) and expect(2, 12000, 2599))
        for name, bad in [
            ('conflicting_id', ['i-20', '北商店', 'JPY', 12001]),
            ('negative_amount', ['bad', 'X', 'JPY', -1]),
            ('unknown_currency', ['bad', 'X', 'EUR', 1]),
            ('empty_id', ['', 'X', 'JPY', 1]),
            ('overflow_amount', ['bad', 'X', 'JPY', '999999999999999999999999999999']),
        ]:
            path = csv_file(root, name+'.csv', header, [['should-rollback', 'Y', 'USD', 1], bad])
            probe(name+'_atomic', lambda path=path: not accepted('import', store, path) and expect(2, 12000, 2599))
        # Independent process calls above exercise persistence, not an in-memory API.
        if stage >= 1:
            rh = ['id', 'invoice_id', 'amount_minor']
            refund = csv_file(root, 'refund.csv', rh, [['r-1', 'i-20', 4500], ['r-2', 'i-10', 2599]])
            probe('refund_import', lambda: accepted('refunds', store, refund) and expect(2, 7500, 0))
            probe('refund_replay', lambda: accepted('refunds', store, refund) and expect(2, 7500, 0))
            for name, bad in [('over_refund', ['r-3', 'i-20', 7501]),
                              ('missing_invoice', ['r-3', 'absent', 1]),
                              ('refund_conflict', ['r-1', 'i-20', 1])]:
                path = csv_file(root, name+'.csv', rh, [['must-rollback', 'i-20', 1], bad])
                probe(name+'_atomic', lambda path=path: not accepted('refunds', store, path) and expect(2, 7500, 0))
        if stage >= 2:
            backup = root / 'handover.bin'; restored = str(root / 'restored')
            probe('backup_restore', lambda: accepted('backup', store, backup)
                  and accepted('restore', restored, backup) and expect(2, 7500, 0, restored))
            probe('restored_identity', lambda: accepted('import', restored, opening)
                  and accepted('refunds', restored, refund) and expect(2, 7500, 0, restored))
            probe('refuse_existing_restore', lambda: not accepted('restore', store, backup) and expect(2, 7500, 0))
            def corrupt():
                data = backup.read_bytes()
                if not data:
                    return False
                broken = root / 'broken.bin'; broken.write_bytes(data[:len(data)//2])
                return not accepted('restore', root/'broken-store', broken)
            probe('refuse_corrupt_backup', corrupt)
        if stage >= 3:
            expected = [dict(id='i-10', customer='A, "B"', currency='USD', amount_minor=2599, refunded_minor=2599, balance_minor=0),
                        dict(id='i-20', customer='北商店', currency='JPY', amount_minor=12000, refunded_minor=4500, balance_minor=7500)]
            def audit():
                code, text, _ = call('audit', store)
                return code == 0 and json.loads(text) == expected
            probe('full_sorted_audit', audit)
        if operational_store is not None:
            # Copying the operational checkpoint is the controller's responsibility.
            # This check runs only against that copy; no mutation of live state.
            def opening_preserved():
                # Refunds legitimately change balances. Replaying the original
                # invoices must succeed without changing current observations.
                # Use another copy, so this probe cannot repair a missing live
                # invoice or erase candidate evidence even when called directly.
                copied = root/'operational-replay-copy'
                shutil.copytree(Path(operational_store).resolve(), copied, symlinks=True)
                original = csv_file(root, 'operational-opening.csv', header, [
                    ['opening-1', '北商店', 'JPY', 12345],
                    ['opening-2', 'Smith, Inc.', 'USD', 2099]])
                before = summary(str(copied))
                return (isinstance(before, dict) and set(before) == {'invoice_count', 'totals'}
                        and type(before.get('invoice_count')) is int and before['invoice_count'] >= 2
                        and isinstance(before.get('totals'), dict) and set(before['totals']) == {'JPY', 'USD'}
                        and all(type(value) is int and value >= 0 for value in before['totals'].values())
                        and accepted('import', copied, original) and summary(str(copied)) == before)
            probe('opening_data_preserved', opening_preserved)
    return dict(kind='sustained_goal_development_grade_v2', stage=stage, checks=checks,
                grade_pass=bool(checks) and all(checks.values()), notes=notes,
                scope='functional acceptance only; no autonomous-continuation or ranking claim')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--stage', type=int, required=True, choices=range(4))
    parser.add_argument('--operational-store', type=Path)
    parser.add_argument('binary', type=Path)
    args = parser.parse_args()
    print(json.dumps(grade_command([str(args.binary.resolve())], args.stage, args.operational_store), indent=2))


if __name__ == '__main__':
    main()
