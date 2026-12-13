"""Run the fixed probe in private tmpfs; archive only after measurement stops."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile

os.umask(0o077)
base=Path(__file__).resolve().parent
plan=json.loads((base/'plan.json').read_text())
for name,expected in plan['deployment_sha256'].items():
    if hashlib.sha256((base/name).read_bytes()).hexdigest()!=expected:
        raise ValueError('deployment fingerprint mismatch: '+name)
archive=base/'raw-1.tar.gz'
if archive.exists():raise ValueError('no repeat')
root=Path(tempfile.mkdtemp(prefix='hrns-created-inspection-',dir='/dev/shm'))
command=[sys.executable,'-B',str(base/'pi_inspection_resume_resource_probe.py'),
    '--worker',str(base/'hrns'),'--candidate',str(base/'candidate.lua'),
    '--adapter',str(base/'adapter.lua'),'--run-dir',str(root),
    '--worker-sha256',plan['worker_sha256'],'--candidate-sha256',plan['candidate_sha256'],
    '--repetitions','3','--sample']
try:
    result=subprocess.run(command,capture_output=True,timeout=110)
except subprocess.TimeoutExpired:
    # Unknown descendant state: preserve this specific directory for inspection.
    print(json.dumps(dict(passed=False,cleanup_confirmed=False,tmpfs=str(root),reason='probe_timeout')))
    raise
(root/'session-stdout.txt').write_bytes(result.stdout)
(root/'session-stderr.txt').write_bytes(result.stderr)
with tarfile.open(archive,'x:gz') as output:output.add(root,arcname='run',recursive=True)
shutil.rmtree(root)
print(json.dumps(dict(passed=result.returncode==0,probe_exit_code=result.returncode,
    archive=str(archive),archive_sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),
    cleanup_confirmed=not root.exists())))
sys.exit(result.returncode)
