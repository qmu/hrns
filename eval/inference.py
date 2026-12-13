"""Paired stratified family-cluster bootstrap; approximate intervals, no release decision."""
import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import random
import statistics

from observations import InvalidObservations, require, summarize


def compare(manifest, observations, candidate, reference, *, draws=10000, seed=2026):
    require(type(draws) is int and 1000 <= draws <= 100000, "bootstrap draws outside 1000..100000")
    require(type(seed) is int, "bootstrap seed must be an integer")
    require(candidate != reference, "candidate and reference must differ")
    summary = summarize(manifest, observations)
    require(candidate in summary["metrics"] and reference in summary["metrics"],
            "candidate or reference absent from complete campaign")
    clusters = {}
    for stratum, tasks in sorted(summary["paired_by_stratum"].items()):
        families = defaultdict(list)
        for task in sorted(tasks, key=lambda task: task["task"]):
            # Collapse repetitions within each task before any family resampling.
            delta = statistics.mean(task["success"][candidate]) - statistics.mean(task["success"][reference])
            families[task["family"]].append(delta)
        clusters[stratum] = [(sum(values), len(values)) for _, values in sorted(families.items())]
    point = statistics.mean(sum(total for total, _ in families) / sum(size for _, size in families)
                            for families in clusters.values())
    result = {
        "candidate": candidate, "reference": reference,
        "metric": "equal_stratum_mean_paired_success_difference",
        "estimate": point,
        "families_per_stratum": {key: len(value) for key, value in clusters.items()},
        "task_count": summary["task_count"], "repetitions_per_task": manifest["repetitions"],
        "method": "paired_stratified_family_cluster_percentile_bootstrap",
        "draws": draws, "seed": seed, "nominal_one_sided_confidence": 0.95,
        "lower_bound": None, "upper_bound": None,
        "interval_status": "inconclusive", "decision": "inconclusive",
        "reason": "release gates and preregistered sample-design checks are not evaluated",
    }
    # Two is only a structural minimum for resampling, not an adequate sample-size rule.
    if any(len(families) < 2 for families in clusters.values()):
        result["interval_reason"] = "fewer_than_two_families_in_a_stratum"
        return result
    rng = random.Random(seed)
    samples = []
    for _ in range(draws):
        means = []
        for families in clusters.values():
            total, count = 0.0, 0
            for _ in range(len(families)):
                family_total, family_size = families[rng.randrange(len(families))]
                total += family_total
                count += family_size
            # All tasks in each selected family travel together. Unequal family
            # sizes retain task weighting rather than switching to family means.
            means.append(total / count)
        samples.append(statistics.mean(means))
    samples.sort()
    if samples[-1] - samples[0] <= 1e-12:
        result["interval_reason"] = "degenerate_bootstrap_distribution"
        return result
    # Empirical order statistics, conservatively rounded outward. The interval is
    # approximate: finite draws and a small number of families do not assure coverage.
    result["lower_bound"] = samples[math.floor(0.05 * (draws - 1))]
    result["upper_bound"] = samples[math.ceil(0.95 * (draws - 1))]
    result["interval_status"] = "estimated_approximate"
    result["interval_reason"] = "sample_size_and_coverage_require_preregistered_validation"
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("observations", type=Path)
    args = parser.parse_args()
    try:
        manifest = json.loads(args.manifest.read_text())
        observations = json.loads(args.observations.read_text())
        report = {"decision": "inconclusive", "comparisons": [
            compare(manifest, observations, "hrns-standard", reference)
            for reference in ("opencode", "codex")
        ]}
    except (InvalidObservations, ValueError, OSError) as error:
        parser.exit(2, f"invalid campaign: {error}\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
