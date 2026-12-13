"""Run the existing actual CLI memory controls through one bounded offline Linux host."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import uuid
from probe_claude_model_policy import object_absent

ROOT=Path(__file__).resolve().parents[1]


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run(artifact,output,suite="memory"):
    if suite not in {"memory","routing"}: raise ValueError("unknown control suite")
    driver="test_native_context_boundary.py" if suite=="memory" else "test_native_tool_routing_memory.py"
    drivers=[driver]
    output.mkdir(mode=0o700)
    build=json.loads(artifact.read_text())
    if not build['passed'] or not build['cleanup_confirmed'] or sha(build['binary'])!=build['binary_sha256']:
        raise ValueError('qualified immutable binary required')
    docker=str(Path(shutil.which('docker')).resolve(strict=True))
    endpoint=subprocess.check_output([docker,'context','inspect','--format','{{.Endpoints.docker.Host}}'],text=True).strip()
    if not endpoint.startswith('unix://') or any(ord(c)<32 for c in endpoint):raise ValueError('local Docker required')
    cli=[docker,'--host',endpoint]
    owner=uuid.uuid4().hex;name='hrns-memory-linux-'+owner
    temporary=tempfile.TemporaryDirectory(prefix='hrns-memory-linux-',dir='/tmp')
    base=Path(temporary.name).resolve();base.chmod(0o700)
    profile=ROOT/'control/vendor/moby-profiles/seccomp.json'
    launcher=base/'launch';exe='/opt/hrns'
    # The host shim selects a fixed container/binary; only test CLI arguments vary.
    launcher.write_text('#!'+sys.executable+'\nimport os,sys\nos.execv('+repr(docker)+','+repr(cli+['exec'])+"+['--env','HOME='+os.environ['HOME'],'--env','PATH=/usr/bin:/bin']+"+repr([name,exe])+ '+sys.argv[1:])\n')
    launcher.chmod(0o700)
    assets=[ROOT/'examples/goal.lua'] if suite=='memory' else [ROOT/'recipes/coding_stable_tools.lua',ROOT/'recipes/coding_toolset.lua']
    mounts=[arg for asset in assets for arg in ['--mount',f'type=bind,src={asset},dst={asset},readonly']]
    create=cli+['create','--name',name,'--label','hrns.memory-control-owner='+owner,'--network','none','--read-only',
        '--cap-drop','ALL','--security-opt','no-new-privileges:true','--security-opt','seccomp='+str(profile),
        '--user',f'{os.getuid()}:{os.getgid()}','--memory','512m','--memory-swap','512m','--cpus','1','--pids-limit','128',
        '--tmpfs','/tmp:rw,nosuid,nodev,noexec,size=32m,mode=1777',
        '--mount',f'type=bind,src={base},dst={base}',
        '--mount',f'type=bind,src={build["binary"]},dst={exe},readonly',
        *mounts,build['image'],'/bin/busybox','sleep','120']
    report=dict(qualified=False,source_commit=build['source_commit'],binary_sha256=build['binary_sha256'],
        launcher_sha256=sha(launcher),test_driver_sha256=sha(ROOT/'eval'/driver),suite=suite,
        test_drivers_sha256={d:sha(ROOT/'eval'/d) for d in drivers},mounted_assets_sha256={str(p.relative_to(ROOT)):sha(p) for p in assets},qualifier_sha256=sha(__file__),profile_sha256=sha(profile),image=build['image'],container=name,
        external_model_requests=0,credentials_mounted=False,network='none',wall_seconds=120,memory_mib=512,pids=128,cpus=1)
    (output/'invocation.json').write_text(json.dumps(create,indent=2)+'\n')
    (output/'launcher.py').write_bytes(launcher.read_bytes())
    try:
        subprocess.run(create,capture_output=True,timeout=20,check=True)
        subprocess.run(cli+['start',name],capture_output=True,timeout=15,check=True)
        env=dict(os.environ,HRNS_TEST_NATIVE_EXECUTABLE=str(launcher),HRNS_CONTEXT_BOUNDARY_TMPDIR=str(base),
            HRNS_CONTEXT_BOUNDARY_RECORDS=str(output.resolve()/'cli'),
            HRNS_TUI_BIN=str(launcher),HRNS_ROUTING_TMPDIR=str(base),PYTHONPATH=str(ROOT/'eval'))
        with (output/'stdout').open('xb') as stdout,(output/'stderr').open('xb') as stderr:
            result=subprocess.run([sys.executable,'-m','unittest',*[str(ROOT/'eval'/d) for d in drivers]],cwd=ROOT,env=env,
                stdout=stdout,stderr=stderr,timeout=90)
        report['test_exit_code']=result.returncode
        report['qualified']=result.returncode==0
    except (OSError,ValueError,subprocess.SubprocessError) as error:report['error_type']=type(error).__name__
    finally:
        found=subprocess.run(cli+['inspect','--format','{{index .Config.Labels "hrns.memory-control-owner"}}',name],capture_output=True,text=True,timeout=10)
        owned=found.returncode==0 and found.stdout.strip()==owner
        if owned:
            removed=subprocess.run(cli+['rm','-f',name],capture_output=True,timeout=20)
            report['cleanup_exit_code']=removed.returncode
        check=subprocess.run(cli+['container','inspect',name],capture_output=True,timeout=10)
        report['container_absent']=object_absent(check,'container',name)
        report['binary_unchanged']=sha(build['binary'])==build['binary_sha256']
        report['qualified'] &= owned and report['container_absent'] and report['binary_unchanged']
        if report['container_absent']:
            temporary.cleanup()
        else:
            temporary._finalizer.detach();report['retained_private_directory']=str(base)
        report['private_removed']=not base.exists()
        report['qualified'] &= report['private_removed']
        (output/'result.json').write_text(json.dumps(report,indent=2)+'\n')
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--artifact',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--suite',choices=['memory','routing'],default='memory')
    args=parser.parse_args();result=run(args.artifact.resolve(),args.output.resolve(),args.suite);print(json.dumps(result));raise SystemExit(not result['qualified'])
