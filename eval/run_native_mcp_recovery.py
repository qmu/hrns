"""One registered OpenCode/native gateway/MCP/Docker recovery acceptance attempt."""
import argparse
import hashlib
import json
import os
import signal
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from development import TASKS
from receipt_io import read_receipt
from grader import grade,qualify

ROOT=Path(__file__).resolve().parents[1]
def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--preflight',action='store_true')
    args=parser.parse_args();plan=json.loads(args.plan.read_text())
    for name,sha in plan['source_sha256'].items():
        if digest(ROOT/name)!=sha:parser.error('frozen source changed: '+name)
    for name in ('binary','opencode','docker','python'):
        if digest(plan[name])!=plan[name+'_sha256']:parser.error('frozen binary changed: '+name)
    if Path(sys.executable).resolve()!=Path(plan['python']).resolve():parser.error('registered Python interpreter required')
    task=next(task for task in TASKS if task['id']==plan['task'])
    if hashlib.sha256(json.dumps(task,sort_keys=True).encode()).hexdigest()!=plan['task_sha256']:parser.error('frozen task changed')
    if not args.preflight:
        relative=args.plan.resolve().relative_to(ROOT)
        if subprocess.check_output(['git','show','@{upstream}:'+str(relative)],cwd=ROOT)!=args.plan.read_bytes():parser.error('plan must match upstream')
        preflight=json.loads((ROOT/plan['preflight_evidence']).read_text())
        if preflight.get('passed') is not True or preflight.get('plan_sha256')!=digest(args.plan):parser.error('matching successful preflight required')
    output=ROOT/plan['preflight_evidence' if args.preflight else 'evidence']
    with output.open('x') as stream:json.dump(dict(status='running',plan_sha256=digest(args.plan)),stream)
    protected=Path(tempfile.mkdtemp(prefix='hrns-native-recovery-',dir='/tmp')).resolve()
    started=time.monotonic()
    report=dict(status='failed',passed=False,preflight=args.preflight,plan_sha256=digest(args.plan),protected_directory=str(protected),limitations=plan['limitations'])
    try:
        image=subprocess.check_output([plan['docker'],'image','inspect',plan['image'],'--format','{{.Id}}'],timeout=15,text=True).strip()
        if image!=plan['image']:raise ValueError('installed image identity differs')
        report['grading_preflight']=qualify(task,lambda submission:grade(task,submission,plan['image'],plan['docker']))
        if report['grading_preflight']['passed'] is not True:raise ValueError('registered grader/image qualification failed before inference')
        environment=dict(os.environ,PYTHONPATH=os.pathsep.join([str(ROOT/'eval'),str(ROOT/'eval/legacy_control')]))
        if args.preflight:
            environment.update(HRNS_OPENCODE_BINARY=plan['opencode'],HRNS_TEST_BINARY=plan['binary'],
                HRNS_MCP_BIN=plan['binary'],HRNS_NATIVE_HTTP_BIN=plan['binary'],HRNS_NATIVE_DOCKER_IMAGE=plan['image'])
            command=[sys.executable,'-m','unittest','-v',*plan['preflight_modules']]
            timeout=plan['preflight_timeout_seconds']
        else:
            command=[sys.executable,str(ROOT/'eval/run_opencode.py'),'--task',plan['task'],
                '--opencode',plan['opencode'],'--binary',plan['binary'],'--docker',plan['docker'],
                '--image',plan['image'],'--executor-backend','docker','--client-boundary','none',
                '--model',plan['model'],'--max-requests',str(plan['max_requests']),
                '--max-tokens',str(plan['token_threshold']),'--wall',str(plan['client_deadline_seconds'])]
            timeout=plan['process_timeout_seconds']
        # Raw client output stays in a new private parent directory, never a task container.
        with (protected/'stdout').open('xb') as stdout,(protected/'stderr').open('xb') as stderr:
            os.chmod(protected/'stdout',0o600);os.chmod(protected/'stderr',0o600)
            process=subprocess.Popen(command,cwd=ROOT,env=environment,stdout=stdout,stderr=stderr,start_new_session=True)
            try:code=process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                report['parent_timeout']=True;process.terminate()
                try:code=process.wait(timeout=plan['cleanup_grace_seconds'])
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid,signal.SIGKILL);process.wait(timeout=5)
                    report['forced_parent_kill']=True
                    raise
        report['exit_code']=code
        if args.preflight:report['passed']=code==0 and not report.get('parent_timeout')
        else:
            lines=(protected/'stdout').read_text().splitlines()
            run=Path(lines[-1].removeprefix('Protected run directory: '))
            if not run.is_absolute() or not run.name.startswith('hrns-oc-dev-'):raise ValueError('unexpected protected run path')
            task_report=read_receipt(run/'run-report.json');report['task_report']=task_report;report['run_directory']=str(run)
            recovery=task_report.get('recovery',{});budget=task_report.get('budget') or {}
            remaining=recovery.get('remaining_budget_before_resume') or {}
            charged_before=plan['max_requests']-remaining.get('requests',plan['max_requests'])
            barrier=read_receipt(run/'gateway/recovery-barrier.json')
            journal=read_receipt(run/'workspace/.hrns/native-executor.record') if (run/'workspace/.hrns/native-executor.record').exists() else {}
            checks=dict(task_passed=code==0 and task_report.get('passed') is True and not report.get('parent_timeout'),
                injected=recovery.get('injection_applied') is True and recovery.get('resume_started') is True,
                completed=recovery.get('outcome')=='completed' and task_report.get('completion_record_verified') is True,
                no_exact_call_replay=recovery.get('exact_call_replay_free') is True,
                original_mutation_args_not_repeated=recovery.get('original_mutation_arguments_repeated') is False,
                independent_grading=task_report.get('grading',{}).get('passed') is True,
                shared_registered_budget=budget.get('policy',{}).get('max_requests')==plan['max_requests'] and budget.get('policy',{}).get('max_tokens')==plan['token_threshold'],
                both_lifetimes_charged=0<charged_before<budget.get('requests',0)<=plan['max_requests'],
                model_receipts=task_report.get('model_evidence',{}).get('all_requests_match') is True,
                route_receipts=task_report.get('route_evidence',{}).get('all_requests_match') is True,
                discarded_before_inference=barrier.get('status')=='discarded',
                native_components=task_report.get('inference_controller')=='native' and task_report.get('mcp_implementation')=='native' and task_report.get('executor_implementation')=='native',
                real_native_command=journal.get('status')=='removed' and journal.get('phase')=='running' and bool(journal.get('id')),
                cleanup=task_report.get('capture_cleanup_confirmed') is True and task_report.get('native_server_cleanup_confirmed') is True and task_report.get('executor_cleanup_confirmed') is True and task_report.get('gateway_capability_removed') is True,
                within_process_envelope=time.monotonic()-started<=plan['process_timeout_seconds'])
            report['checks']=checks;report['passed']=all(checks.values())
        report['sources_unchanged']=all(digest(ROOT/name)==sha for name,sha in plan['source_sha256'].items())
        report['binaries_unchanged']=all(digest(plan[name])==plan[name+'_sha256'] for name in ('binary','opencode','docker','python'))
        report['passed']=report['passed'] and report['sources_unchanged'] and report['binaries_unchanged']
    except Exception as error:report['error_type']=type(error).__name__
    report['status']='passed' if report['passed'] else 'failed'
    report['wall_seconds']=round(time.monotonic()-started,3)
    output.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report))
    return 0 if report['passed'] else 1

if __name__=='__main__':raise SystemExit(main())
