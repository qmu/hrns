"""Declared internal Rust runtime closure from Git bytes, without Cargo/builds."""
import argparse,hashlib,json,posixpath,re,subprocess,tarfile,tomllib
from pathlib import Path,PurePosixPath
from .monorepo import EXTENSIONS,category


def relative(base,path):
    if not isinstance(path,str) or not path or path.startswith('/') or '\\' in path:
        raise ValueError('repository-relative path required')
    result=posixpath.normpath(posixpath.join(base,path))
    if result=='..' or result.startswith('../'):raise ValueError('repository escape')
    return result


def inventory(repo,entry,workspace,commit,extra_roots=None):
    if not re.fullmatch('[a-f0-9]{40}',commit):raise ValueError('full commit required')
    def git(*args):return subprocess.check_output(['git','-C',str(repo),*args],timeout=30)
    commit=git('rev-parse','--verify',commit+'^{commit}').decode().strip()
    def manifest(path):
        raw=git('show',commit+':'+relative(path,'Cargo.toml'))
        if len(raw)>1024*1024:raise ValueError('manifest bound')
        return tomllib.loads(raw.decode()),hashlib.sha256(raw).hexdigest()
    workspace=relative('',workspace);entry=relative('',entry)
    root,root_sha=manifest(workspace);inherited=root.get('workspace',{}).get('dependencies',{})
    extra_roots={relative('',p):c for p,c in (extra_roots or {}).items()}
    if any(c not in {'runtime_candidate','optional_recipe','build_helper'} for c in extra_roots.values()):raise ValueError('unknown extra-root category')
    packages={};external={};roots=set(extra_roots);pending=[entry];edges=[]
    while pending:
        path=pending.pop()
        if path in packages:continue
        if len(packages)>=256:raise ValueError('package bound')
        value,digest=manifest(path)
        packages[path]=dict(path=relative(path,'Cargo.toml'),sha256=digest,
            name=value['package']['name'],version=value['package'].get('version'))
        if packages[path]['version']=={'workspace':True}:
            packages[path]['resolved_version']=root.get('workspace',{}).get('package',{}).get('version')
            if not isinstance(packages[path]['resolved_version'],str):raise ValueError('missing inherited package version')
        roots.add(relative(path,'src'))
        for target in [value.get('lib',{}),*value.get('bin',[])]:
            if 'path' in target:roots.add(relative(path,target['path']))
        tables=[value.get('dependencies',{}),*(v.get('dependencies',{}) for v in value.get('target',{}).values())]
        for table in tables:
            for name,spec in table.items():
                base=path
                if isinstance(spec,dict) and spec.get('workspace'):
                    if name not in inherited:raise ValueError('missing inherited dependency')
                    spec=inherited[name];base=workspace
                if isinstance(spec,dict) and 'path' in spec:
                    dependency=relative(base,spec['path']);pending.append(dependency);edges.append([path,dependency])
                else:external.setdefault(path,{})[name]=spec
    tracked=git('ls-tree','-r','--name-only',commit).decode().splitlines()
    if len(tracked)>100000:raise ValueError('tree bound')
    roots={root for root in roots if any(n==root or n.startswith(root+'/') for n in tracked)}
    if not roots:raise ValueError('no declared source')
    rows=[];total=0
    process=subprocess.Popen(['git','-C',str(repo),'archive',commit,'--',*sorted(roots)],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    try:
        with tarfile.open(fileobj=process.stdout,mode='r|') as archive:
            for member in archive:
                if PurePosixPath(member.name).suffix not in EXTENSIONS:continue
                row=dict(path=member.name,category=category(member.name))
                if not member.isfile():row['category']='special_entry_not_followed';rows.append(row);continue
                if member.size>16*1024*1024:raise ValueError('source bound')
                total+=member.size
                if total>256*1024*1024 or len(rows)>=8192:raise ValueError('inventory bound')
                raw=archive.extractfile(member).read();lines=raw.decode().splitlines()
                name=PurePosixPath(member.name).stem
                if member.name.endswith('.rs') and (name in {'test','tests'} or name.startswith('test_') or name.endswith(('_test','_tests'))):
                    row['category']='test_or_fixture'
                # Declared src roots count as candidates even for a custom root.
                row.update(category='runtime_candidate' if row['category']=='other_code_review_required' else row['category'],
                    sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw),physical_lines=len(lines),nonblank_lines=sum(bool(l.strip()) for l in lines))
                for prefix,group in extra_roots.items():
                    if member.name==prefix or member.name.startswith(prefix+'/'):
                        if row['category']=='runtime_candidate':row['category']=group
                rows.append(row)
        if process.wait(timeout=30):raise ValueError('archive failed: '+process.stderr.read(512).decode(errors='replace'))
    finally:
        if process.poll() is None:process.kill();process.wait()
        process.stdout.close();process.stderr.close()
    return dict(commit=commit,entry=entry,workspace=workspace,workspace_manifest_sha256=root_sha,
        packages=packages,source_roots=sorted(roots),extra_roots=extra_roots,internal_edges=sorted(edges),external_declared_dependencies=external,files=rows,
        scope='Declared internal runtime closure, optional/platform dependencies included; dev/build dependencies and external bodies excluded. No Cargo execution, feature reachability or installed-build equivalence.')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--repo',type=Path,required=True);p.add_argument('--entry',required=True);p.add_argument('--workspace',required=True);p.add_argument('--commit',required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--extra-root',action='append',default=[],metavar='PATH:CATEGORY');a=p.parse_args()
    result=inventory(a.repo,a.entry,a.workspace,a.commit,dict(v.rsplit(':',1) for v in a.extra_root))
    with a.output.open('x') as stream:json.dump(result,stream,indent=2);stream.write('\n')
    print(json.dumps(dict(commit=result['commit'],packages=len(result['packages']),files=len(result['files']))))
