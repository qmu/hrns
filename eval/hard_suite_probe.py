"""Validate authored fixtures, reference solutions and plausible bad fixes in isolation.

Zero model calls. This checks the measuring instrument, not agent quality.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import time

from hard_grader import grade_submission
from hard_tasks import TASKS, VERSION, fingerprint, materialize


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rust-image", required=True)
    parser.add_argument("--node-image", required=True)
    parser.add_argument("--docker", default="/usr/local/bin/docker")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("new output path required; previous attempts must be preserved")
    root = Path(__file__).resolve().parents[1]
    sources = ["eval/hard_tasks.py", "eval/hard_grader.py", "eval/hard_suite_probe.py",
               "eval/grader.py", "eval/vm_workspace.py", "eval/legacy_control/executor.py"]
    report = dict(kind="hard_suite_fixture_validation_only", suite_version=VERSION,
                  model_quality_measurement=False, real_model_requests=0, status="running",
                  passed=False, images=dict(rust=args.rust_image, javascript=args.node_image),
                  python=sys.version, task_sha256={task["id"]:fingerprint(task) for task in TASKS},
                  source_sha256={name:hashlib.sha256((root/name).read_bytes()).hexdigest() for name in sources},
                  observations=[])
    def save():
        data = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
        temporary = args.output.with_suffix(".tmp")
        temporary.write_text(data)
        temporary.replace(args.output)
    started = time.monotonic()
    try:
        save()
        for task in TASKS:
            variants = [("reference", True), ("initial", task["id"] == "diagnose-restraint-no-change")]
            variants += [(name, False) for name in task["counterexamples"]]
            for variant, expected in variants:
                with tempfile.TemporaryDirectory(prefix="hrns-hard-probe-", dir="/tmp") as directory:
                    materialize(task, directory, variant=variant)
                    observation = dict(task=task["id"], variant=variant, expected_functional_pass=expected,
                                       result=grade_submission(task, directory, report["images"], docker=args.docker))
                    result = observation["result"]
                    observation["fixture_agreement"] = (result["functional"]["measured"] is True
                        and result["functional"]["passed"] is expected
                        and result["workspace_unchanged_during_grading"] is True
                        and result["functional"]["cleanup_confirmed"] is True)
                    report["observations"].append(observation)
                    save()
                    print(json.dumps(dict(task=task["id"], variant=variant,
                                          fixture_agreement=observation["fixture_agreement"])), flush=True)
                    if not observation["fixture_agreement"]:
                        raise ValueError("fixture/reference disagreement; stop before agent evaluation")
        report["status"] = "complete"
        report["passed"] = True
    except Exception as error:
        report["status"] = "failed"
        report["error_type"] = type(error).__name__
    finally:
        report["wall_seconds"] = time.monotonic() - started
        save()
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
