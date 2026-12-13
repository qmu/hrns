"""Static declared-package source inventory; no build, install or source execution."""
import argparse,fnmatch,hashlib,json,re,subprocess,tarfile
from pathlib import Path,PurePosixPath

EXTENSIONS={'.ts','.tsx','.js','.jsx','.mjs','.cjs','.rs','.lua','.c','.h','.cpp'}

def closure(packages,entry):
 selected=set();external={};pending=[entry]
 while pending:
  name=pending.pop()
  if name in selected:continue
  package=packages[name];selected.add(name)
  for field in ['dependencies','optionalDependencies','peerDependencies']:
   for dependency,version in package.get(field,{}).items():
    if dependency in packages:pending.append(dependency)
    elif str(version).startswith('workspace:'):raise ValueError('missing workspace dependency: '+dependency)
    else:external.setdefault(name,{})[dependency]=version
 return selected,external

def category(path):
 parts=PurePosixPath(path).parts;name=parts[-1]
 if any(p in ['test','tests','__tests__','fixtures','__fixtures__','__snapshots__'] for p in parts) or any(t in name for t in ['.test.','.spec.']):return 'test_or_fixture'
 if any(p in ['vendor','vendored','generated','__generated__','dist'] for p in parts) or '.gen.' in name:return 'vendor_or_generated_convention'
 if name.endswith('.d.ts'):return 'declaration'
 if 'src' in parts or 'bin' in parts:return 'runtime_candidate'
 return 'other_code_review_required'

def inventory(repo,entry,commit=None):
 if commit is not None and not re.fullmatch(r"[a-f0-9]{40}",commit):raise ValueError("full source commit required")
 def git(*args):return subprocess.check_output(['git','-C',str(repo),*args])
 # Read committed bytes, never symlink targets or modified working copies.
 commit=git('rev-parse','--verify',(commit or 'HEAD')+'^{commit}').decode().strip();tracked=git('ls-tree','-r','--name-only',commit).decode().splitlines()
 root_bytes=git('show',commit+':package.json');root=json.loads(root_bytes);patterns=root['workspaces']
 if isinstance(patterns,dict):patterns=patterns['packages']
 packages={};manifests={}
 for path in tracked:
  if PurePosixPath(path).name!='package.json':continue
  parent=PurePosixPath(path).parent.parts
  if not any(len(parent)==len(PurePosixPath(p).parts) and all(fnmatch.fnmatchcase(a,b) for a,b in zip(parent,PurePosixPath(p).parts)) for p in patterns):continue
  raw=git('show',commit+':'+path);package=json.loads(raw);name=package.get('name')
  if not name:continue
  if name in packages:raise ValueError('ambiguous package name: '+name)
  packages[name]=package;manifests[name]=dict(path=path,sha256=hashlib.sha256(raw).hexdigest(),version=package.get('version'))
 selected,external=closure(packages,entry);prefixes={str(PurePosixPath(manifests[n]['path']).parent):n for n in selected};rows=[]
 process=subprocess.Popen(['git','-C',str(repo),'archive',commit,*sorted(prefixes)],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
 try:
  with tarfile.open(fileobj=process.stdout,mode='r|') as archive:
   for member in archive:
    if PurePosixPath(member.name).suffix not in EXTENSIONS:continue
    owner=max((p for p in prefixes if member.name.startswith(p+'/')),key=len)
    if not member.isfile():rows.append(dict(path=member.name,package=prefixes[owner],category='special_entry_not_followed'));continue
    if member.size>16*1024*1024:raise ValueError('oversized source needs separate review: '+member.name)
    raw=archive.extractfile(member).read();lines=raw.decode('utf-8').splitlines()
    rows.append(dict(path=member.name,package=prefixes[owner],category=category(member.name[len(owner)+1:]),sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw),physical_lines=len(lines),nonblank_lines=sum(bool(l.strip()) for l in lines)))
  assert process.wait(timeout=30)==0,process.stderr.read().decode()
 finally:
  if process.poll() is None:process.kill();process.wait()
  process.stdout.close();process.stderr.close()
 totals={}
 for group in sorted({r['category'] for r in rows}):
  group_rows=[r for r in rows if r['category']==group];totals[group]=dict(files=len(group_rows),physical_lines=sum(r.get('physical_lines',0) for r in group_rows),nonblank_lines=sum(r.get('nonblank_lines',0) for r in group_rows))
 return dict(commit=commit,entry=entry,entry_version=packages[entry].get('version'),root_manifest_sha256=hashlib.sha256(root_bytes).hexdigest(),packages={n:manifests[n] for n in sorted(selected)},external_declared_dependencies=external,files=rows,totals=totals,scope='Declared dependency/optional/peer package closure; dev dependencies excluded. Filename/path conventions only, not parsed production SLOC, reachability, generated-code proof, bundled dependency closure or installed-build equivalence.')

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--repo',type=Path,required=True);p.add_argument('--entry',required=True);p.add_argument('--commit');p.add_argument('--output',type=Path,required=True);a=p.parse_args();assert not a.output.exists();result=inventory(a.repo,a.entry,a.commit)
 with a.output.open('x') as output:output.write(json.dumps(result,indent=2)+'\n')
 print(json.dumps({k:result[k] for k in ['commit','entry_version','totals','scope']}))
