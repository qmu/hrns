"""Offline source-build preflight for the isolated Full calibration executor."""
import argparse
import fcntl
import os
import hashlib
import json
from pathlib import Path
import shutil
import socket
import struct
import subprocess
import tarfile
import tempfile
import time

from run_hrns_selfhost_tui import ROOT, isolated_executor_command, digest
from receipt_io import read_receipt
from selfhost_candidate_snapshot import copy_candidate_source


def request(path, argv, timeout_secs):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.settimeout(timeout_secs+45)
        connection.connect(str(path))
        payload=json.dumps(dict(argv=argv,timeout_secs=timeout_secs,output_limit=16384)).encode()
        connection.sendall(struct.pack('>I',len(payload))+payload)
        with connection.makefile('rb') as stream:
            size=struct.unpack('>I',stream.read(4))[0]
            if size>1048576:raise ValueError('executor response exceeds bound')
            return json.loads(stream.read(size))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image',required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--reuse-report',type=Path)
    parser.add_argument('--development-reuse-grade-region',action='store_true',
                        help='development controls only; never a registered candidate grade')
    parser.add_argument('--candidate-workspace',type=Path)
    parser.add_argument('--candidate-source-commit')
    parser.add_argument('--archive-commit',help='fresh trusted tracked source at an explicit commit')
    parser.add_argument('--executor-binary',type=Path,default=ROOT/'target/debug/hrns')
    parser.add_argument('--executor-sha256')
    parser.add_argument('--restore-source',action='store_true',
                        help='restore all tracked files at the recorded commit; keep generated artifacts')
    parser.add_argument('--memory-mib',type=int,default=512)
    parser.add_argument('--workspace-mib',type=int,default=512)
    parser.add_argument('--wall-seconds',type=int,default=360)
    parser.add_argument('--commands',choices=('check','build','test'),nargs='+',default=['check','build'])
    parser.add_argument('--test-filter',default='')
    parser.add_argument('--executable-test-tmp',action='store_true',
                        help='put unit-test temp files on the bounded executable workspace mount')
    args=parser.parse_args()
    if args.output.exists():parser.error('output exists')
    if args.candidate_workspace and (args.reuse_report or args.restore_source):
        parser.error('candidate snapshot cannot reuse or restore a preflight source')
    if args.archive_commit and (args.candidate_workspace or args.reuse_report or args.restore_source):
        parser.error('fresh archive cannot reuse a source region')
    if args.archive_commit and (len(args.archive_commit)!=40
            or any(character not in '0123456789abcdef' for character in args.archive_commit)):
        parser.error('archive requires a full frozen source commit')
    if args.candidate_workspace and (not args.candidate_source_commit or len(args.candidate_source_commit)!=40
            or any(character not in '0123456789abcdef' for character in args.candidate_source_commit)):
        parser.error('candidate snapshot requires its full frozen source commit')
    cache=Path.home()/'Library/Caches/agent-worktrees/hrns'
    cache.mkdir(parents=True,exist_ok=True)
    previous=json.loads(args.reuse_report.read_text()) if args.reuse_report else None
    if args.candidate_workspace or args.archive_commit:
        if args.candidate_workspace:
            source=args.candidate_workspace.resolve(strict=True)
            if source.name!='workspace' or source.parent.parent!=cache or not source.parent.name.startswith(('selfhost-tui-','calibration-executor-preflight-')):
                parser.error('candidate must be a retained owned evaluation workspace')
        if not args.output.stem or any(character not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for character in args.output.stem):
            parser.error('candidate grade output stem must be a simple identifier')
        base=cache/('selfhost-grade-'+args.output.stem)
        base.mkdir(mode=0o700)  # Existing region means this build was already attempted.
        workspace=base/'workspace'
    elif previous:
        workspace=Path(previous['workspace']).resolve(strict=True)
        base=workspace.parent
        permitted=base.name.startswith('calibration-executor-preflight-') or (
            args.development_reuse_grade_region and base.name.startswith('selfhost-grade-'))
        if not base.is_relative_to(cache) or not permitted:
            parser.error('reused workspace is outside the preflight cache')
    else:
        existing=list(cache.glob('calibration-executor-preflight-*'))
        if existing:parser.error('inspect retained preflight workspace or use --reuse-report: '+str(existing[0]))
        base=Path(tempfile.mkdtemp(prefix='calibration-executor-preflight-',dir=cache))
        workspace=base/'workspace';workspace.mkdir()
    lease=os.open(base/'preflight.lock',os.O_RDWR|os.O_CREAT|os.O_CLOEXEC|os.O_NOFOLLOW,0o600)
    try:fcntl.flock(lease,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except OSError:
        os.close(lease)
        parser.error('another preflight owns this retained workspace')
    report=dict(source_commit=args.archive_commit or (args.candidate_source_commit if args.candidate_workspace else previous['source_commit'] if previous else subprocess.check_output(
        ['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()),workspace=str(workspace),
        image=args.image,checks=[],passed=False)
    report['driver_sha256']=digest(Path(__file__).resolve())
    if args.development_reuse_grade_region:report['development_reuse_grade_region']=True
    scratch=Path(tempfile.mkdtemp(prefix='hrns-preflight-',dir='/tmp'))
    report['control_directory']=str(scratch)
    process=None
    started=time.monotonic()
    try:
        if args.candidate_workspace:
            manifest=copy_candidate_source(source,workspace,args.workspace_mib*1024*1024,32768)
            manifest_path=base/'input-source-manifest.json'
            with manifest_path.open('x') as stream:stream.write(json.dumps(manifest,indent=2)+'\n')
            report.update(source_snapshot='candidate_without_git_hrns_or_target',candidate_workspace=str(source),
                          input_source_sha256=manifest['sha256'],input_source_manifest=str(manifest_path))
        elif not previous or args.restore_source:
            if not workspace.exists():workspace.mkdir(mode=0o700)
            report['source_snapshot']='all_tracked_files_at_source_commit'
            archive=subprocess.Popen(['git','archive',report['source_commit']],cwd=ROOT,stdout=subprocess.PIPE)
            with tarfile.open(fileobj=archive.stdout,mode='r|') as stream:stream.extractall(workspace,filter='data')
            archive.stdout.close()
            if archive.wait(timeout=20)!=0:raise RuntimeError('source archive failed')
        else:
            report['source_snapshot']=previous.get('source_snapshot','legacy_partial_snapshot')
        docker=Path(shutil.which('docker')).resolve()
        profile=dict(kind='native_docker',docker=str(docker),docker_sha256=hashlib.sha256(docker.read_bytes()).hexdigest(),
                     image=args.image,wall_seconds=args.wall_seconds,memory_mib=args.memory_mib,workspace_mib=args.workspace_mib,workspace_inodes=32768)
        report['profile']=profile
        executor_binary=args.executor_binary.resolve(strict=True)
        if executor_binary.is_relative_to(workspace) or (args.candidate_workspace and executor_binary.is_relative_to(source)):
            raise ValueError('executor binary must stay outside candidate source and grade workspace')
        report['executor_sha256']=digest(executor_binary)
        if args.executor_sha256 is not None and report['executor_sha256']!=args.executor_sha256:
            raise ValueError('frozen executor binary changed')
        socket_path=scratch/'exec.sock'
        with (base/(args.output.stem+'.executor.log')).open('xb') as log:
            process=subprocess.Popen(isolated_executor_command(executor_binary,workspace,socket_path,profile),stdout=log,stderr=subprocess.STDOUT)
            deadline=time.monotonic()+10
            while not socket_path.exists():
                if process.poll() is not None or time.monotonic()>deadline:raise RuntimeError('executor not ready')
                time.sleep(.025)
            report['commands']=args.commands
            for verb in args.commands:
                argv=['/usr/bin/env','CARGO_BUILD_JOBS=1','CARGO_INCREMENTAL=0','CARGO_PROFILE_DEV_DEBUG=0','CARGO_PROFILE_TEST_DEBUG=0',
                      'cargo',verb,'--offline','--locked','--all-features','--bin','hrns']
                if verb=='test' and args.test_filter:argv.append(args.test_filter)
                if verb=='test' and args.executable_test_tmp:
                    argv=['/bin/busybox','sh','-c',
                        'mkdir -p /workspace/.native-test-tmp && exec "$@"','hrns-native-unit-test',
                        argv[0],'TMPDIR=/workspace/.native-test-tmp',*argv[1:]]
                result=request(socket_path,argv,args.wall_seconds)
                report['checks'].append(dict(argv=argv,result=result))
                print(json.dumps(dict(command=verb,exit_code=result.get('exit_code'),error=result.get('error'))),flush=True)
                if result.get('exit_code')!=0 or result.get('timed_out'):break
            report['passed']=len(report['checks'])==len(args.commands) and all(row['result'].get('exit_code')==0 for row in report['checks'])
            if report['passed'] and 'build' in args.commands:
                report['built_binary']=str(workspace/'target/debug/hrns')
                report['built_binary_sha256']=digest(report['built_binary'])
    except Exception as error:
        report['passed']=False
        report['error']=type(error).__name__+': '+str(error)[:500]
    finally:
        if process is not None:
            if process.poll() is None:process.terminate()
            try:code=process.wait(timeout=15)
            except subprocess.TimeoutExpired:process.kill();code=process.wait(timeout=5)
            report['executor_exit']=code
            report['passed'] &= code==0
        journal=workspace/'.hrns/native-executor.record'
        if journal.exists():
            private=read_receipt(journal)
            report['executor_journal']={key:private[key] for key in ('status','phase','container') if key in private}
            if isinstance(private.get('last_recovery'),dict):
                report['executor_journal']['last_recovery']={key:private['last_recovery'][key]
                    for key in ('automatic_replay','cleanup_confirmed','command_outcome','previous_phase','workspace_writeback')
                    if key in private['last_recovery']}
        report['elapsed_seconds']=round(time.monotonic()-started,3)
        if report.get('executor_exit')==0:shutil.rmtree(scratch)
        else:report['retained_control_directory']=str(scratch)
        with args.output.open('x') as stream:stream.write(json.dumps(report,indent=2)+'\n')
        fcntl.flock(lease,fcntl.LOCK_UN);os.close(lease)
    print(json.dumps(dict(passed=report['passed'],checks=len(report['checks']),workspace=str(workspace))))


if __name__=='__main__':main()
