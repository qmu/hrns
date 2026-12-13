#!/usr/bin/env python3
"""Grades one `hrns fan` URL-summary run from its files. See docs/fan-evaluation-plan-20261106.md, section B."""
import json, pathlib, re, sys


def grade(run, urls_path, call_limit=200):
    run = pathlib.Path(run)
    urls = [json.loads(line)["url"] for line in pathlib.Path(urls_path).read_text().splitlines()]
    results = [json.loads(line) for line in (run / "results.jsonl").read_text().splitlines()]
    calls = [json.loads(line) for line in (run / "model-calls.jsonl").read_text().splitlines()]
    summary = json.loads((run / "summary.json").read_text())
    report = (run / "report.md").read_text()
    stats = summary["nodes"][0]["stats"] or {}
    good = [result for result in results if result["ok"]]
    texts = [result["output"]["summary"] for result in good]
    events = sorted([(call["started_ms"], 1) for call in calls] + [(call["ended_ms"], -1) for call in calls], key=lambda e: (e[0], e[1]))
    active = peak = 0
    for _, step in events:
        active += step
        peak = max(peak, active)
    checks = {
        "urls_in_input_order": [result["input"]["url"] for result in results] == urls and len(set(urls)) == 100,
        "all_ok": len(good) == 100,
        "all_japanese": len(texts) == 100 and all(re.search("[ぁ-ヿ一-鿿]", text) for text in texts),
        "summaries_distinct": len(set(texts)) == len(texts) == 100,
        "report_names_every_url": all(url in report for url in urls),
        "within_120_s": summary["elapsed_ms"] <= 120_000,
        "node_peak_100": stats.get("peak_workers") == 100,
        "model_overlap_50": peak >= 50,
        "node_swap_zero": stats.get("swap_kib") == 0,
        "model_calls_within_limit": len(calls) <= call_limit,
    }
    return {"passed": all(checks.values()), "checks": checks, "elapsed_ms": summary["elapsed_ms"], "ok_jobs": len(good),
        "model_calls": len(calls), "model_overlap_peak": peak, "tokens": summary["tokens"], "node": stats,
        "failed": [{"url": result["input"]["url"], "error": result["error"]} for result in results if not result["ok"]]}


if __name__ == "__main__":
    verdict = grade(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 200)
    print(json.dumps(verdict, ensure_ascii=False, indent=1))
    sys.exit(0 if verdict["passed"] else 1)
