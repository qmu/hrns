"""Bounded independent journal repair grader and executable fault qualification."""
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
    if name != 'journal-repair' or image != IMAGE or Path(docker).resolve() != Path(DOCKER).resolve():
        raise ValueError('unsupported task or grading profile')
    subject=task();record.mkdir();cases=subject['cases'];batches=[];actuals=[]
    expected_hashes=[hashlib.sha256((BASE/'seed'/path).read_bytes()).hexdigest()+'  /workspace/'+path
                     for path in ['Cargo.toml','tests/public.rs']]
    # Keep the existing128-argument executor cap. The fixed task uses two batches;
    # no resource/authority limit is enlarged for a larger independent case set.
    for start in range(0,len(cases),96):
        directory=record/f'batch-{start//96}';directory.mkdir()
        selected=cases[start:start+96]
        argv=['/bin/busybox','sh','-c',PREFIX+RUST_COMPILE,'journal-grade',RUST_DRIVER,*[text for text,_ in selected]]
        write(directory/'request.json',dict(image=image,argv=argv,memory_mib=256,wall=20,output_limit=65536,workspace_read_only=True,build_mib=32))
        receipt=execute(docker,image,root,argv,uid=os.getuid() or 65532,gid=os.getgid() or 65532,
                        memory=256,wall=20,output_limit=65536,workspace_read_only=True,build_mib=32)
        write(directory/'receipt.json',receipt);lines=receipt.get('stdout','').splitlines()
        measured=(receipt.get('cleanup_confirmed') is True and not receipt.get('timed_out') and not receipt.get('truncated')
                  and type(receipt.get('exit_code')) is int and receipt['exit_code'] not in (125,126,127))
        actual=decode_output('\n'.join(lines[2:])+'\n') if receipt.get('exit_code')==0 else None
        batches.append(dict(first_case=start,cases=len(selected),measured=measured,protected_inputs=lines[:2]==expected_hashes,
                            actual_count=None if actual is None else len(actual),cleanup_confirmed=receipt.get('cleanup_confirmed')))
        actuals.append(actual)
    measured=all(b['measured'] for b in batches);protected=all(b['protected_inputs'] for b in batches)
    actual=None if any(a is None for a in actuals) else [v for values in actuals for v in values]
    expected=[value for _,value in cases];functional=measured and actual==expected and all(b["actual_count"]==b["cases"] for b in batches)
    result=dict(measured=measured,accepted=functional and protected,functional_accepted=functional,protected_inputs=protected,
                cases=len(expected),actual_count=None if actual is None else len(actual),matching_cases=sum(a==b for a,b in zip(actual or [],expected)),
                cleanup_confirmed=all(b['cleanup_confirmed'] for b in batches),batches=batches)
    write(record/'grade.json',result);return result


def variants():
    ref={f'src/{n}.rs':(BASE/'reference'/f'{n}.rs').read_text() for n in ['lib','parser','engine']}
    changes={
        'replay-reapplied':('src/engine.rs','if let Some(prior)=committed.get(&id) {if prior!=&ops {return Err(());} continue;}','if let Some(prior)=committed.get(&id) {if prior!=&ops {return Err(());}}'),
        'replay-conflict-ignored':('src/engine.rs','if prior!=&ops {return Err(());}',''),
        'abort-applied':('src/engine.rs','let (active,_discarded)=pending.take().ok_or(())?;if active!=id {return Err(());}','let (active,ops)=pending.take().ok_or(())?;if active!=id {return Err(());} for op in &ops {apply(&mut state,op)?;}'),
        'rename-overwrites':('src/engine.rs','a==b || state.contains_key(b)','a==b'),
        'overflow-wraps':('src/engine.rs','checked_add(*v).ok_or(())?','wrapping_add(*v)'),
        'noncanonical-number':('src/parser.rs','if n.to_string()!=s { return Err(()); }',''),
        'open-eof-accepted':('src/engine.rs','    if pending.is_some(){return Err(());}\n    Ok(output.join','    Ok(output.join'),
        'reverse-dump':('src/engine.rs','state.iter().map','state.iter().rev().map'),
        'missing-add-creates':('src/engine.rs','state.get(k).ok_or(())?','state.get(k).unwrap_or(&0)'),
        'commit-id-ignored':('src/engine.rs','let (active,ops)=pending.take().ok_or(())?;if active!=id {return Err(());}','let (_active,ops)=pending.take().ok_or(())?;'),
    }
    rows={'reference':ref,'seed':{k:seed()[k] for k in ref}}
    for name,(path,old,new) in changes.items():
        if ref[path].count(old)!=1:raise ValueError('mutation anchor: '+name)
        rows[name]={**ref,path:ref[path].replace(old,new)}
    return rows

def run(out):
    out.mkdir(mode=0o700);write(out/'task.json',task());rows=[]
    all_variants=variants()
    for name,files in [*all_variants.items(),('public-tampered',all_variants['reference']),('manifest-tampered',all_variants['reference'])]:
        directory=out/name;root=directory/'subject';root.mkdir(parents=True)
        for path,text in {**seed(),**files}.items():
            target=root/path;target.parent.mkdir(parents=True,exist_ok=True);target.write_text(text)
        if name=='public-tampered':(root/'tests/public.rs').write_text('// removed\n')
        if name=='manifest-tampered':(root/'Cargo.toml').write_text((root/'Cargo.toml').read_text()+'\n# modified\n')
        def hashes():return {str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob('*') if p.is_file()}
        before=hashes();result=grade_submission('journal-repair',root,directory/'grader');after=hashes()
        row=dict(variant=name,source_unchanged=before==after,runnable=result['actual_count']==result['cases'] and all(b['actual_count']==b['cases'] for b in result['batches']),**result);rows.append(row)
        write(out/'result.json',dict(qualified=False,rows=rows,external_model_requests=0))
        print(name,result['matching_cases'],result['cases'],result['accepted'],flush=True)
        if not result['measured'] or not row['runnable'] or before!=after:raise RuntimeError('unexercised grader/mutation: '+name)
    public=out/'public-reference';public.mkdir()
    argv=['/bin/busybox','sh','-c','CARGO_TARGET_DIR=/build/target CARGO_HOME=/build/cargo CARGO_PROFILE_TEST_DEBUG=0 CARGO_INCREMENTAL=0 cargo test --offline --locked']
    receipt=execute(DOCKER,IMAGE,out/'reference/subject',argv,uid=os.getuid() or 65532,gid=os.getgid() or 65532,memory=256,wall=20,output_limit=65536,workspace_read_only=True,build_mib=32)
    write(public/'receipt.json',receipt)
    counts=__import__('re').findall(r'test result: ok\. ([0-9]+) passed; 0 failed;',receipt.get('stdout',''))
    qualified=all(r['accepted']==(r['variant']=='reference') for r in rows) and receipt.get('exit_code')==0 and receipt.get('cleanup_confirmed') is True and sum(map(int,counts))>=5
    write(out/'result.json',dict(qualified=qualified,rows=rows,public_reference_test_counts=list(map(int,counts)),external_model_requests=0))
    return qualified

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',required=True,type=Path);args=parser.parse_args()
    raise SystemExit(not run(args.output.resolve()))
