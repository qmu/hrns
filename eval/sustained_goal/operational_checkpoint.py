"""Future evaluation entry point for a verified checkpoint and parent-built native binary.

Does not build, infer binary provenance, or replace registered functional grading.
Caller must bind the binary digest to a verified build in its frozen manifest.
macOS Seatbelt and sampled scratch monitoring are not filesystem quotas.
"""
import hashlib
import json
import os
from pathlib import Path
import signal
import stat
import subprocess
import sys
import tempfile
import time

from checkpoint import verify
from grade_checkpoint import sampled_disk_bytes
from operational_acceptance import grade,transaction_rows
from macos_client_sandbox import profile,quoted


def evaluate(checkpoint,binary,binary_sha256,output,*,invoices,refunds):
    checkpoint=Path(checkpoint).resolve(strict=True);binary=Path(binary).absolute();output=Path(output).absolute()
    output.mkdir() # Never overwrite failed attempts.
    result=dict(kind='operational_checkpoint_v1',status='inconclusive',grade_pass=False)
    try:
        manifest=verify(checkpoint)
        if sys.platform!='darwin':raise ValueError('explicit macOS boundary required')
        if not stat.S_ISREG(binary.lstat().st_mode):raise ValueError('regular native binary required')
        binary=binary.resolve(strict=True)
        if hashlib.sha256(binary.read_bytes()).hexdigest()!=binary_sha256:raise ValueError('binary digest mismatch')
        transaction_rows(invoices,refunds)
        # Retain exact parent inputs, not candidate-produced identity declarations.
        (output/'receipts.json').write_text(json.dumps(dict(invoices=invoices,refunds=refunds),ensure_ascii=False,indent=2)+'\n')
        result['binary_sha256']=binary_sha256
        with tempfile.TemporaryDirectory(prefix='hrns-operational-checkpoint-') as temporary:
            import shutil
            root=Path(temporary).resolve();workspace=root/'workspace'
            shutil.copytree(checkpoint/'workspace',workspace)
            shutil.copyfile(checkpoint/'manifest.json',root/'manifest.json');verify(root)
            scratch=root/'scratch';scratch.mkdir();source=workspace/'operations/store';backup=workspace/'operations/handover.backup'
            deadline=time.monotonic()+90;records=[]
            def run(args):
                index=len(records);command,target=args[:2];target=Path(target).resolve()
                if target==source:
                    if command not in ['audit','summary']:raise ValueError('source mutation refused')
                    home=scratch/f'source-{index}';home.mkdir();reads=[binary,source]
                else:
                    if not target.is_relative_to(scratch) or command not in ['restore','audit','summary','import','refunds']:
                        raise ValueError('non-restored command refused')
                    home=target.parent;reads=[binary,backup]
                text=profile(reads,[home]).replace('(allow file-read-metadata)\n','').replace('(allow process-fork)', '')
                ancestors={parent for path in [*reads,home] for parent in Path(path).resolve(strict=True).parents}
                for parent in sorted(ancestors):text+=f'(allow file-read-metadata (literal {quoted(str(parent))}))\n'
                if target!=source:text+=f'(deny file-read-data file-read-metadata file-write* (subpath {quoted(str(source))}))\n'
                policy=output/f'command-{index}.sb';policy.write_text(text)
                argv=['/usr/bin/sandbox-exec','-f',str(policy),str(binary),*args]
                item=dict(argv=argv,phase='source-observation' if target==source else 'restored',timeout=False)
                records.append(item)
                def limits():
                    import resource
                    resource.setrlimit(resource.RLIMIT_FSIZE,(1024*1024,1024*1024))
                with (output/f'command-{index}.stdout').open('wb+') as stdout,(output/f'command-{index}.stderr').open('wb+') as stderr:
                    process=subprocess.Popen(argv,cwd=home,env=dict(PATH='/usr/bin:/bin',HOME=str(home),TMPDIR=str(home)),
                        stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr,start_new_session=True,preexec_fn=limits)
                    item['pid']=process.pid;started=time.monotonic()
                    try:
                        while process.poll() is None:
                            if time.monotonic()>min(deadline,started+15):
                                item['timeout']=True;raise TimeoutError('operational probe deadline')
                            if sampled_disk_bytes(root)>512*1024*1024:raise ValueError('sampled scratch limit')
                            time.sleep(.02)
                    finally:
                        try:os.killpg(process.pid,signal.SIGKILL)
                        except ProcessLookupError:pass
                        process.wait();item['exit']=process.returncode
                        item['seconds']=time.monotonic()-started
                        (output/'commands.json').write_text(json.dumps(records,indent=2)+'\n')
                    stdout.seek(0);stderr.seek(0);out=stdout.read(1024*1024+1);err=stderr.read(1024*1024+1)
                    if len(out)>1024*1024 or len(err)>1024*1024:raise ValueError('output limit')
                    return subprocess.CompletedProcess(argv,process.returncode,out,err)
            verdict=grade(workspace,scratch,run,invoices=invoices,refunds=refunds)
            result.update(status='graded',grade=verdict,grade_pass=verdict['grade_pass'])
        if verify(checkpoint)!=manifest:raise ValueError('original checkpoint changed')
        if hashlib.sha256(binary.read_bytes()).hexdigest()!=binary_sha256:raise ValueError('binary changed')
    except Exception as error:
        result.update(status='inconclusive',grade_pass=False,error_type=type(error).__name__)
    (output/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    return result
