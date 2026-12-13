"""Finite registered built-in repair comparison; credential-free qualification is separate.

Run only with a complete pushed registration. No scripted replies, retries,
replenishment or arbitrary parent/provider override are accepted in registered mode.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import threading
import time
from urllib.parse import urlsplit
from container_worker import Docker, Workspace
from native_messages_command_relay import SplitRelay
from probe_claude_model_policy import object_absent
from run_coding_comparison_v1 import observed_tests
from tested_source import manifest
from .accounting import reconcile
from .comparison import CLIENTS, LIMITS, classify, summarize, verify_pushed, runtime_tree_hash, stable_hash
from .frontends import create
from .task_registry import selected
from .parent import ParentSession, policy

ROOT=Path(__file__).resolve().parents[2]


def write(path,value):path.write_text(json.dumps(value,indent=2)+'\n')
def runtime_matches(plan):
    try:
        files=dict(plan.get('runtimes',{}))
        files.update({str(ROOT/name):sha for name,sha in plan.get('sources',{}).items()})
        matched=bool(plan.get('runtimes')) and all(Path(name).is_file() and hashlib.sha256(Path(name).read_bytes()).hexdigest()==sha for name,sha in files.items())
        if 'pi_modules_tree_sha256' in plan:
            matched=matched and runtime_tree_hash(plan['runtime_plan']['pi_modules'])==plan['pi_modules_tree_sha256']
        return matched
    except (OSError,ValueError,TypeError,KeyError):return False


def finish_workspace(workspace,record,output,*,drained,native_quiet):
    def retain(reason):
        record['workspace_retained_for_unknown_writeback']=dict(volume=workspace.name,anchor=workspace.anchor,reason=reason)
    if not drained or not native_quiet:
        retain('active_or_unconfirmed_writer');return
    if 'final_source' not in record:
        try:
            recovered=Path(output)/'recovery-exported'
            workspace.export(recovered,exclude_build_outputs=True)
            record['recovery_source_manifest']=manifest(recovered)
        except Exception as error:
            record['recovery_export_error_type']=type(error).__name__
            retain('source_not_retained');return
    try:workspace.close();record['workspace_cleanup_confirmed']=True
    except Exception as error:record['workspace_cleanup_error_type']=type(error).__name__


def registered_slot(plan,client,output):
    campaign=(ROOT/plan['output']).resolve();index=CLIENTS.index(client)
    if Path(output).resolve()!=campaign/f'cell-{index}-{client}':raise ValueError('registered cell output changed')
    claim=json.loads((campaign/'plan.json').read_text())
    if json.dumps(claim,sort_keys=True)!=json.dumps(plan,sort_keys=True):raise ValueError('campaign claim differs')
    if 'execution_scope' in plan:
        scope=plan['execution_scope']
        if (scope!={'kind':'independent_cell_v1','client':client} or (campaign/'result.json').exists()
                or Path(output).exists()):
            raise ValueError('independent cell scope changed or already observed')
        return
    if index:
        progress=json.loads((campaign/'result.json').read_text())
        rows=progress.get('rows',[])
        if (len(rows)!=len(CLIENTS) or progress.get('campaign_stopped') is not False
                or any(rows[i].get('client')!=CLIENTS[i] or rows[i].get('status') not in ('accepted','rejected') for i in range(index))
                or any(rows[i].get('status')!='unexercised' for i in range(index,len(CLIENTS)))):
            raise ValueError('registered cell is not the next scheduled slot')
    elif (campaign/'result.json').exists():raise ValueError('first registered slot already observed')


def execute_cell(plan,client,output,*,registration=None,parent_factory=None):
    start=time.monotonic()
    if client not in CLIENTS:raise ValueError('unsupported scheduled client')
    if registration is not None:
        registered=verify_pushed(registration,ROOT)
        if registered!=plan or parent_factory is not None:raise ValueError('registered plan or parent changed')
        registered_slot(plan,client,output)
    oracle,grader,marker=selected(plan["task_name"])
    output=Path(output);output.mkdir(mode=0o700)
    workspace=native=parent=relay=thread=None
    record=dict(client=client,status='inconclusive',qualification=registration is None,objects=[],phases={})
    if plan['task_name'] in ('graph-build','csv-record','ttl-cache'):
        record.update(task_name=plan['task_name'],task_sha256=plan['task_sha256'],report_policy=plan['report_policy'])
    stage=time.monotonic();record['phases']['preflight_secs']=stage-start
    runtime=plan['runtime_plan']
    try:
        # Normal mode always uses the frozen native parent. Qualification without
        # a parent factory gets a new empty auth directory, never the user's auth.
        parent=(parent_factory(plan,client,output/'parent') if parent_factory else
                ParentSession(plan['parent'],client,output/'parent',registration=registration))
        parent.start()
        record['phases']['parent_startup_secs']=time.monotonic()-stage;stage=time.monotonic()
        source=output/'seed';source.mkdir()
        inputs=oracle.seed()
        if stable_hash(inputs)!=plan['seed_sha256']:raise ValueError('task seed changed after validation')
        for name,text in inputs.items():
            path=source/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(text)
        private=output/'private';private.mkdir(mode=0o700)
        workspace=Workspace(Docker(runtime['docker']),runtime['helper_image'],private,
                            mib=LIMITS['workspace_mib'],inodes=LIMITS['workspace_inodes'])
        record['objects'].extend([('container',workspace.anchor),('volume',workspace.name)])
        workspace.seed(source)
        port=urlsplit(parent.access['base_url']).port
        protocol='hrns-responses' if client=='hrns' else 'messages' if client=='claude' else 'responses'
        relay=SplitRelay(port,workspace,output,runtime['rust_image'],command_cap=LIMITS['command_cap'],
                         model_timeout=185,model_protocol=protocol,
                         model_capability=parent.access['token'] if client=='hrns' else None)
        if registration is None and hasattr(parent,'bind_relay'):parent.bind_relay(relay)
        thread=threading.Thread(target=relay.serve_forever,daemon=True);thread.start()
        native=create(runtime,client,workspace,output,start+LIMITS['cell_wall_secs'],expected_bundle=plan['frontend_bundles'][client],task_name=plan['task_name'])
        record['objects'].extend([('network',native.network),('container',native.relay),('container',native.candidate),('container',native.observer.name)])
        native.start_route(relay.server_port)
        record['phases']['workspace_and_route_secs']=time.monotonic()-stage;stage=time.monotonic()
        record['candidate']=native.run(parent.access['token'])
        record['phases']['candidate_session_secs']=time.monotonic()-stage;stage=time.monotonic()
        meta=json.loads(workspace.docker.run(['inspect',native.candidate]))[0]['HostConfig']
        record['applied_host_policy']={k:meta.get(k) for k in ['Memory','MemorySwap','PidsLimit','NanoCpus','ReadonlyRootfs']}
        record['applied_resource_bounds_match']=(meta.get('Memory')==1073741824 and meta.get('MemorySwap')==1073741824
            and meta.get('PidsLimit')==128 and meta.get('NanoCpus')==1000000000 and meta.get('ReadonlyRootfs') is True)
        exported=output/'exported';workspace.export(exported,exclude_build_outputs=True)
        final=manifest(exported);record['final_source']=final
        record['final_source_test_counts']=observed_tests(relay.commands,final)
        record['grade']=grader(plan['task_name'],exported,output/'grader',runtime['rust_image'],runtime['docker'])
        record['phases']['export_and_grade_secs']=time.monotonic()-stage
    except Exception as error:
        record['controller_error_type']=type(error).__name__ # Never serialize arbitrary provider/exception text.
    finally:
        cleanup_start=time.monotonic()
        if native:
            try:record['native_cleanup_confirmed']=native.close()
            except Exception as error:record['native_cleanup_error_type']=type(error).__name__
        if relay:
            try:
                if thread and thread.is_alive():relay.shutdown()
                relay.server_close()
                if thread:thread.join(3)
                record['relay_stopped']=thread is not None and not thread.is_alive()
            except Exception as error:record['relay_cleanup_error_type']=type(error).__name__
        if parent:
            try:record['parent_shutdown']=parent.close()
            except Exception as error:record['parent_cleanup_error_type']=type(error).__name__
        if relay:
            record['relay_handlers_drained']=relay.drain_active(35)
            record['commands']=relay.commands
            for command in relay.commands:
                if command.get('result',{}).get('container'):record['objects'].append(('container',command['result']['container']))
        if workspace:
            finish_workspace(workspace,record,output,
                drained=relay is None or record.get('relay_handlers_drained') is True,
                native_quiet=native is None or record.get('native_cleanup_confirmed') is True)
        for receipt in (output/'grader').rglob('receipt.json'):
            record['objects'].append(('container',json.loads(receipt.read_text())['container']))
        record['absence']=[]
        for kind,name in record['objects']:
            try:
                check=subprocess.run([runtime['docker'],kind,'inspect',name],capture_output=True,timeout=10)
                absent=object_absent(check,kind,name)
            except Exception:absent=False
            record['absence'].append(dict(kind=kind,name=name,absent=absent))
    record['phases']['cleanup_secs']=time.monotonic()-cleanup_start
    accounting_start=time.monotonic()
    rows=json.loads((output/'relay-model.json').read_text()) if (output/'relay-model.json').exists() else []
    accounting=reconcile(client,output/'candidate.stdout',output/'parent/records/inference',policy(client),relay_rows=rows)
    record['accounting']=accounting
    record['budget']=accounting.get('parent_budget',{})
    for key in ['settlements','parent_policy_matches','model_identity_matches','client_usage_reconciles']:
        record[key]=accounting.get(key,False)
    record['relay_parent_counts_match']=accounting.get('relay_parent_counts_match') is True
    record['cleanup_confirmed']=(record.get('native_cleanup_confirmed') is True and record.get('workspace_cleanup_confirmed') is True
        and record.get('relay_stopped') is True and record.get('relay_handlers_drained') is True and record.get('parent_shutdown',{}).get('clean') is True
        and bool(record['absence']) and all(r['absent'] for r in record['absence']))
    candidate=record.get('candidate',{});events=candidate.get('events',{})
    record.update(runtime_unchanged=runtime_matches(plan),frontend_bundle_matches=(output/'effective-frame-frontend.json').exists(),
        native_completed=events.get('turn_completed') is True,final_text=events.get('final_text'),
        candidate_exit_code=candidate.get('candidate_exit_code'),timed_out=candidate.get('candidate_timed_out'),
        oom_killed=candidate.get('candidate_oom_killed'),output_truncated=candidate.get('candidate_output_truncated'),
        independent_grade_accepted=record.get('grade',{}).get('accepted') is True,
        public_inputs_preserved=record.get('grade',{}).get('protected_inputs') is True)
    # A changed applied resource policy must never be presented as a comparable result.
    if not record.get('applied_resource_bounds_match'):record['runtime_unchanged']=False
    record['phases']['accounting_secs']=time.monotonic()-accounting_start
    record['status']=classify(record,marker);record['elapsed_secs']=time.monotonic()-start
    if plan['task_name']=='graph-build':
        from graph_task_v1.contract import assess
        record['assessment']=assess(record)
    if plan['task_name'] in ('csv-record','ttl-cache'):
        from stable_tasks_v1.contract import assess
        record['assessment']=assess(record)
    write(output/'result.json',record)
    return record


def run_campaign(plan,output,*,registration=None,cell_runner=execute_cell):
    started=time.monotonic()
    if 'execution_scope' in plan:raise ValueError('independent scope cannot run a campaign')
    if registration is not None:
        if cell_runner is not execute_cell or verify_pushed(registration,ROOT)!=plan:raise ValueError('registered execution changed')
        expected=ROOT/plan['output']
        if Path(output).resolve()!=expected.resolve():raise ValueError('registered output path changed')
    output=Path(output);output.mkdir(mode=0o700)
    write(output/'plan.json',plan);records=[]
    # Exclusive output creation is the no-retry/no-replacement guard, including crashes.
    for index,client in enumerate(CLIENTS):
        try:
            record=cell_runner(plan,client,output/f'cell-{index}-{client}',registration=registration)
            if not isinstance(record,dict) or record.get('client')!=client:raise ValueError('invalid scheduled cell record')
            record['status']=classify(record,plan['completion_marker'])
        except Exception as error:
            record=dict(client=client,status='inconclusive',controller_error_type=type(error).__name__)
            write(output/f'cell-{index}-{client}-controller-error.json',record)
        records.append(record);report=summarize(records,plan["completion_marker"])
        report['qualification']=registration is None
        if registration is None:
            for pair in report['comparisons']:
                pair.pop('hrns_to_peer_tokens',None)
                pair['model_efficiency_comparison_eligible']=False
        report['campaign_elapsed_secs']=time.monotonic()-started
        write(output/'result.json',report)
        if record['status']=='inconclusive':break
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--check-only',action='store_true');args=parser.parse_args()
    if args.check_only:
        verify_pushed(args.plan,ROOT)
        print('pushed registration files, runtime closure and launch manifests match; executor readiness is separate')
    else:
        plan=json.loads(args.plan.read_text())
        run_campaign(plan,ROOT/plan['output'],registration=args.plan)
