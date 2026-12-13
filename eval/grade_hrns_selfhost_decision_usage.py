"""Independent offline Full check for contradictory decision-model token receipts."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile


def grade(binary):
    with tempfile.TemporaryDirectory(prefix="hrns-decision-usage-grade-", dir="/tmp") as tmp:
        base = Path(tmp)
        root = base / "workspace"
        root.mkdir()
        plugin = base / "probe.lua"
        plugin.write_text("""local h=hrns
h.tool {
  name='probe_decision_usage', description='Inspect a fixed decision response.',
  parameters=h.object({},{}),
  run=function()
    local decision=host.decide({model='clef',question='choose'})
    return {decision=decision,budget=host.budget_status()}
  end,
}
""")
        fixture = base / "fixture.json"
        fixture.write_text(json.dumps([
            {"choices": [{"message": {"role": "assistant", "tool_calls": [{
                "id": "decision-probe", "type": "function", "function": {
                    "name": "probe_decision_usage", "arguments": "{}"}}]},
                "finish_reason": "tool_calls"}], "usage": {"total_tokens": 1}},
            {"answers": ["a"], "usage": {"total_tokens": 2,
                "input_tokens": 2500, "output_tokens": 1500}},
        ]))
        config = base / "config.json"
        config.write_text(json.dumps({"model": "gpt-6.1-sol", "max_requests": 3,
            "max_total_tokens": 4000, "max_retries": 0,
            "elastic": {"decision": {"max_calls": 1,
                "models": {"clef": "https://example.invalid/decide"}}}}))
        run = subprocess.run([str(binary), "--root", str(root), "--preset", "full",
            "--plugin", str(plugin), "--fixture", str(fixture), "--config", str(config),
            "-p", "Run the fixed decision probe."], capture_output=True, text=True,
            timeout=30, env={"HOME": tmp, "PATH": "", "TMPDIR": tmp})
        state_path = root / ".hrns/main.json"
        if not state_path.exists():
            return {"pass": False, "reason": "no saved Full state", "exit": run.returncode,
                "stderr": run.stderr[:300]}
        state = json.loads(state_path.read_text())
        results = [row.get("content", "") for row in state.get("messages", [])
            if row.get("role") == "tool"]
        try:
            receipt = next(json.loads(row) for row in results if "decision_tokens" in row)
        except (StopIteration, ValueError):
            return {"pass": False, "reason": "no decision receipt", "exit": run.returncode,
                "tool_results": results[:2]}
        decision = receipt.get("decision", {})
        budget = receipt.get("budget", {})
        checks = {
            "sum_overrides_underreported_total": decision.get("tokens") == 4000,
            "shared_threshold_exhausted": budget.get("token_threshold_remaining") == 0,
            "decision_accounted": budget.get("decision_tokens") == 4000,
            "measured_usage": decision.get("estimated_usage") is False,
        }
        return {"pass": all(checks.values()), "checks": checks,
            "observed": {"decision_tokens": decision.get("tokens"),
                "remaining": budget.get("token_threshold_remaining"),
                "estimated": decision.get("estimated_usage")}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, required=True)
    args = parser.parse_args()
    result = grade(args.binary)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result["pass"] else 1)
