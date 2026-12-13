"""One pinned cloc convention on verified source bytes; never execute package code."""
import argparse,hashlib,json,os,subprocess,tarfile,tempfile
from pathlib import Path,PurePosixPath


def measure(repo,inventory,cloc,cache):
    cloc=cloc.resolve(strict=True)
    env=dict(os.environ,LC_ALL='C',LANG='C')
    version=subprocess.check_output([str(cloc),'--version'],env=env,timeout=10).decode().strip()
    if version!='1.96':raise ValueError('qualified cloc 1.96 required')
    selected={r['path']:r for r in inventory['files'] if r['category']!='special_entry_not_followed'}
    if len(selected)>8192:raise ValueError('file count bound')
    for name in selected:
        p=PurePosixPath(name)
        if p.is_absolute() or '..' in p.parts or '\n' in name or '\r' in name:raise ValueError('unsafe source name')
    # Reuse the prescribed cache; TemporaryDirectory removes only this owned extraction.
    cache.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='cloc-',dir=cache) as temp:
        root=Path(temp);total=0;copied={}
        process=subprocess.Popen(['git','-C',str(repo),'archive',inventory['commit']],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        try:
            with tarfile.open(fileobj=process.stdout,mode='r|') as archive:
                for member in archive:
                    if member.name not in selected:continue
                    if not member.isfile() or member.size>16*1024*1024:raise ValueError('source type/size differs')
                    total+=member.size
                    if total>256*1024*1024:raise ValueError('total source bound')
                    raw=archive.extractfile(member).read()
                    if hashlib.sha256(raw).hexdigest()!=selected[member.name]['sha256']:raise ValueError('frozen hash differs')
                    p=root/member.name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw);copied[member.name]=p
            if process.wait(timeout=30):raise ValueError('archive failed')
        finally:
            if process.poll() is None:process.kill();process.wait()
            process.stdout.close();process.stderr.close()
        if set(copied)!=set(selected):raise ValueError('archive coverage differs')
        listing=root/'files.txt';listing.write_text(''.join(str(copied[n])+'\n' for n in sorted(copied)))
        result=subprocess.run([str(cloc),'--by-file','--json','--skip-uniqueness','--list-file='+str(listing)],
            env=env,capture_output=True,timeout=180,check=True)
        counts=json.loads(result.stdout);rows=[]
        for name,p in sorted(copied.items()):
            row=dict(selected[name]);count=counts.get(str(p))
            if count is None and not p.read_text().strip():
                row.update(status='blank_only',language=None,code=0,comment=0,blank=len(p.read_text().splitlines()))
            elif count is None:row.update(status='unmeasured',language=None,code=None,comment=None,blank=None)
            else:row.update(status='counted',**{k:count[k] for k in ['language','code','comment','blank']})
            rows.append(row)
    totals={}
    for category in sorted({r['category'] for r in rows}):
        cells=[r for r in rows if r['category']==category];complete=all(r['status']!='unmeasured' for r in cells)
        totals[category]=dict(files=len(cells),counted=sum(r['status']!='unmeasured' for r in cells),complete=complete,
            code_lines=sum(r['code'] for r in cells) if complete else None,
            measured_subset_code_lines=sum(r['code'] or 0 for r in cells))
    return dict(commit=inventory['commit'],cloc_version=version,cloc_sha256=hashlib.sha256(cloc.read_bytes()).hexdigest(),
        driver_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),source_bytes=total,files=rows,totals=totals,
        extraction_removed=True,scope='Same cloc 1.96 lexical convention; inline tests retained; filename categories not semantic production/build reachability. External dependency bodies and unsupported files remain separate; no general rank.')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--repo',type=Path,required=True);p.add_argument('--inventory',type=Path,required=True);p.add_argument('--cloc',type=Path,required=True);p.add_argument('--cache',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    if a.output.exists():raise ValueError('exclusive output required')
    result=measure(a.repo,json.loads(a.inventory.read_text()),a.cloc,a.cache)
    with a.output.open('x') as stream:json.dump(result,stream,indent=2);stream.write('\n')
    print(json.dumps(result['totals']))
