"""Read only the local usage-pause bit; never authenticate, resume or infer."""
import json,os,stat
from pathlib import Path

def observe(auth_directory):
    path=Path(auth_directory)/'inference-pause.json';descriptor=None
    result=dict(blocked=True,state='unsafe_or_invalid',provider_availability_verified=False)
    try:
        descriptor=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        metadata=os.fstat(descriptor)
        if not stat.S_ISREG(metadata.st_mode) or metadata.st_uid!=os.getuid() or metadata.st_mode&0o077 or metadata.st_size>4096:return result
        value=json.loads(os.read(descriptor,4097))
        if not isinstance(value,dict) or set(value)!={'paused'} or type(value['paused']) is not bool:return result
        result.update(blocked=value['paused'],state='paused' if value['paused'] else 'not_paused')
    except FileNotFoundError:result.update(blocked=False,state='not_recorded')
    except (OSError,ValueError,UnicodeError):pass
    finally:
        if descriptor is not None:os.close(descriptor)
    return result
