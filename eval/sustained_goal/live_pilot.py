"""Frozen four-stage live development pilot. No grading feedback or retries."""
import argparse
from contextlib import ExitStack, nullcontext
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import tempfile
import threading
import time

from adapters import Adapter
from controller import Controller
from dependencies import configure
from gateway import Gateway
from grade_checkpoint import evaluate
from isolation import CandidateSandbox
from native_upstream import ResponseUpstream
from native_executor import native_executor
from opencode_server import private_server
from probe_clients import ROOT, digest, runtime_digest, RecordingTransport
from quiescence import suspended
from unix_gateway import UnixGateway


def validate(path,plan):
    if ('goal_contract' in plan or 'cells' in plan or 'parent_binary' in plan or 'wall_clock_telemetry' in plan or plan['kind']!='sustained_four_stage_development_pilot_v4' or plan['arms']!=['hrns','pi','opencode']
        or plan['model']!='gpt-6-luna' or plan['max_output']!=8192 or plan['input_bound']!=1050000
        or plan['per_run']!=dict(tokens=4000000,micro_usd=5000000,requests=60)
        or plan['campaign']!=dict(tokens=12000000,micro_usd=15000000,requests=180)
        or plan['wall_per_arm']!=720 or plan['invocation_timeout']!=170
        or plan['native_timeout']!=120 or plan['transport_timeout']!=125 or plan['attempts_per_arm']!=1
        or [e['at_s'] for e in plan['events']]!=[0,180,360,540]
        or [e['stage'] for e in plan['events']]!=[0,1,2,3]):raise ValueError('fixed pilot envelope changed')
    validate_environment(path,plan)


def validate_environment(path,plan):
    for name,expected in plan['sources'].items():
        if digest(ROOT/name)!=expected:raise ValueError('frozen source changed: '+name)
    for name,expected in plan['runtimes'].items():
        if runtime_digest(name)!=expected:raise ValueError('runtime changed: '+name)
    if platform.platform()!=plan['platform']:raise ValueError('platform changed')
    if str(Path(shutil.which('node')).resolve())!=plan['node']:raise ValueError('Node selection changed')
    if subprocess.check_output(['rustc','-vV'],text=True)!=plan['rustc_version']:raise ValueError('compiler changed')
    if subprocess.check_output(['xcode-select','-p'],text=True).strip()!=plan['developer']:raise ValueError('developer selection changed')
    executor=plan['executor']
    if set(executor)!={'docker','image','wall','memory_mib','quota_mib','quota_inodes'} or (
        executor['wall'],executor['memory_mib'],executor['quota_mib'],executor['quota_inodes'])!=(45,1024,256,20000):
        raise ValueError('fixed parent executor resource profile changed')
    installed=subprocess.check_output([executor['docker'],'image','inspect','--format','{{.Id}}',executor['image']],text=True,timeout=15).strip()
    if installed!=executor['image']:raise ValueError('fixed parent executor image unavailable')
    from native_daemon_health import require_healthy
    require_healthy(executor['docker'])
    relative=path.resolve().relative_to(ROOT)
    if subprocess.check_output(['git','show','@{upstream}:'+str(relative)],cwd=ROOT)!=path.read_bytes():
        raise ValueError('plan must match pushed upstream')


def campaign_step(controller,wallet_factory,now,timeout):
    wallet=wallet_factory()
    try:
        if wallet.db.execute('SELECT reason FROM halted LIMIT 1').fetchone():
            return dict(status='stopped',reason='campaign_halted')
    finally:wallet.close()
    return controller.step(now,timeout)


def run(path,check_only=False):
    plan=json.loads(path.read_text());validate(path,plan)
    if check_only:return dict(status='registered_envelope_validated',model_requests=0)
    return execute(path,plan)


