"""P6/P7 follow-up on the two-physical-host coordinator topology with the user's
authorization to change rpi-zero2-01 settings:

P6 real partition: a kernel iptables rule on the Pi drops this Mac's SSH traffic.
The rule is installed together with a root transient timer that deletes it, so the
partition heals even if the controller loses access. While partitioned, node-a
(Mac) cannot renew; node-b (on the Pi, started before the cut as a user unit)
takes over after expiry on its own. After healing, node-a's stale generation is
refused and node-a observes node-b.

P7 host-level aggregate bound: every authority and Pi client process runs inside
one systemd user slice with CPUQuota and TasksMax (cgroup v2 cpu/pids; the Pi
kernel has the memory controller disabled, so memory stays a per-process
RLIMIT_AS). The control records the slice limits and that each authority process
ran inside the slice.

No model inference. Runs once; owned rule, units, slice and namespace removed.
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
HEAL_SECONDS = 45
SLICE = dict(cpu_quota='50%', tasks_max=32)
AS_BYTES = 256 * 1024 * 1024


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
    binary = Path(json.loads((ROOT / plan['linux_report']).read_text())['binary'])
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
    tag = owner[:12]
    remote = '/tmp/hrns-partition-' + owner
    service = 'partition-' + owner[:16]
    slice_name = f'hrns-p7-{tag}.slice'
    cache = Path.home() / 'Library/Caches/agent-worktrees/hrns/real-partition'
    cache.mkdir(parents=True, exist_ok=True)
    base = Path(tempfile.mkdtemp(prefix='ctl-', dir=cache)).resolve()
    started = time.monotonic()
    report = dict(kind='p6_p7_real_partition_slice_v1', plan_sha256=digest(args.plan), physical_hosts=2,
                  model_inference=False, lease_ms=LEASE_MS, heal_seconds=HEAL_SECONDS, slice=SLICE,
                  partition_method='Pi kernel iptables INPUT DROP of the Mac source address on TCP 22, '
                                   'healed by a root transient timer', passed=False, cleanup_confirmed=False)
    stage = 'pins'
    created = False
    rule = None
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

        def remote_sh(command, body=None, stream=None, timeout=30, check=True):
            result = subprocess.run([*pinned, command], input=body, stdin=stream, capture_output=True, timeout=timeout)
            if check and result.returncode:
                raise RuntimeError('remote control command failed')
            return result.stdout if check else result

        stage = 'create-owned-namespace'
        remote_sh(f'umask 077; mkdir -m 700 {remote} {remote}/authority {remote}/client-b && printf %s {owner} > {remote}/owner')
        created = True
        mac_ip = remote_sh('printf %s "${SSH_CLIENT%% *}"').decode().strip()
        if not mac_ip or any(c not in '0123456789.:abcdef' for c in mac_ip):
            raise RuntimeError('controller source address unavailable')
        stage = 'distribute-binary'
        with binary.open('rb') as stream:
            remote_sh(f'cat > {remote}/hrns && chmod 500 {remote}/hrns', stream=stream, timeout=180)
        if remote_sh(f'sha256sum {remote}/hrns').split()[0].decode() != plan['linux_binary_sha256']:
            raise RuntimeError('remote binary hash differs')
        stage = 'provision'
        keys = {n: os.urandom(32) for n in ('node-a', 'node-b')}
        for node, key in keys.items():
            remote_sh(f'cat > {remote}/{node}.key && chmod 600 {remote}/{node}.key', body=key)
        registry = dict(version=2, service_id=service,
                        nodes={n: dict(key_file=f'{remote}/{n}.key', workspaces=['workspace']) for n in keys})
        remote_sh(f'cat > {remote}/registry.json && chmod 600 {remote}/registry.json', body=json.dumps(registry).encode())
        in_slice = (f'systemd-run --user --scope --quiet --slice={slice_name} '
                    f'-p CPUQuota={SLICE["cpu_quota"]} -p TasksMax={SLICE["tasks_max"]}')
        inner = (f'cat /proc/self/cgroup >> {remote}/authority-cgroups; exec {remote}/hrns coordinator-rpc '
                 f'{remote}/authority {remote}/registry.json')
        authority = (f'XDG_RUNTIME_DIR=/run/user/$(id -u); export XDG_RUNTIME_DIR; exec {in_slice} prlimit --as={AS_BYTES} --nofile=64 --cpu=10 sh -c {shlex.quote(inner)}')
        remote_sh(f"printf '#!/bin/sh\\n%s\\n' {shlex.quote(authority)} > {remote}/authority-rpc && "
                  f'chmod 500 {remote}/authority-rpc && printf unused > {remote}/none-identity && '
                  f'printf unused > {remote}/none-pins && chmod 600 {remote}/none-identity {remote}/none-pins && '
                  f'systemd-run --user --quiet --unit=hrns-hold-{tag} --slice={slice_name} sleep 900 && '
                  f'systemctl --user set-property --runtime {slice_name} CPUQuota={SLICE["cpu_quota"]} '
                  f'TasksMax={SLICE["tasks_max"]}')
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

        def a(request):
            r = subprocess.run([str(args.host_binary), 'coordinator-client', str(client_a), str(policy_a)],
                               input=json.dumps(request).encode() + b'\n', capture_output=True, timeout=60)
            return json.loads(r.stdout.partition(b'\n')[0])['result'] if r.returncode == 0 else None

        def records():
            return [l for l in remote_sh(f'cd {remote}/authority/.hrns && sha256sum *.json').decode().splitlines()
                    if 'rpc-counter-' not in l]

        def counter():
            return json.loads(remote_sh(f'cat {remote}/authority/.hrns/rpc-counter-node-a.json'))['counter']

        def client_counter():
            return json.loads((client_a / '.hrns' / 'coordinator-client.json').read_text())['counter']

        acquire = lambda floor: dict(operation='acquire', workspace_id='workspace', lease_ms=LEASE_MS, minimum_generation=floor)
        tok = lambda op, g: dict(operation=op, workspace_id='workspace', generation=g['generation'], token=g['token'])

        stage = 'node-a-acquire'
        c = {}
        g1 = a(acquire(0))
        if not g1:
            raise RuntimeError('node-a acquire failed')
        c['a_generation'] = g1['generation']
        stage = 'schedule-autonomous-node-b'
        b_request = json.dumps(acquire(g1['generation']))
        remote_sh(f"printf '%s\\n' {shlex.quote(b_request)} > {remote}/b-acquire.json && "
                  f'systemd-run --user --quiet --unit=hrns-b-{tag} --slice={slice_name} sh -c '
                  + shlex.quote(f'sleep {LEASE_MS // 1000 + 4}; {remote}/hrns coordinator-client {remote}/client-b '
                                f'{remote}/policy-b.json < {remote}/b-acquire.json > {remote}/b-result.json 2> {remote}/b-stderr; '
                                f'echo $? > {remote}/b-exit'))
        stage = 'cut'
        rule = f'INPUT -s {mac_ip} -p tcp --dport 22 -j DROP'
        remote_sh(f'sudo -n systemd-run --quiet --unit=hrns-heal-{tag} --on-active={HEAL_SECONDS} '
                  f'/usr/sbin/iptables -D {rule} && '
                  f'sudo -n systemd-run --quiet --unit=hrns-cut-{tag} --on-active=2 /usr/sbin/iptables -I {rule}')
        cut_at = time.monotonic()
        time.sleep(4)
        stage = 'renew-during-partition'
        t0 = time.monotonic()
        renewed = a(dict(tok('renew', g1), lease_ms=LEASE_MS))
        c['a_renew_during_partition_failed'] = renewed is None
        c['a_renew_attempt_seconds'] = round(time.monotonic() - t0, 2)
        probe = subprocess.run([*pinned, 'true'], capture_output=True, timeout=30)
        c['control_ssh_blocked_during_partition'] = probe.returncode != 0
        stage = 'wait-heal'
        time.sleep(max(0, HEAL_SECONDS + 3 - (time.monotonic() - cut_at)))
        deadline = time.monotonic() + 90
        while subprocess.run([*pinned, 'true'], capture_output=True, timeout=30).returncode:
            if time.monotonic() > deadline:
                raise RuntimeError('partition did not heal')
            time.sleep(3)
        c['healed_after_seconds'] = round(time.monotonic() - cut_at, 1)
        rule_present = remote_sh(f'sudo -n /usr/sbin/iptables -C {rule}', check=False).returncode == 0
        c['rule_removed_by_timer'] = not rule_present
        rule = None if not rule_present else rule
        stage = 'read-node-b-result'
        b_exit = remote_sh(f'cat {remote}/b-exit').decode().strip()
        b_line = remote_sh(f'head -n1 {remote}/b-result.json').decode()
        g2 = json.loads(b_line)['result'] if b_exit == '0' and b_line.strip() else None
        c['b_autonomous_takeover_generation'] = g2 and g2['generation']
        c['b_exit'] = b_exit
        stderr_b = remote_sh(f'head -c 600 {remote}/b-stderr', check=False).stdout.decode(errors='replace')
        for secret in (remote, service):
            stderr_b = stderr_b.replace(secret, '<owned>')
        c['b_stderr'] = stderr_b
        stage = 'stale-after-heal'
        before, count = records(), counter()
        stale = {'check': a(tok('check', g1)), 'renew': a(dict(tok('renew', g1), lease_ms=LEASE_MS))}
        c['a_stale_refused_after_heal'] = {k: v is None for k, v in stale.items()}
        c['records_unchanged_by_stale'] = records() == before and counter() == client_counter() > count
        observed = a(dict(operation='observe', workspace_id='workspace'))
        c['a_observes_new_owner'] = bool(observed and g2 and observed['node_id'] == 'node-b'
                                         and observed['generation'] == g2['generation'])
        c['passed'] = bool(c['a_renew_during_partition_failed'] and c['control_ssh_blocked_during_partition']
                           and c['rule_removed_by_timer'] and g2 and g2['generation'] > g1['generation']
                           and all(c['a_stale_refused_after_heal'].values()) and c['records_unchanged_by_stale']
                           and c['a_observes_new_owner'])
        report['partition'] = c
        stage = 'slice-observation'
        cgroups = remote_sh(f'cat {remote}/authority-cgroups').decode().splitlines()
        props = remote_sh(f'systemctl --user show {slice_name} -p CPUQuotaPerSecUSec -p TasksMax').decode()
        report['slice_observation'] = dict(
            authority_invocations=len(cgroups),
            authority_cgroups_in_slice=sum(1 for line in cgroups if slice_name in line),
            properties=dict(line.split('=', 1) for line in props.split() if '=' in line),
            memory_controller_enabled='memory' in remote_sh('cat /sys/fs/cgroup/cgroup.controllers').decode())
        so = report['slice_observation']
        slice_ok = (so['properties'].get('TasksMax') == str(SLICE['tasks_max'])
                    and so['properties'].get('CPUQuotaPerSecUSec') == '500ms')
        report['passed'] = bool(c['passed'] and slice_ok)
        stage = 'cleanup'
        remote_sh(f'systemctl --user stop hrns-hold-{tag} {slice_name} 2>/dev/null; systemctl --user reset-failed hrns-b-{tag} 2>/dev/null; '
                  f'sudo -n systemctl reset-failed hrns-heal-{tag} hrns-cut-{tag} 2>/dev/null; '
                  f'test ! -L {remote} && test "$(cat {remote}/owner)" = {owner} && rm -rf -- {remote} && test ! -e {remote}')
        created = False
        report['cleanup_confirmed'] = True
    except Exception as error:  # noqa: BLE001
        report['failure_stage'] = stage
        report['error_type'] = type(error).__name__
        report['error'] = str(error)[:300].replace(str(identity), '<identity>')
    finally:
        report['rule_possibly_retained'] = rule is not None and not report.get('cleanup_confirmed')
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
