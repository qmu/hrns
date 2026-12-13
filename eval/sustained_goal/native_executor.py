"""Evaluation lifecycle only; all command execution remains in native Rust."""
from contextlib import contextmanager
import json
from pathlib import Path
import re
import subprocess
import time


def journal_status(workspace):
    path=Path(workspace)/'.hrns/native-executor.record'
    return json.loads(path.read_text()).get('status') if path.exists() else 'no_command'


class RunningExecutor:
    def __init__(self,process,endpoint,workspace,command_records=None):
        self.process,self.endpoint,self.workspace=process,endpoint,workspace
        self.command_records=command_records

    def require_quiescent(self):
        if self.process.poll() is not None or journal_status(self.workspace) not in ['no_command','removed']:
            raise RuntimeError('native executor is not ready for a checkpoint')


@contextmanager
def native_executor(binary,docker,image,workspace,endpoint,directory,*,wall=45,memory_mib=1024,quota_mib=256,quota_inodes=20000,record_limit=None,recording_profile='bounded_v1'):
    if not isinstance(image,str) or not re.fullmatch(r'sha256:[0-9a-f]{64}',image):
        raise ValueError('fixed native executor image digest required')
    if (type(wall) is not int or not 1<=wall<=170 or type(memory_mib) is not int or not 16<=memory_mib<=4096
        or type(quota_mib) is not int or not 1<=quota_mib<=1024 or type(quota_inodes) is not int or not 16<=quota_inodes<=100000):
        raise ValueError('bounded native executor resources required')
    if type(recording_profile) is not str or recording_profile not in ['bounded_v1','extended_v1']:
        raise ValueError('explicit native recording profile required')
    if recording_profile=='extended_v1' and record_limit is None:
        raise ValueError('extended recording requires an explicit count')
    ceiling=1000 if recording_profile=='extended_v1' else 128
    if record_limit is not None and (type(record_limit) is not int or not 1<=record_limit<=ceiling):
        raise ValueError('bounded native command record limit required')
    workspace,endpoint,directory=map(Path,[workspace,endpoint,directory])
    directory=directory.resolve()
    if record_limit is not None and directory.is_relative_to(workspace.resolve()):
        raise ValueError('native command records must be outside the candidate workspace')
    directory.mkdir(mode=0o700)
    command_records=directory/'commands' if record_limit is not None else None
    argv=[str(binary),'executor-serve','--socket',str(endpoint),'--root',str(workspace),'--docker',str(docker),
          '--image',image,'--wall',str(wall),'--memory-mib',str(memory_mib),'--workspace-quota-mib',str(quota_mib),
          '--workspace-quota-inodes',str(quota_inodes)]
    if command_records is not None:
        argv.extend(['--record-dir',str(command_records),'--record-limit',str(record_limit)])
    (directory/'invocation.json').write_text(json.dumps(dict(argv=argv),indent=2)+'\n')
    with (directory/'stdout').open('wb') as out,(directory/'stderr').open('wb') as err:
        process=subprocess.Popen(argv,stdin=subprocess.DEVNULL,stdout=out,stderr=err,start_new_session=True)
        (directory/'process.json').write_text(json.dumps(dict(pid=process.pid,process_group=process.pid))+'\n')
        forced=False
        try:
            deadline=time.monotonic()+10
            while not endpoint.exists():
                if process.poll() is not None or time.monotonic()>deadline:
                    raise RuntimeError('native executor startup failed')
                time.sleep(.02)
            yield RunningExecutor(process,endpoint,workspace,command_records)
        finally:
            process.terminate()
            try:process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                forced=True;process.kill();process.wait(timeout=3)
            status=journal_status(workspace)
            confirmed=not forced and process.returncode==0 and status in ['no_command','removed'] and not endpoint.exists()
            receipt=dict(exit_code=process.returncode,forced=forced,journal_status=status,cleanup_confirmed=confirmed)
            (directory/'cleanup.json').write_text(json.dumps(receipt,indent=2)+'\n')
            if not confirmed:raise RuntimeError('native executor cleanup unconfirmed; campaign must stop')