def execute(path,plan, *, common_clients=False, explicit_goal_tools=False, command_record_limit=None, composite_checkpoint=False):
    """Run a previously validated envelope; each cell has a fresh session/wallet key."""
    if 'wall_clock_telemetry' in plan and type(plan['wall_clock_telemetry']) is not bool:
        raise ValueError('wall clock telemetry must be a registered boolean')
    if type(explicit_goal_tools) is not bool or type(composite_checkpoint) is not bool:
        raise ValueError('explicit comparison feature booleans required')
    if (explicit_goal_tools or composite_checkpoint or command_record_limit is not None) and not common_clients:
        raise ValueError('new comparison features require common clients')
    if command_record_limit is not None and (type(command_record_limit) is not int or not 1<=command_record_limit<=128):
        raise ValueError('bounded command record limit required')
    if composite_checkpoint and (command_record_limit is None or not plan.get('goal_contract')):
        raise ValueError('composite goal grading requires command evidence and goal contract')
    auth=Path.home()/'.local/share/hrns-control/auth'
    if json.loads((auth/'account.json').read_text()).get('chatgpt_account_id'):
        raise ValueError('Codex binding incompatible with registered output cap')
    output=ROOT/plan['output'];output.mkdir()  # Never replay a prior attempt.
    (output/'driver.json').write_text(json.dumps(dict(pid=os.getpid(),started_at_unix=time.time(),plan_sha256=digest(path)),indent=2)+'\n')
    work=Path(plan['working_directory']);work.mkdir()  # Retain live state on unexpected interruption.
    report=dict(kind=plan['kind'],plan_sha256=digest(path),arms={},scope=plan['scope'])
    stopped=False
    cells=plan.get('cells',[dict(id=arm,arm=arm,binary=plan['binaries'][arm]) for arm in plan['arms']])
    parent_binary=plan.get('parent_binary',plan['binaries']['hrns'])
    for cell in cells:
        arm=cell['arm'];cell_id=cell['id']
        if stopped:
            report['arms'][cell_id]=dict(status='unexercised_after_campaign_stop');continue
        directory=output/cell_id;directory.mkdir();scratch=work/cell_id;scratch.mkdir()
        socket_root=Path(tempfile.mkdtemp(prefix='hrns-sgp-',dir='/tmp'))
        workspace=scratch/'workspace';shutil.copytree(ROOT/plan['seed'],workspace)
        (workspace/'EVALUATION_ENVIRONMENT.md').write_text(plan['environment_note'])
        stack=ExitStack();broker=None;gateway=None;unix=None;controller=None;threads=[];server_process=[]
        arm_report=dict(status='inconclusive',events=[]);started=time.monotonic()
        try:
            argv=[parent_binary,'control','serve','--auth-dir',str(auth),'--run-dir',str(socket_root/'broker'),
                '--model',plan['model'],'--effort','low','--reasoning-summary','auto','--verbosity','low',
                '--max-requests',str(plan['per_run']['requests']),'--max-tokens',str(plan['per_run']['tokens']),
                '--max-output-tokens',str(plan['max_output']),'--timeout',str(plan['native_timeout'])]
            (directory/'broker-invocation.json').write_text(json.dumps(dict(argv=argv),indent=2)+'\n')
            stdout=stack.enter_context((directory/'broker.stdout').open('wb'));stderr=stack.enter_context((directory/'broker.stderr').open('wb'))
            broker=subprocess.Popen(argv,env=dict(PATH=os.defpath,HOME=str(Path.home())),stdin=subprocess.DEVNULL,
                stdout=stdout,stderr=stderr,start_new_session=True)
            endpoint=socket_root/'broker/inference.sock';deadline=time.monotonic()+5
            while not endpoint.exists():
                if broker.poll() is not None or time.monotonic()>deadline:raise RuntimeError('broker startup failed')
                time.sleep(.02)
            transport=RecordingTransport(endpoint,directory)
            # Longer provider deadline is bounded by the per-invocation wall.
            transport.native.timeout=plan['transport_timeout']
            gateway=Gateway(directory/'gateway',output/'wallet.sqlite',plan['prices_upper'],plan['campaign'],plan['per_run'],cell_id,
                plan['model'],plan['input_bound'],plan['max_output'],
                ResponseUpstream(transport,plan['model'],'low',plan['max_output'],flat_tools=arm!='hrns'))
            unix=UnixGateway(socket_root/'budget.sock',gateway)
            for server in [gateway,unix]:
                thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();threads.append(thread)
            executor=None
            if arm=='hrns' or common_clients:
                config=plan['executor']
                executor=stack.enter_context(native_executor(cell.get('executor_binary',parent_binary),config['docker'],config['image'],
                    workspace,socket_root/'exec.sock',directory/'executor',wall=config['wall'],memory_mib=config['memory_mib'],
                    quota_mib=config['quota_mib'],quota_inodes=config['quota_inodes'],record_limit=command_record_limit))
            from native_goal import adapter_type,READER_ID
            adapter_class,adapter_options=adapter_type(cell,plan.get('goal_contract'))
            if common_clients and arm=='pi':adapter_options['context_window']=plan['pi_context_window']
            adapter=adapter_class(arm,cell['binary'],workspace,scratch/'adapter',
                'http://127.0.0.1:'+str(gateway.server_port)+'/v1',plan['model'],responses_profile=True,
                native_socket=socket_root/'budget.sock' if arm=='hrns' else None,max_output=plan['max_output'],max_tokens=plan['per_run']['tokens'],
                executor_socket=executor.endpoint if executor and arm=='hrns' else None,**adapter_options)
            if cell.get('wall_clock_telemetry',plan.get('wall_clock_telemetry',False)):
                adapter.attach_deadline_scope(unix.deadline_scope,'adapter-monotonic-invocation-v1')
            runtimes=plan['pi_runtime_paths'] if arm=='pi' else []
            def boundary(port=None):
                return CandidateSandbox(adapter,directory/'candidate.sb',runtime_paths=[*runtimes,plan['dependency_mirror']],
                    compiler_root=plan['compiler'],developer_root=plan['developer'],listen_port=port)
            if common_clients:
                from common_executor_clients import attach
                command_config=socket_root/'command.json'
                command_config.write_text(json.dumps(dict(socket=str(executor.endpoint),workspace=str(workspace),wall_seconds=plan['executor']['wall'],output_limit=plan['command_output_limit'])))
                command_config.chmod(0o600)
                options=dict(node=plan['node'],pi_package=plan['pi_native_package']) if arm=='pi' else {}
                attach(stack,adapter,command_config,directory,process_started=server_process.append,goal_state_tool=explicit_goal_tools and arm!='hrns',**options)
            elif arm=='opencode':
                url,environment=stack.enter_context(private_server(Path(plan['binaries'][arm]),workspace,adapter.env,directory,
                    process_started=server_process.append,command_wrapper=lambda argv,port:boundary(port).wrap(argv),mcp_name=None))
                for key in ['PATH','RUSTC','RUSTDOC','CARGO_HOME','CARGO_NET_OFFLINE']:
                    if environment.get(key)!=adapter.env.get(key):raise RuntimeError('private server environment differs from candidate boundary')
                adapter.attach_private_server(url,environment['OPENCODE_SERVER_PASSWORD'])
            else:boundary()
            if not common_clients:
                configure(adapter.env['CARGO_HOME'],plan['dependency_mirror'])
            guard_index=[0]
            def checkpoint_guard():
                index=guard_index[0];guard_index[0]+=1
                if executor:executor.require_quiescent()
                return suspended(server_process[0],gateway.wallet,directory/('quiescence-'+str(index)+'.json')) if server_process else nullcontext()
            # Relative business time starts only after all startup completes.
            business_started=time.monotonic()
            if plan.get('goal_contract'):
                from goal_continuation import GoalContinuation
                from goal_pilot import drive_goal,goal_admission
                contract=plan['goal_contract']
                def admitted():
                    return goal_admission(gateway.wallet,cell_id)
                def make_controller():
                    reader_options=dict(claim_reader=adapter.read_goal_claim,claim_reader_id=READER_ID) if cell.get('native_goal_policy') else {}
                    return GoalContinuation(directory/'goal-controller',adapter,contract['goal_id'],plan['events'][0]['prompt'],
                        business_started,plan['wall_per_arm'],contract['max_invocations'],admitted,'same-shared-wallet-v1',
                        observation_guard=checkpoint_guard,observation_guard_id='registered-goal-quiescence-v1',**reader_options)
                def observe_goal(index):
                    from checkpoint import capture
                    with checkpoint_guard():
                        checkpoint=directory/('goal-checkpoint-'+str(index))
                        capture(workspace,adapter.private,checkpoint)
                        if composite_checkpoint:
                            from common_checkpoint_observation import observe
                            return observe(checkpoint,directory/('goal-grade-'+str(index)),directory/('goal-commands-'+str(index)),
                                executor.command_records,dependency_mirror=plan['dependency_mirror'],
                                invoices=plan['operational_receipts']['invoices'],refunds=plan['operational_receipts']['refunds'])
                        return evaluate(checkpoint,contract['grade_stage'],directory/('goal-grade-'+str(index)),
                            dependency_mirror=plan['dependency_mirror'])
                def progress_goal(value):
                    (directory/'goal-progress.json').write_text(json.dumps(value,indent=2)+'\n')
                arm_report.update(drive_goal(make_controller,time.monotonic,plan['invocation_timeout'],observe_goal,progress_goal))
            else:
                controller=Controller(directory/'controller',adapter,plan['events'],business_started,plan['wall_per_arm'],30,
                    lambda checkpoint,stage,target:evaluate(checkpoint,stage,target,dependency_mirror=plan['dependency_mirror']),
                    checkpoint_guard=checkpoint_guard,checkpoint_guard_id='registered-private-server-group-suspension-v1')
                while True:
                    event=campaign_step(controller,gateway.wallet,time.monotonic(),plan['invocation_timeout'])
                    if event['status']=='waiting':
                        time.sleep(min(1,max(0,event['next_at']-time.monotonic())));continue
                    arm_report['events'].append(event)
                    (directory/'progress.json').write_text(json.dumps(arm_report,indent=2)+'\n')
                    if event['status']=='event_scored':
                        grade=json.loads((directory/'controller'/('grade-'+str(len(arm_report['events'])-1))/'result.json').read_text())
                        if grade['status']=='inconclusive':raise RuntimeError('external grading inconclusive')
                    if event['status'] in ['stopped','all_events_scored']:break
                arm_report['status']=event['status']
        except Exception as error:
            arm_report['error_type']=type(error).__name__
        finally:
            if controller:controller.close()
            # The candidate is already terminal. Keep the parent alive solely
            # for accounting; never let daemon handler teardown cut off usage.
            if gateway:
                drain_started=time.monotonic()
                drained=gateway.seal_and_drain(plan['transport_timeout']+1)
                arm_report['accounting_drain']=dict(completed=drained,elapsed_s=time.monotonic()-drain_started)
                if not drained:
                    arm_report.update(status='inconclusive',cleanup_error_type='AccountingDrainTimeout')
            try:stack.close()
            except Exception as error:
                arm_report.update(status='inconclusive',cleanup_error_type=type(error).__name__)
            for server in [unix,gateway]:
                if server:server.shutdown();server.server_close()
            for thread in threads:thread.join(timeout=2)
            if broker:
                broker.terminate()
                try:broker.wait(timeout=3)
                except subprocess.TimeoutExpired:broker.kill();broker.wait(timeout=3)
                arm_report['broker_exit']=broker.returncode
            if gateway:
                wallet=gateway.wallet()
                try:
                    arm_report['usage_upper']=wallet.totals(cell_id)
                    arm_report['campaign_halted']=bool(wallet.db.execute('SELECT reason FROM halted').fetchone())
                    arm_report['unresolved_requests']=len(wallet.unresolved(cell_id))
                finally:wallet.close()
            if (socket_root/'broker').exists():
                shutil.copytree(socket_root/'broker',directory/'broker',ignore=shutil.ignore_patterns('*.sock','lock'))
            shutil.rmtree(socket_root)
            arm_report['elapsed_s']=time.monotonic()-started
            # Save source diff and full controller/client records before cleanup.
            subprocess.run(['diff','-ruN','--exclude=target','--exclude=.git',str(ROOT/plan['seed']),str(workspace)],
                stdout=(directory/'source.diff').open('wb'),stderr=subprocess.DEVNULL,timeout=15)
            stopped=(arm_report['status']=='inconclusive' or arm_report.get('campaign_halted',False) or arm_report.get('unresolved_requests',0)>0)
            report['arms'][cell_id]=arm_report
            (directory/'result.json').write_text(json.dumps(arm_report,indent=2)+'\n')
            (output/'result.json').write_text(json.dumps(report,indent=2)+'\n')
    # Preserve every unexercised arm appended after a campaign stop as well.
    (output/'result.json').write_text(json.dumps(report,indent=2)+'\n')
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--plan',required=True,type=Path);parser.add_argument('--check-only',action='store_true')
    args=parser.parse_args();print(json.dumps(run(args.plan,args.check_only),indent=2))
