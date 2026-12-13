"""Current ARM64 scratch artifact inventory and bounded offline container checks.

Not Pi hardware, peak-memory measurement, or an untrusted candidate supervisor.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile
import time
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent / "legacy_control"))
from executor import collect, seccomp_profile


def offline_events_verified(events, workspace):
    try:
        tools = [event for event in events if event.get("type") == "tool_end"]
        return ([(event.get("name"), event.get("is_error")) for event in tools] == [("write", False), ("read", False)]
                and "Hello from hrns." in tools[1].get("result", "")
                and any(event.get("type") == "done" for event in events)
                and (workspace / "hello.txt").read_bytes() == b"Hello from hrns.\n")
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return False


def offline_verified(stdout, workspace):
    try:
        return offline_events_verified([json.loads(line)["event"] for line in stdout.splitlines()], workspace)
    except (ValueError, TypeError, KeyError):
        return False


def invoke(docker, arguments, timeout=15):
    return subprocess.run([str(docker), *arguments], stdin=subprocess.DEVNULL,
                          capture_output=True, timeout=timeout, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--docker", type=Path, default=Path("/usr/local/bin/docker"))
    parser.add_argument("--image", required=True, help="trusted locally built immutable image ID")
    parser.add_argument("--repetitions", type=int, default=5)
    args = parser.parse_args()
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", args.image) or not 1 <= args.repetitions <= 30:
        parser.error("local image ID and 1–30 repetitions required")
    docker = args.docker.resolve(strict=True)
    directory = Path(tempfile.mkdtemp(prefix="hrns-artifact-", dir="/tmp")).resolve()
    metadata = json.loads(invoke(docker, ["image", "inspect", args.image]).stdout)[0]
    report = {"kind": "arm64_scratch_artifact_offline_probe", "image": args.image,
              "os": metadata["Os"], "architecture": metadata["Architecture"],
              "image_uncompressed_layer_bytes": metadata["Size"],
              "configured_image_user": metadata["Config"]["User"],
              "physical_pi_tested": False, "peak_memory_p95_bytes": None,
              "whole_oauth_deployment_footprint": "not_measured",
              "formal_resource_gate": "inconclusive", "passed": False, "runs": []}
    if report["os"] != "linux" or report["architecture"] != "arm64" or metadata["Size"] > 10 * 1024 * 1024:
        raise ValueError("expected small trusted Linux ARM64 artifact")
    profile = seccomp_profile()
    for index in range(args.repetitions):
        workspace = directory / f"workspace-{index}"
        workspace.mkdir(mode=0o700)
        uid, gid = os.getuid() or 65532, os.getgid() or 65532
        if os.getuid() == 0:
            os.chown(workspace, uid, gid)
        name = "hrns-artifact-" + uuid.uuid4().hex
        process = None
        item = {"cleanup_confirmed": False}
        started = time.monotonic()
        try:
            create = ["create", "--name", name, "--pull", "never", "--network", "none", "--init",
                      "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges:true",
                      "--security-opt", "seccomp=" + str(profile), "--memory", "64m", "--memory-swap", "64m",
                      "--pids-limit", "16", "--cpus", "1", "--ulimit", "nofile=256:256", "--ulimit", "core=0:0",
                      "--user", f"{uid}:{gid}", "--log-driver", "none", "--no-healthcheck",
                      "--mount", f"type=bind,src={workspace},dst=/workspace",
                      args.image, "--fixture", "/opt/hrns/offline.json", "--json", "-p", "offline write/read check"]
            invoke(docker, create)
            if index == 0:
                archive = directory / "filesystem.tar"
                invoke(docker, ["export", "--output", str(archive), name])
                files = []
                with tarfile.open(archive) as contents:
                    for entry in contents:
                        if entry.isfile():
                            files.append({"path": entry.name, "bytes": entry.size})
                            if entry.name.lstrip("./") == "hrns":
                                binary = contents.extractfile(entry).read()
                                report["binary_sha256"] = hashlib.sha256(binary).hexdigest()
                                report["binary_bytes"] = len(binary)
                                # ELF64, little endian, AArch64. No extraction of arbitrary paths.
                                report["elf_aarch64"] = (binary[:6] == b"\x7fELF\x02\x01"
                                                          and int.from_bytes(binary[18:20], "little") == 183)
                report["filesystem_files"] = files
                report["filesystem_regular_file_bytes"] = sum(entry["bytes"] for entry in files)
                # Exporting a created container includes runtime /etc injection files;
                # report inventory separately from immutable image layer size.
            process = subprocess.Popen([str(docker), "start", "--attach", name], stdin=subprocess.DEVNULL,
                                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            output, truncated, timed_out = collect(process, 65536, time.monotonic() + 15)
            item.update(output_truncated=truncated, timed_out=timed_out,
                        stdout_bytes=len(output["stdout"]), stderr_bytes=len(output["stderr"]))
            if not timed_out:
                item["exit_code"] = process.wait(timeout=2)
            details = json.loads(invoke(docker, ["inspect", name]).stdout)[0]
            item["oom_killed"] = details["State"]["OOMKilled"]
            item["memory_limit_bytes"] = details["HostConfig"]["Memory"]
            item["runtime_user"] = details["Config"]["User"]
            item["offline_effects_verified"] = offline_verified(output["stdout"], workspace)
            item["passed"] = (not timed_out and not truncated and item.get("exit_code") == 0
                              and not item["oom_killed"] and item["offline_effects_verified"])
        except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
            item["error_type"] = type(error).__name__
        finally:
            if process is not None:
                if process.poll() is None:
                    process.kill()
                process.stdout.close()
                process.stderr.close()
                process.wait(timeout=3)
            try:
                removed = subprocess.run([str(docker), "rm", "--force", name], stdin=subprocess.DEVNULL,
                                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
                item["cleanup_confirmed"] = removed.returncode == 0
            except (OSError, subprocess.TimeoutExpired):
                pass
            item["wall_seconds_including_docker_lifecycle"] = time.monotonic() - started
            report["runs"].append(item)
    report["passed"] = (report.get("elf_aarch64", False) and bool(report["runs"])
                        and all(item.get("passed") and item["cleanup_confirmed"] for item in report["runs"]))
    path = directory / "report.json"
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w") as stream:
        json.dump(report, stream, indent=2)
    print(json.dumps({key: value for key, value in report.items() if key != "filesystem_files"}))
    print("Protected artifact directory: " + str(directory))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
