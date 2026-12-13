"""Prospective v2 grader qualification; no model calls or changes to v1 cases."""
import argparse
import hashlib
import json
from pathlib import Path
from coding_tasks_v2 import task, seed
from qualify_coding_tasks_v1 import grade, ROOT


def grade_submission(name, root, record, image, docker):
    subject = task(name)
    manifest = Path(root) / 'Cargo.toml'
    try:
        unchanged = not manifest.is_symlink() and manifest.read_bytes() == seed(name)['Cargo.toml'].encode()
    except OSError:
        unchanged = False
    result = grade(subject, root, record, image, docker)
    result.update(functional_accepted=result['accepted'], manifest_unchanged=unchanged)
    result['accepted'] = result['functional_accepted'] and unchanged
    (record / 'submission-grade.json').write_text(json.dumps(result, indent=2) + '\n')
    return result


def variants():
    source = (ROOT / 'eval/coding_reference_v2/build_graph.rs').read_text()
    changes = {
        'all-in-first-round': ('deps.iter().all(|d| done.contains(d))', 'true'),
        'one-job-per-round': ('.map(|(name, _)| name.clone()).collect();', '.map(|(name, _)| name.clone()).take(1).collect();'),
        'reverse-order': ('rounds.push(ready.join(","));', 'rounds.push(ready.iter().rev().cloned().collect::<Vec<_>>().join(","));'),
        'duplicate-declaration-accepted': ('if jobs.insert(name.to_owned(), deps).is_some() { return "ERR".into(); }', 'jobs.insert(name.to_owned(), deps);'),
        'duplicate-dependency-rejected': ('deps.insert(dep.to_owned());', 'if !deps.insert(dep.to_owned()) { return "ERR".into(); }'),
        'partial-cycle-result': ('if ready.is_empty() { return "ERR".into(); }', 'if ready.is_empty() { break; }'),
        'unicode-boundary-trim': (r"line.trim_matches([' ', '\t', '\r'])", 'line.trim()'),
    }
    result = dict(reference=source, seed=seed()['src/lib.rs'])
    for name, (old, new) in changes.items():
        assert source.count(old) == 1, name
        result[name] = source.replace(old, new)
    return result


def run(output):
    output.mkdir(mode=0o700)
    (output / 'driver.py').write_bytes(Path(__file__).read_bytes())
    plan = json.loads((ROOT / 'eval/evidence/frontend-memory-compare-plan-5.json').read_text())
    subject = task()
    (output / 'task.json').write_text(json.dumps(subject, ensure_ascii=False, indent=2) + '\n')
    rows = []
    for name, source in [*variants().items(), ('manifest-changed', variants()['reference'])]:
        directory = output / name
        root = directory / 'subject'
        (root / 'src').mkdir(parents=True)
        for path, text in seed().items():
            file = root / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(source if path == 'src/lib.rs' else text.replace('version="0.1.0"', 'version="0.2.0"') if name == 'manifest-changed' and path == 'Cargo.toml' else text)
        before = hashlib.sha256((root / 'src/lib.rs').read_bytes()).hexdigest()
        result = grade_submission('build_graph', root, directory / 'grader', plan['rust_image'], plan['docker'])
        receipt = json.loads((directory / 'grader/receipt.json').read_text())
        runnable = receipt.get('exit_code') == 0 and result['actual_count'] == result['cases']
        row = dict(variant=name, expected_acceptance=name == 'reference', runnable=runnable,
                   source_unchanged=before == hashlib.sha256((root / 'src/lib.rs').read_bytes()).hexdigest(), **result)
        rows.append(row)
        (output / 'result.json').write_text(json.dumps(dict(qualified=False, rows=rows, external_model_requests=0), indent=2) + '\n')
        print(name, row['accepted'], row['matching_cases'], row['cases'], flush=True)
        if not row['measured'] or not runnable or not row['source_unchanged']:
            raise RuntimeError('unqualified execution or changed source; do not count compile failure as mutant detection')
    report = dict(qualified=all(r['accepted'] == r['expected_acceptance'] for r in rows),
                  rows=rows, external_model_requests=0)
    (output / 'result.json').write_text(json.dumps(report, indent=2) + '\n')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    raise SystemExit(not run(args.output.resolve())['qualified'])
