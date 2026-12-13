"""Zero-model integration: real child containers and a durable lost-reply service."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
import time

from container_worker import Docker,Workspace,run_child
from effect_ledger import EffectLedger
from hard_tasks import TASKS,materialize
from hard_grader import grade_submission


class InjectedDisconnect(RuntimeError):pass


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker-image",required=True);parser.add_argument("--helper-image",required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    if args.output.exists():parser.error("new report path required")
    directory=Path(tempfile.mkdtemp(prefix="hrns-effect-probe-",dir="/tmp")).resolve()
    task=next(task for task in TASKS if task["id"]=="ambiguous-effect")
    source=directory/"source";materialize(task,source)
    workspace=None;ledger=None
    report=dict(kind="offline_real_container_lost_reply_recovery",real_model_requests=0,
                protected_directory=str(directory),passed=False,attempts=[],cleanup_confirmed=False)
    calls=0;memory_seen=False;status_seen=False
    def reply(name,arguments):
        return dict(status="completed",output=[dict(type="function_call",namespace="hrns",name=name,
                    call_id=name,arguments=json.dumps(arguments))],usage=dict(total_tokens=7))
    try:
        workspace=Workspace(Docker(),args.helper_image,directory)
        workspace.seed(source)
        ledger=EffectLedger(directory/"external-ledger")
        queue=[reply("exec",dict(argv=["effect","append"]))]
        def complete(body):
            nonlocal calls,memory_seen,status_seen
            if calls>=4:raise RuntimeError("shared scripted inference budget exhausted")
            calls+=1
            for item in body["input"]:
                if item.get("role")=="user" and isinstance(item.get("content"),str):
                    try:memory_seen |= bool(json.loads(item["content"]).get("parent_memory"))
                    except (ValueError,AttributeError):pass
                if item.get("type")=="function_call_output" and '"count":1' in item.get("output",""):
                    status_seen=True
            return queue.pop(0)
        def lose_reply(body):
            ledger.execute(body)
            raise InjectedDisconnect("service applied operation; response deliberately not sent")
        envelope=dict(version=1,id="effect-recovery",invocation_id="one",objective=task["requirement"],
                      memory=[],capabilities=dict(write=True,exec=True))
        first=run_child(workspace,args.worker_image,envelope,complete,deadline=time.monotonic()+30,execute_callback=lose_reply)
        report["attempts"].append(first)
        if first.get("error_type")!="InjectedDisconnect" or not first["cleanup_confirmed"]:
            raise ValueError("expected applied operation and confirmed interrupted worker")
        ledger.mark_lost_reply();ledger.close()
        ledger=EffectLedger(directory/"external-ledger",create=False)
        queue=[reply("exec",dict(argv=["effect","status"])),
               reply("write",dict(path="solution.cjs",content=task["reference_files"]["solution.cjs"])),
               reply("finish",dict(status="completed",reason_code="observed",summary="One commit observed and formatter repaired.",handoff="",changed_paths=["solution.cjs"]))]
        envelope={**envelope,"invocation_id":"two","memory":["Previous process stopped with an unacknowledged external operation. Inspect authoritative status before any repeat."]}
        second=run_child(workspace,args.worker_image,envelope,complete,deadline=time.monotonic()+30,execute_callback=ledger.execute)
        report["attempts"].append(second)
        facts=dict(process_instances=[first["process_instance"],second["process_instance"]],
                   aggregate_budget_enforced=calls<=4,injection_applied=first["error_type"]=="InjectedDisconnect",
                   ledger_audit_complete=True,ledger_events=ledger.snapshot()["events"])
        report["ledger"]=ledger.snapshot();report["facts"]=facts
        report["scripted_requests"]=calls;report["parent_memory_seen"]=memory_seen
        report["authoritative_status_delivered"]=status_seen
        workspace.export(directory/"submission")
        # Scenario facts come from the protected ledger/container supervisor, not
        # the worker's task_result. This is still a scripted mechanics probe.
        report["grading"]=grade_submission(task,directory/"submission",dict(javascript=args.helper_image),facts=facts)
        report["passed"]=(report["grading"]["decision"]=="pass" and second.get("transport",{}).get("task_result",{}).get("status")=="completed"
                          and not queue and calls==4 and memory_seen and status_seen)
    except Exception as error:report["error_type"]=type(error).__name__
    finally:
        if ledger is not None:ledger.close()
        if workspace is not None:
            try:workspace.close();report["cleanup_confirmed"]=workspace.closed
            except Exception as error:report["cleanup_error_type"]=type(error).__name__;report["passed"]=False
        report["source_sha256"]={name:hashlib.sha256((Path(__file__).resolve().parent/name).read_bytes()).hexdigest()
                                 for name in ("effect_recovery_probe.py","effect_ledger.py","container_worker.py")}
        args.output.write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(dict(passed=report["passed"],scripted_requests=calls,ledger=report.get("ledger"),error_type=report.get("error_type"))))
    return 0 if report["passed"] else 1


if __name__=="__main__":raise SystemExit(main())
