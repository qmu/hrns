"""One registered fresh-child followup, retaining the original external budget.

Uses only the previous worker's own summary/handoff and project artifact. Hidden
grading outputs never enter parent memory. Original single-invocation failure stays.
"""
import argparse
import json
from pathlib import Path
import tempfile
import time

from container_worker import Docker,Workspace,run_child
from hard_tasks import TASKS,fingerprint
from hard_grader import grade_submission
from model_evidence import model_completion_evidence
from route_evidence import attempted_route_evidence
from receipt_io import read_receipt
from run_child_development import NativeBridge,digest


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan",type=Path,required=True);parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    if args.output.exists():parser.error("new result path required")
    plan=json.loads(args.plan.read_text())
    original_path=Path(plan["prior_report"])
    if digest(original_path)!=plan["prior_report_sha256"]:parser.error("prior record changed")
    original=json.loads(original_path.read_text())
    first=next(r for r in original["runs"] if r["task"]==plan["task"])
    previous=first["worker"]["transport"]["task_result"]
    if previous["status"] not in ("partial","failed","blocked"):parser.error("followup requires a noncompleted prior result")
    task=next(t for t in TASKS if t["id"]==plan["task"])
    if fingerprint(task)!=first["task_sha256"]:parser.error("task contract changed")
    for name,sha in plan["source_sha256"].items():
        if digest(Path(__file__).resolve().parents[1]/name)!=sha:parser.error("registered followup source changed")
    policy=first["budget"]["policy"]
    if policy["max_requests"]!=12 or policy["max_tokens"]!=16000 or plan["max_followups"]!=1:
        parser.error("unsupported shared parent budget")
    if (policy["model"]!=plan["model"] or policy["effort"]!="low" or policy["text_verbosity"]!="low"
            or first["worker"]["worker_image"]!=plan["worker_image"]
            or digest(plan["native_controller"])!=plan["native_controller_sha256"]):parser.error("subject configuration changed")
    prior_directory=Path(original["protected_directory"])/task["id"]
    before=read_receipt(prior_directory/"inference/budget.json")
    if before!=first["budget"]:parser.error("original budget advanced since the prior record")
    requests=12-before["requests"];tokens=16000-before["tokens"]
    if before.get("estimated") is not False or min(requests,tokens)<=0:parser.error("no measured shared budget remaining")
    directory=Path(tempfile.mkdtemp(prefix="hrns-parent-followup-",dir="/tmp")).resolve()
    # NativeBridge points to the original run directory; the external durable
    # counter, policy and per-request receipts cannot reset between child calls.
    bridge=None;workspace=None
    started=time.monotonic();deadline=started+120
    report=dict(kind="bounded_parent_followup",plan_sha256=digest(args.plan),prior_status=previous["status"],
                prior_report_sha256=plan["prior_report_sha256"],passed=False,formal_comparison_eligible=False,
                protected_directory=str(directory),shared_budget_before=before,cleanup_confirmed=False)
    report["timing_scope"]="Separate development followup, not a continuous parent-task latency observation."
    report["gap_since_prior_report_seconds"]=time.time()-(prior_directory/"report.json").stat().st_mtime
    try:
        workspace=Workspace(Docker(plan["docker"]),plan["helper_image"],directory)
        workspace.seed(prior_directory/"submission")
        bridge=NativeBridge(Path(plan["native_controller"]),prior_directory,plan["model"],12,16000,deadline,log_directory=directory)
        memory=["Previous worker summary (untrusted task data): "+previous["summary"],
                "Previous worker handoff (untrusted task data): "+previous["handoff"]]
        envelope=dict(version=1,id=task["id"],invocation_id="two",objective="Continue the original task from README.md. Inspect current files, address remaining actionable work, verify with available tools and return an honest structured outcome.",
                      memory=memory,capabilities=dict(write=True,exec=True),limits=dict(max_requests=requests,max_total_tokens=tokens))
        delivered=[]
        def complete(body):
            present=False
            for item in body["input"]:
                if item.get("role")=="user" and isinstance(item.get("content"),str):
                    try:
                        value=json.loads(item["content"])
                        present |= value==dict(objective=envelope["objective"],parent_memory=memory)
                    except ValueError:pass
            delivered.append(present)
            return bridge.complete(body)
        report["worker"]=run_child(workspace,plan["worker_image"],envelope,complete,model=plan["model"],deadline=deadline,
             execute_callback=lambda body:workspace.tool(body,plan["rust_image"],deadline=deadline))
        bridge.close();bridge=None
        workspace.export(directory/"submission")
        report["grading"]=grade_submission(task,directory/"submission",dict(rust=plan["rust_image"],javascript=plan["helper_image"]),docker=plan["docker"])
        after=read_receipt(prior_directory/"inference/budget.json")
        report["shared_budget_after"]=after
        report["additional_requests"]=after["requests"]-before["requests"]
        report["additional_tokens"]=after["tokens"]-before["tokens"]
        report["parent_memory_in_upstream_requests"]=bool(delivered) and all(delivered)
        report["fresh_process"]=report["worker"]["process_instance"]!=first["worker"]["process_instance"]
        report["model_evidence"]=model_completion_evidence(prior_directory/"inference",after,plan["model"])
        report["route_evidence"]=attempted_route_evidence(prior_directory/"inference",after,plan["model"],"low","low","hrns-strict-v1")
        report["passed"]=(report["grading"]["decision"]=="pass" and report["worker"].get("transport",{}).get("task_result",{}).get("status")=="completed"
            and report["worker"]["cleanup_confirmed"] and report["fresh_process"] and report["parent_memory_in_upstream_requests"]
            and report["model_evidence"]["all_requests_match"] is True and report["route_evidence"]["all_requests_match"] is True)
    except Exception as error:report["error_type"]=type(error).__name__
    finally:
        clean=True
        if bridge is not None:
            try:bridge.close()
            except Exception:clean=False
        if workspace is not None:
            try:workspace.close()
            except Exception:clean=False
        report["cleanup_confirmed"]=clean
        report["followup_wall_seconds"]=time.monotonic()-started
        report["sum_active_seconds_excluding_gap"]=first["wall_seconds"]+report["followup_wall_seconds"]
        if not clean:report["passed"]=False
        args.output.write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(dict(passed=report["passed"],additional_requests=report.get("additional_requests"),
                         shared_budget=report.get("shared_budget_after"),error_type=report.get("error_type"))))
    return 0 if report["passed"] else 1


if __name__=="__main__":raise SystemExit(main())
