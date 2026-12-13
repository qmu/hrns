"""Owned native gateway lifecycle for evaluation; Python never opens vendor auth.

Without a pushed complete registration, only a newly created empty auth directory
is passed to the parent. No endpoint override or credential fallback exists here.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import tempfile
import time
from urllib.parse import urlsplit
from .comparison import CLIENTS, LIMITS, MODEL, PROFILES, verify_pushed

ROOT=Path(__file__).resolve().parents[2]
CLAUDE_BETA='claude-code-20250219,interleaved-thinking-2025-05-14,context-management-2025-06-27,thinking-token-count-2026-05-13,effort-2025-11-24'


def policy(client):
    if client not in CLIENTS:raise ValueError('unsupported frame parent client')
    value=dict(model=MODEL['model'],effort=MODEL['effort'],anthropic_thinking=MODEL['thinking'],
        max_requests=LIMITS['requests'],max_tokens=LIMITS['max_tokens'],max_output_tokens=LIMITS['max_output_tokens'],
        input_token_bound=LIMITS['input_token_bound'],timeout=LIMITS['provider_timeout_secs'])
    if client!='hrns':value['request_profile']=PROFILES[client]
    if client=='claude':value.update(messages_beta=CLAUDE_BETA,messages_browser_access=True)
    return value


def command(binary,client,auth,run):
    grant=policy(client)
    args=[str(binary),'control','gateway','--auth-dir',str(auth),'--run-dir',str(run)]
    for flag,key in [('--model','model'),('--effort','effort'),('--anthropic-thinking','anthropic_thinking'),
                     ('--max-requests','max_requests'),('--max-tokens','max_tokens'),('--max-output-tokens','max_output_tokens'),
                     ('--input-token-bound','input_token_bound'),('--timeout','timeout')]:
        args.extend([flag,str(grant[key])])
    args.extend(['--request-profile',PROFILES[client]])
    if client=='claude':args.extend(['--messages-beta',CLAUDE_BETA,'--messages-browser-access','true'])
    return args


def write(path,value):path.write_text(json.dumps(value,indent=2)+'\n')


class ParentSession:
    def __init__(self,binary,client,output,*,registration=None):
        if client not in CLIENTS:raise ValueError('unsupported frame parent client')
        self.binary=Path(binary).resolve(strict=True);self.client=client;self.output=Path(output)
        self.process=None;self.report=None;self.access=None;self.streams=[];self.private=None
        self.binary_sha256=hashlib.sha256(self.binary.read_bytes()).hexdigest()
        if registration is not None:
            kind=json.loads(Path(registration).read_bytes()).get('kind') if Path(registration).is_file() else None
            if kind=='boundary_review_calibration_v1':
                from boundary_review_v1.runner import verify as verify_review
                plan=verify_review(registration,ROOT)
                if client!='hrns':raise ValueError('review parent client changed')
            elif kind=='native_memory_quality_pilot_v1':
                from native_memory_task_v1.registration import verify_pushed as verify_memory
                plan=verify_memory(registration,ROOT)
                if client!='hrns':raise ValueError('memory parent client changed')
            elif kind=='native_memory_quality_pilot_v2':
                from native_memory_task_v2.registration import verify_pushed as verify_memory
                plan=verify_memory(registration,ROOT)
                if client!='hrns':raise ValueError('memory parent client changed')
            elif kind=='native_memory_summary_budget_revision_v1':
                from native_memory_task_v2.summary_budget_revision import verify_pushed as verify_memory
                plan=verify_memory(registration,ROOT)
                if client!='hrns':raise ValueError('memory parent client changed')
            else:plan=verify_pushed(registration,ROOT)
            required={'eval/frame_task_v1/parent.py','eval/frame_task_v1/comparison.py','eval/frame_task_v1/accounting.py','eval/frame_task_v1/frontends.py'}
            if not required<=set(plan['sources']) or plan.get('parent')!=str(self.binary) or plan['runtimes'].get(str(self.binary))!=self.binary_sha256:
                raise ValueError('parent executable or lifecycle sources not frozen')
            self.auth=Path.home()/'.local/share/hrns-control/auth' # Native argument only; never read by this module.
            self.mode='registered'
        else:self.mode='credential_free_qualification'
        self.output.mkdir(mode=0o700)
        self.private=tempfile.TemporaryDirectory(prefix='hrns-frame-parent-',dir='/tmp')
        self.base=Path(self.private.name);self.run_dir=self.base/'run';self.run_dir.mkdir(mode=0o700)
        self.home=self.base/'home';self.home.mkdir(mode=0o700)
        if registration is None:
            self.auth=self.base/'empty-auth';self.auth.mkdir(mode=0o700)
        self.args=command(self.binary,client,self.auth,self.run_dir)
        write(self.output/'invocation.json',self.args)
        write(self.output/'expected-policy.json',policy(client))
        write(self.output/'runtime.json',dict(binary=str(self.binary),sha256=self.binary_sha256,mode=self.mode))

    def start(self):
        if self.process is not None or self.report is not None:raise ValueError('parent cannot restart')
        try:
            self.streams.append((self.output/'stdout').open('xb'))
            self.streams.append((self.output/'stderr').open('xb'))
            self.process=subprocess.Popen(self.args,stdout=self.streams[0],stderr=self.streams[1],
                start_new_session=True,env=dict(PATH='/usr/bin:/bin',HOME=str(self.home)))
            deadline=time.monotonic()+10
            access_path=self.run_dir/'http-access.json'
            while not access_path.exists():
                if self.process.poll() is not None or time.monotonic()>=deadline:raise RuntimeError('parent startup failed')
                time.sleep(.02)
            access=json.loads(access_path.read_bytes());url=urlsplit(access['base_url'])
            expected_path='' if self.client=='claude' else '/v1'
            if (url.scheme!='http' or url.hostname!='127.0.0.1' or not url.port or url.username or url.password
                    or url.path!=expected_path or url.query or url.fragment
                    or access.get('request_profile')!=PROFILES[self.client]
                    or not isinstance(access.get('token'),str) or re.fullmatch('[0-9a-f]{64}',access['token']) is None):
                raise ValueError('invalid native access record')
            budget=json.loads((self.run_dir/'inference/budget.json').read_bytes())
            if json.dumps(budget.get('policy'),sort_keys=True)!=json.dumps(policy(self.client),sort_keys=True):
                raise ValueError('native parent policy mismatch')
            self.access=access
            return self
        except BaseException:
            self.close();raise

    def close(self):
        if self.report is not None:return self.report
        report=dict(mode=self.mode,forced_kill=False,process_group_absent=self.process is None,
                    records_retained=False,private_removed=False,clean=False)
        if self.process is not None:
            report['parent_pid']=self.process.pid
            def send(sig):
                try:os.killpg(self.process.pid,sig)
                except ProcessLookupError:pass  # Exit between poll and signal is not a new process to kill.
            try:
                if self.process.poll() is None:
                    send(signal.SIGTERM)
                    try:self.process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        report['forced_kill']=True;send(signal.SIGKILL);self.process.wait(timeout=5)
                else:self.process.wait()
                report['exit_code']=self.process.returncode
                try:os.killpg(self.process.pid,0);report['process_group_absent']=False
                except ProcessLookupError:report['process_group_absent']=True
            except (OSError,subprocess.TimeoutExpired) as error:
                report['termination_error_type']=type(error).__name__
                report['process_group_absent']=False
        for stream in self.streams:stream.close()
        access_path=self.run_dir/'http-access.json'
        report['access_removed_by_parent']=not access_path.exists()
        try:
            if not report['process_group_absent']:raise RuntimeError('owned parent group still present')
            manifest={}
            for source in sorted(self.run_dir.rglob('*')):
                if source.is_symlink():raise ValueError('unexpected parent record symlink')
                if not source.is_file() or source.name=='http-access.json':continue
                if source.suffix!='.json':
                    if source.name=='lock' and source.stat().st_size==0:continue
                    raise ValueError('unexpected parent record file')
                if source.stat().st_size>16*1024*1024:raise ValueError('parent record bound exceeded')
                raw=source.read_bytes();json.loads(raw)
                relative=source.relative_to(self.run_dir);destination=self.output/'records'/relative
                destination.parent.mkdir(parents=True,exist_ok=True);destination.write_bytes(raw)
                manifest[relative.as_posix()]=hashlib.sha256(raw).hexdigest()
            write(self.output/'record-hashes.json',manifest)
            report['records_retained']=True
            if access_path.exists():
                access_path.unlink();report['residual_capability_removed_by_controller']=True
            self.private.cleanup();report['private_removed']=True;self.access=None
        except (OSError,ValueError,RuntimeError) as error:
            report['retention_error_type']=type(error).__name__
            # Keep the private directory if any source could not be retained.
            self.private._finalizer.detach()
            report['retained_private_path']=str(self.base)
        try:report['binary_unchanged']=hashlib.sha256(self.binary.read_bytes()).hexdigest()==self.binary_sha256
        except OSError:report['binary_unchanged']=False
        report['clean']=(report.get('exit_code')==0 and report['binary_unchanged'] and report['process_group_absent'] and not report['forced_kill']
            and report['access_removed_by_parent'] and report['records_retained'] and report['private_removed'])
        write(self.output/'result.json',report);self.report=report
        return report

    def __enter__(self):return self.start()
    def __exit__(self,*_):self.close()
