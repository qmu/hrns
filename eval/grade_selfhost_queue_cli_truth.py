"""Independent process grade for truthful native CLI queue observation."""
import argparse
import fcntl
import json
from pathlib import Path
import subprocess
import tempfile


def command(binary, queue, *args):
    return subprocess.run([str(binary), "queue", str(queue), *map(str, args)],
                          capture_output=True, text=True, timeout=5,
                          env={"HOME": str(queue.parent), "PATH": "", "TMPDIR": str(queue.parent)})


def grade(binary):
    with tempfile.TemporaryDirectory(prefix="hrns-cli-truth-grade-") as name:
        base = Path(name)
        queue = base / "queue"
        job = base / "job.json"
        job.write_text(json.dumps({"id": "orphan", "prompt": "PRIVATE-CLI-PROMPT"}))
        submitted = command(binary, queue, "enqueue", job)
        if submitted.returncode != 0:
            return {"passed": False, "reason": "enqueue_failed", "exit_code": submitted.returncode}
        record = queue / ".hrns/queue.record"
        state = json.loads(record.read_text())
        state["jobs"][0]["status"] = "running"
        record.write_text(json.dumps(state))
        original = record.read_bytes()
        lock_path = queue / ".hrns/daemon.lock"
        lock_path.touch(mode=0o600)
        lock_path.chmod(0o600)
        with lock_path.open("r+") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            try:
                active_status = command(binary, queue, "status")
                active_result = command(binary, queue, "result", "orphan")
            finally:
                fcntl.flock(lock, fcntl.LOCK_UN)
        absent_status = command(binary, queue, "status")
        absent_result = command(binary, queue, "result", "orphan")
        responses = [active_status, active_result, absent_status, absent_result]
        if any(item.returncode != 0 for item in responses):
            return {"passed": False, "reason": "observation_failed",
                    "exit_codes": [item.returncode for item in responses]}
        active = json.loads(active_status.stdout)
        active_job = json.loads(active_result.stdout)
        absent = json.loads(absent_status.stdout)
        absent_job = json.loads(absent_result.stdout)
        checks = {
            "active_owner_visible": active.get("owner_active") is True,
            "active_job_still_running": active["jobs"][0]["status"] == "running"
                and active_job["status"] == "running",
            "absent_owner_visible": absent.get("owner_active") is False,
            "orphan_status_unknown": absent["jobs"][0]["status"] == "unknown"
                and absent["jobs"][0].get("recorded_status") == "running",
            "orphan_result_unknown": absent_job["status"] == "unknown"
                and absent_job.get("recorded_status") == "running"
                and "effects may have occurred" in absent_job.get("reason", ""),
            "private_prompt_not_returned": all("PRIVATE-CLI-PROMPT" not in item.stdout
                for item in responses),
            "observation_read_only": record.read_bytes() == original,
        }
        return {"passed": all(checks.values()), "checks": checks}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    result = grade(parser.parse_args().binary.resolve())
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["passed"] else 1)
