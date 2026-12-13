"""Evaluation-only observer outside the nonroot candidate's authority.

The gate adds one bounded nonroot namespace keeper. No capabilities are added
to the candidate; observer memory belongs to a separate cgroup. A parent-owned
group aggregates workers and every delegated command without exposing partial sums.
"""
import json
import os
from pathlib import Path
import re
import selectors
import subprocess
import threading
import time
import uuid

from executor import collect, seccomp_profile


class SourceReadSidecar:
    def __init__(self, docker, image, tracer, gate, owner, deadline, *, role="worker"):
        if role not in ("worker","tool"):raise ValueError("invalid observer role")
        self.role=role
        self.docker, self.image, self.owner, self.deadline = docker, image, owner, deadline
        self.tracer, self.gate = (Path(p).resolve(strict=True) for p in (tracer, gate))
        for path in (self.tracer, self.gate):
            if any(c in str(path) for c in ",\n\r") or not path.is_file():
                raise ValueError("invalid observer binary path")
        if not re.fullmatch(r"[a-f0-9]{64}", owner):
            raise ValueError("private parent owner required")
        docker.inspect(image)
        self.name = "hrns-read-observer-" + uuid.uuid4().hex
        self.process = self.thread = None
        self.created = False
        self.report = None
        self.rejected_report = None
        self.diagnostics = ""
        self.error = None
        self.candidate = None
        self.phase = "configured"
        self.start_diagnostics = ""

    def wrap(self, args, image):
        """Trusted create arguments only, never model-provided flags."""
        args = list(args)
        index = args.index(image)
        original = args[args.index("--entrypoint") + 1]
        args[args.index("--entrypoint") + 1] = "/audit-gate"
        args[index:index] = ["--mount", f"type=bind,src={self.gate},dst=/audit-gate,readonly"]
        index = args.index(image)
        args.insert(index + 1, original)
        if "--interactive" not in args:args.insert(index,"--interactive")
        args.remove("--init")  # The gate itself is a nonroot, bounded PID 1.
        return args

    def metadata(self, name):
        data = json.loads(self.docker.run(["inspect", name]))[0]
        if data["Config"].get("Labels", {}).get("io.hrns.executor.owner") != self.owner:
            raise ValueError("observer ownership differs")
        return data

    def start(self, candidate, worker_process):
        self.phase = "candidate_start"
        self.candidate = candidate
        # docker start is asynchronous; wait only for this exact owned instance.
        ready_deadline = min(self.deadline, time.monotonic() + 5)
        while True:
            metadata = self.metadata(candidate)
            if metadata["State"]["Running"]:
                break
            if worker_process.poll() is not None or time.monotonic() >= ready_deadline:
                raise RuntimeError("candidate gate did not start")
            time.sleep(.01)
        policy = metadata["HostConfig"]
        self.phase = "candidate_policy"
        user = metadata["Config"]["User"]
        gate_mount = next((m for m in metadata["Mounts"] if m["Destination"] == "/audit-gate"), {})
        gate_source = gate_mount.get("Source", "").removeprefix("/host_mnt")
        security = policy.get("SecurityOpt") or []
        profiles = [json.loads(value.split("=", 1)[1]) for value in security if value.startswith("seccomp=")]
        if (not re.fullmatch(r"[1-9][0-9]*:[1-9][0-9]*", user)
                or metadata["Config"]["Entrypoint"] != ["/audit-gate"]
                or policy["NetworkMode"] != "none" or policy["ReadonlyRootfs"] is not True
                or policy["Privileged"] is not False or policy.get("CapAdd")
                or "ALL" not in policy["CapDrop"] or gate_mount.get("RW") is not False
                or Path(gate_source).resolve(strict=True) != self.gate
                or len(security) != 2 or "no-new-privileges:true" not in security
                or profiles != [json.loads(seccomp_profile().read_text())]
                or policy["Memory"] != (64 if self.role=="worker" else 256) * 1024 * 1024
                or policy["MemorySwap"] != policy["Memory"]
                or policy["PidsLimit"] != (16 if self.role=="worker" else 64) or policy["NanoCpus"] != 1000000000
                or policy.get("PidMode") or policy.get("IpcMode") != "private"
                or policy.get("CgroupnsMode") != "private" or policy.get("Devices") or policy.get("DeviceRequests")):
            raise ValueError("candidate authority differs from gated nonroot profile")
        self.candidate_id = metadata["Id"]
        # PID allocation can include runtime setup processes; never assume PID 2.
        # This header is emitted by the immutable gate before any candidate code.
        line = bytearray()
        with selectors.DefaultSelector() as poll:
            poll.register(worker_process.stdout, selectors.EVENT_READ)
            while not line.endswith(b"\n"):
                if time.monotonic() >= ready_deadline:
                    raise TimeoutError("missing trusted gate header")
                if not poll.select(.02):
                    continue
                char = os.read(worker_process.stdout.fileno(), 1)
                if not char or len(line) >= 128:
                    raise ValueError("invalid trusted gate header")
                line.extend(char)
        header=json.loads(line)
        if (set(header)!={"gate_worker_pid"} or type(header["gate_worker_pid"]) is not int
                or not 2<=header["gate_worker_pid"]<=2147483647):
            raise ValueError("invalid gated worker identity")
        target=header["gate_worker_pid"]
        self.phase = "observer_create"
        args = ["create", "--name", self.name, "--label", "io.hrns.executor.owner=" + self.owner,
                "--pull=never", "--pid=container:" + self.candidate_id, "--network=none", "--read-only",
                "--user=0:0", "--cap-drop=ALL", "--cap-add=SYS_PTRACE", "--cap-add=DAC_READ_SEARCH",
                "--security-opt", "no-new-privileges:true", "--security-opt", "seccomp=" + str(seccomp_profile()),
                "--memory=16m", "--memory-swap=16m", "--pids-limit=16", "--cpus=1", "--log-driver=none",
                "--ulimit", "core=0:0", "--mount", f"type=bind,src={self.tracer},dst=/observer,readonly",
                "--entrypoint=/observer"]
        for key in ("HTTP_PROXY", "HTTPS_PROXY", "FTP_PROXY", "NO_PROXY", "ALL_PROXY"):
            args += ["--env", key + "=", "--env", key.lower() + "="]
        self.docker.run(args + [self.image, "--attach-worker", str(target)])
        self.created = True
        self.phase = "observer_readiness"
        self.process = subprocess.Popen([self.docker.program, "start", "--attach", self.name],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            env=self.docker.environment, bufsize=0)
        line = bytearray()
        with selectors.DefaultSelector() as poll:
            poll.register(self.process.stdout, selectors.EVENT_READ)
            while not line.endswith(b"\n"):
                if time.monotonic() >= ready_deadline:
                    raise TimeoutError("observer did not attach before gate release")
                if not poll.select(.02):
                    continue
                char = os.read(self.process.stdout.fileno(), 1)
                if not char or len(line) >= 128:
                    if not char:
                        self.start_diagnostics = "observer_ended_before_readiness"
                    raise ValueError("missing observer readiness report")
                line.extend(char)
        if json.loads(line) != {"ready": True, "target_pid": target}:
            raise ValueError("unexpected observer readiness")
        self.thread = threading.Thread(target=self.watch, daemon=True)
        self.phase = "gate_release"
        self.thread.start()
        # The gate consumes exactly this byte; broker framing begins afterward.
        if os.write(worker_process.stdin.fileno(), b"G") != 1:
            raise RuntimeError("worker gate input disconnected")
        self.phase = "observing"

    def watch(self):
        try:
            output, truncated, timed_out = collect(self.process, 4096, self.deadline, stop_on_truncation=True)
            code = self.process.wait(timeout=2)
            if truncated or timed_out:
                raise ValueError("observer output incomplete")
            report = json.loads(output["stdout"])
            self.diagnostics=bytes(output["stderr"]).decode("utf-8","replace")
            if (code != 0 or report.get("complete") is not True
                    or type(report.get("source_read_upper_bound_bytes")) is not int
                    or report["source_read_upper_bound_bytes"] < 0
                    or type(report.get("child_exit_code")) is not int):
                self.rejected_report=report
                raise ValueError("unsupported or incomplete observation")
            self.report = report
        except Exception as error:
            self.error = type(error).__name__
        finally:
            # Only the trusted parent can release the keeper (signal UID 0).
            try:
                metadata = self.metadata(self.candidate)
                if metadata["Id"] != self.candidate_id:
                    raise ValueError("candidate instance changed")
                if metadata["State"]["Running"]:
                    self.docker.run(["kill", "--signal=USR1", self.candidate])
            except Exception as error:
                self.error = type(error).__name__

    def finish(self):
        if self.thread:
            self.thread.join(timeout=max(0, self.deadline - time.monotonic()) + 3)
            if self.thread.is_alive():
                raise TimeoutError("observer thread did not finish")
        metadata = self.metadata(self.candidate)
        complete = (self.report is not None and self.error is None
                    and metadata["State"]["Running"] is False
                    and metadata["State"]["OOMKilled"] is False
                    and metadata["State"]["ExitCode"] == self.report["child_exit_code"])
        return dict(complete=complete, report=self.report, error_type=self.error,
                    rejected_report=self.rejected_report,diagnostics=self.diagnostics,
                    observer_memory_limit_bytes=16 * 1024 * 1024,
                    metric="source_read_upper_bound_bytes", external_commands_covered=False)

    def close(self):
        if self.created:
            self.metadata(self.name)
            self.docker.run(["rm", "--force", self.name])
            self.created = False
        if self.process:
            if self.process.poll() is None:
                self.process.kill()
            self.process.wait(timeout=3)
            if self.thread:
                self.thread.join(timeout=3)
                if self.thread.is_alive():
                    raise TimeoutError("observer cleanup thread still active")
            for pipe in (self.process.stdout, self.process.stderr):
                pipe.close()


