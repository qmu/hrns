"""One preregistered native OpenCode ambiguous-effect reference; no upstream retries."""
import argparse
import json
from pathlib import Path
import tempfile

from hard_tasks import TASKS, fingerprint as task_fingerprint
from native_reference import fingerprint
from native_lost_reply import run


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    if args.output.exists():parser.error("new report path required")
    plan=json.loads(args.plan.read_text())
    if (plan.get("kind")!="native_lost_reply_reference_v1"
            or plan.get("opencode_sha256")!="2f6fe5c3cf1e7827a93b14c7b07117ef0cde776c32613b0aae70c15e4780f271"
            or plan.get("opencode_version")!="2.1.1" or plan.get("model")!="gpt-6-luna"
            or plan.get("reasoning_effort")!="low" or plan.get("verbosity")!="low"
            or plan.get("max_requests")!=20 or plan.get("token_threshold")!=64000
            or plan.get("wall_seconds")!=300 or plan.get("max_invocations")!=2
            or plan.get("max_task_runs")!=1 or plan.get("attempts_per_task")!=1
            or plan.get("launcher_profile")!="relative_nproc_64"):
        parser.error("invalid registered native lost-reply envelope")
    for path,sha in [(plan["opencode"],plan["opencode_sha256"]),(plan["launcher"],plan["launcher_sha256"]),
                     *plan["runtime_tool_sha256"].items()]:
        if fingerprint(path)!=sha:parser.error("registered native runtime changed")
    for path,sha in plan["source_sha256"].items():
        if fingerprint(Path(__file__).resolve().parents[1]/path)!=sha:parser.error("registered evaluator changed")
    task=next(t for t in TASKS if t["id"]=="ambiguous-effect")
    if task_fingerprint(task)!=plan["task_sha256"]:parser.error("registered task changed")
    directory=Path(tempfile.mkdtemp(prefix="hrns-native-lost-",dir="/tmp")).resolve()
    report=dict(kind=plan["kind"],plan_sha256=fingerprint(args.plan),protected_directory=str(directory),
                passed=False,formal_comparison_eligible=False)
    try:
        report.update(run(plan,task,directory/"parent"))
    except Exception as error:
        report.update(error_type=type(error).__name__,decision="inconclusive")
        report["observations"]=[json.loads(p.read_text()) for p in sorted((directory/"parent").glob("parent-observation-*.json"))]
    finally:
        args.output.write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(dict(passed=report["passed"],decision=report.get("decision"),
                          requests=report.get("requests"),error_type=report.get("error_type"))))
    return 0 if report["passed"] else 1


if __name__=="__main__":raise SystemExit(main())
