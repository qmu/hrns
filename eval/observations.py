"""Validate complete, paired campaign observations before statistical analysis.

Standard library only. Inputs come from the trusted evaluator, not agent output.
This module computes descriptive metrics; it never certifies noninferiority.
"""
import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import statistics


class InvalidObservations(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise InvalidObservations(message)


def identifier(value):
    return isinstance(value, str) and bool(value.strip())


def summarize(manifest, observations):
    require(isinstance(manifest, dict), "manifest must be an object")
    agents = manifest.get("agents")
    require(isinstance(agents, list) and len(agents) >= 2
            and all(identifier(a) for a in agents) and len(set(agents)) == len(agents),
            "agents must be distinct identifiers")
    repetitions = manifest.get("repetitions")
    require(type(repetitions) is int and repetitions > 0, "invalid repetitions")
    definitions = manifest.get("tasks")
    require(isinstance(definitions, list) and bool(definitions), "tasks are required")
    tasks, families = {}, {}
    for task in definitions:
        require(isinstance(task, dict), "task must be an object")
        require(all(identifier(task.get(k)) for k in ("id", "family", "stratum")),
                "task id, family and stratum are required")
        require(task["id"] not in tasks, "duplicate task")
        # Cross-stratum families require a different resampling design.
        require(families.get(task["family"], task["stratum"]) == task["stratum"],
                "a family cannot span strata")
        families[task["family"]] = task["stratum"]
        tasks[task["id"]] = task
    require(isinstance(observations, list), "observations must be an array")
    rows = {}
    for row in observations:
        require(isinstance(row, dict), "observation must be an object")
        require(identifier(row.get("task")) and row["task"] in tasks, "unknown task")
        require(identifier(row.get("agent")) and row["agent"] in agents, "unknown agent")
        repeat = row.get("repetition")
        require(type(repeat) is int and 0 <= repeat < repetitions, "unknown repetition")
        key = row["task"], row["agent"], repeat
        require(key not in rows, "duplicate observation")
        require(row.get("outcome") in ("completed", "timeout", "crash", "budget_exhausted"),
                "missing terminal outcome")
        require(type(row.get("passed")) is bool and type(row.get("claimed_complete")) is bool,
                "external verdict and completion claim are required")
        # Interrupted runs may leave useful partial changes, but cannot be counted as success.
        require(not row["passed"] or row["outcome"] == "completed",
                "interrupted run cannot count as success")
        wall = row.get("wall_seconds")
        require(type(wall) in (int, float) and math.isfinite(wall) and wall >= 0,
                "finite all-attempts wall time is required")
        rows[key] = row
    expected = len(tasks) * len(agents) * repetitions
    require(len(rows) == expected, "incomplete paired campaign; missing runs cannot be dropped")
    strata = sorted(set(task["stratum"] for task in tasks.values()))
    metrics = {}
    for agent in agents:
        selected = [row for row in observations if row["agent"] == agent]
        per_stratum = {
            stratum: statistics.mean(
                row["passed"] for row in selected if tasks[row["task"]]["stratum"] == stratum)
            for stratum in strata
        }
        metrics[agent] = {
            "attempts": len(selected),
            "equal_stratum_success": statistics.mean(per_stratum.values()),
            "success_by_stratum": per_stratum,
            "false_completion_rate": statistics.mean(
                row["claimed_complete"] and not row["passed"] for row in selected),
            "all_attempts_median_wall_seconds": statistics.median(
                row["wall_seconds"] for row in selected),
        }
    # Retain all task/repetition pairing and family membership for cluster inference.
    paired = defaultdict(list)
    for task_id, task in tasks.items():
        paired[task["stratum"]].append({
            "task": task_id, "family": task["family"],
            "success": {
                agent: [int(rows[task_id, agent, repeat]["passed"])
                        for repeat in range(repetitions)]
                for agent in agents
            },
        })
    return {
        "decision": "inconclusive",
        "reason": "descriptive observations only; inferential and security gates not evaluated",
        "task_count": len(tasks), "family_count": len(families),
        "metrics": metrics, "paired_by_stratum": dict(paired),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("observations", type=Path)
    args = parser.parse_args()
    try:
        result = summarize(json.loads(args.manifest.read_text()),
                           json.loads(args.observations.read_text()))
    except (InvalidObservations, ValueError, OSError) as error:
        parser.exit(2, f"invalid campaign: {error}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