class SourceReadGroup:
    """Parent-owned accounting of every worker and delegated command observation."""
    def __init__(self, workspace, worker_image, tracer, gate, deadline, *, tool_image=None):
        self.workspace,self.worker_image,self.tracer,self.gate,self.deadline=workspace,worker_image,tracer,gate,deadline
        self.tool_image=tool_image or workspace.helper_image
        self.entries=[]

    def create(self, role):
        if len(self.entries)>=64:raise ValueError("source observation count exhausted")
        audit=SourceReadSidecar(self.workspace.docker,self.workspace.helper_image,self.tracer,self.gate,
                               self.workspace.owner,self.deadline,role=role)
        entry=dict(role=role,result=None)
        self.entries.append(entry)
        return audit,entry

    def execute(self, body):
        audit,entry=self.create("tool")
        try:
            entry["result"]=self.workspace.tool(body,self.tool_image,deadline=self.deadline,source_read_audit=audit)
            return entry["result"]
        finally:
            try:audit.close()
            except Exception as error:
                entry["cleanup_error"]=type(error).__name__
                raise

    def run(self, task, complete, **kwargs):
        from container_worker import run_child
        audit,entry=self.create("worker")
        try:
            entry["result"]=run_child(self.workspace,self.worker_image,task,complete,deadline=self.deadline,
                source_read_audit=audit,execute_callback=self.execute,**kwargs)
            return entry["result"]
        finally:
            try:audit.close()
            except Exception as error:
                entry["cleanup_error"]=type(error).__name__
                raise

    def facts(self):
        total=0
        complete=any(e["role"]=="worker" for e in self.entries)
        for entry in self.entries:
            result=entry["result"] or {}
            audit=result.get("source_read_audit") or {}
            report=audit.get("report") or {}
            value=report.get("source_read_upper_bound_bytes")
            valid=(result.get("cleanup_confirmed") is True
                and not entry.get("cleanup_error")
                and result.get("source_read_audit_cleanup_confirmed") is True
                and audit.get("complete") is True and type(value) is int and value>=0)
            complete=complete and valid
            if valid:total+=value
        # No partial sum is exposed as a complete-task measurement.
        return dict(read_audit_complete=complete,source_read_bytes=total if complete else None,
                    source_read_metric="syscall_bytes_plus_conservative_mapping_extents",
                    source_read_observations=len(self.entries),external_commands_covered=True)
