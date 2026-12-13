"""P7 whole-topology resource bounds on the two-physical-host coordinator topology:
authority + node-b on rpi-zero2-01, node-a on this Mac over pinned real SSH.

Every authority and Pi client process runs under prlimit hard limits (address
space, open files, CPU seconds, file size). The control drives ROUNDS of ownership
handoff (acquire / check / renew / release alternating node-a and node-b), then a
negative control lowers the authority address-space limit and requires fail-closed
refusal with byte-identical ownership records. Also records distribution size,
authority storage bytes, Pi tmpfs free space before/after and per-request latency.
No model inference. Runs once.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import statistics
import subprocess
import tempfile
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
LEASE_MS = 10000
ROUNDS = 10
LIMITS = dict(as_bytes=256 * 1024 * 1024, nofile=64, cpu_seconds=10, fsize_bytes=4 * 1024 * 1024)
LOW_AS = 4 * 1024 * 1024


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
    pins = set()
    for value in meta.get('known_hosts') or []:
        for path in (Path(p).expanduser() for p in shlex.split(value)):
            if path.is_file():
                found = ''.join(subprocess.run(['ssh-keygen', '-F', q, '-f', str(path)], capture_output=True, text=True,
                                               timeout=8).stdout for q in (host, 'rpi-zero2-01'))
                for line in found.splitlines():
                    f = line.split()
                    if line and not line.startswith('#') and len(f) >= 3 and not f[0].startswith('@'):
                        pins.add(f'{f[1]} {f[2]}')
    owner = uuid.uuid4().hex
    remote = '/tmp/hrns-topology-' + owner
    service = 'topology-' + owner[:16]
    cache = Path.home() / 'Library/Caches/agent-worktrees/hrns/topology-bounds'
    cache.mkdir(parents=True, exist_ok=True)
    base = Path(tempfile.mkdtemp(prefix='ctl-', dir=cache)).resolve()
    started = time.monotonic()
    report = dict(kind='p7_topology_bounds_real_ssh_v1', plan_sha256=digest(args.plan), physical_hosts=2,
                  model_inference=False, model_cost_usd=0, limits=LIMITS, rounds=ROUNDS, lease_ms=LEASE_MS,
                  passed=False, cleanup_confirmed=False)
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

        stage = 'measure-before'
        report['pi_tmp_free_kib_before'] = int(remote_sh("df -k /tmp | awk 'NR==2{print $4}'"))
        report['pi_mem_available_kib_before'] = int(remote_sh("awk '/MemAvailable/{print $2}' /proc/meminfo"))
        stage = 'create-owned-namespace'
        remote_sh(f'umask 077; mkdir -m 700 {remote} {remote}/authority {remote}/client-b && printf %s {owner} > {remote}/owner')
        created = True
        stage = 'distribute-binary'
        t = time.monotonic()
        with binary.open('rb') as stream:
            remote_sh(f'cat > {remote}/hrns && chmod 500 {remote}/hrns', stream=stream, timeout=180)
        report['distribution'] = dict(binary_bytes=binary.stat().st_size, upload_seconds=round(time.monotonic() - t, 2),
                                      bound_bytes=64 * 1024 * 1024)
        if remote_sh(f'sha256sum {remote}/hrns').split()[0].decode() != plan['linux_binary_sha256']:
            raise RuntimeError('remote binary hash differs')
        stage = 'provision'
        keys = {n: os.urandom(32) for n in ('node-a', 'node-b')}
        for node, key in keys.items():
            remote_sh(f'cat > {remote}/{node}.key && chmod 600 {remote}/{node}.key', body=key)
        registry = dict(version=2, service_id=service,
                        nodes={n: dict(key_file=f'{remote}/{n}.key', workspaces=['workspace']) for n in keys})
        remote_sh(f'cat > {remote}/registry.json && chmod 600 {remote}/registry.json', body=json.dumps(registry).encode())
        limit = (f'--nofile={LIMITS["nofile"]} --cpu={LIMITS["cpu_seconds"]} --fsize={LIMITS["fsize_bytes"]}')
        # The authority address-space limit is read at run time so the negative control can lower it
        # without changing pinned program bytes.
        authority = (f'exec prlimit --as=$(cat {remote}/as) {limit} {remote}/hrns coordinator-rpc '
                     f'{remote}/authority {remote}/registry.json')
        remote_sh(f'printf %s {LIMITS["as_bytes"]} > {remote}/as && '
                  f"printf '#!/bin/sh\\n%s\\n' {shlex.quote(authority)} > {remote}/authority-rpc && "
                  f'chmod 500 {remote}/authority-rpc && printf unused > {remote}/none-identity && '
                  f'printf unused > {remote}/none-pins && chmod 600 {remote}/none-identity {remote}/none-pins')
        policy_b = dict(version=1, node_id='node-b', service_id=service, program=f'{remote}/authority-rpc',
                        host='localhost', port=22, user=user, identity_file=f'{remote}/none-identity',
                        known_hosts_file=f'{remote}/none-pins', key_file=f'{remote}/node-b.key', seconds=5)
        remote_sh(f'cat > {remote}/policy-b.json && chmod 600 {remote}/policy-b.json && '
                  f'{remote}/hrns coordinator-client-init {remote}/client-b {remote}/policy-b.json',
                  body=json.dumps(policy_b).encode())
        program = base / 'ssh-program'
        program.write_text(f'#!/bin/sh\nexec /usr/bin/ssh "$@" {remote}/authority-rpc\n')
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
        if subprocess.run([str(args.host_binary), 'coordinator-client-init', str(client_a), str(policy_a)],
                          capture_output=True, timeout=15).returncode:
            raise RuntimeError('node-a client init failed')
        latencies = dict(a=[], b=[])

        def a(request):
            t0 = time.monotonic()
            r = subprocess.run([str(args.host_binary), 'coordinator-client', str(client_a), str(policy_a)],
                               input=json.dumps(request).encode() + b'\n', capture_output=True, timeout=30)
            latencies['a'].append(time.monotonic() - t0)
            return json.loads(r.stdout.partition(b'\n')[0])['result'] if r.returncode == 0 else None

        def b(request):
            t0 = time.monotonic()
            r = subprocess.run([*pinned, f'prlimit --as={LIMITS["as_bytes"]} {limit} {remote}/hrns coordinator-client '
                                f'{remote}/client-b {remote}/policy-b.json'],
                               input=json.dumps(request).encode() + b'\n', capture_output=True, timeout=30)
            latencies['b'].append(time.monotonic() - t0)
            return json.loads(r.stdout.partition(b'\n')[0])['result'] if r.returncode == 0 else None

        def records():
            return [l for l in remote_sh(f'cd {remote}/authority/.hrns && sha256sum *.json').decode().splitlines()
                    if 'rpc-counter-' not in l]

        acquire = lambda floor: dict(operation='acquire', workspace_id='workspace', lease_ms=LEASE_MS, minimum_generation=floor)
        tok = lambda op, g: dict(operation=op, workspace_id='workspace', generation=g['generation'], token=g['token'])

        stage = 'bounded-handoff-rounds'
        generation, failures = 0, []
        for index in range(ROUNDS):
            side = a if index % 2 == 0 else b
            g = side(acquire(generation))
            ok = bool(g and g['generation'] > generation)
            ok = ok and side(tok('check', g)) is not None
            ok = ok and side(dict(tok('renew', g), lease_ms=LEASE_MS)) is not None
            ok = ok and side(tok('release', g)) is not None
            if not ok:
                failures.append(index)
            if g:
                generation = g['generation']
        report['handoff'] = dict(rounds=ROUNDS, failed_rounds=failures, final_generation=generation)

        stage = 'negative-control-low-address-space'
        before = records()
        remote_sh(f'printf %s {LOW_AS} > {remote}/as')
        refused_a = a(acquire(generation)) is None
        refused_b = b(acquire(generation)) is None
        remote_sh(f'printf %s {LIMITS["as_bytes"]} > {remote}/as')
        unchanged = records() == before
        restored = a(acquire(generation))
        report['negative_control'] = dict(low_as_bytes=LOW_AS, a_refused=refused_a, b_refused=refused_b,
                                          records_unchanged=unchanged,
                                          restored_generation=restored and restored['generation'])
        stage = 'measure-after'
        report['authority_storage_bytes'] = int(remote_sh(f'du -sb {remote}/authority | cut -f1'))
        report['pi_tmp_free_kib_after_including_binary'] = int(remote_sh("df -k /tmp | awk 'NR==2{print $4}'"))
        report['pi_mem_available_kib_after'] = int(remote_sh("awk '/MemAvailable/{print $2}' /proc/meminfo"))
        report['latency_seconds'] = {k: dict(n=len(v), median=round(statistics.median(v), 3), max=round(max(v), 3))
                                     for k, v in latencies.items() if v}
        report['passed'] = bool(not failures and generation >= ROUNDS and refused_a and refused_b and unchanged
                                and restored and restored['generation'] > generation
                                and report['distribution']['binary_bytes'] <= 64 * 1024 * 1024
                                and report['authority_storage_bytes'] <= LIMITS['fsize_bytes'])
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
