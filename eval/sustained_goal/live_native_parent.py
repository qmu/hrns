"""Single-attempt native-parent development calibration; not a ranking trial.

All continuation decisions stay in the Rust/Lua product. This runner sets up
registered capabilities, observes once, stops writers, grades, and retains cost.
"""
import argparse
from contextlib import ExitStack
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import threading
import time

from gateway import Gateway
from native_assessment import assess
from native_executor import native_executor
from native_parent_isolation import NativeParentSandbox
from native_queue import NativeQueueGoal
from native_upstream import ResponseUpstream
from probe_clients import ROOT, digest, runtime_digest, RecordingTransport
from unix_gateway import UnixGateway


def validate(path, plan):
    if (plan['kind'] != 'native_parent_development_calibration_v1'
        or plan['seed'] != 'eval/sustained_goal/task-development-native-parent/seed'
        or plan['attempts'] != 1 or plan['model'] != 'gpt-6-luna'
        or plan['model_options'] != dict(reasoning_effort='low', reasoning_summary='auto', verbosity='low')
        or plan['input_bound'] != 1050000 or plan['max_output'] != 8192
        or plan['limits'] != dict(requests=80, tokens=6000000, micro_usd=10000000)
        or plan['worker'] != dict(requests=20, tokens=1500000)
        or plan['goal'] != dict(max_iterations=4, max_requests=80, token_threshold=6000000, duration=900, iteration_seconds=300)
        or plan['grade_stage'] != 3 or plan['native_timeout'] != 120 or plan['transport_timeout'] != 125
        or plan['prices_upper'] != dict(input=440000,cached=44000,cache_write=550000,cache_write_12h=1100000,output=1650000)):
        raise ValueError('registered native-parent envelope changed')
    required = {str(p.relative_to(ROOT)) for p in (ROOT/'eval/sustained_goal').glob('*.py')}
    required |= {str(p.relative_to(ROOT)) for p in (ROOT/plan['seed']).rglob('*') if p.is_file()}
    required.add('eval/macos_client_sandbox.py')
    if set(plan['sources']) != required: raise ValueError('registered source coverage incomplete')
    if set(plan['runtimes']) != {plan['binary'],str(Path(sys.executable).resolve()),plan['dependency_mirror']}:
        raise ValueError('registered runtime coverage incomplete')
    if plan['python_version'] != sys.version: raise ValueError('Python version changed')
    if plan['platform'] != platform.platform(): raise ValueError('platform changed')
    if plan['rustc_version'] != subprocess.check_output(['rustc','-vV'],text=True): raise ValueError('compiler changed')
    if plan['developer'] != subprocess.check_output(['xcode-select','-p'],text=True).strip(): raise ValueError('developer changed')
    if plan['executor'] != dict(docker=plan['executor']['docker'],image='sha256:4baa7371a7cc96377b378ebcb40df3b7806a512eddd81d5d19cf098f5b762fb0',wall=45,memory_mib=1024,quota_mib=256,quota_inodes=20000):
        raise ValueError('executor changed')
    executor=plan['executor']
    if subprocess.check_output([executor['docker'],'image','inspect','--format','{{.Id}}',executor['image']],text=True,timeout=15).strip()!=executor['image']:
        raise ValueError('executor image unavailable')
    for name, expected in plan['runtimes'].items():
        if runtime_digest(name) != expected: raise ValueError('runtime changed: '+name)
    for name, expected in plan['sources'].items():
        if digest(ROOT/name) != expected: raise ValueError('source changed: '+name)
        if subprocess.check_output(['git','show','@{upstream}:'+name],cwd=ROOT) != (ROOT/name).read_bytes():
            raise ValueError('source not pushed: '+name)
    relative=str(path.resolve().relative_to(ROOT))
    if subprocess.check_output(['git','show','@{upstream}:'+relative],cwd=ROOT) != path.read_bytes():
        raise ValueError('plan must match pushed upstream')
    if not Path(plan['working_directory']).resolve().is_relative_to(Path.home()/'Library/Caches/agent-worktrees/hrns'):
        raise ValueError('registered temporary work must use repository cache')
    if not (ROOT/plan['output']).resolve().is_relative_to(ROOT/'eval/evidence'):
        raise ValueError('registered output must use evidence directory')
    return plan


