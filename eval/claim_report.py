"""Read-only claim-vs-grader table over existing reports; never rescores or rewrites them."""
import argparse
import json
from collections import Counter
from pathlib import Path

from run_child_development import claim_vs_grader


def runs(report):
    for run in report.get("runs", []) if isinstance(report.get("runs"), list) else []:
        if isinstance(run, dict):
            yield run


def classify(run):
    if isinstance(run.get("claim_vs_grader"), str):
        return run["claim_vs_grader"]
    worker = run.get("worker") if isinstance(run.get("worker"), dict) else {}
    transport = worker.get("transport") if isinstance(worker.get("transport"), dict) else {}
    result = transport.get("task_result") if isinstance(transport.get("task_result"), dict) else {}
    grading = run.get("grading") if isinstance(run.get("grading"), dict) else {}
    return claim_vs_grader(result.get("status"), grading.get("decision"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", nargs="+", type=Path)
    args = parser.parse_args()
    total = Counter()
    for path in args.reports:
        try:
            report = json.loads(path.read_text())
        except (OSError, ValueError):
            continue
        for run in runs(report):
            label = classify(run)
            total[label] += 1
            if label == "overclaim":
                print(f"overclaim {path.name} {run.get('task')}")
    print(json.dumps(dict(sorted(total.items()))))


if __name__ == "__main__":
    main()
