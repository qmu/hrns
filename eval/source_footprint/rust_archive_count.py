"""Apply the immutable Rust syntax counter to a frozen candidate inventory."""
import argparse,hashlib,json,subprocess,tarfile,tempfile
from pathlib import Path


def measure(repo,inventory,counter,cache):
    wanted={r['path']:r for r in inventory['files'] if r['category']=='runtime_candidate'}
    if len(wanted)>8192:raise ValueError('file count bound')
    for name in wanted:
        p=Path(name)
        if p.is_absolute() or '..' in p.parts:raise ValueError('source escape')
    cache.mkdir(parents=True,exist_ok=True);rows=[];failures=[]
    with tempfile.TemporaryDirectory(prefix='rust-count-',dir=cache) as temp:
        root=Path(temp);total=0;copied=set()
        process=subprocess.Popen(['git','-C',str(repo),'archive',inventory['commit'],'--',*sorted({str(Path(name).parent) for name in wanted} or {'.'})],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        try:
            with tarfile.open(fileobj=process.stdout,mode='r|') as archive:
                for member in archive:
                    if member.name not in wanted:continue
                    if not member.isfile() or member.size>16*1024*1024:raise ValueError('source type/size bound')
                    total+=member.size
                    if total>256*1024*1024:raise ValueError('source total bound')
                    raw=archive.extractfile(member).read()
                    if hashlib.sha256(raw).hexdigest()!=wanted[member.name]['sha256']:raise ValueError('source hash differs')
                    p=root/member.name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw);copied.add(member.name)
            if process.wait(timeout=30):raise ValueError('archive failure')
        finally:
            if process.poll() is None:process.kill();process.wait()
            process.stdout.close();process.stderr.close()
        if copied!=set(wanted):raise ValueError('source coverage differs')
        def count(names):
            result=subprocess.run([str(counter.resolve()),*names],cwd=root,capture_output=True,timeout=90)
            if result.returncode:
                failures.append(dict(paths=names,exit_code=result.returncode,stderr=result.stderr[:4096].decode(errors='replace')))
                if len(names)>1:
                    # Isolate a parser failure; never silently discard the failed batch.
                    for name in names:count([name])
                else:rows.append(dict(wanted[names[0]],status='parse_failure',all_token_lines=None))
            else:
                records=json.loads(result.stdout)
                if {r['path'] for r in records}!=set(names):raise ValueError('counter coverage differs')
                for record in records:rows.append(dict(wanted[record['path']],**record,status='parsed'))
        rust=sorted(n for n in wanted if n.endswith('.rs'))
        for start in range(0,len(rust),128):count(rust[start:start+128])
        for name in wanted.keys()-set(rust):rows.append(dict(wanted[name],status='unsupported_language',all_token_lines=None))
    known=sum(r['all_token_lines'] for r in rows if r['status']=='parsed')
    upper=known+sum(r['nonblank_lines'] for r in rows if r['status']!='parsed')
    return dict(commit=inventory['commit'],counter_sha256=hashlib.sha256(counter.read_bytes()).hexdigest(),files=sorted(rows,key=lambda r:r['path']),
        failures=failures,extraction_removed=True,totals=dict(files=len(rows),parsed=sum(r['status']=='parsed' for r in rows),
            all_token_line_lower_bound=known,all_token_line_upper_bound=upper),
        scope='Frozen runtime-candidate files only; token-bearing nonblank physical lines, inline tests retained; unknown files bounded by nonblank lines, never claimed zero code. Not semantic maintained/build/dependency size.')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--repo',type=Path,required=True);p.add_argument('--inventory',type=Path,required=True);p.add_argument('--counter',type=Path,required=True);p.add_argument('--cache',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    if a.output.exists():raise ValueError('exclusive output required')
    result=measure(a.repo,json.loads(a.inventory.read_text()),a.counter,a.cache)
    with a.output.open('x') as stream:json.dump(result,stream,indent=2);stream.write('\n')
    print(json.dumps(result['totals']))
