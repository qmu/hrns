"""Independent grader/reference/mutant controls. No inference or vendor credentials."""
import argparse
import hashlib
import json
from pathlib import Path
from .tasks import task,seed
from qualify_coding_tasks_v1 import grade,ROOT


def grade_submission(name,root,record,image,docker):
    subject=task(name);record.mkdir()
    batches=[]
    for offset in range(0,len(subject['cases']),100):
        batches.append(grade(dict(subject,cases=subject['cases'][offset:offset+100]),root,record/('batch-'+str(offset//100)),image,docker))
    result=dict(measured=all(b['measured'] for b in batches),accepted=all(b['accepted'] for b in batches),
        cases=sum(b['cases'] for b in batches),matching_cases=sum(b['matching_cases'] for b in batches),
        actual_count=sum(b['actual_count'] for b in batches) if all(type(b['actual_count']) is int for b in batches) else None)

    protected={}
    for name_,text in seed(name).items():
        if name_=='src/lib.rs':continue
        path=Path(root)/name_
        try:protected[name_]=not path.is_symlink() and path.read_bytes()==text.encode()
        except OSError:protected[name_]=False
    result['protected_inputs']=all(protected.values());result['protected_files']=protected
    result['functional_accepted']=result['accepted'];result['accepted'] &= result['protected_inputs']
    (record/'submission-grade.json').write_text(json.dumps(result,indent=2)+'\n');return result


def variants(name):
    source=(Path(__file__).parent/(name.replace('-','_')+'.rs')).read_text()
    edits=({'quote-not-unescaped':('value.push(b\'"\');pos+=1;','value.extend_from_slice(b"xx");pos+=1;'),
            'unicode-char-length':('value.len(),hex','String::from_utf8_lossy(value).chars().count(),hex'),
            'trailing-empty-dropped':("Some(b',')=>{pos+=1;},","Some(b',')=>{pos+=1;if pos==bytes.len(){break;}},"),
            'unquoted-quote-accepted':('if v==b\'"\' {return "ERR".into();}','if false {return "ERR".into();}')}
        if name=='csv-record' else {
            'expired-at-boundary-still-live':('now < *expiry','now <= *expiry'),
            'backwards-time-accepted':('now < last','false'),
            'expiry-overflow-wraps':('now.checked_add(ttl)','Some(now.wrapping_add(ttl))'),
            'delete-does-not-remove':('entries.remove(name)','entries.get(name).copied()')})
    result={'reference':source,'seed':seed(name)['src/lib.rs']}
    for label,(old,new) in edits.items():
        assert old in source,label
        result[label]=source.replace(old,new)
    return result


def run(output,image,docker,protected_only=False):
    output.mkdir();rows=[]
    for name in ['csv-record','ttl-cache']:
        (output/(name+'-task.json')).write_text(json.dumps(task(name),ensure_ascii=False,indent=2)+'\n')
        choices=variants(name)
        if protected_only:choices={'protected-'+file:choices['reference'] for file in ['README.md','Cargo.toml','tests/public.rs']}
        for variant,source in choices.items():
            directory=output/(name+'-'+variant);root=directory/'subject';root.mkdir(parents=True)
            for file,text in seed(name).items():
                path=root/file;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(source if file=='src/lib.rs' else text+'\n' if variant=='protected-'+file else text)
            before=hashlib.sha256((root/'src/lib.rs').read_bytes()).hexdigest()
            result=grade_submission(name,root,directory/'grader',image,docker)
            receipts=[json.loads(p.read_text()) for p in sorted((directory/'grader').glob('batch-*/receipt.json'))]
            runnable=bool(receipts) and all(r.get('exit_code')==0 for r in receipts) and result['actual_count']==result['cases']
            unchanged=before==hashlib.sha256((root/'src/lib.rs').read_bytes()).hexdigest()
            row=dict(task=name,variant=variant,expected_acceptance=variant=='reference',runnable=runnable,source_unchanged=unchanged,**result);rows.append(row)
            (output/'result.json').write_text(json.dumps(dict(qualified=False,rows=rows,external_model_calls=0),indent=2)+'\n')
            print(name,variant,result['accepted'],result['matching_cases'],result['cases'],flush=True)
            if not result['measured'] or not runnable or not unchanged:raise RuntimeError('unqualified execution; compile failure is not mutant detection')
    final=dict(qualified=all(r['accepted']==r['expected_acceptance'] for r in rows),rows=rows,external_model_calls=0)
    (output/'result.json').write_text(json.dumps(final,indent=2)+'\n');return final


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--image',required=True);p.add_argument('--docker',required=True);p.add_argument('--protected-only',action='store_true');a=p.parse_args();raise SystemExit(not run(a.output,a.image,a.docker,a.protected_only)['qualified'])
