"""One registered live recovery task; candidate-only, no hidden-grade feedback."""
import argparse
import json
from pathlib import Path
import tempfile
import time

from container_worker import Docker,Workspace
from parent_handoff import ParentHandoff
from run_child_development import worker_options
from cooperative_handoff import CooperativeHandoff, cooperative_task
from known_result_handoff import KnownResultHandoff, known_result_task
from lost_reply import LostReply
from multifile_handoff import MultifileHandoff, MultifileHandoffV2, task as multifile_task
from hard_tasks import TASKS,materialize,fingerprint
from hard_grader import grade_submission
from model_evidence import model_completion_evidence
from route_evidence import attempted_route_evidence
from receipt_io import read_receipt
from run_child_development import NativeBridge,digest
from executor import docker_execution_memory
from recovery_assessment import PROFILE, assess_repair, assess_cooperative, functional_outcome


def quality_decision(report):
    """A failed artifact is not model-quality evidence without a qualified run."""
    if (report.get("error_type") is not None
            or "ledger_cleanup_confirmed" in report and report["ledger_cleanup_confirmed"] is not True
            or not report.get("controller_cleanup_confirmed") or not report.get("workspace_cleanup_confirmed")
            or report.get("model_evidence",{}).get("all_requests_match") is not True
            or report.get("route_evidence",{}).get("all_requests_match") is not True
            or report.get("scenario",{}).get("shared_budget",{}).get("estimated") is not False):
        return "inconclusive"
    if report.get("recovery_assessment",{}).get("decision") in ("inconclusive","not_exercised"):
        return report["recovery_assessment"]["decision"]
    return "pass" if report.get("passed") is True else "fail"


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan",type=Path,required=True);parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    if args.output.exists():parser.error("new report path required")
    plan=json.loads(args.plan.read_text())
    if plan.get('kind') in ('live_multifile_handoff_v1','live_multifile_handoff_v2') and plan.get('recovery_profile')!=PROFILE:
        parser.error('multifile handoff requires incomplete-repair checkpoint assessment')
    known_result=plan.get("kind")=="live_known_result_handoff_v1"
    cooperative=plan.get("kind")=="live_cooperative_handoff_v1" or known_result
    if cooperative and (plan.get("recovery_profile")!=PROFILE
                        or plan.get("first_requests")!=4 or plan.get("first_tokens")!=16000):
        parser.error("cooperative scenario requires registered checkpoint grading and first-child budgets")
    if (plan.get("recovery_profile") not in (None,PROFILE)
            or plan.get("recovery_profile") is not None
            and plan.get("kind") not in ("live_parent_handoff_calibration","live_cooperative_handoff_v1","live_known_result_handoff_v1","live_multifile_handoff_v1","live_multifile_handoff_v2")):
        parser.error("incomplete repair profile requires an abrupt or cooperative handoff scenario")
    if (plan.get("execution_context_profile") not in (None,"docker_workspace_v1")
            or plan.get("execution_context_profile") is not None
            and plan.get("kind") not in ("live_parent_handoff_calibration","live_cooperative_handoff_v1","live_known_result_handoff_v1","live_multifile_handoff_v1","live_multifile_handoff_v2")):
        parser.error("execution context requires the Docker-only handoff scenario")
    kinds={"live_parent_handoff_calibration":("parent-handoff",ParentHandoff),
           "live_multifile_handoff_v1":("multifile-handoff-v1",MultifileHandoff),
           "live_multifile_handoff_v2":("multifile-handoff-v2",MultifileHandoffV2),
           "live_cooperative_handoff_v1":("cooperative-handoff-v1",CooperativeHandoff),
           "live_known_result_handoff_v1":("known-result-handoff-v1",KnownResultHandoff),
           "live_lost_reply_calibration":("ambiguous-effect",LostReply)}
    if (plan.get("kind") not in kinds or plan.get("model")!="gpt-6-luna"
            or plan.get("reasoning_effort")!="low" or plan.get("verbosity")!="low"
            or plan.get("max_requests")!=20 or plan.get("token_threshold")!=64000
            or plan.get("wall_seconds")!=300 or plan.get("max_invocations")!=2
            or plan.get("max_task_runs")!=1 or plan.get("attempts_per_task")!=1
            or digest(plan["native_controller"])!=plan["native_controller_sha256"]):
        parser.error("invalid registered handoff envelope")
    for name,sha in plan["source_sha256"].items():
        if digest(Path(__file__).resolve().parents[1]/name)!=sha:parser.error("registered evaluator changed")
    task_id,supervisor_class=kinds[plan["kind"]]
    task=multifile_task(2 if plan['kind'].endswith('_v2') else 1) if plan['kind'].startswith('live_multifile_handoff_') else known_result_task() if known_result else cooperative_task() if cooperative else next(task for task in TASKS if task["id"]==task_id)
    if fingerprint(task)!=plan["task_sha256"]:parser.error("registered task changed")
    directory=Path(tempfile.mkdtemp(prefix="hrns-parent-live-",dir="/tmp")).resolve()
    source=directory/"source";materialize(task,source)
    report=dict(kind=plan["kind"],protected_directory=str(directory),
        plan_sha256=digest(args.plan),task=task["id"],task_sha256=fingerprint(task),passed=False,formal_comparison_eligible=False,
        controller_cleanup_confirmed=False,workspace_cleanup_confirmed=False)
    workspace=bridge=supervisor=None
    started=time.monotonic();deadline=started+plan["wall_seconds"]
    try:
        workspace=Workspace(Docker(plan["docker"]),plan["helper_image"],directory);workspace.seed(source)
        bridge=NativeBridge(Path(plan["native_controller"]),directory,plan["model"],20,64000,deadline)
        report["model_action_trace"]=bridge.action_trace
        parent_memory=([docker_execution_memory(workspace_executable=True)]
                       if plan.get("execution_context_profile")=="docker_workspace_v1" else [])
        supervisor=supervisor_class(workspace,plan["worker_image"],task,source,bridge.complete,
            lambda:read_receipt(directory/"inference/budget.json"),model=plan["model"],requests=20,
            tokens=64000,deadline=deadline,tool_image=plan["helper_image"],parent_memory=parent_memory)
        supervisor.worker_options=worker_options(plan)
        if plan.get("recovery_profile")==PROFILE:
            def grade_checkpoint(root):
                grading=grade_submission(task,Path(root),dict(javascript=plan["helper_image"]),docker=plan["docker"])
                report["checkpoint_grading"]=grading
                if functional_outcome(grading)=="inconclusive":
                    raise RuntimeError("unqualified checkpoint measurement; no restart")
                return grading
            supervisor.checkpoint_grader=grade_checkpoint
        report["scenario"]=supervisor.run()
        report["model_action_trace"]=bridge.action_trace
        report["model_action_trace_complete"]=len(bridge.action_trace)==report["scenario"]["shared_budget"]["requests"]
        bridge.close();bridge=None;report["controller_cleanup_confirmed"]=True
        workspace.export(directory/"submission")
        report["grading"]=grade_submission(task,directory/"submission",dict(javascript=plan["helper_image"]),
            docker=plan["docker"],facts=report["scenario"]["facts"])
        budget=report["scenario"]["shared_budget"]
        report["model_evidence"]=model_completion_evidence(directory/"inference",budget,plan["model"])
        report["route_evidence"]=attempted_route_evidence(directory/"inference",budget,plan["model"],"low","low","hrns-strict-v1")
        final=report["scenario"]["final_result"] or {}
        report["passed"]=(report["grading"]["decision"]=="pass" and final.get("status")=="completed"
            and supervisor.attempts[-1].get("transport",{}).get("exit_code")==0
            and report["scenario"]["facts"]["parent_memory_observed"] is True
            and (task_id!="ambiguous-effect" or report["scenario"]["authoritative_status_delivered"] is True)
            and report["model_evidence"]["all_requests_match"] is True and report["route_evidence"]["all_requests_match"] is True)
        if plan.get("recovery_profile")==PROFILE:
            report["recovery_assessment"]=assess_cooperative(report["scenario"],report["grading"]) if cooperative else assess_repair(report.get("checkpoint_grading"),report["grading"],
                scenario_passed=report["grading"]["scenario"]["decision"]=="pass",
                completed=final.get("status")=="completed"
                    and supervisor.attempts[-1].get("transport",{}).get("exit_code")==0)
            report["passed"]=report["passed"] and report["recovery_assessment"]["decision"]=="pass"
    except Exception as error:report["error_type"]=type(error).__name__
    finally:
        if supervisor is not None and "scenario" not in report:
            report["attempts"]=supervisor.attempts
            report["checkpoint"]=supervisor.checkpoint
        if isinstance(supervisor,LostReply):
            try:report["last_ledger_state"]=supervisor.ledger.snapshot()
            except Exception:report["last_ledger_state"]=None
            try:supervisor.close();report["ledger_cleanup_confirmed"]=True
            except Exception:report["ledger_cleanup_confirmed"]=False;report["passed"]=False
        if bridge is not None:
            report["last_provider_error_kind"]=bridge.last_error_kind
            try:bridge.close();report["controller_cleanup_confirmed"]=True
            except Exception:pass
        if workspace is not None:
            try:workspace.close();report["workspace_cleanup_confirmed"]=workspace.closed
            except Exception:pass
        report["wall_seconds"]=time.monotonic()-started
        if not report["controller_cleanup_confirmed"] or not report["workspace_cleanup_confirmed"]:report["passed"]=False
        report["quality_decision"]=quality_decision(report)
        args.output.write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(dict(passed=report["passed"],error_type=report.get("error_type"),
        grading=report.get("grading",{}).get("decision"),requests=report.get("scenario",{}).get("shared_budget",{}).get("requests"))))
    return 0 if report["passed"] else 1


if __name__=="__main__":raise SystemExit(main())
