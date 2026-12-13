"""Explicit installed payload boundaries and isolated --version cost; no inference."""
import argparse,hashlib,json,os,signal,stat,subprocess,tempfile,time
from pathlib import Path
from macos_client_sandbox import profile,command

def digest(path):
 with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()

def inventory(roots):
 seen=set();rows=[];logical=allocated=0
 for root in roots:
  root=Path(root).absolute()
  paths=[root]
  while paths:
   path=paths.pop();s=path.lstat();key=(s.st_dev,s.st_ino)
   if key in seen:continue
   seen.add(key)
   if stat.S_ISDIR(s.st_mode):
    paths.extend(sorted(path.iterdir(),reverse=True));continue
   if stat.S_ISLNK(s.st_mode):
    rows.append(dict(path=str(path),kind='symlink',target=os.readlink(path)));continue
   if not stat.S_ISREG(s.st_mode):raise ValueError('nonregular installed payload')
   logical+=s.st_size;allocated+=s.st_blocks*512
   rows.append(dict(path=str(path),kind='file',bytes=s.st_size,allocated_bytes=s.st_blocks*512))
 return dict(logical_file_bytes=logical,allocated_file_bytes=allocated,unique_files=sum(r['kind']=='file' for r in rows),entries=rows,symlinks_followed=False,deduplication='device/inode within one product; directory/link metadata excluded')

def version(row,output):
 with tempfile.TemporaryDirectory(prefix='hrns-payload-',dir='/tmp') as tmp:
  root=Path(tmp).resolve();policy=root/'policy.sb'
  policy.write_text(profile(row['read_paths'],[root]))
  argv=command(row['executable'],['--version'],policy)
  env=dict(HOME=str(root),TMPDIR=str(root),XDG_CONFIG_HOME=str(root/'config'),XDG_CACHE_HOME=str(root/'cache'),XDG_DATA_HOME=str(root/'data'),CODEX_HOME=str(root/'codex'),PATH=row['path'],TERM='dumb',NO_COLOR='1',LANG='en_US.UTF-8')
  started=time.monotonic();process=subprocess.Popen(argv,cwd=root,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)
  timed_out=False
  try:stdout,stderr=process.communicate(timeout=10)
  except subprocess.TimeoutExpired:
   timed_out=True;os.killpg(process.pid,signal.SIGKILL);stdout,stderr=process.communicate(timeout=3)
  wall=time.monotonic()-started
  try:os.killpg(process.pid,0);os.killpg(process.pid,signal.SIGKILL);group_absent=False
  except ProcessLookupError:group_absent=True
  result=dict(argv=[argv[0],'-f','<private policy>',row['executable'],'--version'],exit_code=process.returncode,timed_out=timed_out,wall_seconds=wall,process_group_absent=group_absent,output_truncated=len(stdout)>65536 or len(stderr)>65536,environment_keys=sorted(env),network='no endpoint allowed by sandbox',private_home=True)
  output.with_suffix('.stdout').write_bytes(stdout[:65536]);output.with_suffix('.stderr').write_bytes(stderr[:65536]);output.with_suffix('.sb').write_text(policy.read_text())
  result['accepted']=process.returncode==0 and not timed_out and group_absent and not result['output_truncated']
  output.with_suffix('.json').write_text(json.dumps(result,indent=2)+'\n');return result

def run(plan,out):
 out.mkdir(mode=0o700);rows={};manifests={}
 for name,row in plan['products'].items():
  assert digest(row['executable'])==row['executable_sha256']
  measured=inventory(row['payload_roots']);(out/(name+'-inventory.json')).write_text(json.dumps(measured,indent=2)+'\n')
  manifests[name]=measured;rows[name]=dict(payload={k:v for k,v in measured.items() if k!='entries'},samples=[])
 for round_index,order in enumerate(plan['orders']):
  for name in order:
   row=plan['products'][name];result=version(row,out/f'{round_index}-{name}');rows[name]['samples'].append(result)
 for name,row in plan['products'].items():
  assert digest(row['executable'])==row['executable_sha256']
  assert inventory(row['payload_roots'])==manifests[name],name
  samples=rows[name]['samples']
  rows[name]['all_versions_accepted']=all(r['accepted'] for r in samples)
  if rows[name]['all_versions_accepted']:rows[name]['median_version_wall_seconds']=sorted(r['wall_seconds'] for r in samples)[len(samples)//2]
 report=dict(kind='installed_payload_version_v2',rows=rows,external_model_requests=0,scope=plan['scope']);(out/'result.json').write_text(json.dumps(report,indent=2)+'\n')
 return report
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--plan',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();run(json.loads(a.plan.read_text()),a.out.resolve())
