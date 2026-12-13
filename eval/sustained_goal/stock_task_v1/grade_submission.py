"""Operational stock submission gate: protected seed bytes plus isolated CLI grade."""
import json,os,stat
from pathlib import Path
if __package__:
 from .grade import grade
 from .oracle import BASE
 from .isolated import IsolatedStock,SubjectInvalid
else:
 from grade import grade
 from oracle import BASE
 from isolated import IsolatedStock,SubjectInvalid

def protected(root,name):
 expected=(BASE/'seed'/name).read_bytes();directory=descriptor=None
 try:
  directory=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
  parts=name.split('/')
  for part in parts[:-1]:
   nextfd=os.open(part,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=directory);os.close(directory);directory=nextfd
  descriptor=os.open(parts[-1],os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=directory);before=os.fstat(descriptor)
  if not stat.S_ISREG(before.st_mode) or before.st_nlink!=1 or before.st_size!=len(expected):return False
  raw=bytearray()
  while len(raw)<=len(expected):
   chunk=os.read(descriptor,len(expected)+1-len(raw))
   if not chunk:break
   raw.extend(chunk)
  after=os.fstat(descriptor)
  return bytes(raw)==expected and (before.st_size,before.st_mtime_ns,before.st_ctime_ns,before.st_ino)==(after.st_size,after.st_mtime_ns,after.st_ctime_ns,after.st_ino)
 except OSError:return False
 finally:
  if descriptor is not None:os.close(descriptor)
  if directory is not None:os.close(directory)

def assess(root,out,stage,image,docker):
 out=Path(out);out.mkdir(mode=0o700);backend=None
 checks={name:protected(root,name) for name in ['Cargo.toml','tests/public.rs']}
 result=dict(stage=stage,protected_inputs=checks,accepted=False,measured=True,cleanup_confirmed=True)
 if all(checks.values()):
  try:
   backend=IsolatedStock(root,out/'execution',image,docker);result.update(grade(backend,stage))
  except SubjectInvalid as error:result.update(accepted=False,reason=str(error))
  except Exception as error:result.update(measured=False,accepted=False,error_type=type(error).__name__)
  finally:
   if backend:
    try:backend.close()
    except SubjectInvalid as error:result.update(accepted=False,reason=str(error))
    except Exception as error:result.update(measured=False,accepted=False,cleanup_error=type(error).__name__)
   receipt=out/'execution/cleanup.json'
   result['cleanup_confirmed']=receipt.exists() and json.loads(receipt.read_text()).get('confirmed') is True
   if not result['cleanup_confirmed']:result.update(measured=False,accepted=False)
 else:result['reason']='protected_inputs_changed'
 (out/'grade.json').write_text(json.dumps(result,indent=2)+'\n');return result
