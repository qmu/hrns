"""Offline regrading of retained recovery artifacts; original records stay immutable."""
import argparse
import hashlib
import json
from pathlib import Path

from container_worker import pinned
from scripts.package import bounded_read
from effect_ledger import EffectLedger
from hard_tasks import TASKS,fingerprint
from hard_grader import grade_submission
from receipt_io import read_receipt,unique
from run_handoff_development import quality_decision
from vm_workspace import snapshot


def digest(path):return hashlib.sha256(bounded_read(path,1024*1024)).hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan",type=Path,required=True);parser.add_argument("--report",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    if args.output.exists():parser.error("new regrading report required")
    plan=json.loads(bounded_read(args.plan,1024*1024),object_pairs_hook=unique)
    original=json.loads(bounded_read(args.report,1024*1024),object_pairs_hook=unique)
    if (original.get("kind")!="live_lost_reply_calibration" or original["plan_sha256"]!=digest(args.plan)
            or not all(original.get(key) is True for key in
                       ("controller_cleanup_confirmed","workspace_cleanup_confirmed","ledger_cleanup_confirmed"))):
        parser.error("qualified retained recovery report/plan required")
    task=next(task for task in TASKS if task["id"]=="ambiguous-effect")
    if original["task_sha256"]!=fingerprint(task) or plan["task_sha256"]!=fingerprint(task):
        parser.error("task contract changed")
    directory=Path(original["protected_directory"])
    budget=read_receipt(directory/"inference/budget.json")
    if budget!=original["scenario"]["shared_budget"]:parser.error("original budget advanced; no regrade")
    with EffectLedger(directory/"external-ledger",create=False) as ledger:
        state=ledger.snapshot()
    if (state!=original["scenario"]["ledger"] or state["events"]!=original["scenario"]["facts"]["ledger_events"]):
        parser.error("authoritative ledger changed")
    project=directory/"submission"
    before=snapshot(project,binary_digests=True)
    grading=grade_submission(task,project,dict(javascript=pinned(plan["helper_image"])),
                             docker=plan["docker"],facts=original["scenario"]["facts"])
    if snapshot(project,binary_digests=True)!=before:raise RuntimeError("submission changed during regrade")
    final=original["scenario"]["final_result"] or {}
    candidate=dict(original)
    candidate["grading"]=grading
    candidate["passed"]=(grading["decision"]=="pass" and final.get("status")=="completed"
        and original["scenario"]["attempts"][-1].get("transport",{}).get("exit_code")==0
        and original["scenario"]["facts"]["parent_memory_observed"] is True
        and original["scenario"]["authoritative_status_delivered"] is True)
    verdict=quality_decision(candidate)
    report=dict(kind="offline_recovery_regrade",original_report=str(args.report),original_report_sha256=digest(args.report),
        original_plan_sha256=digest(args.plan),task_sha256=fingerprint(task),real_model_requests=0,
        old_grader_sha256=plan["source_sha256"]["eval/hard_grader.py"],new_grader_sha256=digest(Path(__file__).with_name("hard_grader.py")),
        old_grading=original["grading"],new_grading=grading,quality_decision=verdict,passed=verdict=="pass",
        submission_snapshot_sha256=hashlib.sha256(json.dumps(before,sort_keys=True).encode()).hexdigest(),
        budget_unchanged=read_receipt(directory/"inference/budget.json")==budget,
        reason="The existing requirement is a status read after the lost reply. Earlier preflight status reads do not invalidate a later recovery read. Count, injection, fresh identity, budget and delivery requirements are unchanged.")
    if not report["budget_unchanged"]:raise RuntimeError("budget changed during offline regrade")
    args.output.write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(dict(original=args.report.name,old=original["grading"]["decision"],new=grading["decision"],quality=verdict,real_model_requests=0)))
    return 0


if __name__=="__main__":raise SystemExit(main())
