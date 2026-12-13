"""Prospective graph workflow; prior frame/journal tasks and verdicts are unchanged."""
from pathlib import Path
import coding_tasks_v2
from qualify_coding_tasks_v2 import grade_submission as grade_graph

REPORT_POLICY='native_end_and_brief_report_v1'
EXTRA=(' Preserve README.md and Cargo.toml. Add at least one focused behavioral regression test. '
       'After final edits run cargo test --offline in the foreground and inspect the result. '
       'Finish natively and briefly report changes and observed checks. No exact final-text marker is required.')


def task():
    value=coding_tasks_v2.task()
    return dict(value,name='graph-build',specification=value['specification']+EXTRA,
        exposure='public_development_family_not_holdout',report_policy=REPORT_POLICY)


def seed():
    value=coding_tasks_v2.seed();value['README.md']=task()['specification']+'\n';return value


def grade_submission(name,root,record,image,docker):
    if name!='graph-build':raise ValueError('unsupported graph workflow')
    result=grade_graph('build_graph',root,record,image,docker)
    try:
        path=Path(root)/'README.md'
        readme=not path.is_symlink() and path.read_bytes()==seed()['README.md'].encode()
    except OSError:readme=False
    result['protected_inputs']=result.get('manifest_unchanged') is True and readme
    result['accepted']=result['accepted'] and result['protected_inputs']
    import json
    (record/'workflow-grade.json').write_text(json.dumps(result,indent=2)+'\n')
    return result
