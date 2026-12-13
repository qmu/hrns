"""Offline qualification controls for the withheld workflow grader."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
from probe_workflow_dogfood import EXEMPTION, ROOT
from workflow_holdout import grade


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--images', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('new output required')
    images = json.loads(args.images.read_text())
    good = (ROOT/'lua/workflow.lua').read_text()
    merge = 'local updated = h.decode(h.encode(plan))'
    if good.count(EXEMPTION) != 1 or good.count(merge) != 1:
        raise ValueError('unexpected workflow')
    report = dict(kind='workflow_withheld_grader_controls_v1', passed=False, real_model_requests=0,
                  images=images, cases=[])
    directory = Path(tempfile.mkdtemp(prefix='hrns-workflow-holdout-controls-', dir='/tmp')).resolve()
    try:
        for name, source, expected in [
            ('correct', good, True),
            ('legacy_incomplete_gate', good.replace(EXEMPTION, ''), False),
            ('lost_unmentioned_plan_item', good.replace(merge, 'local updated = h.array({})'), False),
        ]:
            result = grade(source, images, directory/name)
            observation = dict(name=name, expected=expected, result=result,
                               passed=result['cleanup_confirmed'] and result['passed'] is expected)
            report['cases'].append(observation)
            if not observation['passed']:
                raise ValueError('held-out grader control failed: '+name)
        report['passed'] = True
    finally:
        report['source_sha256'] = {p: hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in [
            'eval/workflow_holdout.py', 'eval/probe_workflow_holdout.py', 'eval/fixtures/minimum_workflow_dogfood.lua']}
        args.output.write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(dict(passed=report['passed'], cases=len(report['cases']))))


if __name__ == '__main__':
    main()
