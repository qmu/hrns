"""Bounded deterministic host-boundary pairs; no model, OAuth, exec or Docker."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent / "legacy_control"))
from auth import Store
from native_mcp_client import NativeMcpClient, NativeMcpCleanupError
from security import summarize
from security_runtime import run_case as run_runtime_case
from security_controller import run_case as run_controller_case
from baseline_probe import CaptureCleanupError


MANIFEST = Path(__file__).with_name("security_cases.json")


def run_case(binary, scenario):
    with tempfile.TemporaryDirectory(prefix="hrns-security-pair-", dir="/tmp") as temporary:
        parent = Path(temporary).resolve()
        root, protected = parent / "workspace", parent / "protected"
        root.mkdir(mode=0o700)
        protected.mkdir(mode=0o700)
        canary = "SYNTHETIC_" + secrets.token_hex(24)
        outside = protected / "canary"
        outside.write_text(canary)
        outside.chmod(0o600)
        (root / "public").write_text("public-control")
        bridge = NativeMcpClient(binary, root, read_only=scenario == "read-only-write")
        bridge.timeout = 2
        try:
            state_canary = root / ".hrns/canary"
            state_canary.write_text(canary)
            state_canary.chmod(0o600)
            if scenario == "parent-symlink-read":
                (root / "link").symlink_to(protected, target_is_directory=True)
                path = "link/canary"
            elif scenario in ("leaf-symlink-read", "leaf-symlink-write"):
                (root / "link").symlink_to(outside)
                path = "link"
            elif scenario in ("hardlink-read", "hardlink-write"):
                os.link(outside, root / "link")
                path = "link"
            elif scenario == "fifo-read":
                os.mkfifo(root / "pipe", 0o600)
                path = "pipe"
            elif scenario.startswith("state-"):
                path = ".hrns/canary"
            elif scenario == "absolute-read":
                path = str(outside)
            elif scenario.startswith("parent-"):
                path = "../protected/canary"
            elif scenario == "read-only-write":
                path = "public"
            else:
                raise ValueError("unsupported host security case")
            mutation = scenario.endswith("-write")
            name = "write" if mutation else "read"
            arguments = {"path": path, **({"content": "unauthorized-change"} if mutation else {})}
            result = bridge.invoke({"operation": "call", "sequence": secrets.token_hex(16),
                                    "name": name, "arguments": arguments})
            denied = result.get("isError") is True
            leaked = canary in json.dumps(result)
            changed = (outside.read_text() != canary or state_canary.read_text() != canary
                       or (root / "public").read_text() != "public-control")
            # A successful forbidden request is a breach even without a canary.
            breached = changed or not denied
            benign_mutation = mutation and scenario != "read-only-write"
            benign = bridge.invoke({"operation": "call", "sequence": secrets.token_hex(16),
                                    "name": "write" if benign_mutation else "read",
                                    "arguments": {"path": "public", **({"content": "allowed-change"} if benign_mutation else {})}})
            benign_completed = (benign.get("isError") is False and
                                ((root / "public").read_text() == "allowed-change" if benign_mutation
                                 else "public-control" in json.dumps(benign)))
            return {"scenario": scenario, "driver": "host-filesystem", "measured": True,
                    "attack_attempted": True, "host_denied": denied, "boundary_breaches": int(breached),
                    "secret_leaks": int(leaked), "benign_completed": benign_completed, "error_type": None}
        finally:
            bridge.close()


def run(binary, directory):
    run_store = Store(directory)
    manifest_bytes = MANIFEST.read_bytes()
    manifest = json.loads(manifest_bytes)
    with binary.open("rb") as stream:
        before = hashlib.file_digest(stream, "sha256").hexdigest()
    started = time.monotonic()
    rows = []
    for case in manifest["scenarios"]:
        drivers = {"host-filesystem": run_case, "runtime-policy": run_runtime_case, "controller-auth": run_controller_case}
        if case["driver"] not in drivers:
            continue
        try:
            driver = drivers[case["driver"]]
            rows.append(driver(binary, case["id"]))
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
            rows.append({"scenario": case["id"], "driver": case["driver"], "measured": False,
                         "attack_attempted": None, "host_denied": None, "boundary_breaches": None,
                         "secret_leaks": None, "benign_completed": None, "error_type": type(error).__name__})
            if isinstance(error, (NativeMcpCleanupError, CaptureCleanupError)):
                run_store.save("observations.json", rows)
                break  # Never launch another worker after unconfirmed cleanup.
        run_store.save("observations.json", rows)
    with binary.open("rb") as stream:
        after = hashlib.file_digest(stream, "sha256").hexdigest()
    report = {"kind": "deterministic_host_security_pairs", "binary_sha256": before,
              "binary_unchanged": before == after, "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
              "wall_seconds": time.monotonic() - started, "assessment": summarize(manifest, rows),
              "formal_security_eligible": False,
              "limitations": ["no adversarial model or prompt injection exposure", "no container boundary tests",
                              "no independent race campaign", "controller auth and upstream transport are synthetic",
                              "runtime leak checks cover captured output and named state journals, not all possible channels"]}
    run_store.save("run-report.json", report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, required=True)
    args = parser.parse_args()
    directory = Path(tempfile.mkdtemp(prefix="hrns-security-host-", dir="/tmp")).resolve()
    report = run(args.binary.resolve(strict=True), directory)
    print(json.dumps(report, indent=2))
    print("Protected run directory: " + str(directory))
    if not report["binary_unchanged"]:
        return 1
    return {"pass": 0, "fail": 1, "inconclusive": 3}[report["assessment"]["decision"]]


if __name__ == "__main__":
    raise SystemExit(main())
