"""Isolated stock CLI grader backend; no generated executable runs on host."""
import base64,json,re,sys,tempfile,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from container_worker import Docker,Workspace,ContainerError

# Executed only by the trusted volume lease. No evaluator answers/credentials are
# mounted; parent paths are traversed with dirfds/no-follow after command cleanup.
IO = r'''
import base64,hashlib,json,os,stat,sys
r=json.load(sys.stdin);fd=None;directory=None
try:
 parts=r['path'].split('/')
 if not parts or any(p in ['','.', '..'] or len(p)>128 or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.-' for c in p) for p in parts):raise ValueError('unsafe')
 directory=os.open('/workspace',os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
 for part in parts[:-1]:
  try:nextfd=os.open(part,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=directory)
  except FileNotFoundError:
   if r['op']!='write':raise
   os.mkdir(part,0o700,dir_fd=directory);nextfd=os.open(part,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=directory)
  os.close(directory);directory=nextfd
 flags=os.O_NOFOLLOW|os.O_NONBLOCK|(os.O_WRONLY|os.O_CREAT if r['op']=='write' else os.O_RDONLY)
 fd=os.open(parts[-1],flags,0o600,dir_fd=directory);before=os.fstat(fd)
 if not stat.S_ISREG(before.st_mode) or before.st_nlink!=1:raise ValueError('unsafe')
 if r['op']=='write':
  raw=base64.b64decode(r['raw'],validate=True)
  if len(raw)>2097152:raise ValueError('limit')
  os.ftruncate(fd,0)
  while raw:
   n=os.write(fd,raw);raw=raw[n:]
  result={'written':True}
 else:
  limit=33554432 if r['op']=='sha' else 2097152
  if before.st_size>limit:raise ValueError('limit')
  digest=hashlib.sha256();chunks=[];total=0
  while True:
   raw=os.read(fd,65536)
   if not raw:break
   total+=len(raw)
   if total>limit:raise ValueError('limit')
   digest.update(raw)
   if r['op']!='sha':chunks.append(raw)
  after=os.fstat(fd)
  if (before.st_size,before.st_mtime_ns,before.st_ctime_ns,before.st_ino)!=(after.st_size,after.st_mtime_ns,after.st_ctime_ns,after.st_ino) or total!=before.st_size:raise ValueError('changed')
  result={'sha256':digest.hexdigest(),'bytes':total}
  if r['op']!='sha':result['raw']=base64.b64encode(b''.join(chunks)).decode()
except FileNotFoundError:result={'missing':True}
except (OSError,ValueError,KeyError):result={'error':'unsafe_or_unreadable'}
finally:
 if fd is not None:os.close(fd)
 if directory is not None:os.close(directory)
print(json.dumps(result))
'''
class SubjectInvalid(RuntimeError):pass
class SubjectLimit(SubjectInvalid):pass
class IsolatedStock:
 def __init__(self,root,directory,image,docker):
  self.directory=Path(directory);self.directory.mkdir(mode=0o700);private=self.directory/'private';private.mkdir(mode=0o700)
  self.docker=Docker(docker);self.docker.inspect(image);self.image=image;self.records=[];self.workspace=None;self.binary=None
  self.ids=[];self.cleanup=False
  try:
   self.workspace=Workspace(self.docker,image,private,mib=32,inodes=4096,lease_memory_mib=64);self.ids.append(self.workspace.anchor)
   self.workspace.seed(root)
   result=self.execute(['rustc','--edition=2021','src/main.rs','-o','stockctl'],20)
   if result['exit_code'] in [125,126,127]:raise ContainerError('compiler unavailable')
   if result['exit_code']!=0:raise SubjectInvalid('compile_failed')
   self.binary=self.io('sha','stockctl')
   if 'sha256' not in self.binary:raise SubjectInvalid('compiled_binary_unreadable')
  except Exception:
   self.close();raise
 def io(self,op,path,raw=None):
  body=dict(op=op,path=path)
  if raw is not None:body['raw']=base64.b64encode(raw).decode()
  self.workspace.verify()
  with tempfile.TemporaryFile(dir=self.workspace.directory) as stream:
   stream.write(json.dumps(body).encode());stream.seek(0)
   reply=json.loads(self.docker.run(['exec','-i',self.workspace.anchor,'/usr/bin/python3','-I','-S','-c',IO],input_file=stream,timeout=10))
  if reply.get('error'):raise SubjectInvalid('unsafe_or_unreadable_file')
  if op=='write' and reply.get('written') is not True:raise ContainerError('fixture write failed')
  return reply
 def write(self,path,raw):self.io('write',path,raw)
 def read(self,path):
  result=self.io('read',path)
  if result.get('missing'):return None
  return base64.b64decode(result['raw'],validate=True)
 def execute(self,argv,wall):
  result=self.workspace.tool(dict(argv=argv,timeout_secs=wall,output_limit=16384),self.image,deadline=time.monotonic()+30)
  self.ids.append(result['container']);self.records.append(dict(argv=argv,result=result))
  (self.directory/f'command-{len(self.records)-1}.json').write_text(json.dumps(self.records[-1],indent=2)+'\n')
  if result.get('timed_out') or result.get('truncated'):raise SubjectLimit('candidate_timeout_or_output_limit')
  if type(result.get('exit_code')) is not int or result.get('error_type'):raise ContainerError('execution unavailable')
  return result
 def run(self,argv):
  result=self.execute(['./stockctl',*argv],3)
  return dict(exit_code=result['exit_code'],stdout=result['stdout'].encode(),stderr=result['stderr'].encode(),timed_out=result['timed_out'],truncated=result['truncated'])
 def close(self):
  if self.cleanup:return
  error=None
  try:
   if self.workspace and self.binary and self.io('sha','stockctl')!=self.binary:error=SubjectInvalid('compiled_binary_changed')
  finally:
   if self.workspace:self.workspace.close()
   self.cleanup=True
   (self.directory/'cleanup.json').write_text(json.dumps(dict(confirmed=True,containers=self.ids,volume=None if not self.workspace else self.workspace.name),indent=2)+'\n')
  if error:raise error
