"""Offline independent grader/mutation qualification for the new repair family."""
import argparse,json
from pathlib import Path
from coding_debug_lru_v1 import task,seed,REPAIRS,CACHE,COMMAND,MANIFEST
from qualify_coding_tasks_v1 import grade
from run_coding_comparison_v1 import ROOT,write

def grade_submission(name,root,record,image,docker):
    assert name=='lru-repair'
    manifest=Path(root)/'Cargo.toml'
    try:unchanged=not manifest.is_symlink() and manifest.read_bytes()==MANIFEST.encode()
    except OSError:unchanged=False
    result=grade(task(),root,record,image,docker)
    result.update(functional_accepted=result['accepted'],manifest_unchanged=unchanged)
    result['accepted']=result['accepted'] and unchanged
    write(record/'submission-grade.json',result);return result

def run(output):
    output.mkdir(mode=0o700);(output/'driver.py').write_bytes(Path(__file__).read_bytes());write(output/'task.json',task())
    plan=json.loads((ROOT/'eval/evidence/linux-full-refresh-v2-20261113/qualification/configuration.json').read_text())['plan']
    variants={'reference':dict(REPAIRS),'seed':{},
      'get-does-not-touch':dict(REPAIRS,**{'src/cache.rs':CACHE.replace('let item=self.items.remove(i);let value=item.1;self.items.push(item);Some(value)','Some(self.items[i].1)')}),
      'evict-newest':dict(REPAIRS,**{'src/cache.rs':CACHE.replace('self.items.remove(0);','self.items.pop();')}),
      'update-keeps-old-position':dict(REPAIRS,**{'src/cache.rs':CACHE.replace('if let Some(i)=self.items.iter().position(|(k,_)|k==&key){self.items.remove(i);}','if let Some(i)=self.items.iter().position(|(k,_)|k==&key){self.items[i].1=value;return;}')}),
      'unicode-separators':dict(REPAIRS,**{'src/command.rs':COMMAND.replace("line.split(|c|c==' '||c=='\\t').filter(|s|!s.is_empty())",'line.split_whitespace()')}),
      'signed-capacity':dict(REPAIRS,**{'src/command.rs':COMMAND.replace("if !n.is_empty()&&n.bytes().all(|c|c.is_ascii_digit())",'if !n.is_empty()')}),
      'reverse-dump':dict(REPAIRS,**{'src/cache.rs':CACHE.replace('self.items.iter().map','self.items.iter().rev().map')})}
    rows=[]
    for variant,changes in variants.items():
        if variant not in ['reference','seed']:assert changes!=REPAIRS
        directory=output/variant;root=directory/'subject';root.mkdir(parents=True)
        for name,text in dict(seed(),**changes).items():
            p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text)
        result=grade_submission('lru-repair',root,directory/'grader',plan['rust_image'],plan['docker'])
        rows.append(dict(variant=variant,expected=variant=='reference',**result));write(output/'result.json',dict(rows=rows,external_model_requests=0))
        assert result['measured']
    report=dict(qualified=all(r['accepted']==r['expected'] for r in rows),rows=rows,external_model_requests=0);write(output/'result.json',report);return report

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args();r=run(a.output.resolve());print(json.dumps(r,indent=2));raise SystemExit(not r['qualified'])
