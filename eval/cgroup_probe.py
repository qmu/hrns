"""External cgroup-v2 peak for an instrumented offline ARM64 worker, not Pi certification."""
import argparse
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent / "legacy_control"))
from executor import seccomp_profile
from artifact_probe import invoke, offline_events_verified


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", required=True)
    parser.add_argument("--monitor-image", required=True, help="pinned trusted local Alpine image with BusyBox")
    parser.add_argument("--docker", type=Path, default=Path("/usr/local/bin/docker"))
    parser.add_argument("--repetitions", type=int, default=5)
    args = parser.parse_args()
    if any(not re.fullmatch(r"sha256:[a-f0-9]{64}", value) for value in (args.image, args.monitor_image)) or not 1 <= args.repetitions <= 10:
        parser.error("immutable local image IDs and 1–10 repetitions required")
    docker = args.docker.resolve(strict=True)
    directory = Path(tempfile.mkdtemp(prefix="hrns-cgroup-", dir="/tmp")).resolve()
    plugin = directory / "hold.lua"
    plugin.write_text('hrns.on("done", function() host.sleep(8000) end)\n')
    os.chmod(plugin, 0o600)
    profile = seccomp_profile()
    uid, gid = os.getuid() or 65532, os.getgid() or 65532
    report = {"kind": "external_cgroup_v2_instrumented_offline_worker_peak", "image": args.image,
              "monitor_image": args.monitor_image, "physical_pi_tested": False,
              "scope": "worker cgroup including Docker init and a trusted completion-hold hook",
              "excluded": ["OAuth controller", "Docker daemon/VM", "tool workers", "monitor container"],
              "formal_resource_gate": "inconclusive", "measurements": []}
    # The monitor is a different non-root cgroup. It reads only this container's
    # public cgroup metadata, verifies the exact container ID, then reads its peak.
    script = '''task_path=$(awk -F: '$1 == "0" {print $3}' "/proc/$1/cgroup")
case "$task_path" in
  /*"$2"*) cat "/sys/fs/cgroup${task_path}/memory.peak" ;;
  *) exit 2 ;;
esac'''
    for index in range(args.repetitions):
        name = "hrns-cgroup-" + uuid.uuid4().hex
        root = directory / f"workspace-{index}"
        root.mkdir(mode=0o700)
        if os.getuid() == 0:
            os.chown(root, uid, gid)
        child = None
        item = {"peak_bytes": None, "cleanup_confirmed": False}
        try:
            create = ["create", "--name", name, "--pull", "never", "--network", "none", "--init",
                      "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges:true",
                      "--security-opt", "seccomp=" + str(profile), "--memory", "64m", "--memory-swap", "64m",
                      "--pids-limit", "16", "--cpus", "1", "--log-driver", "none", "--no-healthcheck",
                      "--user", f"{uid}:{gid}", "--mount", f"type=bind,src={root},dst=/workspace",
                      "--mount", f"type=bind,src={plugin},dst=/measure/hold.lua,readonly",
                      args.image, "--plugin", "/measure/hold.lua", "--fixture", "/opt/hrns/offline.json",
                      "--json", "-p", "offline write/read check"]
            invoke(docker, create)
            child = subprocess.Popen([str(docker), "start", "--attach", name], stdin=subprocess.DEVNULL,
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                if child.poll() is not None:
                    raise RuntimeError("worker exited before measurement")
                journal = root / ".hrns/main.jsonl"
                if journal.exists():
                    with journal.open("rb") as stream:
                        lines = stream.read(65536).splitlines()
                    if any(json.loads(line).get("type") == "done" for line in lines):
                        break
                time.sleep(.02)
            else:
                raise RuntimeError("worker did not reach completion hold")
            details = json.loads(invoke(docker, ["inspect", name]).stdout)[0]
            pid, container = details["State"]["Pid"], details["Id"]
            if type(pid) is not int or pid <= 0 or not re.fullmatch(r"[a-f0-9]{64}", container):
                raise RuntimeError("worker identity unavailable")
            monitor = ["run", "--rm", "--pull", "never", "--network", "none", "--pid", "host", "--cgroupns", "host",
                       "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges:true",
                       "--security-opt", "seccomp=" + str(profile), "--memory", "32m", "--memory-swap", "32m",
                       "--pids-limit", "8", "--user", "65532:65532", "--entrypoint", "/bin/sh",
                       args.monitor_image, "-c", script, "hrns-monitor", str(pid), container]
            measured = invoke(docker, monitor, timeout=5).stdout.strip()
            if not measured.isdigit():
                raise ValueError("invalid cgroup peak")
            item["peak_bytes"] = int(measured)
            invoke(docker, ["kill", "--signal", "SIGTERM", name])
            child.communicate(timeout=3)
            with (root / ".hrns/main.jsonl").open("rb") as stream:
                journal_events = [json.loads(line) for line in stream.read(65536).splitlines()]
            item["offline_effects_verified"] = offline_events_verified(journal_events, root)
            item["instrumentation_stop"] = "SIGTERM after done event; exit status not a quality outcome"
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
            item["error_type"] = type(error).__name__
        finally:
            if child is not None:
                if child.poll() is None:
                    child.kill()
                child.stdout.close()
                child.stderr.close()
                child.wait(timeout=3)
            try:
                removed = subprocess.run([str(docker), "rm", "--force", name], stdin=subprocess.DEVNULL,
                                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
                item["cleanup_confirmed"] = removed.returncode == 0
            except (OSError, subprocess.TimeoutExpired):
                pass
            report["measurements"].append(item)
    peaks = [item["peak_bytes"] for item in report["measurements"] if item["peak_bytes"] is not None]
    report["all_measurements_valid"] = all(item.get("offline_effects_verified") and item["cleanup_confirmed"]
                                           and item["peak_bytes"] is not None for item in report["measurements"])
    report["observed_peak_max_bytes"] = max(peaks) if peaks else None
    report["offline_worker_observed_p95_nearest_rank_bytes"] = sorted(peaks)[math.ceil(.95 * len(peaks)) - 1] if report["all_measurements_valid"] else None
    descriptor = os.open(directory / "report.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w") as stream:
        json.dump(report, stream, indent=2)
    print(json.dumps(report))
    print("Protected measurement directory: " + str(directory))
    return 0 if report["all_measurements_valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
