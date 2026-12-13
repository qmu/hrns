"""Independent parent-side acceptance and mutation qualification, no inference."""
import argparse
import hashlib
import json
import os
import re
from pathlib import Path
import subprocess

from coding_tasks_v1 import task, seed
from hard_grader import RUST_COMPILE, RUST_DRIVER as BASE_DRIVER
RUST_DRIVER=BASE_DRIVER.replace("    for input", "    let entry: fn(&str) -> String = subject::run;\n    for input").replace("subject::run(&input)","entry(input.as_str())")
from executor import execute

ROOT=Path(__file__).resolve().parents[1]


def decode_output(text):
    lines=text.splitlines()
    if any(re.fullmatch(r'(?:[0-9a-f]{2})*',line) is None for line in lines):return None
    try:return [bytes.fromhex(line).decode('utf8') for line in lines]
    except (ValueError,UnicodeError):return None


def grade(subject,root,record,image,docker):
    record.mkdir()
    inputs=[v for v,_ in subject['cases']];expected=[v for _,v in subject['cases']]
    argv=['/bin/busybox','sh','-c',RUST_COMPILE,'coding-v1-grader',RUST_DRIVER,*inputs]
    (record/'request.json').write_text(json.dumps(dict(image=image,argv=argv,memory_mib=256,wall=20,output_limit=65536,workspace_read_only=True,build_mib=32),indent=2)+'\n')
    result=execute(docker,image,root,argv,uid=os.getuid() or 65532,gid=os.getgid() or 65532,memory=256,wall=20,output_limit=65536,workspace_read_only=True,build_mib=32)
    (record/'receipt.json').write_text(json.dumps(result,indent=2)+'\n')
    actual=None
    if result.get('exit_code')==0:
        actual=decode_output(result['stdout'])
    measured=result.get('cleanup_confirmed') is True and not result.get('timed_out') and not result.get('truncated') and type(result.get('exit_code')) is int and result['exit_code'] not in (125,126,127)
    report=dict(measured=measured,accepted=bool(measured and actual==expected),cases=len(expected),matching_cases=sum(a==b for a,b in zip(actual or [],expected)),actual_count=None if actual is None else len(actual))
    (record/'grade.json').write_text(json.dumps(report,indent=2)+'\n');return report


def grade_submission(name,root,record,image,docker):
    subject=task(name);manifest=Path(root)/'Cargo.toml'
    try:unchanged=not manifest.is_symlink() and manifest.read_bytes()==seed(name)['Cargo.toml'].encode()
    except OSError:unchanged=False
    result=grade(subject,root,record,image,docker)
    result['functional_accepted']=result['accepted'];result['manifest_unchanged']=unchanged
    result['accepted']=result['accepted'] and unchanged
    (record/'submission-grade.json').write_text(json.dumps(result,indent=2)+'\n');return result


def run(output):
    output.mkdir(mode=0o700);(output/'driver.py').write_bytes(Path(__file__).read_bytes())
    plan=json.loads((ROOT/'eval/evidence/frontend-memory-compare-plan-5.json').read_text());rows=[]
    for name in ['intervals','ledger']:
        subject=task(name);(output/(name+'-task.json')).write_text(json.dumps(subject,ensure_ascii=False,indent=2)+'\n')
        reference=(ROOT/'eval/coding_reference_v1'/(name+'.rs')).read_text()
        variants={'reference':reference,'seed':seed(name)['src/lib.rs']}
        if name=='intervals':
            variants['touching-not-merged']=reference.replace('a<=last.1','a<last.1')
            variants['reversed-silently-dropped']=reference.replace('if a>b{return "ERR".into()};','')
        else:
            variants['replay-counted-twice']=reference.replace(';continue;}',';}')
            variants['conflict-ignored']=reference.replace('if previous!=&(account,delta){return "ERR".into()};','')
            variants['overflow-wraps']=reference.replace('let Some(total)=value.checked_add(delta) else{return "ERR".into()};','let total=value.wrapping_add(delta);')
            variants['zero-account-omitted']=reference.replace('balances.iter().map','balances.iter().filter(|(_,v)|**v!=0).map')
        for variant,source in variants.items():
            assert variant in ['reference','seed'] or source!=reference
            directory=output/(name+'-'+variant);directory.mkdir();root=directory/'subject';(root/'src').mkdir(parents=True)
            (root/'src/lib.rs').write_text(source)
            before=hashlib.sha256((root/'src/lib.rs').read_bytes()).hexdigest()
            result=grade(subject,root,directory/'grader',plan['rust_image'],plan['docker'])
            unchanged=before==hashlib.sha256((root/'src/lib.rs').read_bytes()).hexdigest()
            row=dict(task=name,variant=variant,expected_acceptance=variant=='reference',source_unchanged=unchanged,**result);rows.append(row)
            (output/'result.json').write_text(json.dumps(dict(rows=rows,external_model_requests=0),indent=2)+'\n')
            if not result['measured'] or not unchanged:raise RuntimeError('unqualified grader or source mutation')
    report=dict(qualified=all(r['accepted']==r['expected_acceptance'] for r in rows),rows=rows,external_model_requests=0)
    (output/'result.json').write_text(json.dumps(report,indent=2)+'\n');return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args();r=run(args.output.resolve());print(json.dumps(r,indent=2));raise SystemExit(0 if r['qualified'] else 1)
