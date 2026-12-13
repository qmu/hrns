"""One read-only diagnostic of the strict pinned-SSH preflight that stopped the frozen
real-SSH control (native-remote-adoption-real-ssh-development-1). It does not replace
or re-grade that result. It creates no remote state, runs only `uname -m`, never
prints/stores raw stderr, key paths, user, host or key bytes, and never falls back to
another identity. Only fixed category labels and booleans are written.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time

CATEGORIES=[
    ('identity_passphrase_or_unreadable',(b'incorrect passphrase',b'Load key',b'bad permissions',b'invalid format')),
    ('host_key_mismatch_or_unknown',(b'Host key verification failed',b'REMOTE HOST IDENTIFICATION HAS CHANGED',b'No ED25519 host key',b'No RSA host key',b'No ECDSA host key')),
    ('auth_rejected',(b'Permission denied',)),
    ('network',(b'Connection refused',b'Connection timed out',b'No route to host',b'Could not resolve hostname',b'Network is unreachable')),
]

def classify(stderr):
    hits=[name for name,needles in CATEGORIES if any(n in stderr for n in needles)]
    return hits or ['unclassified']

def run(argv,timeout=12):
    started=time.monotonic()
    result=subprocess.run(argv,capture_output=True,timeout=timeout,stdin=subprocess.DEVNULL)
    return dict(exit=result.returncode,aarch64=result.stdout.strip()==b'aarch64',
        categories=classify(result.stderr) if result.returncode else [],
        seconds=round(time.monotonic()-started,3))

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--controller',required=True,type=Path)
    parser.add_argument('--output',required=True,type=Path)
    args=parser.parse_args()
    if args.output.exists():
        parser.error('output exists')
    meta=json.loads((args.controller/'ssh-metadata.json').read_text())
    pins=args.controller/'pins'
    identities=[Path(i['path']) for i in meta['identity_candidates'] if i['private'] and i['owned']]
    if len(identities)!=1 or not pins.is_file():
        parser.error('retained controller inputs incomplete')
    identity=identities[0];host=meta['host'][0];user=meta['user'][0];port=str(int(meta['port'][0]))
    report=dict(kind='native_remote_adoption_ssh_preflight_diagnostic_v1',
        diagnoses='native-remote-adoption-real-ssh-development-1 identity-preflight',
        frozen_result_unchanged=True,remote_state_created=False,model_inference=False,
        raw_stderr_stored=False,private_identity_copied=False,alternate_identity_fallback=False,
        driver_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    # Local-only key facts (no bytes emitted): readable, encrypted, public half present.
    report['identity_file_exists']=identity.is_file()
    if identity.is_file():
        mode=identity.stat().st_mode&0o777
        report['identity_mode_group_or_other_bits']=bool(mode&0o077)
        derived=subprocess.run(['ssh-keygen','-y','-P','','-f',str(identity)],capture_output=True,timeout=8,stdin=subprocess.DEVNULL)
        report['identity_loads_without_passphrase']=derived.returncode==0
    common=['ssh','-F','/dev/null','-T','-o','BatchMode=yes','-o','ConnectTimeout=5','-o','ForwardAgent=no',
        '-o','StrictHostKeyChecking=yes','-o','GlobalKnownHostsFile=/dev/null','-p',port,'-l',user]
    pinned=['-o','HostKeyAlias=test-service','-o','UserKnownHostsFile='+str(pins)]
    disk=['-o','IdentitiesOnly=yes','-o','IdentityAgent=none','-i',str(identity)]
    # Exactly the frozen probe, then one variant per axis. No variant authorizes use in the real control.
    report['probes']=dict(
        frozen_exact=run(common+pinned+disk+[host,'uname','-m']),
        pinned_hostkey_with_agent_only=run(common+pinned+['-o','IdentitiesOnly=yes','-i',str(identity),host,'uname','-m']),
    )
    args.output.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(dict(report,probes={k:v['categories'] or 'ok' for k,v in report['probes'].items()})))

if __name__=='__main__':
    main()
