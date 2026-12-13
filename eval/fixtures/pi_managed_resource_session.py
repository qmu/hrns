"""One registered managed-worker probe in private tmpfs; archive after sampling."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile


def main():
    os.umask(0o077)
    base=Path(__file__).resolve().parent
    plan=json.loads((base/'plan.json').read_text())
    for name,expected in plan['deployment_sha256'].items():
        if hashlib.sha256((base/name).read_bytes()).hexdigest()!=expected:
            raise ValueError('deployment fingerprint mismatch: '+name)
    archive=base/'raw-1.tar.gz'
    if archive.exists():raise ValueError('no repeat')
    root=Path(tempfile.mkdtemp(prefix='hrns-current-managed-',dir='/dev/shm'))
    shutil.copyfile(base/'workflow-good.lua',root/'workflow-good.lua')
    command=[sys.executable,'-B',str(base/'probe.py'),'--minimum',str(base/'minimum'),
        '--standard',str(base/'standard'),'--run-dir',str(root),'--repetitions','1',
        '--minimum-sha256',plan['deployment_sha256']['minimum'],
        '--standard-sha256',plan['deployment_sha256']['standard']]
    try:
        result=subprocess.run(command,capture_output=True,timeout=620)
    except subprocess.TimeoutExpired:
        print(json.dumps(dict(passed=False,cleanup_confirmed=False,tmpfs=str(root),reason='probe_timeout')))
        raise
    (root/'session-stdout.txt').write_bytes(result.stdout)
    (root/'session-stderr.txt').write_bytes(result.stderr)
    with tarfile.open(archive,'x:gz') as output:output.add(root,arcname='run',recursive=True)
    shutil.rmtree(root)
    print(json.dumps(dict(passed=result.returncode==0,probe_exit_code=result.returncode,
        archive=str(archive),archive_sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),
        cleanup_confirmed=not root.exists())))
    return result.returncode


if __name__=='__main__':sys.exit(main())
