"""Bounded independent frame repair grader and executable fault qualification."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil

from .oracle import BASE, seed, task
from qualify_coding_tasks_v1 import RUST_COMPILE, RUST_DRIVER, decode_output
from schedule_task_v1.qualify import IMAGE, DOCKER, PREFIX
from executor import execute


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def grade_submission(name, root, record, image=IMAGE, docker=DOCKER):
    if name != 'frame-repair' or image != IMAGE or Path(docker).resolve() != Path(DOCKER).resolve():
        raise ValueError('unsupported task or grading profile')
    subject = task()
    record.mkdir()
    argv = ['/bin/busybox', 'sh', '-c', PREFIX + RUST_COMPILE, 'frame-grade', RUST_DRIVER,
            *[text for text, _ in subject['cases']]]
    write(record / 'request.json', dict(image=image, argv=argv, memory_mib=256, wall=20,
          output_limit=65536, workspace_read_only=True, build_mib=32))
    receipt = execute(docker, image, root, argv, uid=os.getuid() or 65532, gid=os.getgid() or 65532,
                      memory=256, wall=20, output_limit=65536, workspace_read_only=True, build_mib=32)
    write(record / 'receipt.json', receipt)
    lines = receipt.get('stdout', '').splitlines()
    expected_hashes = [hashlib.sha256((BASE / 'seed' / name).read_bytes()).hexdigest() + '  /workspace/' + name
                       for name in ['Cargo.toml', 'tests/public.rs']]
    protected = lines[:2] == expected_hashes
    measured = (receipt.get('cleanup_confirmed') is True and not receipt.get('timed_out')
                and not receipt.get('truncated') and type(receipt.get('exit_code')) is int
                and receipt['exit_code'] not in (125, 126, 127))
    actual = decode_output('\n'.join(lines[2:]) + '\n') if receipt.get('exit_code') == 0 else None
    expected = [expected for _, expected in subject['cases']]
    functional = measured and actual == expected
    result = dict(measured=measured, accepted=functional and protected, functional_accepted=functional,
                  protected_inputs=protected, cases=len(expected), actual_count=None if actual is None else len(actual),
                  matching_cases=sum(a == b for a, b in zip(actual or [], expected)),
                  cleanup_confirmed=receipt.get('cleanup_confirmed'))
    write(record / 'grade.json', result)
    return result


def variants():
    reference = {f'src/{name}.rs': (BASE / 'reference' / f'{name}.rs').read_text() for name in ['decoder', 'transport']}
    rows = {'reference': reference, 'seed': {name: seed()[name] for name in reference}}
    changes = {
        'little-endian': ('src/decoder.rs', 'from_be_bytes', 'from_le_bytes'),
        'incomplete-tail-accepted': ('src/decoder.rs', 'if self.pending.is_empty() { Ok(()) } else { Err(()) }', 'Ok(())'),
        'invalid-utf8-accepted': ('src/decoder.rs', 'std::str::from_utf8(payload).map_err(|_| ())?;', ''),
        'boundary64-rejected': ('src/decoder.rs', 'size > 64', 'size >= 64'),
        'zero-frame-rejected': ('src/decoder.rs', 'size > 64', 'size == 0 || size > 64'),
        'chunk-boundary-flush': ('src/decoder.rs', '        Ok(output)', '        self.pending.clear();\n        Ok(output)'),
        'empty-frame-omitted': ('src/decoder.rs', 'output.push(payload.iter()', 'if size > 0 { output.push(payload.iter()'),
        'signed-hex-accepted': ('src/transport.rs', ' || !chunk.bytes().all(|b| b.is_ascii_hexdigit())', ''),
    }
    for name, (file, old, new) in changes.items():
        assert reference[file].count(old) == 1, name
        rows[name] = dict(reference)
        rows[name][file] = reference[file].replace(old, new)
        if name == 'empty-frame-omitted':
            rows[name][file] = rows[name][file].replace('collect::<String>());', 'collect::<String>()); }')
    return rows


def run(out):
    out.mkdir(mode=0o700)
    write(out / 'task.json', task())
    rows = []
    for name, files in [*variants().items(), ('public-test-changed', variants()['reference'])]:
        directory = out / name
        root = directory / 'subject'
        root.mkdir(parents=True)
        for path, text in {**seed(), **files}.items():
            file = root / path; file.parent.mkdir(parents=True, exist_ok=True); file.write_text(text)
        if name == 'public-test-changed':
            (root / 'tests/public.rs').write_text('// removed tests\n')
        before = {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob('*') if p.is_file()}
        result = grade_submission('frame-repair', root, directory / 'grader')
        after = {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob('*') if p.is_file()}
        runnable = result['actual_count'] == result['cases']
        rows.append(dict(variant=name, expected_acceptance=name == 'reference', runnable=runnable,
                         source_unchanged=before == after, **result))
        write(out / 'result.json', dict(qualified=False, rows=rows, external_model_requests=0))
        print(name, result['matching_cases'], result['cases'], result['accepted'], flush=True)
        if not result['measured'] or not runnable or before != after:
            raise RuntimeError('unqualified execution; compile failure is not mutant detection')
    public = out / 'public-reference'; public.mkdir()
    argv = ['/bin/busybox', 'sh', '-c', 'CARGO_TARGET_DIR=/build/target CARGO_HOME=/build/cargo CARGO_PROFILE_TEST_DEBUG=0 CARGO_INCREMENTAL=0 cargo test --offline --locked']
    receipt = execute(DOCKER, IMAGE, out / 'reference/subject', argv, uid=os.getuid() or 65532, gid=os.getgid() or 65532,
                      memory=256, wall=20, output_limit=65536, workspace_read_only=True, build_mib=32)
    write(public / 'receipt.json', receipt)
    public_passed = (receipt.get('exit_code') == 0 and receipt.get('cleanup_confirmed') is True
                     and not receipt.get('timed_out') and not receipt.get('truncated')
                     and '4 passed; 0 failed' in receipt.get('stdout', ''))
    result = dict(qualified=all(r['accepted'] == r['expected_acceptance'] for r in rows) and public_passed,
                  rows=rows, public_reference_passed=public_passed, external_model_requests=0)
    write(out / 'result.json', result)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    raise SystemExit(not run(args.output.resolve())['qualified'])
