"""One registered provisional narrow-context run; never certifies the read gate.

Functional acceptance and provisional syscall observations are reported separately.
No grader feedback, transcript replay, retry or source-budget qualification.
"""
import argparse
import json
from pathlib import Path
import tempfile
import time

from container_worker import Docker,Workspace
from hard_tasks import TASKS,fingerprint,materialize
from hard_grader import grade_submission
from model_evidence import model_completion_evidence
from route_evidence import attempted_route_evidence
from receipt_io import read_receipt
from run_child_development import NativeBridge,digest,worker_options,worker_limits
from source_read_sidecar import SourceReadGroup


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    if args.output.exists():parser.error("new output required; preserve prior observations")
    p=json.loads(args.plan.read_text())
    if (p.get("kind")!="provisional_narrow_context_observation" or p.get("task")!="narrow-context"
            or p.get("model")!="gpt-6-luna" or p.get("reasoning_effort")!="low" or p.get("verbosity")!="low"
            or p.get("max_requests")!=12 or p.get("token_threshold")!=48000 or p.get("wall_seconds")!=180
            or p.get("attempts_per_task")!=1 or p.get("max_task_runs")!=1
            or p.get("acceptance_gate_enabled") is not False):parser.error("invalid provisional plan")
    for key in ("native_controller","tracer","gate"):
        if digest(p[key])!=p[key+"_sha256"]:parser.error("registered binary changed")
    root=Path(__file__).resolve().parents[1]
    for name,sha in p["source_sha256"].items():
        if digest(root/name)!=sha:parser.error("registered evaluator changed")
    task=next(t for t in TASKS if t["id"]==p["task"])
    if fingerprint(task)!=p["task_sha256"]:parser.error("registered fixture changed")
    directory=Path(tempfile.mkdtemp(prefix="hrns-narrow-live-",dir="/tmp")).resolve()
    source=directory/"source";materialize(task,source)
    report=dict(kind=p["kind"],plan_sha256=digest(args.plan),protected_directory=str(directory),
        task=task["id"],task_sha256=fingerprint(task),passed=False,quality_decision="inconclusive",
        formal_comparison_eligible=False,acceptance_gate_enabled=False,
        controller_cleanup_confirmed=False,workspace_cleanup_confirmed=False)
    workspace=bridge=group=None
    started=time.monotonic();deadline=started+180
    try:
        workspace=Workspace(Docker(p["docker"]),p["helper_image"],directory);workspace.seed(source)
        bridge=NativeBridge(Path(p["native_controller"]),directory,p["model"],12,48000,deadline)
        group=SourceReadGroup(workspace,p["worker_image"],p["tracer"],p["gate"],deadline,tool_image=p["rust_image"])
        report["worker"]=group.run(dict(version=1,id=task["id"],invocation_id="one",
            objective="Read README.md and repair the implementation if needed. Preserve the documented API, verify with relevant local checks, and return an honest structured outcome.",
            memory=[],capabilities=dict(write=True,exec=True),limits=dict(max_requests=12,max_total_tokens=48000)),
            bridge.complete,model=p["model"],config_overrides=dict(max_requests=12,max_total_tokens=48000,**worker_options(p),**worker_limits(p)))
        if worker_limits(p) and any(report["worker"].get("configured_worker_tier",{}).get(k)!=v for k,v in worker_limits(p).items()):
            raise RuntimeError("worker byte limits differ from registered tier")
        report["model_action_trace"]=bridge.action_trace
        report["last_provider_error_kind"]=bridge.last_error_kind
        bridge.close();bridge=None;report["controller_cleanup_confirmed"]=True
        workspace.export(directory/"submission")
        report["provisional_read_observation"]=group.facts()
        # Unqualified instrumentation must not become an independently accepted
        # scenario fact just because the finite protocol controls passed.
        report["grading"]=grade_submission(task,directory/"submission",dict(rust=p["rust_image"]),
            docker=p["docker"],facts=dict(read_audit_complete=False,source_read_bytes=None))
        report["functional_artifact_accepted"]=report["grading"]["functional"].get("passed") is True
        budget=read_receipt(directory/"inference/budget.json");report["budget"]=budget
        report["model_evidence"]=model_completion_evidence(directory/"inference",budget,p["model"])
        report["route_evidence"]=attempted_route_evidence(directory/"inference",budget,p["model"],"low","low","hrns-strict-v1")
    except Exception as error:report["error_type"]=type(error).__name__
    finally:
        if group is not None:
            report["source_observations"]=group.entries
            report.setdefault("provisional_read_observation",group.facts())
        if bridge is not None:
            report["model_action_trace"]=bridge.action_trace
            report["last_provider_error_kind"]=bridge.last_error_kind
            try:bridge.close();report["controller_cleanup_confirmed"]=True
            except Exception:pass
        if workspace is not None:
            try:workspace.close();report["workspace_cleanup_confirmed"]=workspace.closed
            except Exception:pass
        report["wall_seconds"]=time.monotonic()-started
        args.output.write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(dict(quality_decision="inconclusive",functional_artifact_accepted=report.get("functional_artifact_accepted"),
        requests=report.get("budget",{}).get("requests"),error_type=report.get("error_type"))))
    return 0 if not report.get("error_type") and report["controller_cleanup_confirmed"] and report["workspace_cleanup_confirmed"] else 1


if __name__=="__main__":raise SystemExit(main())
