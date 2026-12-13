"""Freeze a public development pilot without launching agents or reading credentials."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path

from development import TASKS


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                    separators=(",", ":")).encode()).hexdigest()


def plan(tasks=TASKS):
    groups = defaultdict(list)
    identifiers = set()
    for task in tasks:
        if task["id"] in identifiers:
            raise ValueError("duplicate task identifier")
        identifiers.add(task["id"])
        groups[task["stratum"]].append(task)
    if len(groups) != 6 or any(len(rows) < 2 for rows in groups.values()):
        raise ValueError("pilot requires six strata with two distinct families each")
    selected = []
    for stratum, rows in sorted(groups.items()):
        families = set()
        for task in sorted(rows, key=lambda row: row["id"]):
            if task["family"] in families:
                continue
            families.add(task["family"])
            selected.append({"id": task["id"], "family": task["family"],
                             "stratum": stratum, "task_sha256": digest(task)})
            if len(families) == 2:
                break
        if len(families) != 2:
            raise ValueError("pilot requires two distinct families per stratum")
    agents = ["hrns-standard", "opencode", "codex"]
    runs = []
    for repetition in range(2):
        for index, task in enumerate(selected):
            offset = (index + repetition) % len(agents)
            for agent in agents[offset:] + agents[:offset]:
                runs.append({"task": task["id"], "agent": agent,
                             "repetition": repetition})
    return {"kind": "public_development_pilot", "schema_version": 1,
            "selection": "lexicographic_first_two_distinct_families_per_stratum",
            "agents": agents, "repetitions": 2, "tasks": selected, "runs": runs,
            "live_execution_authorized": False,
            "model": None, "reasoning_effort": None, "budget_per_run": None,
            "max_campaign_runs": None,
            "readiness": {"model_and_effort_fixed": False,
                          "campaign_budget_authorized": False,
                          "codex_comparable_route_verified": False,
                          "arm64_vm_recovery_supported": False},
            "interpretation": "Development pilot only; no holdout or noninferiority claim. "
                              "Do not drop unsupported or failed runs from a paired campaign."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    print(json.dumps(plan(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
