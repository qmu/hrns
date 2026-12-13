"""Frozen physical TUI grade for a Full self-development policy preflight task."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
CASE = "test_native_terminal.NativeTerminalTests.test_tui_rejects_existing_queue_parent_with_different_policy"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", required=True, type=Path)
    args = parser.parse_args()
    env = os.environ.copy()
    env["HRNS_TUI_BIN"] = str(args.binary.resolve())
    env["PYTHONPATH"] = str(ROOT / "eval")
    result = subprocess.run(
        [sys.executable, "-m", "unittest", CASE], cwd=ROOT, env=env,
        text=True, capture_output=True, timeout=45, check=False,
    )
    report = {
        "kind": "selfhost_tui_parent_policy_grade",
        "case": CASE,
        "passed": result.returncode == 0,
        "exit_code": result.returncode,
        "stdout": result.stdout[-2000:],
        "stderr": result.stderr[-4000:],
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
