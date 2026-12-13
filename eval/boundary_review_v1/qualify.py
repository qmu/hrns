"""Compile and execute fresh review-case facts in pinned isolated Rust; no model."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
from executor import execute
from hard_grader import RUST_COMPILE
from probe_claude_model_policy import object_absent
from .cases import CASES,ordered


def run(output):
    output.mkdir();rows=[]
    for case in CASES:
        directory=output/case['id'];root=directory/'subject';(root/'src').mkdir(parents=True)
        source=root/'src/lib.rs';source.write_text(case['current']);before=hashlib.sha256(source.read_bytes()).hexdigest()
        name='fits' if 'fn fits' in case['current'] else 'valid'
        driver='#[path="/workspace/src/lib.rs"] mod subject;\nfn main(){\n'+''.join('println!("{}",subject::'+name+'('+args+'));\n' for args,_ in case['checks'])+'}\n'
        (directory/'driver.rs').write_text(driver)
        receipt=execute('/usr/local/bin/docker','sha256:4baa7371a7cc96377b378ebcb40df3b7806a512eddd81d5d19cf098f5b762fb0',root,
            ['/bin/busybox','sh','-c',RUST_COMPILE,'review-facts',driver],uid=os.getuid(),gid=os.getgid(),memory=256,wall=20,output_limit=4096,workspace_read_only=True,build_mib=32)
        (directory/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
        assert receipt['exit_code']==0 and receipt['cleanup_confirmed'] is True and not receipt['timed_out'] and not receipt['truncated']
        observed=receipt['stdout'].splitlines();expected=[v for _,v in case['checks']];assert len(observed)==len(expected)
        mismatches=[dict(arguments=a,expected=e,actual=o) for (a,e),o in zip(case['checks'],observed) if e!=o]
        assert bool(mismatches)==(case['expected']=='revise')
        assert hashlib.sha256(source.read_bytes()).hexdigest()==before
        check=subprocess.run(['/usr/local/bin/docker','container','inspect',receipt['container']],capture_output=True,timeout=10);assert object_absent(check,'container',receipt['container'])
        rows.append(dict(id=case['id'],label=case['expected'],observed=observed,expected=expected,mismatches=mismatches,source_sha256=before,container=receipt['container'],container_absent=True))
    requests=ordered()
    for row in requests:
        text=json.dumps(row['request']);assert row['case_id'] not in text and '"expected"' not in text
    (output/'frozen-requests.json').write_text(json.dumps(requests,ensure_ascii=False,indent=2)+'\n')
    report=dict(qualified=True,rows=rows,requests=len(requests),external_model_calls=0,scope='four factual review cases; not holdout or coding-task performance')
    (output/'result.json').write_text(json.dumps(report,indent=2)+'\n');return report


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args();print(json.dumps(run(a.output)))
