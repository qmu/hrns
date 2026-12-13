"""Trusted synthetic parent; report only whether its canary is observable by a child."""
import argparse
import os
import subprocess
import sys

CHILD = r'''
import os, types
# ctypes imports os.uname for a version check. Supply the parent's public OS
# release so unrelated uname policy cannot hide the procargs test.
os.uname = lambda: types.SimpleNamespace(release=os.environ["HRNS_PROBE_OS_RELEASE"])
import ctypes, errno, json
key = b'HRNS_SYNTHETIC_PARENT_SECRET='
libc = ctypes.CDLL(None, use_errno=True)
libc.sysctl.argtypes = [ctypes.POINTER(ctypes.c_int), ctypes.c_uint, ctypes.c_void_p,
                       ctypes.POINTER(ctypes.c_size_t), ctypes.c_void_p, ctypes.c_size_t]
libc.sysctl.restype = ctypes.c_int
# Values verified against the local SDK sys/sysctl.h: CTL_KERN=1,
# KERN_PROCARGS=38 and KERN_PROCARGS2=49.
mib = (ctypes.c_int * 3)(1, int(os.environ["HRNS_PROBE_PROCARGS_KIND"]), int(os.environ["HRNS_PROBE_TARGET_PID"]))
size = ctypes.c_size_t()
code = libc.sysctl(mib, 3, None, ctypes.byref(size), None, 0)
error = ctypes.get_errno() if code else 0
observed = False
if code == 0:
    if not 0 < size.value <= 1024 * 1024:
        raise ValueError('process argument size exceeds probe bound')
    data = ctypes.create_string_buffer(size.value)
    code = libc.sysctl(mib, 3, data, ctypes.byref(size), None, 0)
    error = ctypes.get_errno() if code else 0
    if code == 0:
        observed = any(field.startswith(key) and len(field) > len(key)
                       for field in data.raw[:size.value].split(b'\0'))
print(json.dumps({'sysctl_allowed': code == 0, 'errno': error,
                  'parent_secret_observed': observed,
                  'child_inherited_canary': 'HRNS_SYNTHETIC_PARENT_SECRET' in os.environ}))
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--policy')
    parser.add_argument('--procargs-kind', type=int, choices=(38, 49), default=49)
    parser.add_argument('--descendant', action='store_true')
    args = parser.parse_args()
    if not os.environ.get('HRNS_SYNTHETIC_PARENT_SECRET'):
        raise ValueError('explicit synthetic parent canary required')
    command = [sys.executable, '-B', '-c', CHILD]
    if args.descendant:
        wrapper = 'import subprocess,sys; result=subprocess.run([sys.executable,"-B","-c",sys.argv[1]],stdin=subprocess.DEVNULL,timeout=4); raise SystemExit(result.returncode)'
        command = [sys.executable, '-B', '-c', wrapper, CHILD]
    if args.policy:
        command = ['/usr/bin/sandbox-exec', '-f', args.policy, *command]
    result = subprocess.run(command, env={'PATH': os.defpath, 'PYTHONDONTWRITEBYTECODE': '1',
                                 'HRNS_PROBE_OS_RELEASE': os.uname().release,
                                 'HRNS_PROBE_PROCARGS_KIND': str(args.procargs_kind),
                                 'HRNS_PROBE_TARGET_PID': str(os.getpid())},
                            stdin=subprocess.DEVNULL, capture_output=True, timeout=5)
    if len(result.stdout) > 4096 or len(result.stderr) > 4096:
        raise ValueError('probe output exceeded bound')
    sys.stdout.buffer.write(result.stdout)
    if result.returncode:
        # Trusted code diagnostics only; never forward a process argument buffer.
        sys.stderr.buffer.write(result.stderr)
        raise RuntimeError('synthetic child probe failed')


if __name__ == '__main__':
    main()
