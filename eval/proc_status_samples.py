"""Strict summaries of parent-captured native-worker procfs frames (not final peaks)."""
import re

def summarize(raw):
    result=dict(valid=False,samples=0,observed_hwm_kib=None,observed_rss_kib=None,observed_vmsize_kib=None)
    if not isinstance(raw,bytes) or len(raw)>8*1024*1024:return result
    try:text=raw.decode('ascii')
    except UnicodeError:return result
    current=None;rows=[];pids=set();bad=False
    for line in text.splitlines():
        header=re.fullmatch(r'@@ sample pid=([0-9]{1,12})',line)
        if header:
            if current is not None:bad=True
            current=[];pids.add(int(header[1]));continue
        if line=='@@ end':
            if current is None:bad=True;continue
            if '@@ vanished' not in current:
                values={}
                for field in current:
                    match=re.fullmatch(r'(VmHWM|VmRSS|VmSize):\s*([0-9]{1,12}) kB',field)
                    if match:
                        if match[1] in values:bad=True
                        values[match[1]]=int(match[2])
                zombie=any(re.fullmatch(r'State:\s*Z.*',field) for field in current)
                if not zombie:
                    if len(values)!=3:bad=True
                    else:rows.append(values)
            current=None;continue
        if current is None:
            if line:bad=True
        else:
            if line.startswith('@@ ') and line!='@@ vanished':bad=True
            current.append(line)
    if current is not None or len(pids)>1 or not rows or bad:return result
    return dict(valid=True,samples=len(rows),observed_hwm_kib=max(r['VmHWM'] for r in rows),
        observed_rss_kib=max(r['VmRSS'] for r in rows),observed_vmsize_kib=max(r['VmSize'] for r in rows))

def limits_applied(raw,vmem_kib,cpu_seconds):
    if (not isinstance(raw,bytes) or len(raw)>16384 or type(vmem_kib) is not int or type(cpu_seconds) is not int
        or vmem_kib<=0 or cpu_seconds<=0):return False
    try:lines=raw.decode('ascii').splitlines()
    except UnicodeError:return False
    for name,expected,unit in [('Max cpu time',cpu_seconds,'seconds'),('Max address space',vmem_kib*1024,'bytes')]:
        found=[re.fullmatch(re.escape(name)+r'\s+([0-9]{1,12})\s+([0-9]{1,12})\s+'+unit+r'\s*',line) for line in lines if line.startswith(name)]
        if len(found)!=1 or found[0] is None or any(int(n)!=expected for n in found[0].groups()):return False
    return True
