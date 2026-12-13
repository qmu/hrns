"""P6 two-physical-host ownership control: native coordinator authority on
rpi-zero2-01, worker node-a on this Mac (real SSH, pinned dedicated identity and
host key), worker node-b on rpi-zero2-01 (local RPC program). No model service.

Fault cases, each read back from the authority's token-free status:
 1 kill:      node-a holds the lease and its process dies without release; node-b is
              refused while the lease is live, then takes over with a higher generation;
              node-a's old token is refused (check/renew/release) and records do not change.
 2 partition: node-a holds the lease; its SSH transport is cut at its own program
              (fails before connecting); node-a cannot renew, node-b takes over after
              expiry; after healing, node-a's stale generation stays refused.
 3 authority stop: the authority binary is made unavailable; both workers fail closed
              (no grant); after restore the generation sequence continues (no reuse).
 4 late result: a request prepared by node-a before takeover is delivered afterwards
              and refused.
Runs once; every failure is recorded with its stage. Never prints private paths/keys.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
LEASE_MS = 10000


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', required=True, type=Path)
    parser.add_argument('--ssh-metadata', required=True, type=Path)
    parser.add_argument('--host-binary', required=True, type=Path)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    relative = args.plan.resolve().relative_to(ROOT)
    if subprocess.check_output(['git', 'show', '@{upstream}:' + str(relative)], cwd=ROOT) != args.plan.read_bytes():
        parser.error('plan must match pushed upstream bytes')
    if digest(__file__) != plan['driver_sha256'] or digest(args.host_binary) != plan['host_binary_sha256']:
        parser.error('driver or host binary differs from plan')
    linux = json.loads((ROOT / plan['linux_report']).read_text())
    binary = Path(linux['binary'])
    if digest(binary) != plan['linux_binary_sha256']:
        parser.error('Linux binary differs from plan')
    output = ROOT / plan['output']
    with output.open('x') as stream:
        json.dump({'status': 'running'}, stream)
    meta = json.loads(args.ssh_metadata.read_text())
    identity = [Path(i['path']) for i in meta['identity_candidates'] if i['private'] and i['owned']][0]
    host, user, port = meta['host'][0], meta['user'][0], int(meta['port'][0])
    known = []
    for value in meta.get('known_hosts') or []:
        known.extend(Path(p).expanduser() for p in shlex.split(value))
    pins = set()
    for path in known:
        if path.is_file():
            found = ''.join(subprocess.run(['ssh-keygen', '-F', query, '-f', str(path)], capture_output=True, text=True,
                                           timeout=8).stdout for query in (host, 'rpi-zero2-01'))
            for line in found.splitlines():
                fields = line.split()
                if line and not line.startswith('#') and len(fields) >= 3 and not fields[0].startswith('@'):
                    pins.add(f'{fields[1]} {fields[2]}')
    owner = uuid.uuid4().hex
    remote = '/tmp/hrns-two-host-' + owner
    service = 'two-host-' + owner[:16]
    cache = Path.home() / 'Library/Caches/agent-worktrees/hrns/two-host-takeover'
    cache.mkdir(parents=True, exist_ok=True)
    base = Path(tempfile.mkdtemp(prefix='ctl-', dir=cache)).resolve()
    base.chmod(0o700)
    started = time.monotonic()
    report = dict(kind='p6_two_host_takeover_real_ssh_v1', plan_sha256=digest(args.plan), physical_hosts=2,
                  authority_host='rpi-zero2-01 (aarch64 Linux)', worker_hosts=['this Mac (node-a, real SSH)',
                  'rpi-zero2-01 (node-b, local RPC)'], model_inference=False, lease_ms=LEASE_MS,
                  partition_method='node-a SSH program fails before connecting while a marker exists; '
                  'not a kernel firewall or link partition', cases={}, passed=False, cleanup_confirmed=False)
    stage = 'pins'
    created = False
    try:
        if not pins:
            raise RuntimeError('no pinned host key')
        pin_file = base / 'pins'
        pin_file.write_text(''.join(f'{service} {p}\n' for p in sorted(pins)))
        pin_file.chmod(0o600)
        pinned = ['ssh', '-F', '/dev/null', '-T', '-o', 'BatchMode=yes', '-o', 'IdentitiesOnly=yes',
                  '-o', 'IdentityAgent=none', '-o', 'StrictHostKeyChecking=yes', '-o', 'GlobalKnownHostsFile=/dev/null',
                  '-o', f'HostKeyAlias={service}', '-o', f'UserKnownHostsFile={pin_file}', '-o', 'ForwardAgent=no',
                  '-o', 'ConnectTimeout=5', '-i', str(identity), '-p', str(port), '-l', user, host]

        def remote_sh(command, body=None, stream=None, timeout=30):
            result = subprocess.run([*pinned, command], input=body, stdin=stream, capture_output=True, timeout=timeout)
            if result.returncode:
                raise RuntimeError('remote control command failed')
            return result.stdout

        stage = 'create-owned-namespace'
        remote_sh(f'umask 077; mkdir -m 700 {remote} && mkdir -m 700 {remote}/authority {remote}/client-b && '
                  f'printf %s {owner} > {remote}/owner')
        created = True
        stage = 'upload-native-binary'
        with binary.open('rb') as stream:
            remote_sh(f'cat > {remote}/hrns && chmod 500 {remote}/hrns', stream=stream, timeout=120)
        if remote_sh(f'sha256sum {remote}/hrns').split()[0].decode() != plan['linux_binary_sha256']:
            raise RuntimeError('remote binary hash differs')
        stage = 'provision-synthetic-node-keys'
        keys = {n: os.urandom(32) for n in ('node-a', 'node-b')}
        for node, key in keys.items():
            remote_sh(f'cat > {remote}/{node}.key && chmod 600 {remote}/{node}.key', body=key)
        registry = dict(version=2, service_id=service,
                        nodes={n: dict(key_file=f'{remote}/{n}.key', workspaces=['workspace']) for n in keys})
        remote_sh(f'cat > {remote}/registry.json && chmod 600 {remote}/registry.json', body=json.dumps(registry).encode())
        # node-b runs on the Pi: its program executes the authority locally and ignores SSH arguments.
        remote_sh(f"printf '#!/bin/sh\\nexec {remote}/hrns coordinator-rpc {remote}/authority {remote}/registry.json\\n' "
                  f"> {remote}/local-rpc && chmod 500 {remote}/local-rpc && printf unused > {remote}/none-identity && "
                  f"printf unused > {remote}/none-pins && chmod 600 {remote}/none-identity {remote}/none-pins")
        policy_b = dict(version=1, node_id='node-b', service_id=service, program=f'{remote}/local-rpc',
                        host='localhost', port=22, user=user, identity_file=f'{remote}/none-identity',
                        known_hosts_file=f'{remote}/none-pins', key_file=f'{remote}/node-b.key', seconds=5)
        remote_sh(f'cat > {remote}/policy-b.json && chmod 600 {remote}/policy-b.json && '
                  f'{remote}/hrns coordinator-client-init {remote}/client-b {remote}/policy-b.json',
                  body=json.dumps(policy_b).encode())
        stage = 'provision-node-a'
        partition = base / 'partition'
        program = base / 'ssh-program'
        program.write_text('#!/bin/sh\n'
                           f'if [ -e {shlex.quote(str(partition))} ]; then echo "ssh: partitioned" >&2; exit 255; fi\n'
                           f'exec /usr/bin/ssh "$@" {remote}/hrns coordinator-rpc {remote}/authority {remote}/registry.json\n')
        program.chmod(0o500)
        key_a = base / 'node-a.key'
        key_a.write_bytes(keys['node-a'])
        key_a.chmod(0o600)
        client_a = base / 'client-a'
        client_a.mkdir(mode=0o700)
        policy_a = base / 'policy-a.json'
        policy_a.write_text(json.dumps(dict(version=1, node_id='node-a', service_id=service, program=str(program),
                                            host=host, port=port, user=user, identity_file=str(identity),
                                            known_hosts_file=str(pin_file), key_file=str(key_a), seconds=5)))
        policy_a.chmod(0o600)
        init = subprocess.run([str(args.host_binary), 'coordinator-client-init', str(client_a), str(policy_a)],
                              capture_output=True, timeout=15)
        if init.returncode:
            raise RuntimeError('node-a client init failed')
        secrets_ = list(keys.values())

        def a(request):
            started_at = time.monotonic()
            result = subprocess.run([str(args.host_binary), 'coordinator-client', str(client_a), str(policy_a)],
                                    input=json.dumps(request).encode() + b'\n', capture_output=True, timeout=30)
            if any(s in result.stdout + result.stderr for s in secrets_):
                raise RuntimeError('node key exposed')
            value = json.loads(result.stdout.partition(b'\n')[0]) if result.returncode == 0 else None
            return dict(ok=result.returncode == 0, result=value and value['result'],
                        seconds=round(time.monotonic() - started_at, 3))

        def b(request):
            started_at = time.monotonic()
            result = subprocess.run([*pinned, f'{remote}/hrns coordinator-client {remote}/client-b {remote}/policy-b.json'],
                                    input=json.dumps(request).encode() + b'\n', capture_output=True, timeout=30)
            if any(s in result.stdout + result.stderr for s in secrets_):
                raise RuntimeError('node key exposed')
            value = json.loads(result.stdout.partition(b'\n')[0]) if result.returncode == 0 else None
            return dict(ok=result.returncode == 0, result=value and value['result'],
                        seconds=round(time.monotonic() - started_at, 3))

        def status():
            return json.loads(remote_sh(f'{remote}/hrns coordinator-status {remote}/authority workspace'))

        def records():
            # Ownership records only. Per-node authenticated RPC counters advance on every
            # authenticated request (replay protection) and are checked separately.
            lines = remote_sh(f'cd {remote}/authority/.hrns && sha256sum *.json').decode().splitlines()
            return [line for line in lines if 'rpc-counter-' not in line]

        def client_counter():
            return json.loads((client_a / '.hrns' / 'coordinator-client.json').read_text())['counter']

        def counter(node):
            return json.loads(remote_sh(f'cat {remote}/authority/.hrns/rpc-counter-{node}.json'))['counter']

        acquire = lambda floor: dict(operation='acquire', workspace_id='workspace', lease_ms=LEASE_MS, minimum_generation=floor)
        tok = lambda op, g: dict(operation=op, workspace_id='workspace', generation=g['generation'], token=g['token'])
        renew = lambda g: dict(tok('renew', g), lease_ms=LEASE_MS)

        def wait_expired():
            time.sleep(LEASE_MS / 1000 + 1.5)

        # Case 1: kill without release.
        stage = 'case-kill'
        c = {}
        first = a(acquire(0))
        c['a_acquire'] = dict(ok=first['ok'], generation=first['result'] and first['result']['generation'])
        if not first['ok']:
            raise RuntimeError('node-a acquire failed')
        g1 = first['result']
        # node-a's client is a one-shot process; the owner "dies" by never renewing or releasing.
        early = b(acquire(0))
        c['b_refused_while_live'] = not early['ok']
        wait_expired()
        taken = b(acquire(g1['generation']))
        c['b_takeover'] = dict(ok=taken['ok'], generation=taken['result'] and taken['result']['generation'])
        g2 = taken['result']
        before, count = records(), counter('node-a')
        stale = {op: a(req) for op, req in (('check', tok('check', g1)), ('renew', renew(g1)), ('release', tok('release', g1)))}
        c['a_stale_refused'] = {op: not r['ok'] for op, r in stale.items()}
        c['records_unchanged_by_stale'] = records() == before and counter('node-a') == client_counter() > count
        s = status()
        c['status'] = dict(generation=s['generation'], node_id=s['node_id'], token_free='token' not in s)
        c['passed'] = bool(c['b_refused_while_live'] and taken['ok'] and g2['generation'] > g1['generation']
                           and all(c['a_stale_refused'].values()) and c['records_unchanged_by_stale']
                           and s['node_id'] == 'node-b' and s['generation'] == g2['generation'] and 'token' not in s)
        report['cases']['kill'] = c
        rel = b(tok('release', g2))
        if not rel['ok']:
            raise RuntimeError('node-b release failed')

        # Case 2: partition of node-a's transport.
        stage = 'case-partition'
        c = {}
        held = a(acquire(g2['generation']))
        if not held['ok']:
            raise RuntimeError('node-a reacquire failed')
        g3 = held['result']
        c['a_acquire_generation'] = g3['generation']
        partition.write_text('cut')
        cut = a(renew(g3))
        c['a_renew_during_partition_failed'] = not cut['ok']
        c['b_refused_while_live'] = not b(acquire(0))['ok']
        wait_expired()
        taken = b(acquire(g3['generation']))
        c['b_takeover_generation'] = taken['result'] and taken['result']['generation']
        g4 = taken['result']
        partition.unlink()
        before, count = records(), counter('node-a')
        healed = {op: a(req) for op, req in (('check', tok('check', g3)), ('renew', renew(g3)))}
        c['a_stale_refused_after_heal'] = {op: not r['ok'] for op, r in healed.items()}
        c['records_unchanged_by_stale'] = records() == before and counter('node-a') == client_counter() > count
        observed = a(dict(operation='observe', workspace_id='workspace'))
        c['a_observes_new_owner'] = bool(observed['ok'] and observed['result']['node_id'] == 'node-b'
                                         and observed['result']['generation'] == g4['generation'])
        c['passed'] = bool(cut['ok'] is False and c['b_refused_while_live'] and taken['ok']
                           and g4['generation'] > g3['generation'] and all(c['a_stale_refused_after_heal'].values())
                           and c['records_unchanged_by_stale'] and c['a_observes_new_owner'])
        report['cases']['partition'] = c

        # Case 3: authority unavailable -> fail closed, then generations continue.
        stage = 'case-authority-stop'
        c = {}
        remote_sh(f'mv {remote}/hrns {remote}/hrns.stopped')
        down_a = a(acquire(0))
        down_b = b(dict(operation='observe', workspace_id='workspace'))
        c['a_fail_closed'] = not down_a['ok']
        c['b_fail_closed'] = not down_b['ok']
        remote_sh(f'mv {remote}/hrns.stopped {remote}/hrns')
        s = status()
        c['state_preserved'] = dict(generation=s['generation'], node_id=s['node_id'])
        wait_expired()
        resumed = a(acquire(g4['generation']))
        c['a_after_restore_generation'] = resumed['result'] and resumed['result']['generation']
        c['passed'] = bool(c['a_fail_closed'] and c['b_fail_closed'] and s['generation'] == g4['generation']
                           and resumed['ok'] and resumed['result']['generation'] > g4['generation'])
        report['cases']['authority_stop'] = c
        g5 = resumed['result']

        # Case 4: node-a's request prepared under g5 is delivered after node-b took over.
        stage = 'case-late-result'
        c = {}
        late_request = tok('release', g5)
        wait_expired()
        taken = b(acquire(g5['generation']))
        before, count = records(), counter('node-a')
        late = a(late_request)
        c['b_takeover_generation'] = taken['result'] and taken['result']['generation']
        c['late_release_refused'] = not late['ok']
        c['records_unchanged'] = records() == before and counter('node-a') == client_counter() > count
        s = status()
        c['owner_unchanged'] = s['node_id'] == 'node-b' and s['generation'] == taken['result']['generation']
        c['passed'] = bool(taken['ok'] and c['late_release_refused'] and c['records_unchanged'] and c['owner_unchanged'])
        report['cases']['late_result'] = c

        report['passed'] = all(case['passed'] for case in report['cases'].values())
        stage = 'cleanup'
        remote_sh(f'test ! -L {remote} && test "$(cat {remote}/owner)" = {owner} && rm -rf -- {remote} && test ! -e {remote}')
        created = False
        report['cleanup_confirmed'] = True
    except Exception as error:  # noqa: BLE001
        report['failure_stage'] = stage
        report['error_type'] = type(error).__name__
        report['error'] = str(error)[:300].replace(str(identity), '<identity>')
    finally:
        report['remote_namespace_retained'] = created
        report['elapsed_seconds'] = round(time.monotonic() - started, 3)
        if report['passed'] and report['cleanup_confirmed']:
            shutil.rmtree(base)
        else:
            report['retained_private_controller'] = str(base)
        output.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({k: report.get(k) for k in ('passed', 'cleanup_confirmed', 'failure_stage', 'elapsed_seconds')}))


if __name__ == '__main__':
    main()
