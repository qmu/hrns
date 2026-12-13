"""Bounded offline Linux build of a local committed source; no model/auth mounts."""
import argparse
import fcntl
import hashlib
import json
import os
import posixpath
import re
from pathlib import Path
import shutil
import subprocess
import tarfile
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
PRODUCT_SOURCE_ROOTS = ('Cargo.toml','Cargo.lock','build.rs','src','lua','ui','help.txt',
    'examples','recipes','control','tests','LICENSE','README.md','eval/fixtures')


def source_paths(commit,scope,root=ROOT):
    if scope=='repository':return [] # Existing whole-repository archive behavior.
    if scope!='product':raise ValueError('unknown source scope')
    names=subprocess.check_output(['git','ls-tree','-r','--name-only',commit],cwd=root,text=True).splitlines()
    paths=[p for p in PRODUCT_SOURCE_ROOTS if any(n==p or n.startswith(p+'/') for n in names)]
    if not {'Cargo.toml','Cargo.lock','src'}<=set(paths):raise ValueError('incomplete product source')
    # Conservatively discover tracked literal include assets. This is not a Rust
    # macro expander; concat/env assets in tests are covered by the roots above.
    assets=set();total=0
    process=subprocess.Popen(['git','archive',commit,'--','src'],cwd=root,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    try:
        with tarfile.open(fileobj=process.stdout,mode='r|') as archive:
            for member in archive:
                if not member.isfile() or not member.name.endswith('.rs'):continue
                total+=member.size
                if member.size>16*1024*1024 or total>64*1024*1024:raise ValueError('source scan bound exceeded')
                text=archive.extractfile(member).read().decode()
                for relative in re.findall(r'include_(?:str|bytes)!\s*\(\s*"([^"\n]+)"',text):
                    asset=posixpath.normpath(posixpath.join(posixpath.dirname(member.name),relative))
                    if asset in names and not any(asset==p or asset.startswith(p+'/') for p in paths):assets.add(asset)
        if process.wait(timeout=30):raise ValueError('source asset scan failed')
    finally:
        if process.poll() is None:process.kill();process.wait()
        process.stdout.close();process.stderr.close()
    return paths+sorted(assets)


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(65536), b''): h.update(block)
    return h.hexdigest()


