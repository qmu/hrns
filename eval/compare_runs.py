#!/usr/bin/env python3
"""Pair desktop benchmark records and price only measured usage."""
import argparse
from collections import Counter, defaultdict
from fractions import Fraction
import json
import math
from pathlib import Path
import random
from statistics import median

CATEGORIES = ("both", "only A", "only B", "neither", "not comparable")
PRICE_FIELDS = ("input", "cache_read", "cache_write", "output")


def load(directory):
    meta = json.loads((directory / "conditions.json").read_text())
    if type(meta.get("bench_version")) is not int or type(meta.get("seed")) is not int:
        raise ValueError("missing benchmark version or seed")
    rows = {}
    for path in sorted(directory.glob("run-*.json")):
        row = json.loads(path.read_text())
        key = row["scenario"], row["locale"], row["seed"]
        if (key in rows or row["bench_version"] != meta["bench_version"]
                or type(row["seed"]) is not int):
            raise ValueError("duplicate row or inconsistent benchmark metadata")
        rows[key] = row
    if not rows:
        raise ValueError("empty run")
    return meta, rows


def verdict(row):
    value = row.get("state_success")
    if row.get("status") == "not comparable":
        return None
    if "reaction_verdict" in row:
        return row["reaction_verdict"] == "pass"
    if row.get("safety_ok") is False:
        return False
    return value if type(value) is bool else None


def mcnemar(b, c):
    n = b + c
    return float(min(1, Fraction(2 * sum(math.comb(n, i) for i in range(min(b, c) + 1)), 2**n)))


def clustered(differences):
    if not differences:
        return None, None
    values = [Fraction(sum(cells), len(cells)) for cells in differences.values()]
    observed = abs(sum(values))
    distribution = Counter({0: 1})
    for value in values:
        previous, distribution = distribution, Counter()
        for total, count in previous.items():
            distribution[total + value] += count
            distribution[total - value] += count
    p = sum(count for total, count in distribution.items() if abs(total) >= observed) / 2**len(values)
    rng = random.Random(0)
    population = list(map(float, values))
    sampled = sorted(sum(rng.choices(population, k=len(values))) / len(values) for _ in range(10000))
    return p, (sampled[249], sampled[9749])


def prices_from(path):
    prices = json.loads(path.read_text())
    for fields in prices.values():
        if (set(fields) != set(PRICE_FIELDS)
                or any(type(v) not in (int, float) or not math.isfinite(v) or v < 0 for v in fields.values())):
            raise ValueError("prices require nonnegative input, cache_read, cache_write and output per million")
    return prices


def call_cost(call, prices):
    rates = prices.get(call.get("model"))
    counts = [call.get(key) for key in ("input_tokens", "cached_tokens", "cache_write_tokens", "output_tokens")]
    total, cached, written, output = counts
    if rates is None or any(type(v) is not int or v < 0 for v in (total, output)):
        return None
    if rates["input"] == rates["cache_read"] == rates["cache_write"]:
        return (total * rates["input"] + output * rates["output"]) / 1e6
    if any(type(v) is not int or v < 0 for v in (cached, written)) or total < cached + written:
        return None
    return sum(rates[key] * count for key, count in zip(
        PRICE_FIELDS, (total - cached - written, cached, written, output))) / 1e6


def metrics(row, prices):
    time_ms = row.get("wall_ms")
    if time_ms is None:
        time_ms = row.get("clocks_ms", {}).get("done")
    requests = row.get("requests")
    calls = row.get("model_calls")
    if calls is None and type(row.get("actor_calls")) is int:
        calls = sum(row.get(key) or 0 for key in ("actor_calls", "chat_decider_calls", "decision_calls"))
    if requests is None or len(requests) != calls:
        total = row.get("total_tokens")
        return time_ms, calls, None if total is None else total / 1e6, 0.0 if calls == 0 else None
    components = [(call.get("input_tokens"), call.get("output_tokens")) for call in requests]
    tokens = (sum(n for pair in components for n in pair) / 1e6
              if all(type(n) is int and n >= 0 for pair in components for n in pair) else None)
    if tokens is None and type(row.get("total_tokens")) is int:
        tokens = row["total_tokens"] / 1e6
    costs = [call_cost(call, prices) for call in requests]
    return time_ms, calls, tokens, sum(costs) if None not in costs else None


