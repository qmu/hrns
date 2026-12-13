"""Real parent/child feature activation with synthetic model responses only."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile

from probe_inspection_dogfood import ROOT, exercise, reference_source


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--images', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists(): parser.error('new output required')
    images = json.loads(args.images.read_text())
    directory = Path(tempfile.mkdtemp(prefix='hrns-parent-feature-controls-', dir='/tmp')).resolve()
    report = dict(kind='offline_real_parent_inspection_feature_v1', passed=False, real_model_requests=0,
                  images=images, protected_directory=str(directory), cases=[])
    try:
        for name, options, expected in [('parent_child', {}, True),
                ('child_exec_denied', dict(child_exec_attempt=True), True),
                ('failed_child_artifact_verified', dict(child_outcome='failed'), True),
                ('leaked_selection', dict(leak_memory=True), False)]:
            result = exercise(images, directory/name, reference_source(), parent=True,
                readme=b'Parent-owned project context.\n', output_limit=8192, **options)
            valid = (result['cleanup_confirmed'] and result.get('protocol_qualified') is True
                     and not result.get('error_type') and result['passed'] is expected)
            checks = result.get('parent_checks', {})
            if not expected:
                valid = (valid and checks.get('selected_child_memory') is False
                         and all(value for key, value in checks.items() if key != 'selected_child_memory'))
            report['cases'].append(dict(name=name, expected=expected, passed=valid, result=result))
            args.output.write_text(json.dumps(report, indent=2)+'\n')
            assert valid, 'parent/child control failed: '+name
        report['passed'] = True
    finally:
        report['source_sha256'] = {name: hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in [
            'eval/probe_parent_inspection_dogfood.py','eval/probe_inspection_dogfood.py',
            'eval/fixtures/minimum_inspection_dogfood.lua','eval/fixtures/minimum_parent_inspection_dogfood.lua']}
        args.output.write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(dict(passed=report['passed'], cases=len(report['cases']))))


if __name__ == '__main__':
    main()