def observed_test_execution(log_text, exporting):
    # A requested filter is not proof that build/link reached the test harness.
    return not exporting and re.search(r'^running [1-9][0-9]* tests?$', log_text, re.MULTILINE) is not None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--commit', required=True)
    parser.add_argument('--image', required=True)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--configuration', choices=('full','minimum'), default='full')
    parser.add_argument('--source-scope',choices=('repository','product'),default='repository',
        help='product omits unrelated evaluation/history corpus; preserve explicit build/test assets')
    parser.add_argument('--export-test-harness', action='store_true',
        help='compile all unit tests without running; retain libtest for native-host execution')
    parser.add_argument('--test-filter', help='bounded Rust test-name filter for offline controls')
    args = parser.parse_args()
    if args.output.exists(): parser.error('output exists')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.test_filter is not None and (not args.test_filter or len(args.test_filter)>200 or
        any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_:' for c in args.test_filter)):
        parser.error('invalid Rust test filter')
    if args.test_filter and args.export_test_harness: parser.error('filter and export are mutually exclusive')
    if len(args.commit) != 40 or any(c not in '0123456789abcdef' for c in args.commit): parser.error('full source SHA required')
    if not args.image.startswith('sha256:') or len(args.image) != 71: parser.error('pinned image required')
    base = Path.home() / 'Library/Caches/agent-worktrees/hrns/native-linux-task-backend'
    base.mkdir(parents=True, exist_ok=True)
    lease = (base / 'build.lock').open('a')
    fcntl.flock(lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
    paths=source_paths(args.commit,args.source_scope)
    paths_sha256=hashlib.sha256(json.dumps(paths,separators=(',',':')).encode()).hexdigest()
    suffix='-product-'+paths_sha256[:12] if args.source_scope=='product' else ''
    archive = base / (args.commit + suffix + '.tar')
    if not archive.exists():
        with archive.open('xb') as stream:
            subprocess.run(['git', 'archive', '--format=tar', args.commit,'--',*paths], cwd=ROOT, stdout=stream, check=True)
    source = base / 'source'
    if source.exists(): shutil.rmtree(source)
    source.mkdir()
    with tarfile.open(archive) as tar: tar.extractall(source, filter='data')
    (source / 'target').mkdir(exist_ok=True)
    docker = str(Path(shutil.which('docker')).resolve(strict=True))
    endpoint = subprocess.check_output([docker, 'context', 'inspect', '--format', '{{.Endpoints.docker.Host}}'], text=True).strip()
    if not endpoint.startswith('unix://') or any(ord(c) < 32 for c in endpoint): parser.error('local Unix Docker endpoint required')
    cli = [docker, '--host', endpoint]
    volume = 'hrns-native-linux-task-backend-cache-v1'
    volume_owner = 'hrns-native-linux-task-backend-v1'
    inspected = subprocess.run(cli + ['volume', 'inspect', '--format', '{{index .Labels "hrns.native-build-cache"}}', volume], capture_output=True, text=True, timeout=15)
    if inspected.returncode != 0:
        subprocess.run(cli + ['volume', 'create', '--label', 'hrns.native-build-cache=' + volume_owner, volume], capture_output=True, timeout=30, check=True)
    elif inspected.stdout.strip() != volume_owner:
        parser.error('existing build cache is not owned by this job')
    owner = uuid.uuid4().hex; name = 'hrns-native-linux-build-' + owner
    profile = ROOT / 'control/vendor/moby-profiles/seccomp.json'
    features = '--all-features' if args.configuration == 'full' else '--no-default-features'
    filter_arg = ' task_sandbox::linux::tests::' if args.configuration == 'full' else ''
    if args.test_filter: filter_arg = ' ' + args.test_filter
    test_args = ' --no-run --message-format=json' if args.export_test_harness else filter_arg
    # Some positive controls intentionally execute their own synthetic scripts.
    # Keep /tmp noexec; use only this run's owned source-volume scratch for tests.
    # Full libtest cannot re-enter itself as the native exec helper. Point it
    # at the normal binary just built from this same committed source.
    commands = f'cargo build --offline --locked {features} --bin hrns && mkdir -p /workspace/.native-unit-tmp && TMPDIR=/workspace/.native-unit-tmp HRNS_TEST_NATIVE_EXECUTABLE=/workspace/target/debug/hrns cargo test --offline --locked {features} --bin hrns{test_args}'
    create = cli + ['create', '--name', name, '--label', 'hrns.native-build-owner=' + owner,
        '--network', 'none', '--read-only', '--cap-drop', 'ALL', '--cap-add', 'CHOWN', '--security-opt', 'no-new-privileges:true',
        '--security-opt', 'seccomp=' + str(profile), '--user', f'{os.getuid()}:{os.getgid()}',
        '--memory', '2048m', '--memory-swap', '2048m', '--cpus', '1', '--pids-limit', '128',
        '--tmpfs', '/tmp:rw,nosuid,nodev,noexec,size=128m,mode=1777',
        '--mount', f'type=volume,src={volume},dst=/workspace', '--workdir', '/workspace']
    for key, value in {'CARGO_BUILD_JOBS':'1','CARGO_INCREMENTAL':'0','CARGO_PROFILE_DEV_DEBUG':'0',
        'CARGO_PROFILE_TEST_DEBUG':'0','HOME':'/tmp','TMPDIR':'/tmp',
        **{k:'' for k in ('HTTP_PROXY','HTTPS_PROXY','ALL_PROXY','NO_PROXY','http_proxy','https_proxy','all_proxy','no_proxy')}}.items():
        create += ['--env', key + '=' + value]
    create += [args.image, '/bin/busybox', 'sleep', '650']
    report = {'kind':'native_linux_task_backend_build_development_v1','source_commit':args.commit,
        'source_scope':args.source_scope,'source_paths':paths,'source_paths_sha256':paths_sha256,'source_archive_bytes':archive.stat().st_size,
        'source_archive_sha256':digest(archive),'configuration':args.configuration,'image':args.image,'docker_sha256':digest(docker),
        'profile_sha256':digest(profile),'driver_sha256':digest(__file__),'container':name,
        'command':commands,'tests_scheduled':not args.export_test_harness,'tests_executed':False,'passed':False,'cleanup_confirmed':False,'model_inference':False,
        'credentials_mounted':False,'parent_bootstrap_capability':'CHOWN for owned build-volume root only',
        'test_scratch':'/workspace/.native-unit-tmp (owned build volume); /tmp remains noexec',
        'resources':{'memory_mib':2048,'pids':128,'cpus':1,'tmp_mib':128,'wall_seconds':600},'workspace':str(source),'retained_build_cache_volume':volume}
    log = args.output.with_suffix('.log')
    if log.exists(): parser.error('log exists')
    started = time.monotonic(); container = None
    try:
        container = subprocess.check_output(create, text=True, stderr=subprocess.PIPE, timeout=30).strip()
        if len(container) != 64 or any(c not in '0123456789abcdef' for c in container): raise ValueError('invalid container identity')
        subprocess.run(cli + ['start', container], capture_output=True, timeout=15, check=True)
        subprocess.run(cli + ['exec', '--user', '0', container, '/bin/busybox', 'chown', f'{os.getuid()}:{os.getgid()}', '/workspace'], capture_output=True, timeout=15, check=True)
        cleanup = 'find /workspace -mindepth 1 -maxdepth 1 ! -name target -exec rm -rf {} +'
        subprocess.run(cli + ['exec', container, '/bin/busybox', 'sh', '-c', cleanup], capture_output=True, timeout=30, check=True)
        with archive.open('rb') as stream:
            subprocess.run(cli + ['exec', '-i', container, '/bin/busybox', 'tar', '-xf', '-', '-C', '/workspace'], stdin=stream, capture_output=True, timeout=60, check=True)
        with log.open('xb') as stream:
            compiled = subprocess.run(cli + ['exec', container, '/bin/busybox', 'sh', '-c', commands], stdout=stream, stderr=subprocess.STDOUT, timeout=600)
        report['container_exit_code'] = compiled.returncode
        report['passed'] = compiled.returncode == 0
        if args.test_filter and report['passed'] and 'test result: ok. 0 passed;' in log.read_text():
            raise ValueError('test filter matched no tests; compilation is not test success')
        if report['passed']:
            binaries = base / 'binaries'; binaries.mkdir(exist_ok=True)
            received = binaries / ('received-' + owner)
            subprocess.run(cli + ['cp', container + ':/workspace/target/debug/hrns', str(received)], capture_output=True, timeout=30, check=True)
            sha = digest(received); pinned = binaries / sha
            if not pinned.exists(): received.rename(pinned); pinned.chmod(0o500)
            else: received.unlink()
            if digest(pinned) != sha: raise ValueError('retained binary changed')
            report.update(binary=str(pinned), binary_sha256=sha)
            if args.export_test_harness:
                artifacts = []
                for line in log.read_text().splitlines():
                    if not line.startswith('{'): continue
                    item = json.loads(line)
                    if item.get('reason') == 'compiler-artifact' and item.get('profile', {}).get('test') and item.get('executable'):
                        artifacts.append(item['executable'])
                if len(artifacts) != 1: raise ValueError('expected exactly one libtest executable')
                artifact = Path(artifacts[0])
                if artifact.parent != Path('/workspace/target/debug/deps') or not artifact.name.startswith('hrns-'):
                    raise ValueError('unexpected libtest artifact path')
                received = binaries / ('libtest-received-' + owner)
                subprocess.run(cli + ['cp', container + ':' + str(artifact), str(received)], capture_output=True, timeout=30, check=True)
                sha = digest(received); pinned = binaries / sha
                if not pinned.exists(): received.rename(pinned); pinned.chmod(0o500)
                else: received.unlink()
                if digest(pinned) != sha: raise ValueError('retained libtest changed')
                report.update(test_binary=str(pinned), test_binary_sha256=sha)
    except Exception as error:
        report['passed'] = False; report['error'] = type(error).__name__ + ': ' + str(error)[:300]
    finally:
        # Validate the private ownership label before deleting only this run's container.
        found = subprocess.run(cli + ['inspect', '--format', '{{index .Config.Labels "hrns.native-build-owner"}}', name], capture_output=True, text=True, timeout=15)
        if found.returncode == 0 and found.stdout.strip() == owner:
            removed = subprocess.run(cli + ['rm', '-f', name], capture_output=True, timeout=30)
            report['cleanup_confirmed'] = removed.returncode == 0
        report['passed'] &= report['cleanup_confirmed']
        if log.exists():
            report['log_sha256'] = digest(log)
            report['tests_executed'] = observed_test_execution(log.read_text(errors='replace'), args.export_test_harness)
        report['elapsed_seconds'] = round(time.monotonic() - started, 3)
        with args.output.open('x') as stream: json.dump(report, stream, indent=2); stream.write('\n')
        fcntl.flock(lease, fcntl.LOCK_UN); lease.close()
    print(json.dumps({k:report.get(k) for k in ('passed','container_exit_code','cleanup_confirmed','elapsed_seconds','error','binary')}))
    return report['passed']


if __name__ == '__main__': raise SystemExit(0 if main() else 1)
