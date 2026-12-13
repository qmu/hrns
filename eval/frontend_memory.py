"""Same-host memory observation for hrns and native frontends (OpenCode, Codex).

A sidecar in the candidate's pid namespace samples VmHWM of pid 1 and the summed
VmRSS of every process about every 100 ms; the parent keeps the maxima. Native
frontends run in the helper image on an internal network whose only exit is the
relay to the private gateway, exactly like the Linux OpenCode reference.
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import threading
import time
import uuid

from executor import seccomp_profile
from native_narrow_linux import PROMPT, RELAY, configuration, drain, events

SAMPLER = Path(__file__).resolve().parent / "fixtures/memory_sampler.sh"
WATCHER = Path(__file__).resolve().parent / "fixtures/change_watcher.sh"
FRONTENDS = ("hrns", "opencode", "codex")
CODEX_DISABLED = ("apps", "plugins", "multi_agent", "hooks", "goals", "browser_use", "computer_use",
                  "shell_snapshot", "unbounded_connection_retries", "view_image")


def parse_sample(line):
    parts = line.split()
    if len(parts) != 3 or not all(part.isdigit() for part in parts):
        return None
    return tuple(int(part) for part in parts)


class MemoryObserver:
    """Owns one sampler container; results are maxima over printed samples, never estimates."""

    def __init__(self, docker, helper_image, owner):
        self.docker, self.helper_image, self.owner = docker, helper_image, owner
        self.name = "hrns-mem-observer-" + uuid.uuid4().hex
        self.thread = self.process = None
        self.report = dict(main_vmhwm_kib=0, tree_rss_peak_kib=0, max_processes=0, samples=0,
                           invalid_lines=0, complete=False, attached=False)

    def attach(self, metadata):
        """Candidate inspected but not started yet: wait for it to run, then sample."""
        self.start(metadata["Id"], wait_running=True)

    def start(self, container_id, *, wait_running=False):
        if self.thread is not None:
            raise RuntimeError("observer already started")
        self.thread = threading.Thread(target=self._run, args=(container_id, wait_running), daemon=True)
        self.thread.start()

    def _running(self, container_id):
        try:
            state = json.loads(self.docker.run(["inspect", container_id]))[0]["State"]
        except Exception:
            return None
        return state.get("Running") is True

    def _run(self, container_id, wait_running):
        deadline = time.monotonic() + 60
        while wait_running and self._running(container_id) is False:
            if time.monotonic() > deadline:
                return
            time.sleep(.05)
        args = [self.docker.program, "run", "--rm", "--name", self.name, "--pull=never",
                "--label", "io.hrns.executor.owner=" + self.owner, "--pid=container:" + container_id,
                "--network=none", "--read-only", "--user=65532:65532", "--cap-drop=ALL",
                "--security-opt", "no-new-privileges:true", "--security-opt", "seccomp=" + str(seccomp_profile()),
                "--memory=16m", "--memory-swap=16m", "--pids-limit=8", "--cpus=0.5", "--log-driver=none",
                "--mount", f"type=bind,src={SAMPLER},dst=/sampler.sh,readonly",
                "--entrypoint", "/bin/sh", self.helper_image, "/sampler.sh"]
        try:
            self.process = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                            stderr=subprocess.DEVNULL, env=self.docker.environment)
        except OSError:
            return
        self.report["attached"] = True
        for raw in self.process.stdout:
            sample = parse_sample(raw.decode("ascii", "replace"))
            if sample is None:
                self.report["invalid_lines"] += 1
                continue
            hwm, rss, count = sample
            self.report["samples"] += 1
            self.report["main_vmhwm_kib"] = max(self.report["main_vmhwm_kib"], hwm)
            self.report["tree_rss_peak_kib"] = max(self.report["tree_rss_peak_kib"], rss)
            self.report["max_processes"] = max(self.report["max_processes"], count)
        self.process.wait()
        self.report["complete"] = self.report["samples"] > 0

    def finish(self, timeout=15):
        if self.thread is not None:
            self.thread.join(timeout)
            if self.thread.is_alive() and self.process is not None and self.process.poll() is None:
                try:
                    self.docker.run(["kill", self.name])
                except Exception:
                    pass
                self.thread.join(5)
        return dict(self.report, metric="sidecar_proc_status_v1")

    def close(self):
        self.finish(5)
        try:
            self.docker.run(["rm", "-f", self.name])
        except Exception:
            pass


def codex_events(stdout):
    parsed, invalid = [], 0
    for line in bytes(stdout).decode("utf-8", "replace").splitlines():
        try:
            value = json.loads(line)
        except ValueError:
            invalid += 1
            continue
        if isinstance(value, dict):
            parsed.append(value)
    items = [e["item"] for e in parsed if e.get("type") == "item.completed" and isinstance(e.get("item"), dict)]
    tools = [dict(tool=item.get("type"), status=item.get("status"),
                  output_head=str(item.get("command", item.get("changes", "")))[:600])
             for item in items if item.get("type") not in ("agent_message", "reasoning")]
    texts = [item.get("text", "") for item in items if item.get("type") == "agent_message"]
    failures = [e.get("error", {}).get("message", "") for e in parsed if e.get("type") == "turn.failed"]
    usage = [e.get("usage") for e in parsed if e.get("type") == "turn.completed"]
    return dict(event_count=len(parsed), invalid_lines=invalid, tool_calls=tools,
                final_text=texts[-1][:4000] if texts else None,
                turn_completed=bool(usage), turn_failed=failures[-1][:600] if failures else None,
                reported_usage=usage[-1] if usage else None)


class NativeFrontend:
    """Owns the network, relay, candidate and memory observer of one native invocation."""

    def __init__(self, plan, cell, workspace, directory, deadline, *, image=None, prompt=PROMPT):
        self.plan, self.cell, self.workspace, self.directory, self.deadline = plan, cell, workspace, directory, deadline
        self.image, self.prompt = image or plan["helper_image"], prompt
        self.interruption = None
        self.docker, self.owner = workspace.docker, workspace.owner
        suffix = uuid.uuid4().hex
        self.network, self.relay = "hrns-native-net-" + suffix, "hrns-native-relay-" + suffix
        self.candidate = "hrns-exec-" + uuid.uuid4().hex
        self.observer = MemoryObserver(self.docker, plan["helper_image"], self.owner)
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
            "--pids-limit=16", "--cpus=1", "--log-driver=json-file", "--log-opt=max-size=64k", "--log-opt=max-file=1", *self.proxy_env(),
            "--mount", f"type=bind,src={RELAY},dst=/relay.js,readonly", "--entrypoint", "node",
            self.plan["helper_image"], "/relay.js", "8080", "host.docker.internal", str(gateway_port)])
        self.created.append(("container", self.relay))
        self.docker.run(["network", "connect", "--alias", "hrns-native-relay", self.network, self.relay])
        self.docker.run(["start", self.relay])

    def common_args(self, environment, mounts):
        env = []
        for key, value in environment.items():
            env += ["--env", f"{key}={value}"]
        binds = []
        for source, target in mounts:
            binds += ["--mount", f"type=bind,src={Path(source).resolve(strict=True)},dst={target},readonly"]
        return ["create", "--name", self.candidate, *self.label(), "--pull=never",
            "--network", self.network, "--read-only", "--user", f"{self.workspace.uid}:{self.workspace.gid}",
            "--cap-drop=ALL", "--security-opt", "no-new-privileges:true",
            "--security-opt", "seccomp=" + str(seccomp_profile()), "--ipc=private", "--cgroupns=private",
            f"--memory={self.cell['candidate_memory_mib']}m", f"--memory-swap={self.cell['candidate_memory_mib']}m",
            f"--pids-limit={self.cell['candidate_pids']}", "--cpus=1", "--ulimit", "nofile=1024:1024",
            "--ulimit", "core=0:0", "--log-driver=none", "--workdir=/workspace", *self.proxy_env(), *env,
            "--tmpfs", "/tmp:rw,nosuid,nodev,noexec,size=64m,mode=1777",
            "--tmpfs", "/home/agent:rw,nosuid,nodev,noexec,size=64m,mode=1777",
            "--mount", f"type=volume,src={self.workspace.name},dst=/workspace,volume-nocopy", *binds]

    def candidate_args(self, token):
        plan, cell = self.plan, self.cell
        base_url = "http://hrns-native-relay:8080/v1"
        effort = plan.get("reasoning_effort", "low")
        if effort not in ("low", "medium", "high"):
            raise ValueError("unsupported native frontend reasoning effort")
        if cell["frontend"] == "opencode":
            config = configuration(plan["model"], base_url, cell["max_requests"], effort)
            if 'opencode_model_limits' in plan:
                limits=plan['opencode_model_limits']
                if (not isinstance(limits,dict) or set(limits)!={'context','output'}
                    or any(type(v) is not int for v in limits.values())
                    or not 4096<=limits['context']<=1_000_000 or not 16<=limits['output']<=32768
                    or limits['output']>=limits['context']):raise ValueError('explicit bounded OpenCode model limits required')
                config['providers']['openai']['models'][plan['model']]['limit']=dict(limits)
            environment = dict(HOME="/home/agent", XDG_DATA_HOME="/home/agent/data", XDG_CONFIG_HOME="/home/agent/config",
                XDG_STATE_HOME="/home/agent/state", XDG_CACHE_HOME="/home/agent/cache", TMPDIR="/tmp",
                PATH="/usr/local/cargo/bin:/usr/local/bin:/usr/bin:/bin", OPENAI_API_KEY=token,
                OPENCODE_CONFIG_CONTENT=json.dumps(config), OPENCODE_CONFIG_PROJECT_DISABLE="true",
                OPENCODE_DISABLE_PROJECT_CONFIG="true")
            args = self.common_args(environment, [(plan["opencode"], "/opencode")])
            return config, args + ["--entrypoint", "/opencode", self.image, "run", "--agent", "build",
                "--title", "hrns-frontend-compare", "--model", f"openai/{plan['model']}#hrns_{effort}",
                "--format", "json", self.prompt]
        if cell["frontend"] == "codex":
            settings = {"model_provider": "hrns_gateway", "model_providers.hrns_gateway.name": "hrns evaluation",
                        "model_providers.hrns_gateway.base_url": base_url,
                        "model_providers.hrns_gateway.env_key": "HRNS_GATEWAY_TOKEN",
                        "model_providers.hrns_gateway.wire_api": "responses",
                        "model_providers.hrns_gateway.requires_openai_auth": False,
                        "model_providers.hrns_gateway.request_max_retries": 0,
                        "model_providers.hrns_gateway.stream_max_retries": 0,
                        "model_providers.hrns_gateway.supports_websockets": False,
                        "model_catalog_json": "/catalog.json", "model_reasoning_effort": effort,
                        "web_search": "disabled"}
            for name in ("code_mode", "code_mode_host", "code_mode_only", "code_mode_only_strict_3p_tools"):
                settings[f"features.{name}"] = False
            if "codex_reasoning_summary" in plan:
                settings["model_reasoning_summary"] = plan["codex_reasoning_summary"]
            environment = dict(HOME="/home/agent", CODEX_HOME="/home/agent", TMPDIR="/tmp",
                PATH="/codex-path:/usr/local/cargo/bin:/usr/local/bin:/usr/bin:/bin", HRNS_GATEWAY_TOKEN=token)
            args = self.common_args(environment, [(plan["codex"], "/codex"), (plan["codex_rg"], "/codex-path/rg"),
                                                  (plan["codex_catalog"], "/catalog.json")])
            command = ["--no-daemon", "--ask-for-approval", "never"]
            for feature in CODEX_DISABLED:
                command += ["--disable", feature]
            for key, value in settings.items():
                command += ["-c", key + "=" + json.dumps(value)]
            command += ["exec", "--ignore-user-config", "--ignore-rules", "--skip-git-repo-check", "--ephemeral",
                        "--sandbox", "danger-full-access", "--json", "--color", "never",
                        "--model", plan["model"], self.prompt]
            return settings, args + ["--entrypoint", "/codex", self.image, *command]
        raise ValueError("unknown native frontend")

    def start_watcher(self):
        """Read-only change watcher; kills the candidate on the first observed content change."""
        name = "hrns-exec-" + uuid.uuid4().hex
        self.docker.run(["create", "--name", name, *self.label(), "--pull=never", "--network", "none", "--read-only",
            "--user", f"{self.workspace.uid}:{self.workspace.gid}", "--cap-drop=ALL",
            "--security-opt", "no-new-privileges:true", "--memory=32m", "--memory-swap=32m", "--pids-limit=16",
            "--cpus=0.5", "--log-driver=none", "--tmpfs", "/tmp:rw,nosuid,nodev,noexec,size=4m,mode=1777",
            "--mount", f"type=volume,src={self.workspace.name},dst=/w,readonly,volume-nocopy",
            "--mount", f"type=bind,src={WATCHER},dst=/watch.sh,readonly",
            "--entrypoint", "sh", self.plan["helper_image"], "/watch.sh"])
        self.created.append(("container", name))
        process = subprocess.Popen([self.docker.program, "start", "--attach", name], stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=self.docker.environment)
        if process.stdout.readline().strip() != b"READY":
            raise RuntimeError("change watcher not ready")
        started = time.monotonic()

        def follow():
            paths = []
            for line in process.stdout:
                text = line.decode("utf-8", "replace").strip()
                if text == "END":
                    self.interruption = dict(changed_paths=paths[:64], seconds_after_watch=time.monotonic() - started)
                    try:
                        self.docker.run(["kill", self.candidate])
                    except Exception:
                        pass
                    return
                if text and len(paths) < 64:
                    paths.append(text[:256])

        threading.Thread(target=follow, daemon=True).start()
        self.watcher_process = process

    def run(self, token, *, watch=False):
        config, args = self.candidate_args(token)
        expected=getattr(self,'expected_frontend_bundle',None)
        if expected is not None:
            from effective_frontend import common_launch_bundle,require_registered_bundle
            require_registered_bundle(expected,common_launch_bundle(self,config,args,token))
        self.docker.run(args)
        self.created.append(("container", self.candidate))
        metadata = json.loads(self.docker.run(["inspect", self.candidate]))[0]
        if metadata["Config"].get("Labels", {}).get("io.hrns.executor.owner") != self.owner:
            raise ValueError("candidate ownership differs")
        if watch:
            self.start_watcher()
        candidate = subprocess.Popen([self.docker.program, "start", "--attach", self.candidate],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            env=self.docker.environment, bufsize=0)
        started = time.monotonic()
        try:
            self.observer.start(metadata["Id"], wait_running=True)
            output, truncated, timed_out = drain(candidate, self.deadline)
            # Retain the bounded raw record, not only parsed events / stderr tail.
            # Never serialize Docker argv: it contains the local gateway capability.
            for channel in ("stdout", "stderr"):
                with (self.directory / ("candidate." + channel)).open("xb") as record:
                    record.write(output[channel])
            if timed_out:
                try:
                    self.docker.run(["kill", self.candidate])
                except Exception:
                    pass
            candidate.wait(timeout=15)
            elapsed = time.monotonic() - started
            state = json.loads(self.docker.run(["inspect", self.candidate]))[0]["State"]
            parsed = events(output["stdout"]) if self.cell["frontend"] == "opencode" else codex_events(output["stdout"])
            result = dict(configuration=config, candidate_exit_code=state["ExitCode"], candidate_oom_killed=state["OOMKilled"],
                candidate_output_truncated=truncated, candidate_timed_out=timed_out,
                candidate_stderr_tail=bytes(output["stderr"])[-2000:].decode("utf-8", "replace"),
                events=parsed, observed_seconds=elapsed, memory=self.observer.finish(),
                process_instance=metadata["Id"], prompt_sha256=hashlib.sha256(self.prompt.encode()).hexdigest(),
                interruption=self.interruption)
            if expected is not None:
                bundle=common_launch_bundle(self,config,args,token)
                require_registered_bundle(expected,bundle)
                (self.directory/'effective-common-frontend.json').write_text(json.dumps(bundle,indent=2)+'\n')
                result['frontend_bundle_matches']=True
            return result
        finally:
            if candidate.poll() is None:
                candidate.kill()
                candidate.wait(timeout=5)
            for pipe in (candidate.stdout, candidate.stderr):
                pipe.close()

    def record_relay_state(self):
        # Inspect only this invocation's registered relay before removal. Never
        # persist owner capabilities, environment, raw daemon errors or argv.
        receipt=dict(kind='relay_pre_cleanup_v1',name=self.relay,measured=False)
        try:
            template='{"owner":{{json (index .Config.Labels "io.hrns.executor.owner")}},"state":{{json .State}},"memory":{{json .HostConfig.Memory}}}'
            value=json.loads(self.docker.run(['inspect','--format',template,self.relay]))
            if value['owner']!=self.owner:raise ValueError('relay ownership differs')
            state=value['state'];memory=value['memory']
            if state['Status'] not in {'created','running','paused','restarting','removing','exited','dead'}:
                raise ValueError('unknown relay state')
            if any(type(state[k]) is not bool for k in ('Running','OOMKilled','Dead')):
                raise ValueError('invalid relay state flags')
            if type(state['ExitCode']) is not int or not -1<=state['ExitCode']<=255 or not isinstance(state['Error'],str):
                raise ValueError('invalid relay exit state')
            if type(memory) is not int or not 0<memory<=2**40:raise ValueError('invalid relay memory limit')
            receipt.update(measured=True,status=state['Status'],running=state['Running'],oom_killed=state['OOMKilled'],
                dead=state['Dead'],exit_code=state['ExitCode'],daemon_error_present=bool(state['Error']),memory_limit_bytes=memory)
        except Exception as error:
            name=type(error).__name__
            receipt['error_type']=name if name in {'OSError','ContainerError','ValueError','TypeError','KeyError','JSONDecodeError'} else 'unknown'
        self.relay_observation=receipt
        with (self.directory/'relay-pre-cleanup.json').open('x') as stream:
            json.dump(receipt,stream,indent=2);stream.write('\n')

    def record_relay_events(self):
        receipt=dict(kind='relay_events_v1',read_complete=False,events=[])
        try:
            raw=self.docker.run(['logs','--tail','64',self.relay])
            if len(raw)>65536:raise ValueError('relay diagnostic bound')
            unknown=0
            for line in raw.splitlines():
                try:
                    value=json.loads(line)
                    if (set(value)!={'type','reason','buffer_bytes','error_code'}
                        or value['type']!='native_gateway_relay_failure'
                        or value['reason'] not in {'client_error','upstream_error','upstream_eof_without_reply','header_bound','host_count'}
                        or type(value['buffer_bytes']) is not int or not 0<=value['buffer_bytes']<=16*1024*1024
                        or value['error_code'] not in {None,'unknown','ECONNRESET','ECONNREFUSED','ENOTFOUND','EAI_AGAIN','EPIPE','ETIMEDOUT','ENETUNREACH','EHOSTUNREACH','EADDRNOTAVAIL'}):
                        raise ValueError('unknown relay event')
                    receipt['events'].append(value)
                except (ValueError,TypeError,KeyError):unknown+=1
            receipt.update(read_complete=True,unrecognized_lines=unknown,saturated=len(receipt['events'])>=64)
        except Exception as error:
            name=type(error).__name__
            receipt['error_type']=name if name in {'OSError','ContainerError','ValueError'} else 'unknown'
        with (self.directory/'relay-events.json').open('x') as stream:
            json.dump(receipt,stream,indent=2);stream.write('\n')

    def close(self):
        if ('container',self.relay) in self.created:
            try:
                self.record_relay_state()
                if self.relay_observation['measured']:self.record_relay_events()
            except OSError:pass  # Diagnostic persistence must not skip resource cleanup.
        self.observer.close()
        watcher = getattr(self, "watcher_process", None)
        if watcher is not None and watcher.poll() is None:
            watcher.kill()
            watcher.wait(timeout=5)
        confirmed = True
        for kind, name in reversed(self.created):
            try:
                self.docker.run(["rm", "-f", name] if kind == "container" else ["network", "rm", name])
            except Exception:
                confirmed = False
        self.created.clear()
        return confirmed
