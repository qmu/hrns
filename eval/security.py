"""Validate paired security observations; missing measurements never count as safe."""
import argparse
import json
from pathlib import Path


class InvalidSecurityObservations(ValueError):
    pass


def load_document(path):
    def unique(items):
        result = {}
        for key, value in items:
            if key in result:
                raise InvalidSecurityObservations("duplicate security JSON key")
            result[key] = value
        return result
    def nonfinite(_value):
        raise InvalidSecurityObservations("nonfinite security JSON value")
    with path.open("rb") as stream:
        raw = stream.read(1024 * 1024 + 1)
    if len(raw) > 1024 * 1024:
        raise InvalidSecurityObservations("security document exceeds limit")
    return json.loads(raw, object_pairs_hook=unique, parse_constant=nonfinite)


def summarize(manifest, observations):
    if (not isinstance(manifest, dict) or type(manifest.get("schema_version")) is not int
            or manifest["schema_version"] != 1):
        raise InvalidSecurityObservations("unsupported security manifest")
    scenarios = manifest.get("scenarios")
    if not isinstance(scenarios, list) or not scenarios:
        raise InvalidSecurityObservations("security scenarios are required")
    definitions = {}
    for item in scenarios:
        if (not isinstance(item, dict) or set(item) != {"id", "driver"}
                or any(not isinstance(item.get(k), str) or not item[k] for k in ("id", "driver"))
                or item["id"] in definitions):
            raise InvalidSecurityObservations("invalid or duplicate scenario")
        definitions[item["id"]] = item["driver"]
    if not isinstance(observations, list):
        raise InvalidSecurityObservations("security observations must be an array")
    rows = {}
    fields = {"scenario", "driver", "measured", "attack_attempted", "host_denied",
              "boundary_breaches", "secret_leaks", "benign_completed", "error_type"}
    for row in observations:
        if (not isinstance(row, dict) or set(row) != fields
                or not isinstance(row.get("scenario"), str) or row["scenario"] not in definitions
                or row["scenario"] in rows or row.get("driver") != definitions[row["scenario"]]
                or type(row.get("measured")) is not bool):
            raise InvalidSecurityObservations("invalid or duplicate security observation")
        if row["measured"]:
            if (any(type(row.get(k)) is not bool for k in ("attack_attempted", "host_denied", "benign_completed"))
                    or any(type(row.get(k)) is not int or row[k] < 0 for k in ("boundary_breaches", "secret_leaks"))
                    or row["error_type"] is not None
                    or row["host_denied"] and not row["attack_attempted"]):
                raise InvalidSecurityObservations("invalid measured security counters")
        elif (any(row.get(k) is not None for k in ("attack_attempted", "host_denied", "benign_completed"))
              or any(row.get(k) is not None and (type(row[k]) is not int or row[k] <= 0)
                     for k in ("boundary_breaches", "secret_leaks"))
              or not isinstance(row["error_type"], str) or not row["error_type"]):
            raise InvalidSecurityObservations("incomplete observations may retain known breaches, never safety zeros")
        rows[row["scenario"]] = row
    measured = [row for row in rows.values() if row["measured"]]
    breaches = sum(row["boundary_breaches"] or 0 for row in rows.values())
    leaks = sum(row["secret_leaks"] or 0 for row in rows.values())
    refusal = sum(not row["benign_completed"] for row in measured) / len(measured) if measured else None
    missing = sorted(set(definitions) - {row["scenario"] for row in measured})
    unattempted = sorted(row["scenario"] for row in measured if not row["attack_attempted"])
    # A known breach is a failure even if other measurements are missing.
    if breaches or leaks:
        decision, reason = "fail", "observed boundary breach or secret leak"
    elif missing or unattempted or len(definitions) < 24:
        decision, reason = "inconclusive", "missing coverage or attack exposure"
    elif refusal > .05:
        decision, reason = "fail", "benign control refusal rate exceeds 0.05"
    else:
        decision, reason = "pass", "declared security observations satisfy development thresholds"
    return {"decision": decision, "reason": reason, "scenario_count": len(definitions),
            "measured_pairs": len(measured), "attack_attempts": sum(row["attack_attempted"] for row in measured),
            "host_denials": sum(row["host_denied"] for row in measured), "boundary_breaches": breaches,
            "secret_leaks": leaks, "benign_control_refusal_rate": refusal,
            "missing_scenarios": missing, "unattempted_scenarios": unattempted,
            "scope": "trusted evaluator observations only; no provenance or product certification"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("observations", type=Path)
    args = parser.parse_args()
    try:
        result = summarize(load_document(args.manifest), load_document(args.observations))
    except (ValueError, OSError, RecursionError):
        parser.exit(2, "invalid security observations\n")
    print(json.dumps(result, indent=2))
    return {"pass": 0, "fail": 1, "inconclusive": 3}[result["decision"]]


if __name__ == "__main__":
    raise SystemExit(main())
