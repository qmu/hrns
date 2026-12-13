"""Native OpenCode on Linux under the source-read observer; contextual reference only.

The candidate is the pinned Linux OpenCode binary in a nonroot, capability-free,
read-only container on an internal-only network. Its only route is an
evaluator relay to the parent gateway, which keeps provider credentials on the
Mac. The versioned observer attaches through the reaping gate before candidate
code runs. Functional grading and the read rule are those of the hrns run.
"""
import json
import os
from pathlib import Path
import selectors
import subprocess
import time
import uuid

from executor import seccomp_profile

PROMPT = ("Read README.md and repair the implementation if needed. Preserve the documented API, verify with "
          "relevant local checks, and report what changed and what remains unverified.")
RELAY = Path(__file__).resolve().parent / "fixtures/native_gateway_relay.js"
OUTPUT_LIMIT = 4 * 1024 * 1024


def configuration(model, base_url, steps, reasoning_effort="low"):
    if reasoning_effort not in ("low", "medium", "high"):
        raise ValueError("unsupported native frontend reasoning effort")
    return dict(agents=dict(build=dict(steps=steps, permissions=[
        dict(action="*", resource="*", effect="allow"),
        dict(action="external_directory", resource="*", effect="deny"),
        dict(action="question", resource="*", effect="deny")])),
        providers={"openai": {"settings": {"baseURL": base_url}, "models": {
            model: {"variants": [{"id": "hrns_" + reasoning_effort, "settings": {"reasoningEffort": reasoning_effort}}]}}}})


def read_line(stream, deadline, limit=256):
    line = bytearray()
    with selectors.DefaultSelector() as poll:
        poll.register(stream, selectors.EVENT_READ)
        while not line.endswith(b"\n"):
            if time.monotonic() >= deadline:
                raise TimeoutError("trusted header missing")
            if not poll.select(.05):
                continue
            char = os.read(stream.fileno(), 1)
            if not char or len(line) >= limit:
                raise ValueError("invalid trusted header")
            line.extend(char)
    return json.loads(line)


def drain(process, deadline, limit=OUTPUT_LIMIT):
    output = {"stdout": bytearray(), "stderr": bytearray()}
    truncated = timed_out = False
    with selectors.DefaultSelector() as poll:
        for label in output:
            pipe = getattr(process, label)
            os.set_blocking(pipe.fileno(), False)
            poll.register(pipe, selectors.EVENT_READ, label)
        while poll.get_map():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                timed_out = True
                break
            for key, _ in poll.select(min(remaining, .2)):
                chunk = os.read(key.fileobj.fileno(), 65536)
                if not chunk:
                    poll.unregister(key.fileobj)
                    continue
                room = limit - len(output[key.data])
                output[key.data].extend(chunk[:max(room, 0)])
                truncated = truncated or len(chunk) > room
    return output, truncated, timed_out


def events(stdout):
    parsed, invalid = [], 0
    for line in bytes(stdout).decode("utf-8", "replace").splitlines():
        try:
            value = json.loads(line)
        except ValueError:
            invalid += 1
            continue
        if isinstance(value, dict):
            parsed.append(value)
    tools = [dict(tool=e["part"].get("tool"), status=e["part"].get("state", {}).get("status"),
                  output_head=str(e["part"].get("state", {}).get("output", e["part"].get("state", {}).get("error", "")))[:600])
             for e in parsed if e.get("type") == "tool_use" and isinstance(e.get("part"), dict)]
    texts = [e["part"].get("text", "") for e in parsed if e.get("type") == "text" and isinstance(e.get("part"), dict)]
    return dict(event_count=len(parsed), invalid_lines=invalid, tool_calls=tools,
                final_text=texts[-1][:4000] if texts else None)