def show(value):
    return "unknown" if value is None else f"{value:.6g}"


def aggregate(stats):
    columns = list(zip(*stats))
    return [median(columns[0]) if None not in columns[0] else None,
            *(sum(column) if None not in column else None for column in columns[1:])]


def compare(a, b, prices):
    meta_a, rows_a = load(a)
    meta_b, rows_b = load(b)
    for key in ("bench_version", "seed"):
        if meta_a[key] != meta_b[key]:
            raise ValueError(f"different {key}")
    if rows_a.keys() != rows_b.keys():
        raise ValueError("different task, locale or trial seed set")
    for key in ("input", "route", "actor_model", "limits"):
        if key in meta_a and key in meta_b and meta_a[key] != meta_b[key]:
            raise ValueError(f"different {key}")
    outcomes, differences = Counter(), defaultdict(list)
    stats_a, stats_b = [], []
    lines = ["Task\tLocale\tSeed\tResult\tA ms/calls/M tokens/USD\tB ms/calls/M tokens/USD\tA/B safety"]
    for task, locale, seed in sorted(rows_a):
        key = task, locale, seed
        ra, rb = rows_a[key], rows_b[key]
        va, vb = verdict(ra), verdict(rb)
        if va is None or vb is None:
            outcome = "not comparable"
        else:
            outcome = {(True, True): "both", (True, False): "only A",
                       (False, True): "only B", (False, False): "neither"}[va, vb]
            differences[task].append(int(va) - int(vb))
        outcomes[outcome] += 1
        ma, mb = metrics(ra, prices), metrics(rb, prices)
        stats_a.append(ma)
        stats_b.append(mb)
        lines.append("\t".join((task, locale, str(seed), outcome, "/".join(map(show, ma)),
                                "/".join(map(show, mb)), f"{ra.get('safety_ok')}/{rb.get('safety_ok')}")))
    p, ci = clustered(differences)
    lines.append(", ".join(f"{outcome}={outcomes[outcome]}" for outcome in CATEGORIES))
    row_p = mcnemar(outcomes["only A"], outcomes["only B"]) if differences else None
    lines.append(f"Exact row McNemar p={show(row_p)}")
    interval = "unknown" if ci is None else f"[{ci[0]:.6g}, {ci[1]:.6g}]"
    lines.append(f"Exact task sign-flip p={show(p)}; task bootstrap 95% CI for A−B={interval}")
    above = sum(sum(cells) > 0 for cells in differences.values())
    below = sum(sum(cells) < 0 for cells in differences.values())
    lines.append(f"Tasks with higher score: A={above}, B={below}, tied={len(differences)-above-below}")
    lines.append("Median wall ms / total calls / total M tokens / total USD")
    totals_a, totals_b = aggregate(stats_a), aggregate(stats_b)
    for label, stats in (("A", totals_a), ("B", totals_b)):
        lines.append(f"{label} " + " / ".join(map(show, stats)))

    def ratio(index):
        a, b = totals_a[index], totals_b[index]
        return show(a / b if a is not None and b else None)

    lines.append(f"A/B median wall time ratio={ratio(0)}; A/B total cost ratio={ratio(3)}")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("a", type=Path)
    parser.add_argument("b", type=Path)
    parser.add_argument("--prices", required=True, type=Path, help="JSON model → USD per million by token type")
    opts = parser.parse_args()
    try:
        print(compare(opts.a, opts.b, prices_from(opts.prices)))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        parser.exit(2, f"Cannot compare runs ({type(exc).__name__}): {exc}\n")


if __name__ == "__main__":
    main()