def execute(path, plan, *, upstream_factory=RecordingTransport, auth_directory=None):
    # Credentials remain solely in the pre-existing controller's auth directory.
    auth=Path(auth_directory) if auth_directory is not None else Path.home()/'.local/share/hrns-control/auth'
    if json.loads((auth/'account.json').read_text()).get('chatgpt_account_id'):
        raise ValueError('Codex binding incompatible with registered output cap')
    output=ROOT/plan['output'];output.mkdir(parents=True,exist_ok=False)
    work=Path(plan['working_directory']);work.mkdir(parents=True,exist_ok=False)
    workspace=work/'workspace';shutil.copytree(ROOT/plan['seed'],workspace)
    (workspace/'EVALUATION_ENVIRONMENT.md').write_text(plan['environment_note'])
    sockets=Path(tempfile.mkdtemp(prefix='hrns-native-parent-',dir='/tmp')).resolve()
    report=dict(kind=plan['kind'],plan_sha256=digest(path),status='inconclusive',accepted=False,started_unix=time.time())
    (output/'driver.json').write_text(json.dumps(dict(pid=os.getpid(),**report),indent=2)+'\n')
    stack=ExitStack();broker=None;candidate=None;gateway=None;front=None;threads=[]
    try:
        binary=plan['binary'];limits=plan['limits']
        argv=[binary,'control','serve','--auth-dir',str(auth),'--run-dir',str(sockets/'broker'),
            '--model',plan['model'],'--effort','low','--reasoning-summary','auto','--verbosity','low',
            '--max-requests',str(limits['requests']),'--max-tokens',str(limits['tokens']),
            '--max-output-tokens',str(plan['max_output']),'--timeout',str(plan['native_timeout'])]
        (output/'broker-invocation.json').write_text(json.dumps(dict(argv=argv),indent=2)+'\n')
        out=stack.enter_context((output/'broker.stdout').open('xb'));err=stack.enter_context((output/'broker.stderr').open('xb'))
        broker=subprocess.Popen(argv,env=dict(PATH=os.defpath,HOME=str(Path.home())),stdin=subprocess.DEVNULL,
            stdout=out,stderr=err,start_new_session=True)
        endpoint=sockets/'broker/inference.sock';until=time.monotonic()+5
        while not endpoint.exists():
            if broker.poll() is not None or time.monotonic()>until: raise RuntimeError('broker startup failed')
            time.sleep(.02)
        transport=upstream_factory(endpoint,output);transport.native.timeout=plan['transport_timeout']
        gateway=Gateway(output/'gateway',output/'wallet.sqlite',plan['prices_upper'],limits,limits,'native-parent',
            plan['model'],plan['input_bound'],plan['max_output'],ResponseUpstream(transport,plan['model'],'low',plan['max_output'],flat_tools=False))
        front=UnixGateway(sockets/'budget.sock',gateway)
        for server in (gateway,front):
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();threads.append(thread)
        ex=plan['executor']
        executor=stack.enter_context(native_executor(binary,ex['docker'],ex['image'],workspace,sockets/'exec.sock',output/'executor',
            wall=ex['wall'],memory_mib=ex['memory_mib'],quota_mib=ex['quota_mib'],quota_inodes=ex['quota_inodes']))
        candidate=NativeQueueGoal(binary,workspace,work/'parent',f'http://127.0.0.1:{gateway.server_port}/v1',plan['model'],
            worker_requests=plan['worker']['requests'],worker_tokens=plan['worker']['tokens'],max_output=plan['max_output'],
            model_options=plan['model_options'],executor_socket=executor.endpoint,native_socket=front.path)
        NativeParentSandbox(candidate,output/'parent.sb')
        goal=dict(plan['goal']);duration=goal.pop('duration');goal['deadline']=int(time.time())+duration
        candidate.start((ROOT/plan['seed']/'GOAL.md').read_text(),goal)
        report['terminal']=candidate.wait(duration+5)
        candidate.stop()
        drained=gateway.seal_and_drain(plan['transport_timeout']+1)
        report['accounting_drained']=drained
        if not drained: raise RuntimeError('accounting drain incomplete')
        assessment=assess(candidate,output/'assessment',executor=executor,wallet_factory=gateway.wallet,
            stage=plan['grade_stage'],dependency_mirror=plan['dependency_mirror'])
        report.update(status=assessment['status'],accepted=assessment['accepted'])
    except Exception as error:
        report.update(status='inconclusive',accepted=False,error_type=type(error).__name__,reason=str(error)[:1000])
    finally:
        # Stop the producer before draining; preserve unknown reservations and
        # close the executor only after outstanding commands have settled.
        try:
            if candidate: candidate.stop()
        except Exception as error: report.update(status='inconclusive',accepted=False,stop_error=type(error).__name__)
        if gateway:
            report['final_accounting_drained']=gateway.seal_and_drain(plan['transport_timeout']+1)
            if not report['final_accounting_drained']:report.update(status='inconclusive',accepted=False)
        try: stack.close()
        except Exception as error:report.update(status='inconclusive',accepted=False,cleanup_error=type(error).__name__)
        for server in (front,gateway):
            if server:server.shutdown();server.server_close()
        for thread in threads:thread.join(timeout=2)
        if broker:
            broker.terminate()
            try:broker.wait(timeout=3)
            except subprocess.TimeoutExpired:broker.kill();broker.wait(timeout=3)
            report['broker_exit']=broker.returncode
        if gateway:
            wallet=gateway.wallet()
            try:
                report['usage_upper']=wallet.totals()
                report['unresolved_requests']=len(wallet.unresolved('native-parent'))
                report['campaign_halted']=bool(wallet.db.execute('SELECT reason FROM halted').fetchone())
                if report['unresolved_requests'] or report['campaign_halted']:report.update(status='inconclusive',accepted=False)
            finally:wallet.close()
        if (sockets/'broker').exists():
            shutil.copytree(sockets/'broker',output/'broker',ignore=shutil.ignore_patterns('*.sock','lock'))
        cleanup=output/'executor/cleanup.json'
        if cleanup.exists() and json.loads(cleanup.read_text()).get('cleanup_confirmed') and broker and broker.poll() is not None:
            shutil.rmtree(sockets)
            report['socket_directory_removed']=True
        # Preserve private producer state and diff; working trees are cleaned only
        # after the controller archives and verifies them, outside this runner.
        if (work/'parent').exists():shutil.copytree(work/'parent',output/'parent')
        with (output/'source.diff').open('xb') as diff:
            subprocess.run(['diff','-ruN','--exclude=target','--exclude=.git',str(ROOT/plan['seed']),str(workspace)],stdout=diff,stderr=subprocess.DEVNULL,timeout=15)
        report['finished_unix']=time.time()
        (output/'result.json').write_text(json.dumps(report,indent=2)+'\n')
    return report


def run(path,check_only=False):
    plan=validate(path,json.loads(path.read_text()))
    if check_only:return dict(status='registered_native_parent_validated',model_requests=0)
    return execute(path,plan)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True);parser.add_argument('--check-only',action='store_true')
    args=parser.parse_args();print(json.dumps(run(args.plan,args.check_only),indent=2))
