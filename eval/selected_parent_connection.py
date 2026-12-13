"""Freeze current native connection metadata; never read/copy credentials."""
import hashlib,json,os,stat
from pathlib import Path


def capture(home=None):
    home=Path(home) if home is not None else Path.home()
    path=home/'.local/share/hrns-control/auth/selected-connection.json'
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        s=os.fstat(fd)
        if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.getuid() or s.st_mode&0o077 or s.st_size>4096:
            raise ValueError('unsafe connection selection metadata')
        raw=os.read(fd,4097)
    finally:os.close(fd)
    if len(raw)>4096:raise ValueError('connection metadata bound')
    value=json.loads(raw);identifier=value.get('id') if isinstance(value,dict) else None
    # This explicit route is for independently saved native ChatGPT profiles.
    # Legacy and Claude client registrations retain their own separate contracts.
    if not isinstance(identifier,str) or len(identifier)!=32 or any(c not in '0123456789abcdef' for c in identifier):
        raise ValueError('saved native connection required')
    profile=home/'.local/share/hrns-control/connections'/identifier
    s=profile.lstat()
    if not stat.S_ISDIR(s.st_mode) or s.st_uid!=os.getuid() or s.st_mode&0o077:
        raise ValueError('unsafe connection profile directory')
    return dict(version=1,id=identifier,selection_sha256=hashlib.sha256(raw).hexdigest())


def auth_directory(binding,home=None):
    if type(binding) is not dict or set(binding)!={'version','id','selection_sha256'} or type(binding['version']) is not int or binding['version']!=1:
        raise ValueError('invalid connection binding')
    if capture(home)!=binding:raise ValueError('selected connection changed since registration')
    home=Path(home) if home is not None else Path.home()
    return home/'.local/share/hrns-control/connections'/binding['id']