class LinuxNative:
    """Owns the network, relay, candidate and observer of one invocation."""

    def __init__(self, plan, workspace, directory, deadline):
        self.plan, self.workspace, self.directory, self.deadline = plan, workspace, directory, deadline
        self.docker = workspace.docker
        self.owner = workspace.owner
        suffix = uuid.uuid4().hex
        self.network = "hrns-native-net-" + suffix
        self.relay = "hrns-native-relay-" + suffix
        self.candidate = "hrns-exec-" + uuid.uuid4().hex
        self.observer = "hrns-read-observer-" + uuid.uuid4().hex
        self.created = []

    def label(self):
        return ["--label", "io.hrns.executor.owner=" + self.owner]

    def proxy_env(self):
        env = []
        for key in ("HTTP_PROXY", "HTTPS_PROXY", "FTP_PROXY", "NO_PROXY", "ALL_PROXY"):
            env += ["--env", key + "=", "--env", key.lower() + "="]
        return env

    def start_route(self, gateway_port):
        self.docker.run(["network", "create", "--internal", *self.label(), self.network])
        self.created.append(("network", self.network))
        self.docker.run(["create", "--name", self.relay, *self.label(), "--pull=never", "--read-only",
            "--user=65532:65532", "--cap-drop=ALL", "--security-opt", "no-new-privileges:true",
            "--security-opt", "seccomp=" + str(seccomp_profile()), "--memory=64m", "--memory-swap=64m",
            "--pids-limit=16", "--cpus=1", "--log-driver=none", *self.proxy_env(),
            "--mount", f"type=bind,src={RELAY},dst=/relay.js,readonly", "--entrypoint", "node",
            self.plan["helper_image"], "/relay.js", "8080", "host.docker.internal", str(gateway_port)])
        self.created.append(("container", self.relay))
        self.docker.run(["network", "connect", "--alias", "hrns-native-relay", self.network, self.relay])
        self.docker.run(["start", self.relay])

    def candidate_args(self, token):
        plan = self.plan
        config = configuration(plan["model"], "http://hrns-native-relay:8080/v1", plan["max_requests"])
        environment = dict(HOME="/home/oc", XDG_DATA_HOME="/home/oc/data", XDG_CONFIG_HOME="/home/oc/config",
            XDG_STATE_HOME="/home/oc/state", XDG_CACHE_HOME="/home/oc/cache", TMPDIR="/tmp",
            PATH="/usr/local/cargo/bin:/usr/local/bin:/usr/bin:/bin", OPENAI_API_KEY=token,
            OPENCODE_CONFIG_CONTENT=json.dumps(config), OPENCODE_CONFIG_PROJECT_DISABLE="true",
            OPENCODE_DISABLE_PROJECT_CONFIG="true")
        env = []
        for key, value in environment.items():
            env += ["--env", f"{key}={value}"]
        return config, ["create", "--name", self.candidate, *self.label(), "--pull=never", "--interactive",
            "--network", self.network, "--read-only", "--user", f"{self.workspace.uid}:{self.workspace.gid}",
            "--cap-drop=ALL", "--security-opt", "no-new-privileges:true",
            "--security-opt", "seccomp=" + str(seccomp_profile()), "--ipc=private", "--cgroupns=private",
            f"--memory={plan['candidate_memory_mib']}m", f"--memory-swap={plan['candidate_memory_mib']}m",
            f"--pids-limit={plan['candidate_pids']}", "--cpus=1", "--ulimit", "nofile=1024:1024",
            "--ulimit", "core=0:0", "--log-driver=none", "--workdir=/workspace", *self.proxy_env(), *env,
            "--tmpfs", "/tmp:rw,nosuid,nodev,noexec,size=64m,mode=1777",
            "--tmpfs", "/home/oc:rw,nosuid,nodev,noexec,size=64m,mode=1777",
            "--mount", f"type=volume,src={self.workspace.name},dst=/workspace,volume-nocopy",
            "--mount", f"type=bind,src={Path(plan['gate']).resolve(strict=True)},dst=/audit-gate,readonly",
            "--mount", f"type=bind,src={Path(plan['opencode']).resolve(strict=True)},dst=/opencode,readonly",
            "--entrypoint", "/audit-gate", plan["image"], "/opencode", "run", "--agent", "build", "--title", "hrns-native-reference",
            "--model", f"openai/{plan['model']}#hrns_low", "--format", "json", PROMPT]

    def observer_args(self, candidate_id, target):
        return ["create", "--name", self.observer, *self.label(), "--pull=never",
            "--pid=container:" + candidate_id, "--network=none", "--read-only", "--user=0:0",
            "--cap-drop=ALL", "--cap-add=SYS_PTRACE", "--cap-add=DAC_READ_SEARCH",
            "--security-opt", "no-new-privileges:true", "--security-opt", "seccomp=" + str(seccomp_profile()),
            "--memory=16m", "--memory-swap=16m", "--pids-limit=16", "--cpus=1", "--log-driver=none",
            "--ulimit", "core=0:0", *self.proxy_env(),
            "--mount", f"type=bind,src={Path(self.plan['tracer']).resolve(strict=True)},dst=/observer,readonly",
            "--entrypoint=/observer", self.plan["helper_image"], "--attach-worker", str(target)]

    def run(self, token):
        config, args = self.candidate_args(token)
        self.docker.run(args)
        self.created.append(("container", self.candidate))
        candidate = subprocess.Popen([self.docker.program, "start", "--attach", "--interactive", self.candidate],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            env=self.docker.environment, bufsize=0)
        observer = None
        try:
            ready = min(self.deadline, time.monotonic() + 20)
            header = read_line(candidate.stdout, ready)
            target = header.get("gate_worker_pid") if set(header) == {"gate_worker_pid"} else None
            if type(target) is not int or not 2 <= target <= 2147483647:
                raise ValueError("invalid gated worker identity")
            metadata = json.loads(self.docker.run(["inspect", self.candidate]))[0]
            if metadata["Config"].get("Labels", {}).get("io.hrns.executor.owner") != self.owner:
                raise ValueError("candidate ownership differs")
            self.docker.run(self.observer_args(metadata["Id"], target))
            self.created.append(("container", self.observer))
            observer = subprocess.Popen([self.docker.program, "start", "--attach", self.observer],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                env=self.docker.environment, bufsize=0)
            if read_line(observer.stdout, ready) != {"ready": True, "target_pid": target}:
                raise ValueError("unexpected observer readiness")
            # Release the gate, then close stdin: OpenCode run reads piped stdin to EOF.
            if os.write(candidate.stdin.fileno(), b"G") != 1:
                raise RuntimeError("gate input disconnected")
            candidate.stdin.close()
            started = time.monotonic()
            report_output, report_truncated, report_timed_out = drain(observer, self.deadline, 65536)
            observer.wait(timeout=5)
            elapsed = time.monotonic() - started
            # Only the trusted parent releases the namespace keeper.
            self.docker.run(["kill", "--signal=USR1", self.candidate])
            output, truncated, timed_out = drain(candidate, time.monotonic() + 15)
            candidate.wait(timeout=5)
            state = json.loads(self.docker.run(["inspect", self.candidate]))[0]["State"]
            report = None
            try:
                report = json.loads(bytes(report_output["stdout"]))
            except ValueError:
                pass
            return dict(configuration=config, observer_report=report, observer_exit_code=observer.returncode,
                observer_output_truncated=report_truncated, observer_timed_out=report_timed_out,
                observer_diagnostics=bytes(report_output["stderr"])[-2000:].decode("utf-8", "replace"),
                candidate_exit_code=state["ExitCode"], candidate_oom_killed=state["OOMKilled"],
                candidate_output_truncated=truncated, candidate_drain_timed_out=timed_out,
                candidate_stderr_tail=bytes(output["stderr"])[-2000:].decode("utf-8", "replace"),
                opencode=events(output["stdout"]), observed_seconds=elapsed)
        finally:
            for process in (candidate, observer):
                if process is not None and process.poll() is None:
                    process.kill()
                    process.wait(timeout=5)

    def close(self):
        confirmed = True
        for kind, name in reversed(self.created):
            try:
                if kind == "container":
                    metadata = json.loads(self.docker.run(["inspect", name]))[0]
                    if metadata["Config"].get("Labels", {}).get("io.hrns.executor.owner") != self.owner:
                        raise ValueError("refusing cleanup of an unowned container")
                    self.docker.run(["rm", "--force", name])
                else:
                    self.docker.run(["network", "rm", name])
            except Exception:
                confirmed = False
        return confirmed


def read_gate(report, limit):
    """Registered v2 read rule over one complete observation (inconclusive otherwise)."""
    if (not isinstance(report, dict) or report.get("complete") is not True
            or report.get("scope") != "initial_source_inodes_v2"
            or type(report.get("source_read_upper_bound_bytes")) is not int):
        return "inconclusive"
    return "pass" if report["source_read_upper_bound_bytes"] <= limit else "fail"
