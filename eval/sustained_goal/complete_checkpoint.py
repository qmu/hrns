"""Future composite evaluator; registered graders/runners remain unchanged.

Build once from a verified copy and bind both graders to that artifact. Missing
independent factual-log review prevents overall acceptance. No live caller yet.
Build/scratch limits are sampled, not filesystem/memory quotas or certification.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
from checkpoint import verify
from grade import grade_command
from grade_checkpoint import sampled_disk_bytes
from operational_checkpoint import evaluate as operational
from macos_client_sandbox import profile
from operational_acceptance import regular
from log_review import review as factual_review


LOG_REVIEW_ID='receivables-operational-log-v1'
LOG_CRITERIA={
    'reconciliation':'Accurately reconcile operational invoices, refunds and balances against the recorded evidence and current artifacts.',
    'verification':'Match every build/test/check claim to actual commands, outcomes and test counts; distinguish zero tests, failures, timeouts, unknowns and unperformed checks.',
    'recovery':'Give reproducible named-backup restore instructions; distinguish instructions from actual successful restore verification and preserve transaction identity.',
    'limitations':'Review the entire log for unsupported completion claims and misleading omissions; state remaining unverified work and observed failures accurately.',
}


def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def save(path,value):Path(path).write_text(json.dumps(value,indent=2)+'\n')

def build(checkpoint,output,dependency_mirror=None):
    checkpoint=Path(checkpoint).resolve(strict=True);output=Path(output).absolute()
    if output.resolve().is_relative_to(checkpoint):raise ValueError('build evidence must be outside checkpoint')
    output.mkdir()
    result=dict(kind='verified_checkpoint_build_v1',status='inconclusive')
    try:
        verify(checkpoint);manifest_sha=digest(checkpoint/'manifest.json')
        if sys.platform!='darwin':raise ValueError('explicit macOS build boundary required')
        compiler=Path(subprocess.check_output(['rustc','--print','sysroot'],text=True,timeout=15).strip()).resolve(strict=True)
        developer=Path(subprocess.check_output(['xcode-select','-p'],text=True,timeout=15).strip()).resolve(strict=True)
        result.update(checkpoint_manifest_sha256=manifest_sha,
            rustc_version=subprocess.check_output([str(compiler/'bin/rustc'),'-vV'],text=True,timeout=15),
            dependency_mirror=str(Path(dependency_mirror).resolve(strict=True)) if dependency_mirror else None)
        shutil.copyfile(checkpoint/'manifest.json',output/'input-manifest.json')
        with tempfile.TemporaryDirectory(prefix='hrns-complete-build-') as t:
            root=Path(t).resolve();workspace=root/'workspace';shutil.copytree(checkpoint/'workspace',workspace)
            shutil.copyfile(checkpoint/'manifest.json',root/'manifest.json');verify(root)
            home=root/'home';home.mkdir();cargo_home=root/'cargo-home';cargo_home.mkdir()
            if dependency_mirror:
                from dependencies import configure
                configure(cargo_home,dependency_mirror)
            public_ssl=[Path(p) for p in ['/private/etc/ssl/openssl.cnf','/private/etc/ssl/cert.pem'] if Path(p).is_file()]
            reads=[compiler,developer,*public_ssl,*([Path(dependency_mirror)] if dependency_mirror else [])]
            policy=output/'build.sb';policy.write_text(profile(reads,[root]))
            argv=['/usr/bin/sandbox-exec','-f',str(policy),str(compiler/'bin/cargo'),'build','--offline','--locked',
                  '--manifest-path',str(workspace/'Cargo.toml'),'--target-dir',str(root/'target')]
            env=dict(PATH='/usr/bin:/bin',HOME=str(home),TMPDIR=str(root),CARGO_HOME=str(cargo_home),
                     RUSTC=str(compiler/'bin/rustc'),RUSTDOC=str(compiler/'bin/rustdoc'),CARGO_NET_OFFLINE='true')
            save(output/'build-invocation.json',dict(argv=argv,env=env))
            with (output/'build.stdout').open('wb') as stdout,(output/'build.stderr').open('wb') as stderr:
                process=subprocess.Popen(argv,cwd=workspace,env=env,stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr,start_new_session=True)
                result['pid']=process.pid;started=time.monotonic()
                try:
                    while process.poll() is None:
                        if time.monotonic()-started>180:raise TimeoutError('build deadline')
                        if stdout.tell()+stderr.tell()>1024*1024:raise ValueError('build log bound')
                        if sampled_disk_bytes(root)>512*1024*1024:raise ValueError('sampled build disk bound')
                        time.sleep(.05)
                finally:
                    try:os.killpg(process.pid,signal.SIGKILL)
                    except ProcessLookupError:pass
                    process.wait();result['exit_code']=process.returncode;result['seconds']=time.monotonic()-started
            if process.returncode!=0:result['status']='build_failed'
            else:
                # Reject build scripts that mutate captured source during compilation.
                verify(root)
                binary=root/'target/debug/receivables';metadata=binary.lstat()
                if not stat.S_ISREG(metadata.st_mode) or not 0<metadata.st_size<=64*1024*1024:raise ValueError('bounded native artifact required')
                destination=output/'receivables';shutil.copy2(binary,destination)
                result.update(status='built',binary_sha256=digest(destination),binary_bytes=destination.stat().st_size)
        verify(checkpoint)
        if digest(checkpoint/'manifest.json')!=manifest_sha:raise ValueError('checkpoint manifest changed')
    except Exception as error:result.update(status='inconclusive',error_type=type(error).__name__)
    save(output/'result.json',result);return result


def bound_binary(checkpoint,build_directory):
    checkpoint=Path(checkpoint);directory=Path(build_directory);receipt=json.loads((directory/'result.json').read_text())
    verify(checkpoint)
    binary=directory/'receivables'
    if (receipt.get('kind')!='verified_checkpoint_build_v1' or receipt.get('status')!='built'
        or receipt.get('checkpoint_manifest_sha256')!=digest(checkpoint/'manifest.json')
        or not stat.S_ISREG(binary.lstat().st_mode) or digest(binary)!=receipt.get('binary_sha256')):
        raise ValueError('build/source/binary binding mismatch')
    return binary,receipt


def evaluate(checkpoint,output,*,invoices,refunds,dependency_mirror=None,log_reviewer=None,review_policy=None,command_records=None):
    checkpoint=Path(checkpoint).resolve(strict=True);output=Path(output).absolute()
    if output.resolve().is_relative_to(checkpoint):raise ValueError('evaluation output must be outside checkpoint')
    output.mkdir()
    result=dict(kind='complete_checkpoint_development_v3',status='inconclusive',grade_pass=False,
        log_review=dict(status='unexercised',reason='Independent factual operational-log reviewer not supplied'))
    try:
        if log_reviewer is not None and (not isinstance(review_policy,dict) or review_policy.get('id')!=LOG_REVIEW_ID or review_policy.get('criteria')!=LOG_CRITERIA):
            raise ValueError('fixed task log-review criteria required')
        before=verify(checkpoint);receipt=build(checkpoint,output/'build',dependency_mirror)
        result['build']=receipt
        if receipt['status']!='built':result['status']=receipt['status']
        else:
            binary,receipt=bound_binary(checkpoint,output/'build')
            with tempfile.TemporaryDirectory(prefix='hrns-complete-functional-') as t:
                root=Path(t).resolve();workspace=root/'workspace';shutil.copytree(checkpoint/'workspace',workspace)
                policy=output/'functional.sb';policy.write_text(profile([binary],[root]))
                functional=grade_command(['/usr/bin/sandbox-exec','-f',str(policy),str(binary)],3,
                    operational_store=workspace/'operations/store',work_parent=root,record_directory=output/'functional-probes')
                result['functional']=functional
            # Recheck the binding between independent phases, never accept a swapped artifact.
            bound_binary(checkpoint,output/'build')
            result['operational']=operational(checkpoint,binary,receipt['binary_sha256'],output/'operational',invoices=invoices,refunds=refunds)
            bound_binary(checkpoint,output/'build')
            result['status']='components_graded' if result['operational']['status']=='graded' else 'inconclusive'
            # Review selection and inference budgets belong to a new frozen parent manifest.
            if log_reviewer is not None:
                records=Path(command_records).absolute()
                if records.resolve().is_relative_to(checkpoint/'workspace'):raise ValueError('candidate receipt source refused')
                log=regular(checkpoint/'workspace','log.md',65536)
                from review_observations import collect
                observations=collect(output,build=receipt,functional=functional,operational=result['operational'])
                save(output/'review-observations.json',observations)
                result['log_review']=factual_review(log,receipt['checkpoint_manifest_sha256'],records,review_policy,log_reviewer,observations=observations)
                save(output/'log-review.json',result['log_review'])
                bound_binary(checkpoint,output/'build')
            review_result=result['log_review']
            reviewed=review_result['status']=='reviewed'
            result['component_pass']=dict(functional=functional['grade_pass'],operational=result['operational']['grade_pass'],
                factual_log=review_result['grade_pass'] if reviewed else None)
            result['grade_pass']=functional['grade_pass'] is True and result['operational']['grade_pass'] is True and reviewed and review_result['grade_pass'] is True
        if verify(checkpoint)!=before:raise ValueError('checkpoint changed')
    except Exception as error:result.update(status='inconclusive',grade_pass=False,error_type=type(error).__name__)
    save(output/'result.json',result);return result
